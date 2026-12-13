import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtemp, writeFile, rm, chmod } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { HoopoeHerdr } from '../dist/index.js';
import { HerdrClient, HerdrError } from '@feng-y/herdr-tools';

const binding = {address:'remote/t1', core:'core', created_ms:1, pid:11, foreground_pid:12, app:'claude-code'};
const observation = {tool_calls:1, tool_results:1, observed_errors:[], observed_edit_paths:[], test_commands:[], question_candidates:[], resources:[], artifact_mentions:[], last_reply:null, scope:'returned_event_window', verification:'not_a_verdict'};
function snapshot() {
  return {agent:{address:'remote/t1', app:'claude-code', managed:false}, identity:{...binding,address:'t1'},
    native:{state:'resolved',session:'s',source:'open_file',binding:'send-only-token'},
    observation,pending:{state:'unknown',screen:null},events:[], cursor:{binding:'cursor',inode:'1',offset:0,anchor:'a'},
    reset:true,more:false,history_truncated:false};
}
const req = (path, authenticated=true, method='GET') => ({method,authenticated,url:new URL(path,'http://localhost')});

test('global viewer uses direct reader, includes unmanaged, and has no mutation or send binding', async () => {
  let reads = 0;
  const core = new HoopoeHerdr({
    listAgents: async () => ({agents:[snapshot().agent],scope:'hc',partial:false}),
    inspect: async (address, options) => { reads++; assert.equal(address,'remote/t1'); assert.equal(options.limit,80); return snapshot(); }
  });
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents',false))).status,401);
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents','true','POST'))).status,404);
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents/%2E%2E%2Fetc'))).status,404);
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents?force=1'))).status,404);
  const list = await core.handle(req('/api/chief/v1/herdr/agents'));
  assert.equal(list.body.agents[0].managed,false);
  const result = await core.handle(req('/api/chief/v1/herdr/agents/remote%2Ft1'));
  assert.equal(result.status,200); assert.equal(result.body.native.session,'s');
  assert.equal('binding' in result.body.native,false); assert.equal('identity' in result.body,false);
  assert.equal(reads,1);
  assert.equal(await core.handle(req('/api/chief/v1/goals')),undefined);
});
test('survey checks logical binding and distinguishes observation from acceptance',async()=>{
  let changed=false, unresolved=false, cursorSeen;
  const core = new HoopoeHerdr({listAgents:async()=>({agents:[],scope:'hc',partial:false}),inspect:async(_,o)=>{
    cursorSeen=o.cursor;
    const s=snapshot();
    if(changed) s.identity.pid++;
    if(unresolved) return {...s,native:{state:'unresolved',reason:'no log'},observation:null};
    return s;
  }});
  const first=await core.observeBound(binding);
  assert.equal(first.state,'observed'); assert.equal(first.observation.verification,'not_a_verdict');
  assert.equal((await core.observeBound(binding,first.cursor)).state,'observed');
  assert.deepEqual(cursorSeen,first.cursor);
  changed=true; assert.equal((await core.observeBound(binding)).state,'identity_changed');
  changed=false; unresolved=true; assert.equal((await core.observeBound(binding)).state,'unresolved');
});
test('native failures are not empty successes',async()=>{
  const core=new HoopoeHerdr({listAgents:async()=>{throw new HerdrError('unavailable','HC down')},inspect:async()=>{throw new HerdrError('changed','session changed')}});
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents'))).status,503);
  assert.equal((await core.handle(req('/api/chief/v1/herdr/agents/t1'))).status,409);
  assert.equal((await core.observeBound(binding)).state,'identity_changed');
});
test('default Hoopoe core uses the actual installed Herdr Tools package, not its CLI',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'hoopoe-core-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const fake=join(dir,'hc');
  await writeFile(fake,'#!/usr/bin/env node\nconst a=process.argv.slice(2); console.log(JSON.stringify(a[0]==="ls"?{terminals:[{address:"t1",state:"live",agent:"codex",status:"done"}]}:{state:"live",reported:true,status:{app:"codex",state:"done"},title:"T",labels:{}}));\n');
  await chmod(fake,0o755);
  const before=process.env.HERDR_HC;
  process.env.HERDR_HC=fake;
  try{
    const core=new HoopoeHerdr();
    const result=await core.handle(req('/api/chief/v1/herdr/agents'));
    assert.equal(result.status,200); assert.equal(result.body.agents[0].address,'t1');
    assert.deepEqual(result.body,await new HerdrClient().listAgents());
  }finally{if(before===undefined)delete process.env.HERDR_HC;else process.env.HERDR_HC=before;}
});
