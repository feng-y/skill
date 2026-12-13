import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { HerdrClient } from '../dist/index.js';
import { parsePrompt, inputSteps, inputKey } from '../dist/interaction.js';

// Screen text captured live from Claude Code 2.1.341 and Codex 0.173.0.
const bar = '─'.repeat(60);
const dash = '╌'.repeat(60);
const questionFooter = '  ↑/↓ to navigate · enter to select · esc to cancel';
const claudeSingle = [
  '  Ask · Color', '', '  Pick a color?', '  ❯ 1. Red', '       warm', '    2. Blue', '       cool',
  '    3. Type something else', '', questionFooter].join('\n');
const claudeMulti = [
  '  Ask · Colors', '', '  Pick colors?', '  ❯ 1. [ ] Red', '           warm', '    2. [ ] Blue',
  '           cool', '    3. [ ] Green', '           fresh', '    4. [ ] Type something else', '       Submit',
  '', '  ↑/↓ to navigate · space to toggle · esc to cancel'].join('\n');
const claudeTabs = [
  '  Ask  Color   Size   Submit', '', '  Pick a size?', '  ❯ 1. S', '       small', '    2. M',
  '       medium', '    3. L', '       large', '    4. Type something else', '',
  '  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel'].join('\n');
const claudeReview = [
  '  Ask  Color ✔   Size ✔   Submit', '', '  Color:  Red', '  Size:   M', '', '  ❯ 1. Submit answers',
  '    2. Cancel', '', '  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel'].join('\n');
const codex = [
  '  Question 1/1 (1 unanswered)', '  Pick a color?', '', '  › 1. Red                warm',
  '    2. Blue               cool', '    3. None of the above  Optionally, add details in notes (tab)',
  '', '  tab to add notes | enter to submit answer | esc to interrupt'].join('\n');

function permission(title, target, body, ask) {
  return ['old output', bar, ' ' + title, ' ' + target, '', dash, body, dash, '', ' ' + ask, ' ❯ 1. Yes',
    '   2. Yes, and switch to accept edits for this session', '   3. No', '',
    ' tab to amend · ctrl+x r to report unwanted prompt · esc to cancel'].join('\n');
}
const bash = permission('Bash command', 'Write a test file under /tmp', ' printf x > /tmp/parity/perm.txt', 'Do you want to proceed?');
const write = permission('Create file', '../parity/write-check.txt', '  1 hi', 'Do you want to create write-check.txt?');
const edit = permission('Edit file', '../parity/write-check.txt', ' 1 -hi\n 1 +bye', 'Do you want to make this edit to write-check.txt?');

const call = (tool, call_id, input) => ({kind: 'tool_call', tool, call_id, truncated: false, text: JSON.stringify(input)});
const claudeQuestion = (id = 'call_q', questions = [{question: 'Pick a color?', header: 'Color',
  options: [{label: 'Red', description: 'warm'}, {label: 'Blue', description: 'cool'}], multiSelect: false}]) =>
  call('AskUserQuestion', id, {questions});
const twoQuestions = [claudeQuestion('call_two', [
  {question: 'Pick a color?', header: 'Color', options: [{label: 'Red', description: 'red'}, {label: 'Blue', description: 'blue'}], multiSelect: false},
  {question: 'Pick a size?', header: 'Size', options: [{label: 'S', description: 'small'}, {label: 'M', description: 'medium'}, {label: 'L', description: 'large'}], multiSelect: false}])];
const codexQuestion = call('request_user_input', 'call_x', {questions: [{id: 'color', header: 'Color',
  question: 'Pick a color?', options: [{label: 'Red', description: 'warm'}, {label: 'Blue', description: 'cool'}]}]});
const isCode = code => e => e.code === code;

test('real permission boxes allow one-time allow or deny, never a persistent grant', () => {
  for (const [screen, tool] of [[bash, 'Bash'], [write, 'Write'], [edit, 'Edit']]) {
    const p = parsePrompt('claude-code', screen, [call(tool, 'call_p', tool === 'Bash'
      ? {command: 'printf x > /tmp/parity/perm.txt'} : {file_path: '/tmp/parity/write-check.txt'})], 'permission');
    assert.equal(p.prompt.kind, 'approval');
    assert.equal(p.prompt.tool, tool);
    assert.equal(p.prompt.native_call_id, 'call_p');
    assert.deepEqual(inputSteps(p.prompt, {kind: 'approval', decision: 'allow_once'}).map(s => s.keys), [['1']]);
    assert.deepEqual(inputSteps(p.prompt, {kind: 'approval', decision: 'deny'}).map(s => s.keys), [['esc']]);
    assert.throws(() => inputKey(p.prompt, {kind: 'approval', decision: 'always'}), isCode('invalid'));
  }
  assert.equal(parsePrompt('claude-code', bash, [], 'question'), null);
  assert.equal(parsePrompt('claude-code', bash.replace('Do you want to proceed?', 'Delete everything?'), [], 'permission'), null);
  // A clipped box (no top rule) must not be read from its tail.
  assert.equal(parsePrompt('claude-code', bash.split('\n').slice(3).join('\n'), [], 'permission'), null);
});

test('Claude pickers are bound to the outstanding native question and its options', () => {
  const p = parsePrompt('claude-code', claudeSingle, [claudeQuestion()], 'question');
  assert.equal(p.prompt.kind, 'question');
  assert.equal(p.prompt.native_call_id, 'call_q');
  assert.equal(p.prompt.current, 0);
  assert.deepEqual(p.prompt.questions[0].options.map(o => o.label), ['Red', 'Blue']);
  assert.deepEqual(inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'q0', picks: [1]}]})
    .map(s => s.keys), [['2']]);
  assert.deepEqual(inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'q0', picks: [], other: 'teal'}]})
    .map(s => s.kind === 'text' ? s.text : s.keys.join(' ')), ['3', 'teal', 'enter']);
  assert.throws(() => inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'q0', picks: [2]}]}), isCode('invalid'));
  assert.throws(() => inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'q0', picks: [0, 1]}]}), isCode('unsupported'));
  // A screen without the log still proves exactly one question; multi-question needs the log.
  assert.equal(parsePrompt('claude-code', claudeSingle, [], 'question').prompt.native_call_id, null);
  assert.equal(parsePrompt('claude-code', claudeTabs, [], 'question'), null);
  assert.equal(parsePrompt('claude-code', claudeSingle.replace('Red', 'Green'), [claudeQuestion()], 'question'), null);
  assert.equal(parsePrompt('claude-code', claudeSingle, [claudeQuestion(), {...claudeQuestion(), call_id: 'other'}], 'question'), null);
  assert.equal(parsePrompt('claude-code', claudeSingle, [claudeQuestion(), {kind: 'tool_result', call_id: 'call_q'}], 'question'), null);
});

test('Claude multi-select and multi-question produce gated step sequences', () => {
  const multi = parsePrompt('claude-code', claudeMulti, [], 'question');
  assert.deepEqual(multi.prompt.questions[0].options.map(o => o.label), ['Red', 'Blue', 'Green']);
  assert.deepEqual(inputSteps(multi.prompt, {kind: 'question', answers: [{question_id: 'q0', picks: [0, 2]}]})
    .map(s => s.keys), [['1', '3'], ['tab'], ['enter']]);
  assert.throws(() => inputSteps(multi.prompt, {kind: 'question',
    answers: [{question_id: 'q0', picks: [0], other: 'teal'}]}), isCode('unsupported'));

  const first = parsePrompt('claude-code', [bar, '  Ask  Color   Size   Submit', '', '  Pick a color?',
    '  ❯ 1. Red', '       red', '    2. Blue', '       blue', '    3. Type something else', '',
    '  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel'].join('\n'), twoQuestions, 'question');
  assert.equal(first.prompt.current, 0);
  assert.deepEqual(inputSteps(first.prompt, {kind: 'question',
    answers: [{question_id: 'q0', picks: [0]}, {question_id: 'q1', picks: [1]}]})
    .map(s => ({keys: s.keys, expect: s.expect})), [
    {keys: ['1'], expect: {stage: 'question', current: 0}},
    {keys: ['2'], expect: {stage: 'question', current: 1}},
    {keys: ['1'], expect: {stage: 'review'}}]);
  assert.equal(parsePrompt('claude-code', claudeTabs, twoQuestions, 'question').prompt.current, 1);
  const review = parsePrompt('claude-code', claudeReview, twoQuestions, 'question');
  assert.equal(review.prompt.stage, 'review');
  assert.equal(review.prompt.native_call_id, 'call_two');
});

test('Codex picker requires the exact outstanding request; multi and notes steps are exact', () => {
  const p = parsePrompt('codex', codex, [codexQuestion], 'question');
  assert.equal(p.prompt.native_call_id, 'call_x');
  assert.equal(p.prompt.current, 0);
  assert.deepEqual(inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'color', picks: [1]}]})
    .map(s => s.keys), [['2']]);
  assert.deepEqual(inputSteps(p.prompt, {kind: 'question', answers: [{question_id: 'color', picks: [], other: 'teal'}]})
    .map(s => s.kind === 'text' ? s.text : s.keys), [['down', 'down'], ['tab'], 'teal', ['enter']]);
  assert.equal(parsePrompt('codex', codex, [], 'question'), null);
  assert.equal(parsePrompt('codex', codex.replace('warm', 'changed'), [codexQuestion], 'question'), null);
  assert.equal(parsePrompt('codex', codex, [codexQuestion, {kind: 'tool_result', call_id: 'call_x'}], 'question'), null);
  assert.equal(parsePrompt('codex', codex, [codexQuestion, {...codexQuestion, call_id: 'other'}], 'question'), null);
});

async function fixture(t, screen = bash) {
  const dir = await mkdtemp(join(tmpdir(), 'herdr-interaction-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  const path = join(dir, 'native.jsonl'), entry = {type: 'assistant', uuid: 'u1',
    message: {role: 'assistant', content: [{type: 'tool_use', id: 'call_p', name: 'Bash',
      input: {command: 'printf x > /tmp/parity/perm.txt'}}]}};
  await writeFile(path, JSON.stringify(entry) + '\n');
  let shown = screen, state = 'blocked', statusMs = 2, sends = 0, lose = false, changeOnRead = 0, reads = 0;
  const hc = async args => {
    if (args[0] === 'server') return {core: {id: 'core'}};
    if (args[0] === 'get') return {state: 'live', reported: true, created_ms: 1, pid: 11, foreground: {pid: 12},
      turn: 1, status_ms: statusMs, status: {app: 'claude-code', state, kind: 'permission'}};
    if (args[0] === 'read') {
      assert.deepEqual(args, ['read', '--json', '--lines', '0', 't1']);
      reads++;
      if (changeOnRead === reads) shown = permission('Bash command', 'Write a test file under /tmp', ' printf other', 'Do you want to proceed?');
      return {complete: true, text: shown};
    }
    if (args[0] === 'keys') {
      sends++; assert.deepEqual(args.slice(0, 3), ['keys', '--json', 't1']);
      if (lose) throw Error('lost reply');
      return {ok: true};
    }
    throw Error('unexpected HC operation ' + args[0]);
  };
  const create = () => new HerdrClient({hc, resolve: async () => ({format: 'claude', session: 's', path, source: 'open_file'}),
    claimsDir: join(dir, 'claims')});
  return {create, setScreen: x => { shown = x; }, setStatus: x => { state = x; }, lose: () => { lose = true; },
    changeAt: n => { changeOnRead = reads + n; }, sends: () => sends};
}

test('card is read-only and a stale request never sends', async t => {
  const f = await fixture(t), c = f.create();
  const card = await c.card('t1');
  assert.equal(card.state, 'ready');
  assert.equal(card.prompt.native_call_id, 'call_p');
  assert.equal(f.sends(), 0);
  f.setScreen(permission('Bash command', 'Write a test file under /tmp', ' printf changed', 'Do you want to proceed?'));
  await assert.rejects(c.approve('t1', card.binding, card.request_id, 'allow_once'), isCode('changed'));
  assert.equal(f.sends(), 0);
});

test('same request claimed by two client instances dispatches only once', async t => {
  const f = await fixture(t), a = f.create(), b = f.create(), card = await a.card('t1');
  const out = await Promise.all([a.approve('t1', card.binding, card.request_id, 'allow_once'),
    b.approve('t1', card.binding, card.request_id, 'deny')]);
  assert.equal(f.sends(), 1);
  assert.deepEqual(out.map(x => x.submission).sort(), ['already_claimed', 'hc_returned']);
  assert.ok(out.every(x => x.native_delivery === 'unconfirmed'));
});

test('request changes after claim, before the key: zero dispatch', async t => {
  const f = await fixture(t), c = f.create(), card = await c.card('t1');
  f.changeAt(1);
  await assert.rejects(c.approve('t1', card.binding, card.request_id, 'deny'), isCode('changed'));
  assert.equal(f.sends(), 0);
});

test('lost key receipt retains the claim and exposes partial state', async t => {
  const f = await fixture(t), a = f.create(), card = await a.card('t1');
  f.lose();
  const receipt = await a.approve('t1', card.binding, card.request_id, 'allow_once');
  assert.equal(receipt.submission, 'unconfirmed');
  assert.equal(receipt.stopped, 'unconfirmed');
  assert.equal(receipt.native_result, 'pending');
  assert.equal((await f.create().approve('t1', card.binding, card.request_id, 'allow_once')).submission, 'already_claimed');
  f.setScreen(permission('Bash command', 'Write a test file under /tmp', ' printf first', 'Do you want to proceed?'));
  const next = await a.card('t1');
  assert.notEqual(next.request_id, card.request_id);
  assert.equal((await a.approve('t1', next.binding, next.request_id, 'allow_once')).submission, 'already_claimed');
  assert.equal(f.sends(), 1);
});

test('unsupported and unblocked prompts are explicit, not guessed or sent', async t => {
  const f = await fixture(t, 'Do you want to proceed?\n1. Yes'), c = f.create();
  assert.equal((await c.card('t1')).state, 'unsupported');
  f.setStatus('working');
  assert.equal((await c.card('t1')).state, 'none');
  assert.equal(f.sends(), 0);
});
