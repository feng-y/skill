import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const root = new URL('..', import.meta.url).pathname;
const host = join(root, 'acceptance/host.ts');
const tsx = join(root, 'node_modules/.bin/tsx');
const codex = process.env.SUPERAGENT_CODEX_BIN ?? 'codex';
const workspace = await mkdtemp(join(tmpdir(), 'superagent-acceptance-'));
const runs = join(workspace, 'runs.log');
const database = join(workspace, 'state.db');
const baseEnv = {
  ...process.env,
  SUPERAGENT_SQLITE_PATH: database,
  SUPERAGENT_WORKSPACE: workspace,
  SUPERAGENT_RUNS_LOG: runs,
  SUPERAGENT_CODEX_BIN: codex,
  SUPERAGENT_CLAIM_LEASE_MS: '300000',
  SUPERAGENT_RUN_LEASE_MS: '300000',
};

async function call(args: string[], env: Record<string, string | undefined> = {}): Promise<string> {
  const result = spawnSync(tsx, [host, ...args], { cwd: root, env: { ...baseEnv, ...env }, encoding: 'utf8', timeout: 180_000 });
  if (result.status !== 0) throw new Error(args.join(' ') + ' failed: ' + (result.stderr || result.stdout));
  return result.stdout;
}

async function callAsync(args: string[], env: Record<string, string | undefined> = {}): Promise<string> {
  return new Promise((resolve, reject) => {
    const child = spawn(tsx, [host, ...args], { cwd: root, env: { ...baseEnv, ...env } });
    let stdout = '', stderr = '';
    child.stdout.on('data', chunk => { stdout += chunk; });
    child.stderr.on('data', chunk => { stderr += chunk; });
    child.on('close', code => code === 0 ? resolve(stdout) : reject(new Error(args.join(' ') + ' exited ' + code + ': ' + stderr)));
  });
}

async function status(eventId?: string, env: Record<string, string | undefined> = {}) {
  return JSON.parse(await call(['status', ...(eventId ? [eventId] : [])], env)) as {
    health: { events: number; timers: number; runs: number; outbox: number; unconfirmed: number };
    event?: { state: string; ack?: { detail?: string } };
    timers: Record<string, { dueAt: number }>;
    outbox: Array<{ messageId: string; body: string; state: string }>;
  };
}

const starts = async (eventId: string) => (existsSync(runs) ? (await readFile(runs, 'utf8')).split('\n')
  .filter(line => line.startsWith('start ' + eventId + ' ')).length : 0);

await call(['reset']);
console.log('workspace', workspace);

// 1. A real event becomes a real Run, a file write, Memory and an Outbox record.
await call(['submit', 'e1', 'message', JSON.stringify({
  instruction: 'Write the exact text ACCEPT_ONE to note.txt and reply with exactly RUNTIME_ONE',
  memory: ['first real fact'], summary: 'first',
})]);
await call(['run', '--once']);
assert.equal((await readFile(join(workspace, 'note.txt'), 'utf8')).trim(), 'ACCEPT_ONE');
let current = await status('e1');
assert.equal(current.event?.state, 'done');
assert.equal(current.outbox.some(message => message.body.length > 0), true);
assert.equal((await status()).health.events, 0);
assert.equal(await starts('e1') >= 1, true);
console.log('PASS event -> real Runtime -> file -> Memory -> Outbox');

// 2. A timer fires after a process restart and creates a new Run.
const dueAt = Date.now() + 150;
await call(['timer', 't1', String(dueAt), '0', JSON.stringify({
  instruction: 'Write the exact text TIMER_ONE to timer.txt and reply with exactly TIMER_DONE',
})]);
await new Promise(resolve => setTimeout(resolve, 250));
await call(['run', '--once']);
assert.equal((await readFile(join(workspace, 'timer.txt'), 'utf8')).trim(), 'TIMER_ONE');
assert.equal((await status()).health.timers, 0);
console.log('PASS timer -> event -> real Run after host restart');

// 3. A duplicated stable event id runs once.
await call(['submit', 'dup', 'message', JSON.stringify({ instruction: 'Write DUP to dup.txt and reply DUP' })]);
await call(['submit', 'dup', 'message', JSON.stringify({ instruction: 'Write DUP to dup.txt and reply DUP' })]);
await call(['run', '--once']);
assert.equal(await starts('dup'), 1);
console.log('PASS duplicate event id -> one Run');

// 4. Deferred approval survives a process restart and resumes the original work.
await call(['submit', 'd1', 'message', JSON.stringify({
  needsApproval: true, path: 'approved.txt', question: 'Approve the write?',
  instruction: 'Write the exact text APPROVED to approved.txt and reply APPROVED',
})]);
await call(['run', '--once']);
assert.equal(existsSync(join(workspace, 'approved.txt')), false);
current = await status('d1');
assert.equal(current.event?.state, 'deferred');
const waitId = current.event?.ack?.detail;
assert(waitId);
const resumed = JSON.parse(await call(['answer', waitId, 'approve'])) as { eventId: string };
await call(['run', '--once']);
assert.equal((await readFile(join(workspace, 'approved.txt'), 'utf8')).trim(), 'APPROVED');
assert.equal((await status(resumed.eventId)).event?.state, 'done');
console.log('PASS deferred approval -> restart -> checked resume');

// 5. A denied recheck stops the resumed work.
await call(['submit', 'd2', 'message', JSON.stringify({
  needsApproval: true, path: 'denied.txt', instruction: 'Write DENIED to denied.txt and reply DENIED',
})]);
await call(['run', '--once']);
const deniedWait = (await status('d2')).event?.ack?.detail;
assert(deniedWait);
const deniedResume = JSON.parse(await call(['answer', deniedWait, 'approve'])) as { eventId: string };
await call(['run', '--once'], { SUPERAGENT_APPROVE: 'deny' });
assert.equal(existsSync(join(workspace, 'denied.txt')), false);
assert.equal((await status(deniedResume.eventId)).event?.state, 'failed');
console.log('PASS permission recheck denies the resume');

// 6. A killed host leaves a claimed event; a later process reclaims it after the lease.
await call(['submit', 'c1', 'message', JSON.stringify({ instruction: 'Write CRASH_ONE to crash.txt and reply CRASH' })]);
const crashed = spawnSync(tsx, [host, 'run', '--once'], { cwd: root,
  env: { ...baseEnv, SUPERAGENT_CRASH_AFTER_START: '1', SUPERAGENT_CLAIM_LEASE_MS: '1500', SUPERAGENT_RUN_LEASE_MS: '1500' },
  encoding: 'utf8' });
assert.equal(crashed.status, 77);
await new Promise(resolve => setTimeout(resolve, 1_800));
await call(['run', '--once']);
assert.equal((await readFile(join(workspace, 'crash.txt'), 'utf8')).trim(), 'CRASH_ONE');
assert.equal(await starts('c1'), 2);
assert.equal((await status('c1')).event?.state, 'done');
console.log('PASS process death -> lease expiry -> reclaim');

// 7. Two hosts racing on one event produce one Run.
await call(['submit', 'p1', 'message', JSON.stringify({ instruction: 'Write PARALLEL to parallel.txt and reply PARALLEL' })]);
await Promise.all([callAsync(['run', '--once'], { SUPERAGENT_HOST: 'parallel-a' }),
  callAsync(['run', '--once'], { SUPERAGENT_HOST: 'parallel-b' })]);
assert.equal(await starts('p1'), 1);
assert.equal((await readFile(join(workspace, 'parallel.txt'), 'utf8')).trim(), 'PARALLEL');
console.log('PASS concurrent claim -> one Run');

// 8. An unknown Outbox receipt is reconciled, not resent.
await call(['submit', 'o1', 'message', JSON.stringify({
  instruction: 'Write OUTBOX_ONE to outbox.txt and reply OUTBOX_REPLY',
})]);
await call(['run', '--once'], { SUPERAGENT_OUTBOX_UNKNOWN: '1' });
current = await status('o1');
assert.equal(current.outbox.some(message => message.state === 'unconfirmed'), true);
const before = (await readFile(join(workspace, 'outbox.jsonl'), 'utf8')).split('\n').filter(Boolean).length;
await call(['outbox']);
current = await status('o1');
assert.equal(current.outbox.some(message => message.state === 'sent'), true);
const after = (await readFile(join(workspace, 'outbox.jsonl'), 'utf8')).split('\n').filter(Boolean).length;
assert.equal(after, before);
console.log('PASS unknown Outbox receipt -> reconcile without resend');

// 9. Two scopes run concurrently on one database without sharing events or state.
await call(['submit', 'alpha1', 'message', JSON.stringify({ instruction: 'Write ALPHA to alpha.txt and reply ALPHA' })],
  { SUPERAGENT_MODULE: 'alpha' });
await call(['submit', 'beta1', 'message', JSON.stringify({ instruction: 'Write BETA to beta.txt and reply BETA' })],
  { SUPERAGENT_MODULE: 'beta' });
await Promise.all([callAsync(['run', '--once'], { SUPERAGENT_MODULE: 'alpha' }),
  callAsync(['run', '--once'], { SUPERAGENT_MODULE: 'beta' })]);
assert.equal((await readFile(join(workspace, 'alpha.txt'), 'utf8')).trim(), 'ALPHA');
assert.equal((await readFile(join(workspace, 'beta.txt'), 'utf8')).trim(), 'BETA');
assert.equal((await status('alpha1', { SUPERAGENT_MODULE: 'alpha' })).event?.state, 'done');
assert.equal((await status('beta1', { SUPERAGENT_MODULE: 'beta' })).event?.state, 'done');
assert.equal((await status('beta1', { SUPERAGENT_MODULE: 'alpha' })).event, undefined);
console.log('PASS two scopes concurrently -> isolated events and Runs');

console.log(JSON.stringify({ workspace, runs: (await readFile(runs, 'utf8')).split('\n').filter(Boolean).length }, null, 2));
