import { PanelLeft, PanelRight, RotateCw, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { errorCode } from '../api/error.ts';
import type { ApiErrorCode, StateQuery } from '../api/types.ts';
import { ERROR_TEXT, formatTime, label, Tag } from '../components/ui.tsx';
import { ViewTabs } from '../components/ViewTabs.tsx';
import { Agents } from '../features/agents/Agents.tsx';
import { Attention } from '../features/attention/Attention.tsx';
import { Chat } from '../features/chat/Chat.tsx';
import { Memory } from '../features/memory/Memory.tsx';
import { TodoDetail } from '../features/todos/TodoDetail.tsx';
import { Todos } from '../features/todos/Todos.tsx';
import { ChiefContext, type ChiefContextValue } from './context.ts';
import { loadSnapshot, parseView, pollQuery, type Snapshot } from './load.ts';
import { startPoller, type Poller } from './poller.ts';
import type { ChiefModuleProps, ChiefView } from './types.ts';

const TABS = [
  { value: 'chat', label: '群聊' },
  { value: 'todos', label: 'Todos' },
  { value: 'memory', label: 'Memory' },
] as const;

type Connection =
  | { kind: 'loading' }
  | { kind: 'live' }
  | { kind: 'stale'; code: ApiErrorCode }
  | { kind: 'disconnected'; code: ApiErrorCode }
  | { kind: 'unauthorized' };

export function ChiefModule({ api, draftStore, theme = 'system', view: controlledView, onViewChange, onOpenNativeSession, pollIntervalMs = 4000 }: ChiefModuleProps) {
  const root = useRef<HTMLDivElement>(null);
  const poller = useRef<Poller | null>(null);
  const [ownView, setOwnView] = useState<ChiefView>('chat');
  const view = controlledView ?? ownView;
  const [filters, setFilters] = useState<StateQuery>({ includePatrol: false });
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [failure, setFailure] = useState<ApiErrorCode | null>(null);
  const [panel, setPanel] = useState<'sidebar' | 'inspector' | null>(null);

  const query = useMemo(() => pollQuery(view, filters), [view, filters]);
  const queryKey = JSON.stringify(query);
  useEffect(() => {
    const current = startPoller({
      load: signal => loadSnapshot(api, query, signal),
      intervalMs: pollIntervalMs,
      doc: root.current?.ownerDocument,
      onData: data => { setSnapshot(data); setFailure(null); },
      onError: error => setFailure(errorCode(error)),
    });
    poller.current = current;
    return () => current.stop();
    // queryKey stands in for query: a new object with the same content must not restart polling.
  }, [api, queryKey, pollIntervalMs]);

  const connection: Connection = failure === 'unauthenticated' ? { kind: 'unauthorized' }
    : failure ? (snapshot ? { kind: 'stale', code: failure } : { kind: 'disconnected', code: failure })
    : snapshot ? { kind: 'live' } : { kind: 'loading' };

  function go(next: ChiefView) {
    if (controlledView === undefined) setOwnView(next);
    onViewChange?.(next);
    setPanel(next.startsWith('todos/') ? 'inspector' : null);
  }
  const refresh = () => poller.current?.refresh();

  const { tab, id } = parseView(view);
  let body: ReactNode;
  if (connection.kind === 'unauthorized') {
    body = <StatePanel title="未授权">当前会话未授权。请打开 <code>chief-time serve</code> 新打印的链接。</StatePanel>;
  } else if (!snapshot) {
    body = connection.kind === 'disconnected'
      ? <StatePanel title="连接中断" action={<RetryButton onClick={refresh} />}>{ERROR_TEXT[connection.code]}正在退避重试。</StatePanel>
      : <StatePanel title="正在读取…">正在读取 Chief 状态…</StatePanel>;
  } else {
    const value: ChiefContextValue = {
      api, draftStore, snapshot, state: snapshot.state, view, go, refresh, filters, setFilters, onOpenNativeSession,
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && panel) {
        event.stopPropagation();
        setPanel(null);
      }
    };
    body = (
      <ChiefContext value={value}>
        <div className="ct-body" data-panel={panel ?? undefined} onKeyDown={closeOnEscape}>
          <nav className="ct-sidebar" aria-label="Chief 导航" id="ct-sidebar">
            <PanelClose label="关闭导航" onClose={() => setPanel(null)} />
            <ul className="ct-nav-list">
              <li>
                <button type="button" className="ct-nav-item" aria-current={tab === 'attention' ? 'page' : undefined} onClick={() => go('attention')}>
                  <span className="ct-nav-text">概览 · 待处理</span>
                  {snapshot.state.attention.length ? <span className="ct-count">{snapshot.state.attention.length}</span> : null}
                </button>
              </li>
            </ul>

          </nav>
          <main className="ct-main">
            <ViewTabs label="Chief 视图" idPrefix="ct" items={TABS}
              value={tab === 'chat' || tab === 'todos' || tab === 'memory' ? tab : null} onChange={go} />
            <div className="ct-panel" id="ct-panel" role="tabpanel" aria-labelledby={`ct-tab-${tab}`}>
              {tab === 'chat' ? <Chat />
                : tab === 'todos' ? <Todos selected={id} onOpen={todoId => go(`todos/${todoId}`)} />
                : tab === 'memory' ? <Memory selected={id} />
                : <Attention />}
            </div>
          </main>
          <aside className="ct-inspector" aria-label="详情" id="ct-inspector">
            {tab === 'todos' && id ? <TodoDetail id={id} onClose={() => go('todos')} /> : (
              <>
                <PanelClose label="关闭成员" onClose={() => setPanel(null)} />
                <Agents />
              </>
            )}
          </aside>
        </div>
      </ChiefContext>
    );
  }

  const profile = snapshot?.state.profile;
  return (
    <div data-chief-time="" data-theme={theme} className="ct-root" ref={root}>
      <header className="ct-header">
        <button type="button" className="ct-icon-button ct-narrow-only" aria-label="打开导航" aria-controls="ct-sidebar"
          aria-expanded={panel === 'sidebar'} onClick={() => setPanel(panel === 'sidebar' ? null : 'sidebar')} disabled={!snapshot}>
          <PanelLeft size={18} aria-hidden />
        </button>
        <h1 className="ct-title">Chief Time</h1>
        {profile ? (
          <span className="ct-header-meta">
            <span className="ct-meta ct-ellipsis">{profile.id}</span>
            <Tag tone={profile.mode === 'auto' ? 'success' : 'neutral'}>{label(profile.mode)}</Tag>
            {profile.health !== 'ready' ? <Tag tone="danger">{profile.health}</Tag> : null}
            {profile.frozen ? <Tag tone="warn">已冻结</Tag> : null}
          </span>
        ) : null}
        <span className="ct-freshness" role="status">
          {connection.kind === 'stale' ? <Tag tone="warn">最近读取失败</Tag> : null}
          {snapshot ? <span className="ct-meta">更新于 {formatTime(snapshot.state.served.servedAt)}</span> : null}
        </span>
        <button type="button" className="ct-icon-button ct-narrow-only" aria-label="打开详情" aria-controls="ct-inspector"
          aria-expanded={panel === 'inspector'} onClick={() => setPanel(panel === 'inspector' ? null : 'inspector')} disabled={!snapshot}>
          <PanelRight size={18} aria-hidden />
        </button>
      </header>
      {connection.kind === 'stale' ? (
        <p className="ct-banner" role="alert">
          显示 {formatTime(snapshot?.state.served.servedAt)} 的最后已知状态。最近读取失败：{ERROR_TEXT[connection.code]}正在退避重试。
          <RetryButton onClick={refresh} />
        </p>
      ) : null}
      {body}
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

function PanelClose({ label, onClose }: { label: string; onClose: () => void }) {
  return <button type="button" className="ct-icon-button ct-narrow-only ct-panel-close" aria-label={label} onClick={onClose}><X size={16} aria-hidden /></button>;
}
