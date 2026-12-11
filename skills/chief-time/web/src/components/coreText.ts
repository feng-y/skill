import type { MessageDto } from '../api/types.ts';

// Chinese for text the core itself writes in English: fixed next_action values, record speakers and templated
// management records (store.py, retirement.py). Exact rules only; user, Chief and Agent text is shown as written,
// and the original body stays in the message for the expanded view.
const NEXT_ACTION: Record<string, string> = {
  'inspect current facts': '核对当前事实',
  'await user decision': '等待用户决定',
  'apply user decision': '执行用户决定',
};
// Fixed archive reasons (retirement.py, store.py, deployment.py) shown as an ended Agent's conclusion.
const ARCHIVE: Record<string, string> = {
  'normal exit': '正常退出',
  'explicit release': '已显式释放',
  'explicit rebind': '已显式改绑',
  'explicit replacement': '已显式替换',
  'profile transfer': '随 Profile 迁移',
};
const SPEAKER: Record<string, string> = { 'Chief record': 'Chief 记录', 'Human decision': '我的决定' };
const RECORDS: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^Worker exited normally and was archived: (\S+)$/, m => `Worker ${m[1]} 已正常退出并归档`],
  [/^Decision superseded by a user change: ([\s\S]+)$/, m => `Todo 已被用户修改，原决策失效：${m[1]}`],
  [/^From (\S+) \/ (\S+): ([\s\S]+)$/, m => `来自 ${m[1]} / ${m[2]}：${m[3]}`],
];

export const nextActionText = (raw: string) => NEXT_ACTION[raw] ?? raw;
export const conclusionText = (raw: string) => ARCHIVE[raw] ?? raw;
export const speakerText = (raw: string) => SPEAKER[raw] ?? raw;

export function recordText(m: Pick<MessageDto, 'id' | 'body'>): string {
  if (!m.id.startsWith('outbox:')) return m.body;
  for (const [re, zh] of RECORDS) {
    const hit = m.body.match(re);
    if (hit) return zh(hit);
  }
  return m.body;
}

// One line for a Thread header or overview row: the Chief's conclusion without native identifiers.
// The full text stays available as a tooltip / in the raw records.
export function summaryText(raw: string): string {
  const first = (raw || '').split(/[\n。]/)[0] ?? '';
  const clean = first
    .replace(/\b[Pp][Ii][Dd]\s*[=:]?\s*\d+(\/\d+)?/g, '')
    .replace(/\bt1[a-z0-9]{2}\b/g, '')
    .replace(/created_ms=\d+/g, '')
    .replace(/Session\s+[0-9a-f-]{8,}/gi, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/[；;，,·\s]+$/, '')
    .trim();
  return clean.slice(0, 120) || '与 Chief 的协作记录';
}
