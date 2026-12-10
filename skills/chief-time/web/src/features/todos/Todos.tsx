import type { TodoDto } from '../../api/types.ts';
import { Empty, label, Tag, type Tone } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';

export const STATUS_TONE: Record<TodoDto['status'], Tone> = {
  pending: 'neutral', active: 'input', reviewing: 'model', blocked: 'warn', completed: 'success', cancelled: 'neutral',
};

export function Todos({ selected, onOpen }: { selected: string | null; onOpen: (id: string) => void }) {
  const { state } = useChief();
  const rook = state.todos.filter(t => t.rook);
  const unlinked = state.todos.filter(t => !t.rook && !t.localOnly);
  const history = state.todos.filter(t => t.localOnly);
  if (!state.todos.length) return <Empty>这个 Goal 还没有 Todo。</Empty>;
  return (
    <div className="ct-scroll">
      <TodoGroup title="Rook 任务" todos={rook} selected={selected} onOpen={onOpen} />
      <TodoGroup title={'本地 Todo'} todos={unlinked} selected={selected} onOpen={onOpen} />
      <TodoGroup title="本地历史（不是 Rook 任务）" todos={history} selected={selected} onOpen={onOpen} />
    </div>
  );
}

function TodoGroup({ title, todos, selected, onOpen }: { title: string; todos: TodoDto[]; selected: string | null; onOpen: (id: string) => void }) {
  if (!todos.length) return null;
  return (
    <section className="ct-section" aria-label={title}>
      <h3 className="ct-section-title">{title} <span className="ct-meta">{todos.length}</span></h3>
      <ul className="ct-rows">
        {todos.map(t => (
          <li key={t.id}>
            <button type="button" className="ct-row" aria-current={t.id === selected || undefined} onClick={() => onOpen(t.id)} data-history={t.localOnly || undefined}>
              <span className="ct-row-tag">{t.rook ? <Tag tone="input">{t.rook.task}</Tag> : <Tag>{t.localOnly ? '历史' : '本地'}</Tag>}</span>
              <span className="ct-row-main">{t.goal}</span>
              <span className="ct-row-side">
                {t.rook ? <span className="ct-meta">Rook {t.rook.status}{t.rook.fresh ? '' : ' · 已过期'}</span> : null}
                <Tag tone={STATUS_TONE[t.status]}>{label(t.status)}</Tag>
                <span className="ct-meta">{label(t.mode)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
