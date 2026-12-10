import { ExternalLink, X } from 'lucide-react';
import type { TodoDto } from '../../api/types.ts';
import { CopyButton, Empty, ErrorNote, Field, formatTime, label, Tag } from '../../components/ui.tsx';
import { useChief, useDetail } from '../../module/context.ts';
import { DecisionForm } from './controls.tsx';
import { STATUS_TONE } from './Todos.tsx';

export function TodoDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { state } = useChief();
  const detail = useDetail('todo', id);
  // The list row is enough to render the header while the detail read is in flight.
  const todo: TodoDto | undefined = detail && 'data' in detail ? detail.data.todo : state.todos.find(t => t.id === id);
  return (
    <section className="ct-detail" aria-label="任务详情">
      <header className="ct-detail-head">
        <h2 className="ct-h2">任务详情</h2>
        <button type="button" className="ct-icon-button" onClick={onClose} aria-label="关闭任务详情"><X size={16} aria-hidden /></button>
      </header>
      {detail && 'error' in detail ? <ErrorNote code={detail.error} /> : null}
      {!todo ? (detail ? null : <Empty>正在读取…</Empty>) : (
        <div className="ct-scroll">
          <p className="ct-detail-goal">{todo.goal}</p>
          <RookSection todo={todo} />
          <section className="ct-section">
            <h3 className="ct-section-title">Chief 管理</h3>
            <dl className="ct-fields">
              <Field label="状态"><Tag tone={STATUS_TONE[todo.status]}>{label(todo.status)}</Tag></Field>
              <Field label="模式">{label(todo.mode)}</Field>
              <Field label="rev">{todo.revision}</Field>
              <Field label="可推进">{todo.eligible ? '是' : '否'}</Field>
              <Field label="授权">{todo.authority.length ? todo.authority.join(', ') : '无'}</Field>
              <Field label="下一行动">{todo.nextAction || '—'}</Field>
              {todo.unmetDependencies.length ? <Field label="依赖">{todo.unmetDependencies.join(', ')}</Field> : null}
              <Field label="验收">{todo.acceptance}</Field>
            </dl>
            {todo.decision ? <DecisionForm todo={todo} revision={todo.revision} /> : null}
            {todo.decisionAnswer ? <p className="ct-meta">已答复：{todo.decisionAnswer.question} → {todo.decisionAnswer.answer}</p> : null}
          </section>
          <section className="ct-section">
            <h3 className="ct-section-title">Worker</h3>
            {todo.workers.length ? (
              <ul className="ct-plain">{todo.workers.map(w => {
                const member = state.members.find(m => m.memberId === w);
                return <li key={w}>{member ? `${member.handle} · ${label(member.status)}` : w}</li>;
              })}</ul>
            ) : <p className="ct-meta">未绑定 Worker。</p>}
          </section>
          <section className="ct-section">
            <h3 className="ct-section-title">最近评审</h3>
            {todo.latestReview ? (
              <p>{todo.latestReview.state} · {todo.latestReview.headSha ?? '无 head'} · <span className="ct-meta">{formatTime(todo.latestReview.updated)}（合入前重新核验）</span></p>
            ) : <p className="ct-meta">没有评审记录。</p>}
          </section>
          {todo.evidence.length ? (
            <section className="ct-section">
              <h3 className="ct-section-title">验收证据</h3>
              <ul className="ct-plain">{todo.evidence.map(e => <li key={e}>{e}</li>)}</ul>
            </section>
          ) : null}
          {detail && 'data' in detail ? (
            <section className="ct-section">
              <h3 className="ct-section-title">关联</h3>
              <dl className="ct-fields">
                <Field label="Topic">{detail.data.topic?.goal ?? '无'}</Field>
                <Field label="复查">{detail.data.timers.map(t => `${t.id} · ${formatTime(t.due)}`).join(', ') || '无'}</Field>
                <Field label="Worktree">{detail.data.worktrees.map(w => `${w.path} (${w.branch}, ${w.state})`).join('; ') || '无'}</Field>
                <Field label="Memory">{detail.data.memory.map(m => m.id).join(', ') || '无'}</Field>
              </dl>
            </section>
          ) : null}
        </div>
      )}
    </section>
  );
}

function RookSection({ todo }: { todo: TodoDto }) {
  const rook = todo.rook;
  return (
    <section className="ct-section">
      <h3 className="ct-section-title">Rook</h3>
      {todo.localOnly ? <p className="ct-meta">接入 Rook 之前的本地历史，不是 Rook 任务。</p> : !rook ? <p className="ct-meta">未关联 Rook 任务。</p> : (
        <dl className="ct-fields">
          <Field label="任务">
            <span className="ct-inline">
              <code>{rook.task}</code>
              <CopyButton text={rook.task} label="复制 RK-ID" />
              {rook.link ? <a className="ct-link-button" href={rook.link} target="_blank" rel="noopener noreferrer">在 Rook 打开 <ExternalLink size={12} aria-hidden /></a> : null}
            </span>
          </Field>
          <Field label="Rook 状态">{rook.status} · rev {rook.revision}</Field>
          <Field label="方案">{rook.specVersion ?? '无'} · {rook.specConfirmed ? '已确认' : <Tag tone="warn">未确认</Tag>}</Field>
          <Field label="观测">
            {rook.fresh ? <Tag tone="success">最新</Tag> : <Tag tone="warn">已过期</Tag>} <span className="ct-meta">{formatTime(rook.observed)}</span>
            {rook.error ? <span className="ct-meta"> · {rook.error}</span> : null}
          </Field>
        </dl>
      )}
    </section>
  );
}
