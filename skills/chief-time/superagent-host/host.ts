import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { SuperAgent, type AgentDefinition, type Scope } from '@superagent/core';
import { SqliteDocumentStore } from '@superagent/core/adapters/sqlite';

export type BridgeReply = { code: number; reply: Record<string, any> };

export function bridgeFor(root: string) {
  return (request: Record<string, unknown>): Promise<BridgeReply> => new Promise((done, fail) => {
    const child = spawn(process.env.CHIEF_PYTHON ?? 'python3', ['-m', 'chief_time.superagent_bridge'],
      { stdio: ['pipe', 'pipe', 'inherit'] });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.on('error', fail);
    child.on('close', code => {
      try { done({ code: code ?? 1, reply: JSON.parse(out) }); } catch { fail(new Error('bridge reply is not JSON: ' + out.slice(0, 200))); }
    });
    child.stdin.end(JSON.stringify({ ...request, root }));
  });
}

type InboxRow = { id: string; todo: string | null; topic: string | null; kind: string; payload: unknown; created: number };
type Poll = { profile: string; mode: string; todos: string[]; events: InboxRow[] };

export const scopeOf = (profile: string, todo: string | null): Scope => ({ module: 'hoopoe', owner: profile, workRef: todo ?? 'profile' });

async function main() {
  const { values } = parseArgs({ options: { root: { type: 'string' }, interval: { type: 'string', default: '10' } } });
  if (!values.root) throw new Error('--root is required');
  const root = resolve(values.root);
  const bridge = bridgeFor(root);
  const intervalMs = Number(values.interval) * 1000;
  mkdirSync(join(root, 'superagent'), { recursive: true, mode: 0o700 });
  const store = new SqliteDocumentStore(join(root, 'superagent', 'superagent.db'));
  let scopes: Scope[] = [];
  const definition: AgentDefinition = {
    instructions: () => '',
    runtime: () => ({ run: async () => ({ state: 'failed', error: 'chief runtime not wired', retryable: true }) }),
  };
  const agent = new SuperAgent({ store, instanceId: 'hoopoe-' + process.pid, scopes: async () => scopes, definition });
  const log = (value: object) => console.log(JSON.stringify({ at: new Date().toISOString(), ...value }));
  for (;;) {
    const { code, reply } = await bridge({ op: 'poll' });
    if (code !== 0) {
      log({ poll: 'failed', code, error: reply.message });
    } else {
      const poll = reply as Poll;
      if (poll.mode === 'stopped') break;
      scopes = [scopeOf(poll.profile, null), ...poll.todos.map(todo => scopeOf(poll.profile, todo))];
      for (const row of poll.events) {
        await agent.submit(scopeOf(poll.profile, row.todo), { eventId: 'hoopoe:inbox:' + row.id, source: 'hoopoe',
          kind: row.kind, occurredAt: Math.round(row.created * 1000), payload: row });
      }
      if (poll.events.length) {
        await bridge({ op: 'ack', ids: poll.events.map(row => row.id) });
        log({ ingested: poll.events.map(row => row.kind + ':' + row.id) });
      }
    }
    await new Promise(wake => setTimeout(wake, intervalMs));
  }
  await agent.stop();
  store.close?.();
  log({ stopped: root });
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch(error => { console.error(error); process.exit(1); });
}
