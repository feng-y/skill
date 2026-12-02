#!/usr/bin/env python3
"""Real upstream TLC acceptance, not a simulated verdict."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

CLI = Path(__file__).with_name("statechart_check.py")
UPSTREAM = Path(sys.argv[1]).resolve()
RECEIPT = "to-pages-tlc-evidence.json"

SPEC = r"""---- MODULE Counter ----
EXTENDS Naturals, Limits
VARIABLE n
Init == n = 0
Inc == /\ n < Bound
       /\ n' = n + 1
Done == /\ n = Bound
        /\ UNCHANGED n
Next == Inc \/ Done
Safe == n <= Bound
====
"""
LIMITS = """---- MODULE Limits ----
Bound == 3
====
"""
CFG = "INIT Init\nNEXT Next\nINVARIANT Safe\nCHECK_DEADLOCK FALSE\n"


def files(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and p.name != RECEIPT}


with tempfile.TemporaryDirectory(prefix="to-pages-tlc-test-") as tmp:
    root = Path(tmp)
    model = root / "model"
    model.mkdir()
    (model / "Counter.tla").write_text(SPEC, encoding="utf-8")
    (model / "Limits.tla").write_text(LIMITS, encoding="utf-8")
    (model / "Counter.cfg").write_text(CFG, encoding="utf-8")
    (model / "view.mjs").write_text('export const state = v => "Count " + v.n;\n', encoding="utf-8")
    env = dict(os.environ, TO_PAGES_NO_CACHE="0")

    def run(name, prior=None, expected=0):
        out = root / name
        cmd = [sys.executable, str(CLI), str(model/"Counter.tla"),
               "--config", str(model/"Counter.cfg"), "--view", str(model/"view.mjs"),
               "--statechart-dir", str(UPSTREAM), "--closed-inputs", "--out", str(out)]
        if prior:
            cmd += ["--reuse-from", str(root/prior)]
        start = time.perf_counter()
        result = subprocess.run(cmd, env=env, capture_output=True, text=True)
        ms = (time.perf_counter()-start)*1000
        assert result.returncode == expected, (result.returncode, result.stdout, result.stderr)
        receipt = json.loads(result.stdout.strip().splitlines()[-1])
        return ms, receipt, out

    cold, first, fresh = run("fresh")
    assert first["status"] == "fresh" and first["reuse_eligible"], first
    assert (fresh/"chart.mmd").is_file(), list(fresh.iterdir())
    warm, second, reused = run("reused", "fresh")
    assert second["status"] == "verified_evidence_reused", second
    assert files(fresh) == files(reused), (files(fresh), files(reused))
    assert json.loads((fresh/RECEIPT).read_text())["captured_at"] == json.loads((reused/RECEIPT).read_text())["captured_at"]
    # Change only a transitive TLA+ dependency; must execute again.
    (model/"Limits.tla").write_text(LIMITS.replace("3","4"), encoding="utf-8")
    _, changed, _ = run("dependency-changed", "fresh")
    assert changed["status"] == "fresh", changed
    # A broken invariant must not be served the previous passing evidence.
    (model/"Counter.tla").write_text(SPEC.replace("Safe == n <= Bound","Safe == n <= 1"), encoding="utf-8")
    _, broken, bad = run("broken", "fresh", expected=1)
    assert broken["status"] == "fresh" and not broken["reuse_eligible"], broken
    assert not (bad/RECEIPT).exists()
    # Restoring exact input and corrupting raw evidence forces another check.
    (model/"Counter.tla").write_text(SPEC, encoding="utf-8")
    (model/"Limits.tla").write_text(LIMITS, encoding="utf-8")
    (fresh/"tlc.out").write_text("corrupted", encoding="utf-8")
    _, repaired, repaired_out = run("repaired", "fresh")
    assert repaired["status"] == "fresh", repaired
    assert (repaired_out/"tlc.out").read_text() != "corrupted"
    print("TLC_EVIDENCE_BENCHMARK "+json.dumps({
        "fresh_ms":round(cold,2), "reuse_ms":round(warm,2),
        "speedup":round(cold/warm,2), "upstream_files_identical":True,
        "dependency_change_rechecked":True, "broken_invariant_exit":1,
        "corruption_rechecked":True
    }))
