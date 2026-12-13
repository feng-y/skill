# Herdr Tools — Flockbook capability alignment

Baseline: Flockbook 45924fcc3d69c6d6da21039e3be09717f2fb75d3 ([protocol](https://github.com/minchenlee/flockbook/blob/45924fcc3d69c6d6da21039e3be09717f2fb75d3/herdr-app/docs/protocol.md)). Current shared library is the single TypeScript source; Hoopoe imports it, RDR uses its CLI. All capabilities below are in the product alignment scope. Ownership is separated to avoid copying other components. Do not treat similar names or a mock test as native-runtime parity.

## Delivery plan and acceptance

| Work | Capability | Owner | Acceptance |
|---|---|---|---|
| P0 | Card / pending / Answer / Approve / deny | herdr-tools | Real request ID or verified active screen bound to terminal, runtime process, session and request. Claude screen-only questions, Codex native tool calls, permission prompts, single and multi-question, multi-select, Other/free text, precise one-time approval/deny where supported by each Runtime. Read-only discovery sends no keys. Fresh request/identity and focus checked before every key, no automatic broad grants; concurrent calls claim once, lost reply never blind-retried, partial steps exposed, native result readback distinguishes confirmed/unconfirmed. |
| P0 | Send / receipt / native queue | herdr-tools | Ready/done semantics grounded in HC; reject nonempty draft or unknown target, explicit request-scoped submission, native queued vs delivered status and safe readback, no duplicate delivery. Queue read/withdraw only where runtime can prove exact content and focus. Attachments use existing authorized RDR transfer. |
| P1 | Feed + older/newer + search | herdr-tools | Bounded forward/backward native pages with opaque cursor bound to session, file and branch. Search returns source event/offset, exact result boundaries, no guessed session. |
| P1 | Glance + Resources | herdr-tools | Turn-scoped deterministic facts, tool/result correlation, last failure and test evidence, typed PR/MR/docs/artifacts/commands with source references. No work-completion verdict. |
| P1 | Session resolver + runtime status | herdr-tools | PID/start/core and current native log identity, session switches/restart/closed-log, multi-host and Linux/macOS; model/effort/context/cost only when actually available. Cache only with invalidation and measured benefit. |
| P1 | Commands / skills discovery | herdr-tools | Read native configured paths, built-in vs dynamic/unknown capability and origin; no duplicate Skill installation. Detect commands opening a picker, don't dispatch as ordinary text. |
| P1 | Attachments / picture / open-check | herdr-tools + RDR | Typed artifact/file refs and media availability; use RDR's existing authorized file transport, no unrestricted arbitrary path expansion. Verify actual native attachment handling. |
| P1 | Runtime coverage | herdr-tools | Claude Code, Codex, Pi first; assess and implement native adapters for Flockbook's Grok Build, Cursor, oh-my-pi, Antigravity CLI on available environments, explicitly report unsupported native actions and missing fixtures. |
| P2 | Summary / model selection / usage | Hoopoe using its existing Runtime/SuperAgent | Optional model synthesis from bounded facts, native model discovery, usage accounting; no parallel model execution framework inside herdr-tools. |
| P2 | Helper version/install/remove/update | coordinated release + RDR | Same Git-built npm artifact for Library/CLI, check exact protocol/version/provenance on owner host, scoped install/remove/update with existing deployment. |
| P2 | Read-only Viewer, Overview, Needs you, Since you left, resources, mobile, notifications | Hoopoe | Existing UI and notification/remote-access infrastructure, real pending/history/resource evidence, no duplicate Flockbook UI/server. User interactions in the authorized task/decision surface; global native Viewer remains read-only. |

## Execution state

- First implementation: shared interaction contract, guarded exact-request input and cross-process claim; initial Claude one-time Bash approval, Claude single-question single-choice and Codex single-question single-choice adapters. This is **not full P0 acceptance**. Other native variants are explicit unsupported until live fixtures and adapters exist.
- iscc verifies current HC/Claude/Codex/Pi screen and log fixtures, expands actual request adapters and proves native readback including permission requests, multiple/Other answers, races, request changes, ambiguous screens, no-input-on-error and concurrent retries. Never exercise approvals on an existing user Agent; use disposable fixtures. Keep sanitized evidence, no private transcript or credentials.
- Remaining capability rows are not excluded. Implement in dependency order; progress updates cite actual commits/test evidence. User authorized broad capability alignment, not automatic approval of every native action. No production install or deployment from this plan.
