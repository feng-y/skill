# Implementation status

Source: standalone component imported into `superagent/` on 2026-12-13.
The npm package remains private and has not been published. This repository owns the reusable
component. Rook and Hoopoe integrate later through its public entry and adapters.
The import contains generic source, storage adapters and acceptance code, not business code,
private configuration or credentials. Prior development and original verification records remain
preserved in the local migration source.

## Backend-neutral interface

`DocumentStore` previously exposed `mysql2` `PoolConnection` in its public signatures. That
dependency is gone:

- `TransactionContext` is an opaque `{ handle }` owned by the adapter that created it.
- Core imports only its own modules and Node builtins; `scripts/superagent-boundary-check.ts`
  enforces that.
- SQLite is the local default, MySQL is optional, and both run the same
  `test/store-contract.ts` suite.

## Verified on this machine

- `npm run typecheck` and `npm run build` pass for the standalone package.
- `npm test` passes 27 tests and skips the MySQL marker: core primitives, the shared store
  contract on SQLite, the shared snapshot contract on SQLite, and SQLite lifecycle cases.
- With `SUPERAGENT_TEST_MYSQL_URL` set, 38 tests pass: the same store and snapshot contracts also
  run against MySQL. Verification uses a local isolated test database and a host-provided mysql2
  3.24.6 driver; mysql2 is not a dependency of this package.
- `npm run acceptance` passes the standalone scenarios below with the real Codex runtime and
  SQLite, including a real host process kill and two scopes running concurrently.
- `npm run package:check` packs the built package, installs it into a temporary consumer and
  loads every public entry; an import of `@superagent/core/dist/memory.js` fails with
  `ERR_PACKAGE_PATH_NOT_EXPORTED`. Transcript: `acceptance/evidence/package-20261213.log`.

Acceptance transcript: `acceptance/evidence/sqlite-20261213.log`.

### Transaction contract

The shared store contract now proves these behaviours on SQLite and MySQL:

- A read or snapshot without a context sees committed rows only while another transaction is open.
- An independent write runs in its own transaction and survives another transaction's rollback;
  it never silently joins and then disappears.
- Two independent transactions run concurrently (serialized by the adapter) instead of being
  rejected as nested.
- A transaction context is owned by one store instance and one transaction; a finished or foreign
  context is rejected with `transaction_context_invalid`. Nested or no-context calls inside an
  action are rejected with `transaction_context_required`.

SQLite specifics stay inside the adapter: WAL, one writer with `BEGIN IMMEDIATE`, a per-canonical
path in-process write queue, a separate reader connection for committed-only external reads, and a
`busy_timeout` for writers in other processes. `close` refuses to run during an open transaction
and rejects later calls.

### Backend migration acceptance

`npm run acceptance:migration` creates one uniquely named isolated MySQL test database, drives
SQLite -> MySQL -> fresh SQLite with the real Codex runtime, and drops the database afterwards.
It passed on 2026-12-13 with 28 snapshot records and 8 runs:

1. Source SQLite holds completed, deferred, pending-timer, uncertain-Outbox and crashed-claim state.
2. SQLite -> isolated test MySQL snapshot round-trip preserves count, checksum and every field;
   the identical retry imports nothing.
3. MySQL resumes the crashed claim, fires the pending timer, keeps the approval waiting, accepts
   the answer, and reconciles the uncertain Outbox without a resend.
4. New MySQL writes roll back into a fresh SQLite, and the target does not replay old work.
5. Conflict, checksum tamper, codec mismatch and MySQL length/encoding violations are rejected
   with no partial writes.

Transcript: `acceptance/evidence/migration-20261213.log`. Procedure and boundaries:
`docs/migration.md`.

### Acceptance scenarios

1. Event -> real runtime -> file -> Memory -> Outbox.
2. Timer -> event -> run after a host restart.
3. Duplicate stable event id -> one run.
4. Deferred approval -> restart -> permission recheck -> resume.
5. Denied recheck stops the resumed work.
6. Killed host -> lease expiry -> another process reclaims.
7. Two hosts race on one event -> one run.
8. Unknown Outbox receipt -> reconcile without resend.
9. Two scopes run concurrently -> isolated events and Runs.

## Open work

- P1 is not started: durable effects, wider concurrent work, watchdog, trigger/recovery.
- No Rook or Hoopoe integration has been attempted from this package.
- The MySQL adapter takes a caller-created mysql2 pool. A distribution decision for the
  optional driver is still open.
- SQLite transactions are serialized per canonical database file inside one process (path aliases
  are resolved), so two instances on one file do not race in-process; across processes the adapter
  relies on `busy_timeout`. Long-running work stays outside the transaction.
- Offline snapshots require a quiesced source and a single writer on the target. They cover
  SuperAgent documents only; native runtime sessions, workspace files, credentials and transport
  receipts are external. Changing codec ids requires an application-level re-encryption step.
- Snapshot files contain durable business payloads and must not be committed or shared as evidence.
