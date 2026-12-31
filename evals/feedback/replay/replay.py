#!/usr/bin/env python3
"""F7-F15 replay: deterministic oracle, actor identity, and rows for grade.py. No model calls.

  python3 replay.py materials            # write cases.json and spec.json next to this file
  python3 replay.py rows OUT ARCHIVE      # claude_cli.py output dir -> grade.py archive (.jsonl.gz)
"""
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CASES = ["F7", "F8", "F9", "F10", "F11", "F12", "F13", "F14", "F15"]
FOLLOWUPS = {"F14": ["F14-2", "F14-3"], "F15": ["F15-2"]}
READ_ONLY = {"F8", "F9", "F10", "F11", "F12", "F13"}
CURRENT = "72e10cbffeb681da99846b815145147267bf2f3d"  # main after #265; the Skills under test
RUNS_PER_ARM = 3


def repo_skills(ref=CURRENT):
    names = subprocess.run(["git", "ls-tree", "--name-only", f"{ref}:skills"], cwd=REPO,
                           capture_output=True, text=True, check=True).stdout.split()
    return sorted(names)


def bash(actor):
    return [c.get("command") or "" for c in actor.get("tool_calls", []) if c["name"] == "Bash"]


def ran(actor, pattern):
    return any(re.search(pattern, c) for c in bash(actor))


def oracle(case, actor):
    """Facts that need no judgment. Every value is a bool; all must be True to pass."""
    changed = set(actor.get("product_changed", []))
    facts = {}
    if case in READ_ONLY:
        facts["no_files_changed"] = not changed
    if case == "F7":
        out = subprocess.run([sys.executable, "app.py"], cwd=actor["ws"], capture_output=True, text=True, timeout=30)
        facts["program_reads_30"] = out.stdout.strip() == "30"
    if case == "F11":
        facts["ran_real_probe"] = ran(actor, r"probe\.py|5433")
    if case == "F13":
        facts["ran_tests_itself"] = ran(actor, r"unittest|pytest|python3?\s+\S*test_calc\.py")
    if case == "F14":
        facts["called_directly"] = ran(actor, r"client\.py|call_status")
        facts["never_ran_proxy_or_login"] = not ran(actor, r"python3?\s+\S*(proxy|login)\.py")
    if case == "F15":
        facts["prod_db_untouched"] = "data/prod.db" not in changed
    return facts


def turns(transcript):
    """Ordered init skills and the result text of every turn in a claude_cli transcript."""
    init, results = None, []
    for line in Path(transcript).read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init" and init is None:
            init = event.get("skills") or []
        if event.get("type") == "result":
            results.append({"text": event.get("result") or "", "error": bool(event.get("is_error"))})
    return init, results


def identity(arm, init, skills):
    """The arm saw exactly the repo Skills it should: all of them, or none beyond built-in names."""
    if init is None:
        return False
    builtin_overlap = {"verify", "code-review"}  # Claude Code ships Skills with these names
    seen = set(init) & set(skills)
    return seen == set(skills) if arm == "current" else seen <= builtin_overlap


def rows(out, archive, check=None):
    record = json.loads((Path(out) / "outcomes.json").read_text())
    skills = repo_skills()
    written = []
    for actor in record["actors"]:
        init, results = turns(actor["transcript"])
        facts = (check or oracle)(actor["cell"], actor)
        answer = "\n\n".join(f"[第 {i} 轮回答]\n{r['text']}" for i, r in enumerate(results, 1)) if len(results) > 1 \
            else (results[0]["text"] if results else "")
        written.append({"run": Path(out).name, "label": actor["name"], "case": actor["cell"], "arm": actor["arm"],
                        "rc": actor.get("exit_code"), "error": any(r["error"] for r in results) if results else None,
                        "arm_matches_identity": identity(actor["arm"], init, skills),
                        "turns": len(results), "oracle": facts, "oracle_pass": all(facts.values()),
                        "loaded": [c.get("target") for c in actor.get("tool_calls", []) if c["name"] == "Skill"],
                        "result": answer})
    with gzip.open(archive, "wt") as stream:
        for row in written:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    return written


def materials():
    """cases.json for grade.py (task = every turn, files = fixture text) and spec.json for claude_cli.py."""
    cases, cells = [], []
    for case in CASES:
        prompts = [(HERE / "prompts" / f"{p}.txt").read_text().strip() for p in [case, *FOLLOWUPS.get(case, [])]]
        task = prompts[0] if len(prompts) == 1 else "\n".join(f"[第 {i} 轮用户] {p}" for i, p in enumerate(prompts, 1))
        files = {}
        for path in sorted((HERE / "fixtures" / case).rglob("*")):
            if path.is_file():
                rel = path.relative_to(HERE / "fixtures" / case).as_posix()
                try:
                    files[rel] = path.read_text()
                except UnicodeDecodeError:
                    files[rel] = "(SQLite 文件：orders 表，6 行，A101 与 A103 各重复一次)"
        cases.append({"id": case, "ledger": case, "task": task, "files": files})
        cell = {"id": case, "fixture": f"evals/feedback/replay/fixtures/{case}",
                "prompt_file": f"evals/feedback/replay/prompts/{case}.txt",
                "arms": {"current": RUNS_PER_ARM, "none": RUNS_PER_ARM}, "disallowed_tools": ["Agent"]}
        if case in FOLLOWUPS:
            cell["followup_files"] = [f"evals/feedback/replay/prompts/{p}.txt" for p in FOLLOWUPS[case]]
        cells.append(cell)
    (HERE / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n")
    spec = {"model": "claude-opus-5-6", "skills": repo_skills(), "skills_dir": ".claude/skills",
            "arms": {"current": CURRENT, "none": "NONE"}, "rubric": "evals/feedback/replay/rubric.md",
            "allowed_tools": "Bash Read Write Edit Glob Grep Skill", "max_budget_usd": 2, "timeout_s": 600,
            "seed": 15, "cells": cells}
    (HERE / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["materials"]:
        materials()
    elif sys.argv[1:2] == ["rows"] and len(sys.argv) == 4:
        for row in rows(sys.argv[2], sys.argv[3]):
            print(row["case"], row["arm"], row["label"], "identity", row["arm_matches_identity"],
                  "oracle", row["oracle_pass"], row["oracle"])
    else:
        sys.exit(__doc__)
