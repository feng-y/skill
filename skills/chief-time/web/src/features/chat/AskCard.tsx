import { useState } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ApiErrorCode, MessageDto } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { ERROR_TEXT, formatClock, label } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';

const RECEIPT: Record<string, string> = {
  queued: '已写入，等待 Chief 读取', delivered: 'Chief 已收到', processed: 'Chief 已处理', replied: 'Chief 已回复',
};

// The one actionable surface for an Ask. After an answer the card stays as history: resolved or superseded, never clickable.
export function AskCard({ message, decisionId }: { message: MessageDto; decisionId: string }) {
  const { api, state, route, refresh } = useChief();
  const ask = state.thread.asks.find(a => a.id === decisionId);
  const answer = state.messages.find(m => m.id === 'outbox:answer:' + decisionId);
  const agent = state.thread.agents.find(a => a.id === ask?.agentId);
  const [other, setOther] = useState<string | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [failure, setFailure] = useState<{ code: ApiErrorCode; message: string } | null>(null);
  const [question, ...basis] = message.body.split('\n');

  async function reply(text: string) {
    if (!ask || !text.trim() || sending) return;
    setSending(text);
    setFailure(null);
    try {
      await api.answerDecision({ todoId: ask.todoId, decisionId: ask.id, expectedRevision: ask.revision, answer: text });
      setOther(null);
    } catch (error) {
      setFailure({ code: errorCode(error), message: error instanceof Error ? error.message : String(error) });
    } finally {
      setSending(null);
      refresh();
    }
  }

  const status = answer ? 'resolved' : ask ? 'open' : 'superseded';
  return (
    <article className="ct-msg" aria-label="Chief 的待决事项">
      <div className="ct-avatar" data-role="chief" aria-hidden>C</div>
      <div className="ct-bubble">
        <header><span>Chief</span><time className="ct-meta">{formatClock(message.created)}</time></header>
        <section className="ct-card ct-ask" id={'ask-' + decisionId} data-ask={decisionId} data-status={status}
          data-focused={route.focus === decisionId || undefined} tabIndex={-1}>
          <div className="ct-row">
            {status === 'open' ? <span className="ct-pending">● 待你确认</span>
              : status === 'resolved' ? <span className="ct-done">✓ 已答复</span>
              : <span className="ct-meta">已失效</span>}
            <span className="ct-grow" />
            <span className="ct-meta">{message.todoId}</span>
          </div>
          <h3>{question}</h3>
          {basis.join('\n').trim() ? <Markdown text={basis.join('\n')} /> : null}
          <p className="ct-meta">
            {agent ? `${agent.handle} · ${agent.runtime}` : ask ? 'Thread 级' : ''}{agent || ask ? ' · ' : ''}{formatClock(message.created)}
          </p>
          {status === 'open' ? (
            <>
              <div className="ct-actions">
                {ask!.options.map((o, i) => (
                  <button key={o} type="button" className={i ? 'ct-button' : 'ct-button ct-primary'} disabled={!!sending} onClick={() => reply(o)}>
                    {sending === o ? '提交中…' : o}
                  </button>
                ))}
                {other === null ? <button type="button" className="ct-link" disabled={!!sending} onClick={() => setOther('')}>其他答复</button> : null}
              </div>
              {other !== null ? (
                <form className="ct-other" onSubmit={e => { e.preventDefault(); void reply(other); }}>
                  <textarea autoFocus rows={2} value={other} onChange={e => setOther(e.target.value)} aria-label="其他答复" placeholder="写下你的答复…" />
                  <div className="ct-actions">
                    <button type="submit" className="ct-button ct-primary" disabled={!other.trim() || !!sending}>{sending === other ? '提交中…' : '答复'}</button>
                    <button type="button" className="ct-button" onClick={() => setOther(null)} disabled={!!sending}>取消</button>
                  </div>
                </form>
              ) : null}
              {failure ? (
                <p className="ct-error" role="alert">
                  {failure.code === 'unknown' || failure.code === 'unavailable'
                    ? '答复结果待核对：视图已重新读取。若卡片仍待确认，可以再次答复。'
                    : ERROR_TEXT[failure.code]}
                  <span className="ct-meta">（{failure.message}）</span>
                </p>
              ) : null}
            </>
          ) : answer ? (
            <p className="ct-answer">
              我的答复：<b>{answer.body}</b>
              <span className="ct-receipt" data-state={answer.state ?? undefined}>{RECEIPT[answer.state ?? ''] ?? label(answer.state ?? 'unknown')}</span>
            </p>
          ) : <p className="ct-meta">此事项已由后续变更取代，无需处理。</p>}
        </section>
      </div>
    </article>
  );
}
