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
- `npm test` passes 13 tests: core primitives plus the shared store contract on SQLite,
  including two store instances on one file and concurrent stale writers.
- With `SUPERAGENT_TEST_MYSQL_URL` set, the same contract passes on MySQL. The original verification used a local MySQL instance and a host-provided
  mysql2 3.24.6 driver; mysql2 is not a dependency of this package.
- `npm run acceptance` passes the standalone scenarios below with the real Codex runtime and
  SQLite, including a real host process kill and two scopes running concurrently.

Acceptance transcript: `acceptance/evidence/sqlite-20261212.log`.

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
- SQLite transactions are serialized per database file inside one process; across processes the
  adapter relies on `busy_timeout`. Long-running work stays outside the transaction.
