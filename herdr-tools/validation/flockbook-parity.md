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

- Implementation: shared interaction contract, guarded exact-request input, cross-process claim, and multi-step gated input. Live-verified adapters cover Claude single/multi-question, multi-select without Other, Other free text, review/submit, and one-time Bash/Write/Edit permission prompts; Codex Plan-mode `request_user_input` single/multi-question and notes free text. **P0 is not complete**: cross-machine interaction, more permission/tool layouts, Claude multi-select with Other, Codex multi-select and pick+notes, `request_user_input_async`, Pi native prompts, and exact answer-content verification inside the receipt remain open.
- iscc verifies current HC/Claude/Codex/Pi screen and log fixtures, expands actual request adapters and proves native readback including permission requests, multiple/Other answers, races, request changes, ambiguous screens, no-input-on-error and concurrent retries. Never exercise approvals on an existing user Agent; use disposable fixtures. Keep sanitized evidence, no private transcript or credentials.
- Remaining capability rows are not excluded. Implement in dependency order; progress updates cite actual commits/test evidence. User authorized broad capability alignment, not automatic approval of every native action. No production install or deployment from this plan.

## P0 real-environment verification

Date: 2026-12-13. Disposable sessions only; no existing user Agent was read for approval or sent any key. Native transcripts and credentials are not reproduced here.

Environment: HC 0.1.23 (core `c922a0f77865`), Claude Code 2.1.341 (`--permission-mode manual`), Codex CLI 0.173.0 (Plan mode), Pi 1.7.0 (no packages installed).

### HC primitives

- `hc keys <terminal> <keys...>` delivers named keys (`enter`, `esc`, `tab`, `down`, `space`) and single characters; `space` is the key name for a space. A digit is a normal key, not a command.
- `hc read --json --lines 0` returns the visible screen only (`complete: true`); history is excluded, so the current picker is never taken from scrollback.
- Blocked episodes report `status.kind` (`question`, `permission`, `auth`) with a stable `turn` and `status_ms` for the episode. `status_ms` did not change while moving between questions.
- The existing strict screen check (terminal, core, session binding, turn, status_ms, visible screen) was re-run before every key.

### Live findings and fixes

The first implementation matched invented fixture layouts, not the real TUI. It failed on every real Claude picker and permission box. Fixed against live screens:

- Claude picker: header is `Ask · <header>` (single) or a tab bar `Ask  <h1>  <h2>  Submit`; options are numbered rows with optional `[ ]`/`[✔]`; the last numbered row is Other (`Type something else`, or the typed text); multi-select adds an unnumbered `Submit` row; the footer changes with mode (`enter to select`, `space to toggle`, `enter to submit · ctrl+g`, `enter to confirm`). The parser now requires exactly one focus mark and a footer consistent with the focus.
- Claude review screen: `<header>:  <answer>` lines plus `1. Submit answers`. It is the same request as the picker; waiting for it and pressing `1` submits multi-question and multi-select cards.
- Claude log binding: an outstanding `AskUserQuestion` tool call names the full question list and call id. The screen must match the displayed question's text, header, options and mode exactly. Screen-only reading remains available only when the log has no AskUserQuestion call; multi-question screen-only is unsupported.
- Claude permission box: real prompts are `Bash command` / `Create file` / `Edit file` with a description or target, two `╌` rules, a `Do you want to …?` line, 3–4 numbered options and a footer with extra hints. Option 1 is one-time allow; the last option is No; middle rows are `Yes, and …`. `1` approves once (verified: command ran / file created / edit applied), `esc` denies (verified: command did not run, edit not applied, native result `is_error: true`). The log tool call is bound when its command or target matches exactly.
- `tab` to amend changes option 1 to `Yes, and tell Claude what to do next` and drops `tab to amend` from the footer. The card is then `unsupported` and a previously captured request is rejected as `changed` with zero keys.
- Codex resolution: Codex 0.173 keeps its rollout closed and uses `state_5.sqlite`; the open-file route found nothing. Added a bounded fallback that accepts exactly one rollout whose `session_meta` cwd matches the terminal and whose start is after the terminal was created (`codex_rollout_start`). Two candidates stay unresolved.
- Codex picker: `Question k/n (m unanswered)`, exact rows, Codex's own `None of the above` row, exact key lines (notes closed or open). The outstanding `request_user_input` function call supplies question ids/options; the screen must match the current question exactly. Digits answer single-choice questions and the last answer submits all; `down`×n, `tab`, text, `enter` answers through the notes row.
- Multi-step input: each step carries the expected screen state (question index or review). Every step re-runs the full fresh check before its keys; committing keys (`tab`, `enter`) are never sent in the same step as text. A failure after some keys returns a partial receipt (`steps_sent` < `steps_total`, `stopped`) instead of retrying.

### End-to-end results

All actions used the same compiled library/CLI. `native_result` is read from the runtime's own tool result for the bound call id.

- Claude single choice: one step, answer `Blue`, native result present.
- Claude multi-select: three steps (digits, `tab`, `enter`), answer `Red, Green`, native result present.
- Claude two questions: three steps (two digits + review `1`), answers `Red` / `M`, native result present.
- Claude Other: three steps (Other digit, text, `enter`), answer `teal`, native result present.
- Claude permissions: allow-once for Bash (file created), Write (file created), Edit (file changed); deny for Bash (no file) and Edit (file unchanged). Receipts `confirmed` / `declined` matched the native result.
- Codex single choice, two questions, and notes free text: one, two, and four steps; native outputs `Blue`, `Red`/`M`, and `None of the above` + `user_note: teal`.
- Concurrent claim: two CLI processes answering one live permission. Exactly one key was sent; receipts were `hc_returned` and `already_claimed`; only the winner's effect was observed.
- Lost reply: a wrapper around `hc` forwarded `keys` but exited without the reply. The receipt was `submission: unconfirmed`, `stopped: unconfirmed`, `native_result: confirmed` (the key had landed); the claim stayed on disk and a retry did not send a second key.
- Stale/amended request: the card was captured, the prompt was put into amend mode, and the old request was rejected as `changed` before any key.

### Explicitly unsupported (no guessed keys)

Pi question/approval prompts (Pi 1.7.0 has no such tool and no installed extension; the bundle has no question/approval concept), Claude multi-select combined with Other, Codex multi-select, Codex choice plus notes, `request_user_input_async`, permission boxes whose top rule is off screen, unknown tool/header layouts, and free text outside printable ASCII. `card` returns `unsupported` and `answer`/`approve` throws `unsupported`; nothing is sent and the request is never re-sent as an ordinary message.

### Tests and remaining gaps

- `npm test` in `herdr-tools`: 21 passed (12 contract + 9 interaction), including all live fixtures above and the claim/stale/lost cases.
- RDR focused suite (`test_mcp.py`, `test_rdc_compat.py`): 20 passed, 1 skipped. The three new MCP tools keep their read-only/execute annotations.
- Remaining: cross-machine interaction (`hc machine ls` is empty on this host), native readback of the exact picked labels inside the receipt (currently presence/error of the result; labels are verified in the end-to-end checks), and the unsupported variants above. The implemented but not live-verified combinations are Claude multi-question where a question is multi-select, and Codex notes on a non-last question. The global Viewer remains read-only.

### CI note

On `97223ab` (docs-only) the rdr platform matrix failed one macOS 3.10 job at `tests/test_account.py::test_unauthenticated_request_still_logs_rpc_method` (`StopIteration`: the `initialize` event was not yet in `gateway.log` when the test read it). The same matrix passed on the parent commit, and the test reads the log immediately after the response while the gateway writes it asynchronously, so this is a timing flake in the rdr account suite, not a herdr-tools regression. The other three platform jobs and both Herdr Tools jobs passed.
