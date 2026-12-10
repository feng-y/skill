import { createContext, useContext } from 'react';
import type { ApiErrorCode, ChiefApi, MemberDto, StateDto, StateQuery } from '../api/types.ts';
import type { DetailData, DetailKind, Snapshot } from './load.ts';
import type { ChiefView, DraftStore } from './types.ts';

export interface ChiefContextValue {
  api: ChiefApi;
  draftStore: DraftStore;
  snapshot: Snapshot;
  state: StateDto;
  view: ChiefView;
  go(view: ChiefView): void;
  refresh(): void;
  filters: StateQuery;
  setFilters(filters: StateQuery): void;
  onOpenNativeSession: ((member: MemberDto) => void) | undefined;
}

export const ChiefContext = createContext<ChiefContextValue | null>(null);

export function useChief(): ChiefContextValue {
  const value = useContext(ChiefContext);
  if (!value) throw new Error('useChief outside ChiefModule');
  return value;
}

// The poll carries the detail for the current view; until it arrives for this id the panel shows loading.
export function useDetail<K extends DetailKind>(kind: K, id: string): { data: DetailData<K> } | { error: ApiErrorCode } | null {
  const detail = useChief().snapshot.detail;
  if (!detail || detail.kind !== kind || detail.id !== id) return null;
  return 'error' in detail ? { error: detail.error } : { data: detail.data as DetailData<K> };
}
