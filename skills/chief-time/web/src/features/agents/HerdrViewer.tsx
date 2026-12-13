import { Menu, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { API_BASE } from '../../api/http.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { HerdrMore } from './HerdrMore.tsx';

type Agent = { address: string; app: string; status: string | null; title?: string | null; name?: string | null; cwd?: string | null; managed: boolean };
type NativeEvent = { kind: string; native_id: string; event_id?: string; text: string; timestamp?: string | null; tool?: string; truncated: boolean; is_error?: boolean };
type Snapshot = { agent: Agent; native: { state: string; reason?: string; session?: string };
  events: NativeEvent[]; history_truncated?: boolean; more?: boolean;
  observation?: { resources: string[]; tool_calls: number; tool_results: number; observed_errors: NativeEvent[] } | null;
  pending?: { state: string; screen?: string | null } };

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(API_BASE + '/herdr/' + path, { credentials: 'same-origin', signal, headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error('读取失败 (' + response.status + ')');
  return await response.json() as T;
}

const statuses: Record<string, string> = { idle: '空闲', done: '完成本轮', working: '运行中', running: '运行中', blocked: '等待处理', error: '错误' };
const agentStatus = (s: string | null) => s ? (statuses[s] ?? s) : '未知';
const names: Record<string, string> = { user: '用户', assistant: 'Agent', tool_call: '调用工具', tool_result: '工具结果', boundary: '会话边界', turn_end: '本轮结束', gap: '日志缺口' };

export function HerdrViewer({ onRail }: { onRail: () => void }) {
  const [agents, setAgents] = useState<Agent[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [failure, setFailure] = useState('');
  const [detailError, setDetailError] = useState('');
  const [revision, refresh] = useState(0);
  const [filter, setFilter] = useState('');
  const [needs, setNeeds] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const result = await get<{ agents: Agent[] }>('agents', abort.signal);
        if (!abort.signal.aborted) {
          setAgents(result.agents); setFailure('');
          setSelected(old => result.agents.some(a => a.address === old) ? old : result.agents[0]?.address ?? null);
        }
      } catch (e) { if (!abort.signal.aborted) setFailure(String(e)); }
      if (!abort.signal.aborted) timer = setTimeout(load, 5000);
    }
    void load();
    return () => { abort.abort(); clearTimeout(timer); };
  }, [revision]);
  useEffect(() => {
    setSnapshot(null); setDetailError('');
    if (!selected) return;
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const result = await get<Snapshot>('agents/' + encodeURIComponent(selected!), abort.signal);
        if (!abort.signal.aborted) { setSnapshot(result); setDetailError(''); }
      } catch (e) { if (!abort.signal.aborted) { setSnapshot(null); setDetailError(String(e)); } }
      if (!abort.signal.aborted) timer = setTimeout(load, 5000);
    }
    void load();
    return () => { abort.abort(); clearTimeout(timer); };
  }, [selected, revision]);
  const waiting = (agents ?? []).filter(a => ['blocked','waiting','needs_input','attention'].includes(a.status ?? ''));
  const visible = (needs ? waiting : agents ?? []).filter(a => [a.address, a.app, a.title, a.name, a.cwd].some(v => v?.toLowerCase().includes(filter.toLowerCase())));
  const shown = snapshot?.agent.address === selected ? snapshot : null;
  return (
    <main className="herdr-viewer">
      <header className="herdr-heading">
        <button className="host-icon host-narrow" aria-label="打开项目列表" onClick={onRail}><Menu size={18} /></button>
        <div><h1>Herdr Agents</h1><p>全部可访问 Agent · 只读观察</p></div>
        <button className="host-icon" aria-label="刷新 Agent" title="刷新" onClick={() => refresh(n => n + 1)}><RefreshCw size={17} /></button>
      </header>
      <div className="herdr-columns">
        <aside className="herdr-list" aria-label="Herdr Agent 列表">
          <input type="search" placeholder="查找 Agent" aria-label="查找 Agent" value={filter} onChange={e => setFilter(e.target.value)} />
          <label className="herdr-muted"><input type="checkbox" checked={needs} onChange={e=>setNeeds(e.target.checked)} /> 仅待处理（{waiting.length}）</label>
          {failure ? <p role="status">{failure}，正在重试</p> : !agents ? <p>读取 Agent…</p> : !visible.length ? <p>没有匹配的 Agent</p> : null}
          {visible.map(a => <button className="herdr-agent" key={a.address} aria-current={a.address === selected ? 'true' : undefined} onClick={() => setSelected(a.address)}>
            <b>{a.title || a.name || a.address}</b>
            <span>{a.address} · {a.app} · {agentStatus(a.status)}</span>
            <span>{a.managed ? 'Hoopoe 关联' : '未关联'}</span>
          </button>)}
        </aside>
        <section className="herdr-detail" aria-label="Agent 原生记录">
          {!selected ? <p>选择一个 Agent 查看原生记录。</p> : detailError ? <p role="status">{detailError}</p> : !shown ? <p>读取原生会话…</p> : <>
            <header><h2>{shown.agent.title || shown.agent.name || shown.agent.address}</h2><p>{shown.agent.address} · {shown.agent.app} · {agentStatus(shown.agent.status)}</p><p>{shown.agent.cwd}</p></header>
            {shown.native.state !== 'resolved' ? <p role="status">原生会话未确定：{shown.native.reason || shown.native.state}</p> : <>
              {(shown.history_truncated || shown.more) && <p className="herdr-muted">仅展示有界日志窗口，并非完整历史。</p>}
              {shown.observation && <p className="herdr-muted">窗口内 {shown.observation.tool_calls} 次调用 · {shown.observation.tool_results} 次结果 · {shown.observation.observed_errors.length} 条近期错误（不是验收结论）</p>}
              {shown.pending?.state === 'waiting' && <details><summary>等待处理 · 终端证据</summary><pre>{shown.pending.screen}</pre></details>}
              {!shown.events.length && <p>窗口内暂无可展示记录。</p>}
              {shown.events.map((e, index) => <article className="herdr-event" key={e.event_id || e.native_id + ':' + index}>
                <h3>{names[e.kind] ?? e.kind}{e.tool ? ' · ' + e.tool : ''}{e.is_error ? ' · 失败' : ''}</h3>
                {e.kind === 'tool_call' || e.kind === 'tool_result' ? <details><summary>查看内容</summary><pre>{e.text}</pre></details> :
                  e.kind === 'assistant' || e.kind === 'user' ? <Markdown text={e.text} /> : <p>{e.text}</p>}
                {e.truncated && <small>内容已截断</small>}
              </article>)}
              <HerdrMore key={selected + ':' + (shown.native.session ?? '')} address={selected!} session={shown.native.session ?? ''}/>
              {!!shown.observation?.resources.length && <section><h3>会话提及的资源</h3>{shown.observation.resources.map(url => <p key={url}><a href={url} target="_blank" rel="noopener noreferrer">{url}</a></p>)}</section>}
            </>}
          </>}
        </section>
      </div>
    </main>
  );
}
