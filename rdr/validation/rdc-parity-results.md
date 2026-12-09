# RDC parity — validation results

Worker-owned evidence for the tasks in [`rdc-parity-plan.md`](rdc-parity-plan.md). The controller owns the plan and Taskbook status; this file only records what was run, on which artifact, and what it showed. Environment: Linux x86_64 container, Python 3.10.12. Tests run from `rdr/` with `PYTHONPATH=src`; the global venv carries an older `rdr` install, so without it imports resolve to the wrong package.

## T1 — Runtime parity

Reproduce: `cd rdr && PYTHONPATH=src python3 -m pytest -q` and `bash build.sh`.

| Obligation | Evidence | Result |
|---|---|---|
| Baseline before changes | `pytest -q` on 755226b | 82 passed |
| A1 old exec disconnect kills child | `test_old_exec_disconnect_still_kills_child` (transport abort, `/proc` group scan, zombies excluded) | pass |
| A1 old PTY attach/replay/shared attachment/resize/signal, revoke, transfer | the existing 82 tests, unchanged | pass |
| A1 wheel build + install smoke | `bash build.sh`: suite against the installed wheel, entry points, managed start/status/stop, token-less status | pass |
| A2 async compiler-like stdout+stderr, disconnect, fresh client list/get/read, exit | `test_fresh_client_reads_final_output_after_disconnect` (stdout exact; stderr suffix-exact because `bash -lc` profiles may print notices) | pass |
| A2 ACK loss, same id twice = one side effect, mismatch = conflict | `test_start_ack_loss_is_recovered_by_id_without_second_side_effect` (raw socket drops the ACK; marker file has one line) | pass |
| A2 restart not falsely recovered | `test_restart_reports_new_epoch_and_not_found` (`not_found`, `epoch_mismatch`, old group gone) | pass |
| A2 stale epoch cannot write/cancel a reused id | `test_stale_epoch_cannot_write_or_cancel_a_reused_id` | pass |
| A3 python REPL + gdb on one PTY, two cursors, partial disconnect, reattach | `test_python_pty_independent_readers_and_reattach`, `test_gdb_pty_survives_reconnect` | pass |
| A3 slow reader cannot block producer | `test_stalled_attachment_does_not_block_terminal` (8 MB flood, stalled raw attachment; terminal exits, history ≤ 256 KiB, stalled client later sees `truncated` then exit) | pass |
| A3 no leaks on cancel/revoke/shutdown | `test_cancel_kills_whole_process_group`, `test_cancel_kills_members_that_ignore_sigterm_after_leader_exits`, `test_revoke_ends_processes_and_terminals`, `test_shutdown_ends_processes` | pass |
| A4 bounded memory, caps, TTL, active limit | `test_history_and_record_limits_are_enforced`, `OutputHistoryTest` | pass |
| A4 exact bytes, exit after drain, independent re-read, invalid cursors | `test_cursor_reads_are_exact_and_validated` | pass |
| Mixed versions | `test_old_client_frames_work_on_new_server`, `test_new_client_reports_unsupported_on_old_server` | pass |
| Cross-process CLI (independent `rdr` processes, temporary local server) | run by the controller: start/list/read/get/re-read, stdout exact, stderr byte-identical, exit code 4; the same flow also run against RDC | pass (controller) |
| Limits configurable by flag/env, explicit budget | `test_limit_flags_and_env`; `rdr-server --help` "output memory limits"; startup line prints the worst case (224 MiB by default) | pass |
| `RDRClient.close()` with pending exec | `test_close_fails_pending_exec_instead_of_hanging` | pass |

### Defect fixed during closure (controller P0)

`terminate_process_group` polled the leader with `kill(pid, 0)`. When the leader exited on SIGTERM, it returned early, so group members that ignore SIGTERM survived a `cancelled` record. It now polls the group with `killpg(pgid, 0)` and escalates TERM → KILL, then waits a bounded time for ESRCH. Linux and BSD/macOS do not reuse a number while it still names a live process group, and signalling stops at the first ESRCH. The regression test fails when the old function is swapped back in at runtime; the one child that run leaked was killed afterwards.

### Known T1 limits

- A record whose leader exited normally while a detached group member still holds the pipes stays `running` until cancelled. `cancel` on a finished record never signals, to avoid stale-PID signalling.
- Idempotent start holds only while the record is retained (count/TTL).
- Old live attachments that fall more than one history behind get a gap, marked `truncated`; old clients ignore the marker.
