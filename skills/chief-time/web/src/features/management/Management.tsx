import type { MessageDto } from '../../api/types.ts';
import { CopyButton, formatTime, label } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';
import { managementRows } from '../chat/provenance.ts';

// Raw runtime evidence stays available, but never in the main Chat. Each record is expandable and copyable.
function heading(m: MessageDto): string {
  if (m.kind === 'native_input') return '原生输入';
  if (m.kind === 'terminal_output') return '终端输出';
  if (m.kind === 'dispatch') return `${m.speaker === 'Human' ? '你' : 'Chief'} → Agent`;
  if (m.kind === 'worker_post') return 'Agent 回报';
  if (m.kind === 'native_reply') return 'Chief 原生回复';
  if (m.id.startsWith('joined:')) return '绑定 Agent';
  if (m.id.startsWith('outbox:wake:')) return 'Chief 回执';
  return '管理记录';
}

export function Management() {
  const { state } = useChief();
  const records = managementRows(state);
  return (
    <section className="ct-scroll ct-management" aria-label="管理记录">
      <div className="ct-management-head">
        <h2 className="ct-h2">管理记录</h2>
        <span className="ct-meta">{records.length} 条原始记录</span>
      </div>
      <p className="ct-meta">工具输出、维护探针、绑定时和 Agent 管理动作按原样保留。主对话只显示你与 Chief 的沟通。</p>
      {!records.length ? <p className="ct-meta">还没有管理记录。</p> : null}
      {records.map(m => (
        <details className="ct-record" data-kind={m.kind} key={m.id}>
          <summary>
            <span className="ct-tag" data-tone="neutral">{heading(m)}</span>
            <span className="ct-record-brief">{m.body.split('\n')[0] || m.id}</span>
            <time className="ct-meta">{formatTime(m.created)}</time>
          </summary>
          <div className="ct-record-meta">
            <span>{m.kind}</span>
            <span>{m.speaker}{m.displayName ? ` · ${m.displayName}` : ''}</span>
            {m.todoId ? <span>{m.todoId}</span> : null}
            {m.state ? <span>{label(m.state)}</span> : null}
            {m.source ? <span>来源 {m.source}</span> : null}
            <span className="ct-grow" />
            <CopyButton text={m.body} label="复制原始记录" />
          </div>
          <pre className="ct-raw">{m.body}</pre>
        </details>
      ))}
    </section>
  );
}
