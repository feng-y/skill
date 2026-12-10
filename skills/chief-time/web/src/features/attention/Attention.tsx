import type { AttentionItem, AttentionKind } from '../../api/types.ts';
import { Empty, formatTime, label, Tag, type Tone } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { DecisionForm } from '../todos/controls.tsx';

// Display order and wording per kind; prepared actions come last because they are normal, not anomalies.
const KINDS: Array<{ kind: AttentionKind; title: string; tone: Tone; note?: string }> = [
  { kind: 'decision', title: '需要你决定', tone: 'warn' },
  { kind: 'review', title: '验收中', tone: 'model', note: '查看 Todo 的验收条件和证据。' },
  { kind: 'worker_help', title: 'Worker 主动消息（求助、决策、评审）', tone: 'warn' },
  { kind: 'action_unknown', title: '待核对', tone: 'danger', note: 'Chief 先读回结果，再决定下一步。' },
  { kind: 'rook_stale', title: 'Rook 观测已过期', tone: 'warn' },
  { kind: 'health', title: 'Chief 状态', tone: 'danger' },
  { kind: 'action_prepared', title: '待发送（正常）', tone: 'neutral', note: '排队或待发送是正常状态，不是异常。' },
];

export function Attention() {
  const { state, go } = useChief();
  const { profile } = state;
  const counts = state.todos.reduce<Record<string, number>>((acc, t) => ({ ...acc, [t.status]: (acc[t.status] ?? 0) + 1 }), {});
  return (
    <div className="ct-scroll">
      <section className="ct-section" aria-label="概览">
        <h2 className="ct-h2">概览</h2>
        <p className="ct-meta">
          Profile {profile.id} · {label(profile.mode)} · {profile.health} · generation {profile.generation} · 最近观测 {formatTime(profile.observedAt)}
          {profile.frozen ? ' · 已冻结：所有修改都会被拒绝' : ''}
        </p>
        <p className="ct-meta">
          {Object.entries(counts).map(([status, n]) => `${label(status)} ${n}`).join(' · ') || '没有 Todo'} · 成员 {state.members.length}
          {state.wake ? ` · 唤醒 ${state.wake.state}` : ''}
        </p>
      </section>
      {state.attention.length ? KINDS.map(group => {
        const items = state.attention.filter(a => a.kind === group.kind);
        if (!items.length) return null;
        return (
          <section key={group.kind} className="ct-section" aria-label={group.title}>
            <h3 className="ct-section-title"><Tag tone={group.tone}>{items.length}</Tag> {group.title}</h3>
            {group.note ? <p className="ct-meta">{group.note}</p> : null}
            <ul className="ct-cards">{items.map(item => <li key={item.sourceId}><AttentionCard item={item} onOpen={id => go(`todos/${id}`)} /></li>)}</ul>
          </section>
        );
      }) : <Empty>没有待处理事项。</Empty>}
    </div>
  );
}

function AttentionCard({ item, onOpen }: { item: AttentionItem; onOpen: (todoId: string) => void }) {
  const { state } = useChief();
  const todo = item.todoId ? state.todos.find(t => t.id === item.todoId) : undefined;
  const answerable = item.kind === 'decision' && todo?.decision ? todo : null; // the form repeats the question
  return (
    <article className="ct-card" data-kind={item.kind}>
      <header className="ct-card-head">
        {answerable ? null : <strong>{item.title}</strong>}
        <span className="ct-meta">{formatTime(item.created)} · {item.sourceId}</span>
      </header>
      {answerable ? null : <p>{item.detail}</p>}
      {todo ? (
        <p className="ct-meta">
          <button type="button" className="ct-link-button" onClick={() => onOpen(todo.id)}>{todo.rook?.task ?? todo.id}</button> {todo.goal}
        </p>
      ) : null}
      {answerable ? <DecisionForm todo={answerable} revision={item.revision ?? answerable.revision} /> : null}
    </article>
  );
}
