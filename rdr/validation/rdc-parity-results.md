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

## T2 — Tool parity (optional MCP adapter)

Reproduce: `pip install mcp>=1.26,<2` into any venv, then `cd rdr && PYTHONPATH=src python -m pytest -q tests/test_mcp.py`; `bash build.sh` runs the same test against `wheel[mcp]`.

| Obligation | Evidence | Result |
|---|---|---|
| A5 fresh MCP client, real stdio transport | `tests/test_mcp.py`: the official SDK `stdio_client` spawns `python -m rdr.mcp_adapter` as a subprocess against a real local runtime | pass |
| A5 file write/append/read/edit/refused edit/info/move/list | `test_fresh_client_edits_searches_and_resumes_process` (refused edit leaves the file byte-identical) | pass |
| A5 file search, paged | same test: `start_search` content search runs as a runtime process; pages via `get_more_search_results` until `finished` | pass |
| A5 start/read/cancel process, resume work | same test: `force_terminate` → `cancelled`; a second adapter process + MCP session reads `mcp-build` to EOF and sees `exited`/3 | pass |
| A5 inspect devices, offline vs online | `test_interactive_stdin_and_error_categories`: `list_devices` online/ready, unreachable device reported offline | pass |
| A5 interactive stdin | same test: `interact_with_process` against `cat` echoes, then `close_process_stdin` | pass |
| Error categories distinguish offline/not_found/exit | `[offline]`, `[not_found]` (unknown id and unknown device), `[exit]` (refused edit) asserted | pass |
| Usage/recent calls without content | same test asserts per-tool counts and that recent entries have `elapsed_ms` and no content | pass |
| A5 old client/new server, new client/old server | T1 mixed-version tests, unchanged | pass |
| A5 one wheel, MCP dependency separate | `build.sh`: core venv suite 104 passed + 2 skipped (no mcp), `rdr-mcp` without the extra exits with the install hint; `wheel[mcp]` venv runs `tests/test_mcp.py` 2 passed; the wheel check asserts `fs_helper`, `mcp_tools`, `mcp_adapter` are packaged | pass |

Notes:
- The MCP test spawns the adapter with `PYTHONPATH=src`, so in the `wheel[mcp]` venv the adapter code comes from the source tree and its dependencies from the wheel install. The core venv checks the installed `rdr-mcp` entry point.
- SDK pinned `mcp>=1.26,<2`: 2.x renames FastMCP APIs.
- No document (PDF/Office) conversion; the README states the boundary.
