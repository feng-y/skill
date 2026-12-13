# Herdr Tools

Agent-facing shared infrastructure for RDR and Hoopoe. Python 3.10+, no Flockbook runtime, no service, no LLM. Install on each Agent host under the same OS account and HC session:

    python3 -m pip install ./herdr-tools
    herdr-tools doctor
    herdr-tools list
    herdr-tools inspect t123 --limit 80
    herdr-tools inspect t123 --cursor '<cursor JSON>'
    herdr-tools send t123 --binding '<native.binding>' --message '...'

JSON protocol v1: {protocol, ok, result | error}. Readiness, native identity and work completion are separate. Inspect returns a bounded event window, cursor, reset/history_truncated/more and observational facts. Unresolved/ambiguous sessions remain visible without guessed history. Pi uses the live reference when available; an ambiguous branch is not guessed. Session/log changes invalidate cursors. Tool-result success is not independent verification. No model summaries, no approval automation, no arbitrary path access. Sending requires an explicit binding, idle status and HC idle guard; native delivery is unconfirmed until read back. HC does not provide atomic compare-and-send on native session identity. Do not blind-retry unconfirmed sends.

Remote addresses use HC exec on the owning host and require the same installed helper there. RDR should scope to the selected device; Hoopoe's global read-only viewer can include HC-connected hosts.

Reference: minchenlee/flockbook (MIT), protocol and resolver/glance/cards design; this implementation is independent and uses no copied Rust code. Existing Chief Time final-reply correlation, durable claims and logical member ownership remain authoritative and are not replaced with UI-oriented event observations.

## Acceptance

- Contract/fixtures: Claude Code, Codex, Pi, partial lines, cursor/branch reset, ambiguous identity, guarded send.
- RDR: no new transport protocol; installed helper via existing device exec; structured failure and device scope.
- Hoopoe: global authenticated GET-only viewer, including unadopted Agents; no dispatch, approvals, DB writes, or inferred task completion.
- iscc real environment: install in isolated environment on lemon_32t, exercise live HC and all three native runtimes with disposable sessions; compare observed events against native logs; test rebind/switch and remote errors, guarded sends only to disposable targets; verify viewer via real browser and RDR tool contract. Fix discrepancies on same GitHub branch. Do not merge or deploy before review. Record commit, runtime versions, evidence and explicit gaps (no private logs in public GitHub).
