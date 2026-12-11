import { useEffect, useState } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ApiErrorCode, ArtifactDto, ArtifactReadDto, TodoDto } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { ERROR_TEXT } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { DeliveryFields, reviewState } from '../delivery/Delivery.tsx';

// References only: a file is shown while its bytes still match the digest recorded when it was linked.
export function Artifacts() {
  const { api, state, go } = useChief();
  const [open, setOpen] = useState<number | null>(null);
  const [read, setRead] = useState<ArtifactReadDto | { error: ApiErrorCode } | null>(null);
  useEffect(() => {
    if (open === null) return;
    const abort = new AbortController();
    setRead(null);
    api.getArtifact(open, abort.signal).then(setRead, e => { if (!abort.signal.aborted) setRead({ error: errorCode(e) }); });
    return () => abort.abort();
  }, [api, open]);
  const items = state.thread.artifacts;
  const reviewed = state.todos.filter(t => t.latestReview)
    .sort((a, b) => b.latestReview!.updated - a.latestReview!.updated);
  return (
    <section className="ct-scroll ct-artifacts" aria-label="关键产出">
      <h2 className="ct-h2">交付决定</h2>
      {reviewed.length ? reviewed.map(t => <DeliveryCard key={t.id} todo={t} todos={state.todos} onChat={() => go({ tab: 'chat' })} />)
        : <p className="ct-meta">还没有交付决定。独立评审记录会以完整卡片出现在这里。</p>}
      <h2 className="ct-h2">交付产物与验收证据</h2>
      {!items.length ? <p className="ct-meta">还没有关联的方案或产出。可在对话输入框用 ＋ 关联本机文件或链接。</p> : null}
      {items.map((a, i) => {
        const link = acceptanceLink(a, state.todos);
        return (
          <div key={i} className="ct-card">
            <button type="button" className="ct-link" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}><b>{a.title}</b></button>
            <p className="ct-meta">
              <span className="ct-chip" data-tone={link.tone}>{link.text}</span>
              {' '}{'url' in a ? `${a.url}${a.version ? ' · ' + a.version : ''}` : `${a.path} · sha256 ${a.sha256.slice(0, 12)}… · ${a.size} B`}{a.requests.length ? ' · 来源 ' + a.requests.join('、') : ''}
            </p>
            {open === i ? !read ? <p className="ct-meta">正在读取…</p>
              : 'error' in read ? <p className="ct-error">{ERROR_TEXT[read.error]}</p>
              : read.current === false ? <p className="ct-warn-text">文件已改变或不存在，与关联时的内容不一致；此前记录的验收不能再用于这份内容。</p>
              : read.content !== null ? <div className="ct-artifact"><Markdown text={read.content} /></div>
              : 'url' in a ? <a href={a.url} target="_blank" rel="noreferrer">打开链接</a>
              : <p className="ct-meta">文件过大或不是文本，未在页面中显示。</p> : null}
          </div>
        );
      })}
    </section>
  );
}

// Acceptance is linked only by exact path in recorded evidence plus a current passed review; proximity is never acceptance.
function acceptanceLink(a: ArtifactDto, todos: TodoDto[]): { text: string; tone: string } {
  if (!('path' in a)) return { text: '未关联验收', tone: 'muted' };
  const evidence = todos.filter(t => t.evidence.some(e => e.trim() === a.path));
  if (!evidence.length) return { text: '未关联验收', tone: 'muted' };
  const accepted = evidence.find(t => t.latestReview?.state === 'passed' && t.latestReview.current);
  return accepted
    ? { text: `关联证据 · 独立复审通过 · ${accepted.id}`, tone: 'ok' }
    : { text: '记录证据 · 未独立验收', tone: 'warn' };
}

function DeliveryCard({ todo, todos, onChat }: { todo: TodoDto; todos: TodoDto[]; onChat: () => void }) {
  const status = reviewState(todo.latestReview);
  const review = todo.latestReview!;
  return (
    <article className="ct-card ct-delivery-card" data-tone={status.tone}>
      <header className="ct-delivery-head">
        <b>交付决定 · {todo.id}</b>
        <span className="ct-chip" data-tone={status.tone}>{status.text}</span>
      </header>
      <DeliveryFields todo={todo} todos={todos} />
      {review.messageExcerpt ? (
        <details className="ct-review-body">
          <summary>评审回复{review.messageTruncated ? '（节选）' : ''}</summary>
          <pre>{review.messageExcerpt}</pre>
        </details>
      ) : null}
      <button type="button" className="ct-linklike" onClick={onChat}>在对话中查看 Chief 的交付结论 →</button>
    </article>
  );
}
