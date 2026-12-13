import { HerdrClient, HerdrError } from '@feng-y/herdr-tools';
import type { HerdrReader, Identity, Snapshot, Cursor, Observation, Pending } from '@feng-y/herdr-tools';

// Hoopoe owns logical bindings and work acceptance. Herdr Tools owns the
// native observation. The view never creates a member or exposes input.
export type WorkerBinding = Identity;
export type NativeEvidence =
  | { state: 'observed'; source: 'native_execution'; session: string; observation: Observation; pending: Pending;
      cursor: Cursor; reset: boolean; more: boolean; history_truncated: boolean; bounded: true;
      attribution: 'observed tool events; not work completion or independent verification' }
  | { state: 'identity_changed' | 'unresolved' | 'unavailable'; reason: string };

type HttpReply = { status: number; body: unknown };
export interface HerdrRequest {
  method: string;
  // The host supplies the parsed request URL and its existing auth decision.
  url: URL;
  authenticated: boolean;
}
const prefix = '/api/chief/v1/herdr/agents';
const addressPattern = /^(?:[A-Za-z0-9][A-Za-z0-9_.-]*\/)?t[0-9a-z]+$/;
const fields = ['core', 'created_ms', 'pid', 'foreground_pid', 'app'] as const;

function matchesBinding(binding: WorkerBinding, snap: Snapshot): boolean {
  const local = binding.address.split('/').at(-1);
  return snap.agent.address === binding.address &&
    (snap.identity.address === binding.address || snap.identity.address === local) &&
    fields.every(key => binding[key] === snap.identity[key]);
}
function error(status: number, code: string): HttpReply {
  return { status, body: { error: { code } } };
}
function viewerSnapshot(snap: Snapshot) {
  // Only fields needed by the existing global Viewer. Never return the
  // native send binding, HC process identifiers, or an executable command.
  const native = snap.native.state === 'resolved'
    ? { state: snap.native.state, session: snap.native.session, source: snap.native.source }
    : snap.native;
  const page = 'cursor' in snap
    ? { reset: snap.reset, more: snap.more, history_truncated: snap.history_truncated }
    : {};
  return { agent: snap.agent, native, events: snap.events, observation: snap.observation,
    pending: snap.pending, ...page };
}

/** A direct-import application module, not a separate server or CLI bridge. */
export class HoopoeHerdr {
  private readonly reader: HerdrReader;
  constructor(reader: HerdrReader = new HerdrClient().readOnly()) {
    this.reader = reader;
  }

  async observeBound(binding: WorkerBinding, cursor?: Cursor): Promise<NativeEvidence> {
    try {
      const snap = await this.reader.inspect(binding.address, { limit: 40, cursor });
      if (!matchesBinding(binding, snap)) return { state: 'identity_changed', reason: 'native observation identity mismatch' };
      if (snap.native.state !== 'resolved' || !snap.observation || !('cursor' in snap))
        return { state: 'unresolved', reason: 'native session not resolved' };
      return { state: 'observed', source: 'native_execution', session: snap.native.session,
        observation: snap.observation, pending: snap.pending, cursor: snap.cursor, reset: snap.reset,
        more: snap.more, history_truncated: snap.history_truncated, bounded: true,
        attribution: 'observed tool events; not work completion or independent verification' };
    } catch (e) {
      if (e instanceof HerdrError && e.code === 'changed')
        return { state: 'identity_changed', reason: 'native session changed during read' };
      return { state: 'unavailable', reason: 'native observation unavailable' };
    }
  }

  /** Route adapter for the existing authenticated Hoopoe host. No listener,
   * state store, dispatch method, or authority to approve pending requests. */
  async handle(request: HerdrRequest): Promise<HttpReply | undefined> {
    const path = request.url.pathname;
    if (path !== prefix && !path.startsWith(prefix + '/')) return undefined;
    if (!request.authenticated) return error(401, 'unauthenticated');
    if (request.method !== 'GET' || request.url.search) return error(404, 'not_found');
    try {
      if (path === prefix) return { status: 200, body: await this.reader.listAgents() };
      const segment = path.slice(prefix.length + 1);
      if (!segment || segment.includes('/')) return error(404, 'not_found');
      let addr: string;
      try { addr = decodeURIComponent(segment); } catch { return error(404, 'not_found'); }
      if (!addressPattern.test(addr)) return error(404, 'not_found');
      return { status: 200, body: viewerSnapshot(await this.reader.inspect(addr, { limit: 80 })) };
    } catch (e) {
      if (e instanceof HerdrError && ['changed', 'ambiguous', 'not_agent'].includes(e.code))
        return error(409, e.code);
      return error(503, 'unavailable');
    }
  }
}
