#!/usr/bin/env python3
"""Run upstream pstack statechart, or explicitly reuse matching local evidence.

Reuse is only for closed, deterministic models in the same workspace/toolchain.
The original upstream report, chart and raw TLC outputs remain authoritative.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

RECEIPT = "to-pages-tlc-evidence.json"
MAX_EVIDENCE = 64 * 1024 * 1024


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inventory(root, *, exclude=()):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("expected regular directory")
    out = {}
    for p in sorted(root.rglob("*")):
        name = p.relative_to(root).as_posix()
        if p.is_symlink():
            raise ValueError("symlink in input/evidence tree")
        if p.is_dir():
            continue
        if not p.is_file():
            raise ValueError("nonregular input/evidence file")
        if name not in exclude:
            out[name] = sha(p)
    return out


def executable_identity(path):
    p = path.resolve(strict=True)
    s = p.stat()
    if not stat.S_ISREG(s.st_mode) or not os.access(p, os.X_OK):
        raise ValueError("missing executable")
    return [str(p), s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def jdk_identity(java):
    # A matching launcher alone is insufficient: lib/modules and native
    # libraries can change. Record the installation inventory including
    # replacement/mtime/ctime identity; do not claim cross-machine reuse.
    home = java.resolve(strict=True).parent.parent
    if not (home / "release").is_file():
        raise ValueError("unknown Java installation")
    out = []
    for p in sorted(home.rglob("*")):
        if p.is_file():
            s = p.stat()
            out.append([p.relative_to(home).as_posix(), str(p.resolve()),
                        s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns])
        elif p.is_symlink():
            raise ValueError("unresolved Java dependency")
    return [str(home), sha(home / "release"), out]


def input_identity(args, node, env):
    # Explicit closed-input assertion is required. Upstream view functions
    # must be deterministic and depend only on arguments and files inside
    # the model directory. Do not reuse replay/mock execution.
    if not args.closed_inputs or os.environ.get("TO_PAGES_NO_CACHE") == "1":
        return None
    if any(k.startswith("STATECHART_") for k in env):
        return None
    try:
        model = args.spec.parent
        for path in (args.spec, args.config, args.view):
            if path is not None and path.parent != model:
                return None
        java = Path(env["JAVA"])
        jar = Path(env["TLA2TOOLS"])
        if not java.is_absolute() or not jar.is_absolute() or not jar.is_file():
            return None
        # Model directory is the full declared dependency closure. View
        # code may depend on files there, but external reads, time, random,
        # network or generated inputs are explicitly outside this contract.
        inputs = inventory(model)
        upstream = inventory(args.statechart_dir / "scripts")
        return digest({
            "schema": 1, "wrapper": sha(Path(__file__)), "workspace": str(model),
            "inputs": inputs, "spec": args.spec.name, "config": args.config.name,
            "view": args.view.name if args.view else None,
            "upstream_root": str(args.statechart_dir), "upstream": upstream,
            "node": executable_identity(node), "java": executable_identity(java),
            "jdk": jdk_identity(java), "tlc_jar": sha(jar),
            "environment": digest(env), "python": sys.version,
        })
    except (OSError, ValueError, KeyError):
        return None


def checked_output(root):
    if not (root / "report.md").is_file() or not (root / "tlc.out").is_file():
        raise ValueError("missing raw TLC evidence")
    if (root / "report.md").stat().st_size == 0 or (root / "tlc.out").stat().st_size == 0:
        raise ValueError("empty raw TLC evidence")
    files = inventory(root, exclude=(RECEIPT,))
    if sum((root / name).stat().st_size for name in files) > MAX_EVIDENCE:
        raise ValueError("evidence too large for reuse")
    return files


def restore(args, key):
    if key is None or args.reuse_from is None:
        return None
    source = args.reuse_from
    try:
        receipt = source / RECEIPT
        if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 1024 * 1024:
            return None
        record = json.loads(receipt.read_text(encoding="utf-8"))
        if record["input_key"] != key or record["exit_code"] != 0:
            return None
        if checked_output(source) != record["files"]:
            return None
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".tlc-reuse-", dir=args.out.parent) as tmp:
            staging = Path(tmp) / "evidence"
            staging.mkdir()
            for name in record["files"]:
                target = staging / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, target)
            if checked_output(staging) != record["files"]:
                return None
            record["mode"] = "reused"
            (staging / RECEIPT).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            if args.out.exists() or args.out.is_symlink():
                raise ValueError("output appeared during reuse")
            staging.rename(args.out)
        return record
    except (OSError, ValueError, KeyError, TypeError):
        return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec", type=Path)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--view", type=Path)
    p.add_argument("--statechart-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--closed-inputs", action="store_true", help="Assert model dir contains every non-toolchain dependency and view is pure")
    p.add_argument("--reuse-from", type=Path, help="Previous local evidence directory; misses run upstream")
    args = p.parse_args()
    for name in ("spec", "config", "view", "statechart_dir", "out", "reuse_from"):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.absolute())
    if not args.spec.is_file() or args.spec.suffix != ".tla" or not args.config.is_file():
        p.error("expected existing .tla and .cfg")
    if args.view is not None and not args.view.is_file():
        p.error("missing view module")
    if args.out.exists() or args.out.is_symlink() or args.out.resolve().is_relative_to(args.spec.parent.resolve()):
        p.error("output must be new and outside the model input directory")
    if args.reuse_from is not None and not args.closed_inputs:
        p.error("--reuse-from requires --closed-inputs")
    node_path = shutil.which("node")
    if not node_path:
        p.error("Node.js 22.18+ required; use upstream launcher for other runtimes")
    node = Path(node_path).resolve()
    entry = args.statechart_dir / "scripts/statechart.ts"
    if not entry.is_file():
        p.error("missing upstream statechart.ts")
    env = dict(os.environ)
    # Resolve explicit tool paths, never install dependencies in this wrapper.
    for name in ("JAVA", "TLA2TOOLS"):
        value = env.get(name, "")
        if not value or not Path(value).is_absolute() or not Path(value).is_file():
            p.error("configure explicit absolute JAVA and TLA2TOOLS paths first")
    key = input_identity(args, node, env)
    if restore(args, key) is not None:
        print(json.dumps({"status":"verified_evidence_reused","exit_code":0,"input_key":key}))
        return 0
    command = [str(node), "--disable-warning=ExperimentalWarning", str(entry),
               str(args.spec), "--config", str(args.config), "--out", str(args.out)]
    if args.view:
        command.extend(("--view", str(args.view)))
    result = subprocess.run(command, env=env)
    if result.returncode == 0 and key is not None:
        try:
            # Do not register a result if input or toolchain changed mid-run.
            if input_identity(args,node,env) == key:
                files = checked_output(args.out)
                (args.out / RECEIPT).write_text(json.dumps({
                    "mode":"fresh","input_key":key,"exit_code":0,
                    "captured_at":int(time.time()),"files":files
                }, indent=2)+"\n", encoding="utf-8")
        except (OSError, ValueError):
            pass
    print(json.dumps({"status":"fresh","exit_code":result.returncode,
                      "reuse_eligible":(args.out/RECEIPT).is_file()}))
    return result.returncode if result.returncode >= 0 else 128-result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
