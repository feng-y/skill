import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  AgentEventInbox, AgentTimers, DeferredRequests, SuperAgentError, nextAgentTimerAt,
} from '../src/index.js';
import { MemoryDocumentStore } from '../src/testing.js';

test('the public entry exposes a durable work index that advances each key once', async () => {
  const store = new MemoryDocumentStore();
  const inbox = new AgentEventInbox<string, { pending: string[] }>(store, 'test', () => ({ pending: [] }), 'owner');
  await store.transaction(async db => {
    const index = await inbox.index(db, true);
    await inbox.writeIndex(index.revision, ['a', 'b'], db);
    await inbox.write('a', 0, { pending: ['one'] }, db);
    await inbox.write('b', 0, { pending: ['two'] }, db);
  });
  const seen: string[] = [];
  await inbox.advance(async key => {
    seen.push(key);
    await store.transaction(async db => {
      const current = await inbox.read(key, db, true);
      await inbox.write(key, current.revision, { pending: [] }, db);
      const index = await inbox.index(db, true);
      await inbox.writeIndex(index.revision, index.value.filter(item => item !== key), db);
    });
  }, error => { throw error; });
  assert.deepEqual(seen.sort(), ['a', 'b']);
  const again: string[] = [];
  await inbox.advance(async key => { again.push(key); }, error => { throw error; });
  assert.deepEqual(again, []);
});

test('timers report due entries and advance overdue intervals without replaying every miss', () => {
  const start = 1_000_000;
  assert.equal(nextAgentTimerAt(start, 5, start), start + 5 * 60_000);
  assert.equal(nextAgentTimerAt(start, 5, start + 12 * 60_000), start + 15 * 60_000);
  assert.throws(() => nextAgentTimerAt(start, 0, start), SuperAgentError);
});

test('deferred requests bind an immutable operation and answer once', async () => {
  const store = new MemoryDocumentStore();
  const waits = new DeferredRequests(store);
  const waitId = '11111111-1111-4111-8111-111111111111';
  const request = { waitId, workRef: 'work', sourceRunId: 'run', kind: 'approval' as const,
    recipientRole: 'owner', question: 'Send?', targetRevision: 1,
    operation: { connector: 'demo', name: 'send', params: '{}' }, operationDigest: '' };
  const digest = (await import('../src/deferred.js')).operationDigest(request.operation);
  await waits.open({ owner: 'owner' }, { ...request, operationDigest: digest });
  const first = await waits.answer({ owner: 'owner' }, { waitId, role: 'owner', text: 'approve' });
  const second = await waits.answer({ owner: 'owner' }, { waitId, role: 'owner', text: 'approve' });
  assert.equal(first.duplicate, false);
  assert.equal(second.duplicate, true);
  assert.equal(await waits.consume({ owner: 'owner' }, waitId, request.operation), true);
  // A retried Run after a crash re-consumes the same approval instead of losing it.
  assert.equal(await waits.consume({ owner: 'owner' }, waitId, request.operation), true);
});
