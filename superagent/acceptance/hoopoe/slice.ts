import { spawn, spawnSync } from 'node:child_process';
import { appendFileSync, chmodSync, existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SqliteDocumentStore } from '../../src/adapters/sqlite.js';
import {
  SuperAgent, type AgentDefinition, type EffectExecutor, type EffectRecord, type OutboxTransport, type RuntimeInput,
  type RuntimeOutcome, type Scope,
} from '../../src/index.js';

/**
 * Hoopoe vertical slice on real HC. The driver launches two disposable workers, then runs the host
 * as separate `pass` processes and SIGKILLs them at the fault points, so every restart is real.
 */

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '../../..');
const self = fileURLToPath(import.meta.url);
const todos = ['todo-a', 'todo-b'] as const;
type Todo = typeof todos[number];
const scopeOf = (todo: string): Scope => ({ module: 'hoopoe', owner: 'sa-p1', workRef: todo });
const sleep = (ms: number) => new Promise(done => setTimeout(done, ms));
const LEASE = { claimLeaseMs: 3_000, runLeaseMs: 3_000, effectLeaseMs: 4_000 };
const SETTLE_MS = 90_000;

let dir = process.env.SLICE_DIR ?? '';
const chiefRoot = () => join(dir, 'chief');
const trace = (step: string, data: Record<string, unknown> = {}) =>
  appendFileSync(join(dir, 'trace.jsonl'), JSON.stringify({ at: Date.now(), pid: process.pid, step, ...data }) + '\n');
const readTrace = () => readFileSync(join(dir, 'trace.jsonl'), 'utf8').split('\n').filter(Boolean)
  .map(line => JSON.parse(line) as Record<string, any>);

type Reply = { code: number; reply: any };
function bridge(request: Record<string, unknown>): Promise<Reply> {
  return new Promise((done, fail) => {
    const child = spawn('python3', ['-m', 'chief_time.superagent_bridge'], {
      env: { ...process.env, PYTHONPATH: join(repo, 'skills/chief-time/src'), PYTHONDONTWRITEBYTECODE: '1' }, stdio: ['pipe', 'pipe', 'inherit'] });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.on('error', fail);
    child.on('close', code => {
      try {
        const reply = JSON.parse(out);
        trace('bridge', { op: request.op, todo: request.todo, operationId: request.operationId, code, reply });
        done({ code: code ?? -1, reply });
      } catch { fail(new Error('bridge returned no JSON: ' + out)); }
    });
    child.stdin.end(JSON.stringify({ root: chiefRoot(), ...request }));
  });
}

type PassConfig = {
  scopes: Todo[]; observe?: Todo[]; duplicate?: boolean; drain?: boolean; dispatch?: boolean;
  answer?: { todo: Todo; eventId: string; text: string; twice?: boolean }; fault?: string;
};

async function pass(config: PassConfig) {
  const fault = config.fault ?? '';
  const crash = (point: string) => {
    if (fault !== point) return;
    trace('crash', { point });
    process.kill(process.pid, 'SIGKILL');
  };
  let agent!: SuperAgent;
  const settled = new Set(['confirmed', 'failed', 'denied']);
  const notify = (body: string): RuntimeOutcome => ({ state: 'completed', reply: { recipient: 'owner', body } });

  const send: EffectExecutor = {
    idempotent: false,
    async authorize(effect) {
      const { todo, waitId } = effect.authorization as { todo: string; waitId?: string };
      const approved = waitId ? (await agent.deferred.get(effect.scope, waitId))?.state === 'consumed' : false;
      const { code, reply } = await bridge({ op: 'authorize', todo, address: effect.target, approved });
      if (code !== 0) throw new Error(reply.message ?? 'authorize failed');
      return reply.decision;
    },
    async execute(effect) {
      const { todo, text } = effect.input as { todo: string; text: string };
      crash('before-send:' + todo);
      const { code, reply } = await bridge({ op: 'send', todo, address: effect.target, operationId: effect.operationId, text });
      if (code === 3) throw new Error('send outcome unknown: ' + reply.message);
      if (code !== 0) return { status: 'failed', retryable: false, error: reply.message };
      crash('after-send:' + todo);
      return reply;
    },
    async status(effect) {
      const { todo } = effect.input as { todo: string };
      if (fault === 'slow-status:' + todo) await sleep(8_000);
      const { code, reply } = await bridge({ op: 'status', todo, address: effect.target, operationId: effect.operationId,
        since: effect.updatedAt, settleMs: SETTLE_MS });
      return code === 0 ? reply : { status: 'unknown' };
    },
  };

  const sendIntent = (todo: string, operationId: string, target: string, text: string, authorization: object) =>
    ({ operationId, kind: 'hoopoe.send', target, input: { todo, text }, authorization });

  async function judge(input: RuntimeInput): Promise<RuntimeOutcome> {
    const todo = input.scope.workRef!;
    const event = input.event;
    const payload = event.payload as Record<string, any>;
    trace('run', { todo, eventId: event.eventId, kind: event.kind, runId: input.runId, sessionId: input.sessionId, resumed: input.resumed });
    crash('in-run:' + todo);
    const sends = (await agent.effects.list(input.scope)).filter(effect => effect.kind === 'hoopoe.send');
    switch (event.kind) {
      case 'worker.idle': {
        const live = (await bridge({ op: 'todo', todo })).reply;
        if (live.status === 'completed' || live.status === 'cancelled') return notify(`${todo}: Todo is ${live.status}; worker left idle`);
        if (sends.some(effect => !settled.has(effect.state))) return notify(`${todo}: an earlier instruction is unresolved; not sending another`);
        const text = sends.some(effect => effect.state === 'confirmed') ? 'finish: wrap up and report done' : 'continue with the next step';
        return { state: 'completed', effects: [sendIntent(todo, `hoopoe:${todo}:${event.eventId}`, payload.address, text,
          { todo, grant: 'send', revision: live.revision })] };
      }
      case 'worker.blocked':
        return notify(`${todo}: worker blocked; Hoopoe does not type into a blocked worker`);
      case 'worker.done': {
        const live = (await bridge({ op: 'todo', todo })).reply;
        return notify(`${todo}: worker reports done; acceptance "${live.acceptance}" not verified; Todo stays ${live.status}`);
      }
      case 'effect.confirmed':
        return notify(`${todo}: instruction ${payload.operationId} delivered (turn ${payload.receipt?.turn ?? '?'}, by ${payload.settledBy}); waiting for the worker`);
      case 'effect.unknown':
        return notify(`${todo}: delivery of ${payload.operationId} is unknown; reconciling, never resending`);
      case 'effect.denied': {
        const effect = await agent.effects.get(input.scope, payload.operationId);
        const text = (effect?.input as { text?: string } | undefined)?.text ?? '';
        return { state: 'deferred', kind: 'approval', question: `${todo} no longer grants send. Send "${text}" to ${payload.target}?`,
          operation: { connector: 'hoopoe', name: 'hoopoe.send', params: JSON.stringify({ target: payload.target, text }) } };
      }
      case 'deferred.answer': {
        const waitId = String(payload.waitId);
        const request = await agent.deferred.get(input.scope, waitId);
        const { target, text } = JSON.parse(request?.operation?.params ?? '{}') as { target: string; text: string };
        return { state: 'completed', effects: [sendIntent(todo, `hoopoe:${todo}:approved:${waitId}`, target, text,
          { todo, grant: 'approval', waitId })] };
      }
      default:
        return notify(`${todo}: ${event.kind} ${JSON.stringify(payload)}`);
    }
  }

  const transport: OutboxTransport = {
    async send(message) {
      appendFileSync(join(dir, 'notifications.jsonl'), JSON.stringify({ at: Date.now(), messageId: message.messageId,
        workRef: message.scope.workRef, body: message.body }) + '\n');
      return { status: 'sent' };
    },
    async status(message) {
      const path = join(dir, 'notifications.jsonl');
      return existsSync(path) && readFileSync(path, 'utf8').includes(JSON.stringify(message.messageId)) ? 'sent' : 'unknown';
    },
  };
  const definition: AgentDefinition = {
    instructions: () => 'Supervise the bound worker for its Hoopoe Todo.',
    runtime: () => ({ run: judge }),
    async approve(scope, _event, operation) {
      const { target } = JSON.parse(operation.params) as { target: string };
      const { code, reply } = await bridge({ op: 'authorize', todo: scope.workRef, address: target, approved: true });
      return code === 0 ? reply.decision : 'deny';
    },
  };
  const store = new SqliteDocumentStore(join(dir, 'state.db'));
  agent = new SuperAgent({ store, instanceId: 'slice-' + process.pid, scopes: config.scopes.map(scopeOf), definition,
    outbox: transport, effects: { 'hoopoe.send': send }, effectRetryDelayMs: 500, ...LEASE });
  trace('pass', { config });

  if (config.answer) {
    const scope = scopeOf(config.answer.todo);
    const open = (await agent.deferred.list(scope, config.answer.eventId)).filter(wait => wait.state === 'open');
    for (const wait of open) {
      for (let n = config.answer.twice ? 2 : 1; n > 0; n--) await agent.answer(scope, wait.waitId, config.answer.text);
      trace('answer', { todo: config.answer.todo, waitId: wait.waitId, text: config.answer.text });
    }
  }
  if (config.observe) {
    for (const todo of config.observe) {
      const { code, reply } = await bridge({ op: 'observe', todo });
      if (code !== 0) throw new Error('observe failed: ' + JSON.stringify(reply));
      crash('after-observe');
      for (const event of reply.events as Array<{ eventId: string; kind: string; payload: Record<string, unknown> }>) {
        for (let n = config.duplicate ? 2 : 1; n > 0; n--) {
          const { duplicate } = await agent.submit(scopeOf(todo), { ...event, source: 'hc', occurredAt: Date.now() });
          trace('submit', { todo, eventId: event.eventId, duplicate });
        }
      }
    }
  }
  const drain = async () => {
    await Promise.all(config.scopes.map(todo => agent.drain(scopeOf(todo))));
    await agent.dispatchOutbox();
  };
  if (config.drain) await drain();
  if (config.dispatch) {
    await agent.dispatchEffects();
    await drain();
  }
  await agent.stop();
  store.close();
}

function hc(...args: string[]) {
  const result = spawnSync('hc', args, { encoding: 'utf8' });
  if (result.status !== 0) throw new Error(`hc ${args[0]} failed: ${result.stderr}`);
  return result.stdout.trim() ? JSON.parse(result.stdout) : {};
}

async function driver() {
  dir = mkdtempSync('/tmp/sa-p1-slice-');
  chmodSync(dir, 0o700);
  const checks: Array<{ name: string; ok: boolean; detail: string }> = [];
  const check = (name: string, ok: boolean, detail: unknown) => {
    const text = typeof detail === 'string' ? detail : JSON.stringify(detail);
    checks.push({ name, ok, detail: text });
    trace('check', { name, ok, detail: text });
    console.log(`${ok ? 'PASS' : 'FAIL'} ${name}: ${text}`);
  };
  const runPass = (config: PassConfig) => {
    const result = spawnSync(process.execPath, ['--no-warnings', '--import', 'tsx', self, 'pass', JSON.stringify(config)],
      { env: { ...process.env, SLICE_DIR: dir }, stdio: 'inherit' });
    return result.signal ?? String(result.status);
  };
  const workers: Record<string, { address: string; log: string }> = {};
  const marks = (todo: Todo, operationId: string) => {
    const log = workers[todo]!.log;
    return existsSync(log) ? readFileSync(log, 'utf8').split('\n').filter(line => line.includes(`[superagent-op:${operationId}]`)).length : 0;
  };
  const state = (todo: Todo) => (hc('get', workers[todo]!.address).status ?? {}).state as string | undefined;
  const waitFor = async (todo: Todo, wanted: string, timeoutMs = 60_000) => {
    const end = Date.now() + timeoutMs;
    while (Date.now() < end) { if (state(todo) === wanted) return true; await sleep(300); }
    return false;
  };
  const read = async <T>(use: (agent: SuperAgent) => Promise<T>) => {
    const store = new SqliteDocumentStore(join(dir, 'state.db'));
    const agent = new SuperAgent({ store, instanceId: 'reader', scopes: todos.map(scopeOf),
      definition: { instructions: () => '', runtime: () => ({ run: async () => ({ state: 'completed' }) }) } });
    try { return await use(agent); } finally { store.close(); }
  };
  const effects = (todo: Todo) => read(agent => agent.effects.list(scopeOf(todo)));
  const sendsOf = async (todo: Todo) => (await effects(todo)).map(effect => ({ id: effect.operationId, state: effect.state,
    attempts: effect.attempts, settledBy: effect.settledBy, updatedAt: effect.updatedAt }));
  const runs = (todo: Todo) => readTrace().filter(row => row.step === 'run' && row.todo === todo);
  const notices = () => existsSync(join(dir, 'notifications.jsonl'))
    ? readFileSync(join(dir, 'notifications.jsonl'), 'utf8').split('\n').filter(Boolean).map(line => JSON.parse(line) as { workRef: string; body: string }) : [];

  console.log('slice dir ' + dir);
  try {
    for (const todo of todos) {
      const log = join(dir, todo + '.log');
      const started = hc('run', '--json', '--bg', '--no-parent', '--no-notify', '--name', 'sa-p1-slice-' + todo,
        '--label', 'sa-p1=slice', '--cwd', dir, '--', 'bash', join(here, 'worker.sh'), log, todo === 'todo-a' ? 'idle' : 'blocked');
      workers[todo] = { address: String(started.address ?? started.terminal?.address), log };
    }
    writeFileSync(join(dir, 'workers.json'), JSON.stringify(workers));
    trace('workers', { workers });
    check('workers report', await waitFor('todo-a', 'idle') && await waitFor('todo-b', 'blocked'), workers);
    for (const todo of todos) {
      const { code, reply } = await bridge({ op: 'setup', todo, goal: 'Slice fixture ' + todo,
        acceptance: 'worker reports done after a finish instruction', address: workers[todo]!.address });
      check('setup ' + todo, code === 0 && reply.authority?.includes('send'), reply.authority ?? reply);
    }

    check('F1 crash after observe, before submit', runPass({ scopes: [...todos], observe: [...todos], fault: 'after-observe' }) === 'SIGKILL'
      && (await read(agent => agent.events.list(scopeOf('todo-a')))).length === 0, 'killed with no event recorded');
    check('F1 crash inside todo-a Run', runPass({ scopes: [...todos], observe: [...todos], duplicate: true, drain: true, fault: 'in-run:todo-a' }) === 'SIGKILL', 'killed');
    await sleep(LEASE.runLeaseMs + 500);
    runPass({ scopes: [...todos], observe: [...todos], duplicate: true, drain: true });
    const firstA = await sendsOf('todo-a');
    const submits = readTrace().filter(row => row.step === 'submit');
    check('F1 duplicate observation is one event', submits.some(row => row.duplicate) && new Set(submits.map(row => row.eventId)).size === 2,
      submits.map(row => `${row.todo} ${row.eventId} dup=${row.duplicate}`));
    check('F1 recovered Run records one intent', firstA.length === 1 && firstA[0]!.state === 'pending'
      && runs('todo-a').some(row => row.resumed) && runs('todo-a').every(row => row.eventId === runs('todo-a')[0]!.eventId),
      { intents: firstA, runs: runs('todo-a').map(row => `${row.eventId} resumed=${row.resumed}`) });
    check('blocked worker gets a person notice, no send', (await effects('todo-b')).length === 0
      && notices().some(note => note.workRef === 'todo-b' && note.body.includes('blocked')), notices().map(note => note.body));

    const opA1 = firstA[0]!.id;
    check('F2 crash after send, before receipt', runPass({ scopes: ['todo-a'], dispatch: true, fault: 'after-send:todo-a' }) === 'SIGKILL'
      && marks('todo-a', opA1) === 1 && (await effects('todo-a'))[0]!.state === 'claimed', { marks: marks('todo-a', opA1), effects: await sendsOf('todo-a') });

    check('todo-b worker becomes idle', await waitFor('todo-b', 'idle', 60_000), state('todo-b'));
    await sleep(LEASE.effectLeaseMs + 500);
    runPass({ scopes: [...todos], observe: ['todo-b'], drain: true, dispatch: true, fault: 'slow-status:todo-a' });
    const a1 = (await sendsOf('todo-a')).find(effect => effect.id === opA1)!;
    const b1 = (await sendsOf('todo-b'))[0];
    const bridgeRows = readTrace().filter(row => row.step === 'bridge');
    const bSent = bridgeRows.find(row => row.op === 'send' && row.todo === 'todo-b')?.at;
    const aStatus = bridgeRows.find(row => row.op === 'status' && row.todo === 'todo-a')?.at;
    check('F2 status reconcile confirms without a second send', a1.state === 'confirmed' && a1.settledBy === 'status' && marks('todo-a', opA1) === 1, a1);
    check('F7 todo-b sends while todo-a is unknown and reconciling', b1?.state === 'confirmed' && !!bSent && !!aStatus && bSent < aStatus,
      { b1, bSentAt: bSent, aStatusAt: aStatus });

    check('both workers idle again', await waitFor('todo-a', 'idle') && await waitFor('todo-b', 'idle'), [state('todo-a'), state('todo-b')]);
    runPass({ scopes: [...todos], observe: [...todos], drain: true });
    const opA2 = (await sendsOf('todo-a')).find(effect => effect.state === 'pending')?.id ?? '';
    const opB2 = (await sendsOf('todo-b')).find(effect => effect.state === 'pending')?.id ?? '';
    check('second idle records a finish intent per Todo', !!opA2 && !!opB2, { opA2, opB2 });

    check('F3 crash before send', runPass({ scopes: ['todo-b'], dispatch: true, fault: 'before-send:todo-b' }) === 'SIGKILL', 'killed');
    await sleep(LEASE.effectLeaseMs + 500);
    runPass({ scopes: ['todo-b'], dispatch: true });
    const b2 = (await sendsOf('todo-b')).find(effect => effect.id === opB2)!;
    check('F3 unknown inside the settle horizon is not resent', b2.state === 'unknown' && marks('todo-b', opB2) === 0, b2);

    const revoked = await bridge({ op: 'revoke', todo: 'todo-a' });
    runPass({ scopes: [...todos], dispatch: true });
    const a2 = (await sendsOf('todo-a')).find(effect => effect.id === opA2)!;
    const deniedEvent = `effect:${opA2}:1:denied`;
    const waits = await read(agent => agent.deferred.list(scopeOf('todo-a'), deniedEvent));
    check('F5 revoked Todo denies the recorded send', !revoked.reply.authority?.includes('send') && a2.state === 'denied' && marks('todo-a', opA2) === 0, a2);
    check('F4 denial asks the person', waits.filter(wait => wait.state === 'open').length === 1, waits.map(wait => wait.question));
    check('F7 todo-b unknown stays unknown while todo-a progresses', (await sendsOf('todo-b')).find(effect => effect.id === opB2)!.state === 'unknown', opB2);

    runPass({ scopes: ['todo-a'], answer: { todo: 'todo-a', eventId: deniedEvent, text: 'approve', twice: true }, drain: true, dispatch: true });
    const approved = (await sendsOf('todo-a')).filter(effect => effect.id.includes(':approved:'));
    check('F4 approval after restart sends once', approved.length === 1 && approved[0]!.state === 'confirmed' && marks('todo-a', approved[0]!.id) === 1, approved);

    const wakeAt = b2.updatedAt + SETTLE_MS + 1_000;
    console.log(`waiting ${Math.max(0, wakeAt - Date.now())} ms for the HC send settle horizon`);
    await sleep(Math.max(0, wakeAt - Date.now()));
    runPass({ scopes: ['todo-b'], dispatch: true });
    runPass({ scopes: ['todo-b'], dispatch: true });
    const b2final = (await sendsOf('todo-b')).find(effect => effect.id === opB2)!;
    check('F3 absent after the horizon retries once', b2final.state === 'confirmed' && b2final.attempts === 2 && marks('todo-b', opB2) === 1, b2final);

    check('both workers done', await waitFor('todo-a', 'done') && await waitFor('todo-b', 'done'), [state('todo-a'), state('todo-b')]);
    runPass({ scopes: [...todos], observe: [...todos], drain: true });
    const done = notices().filter(note => note.body.includes('reports done'));
    check('done is reported, not completed', done.length === 2 && done.every(note => note.body.includes('Todo stays pending')), done.map(note => note.body));

    const before = { runs: readTrace().filter(row => row.step === 'run').length, marks: todos.map(todo => readFileSync(workers[todo]!.log, 'utf8')) };
    runPass({ scopes: [...todos], observe: [...todos], duplicate: true, drain: true, dispatch: true });
    const after = { runs: readTrace().filter(row => row.step === 'run').length, marks: todos.map(todo => readFileSync(workers[todo]!.log, 'utf8')) };
    check('F8 restart replays nothing', before.runs === after.runs && before.marks.join() === after.marks.join(), { runs: after.runs });
    const all = [...await effects('todo-a'), ...await effects('todo-b')];
    check('every confirmed operation reached its worker exactly once',
      all.filter(effect => effect.state === 'confirmed').every(effect => marks(effect.scope.workRef as Todo, effect.operationId) === 1),
      all.map((effect: EffectRecord) => `${effect.operationId} ${effect.state} attempts=${effect.attempts} by=${effect.settledBy ?? '-'} marks=${marks(effect.scope.workRef as Todo, effect.operationId)}`));
  } finally {
    for (const todo of todos) {
      if (!workers[todo]) continue;
      spawnSync('hc', ['kill', workers[todo]!.address]);
      spawnSync('hc', ['rm', workers[todo]!.address]);
    }
    writeFileSync(join(dir, 'checks.json'), JSON.stringify(checks, null, 2));
  }
  const failed = checks.filter(item => !item.ok).length;
  console.log(`${checks.length - failed}/${checks.length} checks passed; trace ${join(dir, 'trace.jsonl')}`);
  process.exitCode = failed ? 1 : 0;
}

if (process.argv[2] === 'pass') await pass(JSON.parse(process.argv[3]!) as PassConfig);
else await driver();
