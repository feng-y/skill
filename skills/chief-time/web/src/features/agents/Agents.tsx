import { AlertCircle, ExternalLink, History, LocateFixed, LogOut, Users, X } from 'lucide-react';
import { useEffect } from 'react';
import type { AgentDto, MessageDto } from '../../api/types.ts';
import { ERROR_TEXT, formatClock, label } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { nextActionText, recordText, summaryText } from '../../components/coreText.ts';

const initials = (handle: string) => handle.replace(/[^A-Za-z0-9]/g, '').slice(0, 2).toUpperCase() || 'AG';

// The right rail is four collapsible blocks. Ask actions live only in the Chat; every button here locates or explains.
export function Agents({ wide = true }: { wide?: boolean }) {
  const { state, route, go, snapshot } = useChief();
  const { agents, asks, counts } = state.thread;
  const pending = agents.filter(a => a.group === 'pending');
  const active = agents.filter(a => a.group === 'pending' || a.group === 'active');
  const retiring = agents.filter(a => a.group === 'retiring');
  const ended = agents.filter(a => a.group === 'ended');
  const selected = agents.find(a => a.id === route.agent) ?? pending[0] ?? active[0] ?? agents[0] ?? null;
  const question = (id: string) => asks.find(a => a.id === id)?.question ?? '';
  // The Chief's first offered option tells whether this is an approval or a review; no invented category.
  const pendingLabel = (agent: AgentDto) => {
    const first = agent.asks.flatMap(id => asks.find(a => a.id === id)?.options ?? [])[0];
    if (!first) return '待你处理';
    if (/复核|退回|修改/.test(first)) return '待复核';
    if (/批准|通过|授权/.test(first)) return '待批准';
    return '待你处理';
  };
  const focus = (agent: AgentDto, ask: string | null = agent.asks[0] ?? null) =>
    go({ agent: agent.id, focus: ask, tab: 'chat', agentsOpen: wide });
  // The default selection is routed like a click, so its timeline loads in the same snapshot cycle.
  useEffect(() => { if (!route.agent && selected) go({ agent: selected.id }); }, [route.agent, selected?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <aside className="ct-agents" id="ct-agents" aria-label="Agents">
      {!wide ? (
        <header className="ct-agents-head">
          <h2 className="ct-h2">Agents</h2>
          <button type="button" className="ct-icon-button" aria-label="关闭 Agents" onClick={() => go({ agentsOpen: false })}><X size={16} aria-hidden /></button>
        </header>
      ) : null}

      <details className="ct-panel" id="ct-pending" open>
        <summary>
          <span className="ct-panel-title"><AlertCircle size={15} aria-hidden />待处理 Agent</span>
          <span className="ct-panel-count ct-pending">{counts.pending}</span>
        </summary>
        {pending.length ? pending.map(a => (
          <div key={a.id} className="ct-pending-agent" data-selected={a.id === selected?.id || undefined}>
            <div className="ct-agent-head">
              <span className="ct-avatar" aria-hidden>{initials(a.handle)}</span>
              <span className="ct-grow ct-agent-id">
                <b>{a.handle}</b><span className="ct-runtime">{a.runtime}</span>
              </span>
              <span className="ct-tag" data-tone="warn">{pendingLabel(a)}</span>
            </div>
            <p className="ct-agent-brief">{a.conclusion || nextActionText(a.nextAction) || '等待你的答复'}</p>
            {a.asks.length > 1 ? (
              <ul className="ct-ask-links">
                {a.asks.map(id => <li key={id}><button type="button" className="ct-link" onClick={() => focus(a, id)}>{question(id)}</button></li>)}
              </ul>
            ) : null}
            <div className="ct-agent-actions">
              <details className="ct-agent-more">
                <summary>查看详情</summary>
                <dl>
                  <dt>事项</dt><dd>{a.goal || a.todoId}</dd>
                  {a.nextAction ? <><dt>下一步</dt><dd>{nextActionText(a.nextAction)}</dd></> : null}
                  {a.evidence.length ? <><dt>证据</dt><dd>{a.evidence.join('；')}</dd></> : null}
                  {a.lastReceipt ? <><dt>最近收发</dt><dd>{a.lastReceipt.kind} · {label(a.lastReceipt.state)} · {formatClock(a.lastReceipt.updated)}</dd></> : null}
                  <dt>Session</dt><dd>{a.nativeSession ?? '未观测'}</dd>
                  <dt>Worktree</dt><dd>{a.worktree || '未分配'}</dd>
                </dl>
              </details>
              <button type="button" className="ct-button ct-primary ct-locate" onClick={() => focus(a)}>
                <LocateFixed size={14} aria-hidden /> 定位到主对话
              </button>
            </div>
          </div>
        )) : <p className="ct-meta ct-panel-empty">没有待处理 Agent。</p>}
      </details>

      <details className="ct-panel" open>
        <summary>
          <span className="ct-panel-title"><Users size={15} aria-hidden />活跃 Agent</span>
          <span className="ct-panel-count">{counts.active}</span>
        </summary>
        {active.length ? active.map(a => (
          <button key={a.id} type="button" className="ct-agent-row" data-selected={a.id === selected?.id || undefined} onClick={() => go({ agent: a.id })}>
            <span className="ct-avatar" aria-hidden>{initials(a.handle)}</span>
            <span className="ct-grow">
              <span className="ct-agent-id"><b>{a.handle}</b><span className="ct-runtime">{a.runtime}</span></span>
              <span className="ct-agent-brief">{a.conclusion || nextActionText(a.nextAction)}</span>
            </span>
            <span className="ct-tag" data-tone={a.group === 'pending' ? 'warn' : 'neutral'}>{a.group === 'pending' ? '待处理' : '活跃'}</span>
          </button>
        )) : <p className="ct-meta ct-panel-empty">暂无 Agent。Chief 需要时会组织 Agent。</p>}
      </details>

      <details className="ct-panel" open>
        <summary>
          <span className="ct-panel-title"><History size={15} aria-hidden />选中 Agent 时间轴</span>
        </summary>
        {agents.length ? (
          <select className="ct-agent-select" aria-label="选择 Agent" value={selected?.id ?? ''} onChange={e => go({ agent: e.target.value })}>
            {agents.map(a => <option key={a.id} value={a.id}>{a.handle} · {a.runtime} · {a.group === 'pending' ? '待处理' : a.group === 'active' ? '活跃' : a.group === 'retiring' ? '待退出' : '已结束'}</option>)}
          </select>
        ) : <p className="ct-meta ct-panel-empty">暂无 Agent。</p>}
        {selected ? (
          !snapshot?.agent ? <p className="ct-meta ct-panel-empty">正在读取…</p>
            : 'error' in snapshot.agent ? <p className="ct-error">{ERROR_TEXT[snapshot.agent.error]}</p>
            : <Timeline events={snapshot.agent.data.events} asks={new Set(asks.map(a => a.id))} />
        ) : null}
      </details>

      <details className="ct-panel">
        <summary>
          <span className="ct-panel-title"><LogOut size={15} aria-hidden />待退出</span>
          <span className="ct-panel-count">{counts.retiring}</span>
        </summary>
        {retiring.length ? retiring.map(a => (
          <button key={a.id} type="button" className="ct-agent-row" onClick={() => go({ agent: a.id })}>
            <b>{a.handle}</b><span className="ct-grow" /><span className="ct-meta">{a.conclusion || '退出中'}</span>
          </button>
        )) : <p className="ct-meta ct-panel-empty">没有待退出 Agent。</p>}
        {ended.length ? (
          <details className="ct-ended">
            <summary>已结束 {ended.length}</summary>
            {ended.map(a => (
              <button key={a.id + a.updated} type="button" className="ct-agent-row" onClick={() => go({ agent: a.id })}>
                <b>{a.handle}</b><span className="ct-grow" /><span className="ct-meta">{a.conclusion || '已结束'}</span>
              </button>
            ))}
          </details>
        ) : null}
      </details>
    </aside>
  );
}

function title(e: MessageDto): string {
  if (e.id.startsWith('outbox:decision:')) return 'Chief · 提出决定';
  if (e.id.startsWith('outbox:answer:')) return '你 · 答复';
  if (e.kind === 'dispatch') return (e.speaker === 'Human' ? '你' : 'Chief') + ' → Agent';
  if (e.kind === 'worker_post') return 'Agent · 回报';
  if (e.kind === 'native_reply') return 'Agent · 原生回复';
  if (e.id.startsWith('joined:')) return 'Chief · 绑定 Agent';
  return 'Chief · 管理记录';
}

function eventUrls(body: string): string[] {
  const matches = body.match(/https?:\/\/[^\s)\]"'<>]+/g) ?? [];
  return [...new Set(matches)].slice(0, 2).map(url => url.replace(/[.,;]+$/, ''));
}

function Timeline({ events, asks }: { events: MessageDto[]; asks: Set<string> }) {
  const { go } = useChief();
  const visible = events.filter(e => e.kind !== 'native_input' && e.kind !== 'terminal_output').sort((a, b) => a.created - b.created);
  if (!visible.length) return <p className="ct-meta ct-panel-empty">还没有记录。</p>;
  return (
    <ol className="ct-timeline">
      {visible.map(e => {
        const decision = e.id.startsWith('outbox:decision:') ? e.id.slice(16) : e.id.startsWith('outbox:answer:') ? e.id.slice(14) : null;
        const urls = eventUrls(e.body);
        return (
          <li key={e.id} className="ct-event" data-open={decision && asks.has(decision) || undefined}>
            <div className="ct-event-main">
              <time className="ct-event-time">{formatClock(e.created)}</time>
              <div className="ct-event-body">
                <strong>{title(e)}</strong>
                <p className="ct-event-brief" title={recordText(e)}>{summaryText(recordText(e))}</p>
                {decision || urls.length ? (
                  <div className="ct-event-links">
                    {decision ? <button type="button" className="ct-link" onClick={() => go({ focus: decision, tab: 'chat' })}>查看原始决策 ›</button> : null}
                    {urls.map((url, i) => (
                      <a key={url} className="ct-event-link" href={url} target="_blank" rel="noreferrer noopener">
                        <ExternalLink size={12} aria-hidden /> 证据 {i + 1}
                      </a>
                    ))}
                  </div>
                ) : null}
                <details className="ct-event-raw">
                  <summary>技术详情</summary>
                  <pre className="ct-raw">{e.body}</pre>
                </details>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
