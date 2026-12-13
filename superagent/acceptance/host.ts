import { spawn } from 'node:child_process';
import { appendFile, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openSqliteDocumentStore } from '../src/adapters/sqlite.js';
import { openMysqlDocumentStore } from '../src/adapters/mysql.js';
import { readSnapshotFile, writeSnapshotFile, type SnapshotStore } from '../src/snapshot.js';
import {
  SuperAgent, type AgentDefinition, type AgentEvent, type OutboxMessage, type OutboxTransport,
  type RuntimeInput, type RuntimeOutcome, type Scope, type SendResult,
} from '../src/index.js';

const scope: Scope = {
  module: process.env.SUPERAGENT_MODULE ?? 'acceptance',
  owner: process.env.SUPERAGENT_OWNER ?? 'owner',
  workRef: process.env.SUPERAGENT_WORK ?? 'main',
};
const workspace = process.env.SUPERAGENT_WORKSPACE ?? process.cwd();
const hostId = process.env.SUPERAGENT_HOST ?? 'host-' + process.pid;
const claimLeaseMs = Number(process.env.SUPERAGENT_CLAIM_LEASE_MS ?? 60_000);
const codex = process.env.SUPERAGENT_CODEX_BIN ?? join(process.cwd(), 'node_modules/.bin/codex');
const runsLog = process.env.SUPERAGENT_RUNS_LOG ?? join(workspace, 'runs.log');

async function mark(line: string) {
  await appendFile(runsLog, line + '\n');
}

function runCommand(command: string, args: string[], timeout: number): Promise<{ stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { stdio: ['pipe', 'pipe', 'pipe'] });
    let stdout = '', stderr = '';
    const timer = setTimeout(() => { child.kill('SIGKILL'); reject(new Error('runtime_timeout')); }, timeout);
    child.stdout.on('data', chunk => { stdout += chunk; });
    child.stderr.on('data', chunk => { stderr += chunk; });
    child.on('error', error => { clearTimeout(timer); reject(error); });
    child.on('close', code => {
      clearTimeout(timer);
      if (code === 0) resolve({ stdout, stderr });
      else reject(new Error('runtime_exit_' + code + ': ' + stderr.slice(-2000)));
    });
    child.stdin.end();
  });
}

class FileOutboxTransport implements OutboxTransport {
  private readonly path = join(workspace, 'outbox.jsonl');
  async send(message: OutboxMessage): Promise<SendResult> {
    await appendFile(this.path, JSON.stringify({ messageId: message.messageId, recipient: message.recipient, body: message.body }) + '\n');
    if (process.env.SUPERAGENT_OUTBOX_UNKNOWN === '1') throw new Error('synthetic unknown receipt');
    return { status: 'sent', receipt: { file: 'outbox.jsonl' } };
  }
  async status(message: OutboxMessage): Promise<'sent' | 'failed' | 'unknown'> {
    try {
      const lines = (await readFile(this.path, 'utf8')).split('\n').filter(Boolean).map(line => JSON.parse(line) as { messageId: string });
      return lines.some(line => line.messageId === message.messageId) ? 'sent' : 'unknown';
    } catch { return 'unknown'; }
  }
}

const definition: AgentDefinition = {
  instructions: (_scope, event) => 'Acceptance run for ' + event.eventId,
  policy: () => process.env.SUPERAGENT_POLICY === 'deny' ? 'deny' : 'allow',
  approve: () => process.env.SUPERAGENT_APPROVE === 'deny' ? 'deny' : 'allow',
  runtime: () => ({
    async run(input: RuntimeInput): Promise<RuntimeOutcome> {
      const raw = input.event.payload as Record<string, unknown>;
      let payload = (raw.timer === true && raw.payload && typeof raw.payload === 'object'
        ? raw.payload : raw) as Record<string, unknown>;
      if (input.event.kind === 'deferred.answer') {
        const waitId = String((input.event.payload as { waitId: string }).waitId);
        const request = await agent.deferred.get(scope, waitId);
        if (request?.sourceRequestId) {
          const original = await agent.events.get(scope, request.sourceRequestId);
          if (original) payload = original.payload as Record<string, unknown>;
        }
      }
      await mark('start ' + input.event.eventId + ' ' + input.sessionId + ' ' + (input.resumed ? 'resumed' : 'new'));
      if (process.env.SUPERAGENT_CRASH_AFTER_START === '1') process.exit(77);
      if (payload.needsApproval === true && input.event.kind !== 'deferred.answer') {
        return { state: 'deferred', question: String(payload.question ?? 'Approve the write?'),
          kind: 'approval', operation: { connector: 'file', name: 'write',
            params: JSON.stringify({ path: String(payload.path ?? 'approved.txt') }) } };
      }
      const instruction = String(payload.instruction ?? 'Reply with DONE.');
      const prompt = [
        'You are the real runtime inside an isolated acceptance workspace.',
        'Follow the instruction by using your tools in the current workspace.',
        'Then reply with one short line. Do not ask questions.',
        'Instruction: ' + instruction,
      ].join('\n');
      const { stdout } = await runCommand(codex, ['exec', '--skip-git-repo-check', '-C', workspace,
        '--dangerously-bypass-approvals-and-sandbox', '--json', prompt], 180_000);
      let reply = '';
      for (const line of stdout.split('\n')) {
        if (!line.trim()) continue;
        try {
          const event = JSON.parse(line) as { type?: string; item?: { type?: string; text?: string } };
          if (event.type === 'item.completed' && event.item?.type === 'agent_message' && event.item.text) reply = event.item.text;
        } catch { /* Codex may print non-JSON progress lines. */ }
      }
      const memory = Array.isArray(payload.memory) ? payload.memory.filter((item): item is string => typeof item === 'string')
        .map(text => ({ text })) : [{ text: 'completed ' + input.event.eventId }];
      return { state: 'completed', reply: { recipient: 'owner', body: reply || 'DONE' }, memory,
        ...(typeof payload.summary === 'string' ? { summary: payload.summary } : {}) };
    },
  }),
};

type HostStore = SnapshotStore & { reset(): void | Promise<void> };
let store: HostStore;
let close: () => void | Promise<void>;
if (process.env.SUPERAGENT_STORE === 'mysql') {
  const specifier = 'mysql2/promise';
  const mysql = await import(specifier) as { createPool(url: string): any };
  const opened = await openMysqlDocumentStore(mysql.createPool(process.env.SUPERAGENT_MYSQL_URL!));
  store = opened.store;
  close = opened.close;
} else {
  const sqlitePath = process.env.SUPERAGENT_SQLITE_PATH ?? join(workspace, 'state.db');
  const opened = openSqliteDocumentStore(sqlitePath);
  store = opened.store;
  close = opened.close;
}
const agent = new SuperAgent({
  store, instanceId: hostId, scopes: [scope], definition,
  outbox: new FileOutboxTransport(), claimLeaseMs,
  runLeaseMs: Number(process.env.SUPERAGENT_RUN_LEASE_MS ?? 120_000),
  logger: { error: (message, detail) => console.error(message, detail instanceof Error ? detail.message : detail) },
});

const [command, ...args] = process.argv.slice(2);
try {
  if (command === 'reset') {
    await store.reset();
  } else if (command === 'snapshot') {
    const snapshot = await store.snapshot();
    await writeSnapshotFile(args[0]!, snapshot);
    console.log(JSON.stringify({ codec: snapshot.codec, count: snapshot.count, checksum: snapshot.checksum }));
  } else if (command === 'import') {
    const result = await store.importSnapshot(await readSnapshotFile(args[0]!));
    console.log(JSON.stringify(result));
  } else if (command === 'submit') {
    const [eventId, kind, payload] = args;
    await agent.submit(scope, { eventId: eventId!, source: 'acceptance', kind: kind!, occurredAt: Date.now(),
      payload: JSON.parse(payload ?? '{}') });
  } else if (command === 'timer') {
    const [scheduleId, dueAt, interval, payload] = args;
    await agent.schedule(scope, { scheduleId: scheduleId!, dueAt: Number(dueAt),
      ...(Number(interval) > 0 ? { intervalMinutes: Number(interval) } : {}), payload: JSON.parse(payload ?? '{}') });
  } else if (command === 'answer') {
    const answered = await agent.answer(scope, args[0]!, args[1] ?? 'approve');
    console.log(JSON.stringify(answered));
  } else if (command === 'run') {
    if (args.includes('--serve')) {
      agent.start();
      const exitAfter = Number(process.env.SUPERAGENT_EXIT_AFTER_MS ?? 0);
      if (exitAfter > 0) await new Promise(resolve => setTimeout(resolve, exitAfter));
      else await new Promise(resolve => process.on('SIGTERM', resolve).on('SIGINT', resolve));
    } else {
      await agent.tick();
      // A timer delivered in this tick may create an event for the same tick.
      await agent.tick();
    }
  } else if (command === 'outbox') {
    await agent.dispatchOutbox();
  } else if (command === 'status') {
    const health = await agent.health(scope);
    const event = args[0] ? await agent.events.get(scope, args[0]) : undefined;
    const timers = await agent.timers.list(scope);
    const outbox = (await agent.outbox.list(scope)).map(message => ({ messageId: message.messageId,
      recipient: message.recipient, body: message.body, state: message.state, attempts: message.attempts }));
    console.log(JSON.stringify({ health, event, timers, outbox }, null, 2));
  } else {
    throw new Error('unknown command: ' + command);
  }
} finally {
  await agent.stop();
  await close();
}
