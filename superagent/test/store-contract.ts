import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { DocumentStore } from '../src/ports.js';

type Opened = { store: DocumentStore; close(): Promise<void> | void };

/** The behaviour every DocumentStore backend must share. */
export function documentStoreContract(name: string, open: () => Promise<Opened> | Opened): void {
  test(`${name}: revision compare-and-set rejects a stale writer`, async () => {
    const { store, close } = await open();
    try {
      assert.deepEqual(await store.read('scope', 'doc', 'owner', () => ({ n: 0 })),
        { revision: 0, value: { n: 0 } });
      assert.deepEqual(await store.write('scope', 'doc', 'owner', 0, { n: 1 }),
        { revision: 1, value: { n: 1 } });
      assert.deepEqual(await store.read('scope', 'doc', 'owner', () => ({ n: 0 })),
        { revision: 1, value: { n: 1 } });
      await assert.rejects(store.write('scope', 'doc', 'owner', 0, { n: 9 }), /configuration_conflict/);
    } finally {
      await close();
    }
  });

  test(`${name}: a failed transaction leaves the stored revision unchanged`, async () => {
    const { store, close } = await open();
    try {
      await store.write('rollback', 'doc', 'owner', 0, { n: 1 });
      await assert.rejects(store.transaction(async db => {
        const current = await store.readForUpdate('rollback', 'doc', 'owner', () => ({ n: 0 }), db);
        await store.write('rollback', 'doc', 'owner', current.revision, { n: 2 }, db);
        throw new Error('boom');
      }), /boom/);
      assert.deepEqual(await store.read('rollback', 'doc', 'owner', () => ({ n: 0 })),
        { revision: 1, value: { n: 1 } });
    } finally {
      await close();
    }
  });

  test(`${name}: concurrent stale writers cannot both commit`, async () => {
    const { store, close } = await open();
    try {
      await store.write('race', 'doc', 'owner', 0, { n: 1 });
      const results = await Promise.allSettled([
        store.write('race', 'doc', 'owner', 1, { n: 2 }),
        store.write('race', 'doc', 'owner', 1, { n: 3 }),
      ]);
      assert.equal(results.filter(result => result.status === 'fulfilled').length, 1);
      const rejected = results.find(result => result.status === 'rejected');
      assert.ok(rejected && rejected.status === 'rejected');
      assert.match(String(rejected.reason), /configuration_conflict/);
      assert.equal((await store.read('race', 'doc', 'owner', () => ({ n: 0 }))).revision, 2);
    } finally {
      await close();
    }
  });
}
