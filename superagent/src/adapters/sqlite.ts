import { createHash } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import type { ConfigurationDocument, DocumentReadLock, DocumentStore, TransactionContext } from '../ports.js';

type Codec = { encode(value: unknown): string; decode(text: string): unknown };
const jsonCodec: Codec = { encode: value => JSON.stringify(value), decode: text => JSON.parse(text) };
const documentKey = (scope: string, id: string, owner: string) =>
  createHash('sha256').update(scope + '\0' + id + '\0' + owner).digest('hex');
// SQLite allows one writer. Serialize transactions per file in this process so a second
// store on the same file waits in JavaScript instead of blocking the event loop in SQLITE_BUSY.
const writeQueues = new Map<string, Promise<unknown>>();

/**
 * The local default DocumentStore. It uses node:sqlite in WAL mode, a short BEGIN IMMEDIATE
 * transaction and revision compare-and-set, so several processes can share one database file.
 */
export class SqliteDocumentStore implements DocumentStore {
  private readonly db: DatabaseSync;
  private readonly context: TransactionContext;
  private readonly select: ReturnType<DatabaseSync['prepare']>;
  private readonly insert: ReturnType<DatabaseSync['prepare']>;
  private readonly update: ReturnType<DatabaseSync['prepare']>;
  private depth = 0;

  constructor(private readonly path: string, private readonly codec: Codec = jsonCodec) {
    this.db = new DatabaseSync(path);
    this.db.exec('PRAGMA journal_mode = WAL');
    this.db.exec('PRAGMA synchronous = NORMAL');
    this.db.exec('PRAGMA busy_timeout = 5000');
    this.db.exec(`CREATE TABLE IF NOT EXISTS superagent_document_v1 (
      document_key TEXT NOT NULL PRIMARY KEY,
      document_scope TEXT NOT NULL,
      document_id TEXT NOT NULL,
      owner_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      content TEXT NOT NULL,
      updated_at INTEGER NOT NULL
    )`);
    this.context = { handle: this.db };
    this.select = this.db.prepare(
      'SELECT document_scope,document_id,owner_id,revision,content FROM superagent_document_v1 WHERE document_key=? LIMIT 1');
    this.insert = this.db.prepare(
      'INSERT INTO superagent_document_v1 (document_key,document_scope,document_id,owner_id,revision,content,updated_at) VALUES (?,?,?,?,?,?,?)');
    this.update = this.db.prepare(
      'UPDATE superagent_document_v1 SET revision=?,content=?,updated_at=? WHERE document_key=? AND revision=?');
  }

  async transaction<T>(action: (db: TransactionContext) => Promise<T>, connection?: TransactionContext): Promise<T> {
    if (connection) return action(connection);
    if (this.depth) throw new Error('superagent_transaction_nested_without_context');
    const run = (writeQueues.get(this.path) ?? Promise.resolve()).then(async () => {
      this.db.exec('BEGIN IMMEDIATE');
      this.depth++;
      try {
        const result = await action(this.context);
        this.db.exec('COMMIT');
        return result;
      } catch (error) {
        try { this.db.exec('ROLLBACK'); } catch {}
        throw error;
      } finally {
        this.depth--;
      }
    });
    writeQueues.set(this.path, run.then(() => undefined, () => undefined));
    return run;
  }

  async read<T>(scope: string, id: string, ownerId: string, initial: () => T, db?: TransactionContext,
    current: DocumentReadLock = false): Promise<ConfigurationDocument<T>> {
    if (current && !db) throw new Error('configuration_current_read_requires_transaction');
    return this.readDocument(scope, id, ownerId, initial);
  }

  async readForUpdate<T>(scope: string, id: string, ownerId: string, initial: () => T,
    db: TransactionContext): Promise<ConfigurationDocument<T>> {
    if (!db) throw new Error('configuration_current_read_requires_transaction');
    return this.readDocument(scope, id, ownerId, initial);
  }

  private readDocument<T>(scope: string, id: string, ownerId: string, initial: () => T): ConfigurationDocument<T> {
    const row = this.select.get(documentKey(scope, id, ownerId)) as
      { document_scope: string; document_id: string; owner_id: string; revision: number; content: string } | undefined;
    if (!row) return { revision: 0, value: initial() };
    if (row.document_scope !== scope || row.document_id !== id || row.owner_id !== ownerId) {
      throw new Error('superagent_document_unavailable');
    }
    return { revision: Number(row.revision), value: this.codec.decode(row.content) as T };
  }

  async write<T>(scope: string, id: string, ownerId: string, expected: number, value: T,
    connection?: TransactionContext, _options?: { clearPrevious?: boolean }): Promise<ConfigurationDocument<T>> {
    if (!Number.isSafeInteger(expected) || expected < 0) throw new Error('invalid_revision');
    if (connection || this.depth) return this.writeWithin(scope, id, ownerId, expected, value);
    return this.transaction(async () => this.writeWithin(scope, id, ownerId, expected, value));
  }

  private writeWithin<T>(scope: string, id: string, ownerId: string, expected: number, value: T): ConfigurationDocument<T> {
    const key = documentKey(scope, id, ownerId);
    const row = this.select.get(key) as
      { document_scope: string; document_id: string; owner_id: string; revision: number } | undefined;
    if (!row) {
      if (expected !== 0) throw new Error('configuration_conflict');
      this.insert.run(key, scope, id, ownerId, 1, this.codec.encode(value), Date.now());
      return { revision: 1, value };
    }
    if (row.document_scope !== scope || row.document_id !== id || row.owner_id !== ownerId) {
      throw new Error('superagent_document_unavailable');
    }
    if (Number(row.revision) !== expected) throw new Error('configuration_conflict');
    const result = this.update.run(expected + 1, this.codec.encode(value), Date.now(), key, expected);
    if (Number(result.changes) !== 1) throw new Error('configuration_conflict');
    return { revision: expected + 1, value };
  }

  reset(): void {
    this.db.exec('DELETE FROM superagent_document_v1');
  }

  close(): void {
    this.db.close();
  }
}

export function openSqliteDocumentStore(path: string, codec: Codec = jsonCodec):
{ store: SqliteDocumentStore; close(): void } {
  const store = new SqliteDocumentStore(path, codec);
  return { store, close: () => store.close() };
}
