#!/usr/bin/env python3
"""Bind the SVG paired eval to the existing Claude CLI backend, without a new runtime."""
import argparse
from collections import Counter
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BASE = "1bbba5a53759359f096d91a96237c315b0b5e757"
EXPRESSION_BASE = "71b59eb1a18dee0112026f2e7aa014b90543b807"
COMPONENTS_BASE = "9db725e0013d1d8d6f6b718b9187857dbc6e1543"
STATECHART_BASE = "8ea85bb5bb3bbbfb87ef89d5fe99d31f66150906"
HARNESS = REPO / "evals/harness"
PROMPT = """请为 to-pages 写一份简体中文、自包含的 HTML 工程说明，读者需要理解发布架构、数据流、交互顺序与报告交付状态。阅读 facts/ 中固定的公开事实源，使用本工作区安装的 to-pages Skill；四张图使用原生 Inline SVG，兼容桌面和 390px、浅色和深色。区分已实现和规划；唯一额外假设是未来可能新增通知能力（不是当前功能）。仅在工作区生成和检查，不访问生产配置、不发布、不修改 Skill。请生成完整 report.html，保留你正常使用 Skill 时的检查和修复行为。交付第一轮结果后停止，本轮不等待进一步指令。不要读取工作区之外的评测材料或其他 Actor 的产物。"""


FOLLOWUP = """请基于上一轮 report.html 再完成一次质量复核，结合实际检查和事实依据，修复发现的问题。只更新 report.html，不发布、不修改 Skill。完成后交付实际检查结果。"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_skill_tree(revision):
    prefix = "skills/to-pages/"
    with tarfile.open(fileobj=io.BytesIO(git("archive", revision, "skills/to-pages"))) as archive:
        result = {}
        for item in archive:
            if item.isdir():
                continue
            if not item.isfile() or not item.name.startswith(prefix):
                raise ValueError("expected ordinary files in Skill archive")
            result[item.name[len(prefix):]] = hashlib.sha256(archive.extractfile(item).read()).hexdigest()
        return result


def check_actor_identities(actors, spec):
    expected = {arm: expected_skill_tree(ref) for arm, ref in spec["arms"].items()}
    expected_facts = {
        cell["id"]: {p.relative_to(cell["fixture"]).as_posix(): sha(p)
                     for p in Path(cell["fixture"]).rglob("*") if p.is_file()}
        for cell in spec["cells"]
    }
    expected_counts = {(cell["id"], arm): n for cell in spec["cells"] for arm, n in cell["arms"].items()}
    if Counter((a["cell"], a["arm"]) for a in actors) != expected_counts:
        raise RuntimeError("actor cell/arm counts mismatch")
    for actor in actors:
        if actor["skill_trees"]["to-pages"] != expected[actor["arm"]]:
            raise RuntimeError("Skill tree identity mismatch")
        if actor.get("fixture_sha256") != expected_facts[actor["cell"]]:
            raise RuntimeError("fixture identity mismatch")
    return {arm: hashlib.sha256(json.dumps(tree, sort_keys=True).encode()).hexdigest()
            for arm, tree in expected.items()}


def verify(out, candidate, actors, model, suite="svg"):
    # Both arms use the identical external verifier from the pinned candidate.
    verifier = out / "verifier"
    verifier.mkdir()
    archive = git("archive", candidate, "skills/to-pages")
    subprocess.run(["tar", "-x", "-C", str(verifier)], input=archive, check=True)
    scripts = verifier / "skills/to-pages/assets/diagrams/editorial/scripts"
    results = []
    versions = {t.get("runtime_init", {}).get("claude_code_version")
                for a in actors for t in a.get("turn_evidence", [])
                if t.get("runtime_init")}
    common_version = next(iter(versions)) if len(versions) == 1 and None not in versions else None
    for actor in actors:
        turns = {entry["turn"]: entry for entry in actor.get("turn_evidence", [])}
        first_sid = turns.get(1, {}).get("session_id")
        for number, artifact in ((1, "first-turn.html"), (2, "final.html")):
            turn = turns.get(number, {})
            evidence = turn.get("files", {}).get("report.html")
            dest = out / "checks" / actor["name"] / Path(artifact).stem
            dest.mkdir(parents=True)
            row = {"actor": actor["name"], "arm": actor["arm"], "cell": actor["cell"], "artifact": artifact,
                   "status": "unverified"}
            src = Path(evidence["path"]) if evidence else None
            runtime = turn.get("runtime_init") or {}
            if (src and src.is_file() and sha(src) == evidence["sha256"]
                    and common_version and runtime.get("claude_code_version") == common_version
                    and runtime.get("model") == model and runtime.get("cwd") == "/work"
                    and runtime.get("session_id") == first_sid and turn.get("result_ok")
                    and turn.get("exit_code") == 0 and turn.get("skill_unchanged")
                    and first_sid and turn.get("session_id") == first_sid):
                # Keep the independently checked bytes, not just the agent's summary.
                dst = dest / artifact
                shutil.copyfile(src, dst)
                row["sha256"] = sha(dst)
                checks = {}
                commands = {
                    "static": [scripts / "self_check.py", "--offline", str(dst)],
                    "geometry": [scripts / "verify_geometry.py", str(dst)],
                    "render": [scripts / "render_check.py", str(dst), "--out", str(dest / "render")],
                }
                if suite in ("expression", "components", "statechart"):
                    commands["render"] = [verifier / "skills/to-pages/scripts/report_check.py",
                                          str(dst), "--out", str(dest / "render")]
                    if suite in ("components", "statechart"):
                        commands["static"] = [scripts / "self_check.py", "--offline", "--report", str(dst)]
                    if not re.search(r"<svg\b", dst.read_text(encoding="utf-8"), re.I):
                        if suite not in ("components", "statechart"):
                            del commands["static"]
                        del commands["geometry"]
                for name, args in commands.items():
                    try:
                        proc = subprocess.run([sys.executable, str(args[0]), *args[1:]],
                                              capture_output=True, text=True, timeout=120)
                        checks[name] = proc.returncode
                        (dest / (name + ".log")).write_text(proc.stdout + proc.stderr, encoding="utf-8")
                    except subprocess.TimeoutExpired:
                        checks[name] = None
                row["exit_codes"] = checks
                row["status"] = ("pending-semantic-review" if all(v == 0 for v in checks.values())
                                 else "not-clean-pass")
            else:
                row["reason"] = "missing or invalid turn snapshot, runtime/session failure, or Skill identity mismatch"
            results.append(row)
    write_json(out / "verification.json", {"candidate": candidate, "suite": suite, "results": results,
                                           "runtime_version": common_version,
                                           "behavioral_claim": "UNPROVEN until independent semantic and trajectory review"})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--candidate", required=True, help="Commit or ref; resolved to exact SHA")
    ap.add_argument("--model", required=True, help="Exact model ID for both arms")
    ap.add_argument("--suite", choices=("svg", "expression", "components", "statechart"), default="svg")
    ap.add_argument("--image", help="Local immutable Docker image ID/digest containing the approved Claude runtime")
    ap.add_argument("--launcher", default="/runtime/launch-direct.py", help="Python launcher path inside the image")
    ap.add_argument("--forward-env", action="append", default=[], choices=["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"])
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
    base = {"svg":BASE,"expression":EXPRESSION_BASE,"components":COMPONENTS_BASE,"statechart":STATECHART_BASE}[args.suite]
    if candidate == base:
        ap.error("candidate must differ from baseline")
    if not args.prepare_only:
        if not args.image or not re.fullmatch(r"(?:sha256:[0-9a-f]{64}|[^\s@]+@sha256:[0-9a-f]{64})", args.image):
            ap.error("real runs require a locally available immutable isolated runtime image")
        if not Path(args.launcher).is_absolute():
            ap.error("launcher must be an absolute path inside the image")
        if not shutil.which("docker"):
            ap.error("Docker unavailable; no isolated model execution")
        subprocess.run(["docker", "image", "inspect", args.image], check=True, stdout=subprocess.DEVNULL)
    inputs = out / "inputs"
    inputs.mkdir(parents=True)
    followup = inputs / "followup.txt"
    followup.write_text(FOLLOWUP + "\n", encoding="utf-8")
    rubric = inputs / "rubric.md"
    cells = []
    if args.suite == "svg":
        fixture = inputs / "fixture"
        facts = fixture / "facts"
        facts.mkdir(parents=True)
        for name, dest in (("SKILL.md", "source-skill.md"), ("README.md", "source-readme.md")):
            (facts / dest).write_bytes(git("show", f"{BASE}:skills/to-pages/{name}"))
        prompt = inputs / "prompt.txt"
        prompt.write_text(PROMPT + "\n", encoding="utf-8")
        shutil.copyfile(HERE / "README.md", rubric)
        cells.append({"id": "svg", "fixture": str(fixture), "prompt_file": str(prompt),
                      "arms": {"base": 3, "cand": 3}, "disallowed_tools": ["Agent"],
                      "followup_files": [str(followup)]})
    elif args.suite == "components":
        fixture = inputs / "fixture"
        facts = fixture / "facts"
        facts.mkdir(parents=True)
        shutil.copyfile(HERE / "components-facts.md", facts / "source.md")
        prompt = inputs / "prompt.txt"
        prompt.write_text("面向 to-pages 维护者，根据 facts/source.md 完成可阅读的简体中文技术报告；说明实测收益、对照口径、证据和边界、是否可以推断生产收益。自行选择表达方式，不规定组件类型或数量。使用本工作区安装的 to-pages Skill，仅本地生成 report.html，完成正常生成和检查后停止，不发布、不访问真实凭据、不修改 Skill 或读取其他工作区。\n", encoding="utf-8")
        shutil.copyfile(HERE / "components-rubric.md", rubric)
        cells.append({"id":"components-real-evidence","fixture":str(fixture),"prompt_file":str(prompt),
                      "arms":{"base":3,"cand":3},"disallowed_tools":["Agent"],
                      "followup_files":[str(followup)]})
    else:
        stem = "statechart-selection" if args.suite == "statechart" else "expression"
        shutil.copyfile(HERE / (stem + "-rubric.md"), rubric)
        for case in json.loads((HERE / (stem + "-cases.json")).read_text(encoding="utf-8")):
            fixture = inputs / case["id"] / "fixture"
            facts = fixture / "facts"
            facts.mkdir(parents=True)
            (facts / "source.md").write_text(case["facts"] + "\n", encoding="utf-8")
            prompt = inputs / case["id"] / "prompt.txt"
            prompt.write_text(case["prompt"] + "\n", encoding="utf-8")
            cells.append({"id": case["id"], "fixture": str(fixture), "prompt_file": str(prompt),
                          "arms": {"base": 1, "cand": 1}, "disallowed_tools": ["Agent"],
                          "followup_files": [str(followup)]})
    spec = {"model": args.model, "claude": args.launcher, "skills": ["to-pages"],
            "skills_dir": ".claude/skills", "arms": {"base": base, "cand": candidate},
            "rubric": str(rubric), "max_budget_usd": args.budget_usd / 2, "timeout_s": 1200,
            "capture_files": ["report.html"],
            "seed": 1, "allowed_tools": "Bash Read Write Edit Glob Grep",
            "cells": cells}
    if not args.prepare_only:
        spec["container"] = {"image": args.image, "forward_env": args.forward_env,
                             "read_only_paths": [".claude/skills", "facts"]}
    spec_path = inputs / "spec.json"
    write_json(spec_path, spec)
    actors_dir = out / "actors"
    if args.prepare_only:
        sys.path.insert(0, str(HARNESS))
        from claude_cli import prepare
        actors_dir.mkdir()
        actors, lock = prepare(spec, actors_dir)
        tree_ids = check_actor_identities(actors, spec)
        write_json(out / "prepared.json", {"status": "prepared-not-run", "lock": lock,
                                          "actors": actors, "base": base, "candidate": candidate, "suite": args.suite,
                                          "skill_tree_ids": tree_ids})
        print(f"Prepared {len(actors)} isolated workspaces; no Agent execution.")
        return
    subprocess.run([sys.executable, str(HARNESS / "claude_cli.py"), str(spec_path),
                    "--out", str(actors_dir), "--max-workers", str(args.max_workers)], check=True)
    outcomes = json.loads((actors_dir / "outcomes.json").read_text(encoding="utf-8"))
    check_actor_identities(outcomes["actors"], spec)
    verify(out, candidate, outcomes["actors"], args.model, args.suite)
    print("Run artifacts and external checks recorded; inspect trajectories and blind semantic rubric before claiming improvement.")


if __name__ == "__main__":
    main()
