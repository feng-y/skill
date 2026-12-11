import { Menu, RotateCw, Users } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { errorCode } from '../api/error.ts';
import type { ApiErrorCode } from '../api/types.ts';
import { ERROR_TEXT, formatTime } from '../components/ui.tsx';
import { Agents } from '../features/agents/Agents.tsx';
import { Artifacts } from '../features/artifacts/Artifacts.tsx';
import { Chat } from '../features/chat/Chat.tsx';
import { Progress } from '../features/progress/Progress.tsx';
import { ChiefContext, type ChiefContextValue } from './context.ts';
import { loadSnapshot, type Snapshot } from './load.ts';
import { startPoller, type Poller } from './poller.ts';
import type { ChiefModuleProps, ThreadRoute, ThreadTab } from './types.ts';

const TABS: { value: ThreadTab; label: string }[] = [
  { value: 'chat', label: '对话' },
  { value: 'progress', label: '进度时间轴' },
  { value: 'artifacts', label: '关键产出' },
];

export function ChiefModule({ api, draftStore, title, theme = 'system', route, onRoute, onState, onOpenRail, pollIntervalMs = 4000 }: ChiefModuleProps) {
  const root = useRef<HTMLDivElement>(null);
  const poller = useRef<Poller | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [failure, setFailure] = useState<ApiErrorCode | null>(null);
  const stateSink = useRef(onState);
  stateSink.current = onState;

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
  return (
    <div data-chief-time="" data-theme={theme} className="ct-root" data-agents={route.agentsOpen || undefined} ref={root}>
      <main className="ct-main">
        <header className="ct-head">
          <div className="ct-row">
            {onOpenRail ? <button type="button" className="ct-icon-button ct-narrow-only" aria-label="打开项目列表" onClick={onOpenRail}><Menu size={18} aria-hidden /></button> : null}
            <h1 className="ct-title"># {thread?.title || title}</h1>
            <button type="button" className="ct-button ct-agents-toggle" aria-pressed={route.agentsOpen} aria-controls="ct-agents"
              onClick={() => go({ agentsOpen: !route.agentsOpen })} disabled={!snapshot}>
              <Users size={15} aria-hidden /> Agents {counts?.active ?? ''}
            </button>
          </div>
          {thread?.conclusion ? <p className="ct-summary ct-conclusion" title={thread.conclusion}>{thread.conclusion}</p> : null}
          {counts ? (
            <div className="ct-counts" data-testid="thread-counts">
              <span>{counts.active} 个活跃 Agent</span>
              {counts.pending ? (
                <button type="button" className="ct-pending-link" onClick={() => go({ agentsOpen: true, tab: 'chat' })}>
                  {counts.pending} 个待处理 Agent ›
                </button>
              ) : <span className="ct-meta">0 个待处理 Agent</span>}
              {counts.threadAsks ? <span className="ct-warn-text">{counts.threadAsks} 个 Thread 级待决</span> : null}
              {failure ? <span className="ct-meta" role="status">最近读取失败，显示 {formatTime(snapshot?.state.served.servedAt)} 的状态</span> : null}
            </div>
          ) : null}
        </header>
        <nav className="ct-tabs" aria-label="Thread 视图">
          {TABS.map(t => (
            <button key={t.value} type="button" aria-current={route.tab === t.value ? 'page' : undefined} onClick={() => go({ tab: t.value })}>{t.label}</button>
          ))}
        </nav>
        {body ?? (
          <ChiefContext value={value!}>
            {route.tab === 'chat' ? <Chat /> : route.tab === 'progress' ? <Progress /> : <Artifacts />}
          </ChiefContext>
        )}
      </main>
      {value && route.agentsOpen ? (
        <ChiefContext value={value}>
          <Agents />
        </ChiefContext>
      ) : null}
    </div>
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
