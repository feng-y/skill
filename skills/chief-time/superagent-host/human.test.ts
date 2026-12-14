import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { SuperAgent, type AgentDefinition } from '@superagent/core';
import { SqliteDocumentStore } from '@superagent/core/adapters/sqlite';
import { hoopoeExecutors, type Bridge } from './chief.ts';
import { humanIntent, recordHumanSends, resolveFromInbox, scopeOf, scopesFor, type HumanSend, type Poll } from './host.ts';

const dir = mkdtempSync(join(tmpdir(), 'hoopoe-human-'));
after(() => rmSync(dir, { recursive: true, force: true }));
const profile = 'profile-1';
const todoA = scopeOf(profile, 'todo-a');
const human: HumanSend = { id: 'message-1', todo: 'todo-a', address: 'w1', message: 'inspect the failure', revision: 3 };
const definition: AgentDefinition = { instructions: () => 'test', runtime: () => ({ run: async () => ({ state: 'completed' }) }), approve: () => 'allow' };

test('a person message becomes one effect and its action journal owns the send', async () => {
  const sends: string[] = [];
  let authorizes = 0;
  const bridge: Bridge = async request => {
    if (request.op === 'authorize') { authorizes++; return { code: 0, reply: { decision: 'allow' } }; }
    if (request.op === 'human_send') { sends.push(request.actionId as string); return { code: 0, reply: { status: 'confirmed', receipt: { action: request.actionId } } }; }
    if (request.op === 'human_status') return { code: 0, reply: { status: 'confirmed' } };
    return { code: 2, reply: { message: 'unexpected ' + request.op } };
  };
  const store = new SqliteDocumentStore(join(dir, 'human.db'));
  const agent: SuperAgent = new SuperAgent({ store, instanceId: 'hoopoe-human', scopes: [todoA],
    definition, effects: hoopoeExecutors(bridge, () => agent) });

  await recordHumanSends(agent, profile, [human]);
  await recordHumanSends(agent, profile, [human]);
  const recorded = await agent.effects.list(todoA);
  assert.deepEqual(recorded.map(effect => [effect.operationId, effect.kind, effect.state, effect.maxAttempts]),
    [['hoopoe:human:message-1', 'hoopoe.human', 'pending', 10]]);
  await agent.dispatchEffects();
  await agent.dispatchEffects();
  assert.deepEqual(sends, ['message-1'], 'the action journal sends once for repeated polls');
  assert.equal(authorizes, 0, 'a person message is authorized by its action row, not the Chief gate');
  assert.equal((await agent.effects.get(todoA, 'hoopoe:human:message-1'))?.state, 'confirmed');
  store.close();
});

test('manual mode removes every Todo scope and auto restores the same pending effects', () => {
  const manual: Poll = { profile, mode: 'manual', todos: ['todo-a'], events: [] };
  assert.deepEqual(scopesFor(manual), [scopeOf(profile, null)]);
  const auto: Poll = { ...manual, mode: 'auto' };
  assert.deepEqual(scopesFor(auto), [scopeOf(profile, null), todoA]);
});

test('an inbox resolution is validated before it reaches the effect store', async () => {
  const store = new SqliteDocumentStore(join(dir, 'resolve.db'));
  const agent: SuperAgent = new SuperAgent({ store, instanceId: 'hoopoe-resolve', scopes: [todoA], definition,
    effects: hoopoeExecutors(async () => ({ code: 2, reply: { message: 'unused' } }), () => agent) });
  await agent.effects.record(todoA, humanIntent(human));
  await assert.rejects(resolveFromInbox(agent, todoA, { operationId: humanIntent(human).operationId, outcome: 'unknown', evidence: 'checked' }),
    { code: 'effect_outcome_invalid' });
  await assert.rejects(resolveFromInbox(agent, todoA, { operationId: humanIntent(human).operationId, outcome: 'absent', evidence: ' ' }),
    { code: 'effect_evidence_required' });
  await assert.rejects(resolveFromInbox(agent, todoA, { outcome: 'absent', evidence: 'checked' }),
    { code: 'effect_operation_required' });
  assert.equal(await resolveFromInbox(agent, todoA, { operationId: humanIntent(human).operationId, outcome: 'absent', evidence: 'worker has no such message' }), undefined);
  store.close();
});
