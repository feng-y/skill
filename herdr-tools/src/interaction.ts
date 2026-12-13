import { mkdir, open, readFile, rename, unlink } from 'node:fs/promises';
import { join } from 'node:path';
import { randomUUID } from 'node:crypto';
import { arr, digest, obj, str, HerdrError } from './types.js';
import type { NativeEvent } from './types.js';

export interface Choice {
  index: number; label: string; description: string;
}
export interface Question {
  id: string; header: string; text: string; options: Choice[]; multi_select: boolean;
}
export type Prompt =
  | {kind: 'approval'; title: string; tool: string; command: string; display: string; actions: ['allow_once', 'deny']}
  | {kind: 'question'; questions: Question[]; native_call_id: string | null; display: string; supports_other: boolean};
export type InteractionCard =
  | {state: 'none' | 'unresolved' | 'unsupported'; reason: string}
  | {state: 'ready'; request_id: string; binding: string; prompt: Prompt};
export interface Answer {
  question_id: string; picks: number[]; other?: string;
}
export type InteractionAction =
  | {kind: 'approval'; decision: 'allow_once' | 'deny'}
  | {kind: 'question'; answers: Answer[]};
export interface InteractionReceipt {
  request_id: string; action: InteractionAction['kind'];
  submission: 'hc_returned' | 'unconfirmed' | 'already_claimed';
  native_delivery: 'unconfirmed'; atomic_session_check: false;
  prompt_state: 'unknown' | 'still_pending' | 'changed';
  duplicate: boolean;
}
type Parsed = {prompt: Prompt; stable: unknown};

const textLines = (screen: string) => screen.replace(/\r\n/g, '\n').split('\n').map(x => x.trimEnd());
const flat = (s: string) => s.trim().replace(/\s+/g, ' ');
const solid = (s: string) => /^─{8,}$/.test(s.trim());
const dashed = (s: string) => /^╌{8,}$/.test(s.trim());
const rowPattern = /^\s*(?:(❯|›)\s*)?(\d+)\.\s+(.+)$/;
const last = (ls: string[]) => ls.findLastIndex(x => x.trim() !== '');
const isClaude = (app: string) => app === 'claude' || app === 'claude-code';

function approval(screen: string): Parsed | null {
  const ls = textLines(screen), foot = last(ls);
  if (!/^Esc to cancel(?: · Tab to amend)?$/.test(ls[foot]?.trim() ?? '')) return null;
  const ask = ls.findLastIndex((x, i) => i < foot && x.trim() === 'Do you want to proceed?');
  const top = ls.findLastIndex((x, i) => i < ask && solid(x));
  if (ask < 0 || top < 0) return null;
  const body = ls.slice(top + 1, ask);
  // The initial adapter handles the known complete Bash permission box only.
  // Other permission layouts remain unsupported, not interpreted as Yes.
  const title = body[0]?.trim();
  if (!title || title !== 'Bash command') return null;
  const rules = body.map((x, i) => dashed(x) ? i : -1).filter(i => i >= 0);
  if (rules.length !== 2) return null;
  const command = body.slice(rules[0]! + 1, rules[1]!).map(x => x.trim()).join('\n');
  if (!command.trim() || command.includes('\x1b')) return null;
  const options = ls.slice(ask + 1, foot).filter(x => x.trim());
  const rows = options.map(x => rowPattern.exec(x));
  if (rows.length < 2 || rows.length > 4 || rows.some((m, i) => !m || Number(m[2]) !== i + 1)) return null;
  const labels = rows.map(m => m![3]!);
  if (labels[0] !== 'Yes' || !/^No(?:,.*)?(?: \(esc\))?$/.test(labels.at(-1)!) ||
      labels.slice(1, -1).some(x => !x.startsWith('Yes, and ')) ||
      rows.filter(m => m![1] === '❯').length !== 1) return null;
  const display = ls.slice(top, foot + 1).join('\n');
  return {prompt: {kind:'approval', title, tool:'Bash', command, display, actions:['allow_once','deny']},
    stable: {kind:'approval', title, command, body:body.map(x=>x.trim()), labels}};
}
function optionRows(lines: string[]): {rows: Choice[]; focus: number} | null {
  const rows: Choice[] = [];
  let focus = -1;
  for (const line of lines) {
    if (!line.trim()) continue;
    const m = rowPattern.exec(line);
    if (m) {
      if (Number(m[2]) !== rows.length + 1 || !m[3] || /^\[[^\]]*\]/.test(m[3])) return null;
      if (m[1]) {
        if (focus !== -1) return null;
        focus = rows.length;
      }
      rows.push({index: rows.length, label: m[3], description:''});
    } else {
      const row = rows.at(-1);
      if (!row || !/^\s{3,}\S/.test(line) || /^[❯›]/.test(line.trim())) return null;
      row.description = flat(row.description + ' ' + line.trim());
    }
  }
  return rows.length && focus !== -1 ? {rows, focus} : null;
}
function claudeQuestion(screen: string): Parsed | null {
  const ls = textLines(screen), foot = last(ls);
  if (!/^Enter to select · (?:↑\/↓|Tab\/Arrow keys) to navigate(?: · ctrl\+g to edit in [^·]+)? · Esc to cancel$/.test(ls[foot]?.trim() ?? '')) return null;
  const bar = ls.findLastIndex((x,i) => i < foot && /^\s*☐\s+[^☐☒✔←→]+$/.test(x));
  if (bar < 0) return null; // multiple questions and multi-select have a tab bar
  const header = ls[bar]!.trim().slice(1).trim();
  const divider = ls.findIndex((x,i) => i > bar && i < foot && solid(x));
  const first = ls.findIndex((x,i) => i > bar && i < foot && rowPattern.test(x));
  if (first <= bar + 1 || divider <= first) return null;
  const text = flat(ls.slice(bar+1,first).join(' '));
  const parsed = optionRows(ls.slice(first, divider));
  if (!text || !parsed) return null;
  const options = parsed.rows, other = options.at(-1);
  if (!other || !/^Type something\.?$/.test(other.label) || other.description || parsed.focus === other.index) return null;
  const chat = ls.slice(divider + 1, foot).filter(x => x.trim());
  if (chat.length !== 1 || flat(chat[0]!) !== (options.length + 1) + '. Chat about this') return null;
  const choices = options.slice(0,-1);
  if (!choices.length || choices.length > 8) return null;
  const q = {id:'q0',header,text,options:choices,multi_select:false};
  const display = ls.slice(bar, foot + 1).join('\n');
  return {prompt:{kind:'question',questions:[q],native_call_id:null,display,supports_other:false},
    stable:{kind:'question',questions:[q],focus:parsed.focus}};
}
function codexQuestion(screen: string, events: NativeEvent[]): Parsed | null {
  const ls = textLines(screen), foot = last(ls);
  if (!/^tab to add notes \| enter to submit(?: answer| all)?(?: \| ←\/→ to navigate questions)? \| esc to interrupt$/.test(ls[foot]?.trim() ?? '')) return null;
  const head = ls.findLastIndex((x,i) => i < foot && /^\s*Question 1\/1(?: \(1 unanswered\))?\s*$/.test(x));
  const first = ls.findIndex((x,i) => i > head && i < foot && rowPattern.test(x));
  if (head < 0 || first <= head + 1) return null;
  const shownText = flat(ls.slice(head + 1,first).join(' '));
  const shown = optionRows(ls.slice(first,foot));
  if (!shown) return null;
  const resultIds = new Set(events.filter(x => x.kind === 'tool_result').map(x => x.call_id));
  const candidates = events.filter(x => x.kind === 'tool_call' && x.tool === 'request_user_input' &&
    x.call_id && !x.truncated && !resultIds.has(x.call_id));
  if (candidates.length !== 1) return null;
  const candidate = candidates[0]!;
  let input: Record<string,unknown>;
  try {input = obj(JSON.parse(candidate.text));} catch {return null;}
  const qs = arr(input.questions);
  if (qs.length !== 1) return null;
  const native = obj(qs[0]);
  const qText = str(native.question), qId = str(native.id);
  if (!qText || !qId || flat(qText) !== shownText || native.multiSelect || native.multi_select) return null;
  const rawOptions = arr(native.options).map(obj);
  if (!rawOptions.length || rawOptions.length > 8 || shown.rows.length !== rawOptions.length+1) return null;
  const choices: Choice[] = [];
  for (let i=0;i<rawOptions.length;i++) {
    const o=rawOptions[i]!, seen=shown.rows[i]!, label=str(o.label), description=str(o.description) ?? '';
    if (!label || flat(seen.label+' '+seen.description) !== flat(label+' '+description)) return null;
    choices.push({index:i,label,description});
  }
  const other=shown.rows.at(-1)!;
  if (flat(other.label+' '+other.description) !== 'None of the above Optionally, add details in notes (tab)' || shown.focus === other.index) return null;
  const q={id:qId,header:str(native.header) ?? '',text:qText,options:choices,multi_select:false};
  return {prompt:{kind:'question',questions:[q],native_call_id:candidate.call_id!,display:ls.slice(head,foot+1).join('\n'),supports_other:false},
    stable:{kind:'question',native_call_id:candidate.call_id,questions:[q],focus:shown.focus}};
}
/** Recognize only exact, currently implemented native layouts. Reading never sends keys. */
export function parsePrompt(app: string, screen: string, events: NativeEvent[], statusKind?: string): Parsed | null {
  if (!screen || Buffer.byteLength(screen)>64*1024 || screen.includes('\x1b')) return null;
  if (isClaude(app)) {
    const q = statusKind === 'permission' ? null : claudeQuestion(screen);
    if (q) return q;
    return statusKind === 'question' ? null : approval(screen);
  }
  if (app === 'codex' && statusKind !== 'permission') return codexQuestion(screen,events);
  return null;
}
export function requestId(binding: string, turn: number, statusMs: number, parsed: Parsed): string {
  return digest({binding,turn,statusMs,prompt:parsed.stable});
}
/** The initial write adapter supports one-time approve/deny and exact single-choice.
 * Do not send a partially supported multi-step action. */
export function inputKey(prompt: Prompt, action: InteractionAction): string {
  if (prompt.kind !== action.kind) throw new HerdrError('invalid','action does not match the current request');
  if (prompt.kind === 'approval' && action.kind === 'approval') {
    if (action.decision === 'allow_once') return '1';
    if (action.decision === 'deny') return 'esc';
  }
  if (prompt.kind === 'question' && action.kind === 'question') {
    if (!Array.isArray(action.answers) || action.answers.length !== 1 || prompt.questions.length !== 1)
      throw new HerdrError('unsupported','complete multi-question adapter not yet available');
    const a=action.answers[0]!, q=prompt.questions[0]!;
    if (!a || a.question_id !== q.id || !Array.isArray(a.picks) || a.picks.length !== 1 ||
        a.other !== undefined || q.multi_select)
      throw new HerdrError('unsupported','only an exact single-choice answer is supported by this adapter');
    const index=a.picks[0];
    if (!Number.isInteger(index) || !q.options.some(o=>o.index===index))
      throw new HerdrError('invalid','answer option outside current request');
    return String(index!+1);
  }
  throw new HerdrError('invalid','invalid interaction action');
}

/** A tiny host-local per-request claim, shared across Library/CLI processes.
 * Created before any key. Unknown delivery never frees a claim automatically.
 * No native transcript or command is stored. */
export class InteractionClaims {
  constructor(private readonly dir: string) {}
  private path(id: string) {
    if (!/^[0-9a-f]{64}$/.test(id)) throw new HerdrError('invalid','invalid request id');
    return join(this.dir,id+'.json');
  }
  async claim(id: string, binding: string, action: InteractionAction): Promise<boolean> {
    await mkdir(this.dir,{recursive:true,mode:0o700});
    let f;
    try {f=await open(this.path(id),'wx',0o600);}
    catch(e){if((e as NodeJS.ErrnoException).code==='EEXIST')return false;throw e;}
    try {
      await f.writeFile(JSON.stringify({request_id:id,binding,action:digest(action),state:'claimed'}));
      await f.sync();
    }finally{await f.close();}
    return true;
  }
  async release(id: string): Promise<void> {await unlink(this.path(id));}
  async finish(id: string, receipt: InteractionReceipt): Promise<void> {
    const path=this.path(id), temp=path+'.'+randomUUID();
    try {
      const f=await open(temp,'wx',0o600);
      try{await f.writeFile(JSON.stringify(receipt));await f.sync();}finally{await f.close();}
      await rename(temp,path);
    }finally{await unlink(temp).catch(()=>{});}
  }
  async receipt(id: string): Promise<unknown> {
    try{return JSON.parse(await readFile(this.path(id),'utf8'));}
    catch(e){if((e as NodeJS.ErrnoException).code==='ENOENT')return null;throw e;}
  }
}
