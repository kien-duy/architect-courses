// Mở lại đúng bài đang học.
//
// Khi người học mở trang từ biểu tượng trên màn hình chính iPhone (web app), iOS
// thường tải lại trang từ địa chỉ đã lưu lúc thêm biểu tượng, nên người học mất
// chỗ đang đọc. Script này:
//   1. Ghi nhớ bài đang đọc và vị trí cuộn (localStorage, khóa ccf-last-v1).
//   2. Khi một phiên mới bắt đầu từ màn hình chính, chuyển ngay tới bài đó và cuộn
//      về đúng chỗ cũ.
//   3. Ở trang chủ và trang giới thiệu khóa (mở bằng trình duyệt thường), hiện nút
//      "Tiếp tục bài đang học".
//   4. Xin trình duyệt giữ dữ liệu lâu dài (navigator.storage.persist).
//
// Chạy sớm trong <head> (không defer) để chuyển trang trước khi trang hiện ra.
(() => {
	const LAST = 'ccf-last-v1';
	const SESSION = 'ccf-session';
	const RESTORE = 'ccf-restore-y';
	const MAX_AGE = 1000 * 60 * 60 * 24 * 90; // 90 ngày

	const script = document.currentScript;
	const base = (script && script.dataset.base) || '/architect-courses';
	const here = location.pathname.replace(/index\.html$/, '');

	const get = (store, key) => {
		try {
			return store.getItem(key);
		} catch {
			return null;
		}
	};
	const set = (store, key, value) => {
		try {
			store.setItem(key, value);
		} catch {
			/* bộ nhớ bị chặn: bỏ qua, trang vẫn chạy bình thường */
		}
	};
	const readLast = () => {
		try {
			const v = JSON.parse(get(localStorage, LAST) || 'null');
			return v && typeof v.path === 'string' && v.path.startsWith(base + '/') && Date.now() - v.at < MAX_AGE ? v : null;
		} catch {
			return null;
		}
	};

	const standalone =
		window.navigator.standalone === true ||
		(window.matchMedia && window.matchMedia('(display-mode: standalone)').matches);
	const fromHomeScreen = new URLSearchParams(location.search).get('source') === 'homescreen';
	const freshSession = !get(sessionStorage, SESSION);
	set(sessionStorage, SESSION, '1');

	const last = readLast();

	// 2. Phiên mới mở từ màn hình chính: về bài đang học.
	if (freshSession && (standalone || fromHomeScreen) && last) {
		if (last.path !== here) {
			set(sessionStorage, RESTORE, String(last.y || 0));
			location.replace(last.path);
			return;
		}
		set(sessionStorage, RESTORE, String(last.y || 0));
	}
	if (fromHomeScreen) {
		// Bỏ tham số khỏi thanh địa chỉ để lần tải lại sau không bị coi là mở từ màn hình chính.
		history.replaceState(history.state, '', location.pathname + location.hash);
	}

	const isLesson = () => !!document.querySelector('.sl-markdown-content') && !!document.getElementById('ccf-data');
	const isHub = here === base + '/' || here === base + '/cca/' || here === base + '/system-design/';

	window.addEventListener('DOMContentLoaded', () => {
		// Cuộn về chỗ cũ sau khi chuyển trang.
		const y = Number(get(sessionStorage, RESTORE));
		try {
			sessionStorage.removeItem(RESTORE);
		} catch {}
		if (y > 0 && !location.hash) {
			// Chờ font và ảnh để chiều cao trang ổn định rồi mới cuộn.
			const go = () => window.scrollTo(0, y);
			go();
			window.addEventListener('load', go, { once: true });
			setTimeout(go, 600);
		}

		// 1. Ghi nhớ bài đang đọc.
		if (isLesson() && !isHub) {
			const title = (document.querySelector('main h1') || {}).textContent || document.title;
			const remember = () =>
				set(localStorage, LAST, JSON.stringify({ path: here, title: title.trim(), y: Math.round(window.scrollY), at: Date.now() }));
			remember();
			let t;
			window.addEventListener(
				'scroll',
				() => {
					clearTimeout(t);
					t = setTimeout(remember, 400);
				},
				{ passive: true }
			);
			// iOS có thể đóng web app bất cứ lúc nào sau khi bị ẩn: ghi ngay lúc đó.
			document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && remember());
			window.addEventListener('pagehide', remember);
		}

		// 3. Nút "Tiếp tục bài đang học" ở trang chủ và trang giới thiệu khóa.
		if (isHub && last && last.path !== here) {
			const box = document.createElement('div');
			box.className = 'ccf-resume';
			box.setAttribute('role', 'region');
			box.setAttribute('aria-label', 'Tiếp tục học');
			const link = document.createElement('a');
			link.href = last.path;
			link.innerHTML = '<span class="ccf-resume-label">Tiếp tục bài đang học</span><strong></strong>';
			link.querySelector('strong').textContent = last.title;
			link.addEventListener('click', () => set(sessionStorage, RESTORE, String(last.y || 0)));
			const close = document.createElement('button');
			close.type = 'button';
			close.className = 'ccf-resume-close';
			close.setAttribute('aria-label', 'Ẩn');
			close.textContent = '✕';
			close.addEventListener('click', () => box.remove());
			box.append(link, close);
			document.body.append(box);
		}

		// 4. Xin giữ dữ liệu lâu dài, để trình duyệt không tự xóa tiến trình khi thiếu chỗ.
		if (navigator.storage && navigator.storage.persist) {
			navigator.storage.persisted().then((ok) => ok || navigator.storage.persist()).catch(() => {});
		}
	});
})();
