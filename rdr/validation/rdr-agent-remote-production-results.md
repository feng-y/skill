# Agent remote production alignment — 2026-12-14

Release source: 37f3e56686ca13714a82ee3dd7417c4b69613c81.
CI artifact run: 49191813750. The manifest and all four artifact digests were verified.
Herdr Tools SHA-256: 0bb72d5bfa3fab47572ab17780648a9a5407799fe36dd151e6d86d3b5d37f301.
RDR wheel SHA-256: 39b21cb2bbca66cc13e5858e0855056d73fc8bf622a5f17000db7847d3e0cb72.

## Observed production behavior

- Two Linux Agent hosts installed the same TypeScript package (protocol 1); doctor/list passed. Previous Python launcher retained for rollback.
- Account Gateway upgraded from c5658f9 to 37f3e56. First start failed with systemd 203/EXEC due to root-only candidate venv permissions. Automatic rollback succeeded. Group read/traverse permission was granted only to the new environment; import and CLI help passed under the service user. Second cutover succeeded with service active and unauthenticated HTTPS 401.
- All four persistent devices returned Ready. Device Runtime PIDs and epochs were unchanged. Actual start/read probes returned exit 0, EOF and the exact marker on 4/4 devices. Offline Mac excluded.
- Claude Code 2.1.329: real remote Answer confirmed/ran with exact Green answer; one-time Bash Approve confirmed/ran with independent marker verification. Stale approval rejected.
- Codex 0.173.0: real remote Plan-mode Answer confirmed/ran and exact Green answer matched. Remote Approve retest was blocked by the tool platform; previous local approval evidence is not a substitute.
- No existing user Agent received test input. Disposable Agents and test directories cleaned.

## Recovery and scope

- A running process survived the first Gateway restart and rollback. Recovery via the original execution ID and epoch returned the same PID, exit 0 and complete cursor output. Identical retained start returned reused=true, same PID; independent marker count 1. Final Gateway duplicate probe likewise returned reused=true.
- Device Runtime reports cap 16 finished records, TTL 3600s; a prior completed record later returned not_found after additional calls. not_found is not proof of non-execution.
- Actual network loss during native key delivery and production remote Codex Approve remain unverified. No HC cross-machine routing claim. Evidence used the existing RDR MCP process channel to both physical Agent hosts.
- No new RDR Agent interface, device Runtime restart or production Hoopoe migration.

## Follow-up

- Versioned account Gateway release script includes effective service-user preflight, unit backup, atomic version switch, automatic rollback and explicit rollback; staging also checks service identity.
- New preflight was run against the already installed production release: service-user import and CLI entry point succeeded, and Gateway PID was unchanged. This did not exercise a second live switch.
- Herdr Tools interaction regression: 18/18 passed. New injected transport-loss case records the native Answer before losing its receipt; the result remains confirmed and a fresh client cannot replay the closed request. This is controlled fault injection, not a physical production network interruption.
- Isolated release transaction tests: 3/3 passed (permission refusal, startup failure/automatic rollback, successful switch/explicit rollback). RDR contract lint and shell syntax passed.
