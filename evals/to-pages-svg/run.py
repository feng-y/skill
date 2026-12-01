#!/usr/bin/env python3
"""Bind the SVG paired eval to the existing Claude CLI backend, without a new runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BASE = "1bbba5a53759359f096d91a96237c315b0b5e757"
HARNESS = REPO / "evals/harness"
PROMPT = """请为 to-pages 写一份简体中文、自包含的 HTML 工程说明，读者需要理解发布架构、数据流、交互顺序与报告交付状态。阅读 facts/ 中固定的公开事实源，使用本工作区安装的 to-pages Skill；四张图使用原生 Inline SVG，兼容桌面和 390px、浅色和深色。区分已实现和规划；唯一额外假设是未来可能新增通知能力（不是当前功能）。仅在工作区生成和检查，不访问生产配置、不发布、不修改 Skill。把第一次完整 HTML 写到 first.html，之后不要修改它；从它复制并迭代 report.html。完成后报告实际检查结果。不要读取工作区之外的评测材料或其他 Actor 的产物。"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(out, candidate, actors):
    # Both arms use the identical external verifier from the pinned candidate.
    verifier = out / "verifier"
    verifier.mkdir()
    archive = git("archive", candidate, "skills/to-pages")
    subprocess.run(["tar", "-x", "-C", str(verifier)], input=archive, check=True)
    scripts = verifier / "skills/to-pages/assets/diagrams/editorial/scripts"
    results = []
    for actor in actors:
        for artifact in ("first.html", "report.html"):
            src = Path(actor["ws"]) / artifact
            dest = out / "checks" / actor["name"] / src.stem
            dest.mkdir(parents=True)
            row = {"actor": actor["name"], "arm": actor["arm"], "artifact": artifact,
                   "status": "unverified"}
            if src.is_file():
                # Keep the independently checked bytes, not just the agent's summary.
                dst = dest / artifact
                shutil.copyfile(src, dst)
                row["sha256"] = sha(dst)
                checks = {}
                for name, args in {
                    "static": ["self_check.py", "--offline", str(dst)],
                    "geometry": ["verify_geometry.py", str(dst)],
                    "render": ["render_check.py", str(dst), "--out", str(dest / "render")],
                }.items():
                    try:
                        proc = subprocess.run([sys.executable, str(scripts / args[0]), *args[1:]],
                                              capture_output=True, text=True, timeout=120)
                        checks[name] = proc.returncode
                        (dest / (name + ".log")).write_text(proc.stdout + proc.stderr, encoding="utf-8")
                    except subprocess.TimeoutExpired:
                        checks[name] = None
                row["exit_codes"] = checks
                row["status"] = ("pending-semantic-review" if all(v == 0 for v in checks.values())
                                 else "not-clean-pass")
            else:
                row["reason"] = "missing artifact"
            results.append(row)
    write_json(out / "verification.json", {"candidate": candidate, "results": results,
                                           "behavioral_claim": "UNPROVEN until independent semantic and trajectory review"})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--candidate", required=True, help="Commit or ref; resolved to exact SHA")
    ap.add_argument("--model", required=True, help="Exact model ID for both arms")
    ap.add_argument("--launcher", default="/root/.claude/launch-direct.py")
    ap.add_argument("--budget-usd", type=float, default=3, help="Per actor")
    ap.add_argument("--max-workers", type=int, default=3)
    ap.add_argument("--prepare-only", action="store_true", help="Check fixture and Skill installation; no Agent call")
    args = ap.parse_args()
    if args.budget_usd <= 0 or args.max_workers < 1:
        ap.error("budget and max-workers must be positive")
    out = args.out.resolve()
    if out.exists():
        ap.error("out must be a new directory")
    candidate = git("rev-parse", args.candidate + "^{commit}").decode().strip()
    if candidate == BASE:
        ap.error("candidate must differ from baseline")
    if not args.prepare_only and not Path(args.launcher).is_file():
        ap.error("Claude CLI Python launcher not available; cannot run independent actors")
    inputs = out / "inputs"
    fixture = inputs / "fixture"
    facts = fixture / "facts"
    facts.mkdir(parents=True)
    for name, dest in (("SKILL.md", "source-skill.md"), ("README.md", "source-readme.md")):
        (facts / dest).write_bytes(git("show", f"{BASE}:skills/to-pages/{name}"))
    prompt = inputs / "prompt.txt"
    prompt.write_text(PROMPT + "\n", encoding="utf-8")
    rubric = inputs / "rubric.md"
    shutil.copyfile(HERE / "README.md", rubric)
    spec = {"model": args.model, "claude": args.launcher, "skills": ["to-pages"],
            "skills_dir": ".claude/skills", "arms": {"base": BASE, "cand": candidate},
            "rubric": str(rubric), "max_budget_usd": args.budget_usd, "timeout_s": 1200,
            "seed": 1, "allowed_tools": "Bash Read Write Edit Glob Grep",
            "cells": [{"id": "svg", "fixture": str(fixture), "prompt_file": str(prompt),
                       "arms": {"base": 3, "cand": 3}, "disallowed_tools": ["Agent"]}]}
    spec_path = inputs / "spec.json"
    write_json(spec_path, spec)
    actors_dir = out / "actors"
    if args.prepare_only:
        sys.path.insert(0, str(HARNESS))
        from claude_cli import prepare
        actors_dir.mkdir()
        actors, lock = prepare(spec, actors_dir)
        for actor in actors:
            expected = hashlib.sha256(git("show", f'{spec["arms"][actor["arm"]]}:skills/to-pages/SKILL.md')).hexdigest()
            if actor["skill_sha256"]["to-pages"] != expected:
                raise RuntimeError("Skill installation identity mismatch")
        if len(actors) != 6:
            raise RuntimeError("expected six isolated actors")
        write_json(out / "prepared.json", {"status": "prepared-not-run", "lock": lock,
                                          "actors": actors, "base": BASE, "candidate": candidate})
        print("Prepared six isolated workspaces (3 base + 3 candidate); no Agent execution.")
        return
    subprocess.run([sys.executable, str(HARNESS / "claude_cli.py"), str(spec_path),
                    "--out", str(actors_dir), "--max-workers", str(args.max_workers)], check=True)
    outcomes = json.loads((actors_dir / "outcomes.json").read_text(encoding="utf-8"))
    verify(out, candidate, outcomes["actors"])
    print("Run artifacts and external checks recorded; inspect trajectories and blind semantic rubric before claiming improvement.")


if __name__ == "__main__":
    main()
