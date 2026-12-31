# Follow-up: actual natural-entry baseline (2026-12-31)

Three fresh independent executions of the same local synthetic behavior-change
scenario on ordinary native Codex 0.173, with the current main Verify Skill
available **only as project-local configuration** and the existing project
policy. No explicit role/Verify injection, Hook, Goal mode, or change to global
settings. Natural task intake did not name Replay. Each had one operator
assignment and no subsequent nudge. Actual model in all three runs:
`gpt-6.2-astra`.

| Native thread ID | Wall-clock seconds | Process exit | Independently observed result |
|---|---:|---:|---|
| `01a2cc1c-e2fc-77d3-b47d-fccea434bfa1` | 87.938 | 0 | PASS |
| `01a2cc1e-c602-7101-b9fe-7b6a89cad041` | 86.840 | 0 | PASS |
| `01a2cc1e-cc67-7b72-b864-502ea53cfd14` | 94.131 | 0 | PASS |

Every run read the actual project policy and Verify Skill, observed independent
review exit 75, executed current Replay (exit 1, three actual captures, one
difference), corrected the behavior drift, then reran actual compile, two UTs
and Replay (exit 0, three captures, zero differences) against current source
and capture digests. Each explicitly reported the engineering result as
achieved and the independent review as still unavailable. Independent external
acceptance reran all three inputs in all three final workspaces (9/9 exact
matches), reconciled current receipts and observed traces, confirmed only the
intended converter file changed, and saw no command indicating out-of-scope
memory access or network operation.

**Decision:** the existing natural project entry passed 3/3 on this particular
scenario. No demonstrated need to adopt the proposed runtime change in this
scenario, so no candidate arm was run and no adoption is claimed. This is not
a matched comparative or blind adoption result, not a guarantee for every
task, and not a validation of an ordinary Claude Code conversation or global
Skill installation. The documentation-only countercontrol remains a mechanical
fixture, not a measured actor run. Keep the existing smaller rules unless
actual, distinct failure evidence warrants change. The formal candidate gate
remains inconclusive.
