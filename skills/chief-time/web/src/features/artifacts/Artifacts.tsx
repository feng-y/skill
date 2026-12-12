import { useEffect, useState } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ApiErrorCode, ArtifactDto, ArtifactReadDto, TodoDto } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { ERROR_TEXT } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { DeliveryFields, reviewState } from '../delivery/Delivery.tsx';

const CATEGORY: Record<string, string> = {
  design: '方案', code: '代码', review: '评审', backtest: '回测',
  report: '报告', screenshot: '截图', other: '其他',
};

// References only: SQLite owns the artifact and its pinned versions; thread.json is only a cache.
export function Artifacts() {
  const { api, state, go, route } = useChief();
  const [open, setOpen] = useState<{ id: string; versionId: string } | null>(() => route.artifact ?? null);
  const [read, setRead] = useState<ArtifactReadDto | { error: ApiErrorCode } | null>(null);
  const [task, setTask] = useState('all');
  const [category, setCategory] = useState('all');
  // The Ask or management record names the exact version; open it rather than the latest.
  useEffect(() => { if (route.artifact) setOpen(route.artifact); }, [route.artifact?.id, route.artifact?.versionId]);
  useEffect(() => {
    if (!open) return;
    document.getElementById('artifact-' + open.id)?.scrollIntoView({ block: 'nearest' });
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const abort = new AbortController();
    setRead(null);
    api.getArtifact(open.id, open.versionId, abort.signal).then(setRead, e => { if (!abort.signal.aborted) setRead({ error: errorCode(e) }); });
    return () => abort.abort();
  }, [api, open]);
  const all = state.thread.artifacts;
  const items = all.filter(a => (task === 'all' || a.taskId === task) && (category === 'all' || (a.category ?? 'other') === category));
  const tasks = [...new Set(all.map(a => a.taskId).filter((x): x is string => !!x))];
  const reviewed = state.todos.filter(t => t.latestReview)
    .sort((a, b) => b.latestReview!.updated - a.latestReview!.updated);
  return (
    <section className="ct-scroll ct-artifacts" aria-label="关键产出">
      <h2 className="ct-h2">交付决定</h2>
      {reviewed.length ? reviewed.map(t => <DeliveryCard key={t.id} todo={t} todos={state.todos} onChat={() => go({ tab: 'chat' })} />)
        : <p className="ct-meta">还没有交付决定。独立评审记录会以完整卡片出现在这里。</p>}
      <h2 className="ct-h2">交付产物与验收证据</h2>
      {route.artifact && route.artifactFrom ? (
        <div className="ct-row">
          <button type="button" className="ct-button" onClick={() => route.artifactFrom === 'ask'
            ? go({ tab: 'chat', focus: route.artifactReturnAsk ?? null, artifact: null, artifactFrom: null, artifactReturnAsk: null })
            : go({ tab: 'management', artifact: null, artifactFrom: null })}>
            ← {route.artifactFrom === 'ask' ? '返回原 Ask' : '返回管理记录'}
          </button>
        </div>
      ) : null}
      {!all.length ? <p className="ct-meta">还没有关联的方案或产出。可在对话输入框用 ＋ 关联本机文件或链接。</p> : null}
      {all.length ? (
        <div className="ct-filter ct-artifact-filters" role="group" aria-label="产物筛选">
          <select aria-label="按任务筛选" value={task} onChange={e => setTask(e.target.value)}>
            <option value="all">全部任务</option>
            {tasks.map(id => <option key={id} value={id}>{id}</option>)}
          </select>
          <button type="button" aria-pressed={category === 'all'} onClick={() => setCategory('all')}>全部类别</button>
          {Object.entries(CATEGORY).map(([key, name]) => (
            <button key={key} type="button" aria-pressed={category === key} onClick={() => setCategory(key)}>{name}</button>
          ))}
        </div>
      ) : null}
      {all.length && !items.length ? <p className="ct-meta">当前组合没有产物。</p> : null}
      {items.map(a => {
        const id = a.id ?? '';
        const versionId = a.versionId ?? '';
        // The list entry reports the latest version; an Ask or record can open an earlier one.
        const expanded = !!id && open?.id === id;
        // A thread-only citation has no SQLite row; the legacy bare index is its read address.
        const target = id ? { id, versionId } : { id: String(all.indexOf(a)), versionId: '' };
        return (
          <div key={(a.versionId ?? ('path' in a ? a.path : a.url)) + a.title} id={'artifact-' + (id || String(all.indexOf(a)))}
            className="ct-card" data-artifact-state={a.state ?? 'current'}>
            <button type="button" className="ct-link" aria-expanded={expanded}
              onClick={() => {
                setOpen(expanded ? null : target);
                if (!expanded) go({ artifact: null, artifactFrom: null, artifactReturnAsk: null });
              }}><b>{a.title}</b></button>
            <p className="ct-meta">
              <span className="ct-chip" data-tone={stateTone(a.state)}>{stateText(a.state)}</span>
              <span className="ct-chip">{CATEGORY[a.category ?? 'other'] ?? a.category}</span>
              {' '}{'url' in a ? `${a.url}${a.version ? ' · ' + a.version : ''}` : `${a.path} · sha256 ${a.sha256.slice(0, 12)}… · ${a.size} B`}
              {a.requests.length ? ' · 来源 ' + a.requests.join('、') : ''}
              {a.taskId ? ` · ${a.taskId}` : ''}{(() => {
                const shown = expanded && read && !('error' in read) && read.versionId ? read.versionId : versionId;
                return shown ? ` · 版本 ${shown.slice(0, 8)}` : '';
              })()}
            </p>
            {expanded ? !read ? <p className="ct-meta">正在读取…</p>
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

// Green only when a passed review is linked to this exact version. A new version does not inherit it.
function stateText(state?: string): string {
  return ({ verified: '独立复审通过', invalid: '内容已失效', pending: '已登记 · 待独立验收' } as Record<string, string>)[state ?? ''] ?? '未关联验收';
}
function stateTone(state?: string): string {
  return ({ verified: 'ok', invalid: 'warn', pending: 'warn' } as Record<string, string>)[state ?? ''] ?? 'muted';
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
