import { ChevronRight, X } from 'lucide-react';
import { useEffect } from 'react';
import type { AgentDto, MessageDto } from '../../api/types.ts';
import { ERROR_TEXT, formatClock, label } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { conclusionText, nextActionText, recordText } from '../../components/coreText.ts';

const initials = (handle: string) => handle.replace(/[^A-Za-z0-9]/g, '').slice(0, 2).toUpperCase() || 'AG';

// The right panel lists Agents by the same projection the header counts; Ask actions live only in the Chat.
export function Agents() {
  const { state, route, go } = useChief();
  const { agents, asks, counts } = state.thread;
  const pending = agents.filter(a => a.group === 'pending');
  const active = agents.filter(a => a.group === 'pending' || a.group === 'active');
  const later = agents.filter(a => a.group === 'retiring' || a.group === 'ended');
  const selected = agents.find(a => a.id === route.agent) ?? pending[0] ?? active[0] ?? null;
  const question = (id: string) => asks.find(a => a.id === id)?.question ?? '';
  // The default selection is routed like a click, so its timeline loads in the same snapshot cycle.
  useEffect(() => { if (!route.agent && selected) go({ agent: selected.id }); }, [route.agent, selected?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const focus = (agent: AgentDto, ask = agent.asks[0] ?? null) => go({ agent: agent.id, focus: ask, tab: 'chat', agentsOpen: !narrow() });

  return (
    <aside className="ct-agents" id="ct-agents" aria-label="Agents">
      <header className="ct-agents-head">
        <h2 className="ct-h2">Agents {counts.active}</h2>
        <button type="button" className="ct-icon-button" aria-label="关闭 Agents" onClick={() => go({ agentsOpen: false })}><X size={16} aria-hidden /></button>
      </header>
      {pending.length ? (
        <section className="ct-section" id="ct-pending" aria-label="待处理 Agent">
          <h3>待处理 Agent <span className="ct-pending">{counts.pending}</span></h3>
          {pending.map(a => (
            <div key={a.id} className="ct-agent" data-selected={a.id === selected?.id || undefined}>
              <button type="button" className="ct-agent-main" onClick={() => focus(a)} aria-label={`${a.handle}：前往待确认事项`}>
                <span className="ct-avatar" aria-hidden>{initials(a.handle)}</span>
                <span className="ct-grow">
                  <b>{a.handle}</b> <span className="ct-meta">{a.runtime}</span>
                  <span className="ct-line">{question(a.asks[0]!)}</span>
                </span>
                <ChevronRight size={16} className="ct-pending" aria-hidden />
              </button>
              {a.asks.length > 1 ? (
                <ul className="ct-sub">
                  {a.asks.map(id => <li key={id}><button type="button" className="ct-link" onClick={() => focus(a, id)}>{question(id)}</button></li>)}
                </ul>
              ) : null}
            </div>
          ))}
        </section>
      ) : null}
      <section className="ct-section" aria-label="活跃 Agent">
        <h3>活跃 Agent {active.length}</h3>
        {active.length ? active.map(a => (
          <button key={a.id} type="button" className="ct-agent-row" data-selected={a.id === selected?.id || undefined} onClick={() => go({ agent: a.id })}>
            <b>{a.handle}</b><span className="ct-grow" /><span className="ct-meta">{a.conclusion}</span>
          </button>
        )) : <p className="ct-meta">暂无 Agent。Chief 需要时会组织 Agent。</p>}
      </section>
      {selected ? <AgentDetail agent={selected} /> : null}
      {later.length ? (
        <details className="ct-section">
          <summary>已结束 / 退出中 {later.length}</summary>
          {later.map(a => (
            <button key={a.id + a.updated} type="button" className="ct-agent-row" onClick={() => go({ agent: a.id })}>
              <b>{a.handle}</b><span className="ct-grow" /><span className="ct-meta">{a.group === 'retiring' ? '退出中' : '已结束'}</span>
            </button>
          ))}
        </details>
      ) : null}
    </aside>
  );
}

const narrow = () => typeof window !== 'undefined' && window.matchMedia('(max-width: 900px)').matches;

function AgentDetail({ agent }: { agent: AgentDto }) {
  const { snapshot, state, go } = useChief();
  const loaded = snapshot.agent?.id === agent.id ? snapshot.agent : null;
  return (
    <>
      <section className="ct-section" aria-label="Agent 详情">
        <h3>{agent.handle} · {agent.goal}</h3>
        <p className="ct-meta">Runtime {agent.runtime}　原生状态 {label(agent.nativeStatus)}</p>
        <div className="ct-card">
          <p className="ct-meta">当前管理结论</p>
          <h3 title={agent.conclusion}>{conclusionText(agent.conclusion)}</h3>
          {agent.nextAction ? <p title={agent.nextAction}>下一步：{nextActionText(agent.nextAction)}</p> : null}
          {agent.lastReceipt ? <p className="ct-meta">最近收发：{agent.lastReceipt.kind} · {label(agent.lastReceipt.state)} · {formatClock(agent.lastReceipt.updated)}</p> : null}
          {agent.evidence.length ? <p className="ct-meta">证据：{agent.evidence.join('；')}</p> : null}
          {agent.asks.length ? (
            <button type="button" className="ct-link" onClick={() => go({ agent: agent.id, focus: agent.asks[0]!, tab: 'chat', agentsOpen: !narrow() })}>
              查看待确认事项 ›
            </button>
          ) : null}
        </div>
        <details className="ct-details">
          <summary>Session / Worktree</summary>
          <dl className="ct-meta">
            <dt>地址</dt><dd>{agent.address}</dd>
            <dt>Session</dt><dd>{agent.nativeSession ?? '未观测'}</dd>
            <dt>Worktree</dt><dd>{agent.worktree || '未分配'}</dd>
            <dt>路由</dt><dd>{agent.routeState}</dd>
          </dl>
        </details>
      </section>
      <section className="ct-section" aria-label="Agent 时间轴">
        <h3>Agent 时间轴</h3>
        {!loaded ? <p className="ct-meta">正在读取…</p>
          : 'error' in loaded ? <p className="ct-error">{ERROR_TEXT[loaded.error]}</p>
          : <Timeline events={loaded.data.events} asks={new Set(state.thread.asks.map(a => a.id))} />}
      </section>
    </>
  );
}

function title(e: MessageDto): string {
  if (e.id.startsWith('outbox:decision:')) return 'Chief · 提出决定';
  if (e.id.startsWith('outbox:answer:')) return '我 · 答复';
  if (e.kind === 'dispatch') return (e.speaker === 'Human' ? '我' : 'Chief') + ' → Agent';
  if (e.kind === 'worker_post') return 'Agent · 回报';
  if (e.kind === 'native_reply') return 'Agent · 原生回复';
  if (e.id.startsWith('joined:')) return 'Chief · 绑定 Agent';
  return 'Chief · 管理记录';
}

function Timeline({ events, asks }: { events: MessageDto[]; asks: Set<string> }) {
  const { go } = useChief();
  const visible = events.filter(e => e.kind !== 'native_input' && e.kind !== 'terminal_output').sort((a, b) => b.created - a.created);
  if (!visible.length) return <p className="ct-meta">还没有记录。</p>;
  return (
    <ol className="ct-timeline">
      {visible.map(e => {
        const decision = e.id.startsWith('outbox:decision:') ? e.id.slice(16) : e.id.startsWith('outbox:answer:') ? e.id.slice(14) : null;
        return (
          <li key={e.id} className="ct-event" data-open={decision && asks.has(decision) || undefined}>
            <time className="ct-meta">{formatClock(e.created)}</time>
            <strong>{title(e)}</strong>
            <p className="ct-line" title={e.body}>{recordText(e).split('\n')[0]}</p>
            {e.state ? <span className="ct-meta">{label(e.state)}</span> : null}
            {decision ? <button type="button" className="ct-link" onClick={() => go({ focus: decision, tab: 'chat' })}>查看原始决策 ›</button> : null}
          </li>
        );
      })}
    </ol>
  );
}
