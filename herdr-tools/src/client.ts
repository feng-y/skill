import { stat } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { address, digest, HerdrError, obj, str, int, PROTOCOL, MAX_EVENTS } from './types.js';
import type { Identity, SessionRef, Snapshot, AgentInfo, Observation, Pending, RecordValue } from './types.js';
import { HcClient, describe, statusOf } from './hc.js';
import type { HcCall } from './hc.js';
import { resolveSession } from './session.js';
import type { SessionResolver } from './session.js';
import { readEvents, bounded } from './transcript.js';
import { observations } from './observation.js';
import { InteractionClaims, parsePrompt, requestId, inputKey } from './interaction.js';
import type { InteractionCard, InteractionAction, InteractionReceipt, Answer } from './interaction.js';

export interface InspectOptions {cursor?: unknown; limit?: number}
export interface SendReceipt {
  submission: 'hc_returned'; binding: string; receipt: RecordValue;
  native_delivery: 'unconfirmed'; atomic_session_check: false;
}
export interface HerdrReader {
  listAgents(options?: {local?: boolean}): Promise<{agents: AgentInfo[]; scope: 'local' | 'hc'; partial: boolean}>;
  inspect(addr: string, options?: InspectOptions): Promise<Snapshot>;
}
export interface HerdrOptions {hc?: HcCall; resolve?: SessionResolver; claimsDir?: string}
function split(addr: string): {machine?: string; local: string} {
  const a = address(addr), i = a.indexOf('/');
  return i < 0 ? {local: a} : {machine: a.slice(0, i), local: a.slice(i + 1)};
}
async function logIdentity(ref: SessionRef): Promise<string> {
  const s = await stat(ref.path, {bigint: true});
  return s.dev + ':' + s.ino;
}
async function bound(ident: Identity, ref: SessionRef) {
  return {...ident, session: ref.session, log: ref.path, inode: await logIdentity(ref)};
}
function sendToken(binding: Awaited<ReturnType<typeof bound>>, ref: SessionRef): string {
  return digest({...binding, ...(ref.format === 'pi' ? {leaf: ref.leaf ?? null} : {})});
}

/** One implementation for local TS callers and the CLI. No state store, scheduling or model calls. */
export class HerdrClient implements HerdrReader {
  readonly hc: HcClient;
  private readonly resolve: SessionResolver;
  private readonly claims: InteractionClaims;
  constructor(options: HerdrOptions = {}) {
    this.hc = new HcClient(options.hc);
    this.resolve = options.resolve ?? resolveSession;
    this.claims = new InteractionClaims(options.claimsDir ?? join(process.env.XDG_STATE_HOME || join(homedir(), '.local/state'), 'herdr-tools', 'interaction-claims'));
  }
  async doctor() { return {protocol: PROTOCOL, core: await this.hc.core()}; }
  listAgents(options: {local?: boolean} = {}) { return this.hc.listAgents(options.local); }
  readOnly(): HerdrReader {
    return {listAgents: options => this.listAgents(options), inspect: (addr, options) => this.inspect(addr, options)};
  }
  private async pending(t: RecordValue, addr: string, obs?: Observation): Promise<Pending> {
    if (!['blocked', 'waiting', 'needs_input', 'attention'].includes(statusOf(t).state ?? '')) return {state: 'unknown', screen: null};
    const s = await this.hc.call(['read', '--json', '--lines', '25', addr]);
    const {text, truncated} = bounded(str(s.text) ?? '');
    return {state: 'waiting', screen: text, truncated: truncated || !s.complete,
      question_candidates: obs?.question_candidates ?? []};
  }
  async inspect(addr: string, options: InspectOptions = {}): Promise<Snapshot> {
    const {machine, local} = split(addr), limit = options.limit ?? 80;
    if (!Number.isInteger(limit) || limit < 1 || limit > MAX_EVENTS) throw new HerdrError('invalid', 'limit must be 1–200');
    if (machine) {
      const args = ['inspect', local, '--limit', String(limit)];
      if (options.cursor !== undefined) {
        const encoded = JSON.stringify(options.cursor);
        if (Buffer.byteLength(encoded) > 4096) throw new HerdrError('invalid', 'cursor too large');
        args.push('--cursor=' + encoded);
      }
      const value = await this.hc.remote(machine, args);
      if (!obj(value.agent).address || !obj(value.native).state || !Array.isArray(value.events))
        throw new HerdrError('unavailable', 'remote snapshot malformed');
      return {...value, agent: {...obj(value.agent), address: addr}} as unknown as Snapshot;
    }
    const t = await this.hc.terminal(local), ident = await this.hc.identity(t, local);
    let ref: SessionRef;
    try { ref = await this.resolve(t, ident); }
    catch (e) {
      if (!(e instanceof HerdrError) || (e.code !== 'unresolved' && e.code !== 'ambiguous' && e.code !== 'unsupported')) throw e;
      const latest = await this.hc.terminal(local), pending = await this.pending(latest, local);
      if (digest(await this.hc.identity(await this.hc.terminal(local), local)) !== digest(ident))
        throw new HerdrError('changed', 'agent changed during read');
      return {agent: describe(latest, local), identity: ident, native: {state: e.code, reason: e.message},
        events: [], observation: null, pending};
    }
    const binding = await bound(ident, ref), page = await readEvents(ref, binding, options.cursor, limit);
    const obs = observations(page.events);
    const latest = await this.hc.terminal(local), pending = await this.pending(latest, local, obs);
    const current = await this.hc.terminal(local), currentId = await this.hc.identity(current, local);
    const currentRef = await this.resolve(current, currentId);
    if (sendToken(await bound(currentId, currentRef), currentRef) !== sendToken(binding, ref) || page.cursor.inode !== binding.inode)
      throw new HerdrError('changed', 'agent/session changed during read; inspect again');
    return {agent: describe(latest, local), identity: ident,
      native: {state: 'resolved', session: ref.session, source: ref.source, binding: sendToken(binding, ref)},
      ...page, observation: obs, pending};
  }
  private async captureCard(local: string): Promise<{card: InteractionCard; claim?: string}> {
    const t = await this.hc.terminal(local);
    if (statusOf(t).state !== 'blocked') return {card:{state:'none',reason:'Agent is not reporting a blocked request'}};
    const id = await this.hc.identity(t,local);
    const turn=int(t.turn), statusMs=int(t.status_ms);
    if (turn===undefined || statusMs===undefined)
      return {card:{state:'unresolved',reason:'HC blocked episode identity incomplete'}};
    let ref: SessionRef;
    try {ref=await this.resolve(t,id);}
    catch(e){
      if(e instanceof HerdrError && ['unresolved','ambiguous','unsupported'].includes(e.code))
        return {card:{state:'unresolved',reason:'native session identity not verified'}};
      throw e;
    }
    if(ref.source==='pid_bound_label' || (ref.format==='pi' && ref.source!=='pi_live_ref'))
      return {card:{state:'unresolved',reason:'live native session evidence required'}};
    const binding=await bound(id,ref), token=sendToken(binding,ref);
    const page=await readEvents(ref,binding,undefined,MAX_EVENTS);
    // Compare the fresh core/terminal/session before the screen read. Never
    // use scrollback as the current prompt and never treat a failed read as none.
    const now=await this.hc.terminal(local), current=await this.hc.identity(now,local);
    const currentRef=await this.resolve(now,current);
    if(sendToken(await bound(current,currentRef),currentRef)!==token || page.cursor.inode!==binding.inode ||
      statusOf(now).state!=='blocked' || int(now.turn)!==turn || int(now.status_ms)!==statusMs)
      throw new HerdrError('changed','Agent/session/request changed during inspection');
    const screen=await this.hc.call(['read','--json','--lines','0',local]);
    if(screen.complete!==true || typeof screen.text!=='string')
      return {card:{state:'unresolved',reason:'visible screen incomplete'}};
    const parsed=parsePrompt(id.app,screen.text,page.events,str(obj(now.status).kind));
    if(!parsed) return {card:{state:'unsupported',reason:'no complete supported request on the current screen'}};
    const request_id=requestId(token,turn,statusMs,parsed);
    // One response per native question or blocked episode, even if focus or
    // line wrapping changes. Request identity also binds the exact content.
    const native=parsed.prompt.kind==='question' ? parsed.prompt.native_call_id : null;
    const claim=digest(native ? {binding:token,native} : {binding:token,turn,statusMs,kind:parsed.prompt.kind});
    return {card:{state:'ready',request_id,binding:token,prompt:parsed.prompt},claim};
  }
  async card(addr: string): Promise<InteractionCard> {
    const {machine,local}=split(addr);
    if(machine){
      const value=await this.hc.remote(machine,['card',local]);
      if(!['none','unresolved','unsupported','ready'].includes(String(value.state)))
        throw new HerdrError('unavailable','remote card malformed');
      return value as unknown as InteractionCard;
    }
    return (await this.captureCard(local)).card;
  }
  private async respond(addr: string, binding: string, request: string, action: InteractionAction): Promise<InteractionReceipt> {
    const {machine,local}=split(addr);
    if(!/^[0-9a-f]{64}$/.test(binding) || !/^[0-9a-f]{64}$/.test(request))
      throw new HerdrError('invalid','exact binding and request id required');
    if(machine){
      const args=action.kind==='approval'
        ? ['approve',local,'--binding='+binding,'--request='+request,'--decision='+action.decision]
        : ['answer',local,'--binding='+binding,'--request='+request,'--answers='+JSON.stringify(action.answers)];
      const v=await this.hc.remote(machine,args,true);
      if(v.request_id!==request || v.action!==action.kind || !['hc_returned','unconfirmed','already_claimed'].includes(String(v.submission)))
        throw new HerdrError('unconfirmed','remote interaction receipt malformed');
      return v as unknown as InteractionReceipt;
    }
    const checked=async()=>{
      const captured=await this.captureCard(local);
      if(captured.card.state!=='ready' || captured.card.request_id!==request || captured.card.binding!==binding || !captured.claim)
        throw new HerdrError('changed','the current native request is not the one inspected');
      return {claim:captured.claim,key:inputKey(captured.card.prompt,action)};
    };
    const first=await checked();
    const result=(submission:InteractionReceipt['submission'], duplicate=false):InteractionReceipt=>({
      request_id:request,action:action.kind,submission,native_delivery:'unconfirmed',
      atomic_session_check:false,prompt_state:'unknown',duplicate});
    if(!await this.claims.claim(first.claim,request,binding,action))
      return result('already_claimed',true);
    let fresh:Awaited<ReturnType<typeof checked>>;
    try {
      fresh=await checked();
      if(fresh.claim!==first.claim || fresh.key!==first.key)
        throw new HerdrError('changed','native request changed before dispatch');
    }catch(e){
      // This owner has not attempted a key, so this claim can be released.
      await this.claims.release(first.claim);
      throw e;
    }
    let receipt:InteractionReceipt;
    try{
      await this.hc.call(['keys','--json',local,fresh.key],15000);
      receipt=result('hc_returned');
    }catch{
      // HC may still deliver the key. Retain the claim indefinitely rather than
      // turning a transport failure into an automatic retry.
      receipt=result('unconfirmed');
    }
    try {
      const after=await this.captureCard(local);
      if(after.card.state==='none' || (after.card.state==='ready' && after.card.request_id!==request))
        receipt.prompt_state='changed';
      else if(after.card.state==='ready' && after.card.request_id===request)
        receipt.prompt_state='still_pending';
    }catch{ /* a failed read is not a confirmed prompt transition */ }
    // A prompt transition does not prove the native result or model reply.
    await this.claims.finish(first.claim,receipt).catch(()=>{});
    return receipt;
  }
  async approve(addr: string,binding: string,request: string,decision: 'allow_once' | 'deny'):Promise<InteractionReceipt>{
    if(decision!=='allow_once' && decision!=='deny')throw new HerdrError('invalid','explicit allow_once or deny required');
    return this.respond(addr,binding,request,{kind:'approval',decision});
  }
  async answer(addr: string,binding: string,request: string,answers: Answer[]):Promise<InteractionReceipt>{
    if(!Array.isArray(answers) || !answers.length || Buffer.byteLength(JSON.stringify(answers))>24000)
      throw new HerdrError('invalid','bounded structured answers required');
    return this.respond(addr,binding,request,{kind:'question',answers});
  }
  async send(addr: string, expected: string, message: string): Promise<SendReceipt> {
    const {machine, local} = split(addr);
    if (typeof expected !== 'string' || !/^[0-9a-f]{64}$/.test(expected) || typeof message !== 'string' ||
      !message.trim() || Buffer.byteLength(message) > 24000 || message.includes('\0') || message.startsWith('-'))
      throw new HerdrError('invalid', 'binding and bounded nonempty message required');
    if (machine) {
      const v = await this.hc.remote(machine, ['send', local, '--binding=' + expected, '--message=' + message], true);
      if (v.submission !== 'hc_returned' || v.binding !== expected || v.native_delivery !== 'unconfirmed')
        throw new HerdrError('unconfirmed', 'remote send receipt malformed; inspect before retrying');
      return v as unknown as SendReceipt;
    }
    const check = async () => {
      const t = await this.hc.terminal(local), id = await this.hc.identity(t, local), ref = await this.resolve(t, id);
      if (ref.source === 'pid_bound_label' || (ref.format === 'pi' && ref.source !== 'pi_live_ref'))
        throw new HerdrError('unresolved', 'native send requires live session evidence');
      if (sendToken(await bound(id, ref), ref) !== expected)
        throw new HerdrError('changed', 'agent/session no longer matches inspected binding');
      if (statusOf(t).state !== 'idle') throw new HerdrError('not_ready', 'guarded send requires idle; inspect before another attempt');
    };
    await check();
    await check(); // Re-read identity and session immediately before the HC call.
    let receipt: RecordValue;
    try { receipt = await this.hc.call(['send', '--json', '--if', 'idle', local, message], 80000); }
    catch { throw new HerdrError('unconfirmed', 'send outcome unknown; inspect before retrying'); }
    return {submission: 'hc_returned', binding: expected, receipt, native_delivery: 'unconfirmed', atomic_session_check: false};
  }
}
