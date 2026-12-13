import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { HerdrClient } from '../dist/index.js';
import { parsePrompt, inputKey } from '../dist/interaction.js';

const bar = '────────────────────────';
const dash = '╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌';
const permission = command => ['old output',bar,' Bash command',' Run the probe',dash,' '+command,dash,
  ' Do you want to proceed?',' ❯ 1. Yes','   2. Yes, and always allow access to /repo','   3. No',
  '', ' Esc to cancel · Tab to amend'].join('\n');
const claude = [' ☐ Color','Pick a color?','❯ 1. Red','     warm','  2. Blue','     cool','  3. Type something.',
  bar,'  4. Chat about this','Enter to select · ↑/↓ to navigate · Esc to cancel'].join('\n');
const codex = [' Question 1/1 (1 unanswered)',' Pick a color?',' › 1. Red    warm','   2. Blue   cool',
  '   3. None of the above  Optionally, add details in notes (tab)',
  ' tab to add notes | enter to submit answer | esc to interrupt'].join('\n');
const questionEvent = {kind:'tool_call',tool:'request_user_input',call_id:'qcall',truncated:false,
  text:JSON.stringify({questions:[{id:'color',header:'Color',question:'Pick a color?',
    options:[{label:'Red',description:'warm'},{label:'Blue',description:'cool'}]}]})};
const isCode=code=>e=>e.code===code;

test('exact permission box supports only one-time allow and deny, never the always-allow row',()=>{
  const p=parsePrompt('claude-code',permission('printf fixture'),[],'permission');
  assert.equal(p.prompt.kind,'approval');
  assert.equal(p.prompt.command,'printf fixture');
  assert.deepEqual(p.prompt.actions,['allow_once','deny']);
  assert.equal(inputKey(p.prompt,{kind:'approval',decision:'allow_once'}),'1');
  assert.equal(inputKey(p.prompt,{kind:'approval',decision:'deny'}),'esc');
  assert.throws(()=>inputKey(p.prompt,{kind:'approval',decision:'always'}),isCode('invalid'));
  assert.equal(parsePrompt('claude-code',permission('printf fixture'),[],'question'),null);
  assert.equal(parsePrompt('claude-code',permission('printf fixture').split('\n').slice(3).join('\n'),[],'permission'),null);
  assert.equal(parsePrompt('claude-code',permission('printf fixture')+'\nnew ordinary output',[],'permission'),null);
});
test('Claude screen-only question is read without needing a log tool call',()=>{
  const p=parsePrompt('claude-code',claude,[],'question');
  assert.equal(p.prompt.kind,'question');
  assert.equal(p.prompt.native_call_id,null);
  assert.deepEqual(p.prompt.questions[0].options.map(o=>o.label),['Red','Blue']);
  assert.equal(inputKey(p.prompt,{kind:'question',answers:[{question_id:'q0',picks:[1]}]}),'2');
  assert.throws(()=>inputKey(p.prompt,{kind:'question',answers:[{question_id:'q0',picks:[2]}]}),isCode('invalid'));
  assert.throws(()=>inputKey(p.prompt,{kind:'question',answers:[{question_id:'q0',picks:[0,1]}]}),isCode('unsupported'));
  assert.throws(()=>inputKey(p.prompt,{kind:'question',answers:[{question_id:'q0',picks:[],other:'other'}]}),isCode('unsupported'));
  assert.equal(parsePrompt('claude-code',claude,[],'permission'),null);
  assert.equal(parsePrompt('claude-code',claude.replace('☐ Color','← ☐ Color ☐ Size ✔ Submit →'),[],'question'),null);
});
test('Codex question requires the exact outstanding native request and current picker',()=>{
  const p=parsePrompt('codex',codex,[questionEvent],'question');
  assert.equal(p.prompt.native_call_id,'qcall');
  assert.equal(inputKey(p.prompt,{kind:'question',answers:[{question_id:'color',picks:[0]}]}),'1');
  assert.equal(parsePrompt('codex',codex,[],'question'),null);
  assert.equal(parsePrompt('codex',codex.replace('Pick a color?','Pick a size?'),[questionEvent],'question'),null);
  assert.equal(parsePrompt('codex',codex.replace('warm','changed'),[questionEvent],'question'),null);
  assert.equal(parsePrompt('codex',codex,[questionEvent,{kind:'tool_result',call_id:'qcall'}],'question'),null);
  assert.equal(parsePrompt('codex',codex,[questionEvent,{...questionEvent,call_id:'another'}],'question'),null);
});
async function fixture(t){
  const dir=await mkdtemp(join(tmpdir(),'herdr-interaction-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const path=join(dir,'native.jsonl');
  await writeFile(path,JSON.stringify({type:'user',uuid:'u',message:{role:'user',content:'fixture'}})+'\n');
  let screen=permission('printf first'), state='blocked', statusMs=2, sends=0, lose=false, changeOnRead=0, reads=0;
  const call=async args=>{
    if(args[0]==='server')return {core:{id:'core'}};
    if(args[0]==='get')return {state:'live',reported:true,created_ms:1,pid:11,foreground:{pid:12},
      turn:1,status_ms:statusMs,status:{app:'claude-code',state,kind:'permission'}};
    if(args[0]==='read'){
      assert.deepEqual(args,['read','--json','--lines','0','t1']);
      reads++;
      if(changeOnRead===reads)screen=permission('printf changed');
      return {complete:true,text:screen};
    }
    if(args[0]==='keys'){
      sends++; assert.deepEqual(args.slice(0,3),['keys','--json','t1']);
      if(lose)throw Error('lost reply');
      return {ok:true};
    }
    throw Error('unexpected HC operation '+args[0]);
  };
  const create=()=>new HerdrClient({hc:call,resolve:async()=>({format:'claude',session:'s',path,source:'open_file'}),claimsDir:join(dir,'claims')});
  return {create,setScreen:x=>{screen=x;},setStatus:x=>{state=x;},newEpisode:()=>{statusMs++;},
    lose:()=>{lose=true;},changeAt:n=>{changeOnRead=reads+n;},sends:()=>sends};
}
test('card is read-only and stale request never sends',async t=>{
  const f=await fixture(t), c=f.create();
  const card=await c.card('t1');
  assert.equal(card.state,'ready');
  assert.equal(f.sends(),0);
  f.setScreen(permission('printf other'));
  await assert.rejects(c.approve('t1',card.binding,card.request_id,'allow_once'),isCode('changed'));
  assert.equal(f.sends(),0);
});
test('same request claimed by two client instances dispatches only once',async t=>{
  const f=await fixture(t), a=f.create(), b=f.create(), card=await a.card('t1');
  const out=await Promise.all([a.approve('t1',card.binding,card.request_id,'allow_once'),b.approve('t1',card.binding,card.request_id,'deny')]);
  assert.equal(f.sends(),1);
  assert.deepEqual(out.map(x=>x.submission).sort(),['already_claimed','hc_returned']);
  assert.ok(out.every(x=>x.native_delivery==='unconfirmed'));
});
test('request changes after claim, before key: zero dispatch',async t=>{
  const f=await fixture(t), c=f.create(), card=await c.card('t1');
  f.changeAt(2);
  await assert.rejects(c.approve('t1',card.binding,card.request_id,'deny'),isCode('changed'));
  assert.equal(f.sends(),0);
});
test('lost key receipt retains the claim, including changed rendering of same blocked episode',async t=>{
  const f=await fixture(t), a=f.create(), card=await a.card('t1');
  f.lose();
  assert.equal((await a.approve('t1',card.binding,card.request_id,'allow_once')).submission,'unconfirmed');
  assert.equal((await f.create().approve('t1',card.binding,card.request_id,'allow_once')).submission,'already_claimed');
  f.setScreen(permission('printf first').replace('Run the probe','Run a probe'));
  const next=await a.card('t1');
  assert.notEqual(next.request_id,card.request_id);
  assert.equal((await a.approve('t1',next.binding,next.request_id,'allow_once')).submission,'already_claimed');
  assert.equal(f.sends(),1);
});
test('unsupported and unblocked prompts are explicit, not guessed or sent',async t=>{
  const f=await fixture(t), c=f.create();
  f.setScreen('Do you want to proceed?\n1. Yes');
  assert.equal((await c.card('t1')).state,'unsupported');
  f.setStatus('working');
  assert.equal((await c.card('t1')).state,'none');
  assert.equal(f.sends(),0);
});
