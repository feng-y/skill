import { createHash, randomUUID } from 'node:crypto';
import { SuperAgentError } from './errors.js';
import type { Clock, DocumentStore } from './ports.js';
import { checkedScope, scopeId, type Scope } from './scope.js';

export type MemorySource = { sessionId: string; runId: string; messageId?: number | string };
export type MemoryFact = { topic?: string; text: string };
export type MemoryRecord = {
  id: string;
  topic: string;
  text: string;
  source: MemorySource;
  createdAt: number;
  updatedAt: number;
};
export type MemoryProgress = { runId: string; sessionId: string; summary?: string; updatedAt: number };
export type MemoryState = {
  entries: MemoryRecord[];
  progress: Record<string, MemoryProgress>;
  processed: Record<string, string[]>;
};
export type MemoryContext = { entries: MemoryRecord[]; progress: Record<string, MemoryProgress> };

const memoryScope = 'superagent-memory';
const sensitive = /[\uD800-\uDFFF\x00-\x1f\x7f]/u;

function sourceKey(source: MemorySource) {
  return [source.sessionId, source.runId, source.messageId ?? ''].join('\0');
}

function checkedFact(fact: MemoryFact): MemoryFact {
  if (!fact || typeof fact.text !== 'string' || !fact.text.trim() || fact.text.length > 20_000 || sensitive.test(fact.text) ||
    fact.topic !== undefined && (typeof fact.topic !== 'string' || fact.topic.length > 200 || sensitive.test(fact.topic))) {
    throw new SuperAgentError(400, 'invalid_memory');
  }
  return fact;
}

/**
 * Durable cross-Run, cross-Session Memory. The application decides what a fact means and when to
 * learn it; the component stores facts, per-Session progress and the processed watermark.
 */
export class MemoryStore {
  constructor(private readonly documents: DocumentStore, private readonly clock: Clock = () => Date.now()) {}

  private read(scope: Scope, db?: Parameters<DocumentStore['read']>[4], lock = false) {
    return lock
      ? this.documents.readForUpdate<MemoryState>(memoryScope, scopeId(scope), scope.owner, () => ({ entries: [], progress: {}, processed: {} }), db!)
      : this.documents.read<MemoryState>(memoryScope, scopeId(scope), scope.owner, () => ({ entries: [], progress: {}, processed: {} }), db);
  }

  async context(scope: Scope): Promise<MemoryContext> {
    checkedScope(scope);
    const { value } = await this.documents.transaction(db => this.read(scope, db));
    return { entries: value.entries, progress: value.progress };
  }

  async remember(scope: Scope, fact: MemoryFact, source: MemorySource): Promise<{ duplicate: boolean; record?: MemoryRecord }> {
    checkedScope(scope);
    checkedFact(fact);
    if (!source?.sessionId || !source.runId) throw new SuperAgentError(400, 'invalid_memory_source');
    return this.documents.transaction(async db => {
      const { revision, value } = await this.read(scope, db, true);
      const key = sourceKey(source);
      const seen = value.processed[key] ?? [];
      const digest = createHash('sha256').update(fact.text).digest('hex').slice(0, 32);
      if (seen.includes(digest)) return { duplicate: true };
      const now = this.clock();
      const record: MemoryRecord = {
        id: randomUUID(), topic: fact.topic ?? '', text: fact.text, source, createdAt: now, updatedAt: now,
      };
      value.processed[key] = [...seen, digest];
      value.entries = [...value.entries, record];
      await this.documents.write(memoryScope, scopeId(scope), scope.owner, revision, value, db, { clearPrevious: true });
      return { duplicate: false, record };
    });
  }

  async progress(scope: Scope, key: string, progress: Omit<MemoryProgress, 'updatedAt'>): Promise<void> {
    checkedScope(scope);
    if (!key || key.length > 200) throw new SuperAgentError(400, 'invalid_memory_progress');
    await this.documents.transaction(async db => {
      const { revision, value } = await this.read(scope, db, true);
      value.progress[key] = { ...progress, updatedAt: this.clock() };
      await this.documents.write(memoryScope, scopeId(scope), scope.owner, revision, value, db, { clearPrevious: true });
    });
  }

  async unprocessed(scope: Scope, sources: readonly MemorySource[]): Promise<MemorySource[]> {
    checkedScope(scope);
    const { value } = await this.documents.transaction(db => this.read(scope, db));
    return sources.filter(source => !(value.processed[sourceKey(source)]?.length));
  }
}
