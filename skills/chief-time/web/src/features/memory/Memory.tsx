import { Markdown } from '../../components/Markdown.tsx';
import { Empty, ErrorNote, formatTime, Tag } from '../../components/ui.tsx';
import { useChief, useDetail } from '../../module/context.ts';

export function Memory({ selected }: { selected: string | null }) {
  const { snapshot, go } = useChief();
  const items = snapshot.memory;
  return (
    <div className="ct-split">
      <div className="ct-scroll ct-split-list">
        <p className="ct-meta ct-pad">Memory 只读</p>
        {!items ? <Empty>正在读取 Memory…</Empty> : items.length ? (
          <ul className="ct-rows">{items.map(m => (
            <li key={m.id}>
              <button type="button" className="ct-row" aria-current={m.id === selected || undefined} onClick={() => go(`memory/${m.id}`)}>
                <span className="ct-row-tag"><Tag>{m.kind}</Tag></span>
                <span className="ct-row-main">{m.id}</span>
                <span className="ct-row-side ct-meta">{m.scope} · {formatTime(m.updated)}</span>
              </button>
            </li>
          ))}</ul>
        ) : <Empty>还没有 Memory。</Empty>}
      </div>
      <div className="ct-scroll ct-split-detail">{selected ? <MemoryDetail id={selected} /> : <Empty>选择一条 Memory 查看正文。</Empty>}</div>
    </div>
  );
}

function MemoryDetail({ id }: { id: string }) {
  const detail = useDetail('memory', id);
  if (!detail) return <Empty>正在读取…</Empty>;
  if ('error' in detail) return <ErrorNote code={detail.error} />;
  const item = detail.data;
  return (
    <article className="ct-section" aria-label={`Memory ${item.id}`}>
      <h2 className="ct-h2">{item.id}</h2>
      <p className="ct-meta">{item.kind} · scope {item.scope} · 来源 {item.source} · 更新于 {formatTime(item.updated)}</p>
      <Markdown text={item.body} />
    </article>
  );
}
