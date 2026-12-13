import { createHash, randomUUID } from 'node:crypto';
import { DeferredRequests, operationDigest, type DeferredOperation } from './deferred.js';
import { SuperAgentError } from './errors.js';
import type { AckOutcome, AgentEvent, EventLog, EventRecord } from './event-log.js';
import type { Clock, DocumentStore, Logger, TransactionContext } from './ports.js';
import { checkedScope, scopeId, type Scope } from './scope.js';
import type { MemoryContext, MemoryFact, MemoryStore } from './memory.js';
import type { OutboxStore } from './outbox.js';

export type ToolSpec = { name: string; description?: string; inputSchema?: unknown };
export type ToolCall = { name: string; args: unknown };
export type PermissionDecision = 'allow' | 'deny' | 'ask';

export type RuntimeInput = {
  scope: Scope;
  event: AgentEvent;
  runId: string;
  sessionId: string;
  resumed: boolean;
  instructions: string;
  tools: ToolSpec[];
  memory: MemoryContext;
  policy(call: ToolCall): Promise<PermissionDecision>;
  signal: AbortSignal;
};

export type RuntimeReply = { recipient: string; body: string; workRef?: string; messageId?: string };
export type RuntimeOutcome =
  | { state: 'completed'; reply?: RuntimeReply; memory?: MemoryFact[]; summary?: string }
  | { state: 'deferred'; question: string; kind?: 'input' | 'approval'; operation?: DeferredOperation;
      options?: Array<{ id?: string; label: string; description?: string; recommended?: boolean }> }
  | { state: 'failed'; error?: string; retryable?: boolean };

export interface RuntimeAdapter {
  run(input: RuntimeInput): Promise<RuntimeOutcome>;
  cancel?(runId: string): Promise<void>;
}

export type AgentDefinition = {
  instructions(scope: Scope, event: AgentEvent, memory: MemoryContext): Promise<string> | string;
  tools?(scope: Scope, event: AgentEvent): Promise<ToolSpec[]> | ToolSpec[];
  policy?(scope: Scope, event: AgentEvent, call: ToolCall): Promise<PermissionDecision> | PermissionDecision;
  /** Rechecks an approval against current permission before the resume Run consumes it. */
  approve?(scope: Scope, event: AgentEvent, operation: DeferredOperation): Promise<'allow' | 'deny'> | 'allow' | 'deny';
  runtime(scope: Scope): RuntimeAdapter;
  /** The application writes its own business state here; the component never interprets it. */
  onOutcome?(scope: Scope, event: AgentEvent, outcome: RuntimeOutcome): Promise<void> | void;
};

export type RunLease = { runId: string; sessionId: string; resumed: boolean; claimId: string; until: number };
type RunRecord = {
  runId: string; scope: Scope; sessionId: string; state: 'running' | 'completed' | 'failed' | 'deferred';
  claim: { id: string; until: number }; startedAt: number; updatedAt: number; eventId: string; outcome?: string;
};
type SessionRecord = { sessionId: string; activeRunId?: string; leaseUntil?: number; updatedAt: number };

const runScope = 'superagent-run';
const sessionScope = 'superagent-session';
const runIndexScope = 'superagent-run-index';

/** Durable Run/Session leases. One active Run per scope; an expired lease can be recovered. */
export class RunHost {
  constructor(private readonly documents: DocumentStore, private readonly clock: Clock = () => Date.now(),
    private readonly leaseMs = 120_000) {}

  private sessionId(scope: Scope) {
    return createHash('sha256').update(scopeId(scope)).digest('hex').slice(0, 32);
  }

  async admit(scope: Scope, event: AgentEvent): Promise<RunLease> {
    checkedScope(scope);
    return this.documents.transaction(async db => {
      const now = this.clock();
      const id = scopeId(scope);
      const session = await this.documents.readForUpdate<SessionRecord | null>(sessionScope, id, scope.owner, () => null, db);
      const current = session.value;
      if (current?.activeRunId && (current.leaseUntil ?? 0) > now) {
        throw new SuperAgentError(409, 'run_busy');
      }
      const resumed = !!current?.activeRunId;
      const runId = current?.activeRunId ?? randomUUID();
      const sessionId = current?.sessionId ?? this.sessionId(scope);
      const claimId = randomUUID();
      const existing = await this.documents.readForUpdate<RunRecord | null>(runScope, id + ':' + runId, scope.owner, () => null, db);
      const run: RunRecord = {
        runId, scope, sessionId, state: 'running', claim: { id: claimId, until: now + this.leaseMs },
        startedAt: existing.value?.startedAt ?? now, updatedAt: now, eventId: event.eventId,
      };
      await this.documents.write(runScope, id + ':' + runId, scope.owner, existing.revision, run, db, { clearPrevious: true });
      await this.documents.write(sessionScope, id, scope.owner, session.revision, {
        sessionId, activeRunId: runId, leaseUntil: now + this.leaseMs, updatedAt: now,
      }, db, { clearPrevious: true });
      const index = await this.documents.readForUpdate<string[]>(runIndexScope, id, scope.owner, () => [], db);
      if (!index.value.includes(runId)) {
        await this.documents.write(runIndexScope, id, scope.owner, index.revision, [...index.value, runId], db, { clearPrevious: true });
      }
      return { runId, sessionId, resumed, claimId, until: now + this.leaseMs };
    });
  }

  async release(scope: Scope, lease: RunLease, state: 'completed' | 'failed' | 'deferred', outcome?: string): Promise<void> {
    checkedScope(scope);
    await this.documents.transaction(async db => {
      const now = this.clock();
      const id = scopeId(scope);
      const run = await this.documents.readForUpdate<RunRecord | null>(runScope, id + ':' + lease.runId, scope.owner, () => null, db);
      if (!run.value || run.value.claim.id !== lease.claimId) throw new SuperAgentError(409, 'run_claim_lost');
      await this.documents.write(runScope, id + ':' + lease.runId, scope.owner, run.revision, {
        ...run.value, state, claim: { ...run.value.claim, until: 0 }, updatedAt: now,
        ...(outcome ? { outcome } : {}),
      }, db, { clearPrevious: true });
      const session = await this.documents.readForUpdate<SessionRecord | null>(sessionScope, id, scope.owner, () => null, db);
      if (session.value?.activeRunId === lease.runId) {
        await this.documents.write(sessionScope, id, scope.owner, session.revision, {
          ...session.value, activeRunId: undefined, leaseUntil: 0, updatedAt: now,
        }, db, { clearPrevious: true });
      }
    });
  }

  /** Returns the expired active Run, if the previous host died. */
  async recover(scope: Scope): Promise<RunLease | undefined> {
    checkedScope(scope);
    return this.documents.transaction(async db => {
      const now = this.clock();
      const id = scopeId(scope);
      const session = await this.documents.readForUpdate<SessionRecord | null>(sessionScope, id, scope.owner, () => null, db);
      if (!session.value?.activeRunId || (session.value.leaseUntil ?? 0) > now) return undefined;
      const claimId = randomUUID();
      const lease: RunLease = {
        runId: session.value.activeRunId, sessionId: session.value.sessionId, resumed: true,
        claimId, until: now + this.leaseMs,
      };
      await this.documents.write(sessionScope, id, scope.owner, session.revision, {
        ...session.value, leaseUntil: lease.until, updatedAt: now,
      }, db, { clearPrevious: true });
      const run = await this.documents.readForUpdate<RunRecord | null>(runScope, id + ':' + lease.runId, scope.owner, () => null, db);
      if (run.value) {
        await this.documents.write(runScope, id + ':' + lease.runId, scope.owner, run.revision, {
          ...run.value, claim: { id: claimId, until: lease.until }, updatedAt: now,
        }, db, { clearPrevious: true });
      }
      return lease;
    });
  }

  async list(scope: Scope): Promise<RunRecord[]> {
    checkedScope(scope);
    const id = scopeId(scope);
    return this.documents.transaction(async db => {
      const index = await this.documents.read<string[]>(runIndexScope, id, scope.owner, () => [], db);
      const runs: RunRecord[] = [];
      for (const runId of index.value) {
        const run = (await this.documents.read<RunRecord | null>(runScope, id + ':' + runId, scope.owner, () => null, db)).value;
        if (run) runs.push(run);
      }
      return runs;
    });
  }
}

export type DeferredOpenRequest = {
  runId: string;
  eventId: string;
  question: string;
  kind?: 'input' | 'approval';
  operation?: DeferredOperation;
  options?: Array<{ id?: string; label: string; description?: string; recommended?: boolean }>;
};

const deferredScopePrefix = 'superagent';

export class DeferredCoordinator {
  constructor(private readonly waits: DeferredRequests, private readonly clock: Clock = () => Date.now()) {}

  async open(scope: Scope, request: DeferredOpenRequest): Promise<string> {
    checkedScope(scope);
    const waitId = randomUUID();
    const operation = request.operation;
    await this.waits.open({ owner: scope.owner }, {
      waitId,
      workRef: deferredScopePrefix + ':' + scopeId(scope) + ':' + (request.eventId ?? ''),
      sourceRunId: request.runId,
      kind: request.kind ?? (operation ? 'approval' : 'input'),
      recipientRole: 'owner',
      question: request.question,
      targetRevision: 1,
      ...(operation ? { operation, operationDigest: operationDigest(operation) } : {}),
      ...(request.options ? { ask: { options: request.options.map((option, index) => ({
        id: option.id ?? 'opt' + (index + 1), label: option.label,
        ...(option.description ? { description: option.description } : {}),
        ...(option.recommended === true ? { recommended: true as const } : {}),
      })) } } : {}),
      sourceRequestId: request.eventId,
    });
    return waitId;
  }

  async answer(scope: Scope, waitId: string, text: string, optionId?: string): Promise<void> {
    checkedScope(scope);
    await this.waits.answer({ owner: scope.owner }, { waitId, role: 'owner', text,
      answerMessageId: 'deferred-answer:' + waitId, ...(optionId ? { optionId } : {}) });
  }

  async recheck(scope: Scope, waitId: string, policy?: (operation: DeferredOperation) => Promise<'allow' | 'deny'>):
  Promise<{ waitId: string; runId: string; workRef: string; answerText?: string; state: string; operation?: DeferredOperation }> {
    checkedScope(scope);
    const request = await this.waits.read({ owner: scope.owner }, waitId);
    if (!request) throw new SuperAgentError(404, 'deferred_request_not_found');
    if (request.state === 'invalidated') throw new SuperAgentError(409, 'deferred_request_closed');
    if (request.operation && policy) {
      const decision = await policy(request.operation);
      if (decision !== 'allow') {
        await this.waits.invalidate({ owner: scope.owner }, request.workRef, 'permission_denied');
        throw new SuperAgentError(403, 'deferred_permission_denied');
      }
    }
    return { waitId, runId: request.sourceRunId, workRef: request.workRef,
      ...(request.answerText !== undefined ? { answerText: request.answerText } : {}), state: request.state,
      ...(request.operation ? { operation: request.operation } : {}) };
  }

  async get(scope: Scope, waitId: string) {
    checkedScope(scope);
    return this.waits.read({ owner: scope.owner }, waitId);
  }

  async list(scope: Scope, eventId: string) {
    checkedScope(scope);
    return this.waits.list({ owner: scope.owner }, deferredScopePrefix + ':' + scopeId(scope) + ':' + eventId);
  }

  async consume(scope: Scope, waitId: string, operation: DeferredOperation): Promise<boolean> {
    checkedScope(scope);
    return this.waits.consume({ owner: scope.owner }, waitId, operation);
  }

  async consumeAnswer(scope: Scope, waitId: string, eventId: string): Promise<boolean> {
    checkedScope(scope);
    return this.waits.consumeInput({ owner: scope.owner }, waitId, eventId);
  }
}

export type RunPipelineOptions = {
  events: EventLog;
  runs: RunHost;
  memory: MemoryStore;
  deferred: DeferredCoordinator;
  outbox?: OutboxStore;
  definition: AgentDefinition;
  instance: string;
  clock?: Clock;
  logger?: Logger;
  claimLeaseMs?: number;
};

/** Claims ready events, executes one Run per event, and records the terminal outcome. */
export class RunPipeline {
  constructor(private readonly options: RunPipelineOptions) {}

  async drain(scope: Scope, limit = 10, signal = new AbortController().signal): Promise<number> {
    checkedScope(scope);
    const claimed = await this.options.events.claim(scope, {
      instance: this.options.instance, limit, leaseMs: this.options.claimLeaseMs ?? 60_000,
    });
    let ran = 0;
    for (const event of claimed) {
      if (signal.aborted) break;
      await this.execute(scope, event, signal).catch(error => {
        (this.options.logger ?? console).error('superagent_run_failed', error);
      });
      ran++;
    }
    return ran;
  }

  private async execute(scope: Scope, event: EventRecord, signal: AbortSignal): Promise<void> {
    if (event.kind === 'deferred.answer') {
      const waitId = typeof (event.payload as { waitId?: unknown })?.waitId === 'string'
        ? (event.payload as { waitId: string }).waitId : undefined;
      if (!waitId) {
        await this.options.events.ack(scope, event.eventId, event.claim!.id, 'failed',
          { detail: 'deferred_answer_without_wait', maxAttempts: 0 });
        return;
      }
      try {
        const checked = await this.options.deferred.recheck(scope, waitId, this.options.definition.approve
          ? async operation => this.options.definition.approve!(scope, event, operation) : undefined);
        const consumed = checked.operation
          ? await this.options.deferred.consume(scope, waitId, checked.operation)
          : await this.options.deferred.consumeAnswer(scope, waitId, event.eventId);
        if (!consumed) throw new SuperAgentError(409, 'deferred_answer_not_consumed');
      } catch (error) {
        await this.options.events.ack(scope, event.eventId, event.claim!.id, 'failed', {
          detail: error instanceof Error ? error.message : 'deferred_recheck_failed', maxAttempts: 0,
        });
        return;
      }
    }
    const lease = await this.options.runs.admit(scope, event);
    const memory = await this.options.memory.context(scope);
    const instructions = await this.options.definition.instructions(scope, event, memory);
    const tools = (await this.options.definition.tools?.(scope, event)) ?? [];
    const policy = async (call: ToolCall): Promise<PermissionDecision> =>
      (await this.options.definition.policy?.(scope, event, call)) ?? 'deny';
    let outcome: RuntimeOutcome;
    try {
      outcome = await this.options.definition.runtime(scope).run({
        scope, event, runId: lease.runId, sessionId: lease.sessionId, resumed: lease.resumed,
        instructions, tools, memory, policy, signal,
      });
    } catch (error) {
      outcome = { state: 'failed', error: error instanceof Error ? error.message : 'runtime_failed', retryable: true };
    }
    try {
      await this.apply(scope, event, lease, outcome);
    } catch (error) {
      await this.options.events.ack(scope, event.eventId, event.claim!.id, 'failed', {
        detail: error instanceof Error ? error.message : 'outcome_failed',
      }).catch(() => {});
      await this.options.runs.release(scope, lease, 'failed', 'outcome_failed').catch(() => {});
      throw error;
    }
  }

  private async apply(scope: Scope, event: EventRecord, lease: RunLease, outcome: RuntimeOutcome): Promise<void> {
    const claimId = event.claim!.id;
    if (outcome.state === 'completed') {
      for (const fact of outcome.memory ?? []) {
        await this.options.memory.remember(scope, fact, { sessionId: lease.sessionId, runId: lease.runId, messageId: event.eventId });
      }
      if (outcome.summary) {
        await this.options.memory.progress(scope, scopeId(scope), { runId: lease.runId, sessionId: lease.sessionId, summary: outcome.summary });
      }
      if (outcome.reply && this.options.outbox) {
        await this.options.outbox.enqueue(scope, {
          messageId: outcome.reply.messageId ?? 'reply:' + lease.runId,
          recipient: outcome.reply.recipient,
          body: outcome.reply.body,
          ...(outcome.reply.workRef ?? event.workRef ? { workRef: outcome.reply.workRef ?? event.workRef! } : {}),
        });
      }
      await this.options.definition.onOutcome?.(scope, event, outcome);
      await this.options.runs.release(scope, lease, 'completed');
      await this.options.events.ack(scope, event.eventId, claimId, 'done');
      return;
    }
    if (outcome.state === 'deferred') {
      const waitId = await this.options.deferred.open(scope, {
        runId: lease.runId, eventId: event.eventId, question: outcome.question,
        ...(outcome.kind ? { kind: outcome.kind } : {}),
        ...(outcome.operation ? { operation: outcome.operation } : {}),
        ...(outcome.options ? { options: outcome.options } : {}),
      });
      await this.options.definition.onOutcome?.(scope, event, outcome);
      await this.options.runs.release(scope, lease, 'deferred', waitId);
      await this.options.events.ack(scope, event.eventId, claimId, 'deferred', { detail: waitId });
      return;
    }
    await this.options.definition.onOutcome?.(scope, event, outcome);
    await this.options.runs.release(scope, lease, 'failed', outcome.error);
    await this.options.events.ack(scope, event.eventId, claimId, 'failed',
      outcome.error ? { detail: outcome.error } : {});
  }
}

export type RunSchedulerOptions = {
  pipeline: RunPipeline;
  scopes: () => Promise<Scope[]>;
  intervalMs?: number;
  logger?: Logger;
};

/** Drains ready events on a fixed cadence; no event means no model call. */
export class RunScheduler {
  private timer: NodeJS.Timeout | undefined;
  private running: Promise<void> | undefined;
  private stopping = false;
  cycles = 0;

  constructor(private readonly options: RunSchedulerOptions) {}

  start() {
    if (this.timer) return;
    this.timer = setInterval(() => { void this.tick(); }, this.options.intervalMs ?? 5_000);
    this.timer.unref();
    void this.tick();
  }

  async tick(): Promise<void> {
    if (this.stopping) return;
    if (this.running) return this.running;
    this.running = (async () => {
      this.cycles++;
      for (const scope of await this.options.scopes()) {
        await this.options.pipeline.drain(scope).catch(error => {
          (this.options.logger ?? console).error('superagent_drain_failed', error);
        });
      }
    })().finally(() => { this.running = undefined; });
    return this.running;
  }

  async stop(): Promise<void> {
    this.stopping = true;
    if (this.timer) clearInterval(this.timer);
    this.timer = undefined;
    await this.running;
  }
}
