# Real five-outcome supervision loop (2026-12-12)

这是已提交的脱敏、可复跑记录；本目录随 PR 分支提交，不依赖本地未跟踪的 `.scratch`。终端地址、HC core、
Session id 均为隔离实例的临时标识，不含凭据、令牌或生产数据。原始完整 JSON 仍保留在
`.scratch/hoopoe-retirement-p0/closed-loop-real-20261212/`，本目录只保留复核所需的结论与复跑脚本。

Isolated environment:

- Profile `real4` under `/tmp/chief-closedloop-FeXdBI/real4`.
- Native Chief: Codex terminal `t10`, launched with `codex --no-daemon`. `--no-daemon` is required because without it Codex tool shells do not inherit `HC_TERMINAL_ID`, so every `claim`/`settle`/`send` is refused with "run from the bound Chief terminal". This was the first concrete runtime blocker found.
- Driver: `python -m chief_time --root .../real4 driver --interval 3`, run from a throwaway venv whose `.pth` points at `skills/chief-time/src`.
- Workers: real Codex terminals `t11`-`t15`, launched with `codex --no-daemon`. The hook-review dialog was answered with option 3, "Continue without trusting (hooks won't run)". No hook was approved or modified.
- No production Profile, permission, or deployment was changed.

Raw evidence: `real-scenarios-20261212.json`, `terminals-20261212.json`, `settle-tests-20261212.txt`.

## Outcomes

### 1. 未完成 -> real follow-up dispatch -> completed

Todo `inc`. First real action `029fdc79ede4d4765a06115d8cd68c2c6d963025` receipt `{"started": true, "status": "idle"}`.
Worker `t12` wrote only `A` and its native reply `INCOMPLETE_B_PENDING` was captured in the same transcript.
The Chief read the file, recorded the incomplete delivery, and dispatched a separate real action
`853edc85df338b6a474c82bb6d755da29ee07ae0` (receipt `started: true`) to the same Worker.
Worker then wrote `B` and replied `DONE`. The Chief independently read `A\nB\n` and completed Todo `inc` with evidence.
Todo state moved `pending -> completed` (revision 2).

### 2. 完成待验收 -> reviewing, no premature completion

Todo `review`. Real action `44dfb39ca6940e46fb842f01d7a4716de812ee36` (receipt `started: true`).
Worker `t13` wrote `READY` and replied `WORK_READY`; both the file and the native reply are recorded.
The acceptance additionally required the external marker `scenario-review-2.approved`, which did not exist.
The Chief did not complete the Todo. It recorded evidence, set Todo `reviewing` (revision 2), and scheduled a real timer
`review-external-approval`. No retirement was attempted while acceptance was pending.

### 3. 验收失败 -> real repair -> completed

Todo `fail`. First trial action `5dda5a7ec8d5ace9c134662ef269f34949308780` wrote `WRONG`; Worker replied `TRIAL1_WRONG`.
The Chief independently read `WRONG`, recorded the failed acceptance on the Todo, and set status `active`.
It then dispatched a specific repair `a63ba6c85956aa91df6bc721ec98c5b32e13fb84` to the same Worker (receipt `started: true`).
Worker replaced the file with `PASS` and replied `FIXED`. The Chief verified the file and completed Todo `fail` (revision 3).

### 4. 真实阻塞 -> real Ask, no new Worker instruction

Todo `blocker`. The required user-owned credential `/root/.config/chief-blocker-4/credential.txt` was absent.
The Chief's presence-check action `def9eb2e75f76465ec0c5540c71e1d227d58e3f0` is confirmed.
Worker `t15` replied `BLOCKED_MISSING_CREDENTIAL`.
The Chief did not send another instruction. It opened a real Ask `37a34449f1db44deb9983ead3adde7bd`,
set Todo `blocker` to `blocked` (revision 2), and wrote the decision to the outbox.

### 5. 验收完成 -> completed, retirement skipped by runtime gate

Todo `review` resumed after the operator (acting as the external approval source) created
`scenario-review-2.approved` and the recorded recheck timer fired.
The Chief re-read the file and the marker, then completed Todo `review` (revision 3) with three evidence entries.
Retirement was not created in that five-scenario run because the binding had no verified native Session. After the Codex
proof below was implemented, two fresh Codex Workers were retired successfully. `t13` remains live and idle in that
earlier run; no fake exit receipt was produced.

## Codex retirement proof (real, two runs)

The old gate required `alma.session`, which Codex does not publish. The new proof uses only recorded native evidence:

1. The accepted `group_native` reply has a `chief-msg:<confirmed send>` relation and a transcript Session id.
2. `workers.native_session` was set from that same correlated capture and must equal `codex:id:<session>`.
3. `native_reader.current` lists Codex transcripts for the Worker's worktree that were created at or after the
   terminal's launch (`created_ms`). Exactly one must exist, and it must be the accepted Session. A new or concurrent
   Codex session in the same directory makes the proof ambiguous and the exit is refused.
4. The accepted reply must still be present and no later input/reply/boundary may follow it in that transcript.
5. The terminal identity, HC core, pid, created_ms, membership labels, and empty Codex input are rechecked before
   `/quit`. The HC `finished` record with `exit_code: 0` is the receipt; the Worker is archived.

Real results:

- `retire-real-result.json`: t17, send `a8f665dd…` receipt `started: true`, native
  `RETIRE_DONE`, Session `01a26d5b-95c8-78f3-80f9-7ffec05bbf6f`, retire receipt `exit_code: 0`,
  `state: finished`, worker archived with `reason: normal exit`.
- `retire-real-result-6.json`: t18, send `8db5b45f…` receipt `started: true`, native
  `RETIRE_DONE`, Session `01a26d5f-149c-7773-a368-18c97af43773`, retire receipt `exit_code: 0`,
  `state: finished`, worker archived.

Reproduction scripts: `retire_codex_real.py`, `retire_codex_real_second.py`. Both use a real Codex terminal,
real `hc send`, real native transcript capture, `change_todo(..., delivery=reply_id)`, and
`retirement.advance`. Unit regression: `test_codex_without_alma_session_uses_the_captured_transcript` and
`test_codex_current_transcript_must_match_the_accepted_session`. When the current transcript is absent or ambiguous,
the retire action stays prepared and no `/quit` is sent.


## Settlement guard review

`Store.settle` refuses a settlement when a wake carries `worker.done`/`worker.finished` for a still-open Todo and the
wake has no real disposition. Each turn end is checked per Worker address from the event payload, not per Todo alone.
A disposition must be one of:

- a confirmed `send` from this exact wake whose target address is the Worker that turned the turn end;
- a confirmed `accept` action from this wake;
- for `worker.finished`, a confirmed `launch` from this wake;
- a Todo that is no longer ready (Ask/decision, dependency, completed, cancelled);
- `reviewing` with a timer created after this wake, which is the recorded acceptance wait;
- `blocked` with an explicit recovery condition (`next_action` other than the default) or an Ask decision.

A bare `blocked` status, a new timer on a pending/active Todo, a send to a different Worker on the same Todo, an
unrelated confirmed action, an old timer, and a prepared/unknown action all fail the check. An unresolved action on
the Todo raises before the disposition check.

This closes the `81dd222` gaps: the previous guard accepted any confirmed action on the Todo and any post-wake timer,
so blocked-by-status, an unrelated action, or a new fallback timer could hide executable work; and it was Todo-scoped,
so a send to Worker A could dispose of Worker B's turn end.

Tests added in `skills/chief-time/tests/test_state.py`:

- `test_settle_refuses_a_summary_only_turn_end`
- `test_an_old_timer_does_not_mask_a_new_turn_end`
- `test_a_prepared_action_does_not_count_as_a_disposition`
- `test_a_confirmed_action_from_an_earlier_wake_is_not_this_turn_end_disposition`
- `test_a_new_timer_alone_does_not_dispose_a_pending_turn_end`
- `test_a_blocked_status_needs_a_recovery_condition`
- `test_a_send_to_another_worker_does_not_dispose_this_turn_end`
- `test_an_unrelated_confirmed_action_does_not_dispose_a_turn_end`

`tests/test_patrol.py` covers the blocked-with-external-wait disposition. 54 state/patrol/retirement tests pass;
the wider related set is 86 passed, 1 skipped.


## Remaining real blockers

1. A native Codex Chief must be launched with `codex --no-daemon`; otherwise `HC_TERMINAL_ID` is absent from its tool shells and all automatic CLI calls are refused. This is a launch requirement, not a code change.
2. Codex retirement now works for fresh sessions with one transcript created at or after the terminal launch. It is still refused when the worktree has more than one Codex session created after that launch, or when no transcript Session was captured; in those cases the retire action stays prepared or is skipped.
3. The isolated Claude Chief terminal remained "Not logged in"; no Claude-native Chief or Worker retirement path was exercised here.
4. GitHub token still cannot create or comment on PRs (`Resource not accessible by personal access token`); branch push updates PR #213.
