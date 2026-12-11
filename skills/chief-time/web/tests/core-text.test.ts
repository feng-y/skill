import assert from 'node:assert/strict';
import { test } from 'node:test';
import { conclusionText, nextActionText, recordText, speakerText } from '../src/components/coreText.ts';

test('core next actions and record speakers read in Chinese; anything else is shown as written', () => {
  assert.equal(nextActionText('await user decision'), '等待用户决定');
  assert.equal(nextActionText('apply user decision'), '执行用户决定');
  assert.equal(nextActionText('核对 report 后完成'), '核对 report 后完成');
  assert.equal(speakerText('Chief record'), 'Chief 记录');
  assert.equal(speakerText('t1h7'), 't1h7');
  assert.equal(conclusionText('normal exit'), '正常退出');
  assert.equal(conclusionText('worker crashed twice'), 'worker crashed twice');
});

test('templated core records are rendered; user and Chief text is never rewritten', () => {
  assert.equal(recordText({ id: 'outbox:retired:a1', body: 'Worker exited normally and was archived: t1h7' }), 'Worker t1h7 已正常退出并归档');
  assert.equal(recordText({ id: 'outbox:superseded:d1', body: 'Decision superseded by a user change: Ship it?' }), 'Todo 已被用户修改，原决策失效：Ship it?');
  assert.equal(recordText({ id: 'input:x', body: 'Worker exited normally and was archived: t1h7' }), 'Worker exited normally and was archived: t1h7');
  assert.equal(recordText({ id: 'outbox:wake:w1', body: 'apply user decision' }), 'apply user decision');
});
