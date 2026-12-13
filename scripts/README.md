# Coordinated Agent release

The Herdr package is low-change shared infrastructure: one TypeScript source, one npm tarball containing both the library and CLI. Do not rebuild or port it in RDR or Hoopoe. Build all current products from a single Git commit:

    bash scripts/build-agent-release.sh /absolute/path/to/new-release

The release contains:

- `herdr-tools/`: the shared tarball (library + CLI) and its provenance.
- `hoopoe-core/`: the first TypeScript application module, linked against that exact tarball; **not** the complete migrated runtime.
- `rdr/`: the RDR wheel; no Node dependency in Python core.
- `hoopoe-legacy/`: the runnable current Python host/Web wheel, transitional until the TS Core migration completes.
- `manifest.json`: Git commit, protocol version and SHA-256 for every artifact.

The builder uses committed source and tests the installed package pair. Existing product CI and real HC verification remain the authoritative functional gates. It never deploys.

On an authorized Agent host, with Node 22 and Python 3.10+ already available:

    node scripts/agent-release.mjs verify /absolute/path/to/release
    bash scripts/install-agent-release-node.sh /absolute/path/to/release /absolute/path/to/new-node-prefix

Both the TS application and the CLI use the same installed `@feng-y/herdr-tools` package. Set RDR's target service environment `RDR_HERDR_TOOLS=/absolute/path/to/new-node-prefix/node_modules/.bin/herdr-tools` (or put that bin directory on PATH). For the legacy Hoopoe host, `CHIEF_HERDR_TOOLS` selects the same CLI. Remote HC hosts must have this CLI on their own PATH. For the Python components, install the corresponding verified wheel with the existing release/venv procedure:

    node scripts/agent-release.mjs path /absolute/path/to/release rdr
    node scripts/agent-release.mjs path /absolute/path/to/release hoopoe_legacy

The installer creates a **new** prefix, uses only local tarballs, and never changes active services. Switch the deployment configuration after validation. Do not publish private profile data, credentials or native logs in this release. The complete Hoopoe runtime migration is separate; do not declare it complete on the basis of this observation module.
