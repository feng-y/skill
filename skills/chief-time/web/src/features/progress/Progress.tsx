import type { TodoDto } from '../../api/types.ts';
import { formatTime } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { nextActionText } from '../../components/coreText.ts';

const RANK: Record<TodoDto['status'], number> = { completed: 0, cancelled: 0, reviewing: 1, active: 1, blocked: 1, pending: 2 };
const STATUS: Record<TodoDto['status'], [string, string]> = {
  completed: ['●', '完成'], cancelled: ['×', '已取消'], reviewing: ['◉', '验收中'], active: ['◉', '进行中'],
  blocked: ['◉', '等待决定'], pending: ['○', '待执行'],
};

// Steps are the Thread's own Todos: done first, then by dependency depth, so parallel work shares a level. No percentage.
export function order(todos: TodoDto[]): TodoDto[] {
  const byId = new Map(todos.map(t => [t.id, t]));
  const depth = new Map<string, number>();
  const level = (t: TodoDto, seen = new Set<string>()): number => {
    if (RANK[t.status] === 0) return 0;
    if (depth.has(t.id)) return depth.get(t.id)!;
    seen.add(t.id);
    const deps = t.unmetDependencies.map(id => byId.get(id)).filter((d): d is TodoDto => !!d && !seen.has(d.id));
    const d = 1 + Math.max(0, ...deps.map(x => level(x, seen)));
    depth.set(t.id, d);
    return d;
  };
  return [...todos].sort((a, b) => level(a) - level(b) || (level(a) === 0 ? a.updated - b.updated : b.priority - a.priority));
}

export function Progress() {
  const { state } = useChief();
  const steps = order(state.todos);
  const handle = (id: string) => state.thread.agents.find(a => a.id === id)?.handle ?? id;
  const current = steps.filter(t => RANK[t.status] === 1);
  return (
    <section className="ct-scroll ct-progress" aria-label="进度时间轴">
      <h2 className="ct-h2">整体进度</h2>
      <p className="ct-meta">{current.length ? '当前执行：' + current.map(t => t.goal).join('；') : steps.length ? '没有进行中的步骤' : '还没有步骤。Chief 交办 Todo 后会出现在这里。'}</p>
      {steps.map(t => (
        <div key={t.id} className="ct-step" data-status={t.status}>
          <span className="ct-step-dot" aria-hidden>{STATUS[t.status][0]}</span>
          <div>
            <b>{t.goal}</b>
            <p className="ct-meta">
              {[t.workers.map(handle).join('、'), t.status === 'completed' ? t.evidence.length ? '证据：' + t.evidence.join('；') : '' : nextActionText(t.nextAction),
                t.unmetDependencies.length ? '等待 ' + t.unmetDependencies.join('、') : ''].filter(Boolean).join(' · ')}
            </p>
            <p className="ct-meta">{t.id} · 更新于 {formatTime(t.updated)}</p>
          </div>
          <span className="ct-meta">{STATUS[t.status][1]}</span>
        </div>
      ))}
    </section>
  );
}
