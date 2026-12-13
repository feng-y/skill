# Hoopoe TypeScript Core — Herdr observation slice

This is the first application-owned TypeScript module for Herdr observation, not a complete replacement for Chief Time's Python runtime. It imports `@feng-y/herdr-tools` directly from the same package artifact used by the RDR CLI. No second parser, subprocess wrapper for local reads, new HTTP listener, or task store.

- `HoopoeHerdr.handle`: attach to the authenticated target host's existing GET routes; global Viewer includes unadopted Agents and never receives the native send binding.
- `HoopoeHerdr.observeBound`: verify the logical member's HC identity against a native snapshot; return evidence or an explicit unavailable/unresolved/identity-changed state. Never infer task completion.
- Native delivery attribution, durable claims, scheduling, storage and permission policies remain in the application migration.

Build and test using the exact Herdr Tools tarball; the repository's `scripts/build-agent-release.sh` does this. Do not introduce a second application host. The current Python host's CLI compatibility remains until the target Core host actually replaces it. This module is available for the SuperAgent/Hoopoe migration branch to consume.
