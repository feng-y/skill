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

## S2. Chief runtime and supervision decisions

### Current state (evidence)

- The native Chief is a Codex, Claude Code or Pi terminal. A wake tells it to load `SKILL.md`, run `brief` and `inspect`, read Worker replies with `group-message`, act through CLI commands, and `settle`.
- `views.inspect_todo` returns the Todo, eligibility, Workers, action history, timers, memory, worktrees and reviews. `group_native` holds the captured native Worker replies that `group_chat.sync` writes.
- `Store.change_todo` with a generation applies the automatic Chief rules. It refuses user-authority changes and cancel, and completion needs explicit evidence, no open decision, no unmet dependency and no unknown native action. `Store.ask` dedupes by `ask_key`.
- `Store.check_generation` requires a non-null native Chief binding. S1 leaves an earlier native binding in place, so `identity.reconcile` and `group_chat` still treat that terminal as the Profile's controller member.
- Codex 0.177 on this host. The read-only sandbox cannot run shell commands (bwrap `pivot_root` fails). With user config it exposes `tmux_type` and the clawsec connector through MCP and plugins. With `--disable shell_tool,unified_exec,code_mode_host,plugins,remote_plugin,apps,browser_use,hooks,multi_agent,image_generation,goals`, `-c mcp_servers={}` and `--sandbox read-only`, its router refuses `exec` ("code-mode host is disabled") and `apply_patch` (read-only sandbox), and no file is created. `--ignore-user-config` drops the local gateway provider that the supported login uses, so requests time out. User config therefore stays, minus MCP, plugins and the listed features.
- Claude Code 2.1 with `--tools ""` and `--strict-mcp-config` lists no callable tool except structured output in its init event.

### Goal

Every SuperAgent Run of a Todo scope asks a real native Chief what to do next from the Todo's facts. The Chief returns decisions only. Each side effect runs as an authorized Effect, and its receipt comes back to the same session as the next Run. A Chief follow-up timer wakes the session without a user message.

### Data and state authority

- Todo, Worker, decision and authority facts stay in the Store. The Chief never writes them directly.
- SuperAgent owns sessions, runs, timers and effects in `<root>/superagent/superagent.db`.
- `<root>/superagent/chief/chief-sessions.json` maps a SuperAgent session id to the native session. For Codex that is the thread id from `thread.started`. For Claude Code it is the UUID passed to `--session-id`.
- Switching to SuperAgent now archives a native Chief binding into `binding_history`, clears it and bumps the generation, the same way `activate` replaces a Chief. `check_generation` accepts a null binding only when `engine.json` says superagent. `engine()` moves to `store.py` so the Store and `deployment` share one parser.

### Run flow and boundaries

1. `definition.batch` folds all events claimed for one scope into one Run. A deferred answer still runs alone.
2. The runtime calls bridge op `brief`. It returns `inspect_todo`, the last native Worker replies from `group_native`, and read-only workspace evidence per bound Worker cwd (`git status --short`, `git log --oneline -5`, `git diff --stat`, a truncated `git diff`). The runtime adds this scope's effects from `agent.effects.list`.
3. The prompt carries `SKILL.md` as the Soul, `superagent-host/chief.md` as the SuperAgent operating contract, the Run's events and the brief. The adapter runs the native Chief with no side-effect tool and a JSON schema. Codex resumes its thread with `codex exec resume`. Claude Code resumes with `--resume`.
4. The decision is `{summary, actions[]}`. Each action maps to one Effect or one follow-up.
   - `send {target, text}` becomes `hoopoe.send`, which is not idempotent. Authorize rechecks that the Todo is ready, grants `send`, and binds the target. Execute uses `HC.send` with the target-ready check and the `[superagent-op:<id>]` marker. In S2 its `status` answers `unknown` only. S3 adds the receipt rule.
   - `update {status, nextAction, evidence}` becomes `hoopoe.update`, which is idempotent. Execute calls `change_todo` with the generation and the revision from the brief. A revision conflict whose values are already applied confirms. Any other conflict fails without retry. Before `completed`, authorize denies while this scope has a pending, claimed or unknown effect.
   - `ask {question, basis, options}` becomes `hoopoe.ask`, which is idempotent. It calls `Store.ask` with `ask_key` set to the operation id.
   - `check {argv}` becomes `hoopoe.check`, which is idempotent. It runs only argv whose prefix is on an allowlist (`git diff|log|status|show`, `python3 -m pytest|unittest`, `pytest`, `node --test`, `npm test`), without a shell, in the bound Worker cwd, with a timeout. The output tail is the receipt.
   - `followup {seconds, reason}` calls `input.followUp`, a durable SuperAgent timer.
5. Operation id is `hoopoe:<todo>:<eventDigest>:<index>:<kind>`, where `<eventDigest>` is the first 16 hex characters of sha256 over the Todo id and the first event id. A receipt event id embeds the operation id, so a raw event id would grow every turn past the 200-character limit. The follow-up timer id is `chief:<eventDigest>:<index>`, under the timer's 64-character limit. Effects are recorded with the event ack, so a Run that crashes records none, and a replayed Run cannot collide with them.
6. The runtime drops a `send` to a target that still has a pending, claimed or unknown `hoopoe.send` in this scope, and says so in the Run summary. This is the logical no-blind-resend guard.
7. SuperAgent writes the receipt event `effect:<id>:<attempts>:<state>` to the source session. That event starts the next Run.

### Fences against bypass

- The native Chief process has no shell, no file write, no MCP and no plugin. It can only answer.
- The bridge executors are the only callers of `HC.send`, `change_todo` and `ask` for this Profile. Native Chief commands stay fenced by S1.

### Changed files

`store.py` (engine parser, engage archives the binding, `check_generation`), `deployment.py`, `superagent_bridge.py` (ops `brief`, `authorize`, `send`, `update`, `ask`, `check` on the managed Profile), new `superagent-host/{chief.ts,chief.md}`, `host.ts`, bridge tests, this record.

The P1 slice ops `setup`, `observe`, `todo` and `revoke` and `superagent/acceptance/hoopoe/slice.ts` are scripted test paths with their own root rule. They are retired here. Their evidence stays at `a5d74b1`. `worker.sh` stays because the S1 acceptance uses it.

### Failure and recovery

- Native Chief fails or times out: the Run fails retryable, and SuperAgent retries the events.
- Host crash inside a Run: the claim expires, the Run replays, and no effect was recorded.
- Lost session map entry: the next Run starts a new native session. The brief still carries every fact.

### Required checks

Bridge unit tests for `update` idempotency, completion denial with an open effect, `check` allowlist, and the binding archive on switch. A real isolated Profile: one Todo with a disposable worker, the real Codex Chief decides a `send` from the Todo facts, the send's `confirmed` receipt event starts the next Run, and a Chief follow-up timer fires a Run with no user message.

### Done when

The real Chief loop above runs on the real entry, and every side effect in it is an Effect record with a receipt.

### Self-review

- No second context source. `inspect_todo`, `group_native`, `change_todo`, `ask` and `HC.send` are the existing implementations.
- Hoopoe's own `ensure_followups` fallback still produces inbox events through the S1 poll. Chief follow-ups use the SuperAgent timer, which is the component's documented wake path. Neither duplicates the other's facts.
- `check` runs code that the Worker wrote. That is the same trust as running the Worker's tests by hand, and the allowlist keeps the Chief from naming arbitrary programs.
- No new persistent state machine in Effect or Run. The switch archive reuses the `activate` transition. No TLA+ change.

### Result

- Core defect found by the first real run and fixed in `superagent/src/superagent.ts`. `submitReceipt` woke the RunScheduler inside the Effect settlement transaction. The tick inherited the store's transaction context, so every drain threw `superagent_transaction_context_required` and no receipt continued the session. `dispatchEffects` and `resolveEffect` now wake after their transactions commit. New test `F10` fails with the old wake (two drain failures, no second Run) and passes with the fix. Core suite 63 pass, 0 fail, 1 skipped (MySQL).
- Host defect found by the same run. The follow-up `scheduleId` embedded the event id and broke the 64-character timer limit (`invalid_timer`). Operation ids had the same growth. Both now use the `<eventDigest>` of step 5.
- Real acceptance `docs/superagent-evidence/s2-acceptance.sh` on an isolated Profile with the real Codex Chief, log `s2-20261213.log`. The Chief read the Todo facts and sent the Worker an instruction. Its `confirmed` receipt event started the next Run. The Worker's `worker.done` reached the Chief, which did not take it as acceptance and asked the Worker for evidence. Four Chief follow-up timers fired Runs with no inbound message. Two sends, two delivered markers, no unknown, no repeat, no failed Run, Todo left `blocked` for a person. 8/9 passed on the run. The ninth check counted lines of a one-line list. After the count was fixed, the same check re-read from the preserved run dir passes (2 confirmed, 2 delivered).
- Bridge tests 14/14. Chief Time regressions after the `store.py` change: driver 7, deployment 6, state 21, mailbox 8, handoff 15, product 14, delivery 39, all OK.
- Open for S3. `hoopoe.send` still calls `HC.send` directly with its own marker and has no `status`. A send and an `update` in one decision both passed in this run only because send ignores the Todo revision.
