import type { ChiefApi, MemberDto } from '../api/types.ts';

export interface DraftStore {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}

// A host maps this to its own route segment, e.g. /workspace/chief/<view>.
export type ChiefView =
  | 'chat' | 'attention' | 'todos' | 'memory'
  | `todos/${string}` | `memory/${string}`;

export type ChiefTheme = 'light' | 'dark' | 'system';

export interface ChiefModuleProps {
  api: ChiefApi;
  draftStore: DraftStore;
  theme?: ChiefTheme;
  view?: ChiefView; // controlled when set
  onViewChange?: (view: ChiefView) => void;
  onOpenNativeSession?: (member: MemberDto) => void; // without it the module only copies the identifier
  pollIntervalMs?: number;
}
