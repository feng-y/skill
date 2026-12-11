import type { ChiefApi } from '../api/types.ts';

export interface DraftStore {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}

export type ThreadTab = 'chat' | 'progress' | 'artifacts' | 'management';
export type ChiefTheme = 'light' | 'dark' | 'system';

export interface ThreadRoute {
  tab: ThreadTab;
  agent: string | null; // selected Agent in the right panel
  focus: string | null; // decision id whose inline card should be brought into view
  agentsOpen: boolean;
}

export interface ChiefModuleProps {
  api: ChiefApi;
  draftStore: DraftStore;
  title: string;
  theme?: ChiefTheme;
  route: ThreadRoute;
  onRoute: (route: ThreadRoute) => void;
  onState?: (state: import('../api/types.ts').StateDto) => void; // the host shows the same snapshot's counts
  onOpenRail?: () => void; // narrow layouts open the project tree as a drawer
  pollIntervalMs?: number;
}
