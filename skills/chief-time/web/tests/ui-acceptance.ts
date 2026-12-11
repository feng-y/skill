// Browser acceptance for the Thread UI (design lock V01–V07) on the named fixture `chief-ui-fixture-v1`.
// Each run builds a fresh fixture catalog, serves it with the candidate CLI on an ephemeral loopback port,
// drives real Chrome at one fixed viewport and saves screenshots plus scenes.json. The launch capability
// stays in memory: routes are recorded without the URL hash.
//
//   node tests/ui-acceptance.ts --cli <venv>/bin/chief-time --python <venv>/bin/python --out DIR --viewport desktop|mobile
import assert from 'node:assert/strict';
import { execFile, spawn, type ChildProcess } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { parseArgs, promisify } from 'node:util';
import { chromium, type Locator, type Page } from 'playwright-core';

const exec = promisify(execFile);
const { values: args } = parseArgs({ options: {
  cli: { type: 'string' }, python: { type: 'string' }, out: { type: 'string' }, viewport: { type: 'string' },
  chrome: { type: 'string', default: '/usr/bin/google-chrome' },
} });
assert.ok(args.cli && args.python && args.out && (args.viewport === 'desktop' || args.viewport === 'mobile'), 'pass --cli --python --out --viewport desktop|mobile');
assert.ok(!process.env.HC_TERMINAL_ID, 'run from a user shell outside hc');
const VIEWPORT = args.viewport === 'desktop' ? { width: 1440, height: 900 } : { width: 390, height: 844 };
const mobile = args.viewport === 'mobile';
const out = resolve(args.out, args.viewport);
const catalog = join(out, 'fixture', 'catalog');
const fixture = resolve(import.meta.dirname, '../../tests/ui_fixture.py');
const git = (...a: string[]) => exec('git', a, { cwd: import.meta.dirname }).then(r => r.stdout.trim());
const commit = await git('rev-parse', '--short', 'HEAD');
const dirty = (await git('status', '--porcelain', '--', '..', '../../src', '../../tests')).length > 0;

await mkdir(out, { recursive: true });
await exec(args.python, [fixture, 'build', catalog]);
const scenes: { id: string; file: string; route: string; checks: string[] }[] = [];

function serve(): Promise<{ url: string; child: ChildProcess }> {
  const child = spawn(args.cli!, ['serve', '--port', '0'], { stdio: ['ignore', 'pipe', 'inherit'],
    // No hc executable here: a Chief start fails at the transport and must say so; nothing real is launched.
    env: { ...process.env, CHIEF_TIME_CATALOG: catalog, CHIEF_TIME_CHIEF_ARGV: '["false"]', CHIEF_HC: join(out, 'no-hc') } });
  return new Promise((ok, fail) => {
    child.once('exit', code => fail(new Error('serve exited ' + code)));
    createInterface({ input: child.stdout! }).once('line', url => ok({ url, child }));
  });
}

const { url: launch, child } = await serve();
const origin = new URL(launch).origin;
const browser = await chromium.launch({ executablePath: args.chrome });
const page = await browser.newPage({ viewport: VIEWPORT, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light' });
const errors: string[] = [];
page.on('pageerror', e => errors.push(e.message));

async function shot(id: string, checks: string[]) {
  const file = `${id}.png`;
  await page.waitForTimeout(250);
  await page.screenshot({ path: join(out, file) });
  scenes.push({ id, file, route: page.url().replace(/#.*/, ''), checks });
  console.log(`${args.viewport} ${id}: ${checks.join('; ')}`);
}
const text = (l: Locator) => l.innerText();
const counts = () => text(page.getByTestId('thread-counts'));
const openCards = () => page.locator('[data-ask][data-status="open"]').count();
const railRow = (title: string) => page.locator('.host-thread', { has: page.getByText(title, { exact: true }) });
async function noOverflow() {
  const [w, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  assert.ok(w <= inner, `horizontal overflow ${w} > ${inner}`);
}
async function railOpen(fn: () => Promise<void>) {
  if (mobile) await page.getByRole('button', { name: '打开项目列表' }).first().click();
  await fn();
}
async function agentsOpen() {
  if (!(await page.locator('#ct-agents').count())) await page.getByRole('button', { name: /^Agents/ }).click();
}
async function answer(question: string, option: string) {
  const card = page.locator('[data-ask]', { has: page.getByRole('heading', { name: question }) });
  await card.getByRole('button', { name: option, exact: true }).click();
  await card.locator('.ct-answer').waitFor();
  return card;
}
const settle = () => exec(args.python!, [fixture, 'settle', catalog, 'main']);

try {
  // Login with the capability, then land on the stable route the CLI hands out.
  await page.goto(launch);
  await page.waitForURL(u => !u.hash);
  await page.goto(`${origin}/`);

  // V01: overview is read-only and navigates.
  await page.getByRole('heading', { name: '需要你关注的 Thread' }).waitFor();
  assert.equal(await page.locator('.ct-overview').getByRole('button', { name: /批准|通过|答复/ }).count(), 0);
  const mainRow = page.locator('.ct-workrow', { hasText: 'Chief 管理能力建设' });
  assert.match(await text(mainRow), /2 活跃[\s\S]*2 待处理/);
  assert.match(await text(page.locator('.ct-summary').first()), /5 个活跃 Agent · 2 个待处理 Agent/);
  await noOverflow();
  await shot('V01-overview', ['overview lists 4 live Threads, main: 2 活跃 / 2 待处理', 'no decision controls', 'ended Thread not listed']);
  if (!mobile) {
    await page.locator('.host-ended summary').click();
    await shot('V01b-tree-ended', ['ended Thread folded under 已结束 in its project']);
  }

  // V02: a new Thread is a blank conversation; the first message creates it; the Chief start blocker is shown, not hidden.
  await railOpen(() => page.getByRole('button', { name: '在 Chief Time 新建 Thread' }).click());
  await page.getByRole('heading', { name: '开始与 Chief 协作' }).waitFor();
  assert.equal(await page.locator('textarea').count(), 1, 'only the composer');
  assert.equal(await page.locator('#ct-agents').count(), 0);
  await shot('V02-new-blank', ['blank chat, optional title and context, single composer, no Agents']);
  await page.getByRole('button', { name: '关联已有上下文（可选）' }).click();
  await page.getByLabel('关联上下文').fill(join(out, 'fixture', 'fixture-artifacts', 'watch-plan.md'));
  await page.getByLabel('发给 Chief 的消息').fill('先讨论一下 Watch 方案的验收口径。');
  await page.getByRole('button', { name: '发送' }).click();
  await page.locator('.ct-notice', { hasText: 'Chief 未就绪' }).waitFor();
  assert.match(page.url(), /\?thread=t-[0-9a-f]{10}/);
  assert.equal(await page.getByLabel('发给 Chief 的消息').inputValue(), '先讨论一下 Watch 方案的验收口径。');
  if (!mobile) await page.locator('#ct-agents').getByText(/暂无 Agent/).waitFor();
  await page.getByRole('button', { name: '启动 Chief' }).click();
  await page.locator('.ct-notice', { hasText: '阻塞' }).waitFor();
  await shot('V02b-first-message', ['first message created the Thread and started its Chief',
    'start blocked for real (fixture points CHIEF_HC at a missing hc): blocker shown, text kept in the composer, nothing claimed as sent',
    'composer stays editable; retry via 启动 Chief or send']);
  await page.getByRole('button', { name: '关键产出' }).click();
  await page.getByRole('button', { name: 'watch-plan.md' }).waitFor();
  await page.getByRole('button', { name: '对话' }).click();

  // V03: the main Thread, consistent counts everywhere.
  await page.goto(`${origin}/?thread=main`);
  await page.getByTestId('thread-counts').waitFor();
  assert.match(await counts(), /2 个活跃 Agent[\s\S]*2 个待处理 Agent/);
  assert.equal(await openCards(), 3);
  if (!mobile) {
    assert.equal(await text(railRow('Chief 管理能力建设').locator('.host-badge')), '2');
    assert.match(await text(page.locator('#ct-pending h3')), /待处理 Agent 2/);
    for (const option of ['批准实施', '要求修改', '通过复核', '退回修复', '正常退出', '保留会话', '其他答复']) {
      assert.equal(await page.locator('#ct-agents').getByRole('button', { name: option, exact: true }).count(), 0, 'no approval controls in the panel');
    }
  }
  assert.ok(await page.getByLabel('发给 Chief 的消息').isVisible());
  await noOverflow();
  await shot('V03-main-thread', ['2 活跃 / 2 待处理 / 3 open Ask cards', 'tree badge 2 = Agents 待处理 2', 'composer pinned']);

  // V04: pending Agent -> its canonical inline card.
  await agentsOpen();
  await page.locator('#ct-pending').getByRole('button', { name: /ui-review/ }).click();
  const review = page.locator('[data-ask][data-focused]');
  await review.waitFor();
  assert.match(await text(review), /复核管理界面的实际交互/);
  assert.ok(await review.evaluate(e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }));
  await shot('V04-pending-to-card', ['clicking pending ui-review focuses its single actionable card in the Chat']);

  // V05: answers. Failure first: the request is dropped, the card stays actionable and counts do not move.
  const first = '是否批准 Watch 方案进入实施？';
  await page.locator('[data-ask]', { has: page.getByRole('heading', { name: first }) }).scrollIntoViewIfNeeded();
  await shot('V05a-pre-answer', ['watch-impl has 2 open Asks, ui-review 1']);
  await page.route('**/decisions', r => r.abort('connectionreset'), { times: 1 });
  await page.locator('[data-ask]', { has: page.getByRole('heading', { name: first }) }).getByRole('button', { name: '批准实施' }).click();
  await page.getByText('答复结果待核对').waitFor();
  assert.equal(await openCards(), 3);
  assert.match(await counts(), /2 个待处理 Agent/);
  await shot('V05b-failure', ['injected network drop: card stays open, result shown as 待核对, counts unchanged']);
  const c1 = await answer(first, '批准实施');
  assert.match(await text(c1), /我的答复：\s*批准实施/);
  assert.match(await counts(), /2 个待处理 Agent/);
  assert.equal(await openCards(), 2);
  const echo = page.locator('[aria-label="我的消息"]', { hasText: '答复：' + first });
  assert.match(await text(echo), /批准实施[\s\S]*|Chief 待读取/);
  await echo.scrollIntoViewIfNeeded();
  await shot('V05c-first-answer-queued', ['answer is a user message in the main Chat with receipt Chief 待读取',
    'card resolved, not actionable', 'watch-impl still pending (1 Ask left): 2 待处理']);
  await answer('交付后是否让 watch-impl 正常退出？', '正常退出');
  await page.getByText('1 个待处理 Agent').waitFor();
  if (!mobile) assert.equal(await text(railRow('Chief 管理能力建设').locator('.host-badge')), '1');
  await shot('V05d-agent-resolved-2to1', ['all watch-impl Asks answered: 2 -> 1 in header, tree and Agents']);
  await settle();
  await page.locator('[aria-label="我的消息"] .ct-receipt[data-state="replied"]').first().waitFor({ timeout: 10_000 });
  await page.locator('.ct-msg[aria-label="Chief 的消息"]').last().scrollIntoViewIfNeeded();
  await shot('V05e-processed', ['fixture Chief settled the answers: receipts now Chief 已回复, Chief reply in Chat']);
  const card = page.locator('[data-ask]', { has: page.getByRole('heading', { name: '复核管理界面的实际交互' }) });
  await card.getByRole('button', { name: '其他答复' }).click();
  await card.getByLabel('其他答复').fill('通过，但请把退回路径的截图补进报告。');
  await card.getByRole('button', { name: '答复', exact: true }).click();
  await page.getByText('0 个待处理 Agent').waitFor();
  assert.equal(await openCards(), 0);
  if (!mobile) assert.equal(await railRow('Chief 管理能力建设').locator('.host-badge').count(), 0);
  await shot('V05f-all-resolved-1to0', ['custom reply resolves ui-review: 1 -> 0, no badge']);
  await page.reload();
  await page.getByTestId('thread-counts').waitFor();
  assert.equal(await openCards(), 0);
  assert.equal(await page.locator('[data-ask][data-status="resolved"]').count(), 3);
  await shot('V05g-reload', ['after reload: 3 resolved cards, none actionable, 0 待处理']);

  // V06: progress and one Agent's timeline.
  await page.getByRole('button', { name: '进度时间轴' }).click();
  const steps = await page.locator('.ct-step b').allInnerTexts();
  assert.equal(steps[0], '功能实现与浏览器回测');
  assert.deepEqual(steps.slice(1, 3).sort(), ['Watch 方案实施', '管理界面复核'].sort());
  assert.deepEqual(steps.slice(3), ['更新 MR 与报告', 'Multica 候选发布及回测']);
  await shot('V06a-progress', ['done -> two parallel running steps -> dependants in order', 'no percentage']);
  await page.getByRole('button', { name: '对话' }).click();
  await agentsOpen();
  await page.locator('.ct-agent-row', { hasText: 'watch-impl' }).first().click();
  await page.locator('.ct-timeline').waitFor();
  const detail = await text(page.locator('[aria-label="Agent 详情"]'));
  assert.match(detail, /原生状态 未观测/);
  assert.match(detail, /当前管理结论/);
  assert.ok((await page.locator('.ct-event').count()) >= 4);
  await page.locator('[aria-label="Agent 时间轴"]').scrollIntoViewIfNeeded();
  await shot('V06b-agent-timeline', ['native state (未观测) separate from Chief conclusion', 'timeline: binding, post, 2 Asks, 2 answers']);

  // V07: narrow layout drawers, restore and keyboard.
  if (mobile) {
    await page.getByRole('button', { name: '关闭 Agents' }).click();
    await noOverflow();
    await page.getByRole('button', { name: '打开项目列表' }).click();
    await page.locator('.host-rail').getByText('Chief 管理能力建设').waitFor();
    await shot('V07a-rail-drawer', ['project tree opens as a drawer over the Thread']);
    await page.getByRole('button', { name: '关闭项目列表' }).click();
    await page.getByRole('button', { name: /^Agents/ }).click();
    await shot('V07b-agents-drawer', ['Agents opens as a drawer; close returns to Chat']);
    await page.getByRole('button', { name: '关闭 Agents' }).click();
    await page.reload();
    await page.getByTestId('thread-counts').waitFor();
    assert.match(page.url(), /thread=main/);
    await page.getByLabel('发给 Chief 的消息').focus();
    await page.keyboard.type('键盘输入可达');
    assert.ok(await page.getByLabel('发给 Chief 的消息').isVisible());
    await noOverflow();
    await shot('V07c-restore-keyboard', ['reload restores the selected Thread', 'composer reachable and visible', 'no horizontal overflow']);
  }
  assert.deepEqual(errors, []);
} finally {
  await writeFile(join(out, 'scenes.json'), JSON.stringify({ fixture: 'chief-ui-fixture-v1', viewport: VIEWPORT, commit, dirty, errors, scenes }, null, 2));
  await browser.close();
  child.kill('SIGINT');
}
