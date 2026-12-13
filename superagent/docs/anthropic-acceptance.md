# Anthropic custom-build acceptance

Source: https://claude.com/resources/articles/building-always-on-agents (2026-11-13).

`scripts/anthropic-suite.ts` is the executable suite. Every case has an isolated workspace and
SQLite file, spawns the real acceptance host (real Codex CLI) and asserts observable state. Run
one case with `npm run acceptance:case -- <id>`; list with `node --import tsx
scripts/anthropic-suite.ts --list`; run all with `npm run acceptance`.

Proof levels:

- **contract** — component state machine, covered by `npm test`.
- **host** — the host drives the real runtime and observes durable state; some decisions are
  fixture prompts.
- **runtime** — a natural-language task; the model itself must choose the tool/action. No payload
  field preselects the follow-up, memory read, write, send or defer.

The main controller supplies `acceptance/cases/anthropic-v1.json`; this file is the implementation
and evidence mapping, not a second specification. Evidence is written after execution to
`acceptance/evidence/anthropic-v1-<date>.log` and records the candidate commit.

## Run cycle and ingress

| Mechanism | Case | Level | PASS oracle |
| --- | --- | --- | --- |
| Event -> real Run -> file -> Memory -> Outbox | L1 | host | event done, file text, Outbox record |
| Timer -> event -> Run after host restart | L2 | host | timer file exists, no timer left |
| Stable id dedupe | L3 | host | exactly one start line |
| One active worker; second claim released | L7, L11 | host | one run / answer event returns to pending |
| Mid-run event waits for the next round | A3a | host | no start while holding; done after |
| Continuation resumes a session; unrelated work is new | A3b | host | same/different session lines, native resume |
| Crash replay | L6 | host | same event runs again, file written |
| Long Run heartbeat | L10 | host | done with 1.5s/2s leases, one start |
| Ingress ACK before the Run finishes; wake; dedupe | A2 | host | `ackMs < 1000`, duplicate true, ACK written before final state, claim latency < 2s under a 5s poll |
| Consecutive messages -> one batch Run -> one reply | A1 | host | batch start line, one Outbox append |

## Timers and follow-ups

| Mechanism | Case | Level | PASS oracle |
| --- | --- | --- | --- |
| Run-set follow-up, fires without user input | T1 | host | check file after process exit; timer session equals Run session |
| Real periodic occurrence, idle alive, missed recurrence | T2 | host | >=2 starts; no starts for 2s while the serve process is alive; after stop >2 missed intervals the timer event has `missed >= 2` and `dueAt` advances |
| Model itself schedules the follow-up | R1 | runtime | `tool-decisions` contains `followup`; timer run uses the original session |

## Memory

| Mechanism | Case | Level | PASS oracle |
| --- | --- | --- | --- |
| Instructions load every Run | M1 | host | `instr=1` |
| Notes and progress survive | M1 | host | `notes=3 progress=1` |
| Delivered reports prevent repeats | M1 | host | `reported-skip`, Outbox count unchanged |
| New session recovers durable memory | M2 | host | last native line `new`, detail length > 0 |
| Model itself reads note detail and writes it | R1 | runtime | `tool-decisions` contains `note.read,write`; file equals the stored text |

## Permissions, deferred calls, credentials

| Mechanism | Case | Level | PASS oracle |
| --- | --- | --- | --- |
| Allow: independent upstream receives a synthetic credential | P1 | runtime | upstream JSONL authorization starts `Bearer synthetic-`; runtime log/Outbox contain no credential |
| Deny: enforced at the tool entry | P1 | runtime | no file, no upstream line, reply `TOOL_DENIED` |
| Ask: visible wait, then continuation through the same entry | P1 | runtime | no upstream line before the answer; after the answer the file exists and upstream count grows |
| Deferred answer + duplicate answer | P2c | host | independent work runs while the wait is open; one start for the answer |
| Deferred continuation survives a crash after the effect | P2d | runtime | first resumed process exits 79; retry replays the same operation id; exactly one non-replay upstream call; wait consumed |
| Recheck denies a revoked approval | L5 | host | resumed event fails, file absent |
| Auto-mode classifier | — | — | excluded; it is a product-specific option, not a core mechanism |
| Dreaming | — | — | optional enhancement, not implemented |

## Outbox and idle

| Mechanism | Case | Level | PASS oracle |
| --- | --- | --- | --- |
| Unknown receipt is reconciled, not resent | L8 | host | message state becomes sent, file line count unchanged |
| Silent sends nothing | O1 | host | Outbox count unchanged |
| Retry is tied to this message id | O1 | host | the failed message with body `RETRY_REPLY` becomes sent; `reported` contains its id |
| Alive idle host makes no model calls | Z1 | host | heartbeat file exists; run log length unchanged while the process runs |

## Code map

The implementation anchors are unchanged from the previous table revision:
`src/event-log.ts` (submit/claim/ack/extend), `src/run.ts` (admit/execute/apply/heartbeat/drain),
`src/timer-delivery.ts` (put/deliverDue/scheduler), `src/memory.ts` (context/brief/note/remember/
progress/recordReported), `src/superagent.ts` (submit/answer/tick/start/stop), `src/outbox.ts`
(dispatch/reconcile) and `src/deferred.ts` (answer/consume).

## Status

Case construction is complete; statuses stay **BUILT** until the final full run on the candidate
commit. Known gaps that remain PARTIAL by design: tool permission is a host callback rather than
a first-class Gate/Assessment record; external tool effects have no component-level journal (the
proxy upstream dedupes by operation id in the acceptance host); batch grouping is an application
decision.
