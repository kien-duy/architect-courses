#!/usr/bin/env python3
"""So sánh bản chụp tài liệu chính thức mới với bản đang chạy trên site,
và viết báo cáo Markdown liệt kê trang nào đổi và bài học nào cần xem lại.

    python3 scripts/docs-diff.py --prev <URL hoặc thư mục bản cũ> [--curr public/docs-snapshot] [--out report.md]

--prev nhận URL thư mục docs-snapshot trên site đang chạy
(https://kien-duy.github.io/architect-courses/docs-snapshot/) hoặc một thư mục ở máy.

Kết quả:
- In ra số trang đổi / lỗi.
- Nếu có trang đổi hoặc trang không tải được nữa, ghi báo cáo vào --out.
  Không có gì đáng báo thì không tạo file (workflow dựa vào đó để quyết định mở issue).
- Không tải được bản cũ (lần build đầu, site chưa chạy) thì bỏ qua, thoát mã 0.
"""
import argparse, difflib, glob, html, json, os, re, sys, urllib.request
from urllib.parse import urljoin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'src/content/docs')
DOC_HOSTS = ('platform.claude.com', 'code.claude.com', 'modelcontextprotocol.io')
URL_RE = re.compile(r'https://(?:%s)/[^\s)"\'<>\]]*' % '|'.join(h.replace('.', r'\.') for h in DOC_HOSTS))
MAX_DIFF_LINES = 60          # mỗi trang
MAX_BODY = 60000             # giới hạn thân issue của GitHub là 65536 ký tự


def canonical(url):
    """Giống canonical() trong scripts/snapshot-docs.mjs."""
    url = url.split('#')[0].split('?')[0]
    url = re.sub(r'\.md$', '', url).rstrip('/')
    return url


class Source:
    def __init__(self, where):
        self.where = where
        self.remote = where.startswith('http')
        if self.remote and not where.endswith('/'):
            self.where += '/'

    def read(self, name):
        if self.remote:
            req = urllib.request.Request(urljoin(self.where, name), headers={'User-Agent': 'docs-diff'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode('utf-8')
        with open(os.path.join(self.where, name), encoding='utf-8') as f:
            return f.read()

    def try_read(self, name):
        try:
            return self.read(name)
        except Exception:
            return None


def md_lines(src, key):
    md = src.try_read(f'{key}.md')
    if md is None:
        return None
    # Bỏ khối mục lục tự động ở đầu trang của site tài liệu.
    md = re.sub(r'^> ## Documentation Index\n(?:>.*\n)*', '', md, flags=re.M)
    return [ln.rstrip() for ln in md.splitlines()]


def html_lines(src, key):
    page = src.try_read(f'{key}.html')
    if page is None:
        return None
    page = re.sub(r'<(br|/p|/li|/h\d|/tr|/pre|/div)[^>]*>', '\n', page)
    text = html.unescape(re.sub(r'<[^>]+>', '', page))
    return [t for t in (re.sub(r'[ \t]+', ' ', ln).strip() for ln in text.splitlines()) if t]


def pair(prev, curr, old_key, new_key):
    """Nội dung trước/sau cùng một dạng: Markdown gốc nếu cả hai bản đều có, không thì chữ trong HTML."""
    a, b = md_lines(prev, old_key), md_lines(curr, new_key)
    if a is not None and b is not None:
        return a, b
    return html_lines(prev, old_key), html_lines(curr, new_key)


def lessons_by_url():
    """URL chuẩn hóa -> danh sách (đường dẫn bài, tiêu đề bài)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(DOCS, '**/*.md*'), recursive=True)):
        text = open(f, encoding='utf-8').read()
        slug = os.path.relpath(f, DOCS).rsplit('.', 1)[0]
        m = re.search(r'^title:\s*"?(.+?)"?\s*$', text, re.M)
        title = m.group(1) if m else slug
        for u in set(URL_RE.findall(text)):
            out.setdefault(canonical(u.rstrip('.,;:')), []).append((slug, title))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prev', required=True)
    ap.add_argument('--curr', default=os.path.join(ROOT, 'public/docs-snapshot'))
    ap.add_argument('--out', default='docs-changes.md')
    ap.add_argument('--site', default='https://kien-duy.github.io/architect-courses/')
    a = ap.parse_args()

    prev, curr = Source(a.prev), Source(a.curr)
    try:
        prev_index = json.loads(prev.read('index.json'))['pages']
    except Exception as e:
        print(f'[docs-diff] không đọc được bản cũ ({e}); bỏ qua.')
        return 0
    curr_index = json.loads(curr.read('index.json'))['pages']
    prev_date = json.loads(prev.read('index.json')).get('generatedAt', '?')
    curr_date = json.loads(curr.read('index.json')).get('generatedAt', '?')
    refs = lessons_by_url()

    changed, broken = [], []
    for url, page in sorted(curr_index.items()):
        old = prev_index.get(url)
        if not old:
            continue  # trang mới được dẫn trong bài: không có gì để so
        if old.get('ok') and not page.get('ok'):
            broken.append(url)
            continue
        if not (old.get('ok') and page.get('ok')):
            continue
        before, after = pair(prev, curr, old['key'], page['key'])
        if before is None or after is None or before == after:
            continue
        diff = list(difflib.unified_diff(before, after, 'trước', 'sau', n=1, lineterm=''))
        if not any(l[:1] in '+-' and l[:3] not in ('+++', '---') and l[1:].strip() for l in diff):
            continue  # chỉ khác khoảng trắng
        changed.append((url, page.get('title') or url, diff))

    print(f'[docs-diff] {len(curr_index)} trang: {len(changed)} đổi, {len(broken)} không tải được nữa.')
    if not changed and not broken:
        if os.path.exists(a.out):
            os.remove(a.out)
        return 0

    def lessons_md(url):
        ls = refs.get(url, [])
        if not ls:
            return '_Không bài nào dẫn trực tiếp._'
        return ', '.join(f'[{t}]({a.site}{s}/)' for s, t in ls)

    affected = sorted({s for u, *_ in changed for s, _ in refs.get(u, [])} | {s for u in broken for s, _ in refs.get(u, [])})
    lines = [
        f'Bản chụp tài liệu chính thức ngày **{curr_date}** khác bản ngày **{prev_date}** đang chạy trên site.',
        '',
        f'- Trang đổi nội dung: **{len(changed)}**',
        f'- Trang không tải được nữa (có thể đã đổi địa chỉ): **{len(broken)}**',
        f'- Bài học cần xem lại: **{len(affected)}**',
        '',
        'Việc cần làm: đọc phần khác biệt, sửa bài học nếu kiến thức đã đổi (kể cả câu hỏi quiz và câu thi thử trong `src/data/exam/`), '
        'rồi `npm run build && npm run check` trước khi đẩy. Không cần sửa gì thì đóng issue.',
        '',
    ]
    if broken:
        lines += ['## Không tải được nữa', '']
        for u in broken:
            lines += [f'- {u}  ', f'  Bài dẫn tới: {lessons_md(u)}']
        lines.append('')
    if changed:
        lines += ['## Trang đổi nội dung', '']
        omitted = []
        for url, title, diff in changed:
            shown = diff[2:2 + MAX_DIFF_LINES]
            more = len(diff) - 2 - len(shown)
            block = '\n'.join(shown).replace('```', "'''")
            section = [
                f'### [{title}]({url})', '',
                f'Bài dẫn tới: {lessons_md(url)}', '',
                '<details><summary>Phần khác biệt</summary>', '',
                '```diff', block, '```',
                *( [f'_… còn {more} dòng khác biệt; xem trang gốc._'] if more > 0 else [] ),
                '', '</details>', '',
            ]
            # Chỉ thêm trọn từng mục để không cắt ngang khối code; phần vượt giới hạn liệt kê ở cuối.
            if len('\n'.join(lines + section)) > MAX_BODY - 4000:
                omitted.append((url, title))
                continue
            lines += section
        if omitted:
            lines += ['## Trang đổi nhưng không đủ chỗ hiện phần khác biệt', '']
            lines += [f'- [{t}]({u}) · bài dẫn tới: {lessons_md(u)}' for u, t in omitted]
            lines.append('')
    body = '\n'.join(lines)
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write(body)
    print(f'[docs-diff] đã ghi báo cáo: {a.out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
