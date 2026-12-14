# SuperAgent ownership migration for Hoopoe

Rule: [repository boundary](../../../AGENTS.md#superagent-shared-capability-boundary) (PR #244, 93232a0). A capability that another SuperAgent consumer could reuse without Hoopoe belongs to SuperAgent or its shared components and adapters. Hoopoe keeps its business facts: Todos, Workers and their binding to a Todo, the person's decisions and where they came from, its own policy and its Chief instructions. Baseline is the Always-on Agent Custom Build and `superagent/docs/anthropic-acceptance.md`. No new architecture.

## What exists today

Base: branch `feat/superagent-hoopoe-p1-20261213` at 9a11849 (local, pushed up to 4f093f7). Against origin/main 846f9fc this branch adds `superagent_bridge.py` (437 lines, new) and about 170 lines to `store.py`.

One native decision is tracked by two state machines. SuperAgent records a `hoopoe.permission` Effect (`pending`, `claimed`, `confirmed`, `failed`, `denied`, `unknown`). The bridge then writes Hoopoe's own `actions` row (`prepared`, `unknown`, `confirmed`, `absent`, `cancelled`) and checks Hoopoe's own `permission_grants`. Environment repair has the same shape with `environment_grants`. This is the duplicate the rule removes.

## Checklist

| Existing implementation | Target owner | Shared contract to reuse or extend | Code that exits | TLA+ and eval affected |
| --- | --- | --- | --- | --- |
| `permission_grants`, `grant_permission`, `revoke_permission`, `permission_scope` (`store.py`); `ct grant-permission`, `ct revoke-permission` | SuperAgent `DeferredRequests` / `DeferredCoordinator` | An `approval` wait whose `DeferredOperation` names the native request (Worker address, binding, request id, native call id, tool, command). `operationDigest` already binds the answer to that exact request, `consume` spends it once, `invalidate` closes it, `recheck` calls the host's `approve`. Gap: revoking one answered wait before consume (today `invalidate` works per workRef). | The table, the three methods, the two CLI commands, `brief.permissions` | Generic rules leave `ChiefPermission`. `KeyUnderGrant`, `OneKey` and `confirmOnChange` map to `Deferred` and `CompositionDeferred` (`EffectNeedsPermit`, `ConsumedDigestBound`, `DeniedOrInvalidatedNoEffect`). Add per-wait revoke there. `ChiefPermission` retires with the Python path. |
| `question_answers` and `decision='answer'` (Answer, commit 49d092a) | SuperAgent `DeferredRequests` input wait | Gap: `DeferredAsk` holds one single-choice option list. A native question card has several questions, multi-select and free text. Extend the input answer to a structured `answers` value validated against the ask, which any consumer asking structured questions can reuse. | `question_answers`, the `answers` column, `--answers` | `ChiefAnswer` rules move to a `Deferred` structured-answer case. `ChiefAnswer` retires with the Python path. |
| `actions` rows of kind `permission`; bridge `permission`, `permission_status`, `proven`, `decided_as_granted` | SuperAgent `EffectStore` / `EffectDispatcher`, and one shared native-interaction executor adapter | `EffectExecutor` already has `authorize` (recheck before the key), `execute`, `status`, and `unknown` that is never re-sent. The adapter calls `herdr-tools approve` or `answer` and maps the receipt. `native_outcome` `ran` or `rejected` matching the decision, or `native_answer_match: true`, confirms. A pre-key refusal fails without retry. Anything else throws and stays unknown. Herdr Tools stays the native operation and transport. | Bridge `permission`, `permission_status`, `herdr_respond` usage, kind `permission` in `actions`, `AUTHORITY` `permission` checks in `begin_action` | `NoFalseConfirm` and `AbsentMeansNoKey` move to an Effect plus native-receipt case next to `Effect.tla`. `formal/negative/EffectNoRecheck` already covers the missing recheck. Real check: S3c, Answer. |
| Standing rule (`ChiefPolicy.tla`; Python prototype kept outside the tree, patch sha256 fc6b6085…, never committed) | SuperAgent, next to `DeferredRequests` | Gap: a durable person-written rule with scope, source, version and revoke that approves one matching approval wait at a time by exact `DeferredOperation` fields. The `AgentDefinition.policy` and `approve` callbacks stay the host's hook. Memory never writes or matches a rule. | Nothing in the tree. The prototype is the behavioural spec only. | `ChiefPolicy` moves to `superagent/formal/component` and composes with `Deferred`. Its six controls stay. |
| `environment_grants`, `grant_environment`, `revoke_environment`, `environment_scope`; kind `environment` in `actions`; bridge `repair`, `repair_status`, `environment_snapshot` | `superagent/environment` (checks and installers, already shared) plus `DeferredRequests` for the grant | An `approval` wait whose operation names runtime, home, config dir, operation, component version and fingerprint. Executor reuses `agent_environment.py` `doctor` and `install`. Hoopoe picks which Todo and target the person authorized. | The table, the three methods, `ct grant-environment`, `ct revoke-environment`, the bridge ops, kind `environment` in `actions` | `ChiefEnvironment` and `ChiefRecovery` generic parts map to `Deferred` plus `Effect`. Real check: S3b case. |
| `hoopoe.ask` into Hoopoe `decisions` | SuperAgent `DeferredRequests` input waits (P04) | Existing `open`, `answer`, `consumeInput`, `invalidate`. The Web reads `deferredAskView`. | `decisions` writes from the SuperAgent engine. The CLI engine keeps its own until it retires. | anthropic-v1 P04 already covers the shared side. |
| `memory` table, `note`, `notes`, `note-show`, `forget-note`, `inspect_todo(include_learning=True)` (#242 on main, real Profile data) | SuperAgent `MemoryCore` / `MemoryStore` | `MemoryCore` already has human-protected entries, retraction, evidence and lineage. Hoopoe supplies placement (global, project, Todo) as the scope. The data stays the Profile's. | The notes code path, after a data-preserving migration of existing Profiles. Not in the first steps. | anthropic-v1 M01 to M05. No Hoopoe model. |
| `hoopoe.send` and the `chief-msg:<aid>` reply intake | Business message stays Hoopoe. The send-with-request-id receipt and settle-by-reply probe are a shared native-transport executor concern. | `EffectExecutor.status` | The `actions` path for sends, later | `ChiefRecovery`. Real check: S4. |

## Order

Each step moves one capability to its owner and deletes the old path in the same change. No step writes both stores.

1. Native Approve. Deferred approval wait, shared native-interaction executor, per-wait revoke. Hoopoe's Chief turns a pending native approval into a wait, the person answers it, and the Effect delivers it. `permission_grants` and actions kind `permission` exit.
2. Native Answer. Structured answers on input waits, same executor. `question_answers` and decision `answer` exit.
3. Standing rule in SuperAgent, composed with step 1.
4. Environment repair grants on Deferred, with the shared environment component as executor.
5. Ask on Deferred for the SuperAgent engine.
6. Memory on `MemoryCore`, with a Profile data migration.

The native runtime's own permission settings stay the final limit in every step. A Worker started with `danger-full-access` has no sandbox. Only the native runtime's prompt and Hoopoe's grant gate it.

## Status by evidence class

- Committed and pushed (up to 4f093f7): S3c revision 2, the S4 run 1 and run 2 scripts and logs.
- Committed, not pushed: 49d092a Answer on the Python path, 7e7f7f1 merge of #242, d7182a5 `ChiefAnswer` model split and TLC state limits, 9a11849 the brief's learning recall. These are compatibility code under this plan.
- Uncommitted: none in the tree. The standing-rule prototype lives in `.scratch` only.
- Formal: `ChiefAnswer` 8/8 plus the shared-definition check. `ChiefPermission` 16/16 at 45d73eb, unchanged. `ChiefPolicy` exhaustive at 9,750 states, model only.
- Real machine: S3c run 2 11/13 (Codex approvals that outlast the 30 s exec yield stay unknown until the component links `wait` results). S4 run 2 17/17, but the source tree changed during the run and no correction occurred. Answer, the standing rule and a frozen-candidate rerun have no real run yet.
