import { AlertCircle, Clock, History, LogOut, Menu, MessageSquare, MoreHorizontal, RotateCw, Users } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { errorCode } from '../api/error.ts';
import type { ApiErrorCode, TodoDto } from '../api/types.ts';
import { ERROR_TEXT, formatTime } from '../components/ui.tsx';
import { summaryText } from '../components/coreText.ts';
import { Agents } from '../features/agents/Agents.tsx';
import { Artifacts } from '../features/artifacts/Artifacts.tsx';
import { Chat } from '../features/chat/Chat.tsx';
import { Management } from '../features/management/Management.tsx';
import { order, Progress } from '../features/progress/Progress.tsx';
import { ChiefContext, type ChiefContextValue } from './context.ts';
import { loadSnapshot, type Snapshot } from './load.ts';
import { startPoller, type Poller } from './poller.ts';
import type { ChiefModuleProps, ThreadRoute, ThreadTab } from './types.ts';

const TABS: { value: ThreadTab; label: string }[] = [
  { value: 'chat', label: '对话' },
  { value: 'progress', label: '进度时间轴' },
  { value: 'artifacts', label: '关键产出' },
  { value: 'management', label: '管理记录' },
];

// One line of the Chief's own conclusion, with native identifiers removed. Full text stays in the title tooltip.
function brief(text: string): string {
  return summaryText(text);
}

function useWide(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia('(min-width: 901px)').matches);
  useEffect(() => {
    const media = window.matchMedia('(min-width: 901px)');
    const change = () => setWide(media.matches);
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);
  return wide;
}

export function ChiefModule({ api, draftStore, title, theme = 'system', route, onRoute, onState, onOpenRail, pollIntervalMs = 4000 }: ChiefModuleProps) {
  const root = useRef<HTMLDivElement>(null);
  const poller = useRef<Poller | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [failure, setFailure] = useState<ApiErrorCode | null>(null);
  const stateSink = useRef(onState);
  stateSink.current = onState;
  const wide = useWide();

  useEffect(() => {
    const current = startPoller({
      load: signal => loadSnapshot(api, route.agent, signal),
      intervalMs: pollIntervalMs,
      doc: root.current?.ownerDocument,
      onData: data => { setSnapshot(data); setFailure(null); stateSink.current?.(data.state); },
      onError: error => setFailure(errorCode(error)),
    });
    poller.current = current;
    return () => current.stop();
  }, [api, route.agent, pollIntervalMs]);

  const go = (patch: Partial<ThreadRoute>) => onRoute({ ...route, ...patch });
  const refresh = () => poller.current?.refresh();

  let body: ReactNode;
  if (failure === 'unauthenticated') {
    body = <StatePanel title="未登录">请在本机打开 <code>chief-time serve</code> 打印的启动链接登录，然后重新打开此 Thread 链接。</StatePanel>;
  } else if (!snapshot) {
    body = failure
      ? <StatePanel title="连接中断" action={<RetryButton onClick={refresh} />}>{ERROR_TEXT[failure]}正在退避重试。</StatePanel>
      : <StatePanel title="正在读取…">正在读取 Thread…</StatePanel>;
  }

  const thread = snapshot?.state.thread;
  const counts = thread?.counts;
  const value: ChiefContextValue | null = snapshot ? { api, draftStore, snapshot, state: snapshot.state, route, go, refresh } : null;
  const agentsShown = wide || route.agentsOpen;
  return (
    <div data-chief-time="" data-theme={theme} className="ct-root" data-agents={agentsShown || undefined} ref={root}>
      <main className="ct-main">
        <header className="ct-head">
          <div className="ct-head-top">
            {onOpenRail ? <button type="button" className="ct-icon-button ct-narrow-only" aria-label="打开项目列表" onClick={onOpenRail}><Menu size={18} aria-hidden /></button> : null}
            <MessageSquare className="ct-head-icon" size={20} aria-hidden />
            <div className="ct-head-title">
              <h1 className="ct-title">{thread?.title || title}</h1>
              {thread?.conclusion ? <p className="ct-summary" title={thread.conclusion}>{brief(thread.conclusion)}</p> : null}
            </div>
            <details className="ct-more">
              <summary className="ct-icon-button" aria-label="更多操作"><MoreHorizontal size={18} aria-hidden /></summary>
              <div className="ct-more-menu">
                <button type="button" onClick={refresh}><RotateCw size={14} aria-hidden /> 刷新状态</button>
                <button type="button" onClick={() => go({ tab: 'management' })}><History size={14} aria-hidden /> 管理记录</button>
              </div>
            </details>
            {!wide ? (
              <button type="button" className="ct-button ct-agents-toggle" aria-pressed={route.agentsOpen} aria-controls="ct-agents"
                onClick={() => go({ agentsOpen: !route.agentsOpen })} disabled={!snapshot}>
                <Users size={15} aria-hidden /> Agents {counts?.active ?? ''}
              </button>
            ) : null}
          </div>
          {counts ? (
            <div className="ct-stats" data-testid="thread-counts">
              <div className="ct-stat">
                <Users size={16} aria-hidden />
                <div><span>活跃 Agent</span><b>{counts.active}</b></div>
              </div>
              <button type="button" className="ct-stat" data-tone={counts.pending ? 'pending' : undefined}
                onClick={() => go({ tab: 'chat', focus: thread?.asks[0]?.id ?? null, agentsOpen: true })}>
                <AlertCircle size={16} aria-hidden />
                <div><span>待处理 Agent</span><b>{counts.pending}</b></div>
              </button>
              <div className="ct-stat">
                <LogOut size={16} aria-hidden />
                <div><span>待退出</span><b>{counts.retiring}</b></div>
              </div>
              <div className="ct-stat">
                <Clock size={16} aria-hidden />
                <div><span>最近更新</span><b className="ct-stat-when">{formatTime(thread?.updated)}</b></div>
              </div>
            </div>
          ) : null}
        </header>
        <nav className="ct-tabs" aria-label="Thread 视图">
          {TABS.map(t => (
            <button key={t.value} type="button" aria-current={route.tab === t.value ? 'page' : undefined} onClick={() => go({ tab: t.value })}>{t.label}</button>
          ))}
        </nav>
        {value ? <ProgressStrip todos={value.state.todos} go={go} /> : null}
        {body ?? (
          <ChiefContext value={value!}>
            {route.tab === 'chat' ? <Chat /> : route.tab === 'progress' ? <Progress /> : route.tab === 'artifacts' ? <Artifacts /> : <Management />}
          </ChiefContext>
        )}
      </main>
      {value && agentsShown ? (
        <ChiefContext value={value}>
          <Agents wide={wide} />
        </ChiefContext>
      ) : null}
    </div>
  );
}

// The same persisted Todos as the full timeline, compressed into one horizontal strip. No invented stages.
function ProgressStrip({ todos, go }: { todos: TodoDto[]; go: (patch: Partial<ThreadRoute>) => void }) {
  const steps = order(todos);
  const done = steps.filter(t => t.status === 'completed').length;
  const current = steps.find(t => t.status === 'active' || t.status === 'reviewing' || t.status === 'blocked');
  const shown = steps.slice(0, 8);
  return (
    <section className="ct-progress-strip" aria-label="本 Thread 进度">
      <div className="ct-strip-info">
        <b>本 Thread 进度</b>
        <span className="ct-strip-stage">{!steps.length ? '暂无进度' : current ? `当前：${current.goal}` : '没有进行中的步骤'}</span>
        <span className="ct-meta">{steps.length ? `${done}/${steps.length} 已完成` : ''}</span>
        <button type="button" className="ct-link" onClick={() => go({ tab: 'progress' })}>查看完整时间轴</button>
      </div>
      {steps.length ? (
        <div className="ct-strip-track">
          {shown.map((t, i) => (
            <span key={t.id} className="ct-strip-step" data-status={t.status} title={t.goal}>
              <i className="ct-strip-dot" aria-hidden />
              <span className="ct-strip-label">{t.goal}</span>
              {i < shown.length - 1 ? <span className="ct-strip-line" aria-hidden /> : null}
            </span>
          ))}
          {steps.length > shown.length ? <span className="ct-meta">+{steps.length - shown.length}</span> : null}
        </div>
      ) : null}
    </section>
  );
}

function StatePanel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="ct-state" aria-label={title}>
      <h2 className="ct-h2">{title}</h2>
      <p>{children}</p>
      {action}
    </section>
  );
}

function RetryButton({ onClick }: { onClick: () => void }) {
  return <button type="button" className="ct-button" onClick={onClick}><RotateCw size={14} aria-hidden /> 刷新</button>;
}
