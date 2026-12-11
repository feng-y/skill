import { useState } from 'react';
import type { ManagementActionDto, MessageDto } from '../../api/types.ts';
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

const ACTION: Record<string, string> = {
  dispatch: '派发 / 跟进', launch: '启动 Agent', merge: '合入验收', retire: '退出 Agent',
  review: '独立评审', decision: '决策', binding: '绑定 Agent',
};
const ACTION_STATE: Record<string, string> = {
  prepared: '待发送', unknown: '待核对', passed: '已通过', failed: '未通过', invalidated: '已失效',
  bound: '已绑定', open: '待处理', decision: '已提出',
  'decision.answered': '已答复', 'decision.superseded': '已失效',
};

function actionState(a: ManagementActionDto): string {
  return ACTION_STATE[a.state] ?? label(a.state);
}

export function Management() {
  const { state, go } = useChief();
  const [raw, setRaw] = useState(false);
  const actions = state.management;
  const records = managementRows(state);
  return (
    <section className="ct-scroll ct-management" aria-label="管理记录">
      <div className="ct-management-head">
        <div>
          <h2 className="ct-h2">管理记录</h2>
          <p className="ct-meta">Chief → Agent 的派发、跟进、评审、验收与退出；原始证据默认折叠在另一视图。</p>
        </div>
        <div className="ct-filter" role="group" aria-label="记录类型">
          <button type="button" aria-pressed={!raw} onClick={() => setRaw(false)}>管理动作</button>
          <button type="button" aria-pressed={raw} onClick={() => setRaw(true)}>原始证据</button>
        </div>
      </div>
      {!raw ? (
        <>
          <p className="ct-meta">{actions.length} 条管理动作</p>
          {!actions.length ? <p className="ct-meta">还没有可归类的管理动作。未识别的旧记录只在「原始证据」中显示。</p> : null}
          {actions.map(a => (
            <details className="ct-record ct-action" data-kind={a.kind} key={a.id}>
              <summary>
                <span className="ct-tag" data-tone="neutral">{ACTION[a.kind] ?? a.kind}</span>
                <span className="ct-record-brief">{a.actor} → {a.target || a.workerId || a.todoId || 'Thread'}</span>
                <span className="ct-chip" data-tone={a.state === 'unknown' ? 'warn' : undefined}>{actionState(a)}</span>
                <time className="ct-meta">{formatTime(a.created)}</time>
              </summary>
              <div className="ct-record-meta">
                {a.todoId ? <span>{a.todoId}</span> : null}
                <span>效果：{a.effect || '未确认'}</span>
                {a.decisionId ? <button type="button" className="ct-link" onClick={() => go({ tab: 'chat', focus: a.decisionId })}>查看决策 ›</button> : null}
                <span className="ct-grow" />
                {a.body ? <CopyButton text={a.body} label="复制管理动作" /> : null}
              </div>
              <pre className="ct-raw">{a.body || '未记录正文'}</pre>
            </details>
          ))}
        </>
      ) : (
        <>
          <p className="ct-meta">{records.length} 条原始记录 · 原样保留，不进入主对话</p>
          {!records.length ? <p className="ct-meta">还没有原始记录。</p> : null}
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
        </>
      )}
    </section>
  );
}
