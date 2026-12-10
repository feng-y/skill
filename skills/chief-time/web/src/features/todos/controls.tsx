import { useState } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ApiErrorCode, TodoDto } from '../../api/types.ts';
import { ErrorNote } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';

type Phase = { kind: 'idle' } | { kind: 'busy' } | { kind: 'failed'; code: ApiErrorCode; message: string };

// A mutation runs once per click. On conflict or unknown it re-reads state; it never resubmits on its own.
function useMutation() {
  const { refresh } = useChief();
  const [phase, setPhase] = useState<Phase>({ kind: 'idle' });
  async function run(action: () => Promise<unknown>) {
    setPhase({ kind: 'busy' });
    try {
      await action();
      setPhase({ kind: 'idle' });
    } catch (error) {
      setPhase({ kind: 'failed', code: errorCode(error), message: error instanceof Error ? error.message : String(error) });
    }
    refresh();
  }
  return { phase, run };
}

export function DecisionForm({ todo, revision }: { todo: TodoDto; revision: number }) {
  const { api, state } = useChief();
  const [answer, setAnswer] = useState('');
  const { phase, run } = useMutation();
  const decision = todo.decision;
  if (!decision) return null;
  const disabled = state.profile.frozen;
  return (
    <form className="ct-decision" onSubmit={e => {
      e.preventDefault();
      if (answer.trim()) void run(() => api.answerDecision({ todoId: todo.id, decisionId: decision.id, expectedRevision: revision, answer }));
    }}>
      <p className="ct-decision-question">{decision.question}</p>
      {decision.basis ? <p className="ct-meta">{decision.basis}</p> : null}
      <label className="ct-stack">
        <span className="ct-label">填写用户决策（rev {revision}）</span>
        <textarea className="ct-textarea" rows={2} value={answer} onChange={e => setAnswer(e.target.value)} disabled={disabled} />
      </label>
      {disabled ? <p className="ct-meta">Profile 已冻结，core 拒绝所有修改。</p> : null}
      {phase.kind === 'failed' ? <ErrorNote code={phase.code} message={phase.message} /> : null}
      <div className="ct-actions">
        <button type="submit" className="ct-button" data-primary disabled={disabled || phase.kind === 'busy' || !answer.trim()}>
          {phase.kind === 'busy' ? '提交中…' : '回答此决策'}
        </button>
      </div>
    </form>
  );
}
