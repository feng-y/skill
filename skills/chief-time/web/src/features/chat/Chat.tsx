import { ArrowDown, RotateCw, Send, X } from 'lucide-react';
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import type { MessageDto, MessageKind, PostMessageInput } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { CopyButton, Empty, ERROR_TEXT, formatTime, label, Tag, type Tone } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { deliver, draftKey, newMessageId, pendingKey, readPending, type SendOutcome } from '../../module/send.ts';

const KIND: Record<MessageKind, { label: string; tone: Tone }> = {
  human_input: { label: '用户输入', tone: 'input' },
  native_input: { label: '原生输入', tone: 'input' },
  dispatch: { label: '定向指令', tone: 'model' },
  worker_post: { label: 'Worker 主动消息', tone: 'model' },
  native_reply: { label: '原生回复', tone: 'model' },
  terminal_output: { label: '原始输出', tone: 'tool' },
  decision: { label: '决策', tone: 'warn' },
  management_record: { label: '管理记录', tone: 'neutral' },
};
const ALARMING_STATES = new Set(['unknown', 'failed', 'error']);
// The core labels a Worker post with its kind in `source`.
const URGENT_SOURCES = new Set(['worker post / help', 'worker post / decision', 'worker post / review']);
const STATE_TONE: Record<string, Tone> = { unknown: 'danger', failed: 'danger', error: 'danger', replied: 'success', delivered: 'success' };

export function Chat() {
  const { state, filters, setFilters } = useChief();
  const followNext = useRef(false);
  const todos = state.todos;
  return (
    <div className="ct-chat">
      <div className="ct-toolbar" role="group" aria-label="消息筛选">
        <label className="ct-inline">
          <span className="ct-label">Todo</span>
          <select className="ct-select" value={filters.todo ?? ''} onChange={e => setFilters({ ...filters, todo: e.target.value || undefined })}>
            <option value="">全部消息</option>
            {todos.map(t => <option key={t.id} value={t.id}>{t.rook?.task ?? t.id}: {t.goal}</option>)}
          </select>
        </label>
        {filters.thread ? (
          <span className="ct-chip">
            线程 {filters.thread}
            <button type="button" className="ct-icon-button" aria-label="返回 Goal 群聊" onClick={() => setFilters({ ...filters, thread: undefined })}><X size={12} aria-hidden /></button>
          </span>
        ) : null}
        <button type="button" className="ct-toggle" aria-pressed={!!filters.includePatrol}
          onClick={() => setFilters({ ...filters, includePatrol: !filters.includePatrol })}>
          {filters.includePatrol ? `包含 ${state.patrolCount} 条巡检记录` : `已过滤 ${state.patrolCount} 条无变化巡检`}
        </button>
      </div>
      <MessageList messages={state.messages} followNext={followNext} />
      <Composer onSent={() => { followNext.current = true; }} />
    </div>
  );
}

function MessageList({ messages, followNext }: { messages: MessageDto[]; followNext: { current: boolean } }) {
  const list = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const [unseen, setUnseen] = useState(false);
  const lastId = messages.at(-1)?.id;

  useLayoutEffect(() => {
    const el = list.current;
    if (!el) return;
    if (atBottom.current || followNext.current) {
      followNext.current = false;
      el.scrollTop = el.scrollHeight;
      setUnseen(false);
    } else setUnseen(true);
  }, [lastId, followNext]);

  // A banner or a narrower layout shrinks the list without a scroll event; stay pinned if we were at the bottom.
  useEffect(() => {
    const el = list.current;
    if (!el) return;
    const observer = new ResizeObserver(() => { if (atBottom.current) el.scrollTop = el.scrollHeight; });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  function onScroll() {
    const el = list.current!;
    atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 32;
    if (atBottom.current) setUnseen(false);
  }

  return (
    <div className="ct-messages-wrap">
      <div className="ct-messages" ref={list} onScroll={onScroll} tabIndex={0} role="log" aria-label="群聊消息">
        {messages.length ? messages.map(m => <Message key={m.id} message={m} />) : <Empty>暂无消息。可以在下方给 Chief 留言。</Empty>}
      </div>
      {unseen ? (
        <button type="button" className="ct-pill" onClick={() => { list.current!.scrollTop = list.current!.scrollHeight; }}>
          <ArrowDown size={14} aria-hidden /> 新消息
        </button>
      ) : null}
    </div>
  );
}

function Message({ message }: { message: MessageDto }) {
  const { state, filters, setFilters, go } = useChief();
  const kind = KIND[message.kind];
  const speaker = message.kind === 'human_input' ? '你' : message.displayName ?? message.speaker;
  const emphasis = message.kind === 'decision' || ALARMING_STATES.has(message.state ?? '') || URGENT_SOURCES.has(message.source ?? '');
  const todo = message.todoId ? state.todos.find(t => t.id === message.todoId) : undefined;
  const lines = message.body.split('\n').length;
  return (
    <article className="ct-msg" data-own={message.kind === 'human_input' || undefined} data-emphasis={emphasis || undefined} aria-label={`${speaker} 的${kind.label}`}>
      <header className="ct-msg-head">
        <Tag tone={kind.tone}>{kind.label}</Tag>
        <span className="ct-msg-speaker">{speaker}{message.target ? <span className="ct-meta"> → {message.target}</span> : null}</span>
        <time className="ct-meta">{formatTime(message.created)}</time>
        {message.state ? <Tag tone={STATE_TONE[message.state] ?? 'neutral'}>{label(message.state)}</Tag> : null}
        {todo ? <button type="button" className="ct-link-button" onClick={() => go(`todos/${todo.id}`)}>{todo.rook?.task ?? todo.id}</button> : null}
        {message.threadId && filters.thread !== message.threadId ? (
          <button type="button" className="ct-link-button" onClick={() => setFilters({ ...filters, thread: message.threadId! })}>查看线程</button>
        ) : null}
        <span className="ct-msg-actions"><CopyButton text={message.body} label="复制消息" /></span>
      </header>
      {message.kind === 'terminal_output' ? (
        <details className="ct-raw">
          <summary>原始终端输出（非正式回复） · {lines} 行</summary>
          <pre>{message.body}</pre>
        </details>
      ) : <Markdown text={message.body} />}
    </article>
  );
}

type SendStatus = { kind: 'sending' } | SendOutcome | null;

function Composer({ onSent }: { onSent: () => void }) {
  const { api, draftStore, state, refresh } = useChief();
  const profileId = state.served.profileId;
  const recipient = '@chief';
  const [body, setBody] = useState(() => draftStore.get(draftKey(profileId, '@chief')) ?? '');
  const [pending, setPending] = useState(() => readPending(draftStore, pendingKey(profileId, '@chief')));
  const [status, setStatus] = useState<SendStatus>(null);
  const pKey = pendingKey(profileId, recipient);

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

  function send() {
    if (!body.trim() || pending || status?.kind === 'sending') return;
    void attempt({ recipient, body, messageId: newMessageId() });
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      send();
    }
  }

  const frozen = state.profile.frozen;
  const bound = state.members.some(member => member.role === 'chief');
  const unavailable = frozen || !bound;
  return (
    <form className="ct-composer" onSubmit={e => { e.preventDefault(); send(); }}>
      <SendNotice status={status} pending={pending} onRetry={() => pending && attempt(pending)}
        onDiscard={() => { draftStore.remove(pKey); setPending(null); setStatus(null); }} />
      <div className="ct-composer-row">
        <span className="ct-label">发送至 @Chief</span>
        <span className="ct-meta">{frozen ? 'Profile 已冻结' : !bound ? '启动 Chief 后可发送消息' : 'Ctrl/⌘ + Enter 发送'}</span>
      </div>
      <div className="ct-composer-row">
        <textarea className="ct-textarea" value={body} onChange={e => edit(e.target.value)} onKeyDown={onKeyDown} rows={3}
          placeholder="给 Chief 的补充说明…" aria-label="消息" disabled={unavailable} />
        <button type="submit" className="ct-button" data-primary disabled={unavailable || !body.trim() || !!pending || status?.kind === 'sending'}>
          <Send size={14} aria-hidden /> 发送
        </button>
      </div>
    </form>
  );
}

function SendNotice({ status, pending, onRetry, onDiscard }: {
  status: SendStatus; pending: PostMessageInput | null; onRetry: () => void; onDiscard: () => void;
}) {
  if (status?.kind === 'sending') return <p className="ct-notice" role="status">提交中… {pending?.messageId.slice(0, 8)}</p>;
  if (status?.kind === 'sent') {
    return <p className="ct-notice" role="status">消息 {status.messageId.slice(0, 8)}：<strong>{label(status.state)}</strong>。时间线会更新消息处理状态。</p>;
  }
  if (status?.kind === 'conflict') return <p className="ct-error" role="alert"><strong>冲突：</strong>服务拒绝了这条消息（{status.message}）。文本保留在草稿中，核对后可作为新消息发送。</p>;
  if (status?.kind === 'rejected') return <p className="ct-error" role="alert"><strong>未发送：</strong>{ERROR_TEXT[status.code]}（{status.message}）文本保留在草稿中。</p>;
  if (!pending) return null;
  const reason = status?.kind !== 'unknown' ? '上一次发送没有得到回应。' : status.code === 'unknown' ? '响应丢失。' : ERROR_TEXT[status.code];
  return (
    <div className="ct-error" role="alert">
      <p><strong>待核对</strong>：消息 {pending.messageId.slice(0, 8)}，{reason}重试使用同一 ID，服务不会重复执行。</p>
      <div className="ct-actions">
        <button type="button" className="ct-button" onClick={onRetry}><RotateCw size={14} aria-hidden /> 重试同一消息</button>
        <button type="button" className="ct-button" onClick={onDiscard}>放弃此消息 ID</button>
      </div>
    </div>
  );
}
