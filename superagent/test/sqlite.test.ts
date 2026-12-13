import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { SqliteDocumentStore } from '../src/adapters/sqlite.js';
import { documentStoreContract } from './store-contract.js';

const dirs: string[] = [];

function databasePath(): string {
  const dir = mkdtempSync(join(tmpdir(), 'superagent-sqlite-'));
  dirs.push(dir);
  return join(dir, 'state.db');
}

documentStoreContract('sqlite', () => {
  const store = new SqliteDocumentStore(databasePath());
  return { store, close: () => store.close() };
});

test('sqlite: two store instances share one file and keep revision fencing', async () => {
  const path = databasePath();
  const first = new SqliteDocumentStore(path);
  const second = new SqliteDocumentStore(path);
  try {
    await first.write('shared', 'doc', 'owner', 0, { n: 1 });
    assert.deepEqual(await second.read('shared', 'doc', 'owner', () => ({ n: 0 })),
      { revision: 1, value: { n: 1 } });
    const results = await Promise.allSettled([
      first.write('shared', 'doc', 'owner', 1, { n: 2 }),
      second.write('shared', 'doc', 'owner', 1, { n: 3 }),
    ]);
    assert.equal(results.filter(result => result.status === 'fulfilled').length, 1);
    assert.equal((await first.read('shared', 'doc', 'owner', () => ({ n: 0 }))).revision, 2);
  } finally {
    first.close();
    second.close();
  }
});

test.after(() => {
  for (const dir of dirs) rmSync(dir, { recursive: true, force: true });
});
