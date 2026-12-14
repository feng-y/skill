import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import {
  SuperAgent, type AgentDefinition, type DeferredAnswer, type DeferredQuestion, type EffectExecutor, type RuntimeInput, type RuntimeOutcome, type Scope,
} from '../src/index.js';
import { SqliteDocumentStore } from '../src/adapters/sqlite.js';
import {
  nativeDecisionExecutor, nativeOperation, nativeWait, nativeWaitId, type NativeDecision, type NativeInteractionPort, type NativeOutcome, type NativeReceipt,
  type NativeRequest,
} from '../src/adapters/native-interaction.js';

const dir = mkdtempSync(join(tmpdir(), 'superagent-native-'));
after(() => rmSync(dir, { recursive: true, force: true }));
let files = 0;
const repoA: Scope = { module: 'ci-bot', owner: 'team', workRef: 'repo-a' };
const repoB: Scope = { module: 'ci-bot', owner: 'team', workRef: 'repo-b' };
const request = (id: string, command = 'npm test'): NativeRequest =>
  ({ worker: 'agent-1', binding: 'session-1', request: id, call: 'call-' + id, tool: 'Bash', command });

class Port implements NativeInteractionPort {
  calls: Array<[string, NativeDecision]> = [];
  reply: (request: NativeRequest, decision: NativeDecision) => NativeReceipt =
    (request, decision) => ({ state: 'returned', request: request.request, outcome: decision === 'allow_once' ? 'ran' : 'rejected' });
  answered: Array<[string, DeferredAnswer[]]> = [];
  answerMatch = true;
  recorded?: NativeOutcome;
  async decide(request: NativeRequest, decision: NativeDecision) { this.calls.push([request.request, decision]); return this.reply(request, decision); }
  async answer(request: NativeRequest, answers: DeferredAnswer[]): Promise<NativeReceipt> {
    this.answered.push([request.request, answers]);
    return { state: 'returned', request: request.request, outcome: 'ran', answerMatch: this.answerMatch };
  }
  async outcome() { return this.recorded ?? null; }
}

function host(port: Port, run: (input: RuntimeInput) => Promise<RuntimeOutcome>, extra: Record<string, EffectExecutor> = {}) {
  const store = new SqliteDocumentStore(join(dir, `state-${++files}.db`));
  const definition: AgentDefinition = { instructions: () => 'supervise', runtime: () => ({ run }) };
  const agent = new SuperAgent({ store, instanceId: 'ci', scopes: [repoA, repoB], definition, effectRetryDelayMs: 10,
    effects: { 'native.permission': nativeDecisionExecutor(port), ...extra } });
  return { agent, store };
}

const waitsFor = (requests: Record<string, NativeRequest>) => Object.entries(requests).map(([waitId, native]) => ({
  waitId, question: 'Allow ' + native.command + '?', kind: 'approval' as const, operation: nativeOperation(native),
  delivery: { kind: 'native.permission', target: native.worker } }));

test('N1: one Run opens two native waits beside other work; each answer is delivered once and confirmed by the runtime outcome', async () => {
  const port = new Port();
  const [w1, w2] = [randomUUID(), randomUUID()];
  const notes: string[] = [];
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => {
    if (input.scope.workRef === 'repo-b') return { state: 'completed', effects: [{ operationId: 'note:b', kind: 'note', target: 'b', authorization: {} }] };
    if (input.event.kind !== 'agent.blocked') return { state: 'completed' };
    return { state: 'completed', waits: waitsFor({ [w1]: request('r1'), [w2]: request('r2', 'npm run lint') }),
      effects: [{ operationId: 'note:a', kind: 'note', target: 'a', authorization: {} }] };
  };
  const note: EffectExecutor = { idempotent: true, authorize: () => 'allow', async execute(effect) { notes.push(effect.target); return { status: 'confirmed' }; } };
  const { agent, store } = host(port, run, { note });
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.submit(repoB, { eventId: 'other-1', source: 'agent', kind: 'agent.progress', occurredAt: 1, payload: {} });
  await agent.drain();
  await agent.dispatchEffects();
  assert.equal((await agent.events.get(repoA, 'blocked-1'))?.state, 'done', 'the Run completed while its waits stay open');
  assert.equal((await agent.events.get(repoB, 'other-1'))?.state, 'done', 'another scope ran');
  assert.deepEqual(notes.sort(), ['a', 'b']);
  assert.deepEqual((await agent.deferred.list(repoA, 'blocked-1')).map(wait => wait.state), ['open', 'open']);
  assert.deepEqual(port.calls, [], 'nothing reaches the runtime before a person answers');

  assert.deepEqual(await agent.answer(repoA, w1, 'approve'), { operationId: 'deferred:' + w1 });
  await agent.answer(repoA, w1, 'approve');
  await agent.answer(repoA, w2, 'deny');
  await agent.dispatchEffects();
  await agent.dispatchEffects();
  assert.deepEqual(port.calls, [['r1', 'allow_once'], ['r2', 'deny']]);
  assert.deepEqual((await agent.effects.list(repoA)).filter(e => e.wait).map(e => [e.wait!.decision, e.state]),
    [['approve', 'confirmed'], ['deny', 'confirmed']]);
  assert.deepEqual((await agent.deferred.list(repoA, 'blocked-1')).map(wait => wait.state), ['consumed', 'denied']);
  assert.equal((await agent.events.get(repoA, 'effect:deferred:' + w1 + ':1:confirmed'))?.kind, 'effect.confirmed',
    'the settled delivery wakes the agent with its receipt');
  store.close();
});

test('N2: a revoke before delivery stops the key; after delivery it is too late; a foreign scope can do neither', async () => {
  const port = new Port();
  const [open, answered, delivered] = [randomUUID(), randomUUID(), randomUUID()];
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: waitsFor({ [open]: request('r1'), [answered]: request('r2'), [delivered]: request('r3') }) }
    : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  await assert.rejects(agent.deferred.revoke(repoB, open), { code: 'deferred_request_not_found' });
  await assert.rejects(agent.answer(repoB, open, 'approve'));
  assert.equal(await agent.deferred.revoke(repoA, open), 'invalidated');
  await assert.rejects(agent.answer(repoA, open, 'approve'), { code: 'deferred_request_closed' });
  await agent.answer(repoA, answered, 'approve');
  assert.equal(await agent.deferred.revoke(repoA, answered), 'invalidated');
  await agent.answer(repoA, delivered, 'approve');
  await agent.dispatchEffects();
  assert.equal(await agent.deferred.revoke(repoA, delivered), 'consumed');
  assert.deepEqual(port.calls, [['r3', 'allow_once']]);
  assert.equal((await agent.effects.get(repoA, 'deferred:' + answered))?.state, 'denied');
  store.close();
});

test('N3: only a port-proven refusal is absent; any unproven outcome stays unknown and is never sent again', async () => {
  const port = new Port();
  const ids = Array.from({ length: 5 }, () => randomUUID());
  const replies: Array<(r: NativeRequest) => NativeReceipt> = [
    () => ({ state: 'refused', reason: 'changed' }),
    r => ({ state: 'returned', request: r.request, outcome: 'aborted' }),
    r => ({ state: 'returned', request: r.request, outcome: null }),
    () => ({ state: 'returned', request: 'another', outcome: 'ran' }),
    () => { throw new Error('transport lost'); },
  ];
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: waitsFor(Object.fromEntries(ids.map((id, i) => [id, request('r' + i)]))) } : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  port.reply = r => replies[Number(r.request.slice(1))]!(r);
  for (const id of ids) await agent.answer(repoA, id, 'approve');
  for (let i = 0; i < 3; i++) await agent.dispatchEffects();
  assert.equal(port.calls.length, 5, 'one attempt each');
  const states = async () => Promise.all(ids.map(async id => (await agent.effects.get(repoA, 'deferred:' + id))?.state));
  assert.deepEqual(await states(), ['failed', 'unknown', 'unknown', 'unknown', 'unknown']);
  port.recorded = 'ran';
  await agent.dispatchEffects();
  assert.deepEqual(await states(), ['failed', 'confirmed', 'confirmed', 'confirmed', 'confirmed'], 'the runtime outcome settles them');
  assert.equal(port.calls.length, 5, 'settling read the outcome and sent nothing');
  store.close();
});

test('N4: a delivery bound to another operation than the wait was answered for is denied', async () => {
  const port = new Port();
  const id = randomUUID();
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: waitsFor({ [id]: request('r1') }) } : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  await agent.deferred.answer(repoA, id, 'approve');
  await agent.effects.record(repoA, { operationId: 'forged', kind: 'native.permission', target: 'agent-1', authorization: {},
    wait: { waitId: id, decision: 'approve', operation: nativeOperation(request('r1', 'rm -rf build')) } });
  await agent.dispatchEffects();
  assert.equal((await agent.effects.get(repoA, 'forged'))?.state, 'denied');
  assert.deepEqual(port.calls, []);
  store.close();
});

test('N5: the agent and the person name one wait per native prompt and scope', async () => {
  const port = new Port();
  const id = nativeWaitId(repoA, request('r1'));
  assert.equal(nativeWaitId(repoA, request('r1')), id);
  assert.notEqual(nativeWaitId(repoB, request('r1')), id);
  assert.notEqual(nativeWaitId(repoA, request('r2')), id);
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: waitsFor({ [id]: request('r1') }) } : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  assert.equal((await agent.deferred.get(repoA, id))?.state, 'open', 'the derived id is a valid wait id');
  store.close();
});

const questions: DeferredQuestion[] = [
  { id: 'q0', header: 'Store', text: 'Which store?', options: ['sqlite', 'mysql'], multiSelect: false, allowOther: true },
  { id: 'q1', header: 'Checks', text: 'Which checks?', options: ['lint', 'test', 'types'], multiSelect: true, allowOther: false },
];
const ask = (id: string): NativeRequest => ({ ...request(id), tool: 'question', command: JSON.stringify(questions) });

test('N6: a native question is a structured input wait; exactly the person\'s valid answers are delivered once', async () => {
  const port = new Port();
  const [first, revoked, unproven] = [ask('q-1'), ask('q-2'), ask('q-3')];
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: [first, revoked, unproven, request('r1')].map(native => nativeWait(repoA, native, 'native.permission')) }
    : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  const id = nativeWaitId(repoA, first);
  assert.deepEqual((await agent.deferred.list(repoA, 'blocked-1')).map(wait => [wait.kind, wait.ask?.questions?.length ?? 0]),
    [['input', 2], ['input', 2], ['input', 2], ['approval', 0]]);

  const valid: DeferredAnswer[] = [{ questionId: 'q0', picks: [], other: 'postgres' }, { questionId: 'q1', picks: [0, 2] }];
  for (const answers of [
    [valid[0]!],
    [valid[0]!, { questionId: 'q1', picks: [3] }],
    [{ questionId: 'q0', picks: [0, 1] }, valid[1]!],
    [valid[0]!, { questionId: 'q1', picks: [0], other: 'docs' }],
    [valid[0]!, { questionId: 'q1', picks: [] }],
  ] as DeferredAnswer[][]) {
    await assert.rejects(agent.answer(repoA, id, 'answer', { answers }), { code: 'invalid_deferred_answer' });
  }
  await assert.rejects(agent.answer(repoA, id, 'approve'), { code: 'invalid_deferred_answer' }, 'a question takes structured answers');
  assert.equal((await agent.effects.get(repoA, 'deferred:' + id)), undefined, 'a rejected answer records nothing');

  assert.deepEqual(await agent.answer(repoA, id, 'answer', { answers: valid }), { operationId: 'deferred:' + id });
  assert.deepEqual(await agent.answer(repoA, id, 'answer', { answers: valid }), { operationId: 'deferred:' + id }, 'a repeat is the same answer');
  await assert.rejects(agent.answer(repoA, id, 'answer', { answers: [{ questionId: 'q0', picks: [0] }, valid[1]!] }),
    { code: 'deferred_already_answered' });
  await agent.answer(repoA, nativeWaitId(repoA, revoked), 'answer', { answers: valid });
  assert.equal(await agent.deferred.revoke(repoA, nativeWaitId(repoA, revoked)), 'invalidated');
  await agent.dispatchEffects();
  assert.deepEqual(port.answered, [['q-1', valid]], 'one delivery of exactly the person\'s answers; the revoked one sent nothing');
  assert.equal((await agent.effects.get(repoA, 'deferred:' + id))?.state, 'confirmed');
  assert.equal((await agent.deferred.get(repoA, id))?.state, 'consumed');
  assert.equal((await agent.effects.get(repoA, 'deferred:' + nativeWaitId(repoA, revoked)))?.state, 'denied');

  port.answerMatch = false;
  await agent.answer(repoA, nativeWaitId(repoA, unproven), 'answer', { answers: valid });
  for (let i = 0; i < 3; i++) await agent.dispatchEffects();
  assert.equal((await agent.effects.get(repoA, 'deferred:' + nativeWaitId(repoA, unproven)))?.state, 'unknown',
    'answers the runtime did not record exactly stay unknown');
  assert.equal(port.answered.length, 2, 'and are never sent again');
  store.close();
});

test('N7: only a structured question can carry a delivery on an input wait, and only its answer is delivered', async () => {
  const port = new Port();
  const { agent, store } = host(port, async () => ({ state: 'completed' }));
  const wait = nativeWait(repoA, ask('q-1'), 'native.permission');
  await agent.deferred.open(repoA, { ...wait, runId: 'run-1', eventId: 'e-1' });
  await agent.effects.record(repoA, { operationId: 'forged', kind: 'native.permission', target: 'agent-1', authorization: {},
    wait: { waitId: wait.waitId, decision: 'answer', operation: wait.operation!, answers: [{ questionId: 'q0', picks: [0] }, { questionId: 'q1', picks: [1] }] } });
  await agent.dispatchEffects();
  assert.equal((await agent.effects.get(repoA, 'forged'))?.state, 'denied', 'an unanswered question delivers nothing');
  assert.deepEqual(port.answered, []);
  const plain = { runId: 'run-1', eventId: 'e-1', question: 'Why?', kind: 'input' as const };
  await assert.rejects(agent.deferred.open(repoA, { ...plain, operation: nativeOperation(ask('q-1')), delivery: { kind: 'native.permission', target: 'agent-1' } }),
    { code: 'invalid_deferred_request' });
  await assert.rejects(agent.deferred.open(repoA, { ...plain, questions, operation: nativeOperation(ask('q-1')) }),
    { code: 'invalid_deferred_request' }, 'an operation on an input wait needs a delivery');
  await assert.rejects(agent.deferred.open(repoA, { ...plain, questions: [{ ...questions[0]!, options: [] }] }), { code: 'invalid_deferred_request' });
  store.close();
});

test('N8: a host pause after the wait is spent returns the attempt; the next attempt claims the same wait and keys once', async () => {
  const port = new Port();
  const w = randomUUID();
  const run = async (input: RuntimeInput): Promise<RuntimeOutcome> => input.event.kind === 'agent.blocked'
    ? { state: 'completed', waits: waitsFor({ [w]: request('r1') }) } : { state: 'completed' };
  const { agent, store } = host(port, run);
  await agent.submit(repoA, { eventId: 'blocked-1', source: 'agent', kind: 'agent.blocked', occurredAt: 1, payload: {} });
  await agent.drain();
  await agent.answer(repoA, w, 'approve');
  const keyed = port.reply;
  const keys: string[] = [];
  let paused = true;
  port.reply = (native, decision) => {
    if (paused) return { state: 'deferred' };
    keys.push(native.request);
    return keyed(native, decision);
  };
  await agent.dispatchEffects();
  const held = await agent.effects.get(repoA, 'deferred:' + w);
  assert.deepEqual([held?.state, held?.attempts, keys], ['pending', 0, []]);
  assert.equal((await agent.deferred.get(repoA, w))?.state, 'consumed');
  paused = false;
  await new Promise(resolve => setTimeout(resolve, 20));
  await agent.dispatchEffects();
  assert.equal((await agent.effects.get(repoA, 'deferred:' + w))?.state, 'confirmed');
  assert.deepEqual(keys, ['r1']);
  store.close();
});
