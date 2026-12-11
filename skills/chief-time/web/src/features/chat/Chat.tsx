import { ArrowDown, ArrowUp, Paperclip, RotateCw } from 'lucide-react';
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ChiefStart, MessageDto, PostMessageInput, StateDto } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { ERROR_TEXT, formatClock, formatDay, label } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { deliver, draftKey, newMessageId, pendingKey, readPending, startKey, type SendOutcome } from '../../module/send.ts';
import type { DraftStore } from '../../module/types.ts';
import { AskCard } from './AskCard.tsx';
import { recordText, speakerText } from '../../components/coreText.ts';

// The main Chat shows the user and the Chief. Agent traffic stays one line here; its detail is in the Agent timeline.
type Row =
  | { kind: 'user'; m: MessageDto; answerTo?: string }
  | { kind: 'chief'; m: MessageDto }
  | { kind: 'ask'; m: MessageDto; decisionId: string }
  | { kind: 'trace'; m: MessageDto };

export function rows(state: StateDto): Row[] {
  const replied = new Set(state.messages.flatMap(m => m.kind === 'native_reply' && m.relation?.startsWith('chief-wake:') ? [m.relation.slice(11)] : []));
  const questions = new Map(state.messages.filter(m => m.id.startsWith('outbox:decision:')).map(m => [m.id.slice(16), m.body.split('\n')[0]!]));
  const out: Row[] = [];
  for (const m of state.messages) {
    if (m.kind === 'native_input' || m.kind === 'terminal_output') continue;
    if (m.id.startsWith('outbox:decision:')) out.push({ kind: 'ask', m, decisionId: m.id.slice(16) });
    else if (m.id.startsWith('outbox:answer:')) out.push({ kind: 'user', m, answerTo: questions.get(m.id.slice(14)) ?? '' });
    else if (m.kind === 'human_input') out.push({ kind: 'user', m });
    else if (m.kind === 'native_reply' && m.speaker === 'Chief') out.push({ kind: 'chief', m });
    // A wake record duplicates the Chief's own reply to that wake; keep it only when no reply exists.
    else if (m.id.startsWith('outbox:wake:')) { if (!replied.has(m.id.slice(12))) out.push({ kind: 'chief', m }); }
    else out.push({ kind: 'trace', m });
  }
  return out;
}

export function Chat() {
  const { state } = useChief();
  const followNext = useRef(false);
  return (
    <div className="ct-chat">
      <MessageList items={rows(state)} followNext={followNext} />
      <Composer onSent={() => { followNext.current = true; }} />
    </div>
  );
}

function MessageList({ items, followNext }: { items: Row[]; followNext: { current: boolean } }) {
  const list = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const [unseen, setUnseen] = useState(false);
  const { route, go } = useChief();
  const lastId = items.at(-1)?.m.id;

  useLayoutEffect(() => {
    const el = list.current;
    if (!el || route.focus) return;
    if (atBottom.current || followNext.current) {
      followNext.current = false;
      el.scrollTop = el.scrollHeight;
      setUnseen(false);
    } else setUnseen(true);
  }, [lastId, followNext, route.focus]);

  useEffect(() => {
    if (!route.focus) return;
    const card = list.current?.querySelector<HTMLElement>(`[data-ask="${CSS.escape(route.focus)}"]`);
    if (!card) return;
    card.scrollIntoView({ block: 'center' });
    card.focus({ preventScroll: true });
    const timer = setTimeout(() => go({ focus: null }), 1600);
    return () => clearTimeout(timer);
  }, [route.focus]); // eslint-disable-line react-hooks/exhaustive-deps

  function onScroll() {
    const el = list.current!;
    atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 32;
    if (atBottom.current) setUnseen(false);
  }

  let day = '';
  return (
    <div className="ct-messages-wrap">
      <div className="ct-messages" ref={list} onScroll={onScroll} tabIndex={0} role="log" aria-label="对话">
        {items.length ? items.map(item => {
          const d = formatDay(item.m.created);
          const divider = d !== day ? <div className="ct-day" key={'day' + d}>{d}</div> : null;
          day = d;
          return [divider, <Item key={item.m.id} item={item} />];
        }) : <p className="ct-blank">从讨论开始。Chief 会读取你关联的方案和上下文，必要时再组织 Agent。</p>}
      </div>
      {unseen ? (
        <button type="button" className="ct-pill" onClick={() => { list.current!.scrollTop = list.current!.scrollHeight; }}>
          <ArrowDown size={14} aria-hidden /> 新消息
        </button>
      ) : null}
    </div>
  );
}

const RECEIPT: Record<string, string> = {
  queued: 'Chief 待读取', not_queued: '未入队', delivered: 'Chief 已收到', processed: 'Chief 已处理', replied: 'Chief 已回复',
};

function Item({ item }: { item: Row }) {
  const { state } = useChief();
  const m = item.m;
  if (item.kind === 'trace') {
    const who = m.kind === 'dispatch' ? `${m.speaker === 'Human' ? '我' : 'Chief'} → ${m.todoId ?? m.target}` : speakerText(m.displayName ?? m.speaker);
    return (
      <details className="ct-trace" data-kind={m.kind}>
        <summary>
          <span className="ct-trace-who">{who}</span>
          <span className="ct-trace-text">{recordText(m).split('\n')[0]}</span>
          {m.state ? <span className="ct-meta">{label(m.state)}</span> : null}
          <time className="ct-meta">{formatClock(m.created)}</time>
        </summary>
        <Markdown text={m.body} />
        {m.source ? <p className="ct-meta">来源：{m.source}</p> : null}
      </details>
    );
  }
  if (item.kind === 'ask') return <AskCard message={m} decisionId={item.decisionId} />;
  const user = item.kind === 'user';
  const handoff = user && m.body.startsWith('[Handoff ');
  return (
    <article className="ct-msg" data-own={user || undefined} aria-label={user ? '我的消息' : 'Chief 的消息'}>
      <div className="ct-avatar" data-role={user ? 'user' : 'chief'} aria-hidden>{user ? '我' : 'C'}</div>
      <div className="ct-bubble">
        <header>
          <span>{user ? '我' : 'Chief'}</span>
          {handoff ? <span className="ct-chip">交办 · {state.thread.source ?? '外部会话'}</span> : null}
          <time className="ct-meta">{formatClock(m.created)}</time>
          {user && m.state ? <span className="ct-receipt" data-state={m.state}>{RECEIPT[m.state] ?? label(m.state)}</span> : null}
        </header>
        {item.kind === 'user' && item.answerTo !== undefined ? <p className="ct-meta">答复：{item.answerTo}</p> : null}
        <Markdown text={m.body} />
      </div>
    </article>
  );
}

type SendStatus = { kind: 'sending' } | SendOutcome | null;

const PROMPT_TEXT: Record<string, string> = {
  hooks_review: '在等你复核 codex hooks（Hooks need review）',
  update: '停在 codex 更新提示（Update available）',
  directory_trust: '在等你确认是否信任此目录',
};

function readStart(store: DraftStore, key: string): ChiefStart | null {
  try {
    return JSON.parse(store.get(key) ?? 'null') as ChiefStart | null;
  } catch {
    return null;
  }
}

// The blocker names the terminal and where it is shown; Chief Time never answers a native dialog for the user.
function startText(s: ChiefStart): string {
  if (s.state === 'waiting_for_native_readiness' && s.address) {
    const what = (s.prompt && PROMPT_TEXT[s.prompt]) || '尚未就绪';
    const where = s.herdr?.state === 'labelled' ? `在 Herdr 的 ${s.herdr.space} 中打开它` : `用 hc 打开 ${s.address}`;
    return `Chief 未就绪：终端 ${s.address} ${what}。请${where}处理，再点「重新检查」；草稿已保留，就绪后发送。`;
  }
  return `Chief 未就绪：${label(s.state)}${s.reason ? ' · ' + s.reason : ''}。草稿已保留。`;
}

function Composer({ onSent }: { onSent: () => void }) {
  const { api, draftStore, state, refresh } = useChief();
  const profileId = state.served.profileId;
  const recipient = '@chief';
  const pKey = pendingKey(profileId, recipient);
  const [body, setBody] = useState(() => draftStore.get(draftKey(profileId, recipient)) ?? '');
  const [pending, setPending] = useState(() => readPending(draftStore, pKey));
  const [status, setStatus] = useState<SendStatus>(null);
  const [attach, setAttach] = useState<string | null>(null);

  function edit(value: string) {
    setBody(value);
    if (value) draftStore.set(draftKey(profileId, recipient), value);
    else draftStore.remove(draftKey(profileId, recipient));
  }

  async function attempt(input: PostMessageInput) {
    setPending(input);
    setStatus({ kind: 'sending' });
    onSent();
    const outcome = await deliver(api, draftStore, pKey, input);
    setStatus(outcome);
    if (outcome.kind !== 'unknown') setPending(null);
    if (outcome.kind === 'sent') {
      draftStore.remove(draftKey(profileId, input.recipient));
      setBody(current => (current === input.body ? '' : current));
    }
    refresh();
  }

  const frozen = state.profile.frozen;
  const bound = state.members.some(member => member.role === 'chief');
  const sKey = startKey(profileId);
  const [start, setStart] = useState<ChiefStart | null>(() => readStart(draftStore, sKey));
  const [starting, setStarting] = useState(false);

  // The core accepts input only once a Chief is bound, so an unbound Thread starts it first and keeps the draft otherwise.
  async function startChief(): Promise<boolean> {
    setStarting(true);
    try {
      const r = await api.startChief();
      setStart(r);
      const ready = r.state === 'started' || r.state === 'running';
      if (ready) draftStore.remove(sKey);
      else draftStore.set(sKey, JSON.stringify(r));
      return ready;
    } catch (failure) {
      setStart({ state: 'failed', reason: ERROR_TEXT[errorCode(failure)] });
      return false;
    } finally {
      setStarting(false);
      refresh();
    }
  }

  async function send() {
    if (!body.trim() || pending || starting || status?.kind === 'sending') return;
    if (!bound && !(await startChief())) return;
    void attempt({ recipient, body, messageId: newMessageId() });
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      void send();
    }
  }

  return (
    <form className="ct-composer" onSubmit={e => { e.preventDefault(); void send(); }}>
      {!bound && !frozen ? (
        <div className="ct-notice" role="status">
          <span>{start ? startText(start) : `Chief 未就绪（${label(state.profile.health)}）。发送时会先启动 Chief。`}</span>
          <button type="button" className="ct-button" onClick={() => void (body.trim() ? send() : startChief())} disabled={starting}>
            <RotateCw size={14} aria-hidden /> {starting ? '检查中…' : start ? '重新检查' : '启动 Chief'}
          </button>
        </div>
      ) : null}
      <SendNotice status={status} pending={pending} onRetry={() => pending && attempt(pending)}
        onDiscard={() => { draftStore.remove(pKey); setPending(null); setStatus(null); }} />
      {attach !== null ? <AttachInput value={attach} onChange={setAttach} onDone={() => { setAttach(null); refresh(); }} /> : null}
      <textarea className="ct-textarea" value={body} onChange={e => edit(e.target.value)} onKeyDown={onKeyDown} rows={2}
        placeholder={frozen ? 'Profile 已冻结' : '与 Chief 沟通、补充要求或回复处理意见…'} aria-label="发给 Chief 的消息" disabled={frozen} />
      <div className="ct-row">
        <button type="button" className="ct-icon-button" aria-label="关联文件或链接" title="关联文件或链接" onClick={() => setAttach('')}>
          <Paperclip size={16} aria-hidden />
        </button>
        <span className="ct-meta ct-grow">Ctrl/⌘ + Enter 发送</span>
        <button type="submit" className="ct-send" aria-label="发送" disabled={frozen || starting || !body.trim() || !!pending || status?.kind === 'sending'}>
          <ArrowUp size={16} aria-hidden />
        </button>
      </div>
    </form>
  );
}

function AttachInput({ value, onChange, onDone }: { value: string; onChange: (v: string) => void; onDone: () => void }) {
  const { api } = useChief();
  const [error, setError] = useState('');
  async function add() {
    const v = value.trim();
    try {
      await api.addArtifact(/^https?:\/\//.test(v) ? { path: '', url: v, title: '' } : { path: v, url: '', title: '' });
      onDone();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    }
  }
  return (
    <div className="ct-attach">
      <input autoFocus value={value} onChange={e => onChange(e.target.value)} placeholder="本机文件绝对路径或 http(s) 链接" aria-label="关联文件或链接"
        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); void add(); } if (e.key === 'Escape') onDone(); }} />
      <button type="button" className="ct-button" onClick={add} disabled={!value.trim()}>关联</button>
      <button type="button" className="ct-button" onClick={onDone}>取消</button>
      {error ? <p className="ct-error" role="alert">{error}</p> : null}
    </div>
  );
}

function SendNotice({ status, pending, onRetry, onDiscard }: {
  status: SendStatus; pending: PostMessageInput | null; onRetry: () => void; onDiscard: () => void;
}) {
  if (status?.kind === 'sending') return <p className="ct-notice" role="status">提交中…</p>;
  if (status?.kind === 'conflict') return <p className="ct-error" role="alert">服务拒绝了这条消息（{status.message}）。文本保留在草稿中。</p>;
  if (status?.kind === 'rejected') return <p className="ct-error" role="alert">未发送：{ERROR_TEXT[status.code]}（{status.message}）文本保留在草稿中。</p>;
  if (!pending) return null;
  const reason = status?.kind !== 'unknown' ? '上一次发送没有得到回应。' : status.code === 'unknown' ? '响应丢失。' : ERROR_TEXT[status.code];
  return (
    <div className="ct-error" role="alert">
      <p>消息待核对：{reason}重试使用同一 ID，不会重复执行。</p>
      <div className="ct-row">
        <button type="button" className="ct-button" onClick={onRetry}><RotateCw size={14} aria-hidden /> 重试同一消息</button>
        <button type="button" className="ct-button" onClick={onDiscard}>放弃</button>
      </div>
    </div>
  );
}
