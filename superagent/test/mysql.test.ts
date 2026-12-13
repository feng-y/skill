import { test } from 'node:test';
import { openMysqlDocumentStore } from '../src/adapters/mysql.js';
import { documentStoreContract } from './store-contract.js';

const url = process.env.SUPERAGENT_TEST_MYSQL_URL;
const moduleName = 'mysql2/promise';

test('mysql: contract is skipped without SUPERAGENT_TEST_MYSQL_URL', { skip: !url }, () => {});

if (url) {
  documentStoreContract('mysql', async () => {
    const mysql = await import(moduleName) as { createPool(path: string): any };
    const pool = mysql.createPool(url);
    const { store, close } = await openMysqlDocumentStore(pool);
    await store.reset();
    return { store, close };
  });
}
