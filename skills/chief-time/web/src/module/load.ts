import { errorCode } from '../api/error.ts';
import type { ApiErrorCode, ChiefApi, MemoryDto, StateDto, StateQuery } from '../api/types.ts';
import type { ChiefView } from './types.ts';

const DETAIL = {
  todo: (api: ChiefApi, id: string, signal: AbortSignal) => api.getTodo(id, signal),
  memory: (api: ChiefApi, id: string, signal: AbortSignal) => api.getMemoryItem(id, signal),
};
export type DetailKind = keyof typeof DETAIL;
export type DetailData<K extends DetailKind> = Awaited<ReturnType<(typeof DETAIL)[K]>>;
export type Detail =
  | { [K in DetailKind]: { kind: K; id: string; data: DetailData<K> } }[DetailKind]
  | { kind: DetailKind; id: string; error: ApiErrorCode };

export interface PollQuery {
  state: StateQuery;
  memory: boolean;
  detail: { kind: DetailKind; id: string } | null;
}

export interface Snapshot {
  state: StateDto;
  memory: MemoryDto[] | null;
  detail: Detail | null;
}

export function parseView(view: ChiefView): { tab: 'chat' | 'attention' | 'todos' | 'memory'; id: string | null } {
  const slash = view.indexOf('/');
  if (slash < 0) return { tab: view as 'chat' | 'attention' | 'todos' | 'memory', id: null };
  return { tab: view.slice(0, slash) as 'todos' | 'memory', id: view.slice(slash + 1) };
}

export function pollQuery(view: ChiefView, state: StateQuery): PollQuery {
  const { tab, id } = parseView(view);
  const kind = ({ todos: 'todo', memory: 'memory' } as const)[tab as 'todos'];
  return { state, memory: tab === 'memory', detail: id && kind ? { kind, id } : null };
}

// Reads one consistent cycle. A failing detail read is reported in place instead of failing the whole poll.
export async function loadSnapshot(api: ChiefApi, query: PollQuery, signal: AbortSignal): Promise<Snapshot> {
  const key = query.detail;
  const detail = key && (DETAIL[key.kind](api, key.id, signal) as Promise<never>).then(
    data => ({ ...key, data }) as Detail,
    (error: unknown) => {
      if (errorCode(error) === 'unauthenticated') throw error;
      return { ...key, error: errorCode(error) } as Detail;
    },
  );
  const [state, memory, loaded] = await Promise.all([
    api.getState(query.state, signal), query.memory ? api.getMemory(signal) : null, detail,
  ]);
  return { state, memory, detail: loaded };
}
