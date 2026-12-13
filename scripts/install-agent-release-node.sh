#!/usr/bin/env bash
# Install the verified shared tarball and the TS Core slice into a new Node prefix.
# No compilation, remote fetching, global install, service restart or old install replacement.
set -euo pipefail
[[ $# -eq 2 ]] || { echo "usage: $0 RELEASE_DIRECTORY NEW_NODE_PREFIX" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bundle="$1"
prefix="$2"
[[ ! -e "$prefix" && ! -L "$prefix" ]] || { echo "Node prefix already exists: $prefix" >&2; exit 1; }
shared="$(node "$here/agent-release.mjs" path "$bundle" herdr_tools)"
hoopoe="$(node "$here/agent-release.mjs" path "$bundle" hoopoe_core)"
mkdir -p "$prefix"
npm install --prefix "$prefix" --offline --ignore-scripts --no-audit --no-fund "$shared" "$hoopoe"
printf 'CLI: %s/node_modules/.bin/herdr-tools\n' "$(cd "$prefix" && pwd)"
