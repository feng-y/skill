import { ExternalLink } from 'lucide-react';
import { CopyButton, Empty, label, Tag } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';

export function Agents() {
  const { state, go, onOpenNativeSession } = useChief();
  return (
    <section className="ct-detail" aria-label="成员">
      <header className="ct-detail-head"><h2 className="ct-h2">成员 · {state.members.length}</h2></header>
      {state.members.length ? (
        <ul className="ct-scroll ct-cards">{state.members.map(m => (
          <li key={m.memberId} className="ct-card">
            <header className="ct-card-head">
              <strong>{m.handle}</strong>
              <Tag tone={m.role === 'chief' ? 'model' : 'input'}>{m.role === 'chief' ? 'Chief' : 'Worker'}</Tag>
              <Tag tone={m.status === 'unobserved' ? 'warn' : 'neutral'}>{label(m.status)}</Tag>
              <span className="ct-meta">{label(m.mode)}</span>
            </header>
            <p className="ct-meta ct-wrap">{m.memberId} · {m.address}</p>
            <p className="ct-meta ct-wrap">{m.worktree}</p>
            {m.todoId ? <button type="button" className="ct-link-button" onClick={() => go(`todos/${m.todoId}`)}>任务 {m.todoId}</button> : null}
            {m.nativeSession ? (
              <div className="ct-actions">
                {onOpenNativeSession
                  ? <button type="button" className="ct-button" onClick={() => onOpenNativeSession(m)}><ExternalLink size={14} aria-hidden /> 打开原生会话</button>
                  : <CopyButton text={m.nativeSession} label="复制会话 ID" />}
              </div>
            ) : <p className="ct-meta">未观测到原生会话。</p>}
          </li>
        ))}</ul>
      ) : <Empty>还没有成员。</Empty>}
    </section>
  );
}
