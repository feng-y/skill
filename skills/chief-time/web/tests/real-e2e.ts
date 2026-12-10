import assert from 'node:assert/strict';
import { execFile, spawn, type ChildProcess } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { setTimeout as delay } from 'node:timers/promises';
import { parseArgs, promisify } from 'node:util';
import { chromium, type Browser, type Page } from 'playwright-core';

const exec = promisify(execFile);
const { values: args } = parseArgs({
  options: { cli: { type: 'string' }, work: { type: 'string' }, core: { type: 'string' }, model: { type: 'string' },
    chrome: { type: 'string', default: '/usr/bin/google-chrome' } },
});
assert.ok(args.cli && args.work && args.core && args.model, 'pass --cli --work --core --model');
assert.ok(process.env.HC_SOCKET && process.env.XDG_STATE_HOME && process.env.PI_CODING_AGENT_DIR);
assert.ok(!process.env.HC_TERMINAL_ID, 'use a user shell and dedicated test core');
const work = resolve(args.work);
const cliPath = resolve(args.cli);
const state = resolve(process.env.XDG_STATE_HOME);
const name = 'web-proof';
const other = 'separate-proof';
const native = join(work, 'chief.jsonl');
const ref = join(work, 'chief.ref');
const tool = join(work, 'scoped-cli.mjs');
const messages = {
  user: 'WEB-INPUT-71: Please compare pretty and compact JSON for our local package receipt. Record that the fixture was inspected and ask me which output to ship.',
  replyPrefix: 'WEB-NATIVE-71',
  answer: 'Ship compact JSON. WEB-ANSWER-71',
  offline: 'WEB-OFFLINE-71: Web is now stopped. Read the answered decision, update progress to “Compact JSON approved”, and confirm that the same Goal keeps working.',
};

async function command(file: string, argv: string[]) {
  return (await exec(file, argv, { timeout: 35_000, maxBuffer: 4 * 1024 * 1024 })).stdout;
}
// JSON belongs to the installed CLI; the assertions below compare individual receipt fields.
async function cli(...argv: string[]) { return JSON.parse(await command(cliPath, ['--goal', name, ...argv])); }
async function hc(commandName: string, ...argv: string[]) {
  const flags = commandName === 'run' ? ['--json', ...argv] : [...argv, '--json'];
  return JSON.parse(await command('hc', [commandName, ...flags]));
}
async function until<T>(title: string, action: () => Promise<T | undefined | false>, timeout = 180_000): Promise<T> {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    const result = await action();
    if (result) { console.log(title); return result as T; }
    await delay(450);
  }
  throw new Error('timed out: ' + title);
}

const servers: ChildProcess[] = [];
const logs: string[] = [];
async function web() {
  const process = spawn(cliPath, ['serve', '--port', '0'], { stdio: ['ignore', 'pipe', 'pipe'] });
  servers.push(process);
  const reader = createInterface({ input: process.stdout });
  process.stderr.on('data', bytes => logs.push(String(bytes)));
  const url = await new Promise<string>((ok, fail) => {
    const timer = setTimeout(() => fail(new Error('Web did not print a launch URL')), 15_000);
    process.once('exit', code => { clearTimeout(timer); fail(new Error('Web exited ' + code)); });
    reader.once('line', line => { clearTimeout(timer); ok(line); });
  });
  assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/#cap=/);
  return { url, process };
}

async function stopWeb(child: ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  const exited = new Promise(resolve => child.once('exit', resolve));
  child.kill('SIGINT');
  assert.equal(await exited, 0);
}

async function createGoal(page: Page, slug: string, goal: string) {
  await page.getByRole('button', { name: '交办 Goal', exact: true }).click();
  await page.getByLabel('Goal 名称').fill(slug);
  await page.getByLabel('研发目标').fill(goal);
  await page.getByLabel('验收条件').fill('Record the actual format choice, then confirm it in the same Goal.');
  await page.getByRole('button', { name: '确认交办' }).click();
  await page.waitForURL(url => url.searchParams.get('goal') === slug);
  console.log('Browser handoff committed', slug);
}

async function ready(terminal: string) {
  const result = await hc('get', terminal);
  assert.notEqual(result.state, 'finished', 'native Chief exited early with code ' + result.exit_code);
  return result.state === 'live' && ['idle', 'done'].includes(result.status?.state);
}

async function cleanupChief(terminal: string) {
  await cli('stop');
  await until('Chief Driver stopped', async () => {
    const all = await hc('ls');
    return all.terminals.every((t: { address: string; state: string }) => t.address === terminal || t.state === 'finished');
  }, 20_000);
  if ((await hc('get', terminal)).state !== 'finished') {
    await until('Native Chief ready for /quit', () => ready(terminal));
    await hc('send', terminal, '/quit');
  }
  const result = await until('Native Chief exited normally', async () => {
    const t = await hc('get', terminal);
    return t.state === 'finished' ? t : false;
  });
  await writeFile(join(work, 'exit.json'), JSON.stringify({ address: terminal, state: result.state, exit_code: result.exit_code }, null, 2));
  assert.equal(result.exit_code, 0);
}

assert.equal((await hc('server', 'status')).core.id, args.core);
assert.deepEqual((await hc('ls', '--all')).terminals, [], 'real browser eval requires an empty dedicated hc core');
await mkdir(work, { mode: 0o700 });
const fixture = JSON.stringify({ cli: cliPath, root: join(state, 'chief/goals', name), work });
await writeFile(tool, `import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { Type } from '@sinclair/typebox';
const fixture = ${fixture};
const result = text => ({content:[{type:'text',text}]});
export default function scoped(pi) {
  pi.registerTool({
    name: 'chief_contract', label: 'Chief contract', description:'Read the installed Chief role and operating rules.',
    parameters: Type.Object({}),
    async execute() {
      const r = await pi.exec(fixture.cli, ['skill-path'], {cwd:fixture.work});
      const skill = r.stdout.trim();
      return result((await readFile(join(skill,'SKILL.md'),'utf8'))+'\\n'+(await readFile(join(skill,'references/operations.md'),'utf8')));
    },
  });
  pi.registerTool({
    name:'chief_time', label:'Chief Time', description:'Run installed Chief Time CLI for this isolated Goal. Pass the command and its arguments.',
    parameters:Type.Object({args:Type.Array(Type.String())}),
    async execute(_id, {args}) {
      if (!['claim','brief','inspect','group','status','update','ask','settle'].includes(args[0])) return result('Use the scoped Goal commands.');
      const r = await pi.exec(fixture.cli, ['--root',fixture.root,...args], {cwd:fixture.work,timeout:20000});
      return result(JSON.stringify({code:r.code,stdout:r.stdout,stderr:r.stderr}));
    },
  });
}
`);

let browser: Browser | undefined;
let terminal: string | undefined;
try {
  const firstWeb = await web();
  browser = await chromium.launch({ executablePath: args.chrome, args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  page.setDefaultTimeout(20_000);
  const failures: string[] = [];
  page.on('pageerror', error => failures.push(error.name));
  await page.goto(firstWeb.url);
  await createGoal(page, name, 'Verify local package receipt format');
  await createGoal(page, other, 'Separate Goal stays untouched');
  console.log('Reading both Goals back from CLI');
  const initial = JSON.parse(await command(cliPath, ['goals']));
  assert.deepEqual(initial.map((g: { goal: string }) => g.goal), [other, name]);
  assert.equal((await cli('inspect', 'work')).todo.goal, 'Verify local package receipt format');
  assert.deepEqual((await hc('ls')).terminals, []);
  console.log('Switching to the first Goal');
  await page.getByRole('combobox', { name: '选择 Goal' }).selectOption(name);

  const extension = (await command(cliPath, ['pi-extension-path'])).trim();
  const options = [
    'env', 'CHIEF_PI_SESSION_REF=' + ref, 'pi', '--model', args.model, '--session', native,
    '--thinking', 'off', '--no-skills', '--no-context-files', '--no-mcp', '--no-builtin-tools',
    '--extension', extension, '--extension', tool, '--append-system-prompt',
    'You are the native Chief for one isolated browser verification Goal. For automated wakes, use chief_contract and the actual scoped chief_time tool to claim, inspect, apply decisions, and settle. Read the event payload. Process only events returned by the successful claim. Settle the ordinary startup wake quietly. When WEB-INPUT-71 arrives, update work next action exactly to "Format choice requested", then use ask to present the actual compact vs pretty JSON decision. Treat this as a genuine decision; never answer it yourself. Settle the wake using a brief management summary. Your final native response for that browser message must start with WEB-NATIVE-71 and explain what you did; do not use that marker in the settlement summary. When WEB-OFFLINE-71 arrives, read the approved answer from inspect, update next action exactly to "Compact JSON approved", settle, and start the final native reply with WEB-OFFLINE-71. Settle any intervening answer event. Do not launch or affect another Goal or terminal.',
  ];
  terminal = (await hc('run', '--bg', '--no-parent', '--no-notify', '--cwd', work, '--name', 'chief-web-eval', '--', ...options)).address;
  assert.ok(terminal);
  console.log('Launched isolated Chief', terminal);
  const chief = terminal;
  await until('Native Pi Chief ready', () => ready(chief));
  await hc('send', chief, 'Reply READY to initialize this isolated Pi Session. Do not use tools.');
  await until('Pi Session reference available', async () => {
    try { return (await ready(chief)) && JSON.parse(await readFile(ref, 'utf8')).leafId; }
    catch { return false; }
  });
  const nativeId = JSON.parse((await readFile(native, 'utf8')).split('\n')[0]!).id;
  await cli('start', '--terminal', chief, '--pi-ref', ref);
  await until('Startup wake settled before browser sends', async () => {
    const current = await cli('status');
    return current.wake === null && current.pending.length === 0 && await ready(chief);
  });
  await page.getByLabel('消息', { exact: true }).fill(messages.user);
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await page.getByRole('log').getByText(messages.user, { exact: true }).waitFor();
  const received = await until('Same Profile CLI read browser input', async () =>
    (await cli('group')).find((row: { body: string; kind: string }) => row.kind === 'human_input' && row.body === messages.user));
  const reply = await until('Real Chief native reply captured in the ledger', async () =>
    (await cli('group')).find((row: { speaker: string; body: string; kind: string }) =>
      row.kind === 'native_reply' && row.speaker === 'Chief' && row.body.startsWith(messages.replyPrefix)));
  assert.equal(reply.session, nativeId);
  assert.match(reply.relation, /^chief-wake:/);
  await page.getByRole('article', { name: 'Chief 的原生回复' }).filter({hasText: messages.replyPrefix}).first().waitFor();
  await page.getByRole('button', { name: '复制会话 ID', exact: true }).waitFor();
  await page.screenshot({ path: join(work, 'browser-chat.png') });

  const pending = (await cli('inspect', 'work')).todo;
  assert.ok(pending.decision_id);
  await until('Browser input event settled by its native wake', async () =>
    (await cli('group')).find((row: { id: string; state: string }) => row.id === received.id && row.state === 'processed'));
  await page.getByRole('tab', { name: 'Todos', exact: true }).click();
  await page.getByRole('button', { name: /Verify local package receipt format/ }).click();
  await page.getByRole('complementary', { name: '详情' }).getByText(pending.decision, { exact: true }).waitFor();
  await page.getByRole('complementary', { name: '详情' }).getByText(pending.next_action, { exact: true }).waitFor();
  assert.ok((await cli('history', '--todo', 'work')).outbox.some((r: { body: string }) => r.body.includes(pending.decision)));
  await page.screenshot({ path: join(work, 'browser-decision.png') });
  await page.getByLabel(/填写用户决策/).fill(messages.answer);
  await page.getByRole('button', { name: '回答此决策' }).click();
  const answered = await until('Browser decision read back from same Profile CLI', async () => {
    const t = (await cli('inspect', 'work')).todo;
    return t.decision_answer?.answer === messages.answer && t;
  });
  assert.equal(answered.decision_answer.id, pending.decision_id);
  await page.getByText(/已答复：.*WEB-ANSWER-71/).waitFor();

  await page.getByRole('combobox', { name: '选择 Goal' }).selectOption(other);
  await page.getByRole('log').waitFor();
  assert.equal(await page.getByText(messages.user, { exact: true }).count(), 0);
  const otherState = JSON.parse(await command(cliPath, ['--goal', other, 'status']));
  assert.equal(otherState.todos[0].revision, 1);
  assert.equal(otherState.chief.binding, null);
  assert.equal(otherState.outbox.length, 0);
  assert.notEqual(otherState.chief.id, (await cli('status')).chief.id);

  const origin = new URL(firstWeb.url).origin;
  await stopWeb(firstWeb.process);
  await assert.rejects(fetch(origin));
  const offlineSent = await cli('say', '@chief', messages.offline);
  const offline = await until('New native Chief turn completed while Web was stopped', async () => {
    const rows: Array<{id: string; state: string; speaker: string; kind: string; body: string; session?: string}> = await cli('group');
    if (!rows.some(row => row.id === 'input:' + offlineSent.message_id && row.state === 'processed')) return false;
    return rows.find(row => row.speaker === 'Chief' && row.kind === 'native_reply' &&
      row.id !== reply.id && row.body.startsWith('WEB-OFFLINE-71')) || false;
  });
  assert.equal(offline.session, nativeId);
  assert.equal((await cli('inspect', 'work')).todo.next_action, 'Compact JSON approved');

  const restarted = await web();
  await page.goto(restarted.url.replace('/#', '/?goal=' + name + '#'));
  await page.getByRole('article', { name: 'Chief 的原生回复' }).filter({hasText: 'WEB-OFFLINE-71'}).first().waitFor();
  await page.getByRole('tab', { name: 'Todos', exact: true }).click();
  await page.getByRole('button', { name: /Verify local package receipt format/ }).click();
  await page.getByRole('complementary', { name: '详情' }).getByText('Compact JSON approved', { exact: true }).waitFor();
  assert.deepEqual(failures, []);
  await page.screenshot({ path: join(work, 'browser-web-restarted.png') });
  const receipt = { profile: name, separate_profile: other, browser_input: received.id, native_reply: reply.id,
    native_session: nativeId, wake: reply.relation, progress_before_decision: pending.next_action,
    decision_id: pending.decision_id, decision_answer: answered.decision_answer.answer,
    offline_input: offlineSent.message_id, offline_native_reply: offline.id, progress_while_web_stopped: 'Compact JSON approved',
    browser_history_reopened: true, separate_goal_unchanged: true };
  await writeFile(join(work, 'receipt.json'), JSON.stringify(receipt, null, 2));
  console.log(JSON.stringify(receipt, null, 2));
} catch (error) {
  const failurePage = browser?.contexts()[0]?.pages()[0];
  if (failurePage) await failurePage.screenshot({ path: join(work, 'browser-failure.png'), timeout: 5000 }).catch(() => {});
  throw error;
} finally {
  try {
    await browser?.close();
    for (const server of servers) await stopWeb(server);
  } finally {
    if (terminal) await cleanupChief(terminal);
    await writeFile(join(work, 'web-http.log'), logs.join(''));
  }
}
