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

## S3. Reliable execution and HC receipts

### Current state (evidence)

- After S2, `hoopoe.send` calls `HC.send` directly with a `[superagent-op:<id>]` marker. It has no `status`. An HC error outside the known kinds makes the Effect unknown, and nothing can ever resolve it except `resolveEffect`, which no Hoopoe entry calls.
- The P1 bridge `status` op that inferred absent from 200 screen lines plus 90 s was in the slice ops that S2 deleted. No code path infers absent from a screen now. S3 must not bring one back.
- HC has no idempotency key and no fencing. `hc send` waits for a person's unfinished draft. herdr-tools states the same limits: an HC receipt does not prove native delivery, there is no atomic compare-and-send, an unconfirmed send is never retried blindly, and request-scoped approval has no evidence yet (`herdr-tools/README.md`).
- Hoopoe already has a durable receipt for sends, used by the native Chief and by `deliver_queued`.
  - `actions` rows move `prepared → unknown → confirmed | absent`, or `prepared → cancelled`.
  - `prepare_action` checks the generation, the Todo revision, readiness, authority, the bound Worker identity, one unresolved action per Todo, and that the same logical send is not already confirmed.
  - `begin_action` rechecks all of that and commits `unknown`. That commit is the in-flight boundary.
  - The message carries `[chief-msg:<action id>]`. HC `started: true` confirms. Anything else stays `unknown`.
  - `group_chat.sync` upgrades `unknown` to `confirmed` only when the Worker's own native transcript holds a reply correlated to the exact marked payload (`correlated_input`). It never infers absent.
  - A person runs `reconcile-action <id> confirmed|absent --evidence`. That command is not fenced by S1.
  - Completion is refused while the Todo has an unknown action.
- Retire is Store-owned. Completing a Todo with `retire` authority and an accepted Pi delivery prepares a `retire` action. `retirement.advance` confirms it from the terminal's exit readback. The native `tick` runs `advance`. The S1 `poll` does not.

### Goal

Every Hoopoe send from SuperAgent goes through the existing action journal, so one Effect has exactly one action row. The Effect's `status` reads that row. Unknown stays unknown until native transcript evidence or a person resolves it. Absent is reported only where the journal proves no call was made.

### Contract

- Operation identity. Action id = first 40 hex characters of sha256 over the Effect operation id. The Worker sees `[chief-msg:<action id>]`, so the existing native correlation works unchanged.
- Authorize. The Effect `authorize` stays advisory (readiness, `send`, bound target).
- Recheck and claim. `execute` runs `prepare_action` with the revision the Chief saw, then `begin_action`. A conflict in either is a non-retryable failure with no HC call. A `begin_action` conflict also cancels the prepared row. This covers revocation (authority removed, Worker unbound) and a person's edit after the decision (revision changed).
- Call. `HC.send(binding, marked(text), ready_only=True)`. `not_ready_before_call` records absent and fails retryable. An identity `Conflict` records absent and fails without retry. HC `started: true` records confirmed. Any other HC error or a missing `started` records unknown, and the bridge exits 3.
- Status, by action row.

  | Row | Probe | Why it is trusted |
  | --- | --- | --- |
  | none | absent | HC is called only after `begin_action` commits the row |
  | prepared | cancel the row, then absent | a late `begin_action` from a stale executor now fails |
  | cancelled, absent | absent | recorded before any call |
  | unknown | unknown | only native correlation or a person may settle it |
  | confirmed | confirmed with the row's receipt | HC `started`, native reply, or person evidence |

  An absent probe lets SuperAgent run the send again under the same action id. `prepare_action` reopens an absent or cancelled row and refuses any other state.
- Host. A bridge exit other than 0 and 2 now throws, so a crashed bridge counts as unknown, never as a clean failure.
- Order. The Chief's `update` is recorded after the other intents of the same decision, so a send prepared at the revision the Chief saw runs first.
- Approve. HC has no request-scoped approval with evidence. The SuperAgent Chief has no approve action. A decision that needs approval goes to the person through `ask`.
- Retire. `poll` also runs `retirement.advance`, as the native `tick` did. `update` passes `delivery` (an accepted native reply id) to `change_todo`, so a completion under `retire` authority prepares the existing retire action. The retire receipt stays the terminal exit readback.
- Launch stays a person or harness step in this stage. S4 binds Workers through the real `bind`.

### Changed files

`superagent_bridge.py` (`send` through the journal, new `status`, `poll` runs `advance`, `update` passes `delivery`), `chief.ts` (status executor, crash is unknown, update last, `delivery` field), `chief.md`, `worker.sh` (also accepts the `chief-msg` marker), bridge tests, this record.

### Failure and recovery

- Host or bridge crash before `begin_action`: the claim expires, the Effect becomes unknown, `status` finds no row or a prepared row and returns absent, and the send runs again once.
- Crash after `begin_action`: the row is unknown. The Effect stays unknown. Other Todos continue in their own scopes. This Todo cannot send again or complete until the row settles.
- Native reply arrives: the next `poll` upgrades the row, the next reconcile returns confirmed, and the receipt event wakes the Chief.

### Required checks

Bridge tests on a real SQLite Store: each status row; a stale `begin_action` after the cancel fails; a crash after `begin_action` stays unknown and blocks a second send on that Todo but not on another Todo; revocation and a revision change make no HC call; a person's `reconcile-action` settles the probe. One real run on an isolated Profile: an injected unknown send is not resent, the other Todo keeps working, and a native reply or a person's reconcile continues the Chief.

### Done when

No Hoopoe send leaves SuperAgent outside the action journal. Every unknown send is resolved only by evidence.

### Self-review

- No second journal. The Effect is the intent and retry owner. The action row is the HC dispatch record and the only place native evidence lands. `status` is a read of the row, plus the prepared-row cancel that the native path also uses.
- No new persistent state or transition. `cancel_action` and the `prepare_action` reopen already exist. The stale-executor race is two SQLite transactions that both require `prepared`, so one of them wins. A counterexample test covers it, and no TLA+ change is needed.
- No claim that HC supports fencing or idempotency. The marker is a correlation id for evidence, not a dedupe key.

### Result

- `hoopoe.send` now runs `prepare_action`, `begin_action`, `HC.send` with `[chief-msg:<action id>]`, and `action_result`. The new bridge op `status` follows the table above. A bridge exit other than 0 and 2 is unknown on the host. The Chief's `update` runs after the decision's other intents. `poll` runs `retirement.advance`. `update` passes `delivery`.
- Bridge tests 18/18 on a real SQLite Store, covering the journal send, a busy target that is absent and reuses the action on retry, an unknown send that is never resent and holds only its Todo (and blocks its completion until a person reconciles it), a crash before the call that is absent and fences the stale executor, and revocation or a changed Todo making no call. A mutation without the prepared-row cancel fails the stale-executor test.
- Real acceptance `docs/superagent-evidence/s3-acceptance.sh`, log `s3-20261213.log`, real Codex Chief, two Todos with two Workers. An `hc` wrapper on the driver's PATH delivered the first send to Worker A and then returned non-JSON, a real lost receipt. The host was killed with SIGKILL after that. Run 2 passed 11/11:
  - A's send stayed unknown after the restart and a follow-up Run, and Worker A received it exactly once.
  - Todo B's send confirmed and its `worker.done` Run completed while A was unknown.
  - A could not complete.
  - A person's `reconcile-action` with the Worker log line confirmed the action. The Effect was settled by `status`, and its receipt Run completed.
  - No Todo completed without a person, and no Run failed.
- Run 1 failed two checks with one cause. The host set `runLeaseMs` to 15 minutes, so the killed host's Run leases blocked both scopes (`run_busy` 350 times) and nothing ran after the restart. The core heartbeat already renews a live Run every `claimLeaseMs / 3`. The override is removed, so a crash now holds a scope for at most the 120-second default lease.
- Observed. After the Chief opened an Ask, its `update` in the same decision was denied, because a Todo with an open decision is not ready. The Chief read the denial correctly.
- Not covered by a test here: the native transcript upgrade of an unknown send, which is the existing `group_chat.sync` path. The test Workers have no native transcript.

## S3b. Environment repair inside delegated authority

### Current state (evidence)

- `origin/fix/superagent-environment-20261214` (9782617) adds `superagent/environment`. `agent_environment.py install` places the versioned rm-root guard, its registration and the `superagent-environment` executable. It is idempotent, preserves unrelated settings, and refuses an unmanaged native hook unless the operator passes the reviewed `--adopt-sha256`. `doctor` is read-only and returns `{schema, version, runtime, ok, checks}`. Hoopoe's `doctor` reads it as `checks.runtime_environment`. The component states that it issues no authority and claims no request-scoped approval.
- Todo authority is a set of strings (`send`, `launch`, `worktree`, `merge`, `rook`, `accept`, `retire`). Only a person sets it. `change_todo` with a Chief generation refuses authority changes. No authority names a host, runtime or file.
- The `actions` journal has a free-text `kind`. `prepare_action` and `begin_action` check `kind in authority`, and `begin_action` commits the in-flight boundary.
- Request-scoped permission. herdr-tools reads pending screen and native question candidates as evidence only. It has no request id, no exact command and arguments bound to a live request, and no receipt for an approve or deny. `hc keys` and a generic terminal confirm are not request-scoped. No native capability exists here today.

### Goal

One real closed loop. A person grants a scoped environment repair. The Chief sees the failing health check, asks for the supported repair, and the Effect runs it through the action journal with a recheck, then rechecks health and resumes the Worker. The same request outside the grant does not run.

### Authority

- New Todo authority `environment`, set only by a person like the others. It says the Todo may request environment repairs. It is not implied by `send`.
- New Profile-level grant, also set only by a person: `ct grant-environment --runtime claude-code --home <dir> --claude-dir <dir> --operation install`. It binds one runtime, one target configuration and one supported operation to the component version present at grant time. `ct revoke-environment <grant>` revokes it. A table `environment_grants(id, runtime, home, claude_dir, operation, version, created, revoked)` holds them. The Chief has no path to write it.
- Supported operation is `install` without `--adopt-sha256`. That covers a missing component and a managed hook whose version drifted. An unmanaged hook, a conflicting registration and `disableAllHooks` stay refused by the installer and go to the person.

### Run flow

1. `brief` adds `environment`: the active grants with each target's read-only `doctor` result.
2. The Chief decides `repair {grant}`. It becomes `hoopoe.environment`, target the grant id.
3. Authorize (advisory) and then `prepare_action` and `begin_action` with kind `environment` recheck, in one transaction, the Todo authority, the grant being active, its runtime, target and operation, and the component version still equal to the granted one.
4. Execute runs `doctor`, then `agent_environment.py install --home --claude-dir`, then `doctor` again. The receipt holds the before and after results. `confirmed` needs the after `doctor` to be `ok`. An installer refusal is recorded `absent` with its reason and fails without retry.
5. The executor is idempotent because the installer converges. Its `status` returns confirmed when the target's `doctor` is `ok` and the row is unknown, otherwise unknown.
6. The receipt event wakes the Chief, which resumes the Worker with an ordinary `send`.

### Request-scoped permission

Not implemented. The Chief has no approve action (S3). A Worker that waits on a native permission request is `blocked`, and the Chief asks the person. Adding it needs a native or herdr-tools interface that exposes a request id, the exact command and arguments, the session and Worker identity, and a receipt for the decision. That needs its own state machine and TLA+ with the herdr-tools owner. It is recorded as a gap, not claimed.

### Changed files

Merge 9782617. `store.py` (grant table, grant and revoke, `environment` authority, grant recheck in `begin_action`), `cli.py` (two human commands), `superagent_bridge.py` (`brief.environment`, ops `repair`, `repair_status`), `chief.ts` and `chief.md` (`repair`), tests, this record.

### Failure and recovery

- Crash during install: the row is unknown. `status` reads `doctor`. A converged target confirms. Otherwise it stays unknown, and the idempotent executor runs the installer again after the requeue.
- Grant revoked or version changed before `begin_action`: no install runs and the Effect fails. Revocation after `begin_action` cannot recall an install in flight, the same boundary as a send.

### Required checks

Store tests: a repair without the authority, without a grant, with a revoked grant, for another target, and after a version change make no call; a granted repair confirms only with a healthy after `doctor`. One real run on an isolated Profile and an isolated `--home`/`--claude-dir` that holds a managed hook of an older version: the Chief repairs it within the grant, `doctor` turns `ok`, and the Worker is resumed. A second isolated target without a grant stays unrepaired.

### Self-review

- No second installer, guard or doctor. The bridge calls the component's CLI.
- The grant table is new persistent state with two states, active and revoked. The race is revoke against `begin_action`, which are serialized SQLite transactions. A counterexample test covers it. No TLA+ change.
- `CREATE TABLE IF NOT EXISTS` without a schema version bump, if the Store's open path allows it, so a Profile stays readable by the current release. Checked during implementation.

### Result

- A person grants with `ct grant-environment`, which records the component version that `doctor` reports, and revokes with `ct revoke-environment`. `environment` is a person-only Todo authority. `--delegated-allow` and the group commands do not offer it. `begin_action` rechecks the grant, its target and operation, and the version. The same check in `prepare_action` was redundant, so it was dropped. A mutation without the `begin_action` check fails the out-of-grant test.
- The bridge ops are `repair` and `repair_status`. A refused install leaves `doctor` unchanged, so the bridge records it `absent` and fails without retry. An install that changed something but did not reach `ok` stays unknown.
- Bridge tests 22/22 on a real Store and the merged component with a temporary home. A granted repair fixes managed drift and its `repair_status` confirms. No install runs for a revoked grant, a version other than the granted one, a Todo without the authority, or an unsupported operation. An unmanaged hook is refused unchanged and its status is absent. A revoke that wins the race stops the requeued repair.
- Real acceptance `docs/superagent-evidence/s3b-acceptance.sh`, log `s3b-20261213.log`, real Codex Chief, two isolated targets with a drifted managed hook, one granted and one revoked. Attempt 1 passed 7 of 9 checks:
  - The Chief chose `repair` for the granted target, the Effect confirmed, and `doctor` turned `ok`. The receipt holds `before.ok` 0 and `after.ok` 1.
  - The Chief then resumed the Worker with a `send` created after the repair confirmed.
  - The revoked target stayed unrepaired and no repair ran for it.
  - No Todo completed without a person and no Run failed. One Ask Effect failed with "Todo changed or not eligible for a new decision", because an earlier `update` had raised the revision. The next Run asked again at the new revision.
- The two failed checks were "stop ends the host" and "disposable terminals removed". Both have one cause in the script. `ct stop` lets the in-flight Codex Run finish. That Run completed at 16:56:48.624 and `driver.log` records the stop at 16:56:48.626. The script checked at 16:56:44, after a fixed 12-second sleep, and `hc rm` of the still-running driver terminal failed. The finished terminal was removed afterwards. The script now waits until the host and driver exit. The product checks passed and the cleanup cause is outside the product, so the case was not rerun.
- Request-scoped permission is not implemented. It remains the gap described above, which needs a native or herdr-tools interface with request id evidence, a state machine and TLA+ agreed with the herdr-tools owner.
