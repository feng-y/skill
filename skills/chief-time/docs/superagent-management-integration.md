# SuperAgent management integration

This record covers the stage chain that makes real Hoopoe management run on `@superagent/core`. Each stage first gives its design and self-review, then its actual result. Baseline is `f9ef9cf` on `feat/superagent-hoopoe-p1-20261213`.

## S1. Management entry and single owner

### Current state (evidence)

- `chief-time start` (`deployment.start`) binds a native Chief terminal, sets `chief.mode`, and calls `start_driver`. `start_driver` runs `chief-time driver` in a background hc terminal.
- `cli.driver` holds `<root>/driver.lock` and loops `reconcile_once`. That is `identity.reconcile`, `group_chat.sync`, `collect_verdicts`, the `group_chat.deliver_*` sends, then `tick`.
- `tick` runs `retirement.advance` and `observe_workers`, then sends one wake to the native Chief. `observe_workers` turns hc facts into `inbox` rows through `Store.observe`, `worker.inspect`, `fire_timers` and `ensure_followups`.
- `Store.prepare_wake` selects the unsettled inbox rows of ready Todos and stamps them with one `wake_id`.
- Every Chief write command (`claim`, `settle`, `send`, `launch`, `ask`, `update` with a generation, and others) passes `cli.actor`. `actor` requires `HC_TERMINAL_ID` to be the bound native Chief.
- User intake (`add`, `bind`, `answer`, `stop`) passes `group_chat.human_only`.

### Goal

A Profile can run its management on SuperAgent. The user enters through the same `start`, `start-driver`, `driver` and `stop` commands. Exactly one owner advances the Profile at a time. Todo, Worker, authorization and history stay in the existing Store.

### Data and state authority

- The Store stays the authority for Todos, Workers, authority grants, inbox, decisions and history.
- `<root>/engine.json` holds `{"engine": "superagent"}`. It is Profile configuration, like `thread.json`. A missing file means the native engine.
- `<root>/superagent/superagent.db` is the SuperAgent store. It owns sessions, runs, timers, memory and effects for this Profile.
- A Todo maps to the scope `{module: "hoopoe", owner: <profile id>, workRef: <todo id>}`. Inbox rows without a Todo use `workRef: "profile"`.

### Call and transaction boundaries

- `chief-time start --engine superagent` is user-only. It holds `lifecycle.lock`. A rerun while the host holds `driver.lock` returns `already_running`; a native driver holding it is refused. The command writes `engine.json` first, which fences native Chief commands, then calls `Store.engage_superagent`. That transaction refuses an auto native Chief, an open wake, or a `prepared`/`unknown` action, then sets `chief.mode='auto'`. On refusal the command writes back the previous owner, so a refused switch leaves the native path working. Then it calls `start_driver`.
- A crash between the file write and the Store commit leaves `engine.json` at superagent with no SuperAgent store. A rerun treats that as a native owner: it either completes the switch or writes `native` back on refusal. A rerun on a Profile whose SuperAgent store exists keeps superagent on refusal.
- `engine.json` that is unreadable or names an unknown engine raises `Conflict` in every reader. It never falls back to native.
- `cli.driver` with the superagent engine keeps `driver.lock` and runs the host `superagent-host/host.ts` as a child. The lock fd passes to the child, so the lock stays held while the host lives, even if the Python parent dies. The parent restarts a crashed host with backoff while the Profile is not stopped.
- The host calls `superagent_bridge.py` op `poll`. One Python process runs `identity.reconcile`, `group_chat.sync` and `observe_workers`. It returns the Profile mode and the pending inbox rows. Pending uses the same selection as `prepare_wake`, extracted to `Store.pending_events`.
- The host submits each row as event `hoopoe:inbox:<id>` to its scope, then calls op `ack`. `ack` sets `settled=1, disposition='superagent'` only on rows that are still unsettled and unwoken. A crash between submit and ack resubmits the same event id, and `EventLog` dedupes it.

### Fences against a second dispatcher

- `cli.actor` refuses when the engine is superagent. No native Chief command can claim, settle, send or launch.
- `cli.tick` refuses when the engine is superagent. The old wake path and the `deliver_*` sends run only inside `reconcile_once`, which the native driver alone calls.
- `deployment.start` without `--engine superagent` refuses on a superagent Profile.
- `driver.lock` makes the native driver and the host mutually exclusive.

### Changed files

`cli.py`, `deployment.py`, `store.py`, `superagent_bridge.py`, new `skills/chief-time/superagent-host/{package.json,host.ts}`, bridge tests, this record.

### Failure and recovery

- Host crash: the parent restarts it. SuperAgent recovers runs, timers and effects from its SQLite file. Unacked inbox rows resubmit with the same id.
- Parent crash: the host keeps the inherited lock and stays the single owner. A new `driver` refuses until the host exits.
- `stop`: `chief.mode='stopped'`. The host sees it in the next `poll` and exits. The parent then exits.

### Required checks

Bridge unit tests for `pending_events`/`ack`/fences. A real isolated Profile: `add` and `bind` a disposable hc worker, `start --engine superagent`, observe the inbox row arrive as a SuperAgent event and get acked, a second `driver` refuses, a native `tick` and `actor` refuse, SIGKILL of the host restarts it without duplicate events, `stop` ends both processes.

### Done when

The checks above pass on a real isolated Profile, with the existing Todo and Worker identities unchanged.

### Self-review

- Reuse instead of new mechanism. `driver.lock`, `start_driver`, `observe_workers`, the `prepare_wake` selection and `actor` stay the single implementations. No second poller, no second inbox, no new fact table.
- `retirement.advance` and the `deliver_*` sends are not run by the host. They are side effects and become Effects in S3.
- `engine.json` is outside the Store. A schema bump would force every Profile to migrate for an opt-in mode. The file is written under `lifecycle.lock` before the Store row, so a crash leaves a stopped Profile that a rerun converges.
- No persistent state machine in Effect or Run changes in S1, so no TLA+ change.

### Result

- Commit: see the S1 commit on this branch.
- Real acceptance `docs/superagent-evidence/s1-acceptance.sh` on an isolated Profile passed 16 of 16. Log: `docs/superagent-evidence/s1-20261213.log`. It covers the real `add` and `bind` events arriving as SuperAgent events and handed off in the inbox, a second driver refused, native `tick`, `claim` and `start` refused, an idempotent rerun, a SIGKILLed host restarted with the next real `worker.done` ingested once, an orphaned host keeping `driver.lock`, `stop` ending the host, and unchanged Worker identity and Todo authority.
- Unit tests in `tests/test_superagent_bridge.py` pass 10 of 10. The switch-boundary cases fail when the owner write-back is removed. Affected suites `test_driver`, `test_deployment`, `test_state`, `test_mailbox`, `test_handoff`, `test_product` and `test_delivery` pass 110 of 110.
- `start_driver` launches `chief-time driver` through `hc run`, which does not carry this checkout's `PYTHONPATH`. The acceptance runs the same `driver` entry in a test hc terminal that carries it. An installed `chief_time` does not need this.
- The host is ingress-only at the end of S1. Its runtime is not wired, and it does not start Runs. S2 wires the Chief runtime.
- Not covered by a real fault: a crash between `submit` and `ack`. The resubmitted id is deduped by `EventLog`, which P0 already covers.
