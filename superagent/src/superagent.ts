import { createHash } from 'node:crypto';
import { DeferredRequests } from './deferred.js';
import { EventLog, type AgentEvent } from './event-log.js';
import { MemoryStore } from './memory.js';
import { OutboxDispatcher, OutboxStore, type OutboxTransport } from './outbox.js';
import type { Clock, DocumentStore, Logger } from './ports.js';
import {
  DeferredCoordinator, RunHost, RunPipeline, RunScheduler, type AgentDefinition, type RunLease,
} from './run.js';
import { checkedScope, type Scope } from './scope.js';
import { TimerScheduler, TimerStore, type TimerSpec } from './timer-delivery.js';

export type SuperAgentOptions = {
  store: DocumentStore;
  instanceId: string;
  scopes: Scope[] | (() => Promise<Scope[]>);
  definition: AgentDefinition;
  outbox?: OutboxTransport;
  clock?: Clock;
  logger?: Logger;
  timerIntervalMs?: number;
  runIntervalMs?: number;
  outboxIntervalMs?: number;
  claimLeaseMs?: number;
  runLeaseMs?: number;
};

export type Health = {
  events: number;
  timers: number;
  runs: number;
  outbox: number;
  unconfirmed: number;
  scheduler: { ticks: number; deliveries: number; cycles: number };
};

/**
 * The public component facade. Hosts create one or more instances; each instance owns the
 * generic lifecycle for the scopes it is given and never reads application business tables.
 */
export class SuperAgent {
  readonly events: EventLog;
  readonly timers: TimerStore;
  readonly memory: MemoryStore;
  readonly outbox: OutboxStore;
  readonly runs: RunHost;
  readonly deferred: DeferredCoordinator;
  private readonly pipeline: RunPipeline;
  private readonly timerScheduler: TimerScheduler;
  private readonly runScheduler: RunScheduler;
  private readonly dispatcher?: OutboxDispatcher;
  private outboxTimer: NodeJS.Timeout | undefined;
  private started = false;
  private readonly scopes: () => Promise<Scope[]>;
  private readonly clock: Clock;

  constructor(private readonly options: SuperAgentOptions) {
    if (!options.instanceId) throw new Error('instanceId is required');
    this.clock = options.clock ?? (() => Date.now());
    const list = options.scopes;
    this.scopes = typeof list === 'function' ? list : async () => list;
    this.events = new EventLog(options.store, this.clock);
    this.timers = new TimerStore(options.store, this.clock);
    this.memory = new MemoryStore(options.store, this.clock);
    this.outbox = new OutboxStore(options.store, this.clock);
    this.runs = new RunHost(options.store, this.clock, options.runLeaseMs ?? 120_000);
    this.deferred = new DeferredCoordinator(new DeferredRequests(options.store), this.clock);
    this.pipeline = new RunPipeline({
      events: this.events, runs: this.runs, memory: this.memory, deferred: this.deferred,
      outbox: this.outbox, definition: options.definition, instance: options.instanceId,
      clock: this.clock, logger: options.logger ?? { error: console.error }, claimLeaseMs: options.claimLeaseMs ?? 60_000,
    });
    this.timerScheduler = new TimerScheduler({
      timers: this.timers, events: this.events, scopes: this.scopes,
      clock: this.clock, logger: options.logger ?? { error: console.error }, intervalMs: options.timerIntervalMs ?? 5_000,
    });
    this.runScheduler = new RunScheduler({
      pipeline: this.pipeline, scopes: this.scopes, intervalMs: options.runIntervalMs ?? 5_000, logger: options.logger ?? { error: console.error },
    });
    if (options.outbox) {
      this.dispatcher = new OutboxDispatcher({
        outbox: this.outbox, transport: options.outbox, instance: options.instanceId,
        scopes: this.scopes, clock: this.clock, logger: options.logger ?? { error: console.error },
      });
    }
  }

  async submit(scope: Scope, event: AgentEvent) {
    return this.events.submit(scope, event);
  }

  async schedule(scope: Scope, timer: TimerSpec): Promise<void> {
    checkedScope(scope);
    await this.timers.put(scope, timer);
  }

  async cancelTimer(scope: Scope, scheduleId: string): Promise<boolean> {
    return this.timers.cancel(scope, scheduleId);
  }

  /** Records the answer and enqueues its event. The resume Run rechecks permission before continuing. */
  async answer(scope: Scope, waitId: string, text: string, optionId?: string): Promise<{ eventId: string }> {
    checkedScope(scope);
    await this.deferred.answer(scope, waitId, text, optionId);
    const eventId = 'deferred-answer:' + waitId;
    await this.events.submit(scope, {
      eventId, source: 'deferred', kind: 'deferred.answer', occurredAt: this.clock(),
      payload: { waitId, text, ...(optionId ? { optionId } : {}) },
    });
    return { eventId };
  }

  /** One explicit cycle for standalone hosts and tests. */
  async tick(now = this.clock()): Promise<void> {
    await this.timerScheduler.tick(now);
    await this.runScheduler.tick();
    if (this.dispatcher) await this.dispatcher.dispatch(now);
  }

  async dispatchOutbox(now = this.clock()): Promise<void> {
    if (!this.dispatcher) return;
    await this.dispatcher.dispatch(now);
    await this.dispatcher.reconcile();
  }

  async drain(scope?: Scope): Promise<number> {
    if (scope) return this.pipeline.drain(scope);
    let total = 0;
    for (const item of await this.scopes()) total += await this.pipeline.drain(item);
    return total;
  }

  async recover(scope?: Scope): Promise<RunLease[]> {
    if (scope) return [await this.runs.recover(scope)].filter((lease): lease is RunLease => !!lease);
    const leases: RunLease[] = [];
    for (const item of await this.scopes()) {
      const lease = await this.runs.recover(item);
      if (lease) leases.push(lease);
    }
    return leases;
  }

  start(): void {
    if (this.started) return;
    this.started = true;
    this.timerScheduler.start();
    this.runScheduler.start();
    if (this.dispatcher) {
      const interval = this.options.outboxIntervalMs ?? 5_000;
      this.outboxTimer = setInterval(() => {
        void this.dispatcher!.dispatch().catch(error => (this.options.logger ?? console).error('superagent_outbox_failed', error));
        void this.dispatcher!.reconcile().catch(error => (this.options.logger ?? console).error('superagent_outbox_reconcile_failed', error));
      }, interval);
      this.outboxTimer.unref();
    }
  }

  async stop(): Promise<void> {
    this.started = false;
    if (this.outboxTimer) clearInterval(this.outboxTimer);
    this.outboxTimer = undefined;
    await Promise.all([this.timerScheduler.stop(), this.runScheduler.stop()]);
  }

  async health(scope?: Scope): Promise<Health> {
    const scopes = scope ? [scope] : await this.scopes();
    let events = 0, timers = 0, runs = 0, outbox = 0, unconfirmed = 0;
    for (const item of scopes) {
      events += await this.events.pending(item);
      timers += Object.keys(await this.timers.list(item)).length;
      runs += (await this.runs.list(item)).filter(run => run.state === 'running').length;
      const messages = await this.outbox.list(item);
      outbox += messages.filter(message => message.state === 'pending' || message.state === 'claimed').length;
      unconfirmed += messages.filter(message => message.state === 'unconfirmed').length;
    }
    return {
      events, timers, runs, outbox, unconfirmed,
      scheduler: { ticks: this.timerScheduler.ticks, deliveries: this.timerScheduler.deliveries, cycles: this.runScheduler.cycles },
    };
  }

  /** A stable id for an application-provided message. */
  static messageId(...parts: string[]): string {
    return createHash('sha256').update(parts.join('\0')).digest('hex').slice(0, 40);
  }
}
