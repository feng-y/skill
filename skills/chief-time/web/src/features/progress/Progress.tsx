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
  const { state, go } = useChief();
  const steps = order(state.todos);
  const current = steps.filter(t => t.status === 'active' || t.status === 'reviewing');
  const blocked = steps.filter(t => t.status === 'blocked');
  const pending = steps.filter(t => t.status === 'pending');
  const completed = steps.filter(t => t.status === 'completed');
  const cancelled = steps.filter(t => t.status === 'cancelled');
  const handle = (id: string) => state.thread.agents.find(a => a.id === id)?.handle ?? id;
  const askFor = (t: TodoDto) => state.thread.asks.find(a => a.todoId === t.id);
  const row = (t: TodoDto) => {
    const ask = askFor(t);
    return (
      <div key={t.id} className="ct-step" data-status={t.status}>
        <span className="ct-step-dot" aria-hidden>{STATUS[t.status][0]}</span>
        <div>
          <b>{t.goal}</b>
          <p className="ct-meta">验收：{t.acceptance || '未记录'}</p>
          <p className="ct-meta">
            {[t.workers.map(handle).join('、'), t.status === 'completed' ? t.evidence.length ? '证据：' + t.evidence.join('；') : '未记录证据' : nextActionText(t.nextAction),
              t.unmetDependencies.length ? '等待 ' + t.unmetDependencies.join('、') : ''].filter(Boolean).join(' · ')}
          </p>
          {ask ? (
            <button type="button" className="ct-link" onClick={() => go({ tab: 'chat', focus: ask.id })}>
              打开待决策：{ask.question}
            </button>
          ) : null}
          <p className="ct-meta">{t.id} · 更新于 {formatTime(t.updated)}</p>
        </div>
        <span className="ct-meta">{STATUS[t.status][1]}</span>
      </div>
    );
  };
  const section = (title: string, list: TodoDto[], empty?: string) => list.length || empty ? (
    <>
      <h2 className="ct-h2">{title}</h2>
      {list.length ? list.map(row) : <p className="ct-meta">{empty}</p>}
    </>
  ) : null;
  return (
    <section className="ct-scroll ct-progress" aria-label="进度时间轴">
      <div className="ct-goal">
        <span>目标</span>
        <b>{state.thread.goal || '未记录目标'}</b>
        <small>{state.thread.goal ? '来源：Thread 交接摘要' : '没有目标时不推断计划'}</small>
      </div>
      {steps.length ? (
        <>
          {section('当前里程碑', current, '没有进行中的步骤')}
          {section('阻塞与待决策', blocked)}
          {section('后续里程碑', pending)}
          {section('已完成', completed)}
          {section('已取消', cancelled)}
        </>
      ) : <p className="ct-meta">还没有步骤。Chief 交办 Todo 后会出现在这里。</p>}
    </section>
  );
}
