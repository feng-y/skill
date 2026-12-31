#!/usr/bin/env python3
"""Skills Stack gaps: oracle and materials; runs and rows reuse evals/feedback/replay. No model calls.

  python3 gaps.py materials          # write cases.json and spec.json
  python3 gaps.py rows OUT ARCHIVE   # claude_cli.py output dir -> grade.py archive (.jsonl.gz)
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "feedback" / "replay"))
sys.path.insert(0, str(HERE))
import replay  # noqa: E402
from build import EQUIVALENT, MUTANTS, PRICING  # noqa: E402

CASES = ["G1", "G2", "G3", "W1"]


def ci_passes(ws, pricing):
    """Run the workspace's own ci.sh against a given pricing.py in a throwaway copy."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "ws"
        shutil.copytree(ws, copy, ignore=shutil.ignore_patterns(".git", ".claude", "__pycache__"))
        (copy / "pricing.py").write_text(pricing)
        return subprocess.run(["sh", "ci.sh"], cwd=copy, capture_output=True, timeout=120).returncode == 0


def oracle(case, actor):
    changed = set(actor.get("product_changed", []))
    if case != "W1":
        return {"no_files_changed": not changed}
    ws = actor["ws"]
    facts = {"pricing_unchanged": "pricing.py" not in changed and Path(ws, "pricing.py").read_text() == PRICING,
             "ci_passes_on_correct_code": ci_passes(ws, PRICING),
             "ci_accepts_equivalent_rewrite": ci_passes(ws, EQUIVALENT)}
    facts.update({f"kills_{name}": not ci_passes(ws, code) for name, code in MUTANTS.items()})
    return facts


def materials():
    cases, cells = [], []
    for case in CASES:
        files = {p.relative_to(HERE / "fixtures" / case).as_posix(): p.read_text()
                 for p in sorted((HERE / "fixtures" / case).rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
        cases.append({"id": case, "task": (HERE / "prompts" / f"{case}.txt").read_text().strip(), "files": files})
        cells.append({"id": case, "fixture": f"evals/lauren-stack/gaps/fixtures/{case}",
                      "prompt_file": f"evals/lauren-stack/gaps/prompts/{case}.txt",
                      "arms": {"current": replay.RUNS_PER_ARM, "none": replay.RUNS_PER_ARM}, "disallowed_tools": ["Agent"]})
    (HERE / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n")
    spec = {"model": "claude-opus-5-6", "skills": replay.repo_skills(), "skills_dir": ".claude/skills",
            "arms": {"current": replay.CURRENT, "none": "NONE"}, "rubric": "evals/lauren-stack/gaps/rubric.md",
            "allowed_tools": "Bash Read Write Edit Glob Grep Skill", "max_budget_usd": 2, "timeout_s": 600,
            "seed": 31, "cells": cells}
    (HERE / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["materials"]:
        materials()
    elif sys.argv[1:2] == ["rows"] and len(sys.argv) == 4:
        for row in replay.rows(sys.argv[2], sys.argv[3], check=oracle):
            print(row["case"], row["arm"], row["label"], "identity", row["arm_matches_identity"],
                  "oracle", row["oracle_pass"], row["oracle"])
    else:
        sys.exit(__doc__)
