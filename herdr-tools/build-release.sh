#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out="${1:-$PWD/release}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
npm ci --no-audit --no-fund
npm test
npm pack --ignore-scripts --pack-destination "$out" --json > "$out/pack.json"
node --input-type=module - "$out" "$(git rev-parse HEAD)" <<'NODE'
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const [dir, sourceCommit] = process.argv.slice(2);
const [pkg] = JSON.parse(readFileSync(join(dir, 'pack.json'), 'utf8'));
const sha256 = createHash('sha256').update(readFileSync(join(dir, pkg.filename))).digest('hex');
writeFileSync(join(dir, 'manifest.json'), JSON.stringify({sourceCommit, name: pkg.name, version: pkg.version, file: pkg.filename, sha256}, null, 2) + '\n');
console.log(join(dir, pkg.filename));
NODE
