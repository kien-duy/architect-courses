// Đọc src/data/exam-info.json và tính sẵn các giá trị dẫn xuất dùng trong site.
import info from './exam-info.json';

const bankFiles = import.meta.glob('./exam/*.json', { eager: true, import: 'default' }) as Record<
	string,
	{ domain: number }[]
>;
const bank = Object.keys(bankFiles)
	.sort()
	.flatMap((k) => bankFiles[k]);

export const EXAM = info.exam;
export const DOMAINS = info.domains;
export const VERIFIED_AT = info.verifiedAt;
export const VERIFIED_HOW = info.verifiedHow;
export const OFFICIAL_GUIDE = info.officialGuide;
export const SOURCES = info.sources;
export const UNCONFIRMED = info.unconfirmed;

/** Ngưỡng đạt dưới dạng tỉ lệ, ví dụ 720/1000 = 0,72. */
export const PASS_RATIO = info.exam.passScore / info.exam.scaleMax;
export const PRACTICE = {
	questions: bank.length,
	minutes: info.practice.minutes,
	passRatio: PASS_RATIO,
	/** Số câu thi thử của từng domain, đếm từ ngân hàng câu hỏi. */
	perDomain: Object.fromEntries(DOMAINS.map((d) => [d.n, bank.filter((q) => q.domain === d.n).length])),
};

/** "30/11/2026" từ "2026-11-30". */
export const formatDate = (iso: string) => iso.split('-').reverse().join('/');
export const pct = (r: number) => `${Math.round(r * 100)}%`;
