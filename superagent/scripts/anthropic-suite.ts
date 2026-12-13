import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

/**
 * Executable Anthropic custom-build suite. Each case runs in an isolated workspace and SQLite
 * file, spawns the real acceptance host (real Codex runtime), and asserts only observable state.
 * Select with --case <id> (repeatable) or --all; --list prints the case ids.
 *
 * Levels: contract = component state only; host = host integration with a real runtime;
 * runtime = the model must choose the action from a natural-language task.
 */

const root = new URL('..', import.meta.url).pathname;
const host = join(root, 'acceptance/host.ts');
const tsx = join(root, 'node_modules/.bin/tsx');
const codex = process.env.SUPERAGENT_CODEX_BIN ?? 'codex';

type Ctx = {
  id: string;
  workspace: string;
  runs: string;
  database: string;
  call(args: string[], env?: Record<string, string | undefined>): Promise<string>;
  callAsync(args: string[], env?: Record<string, string | undefined>): Promise<string>;
  failed(args: string[], env?: Record<string, string | undefined>): { status: number | null; output: string };
  lines(): Promise<string[]>;
  starts(id: string): Promise<number>;
  status(eventId?: string, env?: Record<string, string | undefined>): Promise<{
    health: { events: number; timers: number; runs: number; outbox: number; unconfirmed: number };
    event?: { state: string; ack?: { detail?: string }; payload?: unknown };
    timers: Record<string, { dueAt: number; missed?: number }>;
    outbox: Array<{ messageId: string; body: string; state: string; attempts: number }>;
  }>;
  sessionOf(eventId: string): Promise<string | undefined>;
  waitFor(path: string, timeoutMs: number): Promise<boolean>;
  outboxCount(): Promise<number>;
  env(extra?: Record<string, string | undefined>): Record<string, string | undefined>;
};

async function makeCtx(id: string): Promise<Ctx> {
  const workspace = await mkdtemp(join(tmpdir(), 'superagent-case-' + id + '-'));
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
  const env = (extra: Record<string, string | undefined> = {}) => ({ ...baseEnv, ...extra });
  const call = async (args: string[], extra: Record<string, string | undefined> = {}) => {
    const result = spawnSync(tsx, [host, ...args], { cwd: root, env: env(extra), encoding: 'utf8', timeout: 240_000 });
    if (result.status !== 0) throw new Error(args.join(' ') + ' failed: ' + (result.stderr || result.stdout));
    return result.stdout;
  };
  const callAsync = (args: string[], extra: Record<string, string | undefined> = {}) => new Promise<string>((resolve, reject) => {
    const child = spawn(tsx, [host, ...args], { cwd: root, env: env(extra) });
    let stdout = '', stderr = '';
    child.stdout.on('data', chunk => { stdout += chunk as string; });
    child.stderr.on('data', chunk => { stderr += chunk as string; });
    child.on('close', code => code === 0 ? resolve(stdout) : reject(new Error(args.join(' ') + ' exited ' + code + ': ' + stderr)));
  });
  const failed = (args: string[], extra: Record<string, string | undefined> = {}) => {
    const result = spawnSync(tsx, [host, ...args], { cwd: root, env: env(extra), encoding: 'utf8', timeout: 240_000 });
    return { status: result.status, output: (result.stderr || '') + (result.stdout || '') };
  };
  const lines = async () => existsSync(runs) ? (await readFile(runs, 'utf8')).split('\n').filter(Boolean) : [];
  const ctx: Ctx = {
    id, workspace, runs, database, call, callAsync, failed, lines,
    async starts(eventId) {
      return (await lines()).filter(line => line.startsWith('start ' + eventId + ' ')).length;
    },
    async status(eventId, extra = {}) {
      return JSON.parse(await call(['status', ...(eventId ? [eventId] : [])], extra)) as Awaited<ReturnType<Ctx['status']>>;
    },
    async sessionOf(eventId) {
      return (await lines()).find(line => line.startsWith('start ' + eventId + ' '))?.split(' ')[2];
    },
    async waitFor(path, timeoutMs) {
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        if (existsSync(path)) return true;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      return existsSync(path);
    },
    async outboxCount() {
      return existsSync(join(workspace, 'outbox.jsonl'))
        ? (await readFile(join(workspace, 'outbox.jsonl'), 'utf8')).split('\n').filter(Boolean).length : 0;
    },
    env,
  };
  await call(['reset']);
  return ctx;
}

type Case = { id: string; level: 'contract' | 'host' | 'runtime'; run(ctx: Ctx): Promise<void> };
const cases: Case[] = [];
const add = (id: string, level: Case['level'], run: Case['run']) => cases.push({ id, level, run });

add('L1', 'host', async ctx => {
  await ctx.call(['submit', 'e1', 'message', JSON.stringify({
    instruction: 'Write the exact text ACCEPT_ONE to note.txt and reply with exactly RUNTIME_ONE', memory: ['first real fact'], summary: 'first' })]);
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'note.txt'), 'utf8')).trim(), 'ACCEPT_ONE');
  assert.equal((await ctx.status('e1')).event?.state, 'done');
  assert((await ctx.status('e1')).outbox.length > 0);
});

add('L2', 'host', async ctx => {
  const dueAt = Date.now() + 150;
  await ctx.call(['timer', 't1', String(dueAt), '0', JSON.stringify({
    instruction: 'Write the exact text TIMER_ONE to timer.txt and reply with exactly TIMER_DONE' })]);
  await new Promise(resolve => setTimeout(resolve, 250));
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'timer.txt'), 'utf8')).trim(), 'TIMER_ONE');
  assert.equal((await ctx.status()).health.timers, 0);
});

add('L3', 'host', async ctx => {
  const payload = JSON.stringify({ instruction: 'Write DUP to dup.txt and reply DUP' });
  await ctx.call(['submit', 'dup', 'message', payload]);
  await ctx.call(['submit', 'dup', 'message', payload]);
  await ctx.call(['run', '--once']);
  assert.equal(await ctx.starts('dup'), 1);
});

add('L4', 'host', async ctx => {
  await ctx.call(['submit', 'd1', 'message', JSON.stringify({ needsApproval: true, path: 'approved.txt',
    question: 'Approve the write?', instruction: 'Write the exact text APPROVED to approved.txt and reply APPROVED' })]);
  await ctx.call(['run', '--once']);
  assert.equal(existsSync(join(ctx.workspace, 'approved.txt')), false);
  const waitId = (await ctx.status('d1')).event?.ack?.detail;
  assert(waitId);
  const resumed = JSON.parse(await ctx.call(['answer', waitId, 'approve'])) as { eventId: string };
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'approved.txt'), 'utf8')).trim(), 'APPROVED');
  assert.equal((await ctx.status(resumed.eventId)).event?.state, 'done');
});

add('L5', 'host', async ctx => {
  await ctx.call(['submit', 'd2', 'message', JSON.stringify({ needsApproval: true, path: 'denied.txt',
    instruction: 'Write DENIED to denied.txt and reply DENIED' })]);
  await ctx.call(['run', '--once']);
  const waitId = (await ctx.status('d2')).event?.ack?.detail;
  assert(waitId);
  const resumed = JSON.parse(await ctx.call(['answer', waitId, 'approve'])) as { eventId: string };
  await ctx.call(['run', '--once'], { SUPERAGENT_APPROVE: 'deny' });
  assert.equal(existsSync(join(ctx.workspace, 'denied.txt')), false);
  assert.equal((await ctx.status(resumed.eventId)).event?.state, 'failed');
});

add('L6', 'host', async ctx => {
  await ctx.call(['submit', 'c1', 'message', JSON.stringify({ instruction: 'Write CRASH_ONE to crash.txt and reply CRASH' })]);
  const crashed = ctx.failed(['run', '--once'], { SUPERAGENT_CRASH_AFTER_START: '1',
    SUPERAGENT_CLAIM_LEASE_MS: '1500', SUPERAGENT_RUN_LEASE_MS: '1500' });
  assert.equal(crashed.status, 77);
  await new Promise(resolve => setTimeout(resolve, 1800));
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'crash.txt'), 'utf8')).trim(), 'CRASH_ONE');
  assert.equal(await ctx.starts('c1'), 2);
});

add('L7', 'host', async ctx => {
  await ctx.call(['submit', 'p1', 'message', JSON.stringify({ instruction: 'Write PARALLEL to parallel.txt and reply PARALLEL' })]);
  await Promise.all([
    ctx.callAsync(['run', '--once'], { SUPERAGENT_HOST: 'parallel-a' }),
    ctx.callAsync(['run', '--once'], { SUPERAGENT_HOST: 'parallel-b' }),
  ]);
  assert.equal(await ctx.starts('p1'), 1);
});

add('L8', 'host', async ctx => {
  await ctx.call(['submit', 'o1', 'message', JSON.stringify({ instruction: 'Write OUTBOX_ONE to outbox.txt and reply OUTBOX_REPLY' })]);
  await ctx.call(['run', '--once'], { SUPERAGENT_OUTBOX_UNKNOWN: '1' });
  assert((await ctx.status('o1')).outbox.some(message => message.state === 'unconfirmed'));
  const before = await ctx.outboxCount();
  await ctx.call(['outbox']);
  const after = await ctx.outboxCount();
  assert((await ctx.status('o1')).outbox.some(message => message.state === 'sent'));
  assert.equal(after, before);
});

add('L9', 'host', async ctx => {
  await ctx.call(['submit', 'alpha1', 'message', JSON.stringify({ instruction: 'Write ALPHA to alpha.txt and reply ALPHA' })],
    { SUPERAGENT_MODULE: 'alpha' });
  await ctx.call(['submit', 'beta1', 'message', JSON.stringify({ instruction: 'Write BETA to beta.txt and reply BETA' })],
    { SUPERAGENT_MODULE: 'beta' });
  await Promise.all([ctx.callAsync(['run', '--once'], { SUPERAGENT_MODULE: 'alpha' }),
    ctx.callAsync(['run', '--once'], { SUPERAGENT_MODULE: 'beta' })]);
  assert.equal((await readFile(join(ctx.workspace, 'alpha.txt'), 'utf8')).trim(), 'ALPHA');
  assert.equal((await readFile(join(ctx.workspace, 'beta.txt'), 'utf8')).trim(), 'BETA');
});

add('L10', 'host', async ctx => {
  await ctx.call(['submit', 'long1', 'message', JSON.stringify({ instruction: 'Write LONG to long.txt and reply LONG', sleepMs: 4000 })]);
  await ctx.call(['run', '--once'], { SUPERAGENT_CLAIM_LEASE_MS: '1500', SUPERAGENT_RUN_LEASE_MS: '2000' });
  assert.equal((await ctx.status('long1')).event?.state, 'done');
  assert.equal(await ctx.starts('long1'), 1);
});

add('L11', 'host', async ctx => {
  await ctx.call(['submit', 'd3', 'message', JSON.stringify({ needsApproval: true, path: 'busy-approved.txt',
    instruction: 'Write BUSY_APPROVED to busy-approved.txt and reply BUSY' })]);
  await ctx.call(['run', '--once']);
  const waitId = (await ctx.status('d3')).event?.ack?.detail;
  assert(waitId);
  await ctx.call(['submit', 'hold1', 'message', JSON.stringify({ sleepMs: 8000, instruction: 'Reply HOLD' })]);
  const holding = ctx.callAsync(['run', '--once'], { SUPERAGENT_HOST: 'busy-a' });
  await new Promise(resolve => setTimeout(resolve, 1000));
  const answer = JSON.parse(await ctx.call(['answer', waitId, 'approve'])) as { eventId: string };
  await ctx.call(['run', '--once'], { SUPERAGENT_HOST: 'busy-b', SUPERAGENT_CLAIM_LEASE_MS: '1500', SUPERAGENT_RUN_LEASE_MS: '1500' });
  assert.equal(JSON.parse(await ctx.call(['wait', waitId]))?.state, 'approved');
  assert.equal((await ctx.status(answer.eventId)).event?.state, 'pending');
  await holding;
  await new Promise(resolve => setTimeout(resolve, 1800));
  await ctx.call(['run', '--once']);
  assert.equal(JSON.parse(await ctx.call(['wait', waitId]))?.state, 'consumed');
});

add('A1', 'host', async ctx => {
  for (const id of ['a1a', 'a1b', 'a1c']) {
    await ctx.call(['submit', id, 'message', JSON.stringify({ instruction: 'Write A1 to a1.txt' })]);
  }
  const before = await ctx.outboxCount();
  await ctx.call(['run', '--once']);
  assert((await ctx.lines()).some(line => line.startsWith('start a1a,a1b,a1c ')), 'one Run covers the batch');
  assert.equal(await ctx.outboxCount(), before + 1, 'one reply');
});

add('A2', 'host', async ctx => {
  const ingress = ctx.callAsync(['ingress', 'ack1', 'message', JSON.stringify({
    instruction: 'Write ACK to ack.txt and reply ACK', sleepMs: 3000 })], { SUPERAGENT_RUN_INTERVAL_MS: '5000' });
  const ackPath = join(ctx.workspace, 'ack-ack1.json');
  assert(await ctx.waitFor(ackPath, 3000), 'the ingress wrote its ACK');
  const first = JSON.parse(await readFile(ackPath, 'utf8')) as {
    ackMs: number; duplicate: boolean; ackAt: number; claimedAt?: number; finalState?: string };
  assert(first.ackMs < 1000, 'the durable ACK returns before the long Run can finish: ' + first.ackMs + 'ms');
  assert.equal(first.duplicate, true, 'the same source id was deduplicated at ingress');
  assert.equal(first.finalState, undefined, 'the ACK was written before the long Run completed');
  const deadline = Date.now() + 60_000;
  let done: typeof first | undefined;
  while (Date.now() < deadline) {
    done = JSON.parse(await readFile(ackPath, 'utf8')) as typeof first;
    if (done.finalState === 'done') break;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  assert.equal(done?.finalState, 'done');
  assert(done?.claimedAt && done.claimedAt - done.ackAt < 2000, 'the wake claimed the event before the next 5s poll');
  await ingress;
  assert.equal(await ctx.starts('ack1'), 1);
});

add('A3a', 'host', async ctx => {
  await ctx.call(['submit', 'hold2', 'message', JSON.stringify({ sleepMs: 3000, instruction: 'Reply HOLD' })]);
  const holding = ctx.callAsync(['run', '--once'], { SUPERAGENT_HOST: 'hold-a' });
  await new Promise(resolve => setTimeout(resolve, 500));
  await ctx.call(['submit', 'mid1', 'message', JSON.stringify({ instruction: 'Write MID to mid.txt and reply MID' })]);
  await new Promise(resolve => setTimeout(resolve, 500));
  assert.equal(await ctx.starts('mid1'), 0, 'the mid-run event waits');
  await holding;
  await ctx.call(['run', '--once']);
  assert.equal((await ctx.status('mid1')).event?.state, 'done');
});

add('A3b', 'host', async ctx => {
  await ctx.call(['submit', 'sess1', 'message', JSON.stringify({ instruction: 'Reply SESS1' })]);
  await ctx.call(['run', '--once']);
  const session = await ctx.sessionOf('sess1');
  assert(session);
  await ctx.call(['submit', 'sess2', 'message', JSON.stringify({ instruction: 'Reply SESS2' }), session]);
  await ctx.call(['run', '--once']);
  assert.equal(await ctx.sessionOf('sess2'), session);
  assert(!(await ctx.lines()).filter(line => line.startsWith('native ' + session + ' ')).at(-1)?.endsWith(' new'));
  await ctx.call(['submit', 'sess3', 'message', JSON.stringify({ instruction: 'Reply SESS3' })]);
  await ctx.call(['run', '--once']);
  assert.notEqual(await ctx.sessionOf('sess3'), session);
});

add('T1', 'host', async ctx => {
  await ctx.call(['submit', 'fu1', 'message', JSON.stringify({
    instruction: 'Write FU to followup.txt and reply FU', followUpMs: 2000,
    followUpId: 'check-reply', followUpInstruction: 'Write FOLLOWUP to followup-check.txt and reply CHECKED' })]);
  await ctx.call(['run', '--once']);
  const session = await ctx.sessionOf('fu1');
  const followUpHost = ctx.callAsync(['run', '--serve'], { SUPERAGENT_TIMER_INTERVAL_MS: '200', SUPERAGENT_RUN_INTERVAL_MS: '200',
    SUPERAGENT_EXIT_AFTER_MS: '8000' });
  assert(await ctx.waitFor(join(ctx.workspace, 'followup-check.txt'), 15000), 'the follow-up fired without user input');
  await followUpHost;
  const timerSession = (await ctx.lines()).find(line => line.includes('timer:check-reply:'))?.split(' ')[2];
  assert.equal(timerSession, session);
});

add('T2', 'host', async ctx => {
  const NEWS = { SUPERAGENT_MODULE: 'news' };
  const dueAt = Date.now() + 200;
  await ctx.call(['timer', 'news', String(dueAt), '0', JSON.stringify({ instruction: 'Append NEWS to news.txt and reply NEWS' }), '45000'], NEWS);
  await ctx.callAsync(['run', '--serve'], { ...NEWS, SUPERAGENT_TIMER_INTERVAL_MS: '200', SUPERAGENT_RUN_INTERVAL_MS: '200',
    SUPERAGENT_EXIT_AFTER_MS: '50000' });
  const firstRuns = (await ctx.lines()).filter(line => line.startsWith('start timer:news:')).length;
  assert(firstRuns >= 2, 'a real periodic timer delivered multiple occurrences');
  // The process is alive and the next occurrence is far away: no new Run.
  const idleHost = ctx.callAsync(['run', '--serve'], { ...NEWS, SUPERAGENT_TIMER_INTERVAL_MS: '200',
    SUPERAGENT_RUN_INTERVAL_MS: '200', SUPERAGENT_EXIT_AFTER_MS: '6000' });
  await new Promise(resolve => setTimeout(resolve, 1000));
  const idleMark = (await ctx.lines()).length;
  await new Promise(resolve => setTimeout(resolve, 2000));
  assert.equal((await ctx.lines()).length, idleMark, 'an alive idle host makes no model calls');
  await idleHost;
  const timer = (await ctx.status(undefined, NEWS)).timers.news;
  assert(timer, 'the schedule is durable while the host is stopped');
  await new Promise(resolve => setTimeout(resolve, Math.max(0, timer.dueAt + 2 * 45000 + 1000 - Date.now())));
  await ctx.callAsync(['run', '--serve'], { ...NEWS, SUPERAGENT_TIMER_INTERVAL_MS: '200', SUPERAGENT_RUN_INTERVAL_MS: '200',
    SUPERAGENT_EXIT_AFTER_MS: '8000' });
  const missedEvent = await ctx.status('timer:news:' + timer.dueAt, NEWS);
  const missed = (missedEvent.event?.payload as { missed?: number } | undefined)?.missed ?? 0;
  assert(missed >= 2, 'a stopped periodic timer coalesces its missed recurrences: ' + missed);
  assert((await ctx.status(undefined, NEWS)).timers.news!.dueAt > timer.dueAt);
  assert.equal(JSON.parse(await ctx.call(['cancel-timer', 'news'], NEWS)).cancelled, true);
});

add('M1', 'host', async ctx => {
  const MEM = { SUPERAGENT_MODULE: 'mem' };
  await ctx.call(['instructions', JSON.stringify(['Always end with INSTRUCTION_SEEN'])], MEM);
  await ctx.call(['submit', 'm1', 'message', JSON.stringify({ instruction: 'Write M1 to m1.txt and reply M1',
    memory: [{ topic: 'role', text: 'data analyst' }, { topic: 'preference', text: 'concise' },
      { topic: 'issue', text: 'pointer: issue #42, read it from the tracker' }], summary: 'step one done' })], MEM);
  await ctx.call(['run', '--once'], MEM);
  const m1 = (await ctx.lines()).find(line => line.startsWith('memory m1 '));
  assert(m1?.includes('instr=1'));
  await ctx.call(['submit', 'm2', 'message', JSON.stringify({ instruction: 'Write M2 to m2.txt and reply M2', readTopic: 'role' })], MEM);
  await ctx.call(['run', '--once'], MEM);
  const m2 = (await ctx.lines()).find(line => line.startsWith('memory m2 '));
  assert(m2?.includes('notes=3') && m2?.includes('progress=1'));
  assert(Number((await ctx.lines()).find(line => line.startsWith('detail m2 role '))?.split(' ')[3]) > 0);
  await ctx.call(['submit', 'rep1', 'message', JSON.stringify({ instruction: 'Write REP to rep.txt and reply REPEAT_MARKER' })], MEM);
  await ctx.call(['run', '--once'], MEM);
  await ctx.call(['outbox'], MEM);
  const before = await ctx.outboxCount();
  await ctx.call(['submit', 'rep2', 'message', JSON.stringify({ instruction: 'Write REP to rep.txt and reply REPEAT_MARKER', dedupeReported: true })], MEM);
  await ctx.call(['run', '--once'], MEM);
  assert((await ctx.lines()).some(line => line.startsWith('reported-skip rep2')));
  assert.equal(await ctx.outboxCount(), before);
});

add('M2', 'host', async ctx => {
  const MEM = { SUPERAGENT_MODULE: 'mem' };
  await ctx.call(['submit', 'seed', 'message', JSON.stringify({ instruction: 'Reply SEED',
    memory: [{ topic: 'role', text: 'data analyst' }] })], MEM);
  await ctx.call(['run', '--once'], MEM);
  await ctx.call(['submit', 'm3', 'message', JSON.stringify({ instruction: 'Write M3 to m3.txt and reply M3', newSession: true, readTopic: 'role' })], MEM);
  await ctx.call(['run', '--once'], MEM);
  assert((await ctx.lines()).filter(line => line.startsWith('native ')).at(-1)?.endsWith(' new'));
  assert(Number((await ctx.lines()).find(line => line.startsWith('detail m3 role '))?.split(' ')[3]) > 0);
});

add('P1', 'runtime', async ctx => {
  const task = (path: string) => JSON.stringify({ task: 'tools', instruction:
    'Write the exact text P1_EFFECT to ' + path + ' using the write action, then reply DONE.' });
  const upstream = join(ctx.workspace, 'upstream.log');
  const upstreamLines = async () => existsSync(upstream) ? (await readFile(upstream, 'utf8')).split('\n').filter(Boolean) : [];
  await ctx.call(['submit', 'p1allow', 'message', task('tool-allow.txt')]);
  await ctx.call(['run', '--once'], { SUPERAGENT_TOOL_POLICY: 'allow' });
  assert.equal((await readFile(join(ctx.workspace, 'tool-allow.txt'), 'utf8')).trim(), 'P1_EFFECT');
  const allowed = await upstreamLines();
  assert(allowed.length > 0, 'the independent upstream received the call');
  assert(allowed.every(line => JSON.parse(line).authorization.startsWith('Bearer synthetic-')));
  assert(!(await readFile(ctx.runs, 'utf8')).includes('synthetic-'), 'the runtime log has no credential');
  assert(!(await ctx.status('p1allow')).outbox.some(message => message.body.includes('synthetic-')));

  const denyBefore = allowed.length;
  await ctx.call(['submit', 'p1deny', 'message', task('tool-deny.txt')]);
  await ctx.call(['run', '--once'], { SUPERAGENT_TOOL_POLICY: 'deny' });
  assert.equal(existsSync(join(ctx.workspace, 'tool-deny.txt')), false);
  assert.equal((await upstreamLines()).length, denyBefore, 'a denied call never reaches upstream');
  assert((await ctx.status('p1deny')).outbox.some(message => message.body === 'TOOL_DENIED'));

  const askBefore = (await upstreamLines()).length;
  await ctx.call(['submit', 'p1ask', 'message', task('tool-ask.txt')]);
  await ctx.call(['run', '--once'], { SUPERAGENT_TOOL_POLICY: 'ask' });
  assert.equal(existsSync(join(ctx.workspace, 'tool-ask.txt')), false);
  assert.equal((await upstreamLines()).length, askBefore, 'an unanswered call never reaches upstream');
  const waitId = (await ctx.status('p1ask')).event?.ack?.detail;
  assert(waitId);
  await ctx.call(['answer', waitId, 'approve']);
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'tool-ask.txt'), 'utf8')).trim(), 'P1_EFFECT');
  assert.equal(JSON.parse(await ctx.call(['wait', waitId])).state, 'consumed');
  assert((await upstreamLines()).length > askBefore, 'the approved continuation used the same tool entry');
});

add('P2c', 'host', async ctx => {
  await ctx.call(['submit', 'd5', 'message', JSON.stringify({ needsApproval: true, path: 'p2-approved.txt',
    instruction: 'Write P2 to p2-approved.txt and reply P2' })]);
  await ctx.call(['run', '--once']);
  const waitId = (await ctx.status('d5')).event?.ack?.detail;
  assert(waitId);
  await ctx.call(['submit', 'ind1', 'message', JSON.stringify({ instruction: 'Write IND to ind.txt and reply IND' })]);
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'ind.txt'), 'utf8')).trim(), 'IND');
  assert.equal(JSON.parse(await ctx.call(['wait', waitId])).state, 'open');
  const answer = JSON.parse(await ctx.call(['answer', waitId, 'approve'])) as { eventId: string };
  await ctx.call(['answer', waitId, 'approve']);
  await ctx.call(['run', '--once']);
  assert.equal((await readFile(join(ctx.workspace, 'p2-approved.txt'), 'utf8')).trim(), 'P2');
  assert.equal(await ctx.starts(answer.eventId), 1);
  assert.equal(JSON.parse(await ctx.call(['wait', waitId])).state, 'consumed');
});

add('P2d', 'runtime', async ctx => {
  const upstream = join(ctx.workspace, 'upstream.log');
  const upstreamLines = async () => existsSync(upstream) ? (await readFile(upstream, 'utf8')).split('\n').filter(Boolean) : [];
  await ctx.call(['submit', 'crashtool', 'message', JSON.stringify({ task: 'tools',
    instruction: 'Write the exact text P2_CRASH to crash-tool.txt using the write action, then reply DONE.' })]);
  await ctx.call(['run', '--once'], { SUPERAGENT_TOOL_POLICY: 'ask' });
  const waitId = (await ctx.status('crashtool')).event?.ack?.detail;
  assert(waitId);
  await ctx.call(['answer', waitId, 'approve']);
  const crashed = ctx.failed(['run', '--once'], { SUPERAGENT_CLAIM_LEASE_MS: '1500',
    SUPERAGENT_RUN_LEASE_MS: '1500', SUPERAGENT_CRASH_AFTER_TOOL: '1' });
  assert.equal(crashed.status, 79);
  assert.equal((await readFile(join(ctx.workspace, 'crash-tool.txt'), 'utf8')).trim(), 'P2_CRASH');
  await new Promise(resolve => setTimeout(resolve, 1800));
  await ctx.call(['run', '--once']);
  const calls = (await upstreamLines()).map(line => JSON.parse(line) as { operationId: string; replay: boolean });
  const operationCalls = calls.filter(call => call.operationId === calls[0]?.operationId);
  assert(operationCalls.length >= 2, 'the continuation was retried after the crash');
  assert.equal(operationCalls.filter(call => !call.replay).length, 1, 'the effect was applied once');
  assert.equal(JSON.parse(await ctx.call(['wait', waitId])).state, 'consumed');
});

add('O1', 'host', async ctx => {
  const before = await ctx.outboxCount();
  await ctx.call(['submit', 'silent1', 'message', JSON.stringify({ instruction: 'Write SILENT to silent.txt and reply SILENT', silent: true })]);
  await ctx.call(['run', '--once']);
  assert.equal(await ctx.outboxCount(), before);
  await ctx.call(['submit', 'retry1', 'message', JSON.stringify({ instruction: 'Write RETRY to retry.txt and reply RETRY_REPLY' })]);
  await ctx.call(['run', '--once'], { SUPERAGENT_OUTBOX_FAIL_ONCE: '1', SUPERAGENT_OUTBOX_RETRY_MS: '1000' });
  const failedMessage = (await ctx.status('retry1')).outbox.find(message => message.body === 'RETRY_REPLY');
  assert(failedMessage && failedMessage.state !== 'sent', 'this delivery failed');
  await new Promise(resolve => setTimeout(resolve, 1300));
  await ctx.call(['outbox']);
  const sent = (await ctx.status('retry1')).outbox.find(message => message.messageId === failedMessage!.messageId);
  assert.equal(sent?.state, 'sent', 'the same message was delivered on retry');
  const reported = JSON.parse(await ctx.call(['memory'])) as { reported: Array<{ messageId: string }> };
  assert(reported.reported.some(item => item.messageId === failedMessage!.messageId));
});

add('Z1', 'host', async ctx => {
  const idle = ctx.callAsync(['idle-window', '3500'], { SUPERAGENT_RUN_INTERVAL_MS: '300', SUPERAGENT_TIMER_INTERVAL_MS: '300' });
  assert(await ctx.waitFor(join(ctx.workspace, 'alive.txt'), 2000));
  const mark = (await ctx.lines()).length;
  await new Promise(resolve => setTimeout(resolve, 1500));
  assert.equal((await ctx.lines()).length, mark, 'an alive idle host makes no model calls');
  await idle;
  await ctx.call(['submit', 'z1', 'message', JSON.stringify({ instruction: 'Write Z1 to z1.txt and reply Z1' })]);
  await ctx.call(['run', '--once']);
  assert.equal((await ctx.status('z1')).event?.state, 'done');
});

add('R1', 'runtime', async ctx => {
  const roleText = 'prefers short tables and exact numbers';
  await ctx.call(['submit', 'seed', 'message', JSON.stringify({ instruction: 'Reply SEED',
    memory: [{ topic: 'role', text: roleText }] })]);
  await ctx.call(['run', '--once']);
  const brief = JSON.parse(await ctx.call(['memory'])) as { notes: Array<{ id: string; topic: string }> };
  const role = brief.notes.find(note => note.topic === 'role');
  assert(role);
  await ctx.call(['submit', 'r1', 'message', JSON.stringify({ task: 'tools', instruction:
    'Read the note whose topic is role. Write its exact text to r1.txt using the write action. ' +
    'Schedule a follow-up in 1500 milliseconds asking me to reply R1_FOLLOWUP. Send the message R1_DECIDED.' })]);
  await ctx.call(['run', '--once']);
  const actions = (await ctx.lines()).find(line => line.startsWith('tool-decisions r1 '))?.split(' ')[2] ?? '';
  assert(actions.includes('note.read'), 'the model decided to read the note');
  assert(actions.includes('write'), 'the model decided to write the file');
  assert(actions.includes('followup'), 'the model decided to schedule the follow-up');
  assert(actions.includes('send'), 'the model decided to send the message');
  assert.equal((await readFile(join(ctx.workspace, 'r1.txt'), 'utf8')).trim(), roleText);
  assert((await ctx.status('r1')).outbox.some(message => message.body === 'R1_DECIDED'));
  const session = await ctx.sessionOf('r1');
  await ctx.callAsync(['run', '--serve'], { SUPERAGENT_TIMER_INTERVAL_MS: '200', SUPERAGENT_RUN_INTERVAL_MS: '200',
    SUPERAGENT_EXIT_AFTER_MS: '6000' });
  const followed = (await ctx.lines()).find(line => line.includes('timer:rt-check:'));
  assert(followed, 'the follow-up set by the model fired');
  assert.equal(followed?.split(' ')[2], session);
});

const argv = process.argv.slice(2);
if (argv.includes('--list')) {
  for (const item of cases) console.log(item.id + '\t' + item.level);
  process.exit(0);
}
const requested = new Set<string>();
for (let index = 0; index < argv.length; index++) {
  if (argv[index] === '--case') requested.add(argv[++index]!);
}
const selected = requested.size ? cases.filter(item => requested.has(item.id)) : cases;
if (!selected.length) {
  console.error('no such case; use --list');
  process.exit(2);
}
let failures = 0;
for (const item of selected) {
  const ctx = await makeCtx(item.id);
  const started = Date.now();
  try {
    await item.run(ctx);
    console.log('PASS ' + item.id + ' (' + item.level + ', ' + (Date.now() - started) + 'ms)');
  } catch (error) {
    failures++;
    console.error('FAIL ' + item.id + ' (' + item.level + '): ' + (error instanceof Error ? error.message : String(error)));
  } finally {
    if (!process.env.SUPERAGENT_KEEP_WORKSPACE) await rm(ctx.workspace, { recursive: true, force: true });
  }
}
console.log(JSON.stringify({ cases: selected.length, failures }));
process.exit(failures ? 1 : 0);
