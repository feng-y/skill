import { stat } from 'node:fs/promises';
import { address, digest, HerdrError, obj, str, PROTOCOL, MAX_EVENTS } from './types.js';
import type { Identity, SessionRef, Snapshot, AgentInfo, Observation, Pending, RecordValue } from './types.js';
import { HcClient, describe, statusOf } from './hc.js';
import type { HcCall } from './hc.js';
import { resolveSession } from './session.js';
import type { SessionResolver } from './session.js';
import { readEvents, bounded } from './transcript.js';
import { observations } from './observation.js';

export interface InspectOptions {cursor?: unknown; limit?: number}
export interface SendReceipt {
  submission: 'hc_returned'; binding: string; receipt: RecordValue;
  native_delivery: 'unconfirmed'; atomic_session_check: false;
}
export interface HerdrReader {
  listAgents(options?: {local?: boolean}): Promise<{agents: AgentInfo[]; scope: 'local' | 'hc'; partial: boolean}>;
  inspect(addr: string, options?: InspectOptions): Promise<Snapshot>;
}
export interface HerdrOptions {hc?: HcCall; resolve?: SessionResolver}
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
  constructor(options: HerdrOptions = {}) {
    this.hc = new HcClient(options.hc);
    this.resolve = options.resolve ?? resolveSession;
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
