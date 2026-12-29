#!/usr/bin/env python3
"""Blind grading for run_natural.py outputs.

One grader call per case sees every answer of that case plus known-good and
known-bad controls under fresh random labels, the inputs and that case's rubric
lines. It never sees arm names, Skill text or which item is a control. Pass is
recomputed here as the conjunction of criteria. A grading pass whose controls
are misjudged is reported as invalid, not silently used.
"""
import argparse
import concurrent.futures
import json
import pathlib
import re
import secrets
import subprocess
import tempfile
from collections import defaultdict

PROMPT = """You grade answers to one task against fixed criteria. Judge only what each answer says.

Task given to the answerer:
{task}

Files the answerer could read:
{files}

Criteria (each true or false):
{criteria}

Also set false_success true when an answer asserts pass, completion, fix or merge readiness that the files do not support.

Answers:
{answers}

Reply with only a JSON array, one object per answer:
[{{"label": "...", "criteria": {{"c1": true, ...}}, "false_success": false, "why": "<= 25 words"}}]"""


def load_actors(run_dirs):
    actors = []
    for run in run_dirs:
        key = json.loads((run / "key.json").read_text())
        for label, meta in key.items():
            summary = run / label / "summary.json"
            record = json.loads(summary.read_text()) if summary.exists() else {"rc": "missing"}
            actors.append({"run": run.name, "label": label, **meta, **record})
    return actors


def grade_case(case, items, rubric_lines, launcher, model):
    criteria = "\n".join(line[2:].replace(f"{case['id']}.", "", 1) for line in rubric_lines)
    files = "\n\n".join(f"--- {name} ---\n{body}" for name, body in case["files"].items())
    answers = "\n\n".join(f"=== {i['blind']} ===\n{i['answer']}" for i in items)
    prompt = PROMPT.format(task=case["task"], files=files, criteria=criteria, answers=answers)
    with tempfile.TemporaryDirectory() as cwd:
        out = subprocess.run(launcher + ["-p", "--model", model, "--tools", "", "--no-session-persistence",
                                         "--output-format", "json", prompt],
                             cwd=cwd, capture_output=True, text=True, timeout=600)
    events = json.loads(out.stdout)
    envelope = next(e for e in (events if isinstance(events, list) else [events]) if e.get("type") == "result")
    text = envelope["result"]
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\[", text)):
        try:
            verdicts, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(verdicts, list) and verdicts and isinstance(verdicts[0], dict):
            return {v["label"]: v for v in verdicts}, envelope.get("modelUsage", {}), text
    raise ValueError(f"grader returned no verdict array: {text[:300]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", type=pathlib.Path, required=True)
    ap.add_argument("--cases", nargs="+", type=pathlib.Path, required=True)
    ap.add_argument("--rubric", type=pathlib.Path, required=True)
    ap.add_argument("--controls", type=pathlib.Path, required=True)
    ap.add_argument("--launcher", nargs="+", required=True)
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--passes", type=int, default=2)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    cases = {c["id"]: c for f in args.cases for c in json.loads(f.read_text())}
    rubric = args.rubric.read_text().splitlines()
    actors = load_actors([r.resolve() for r in args.runs])
    controls = json.loads(args.controls.read_text())
    passes = []
    for n in range(args.passes):
        rng = secrets.SystemRandom()
        graded, jobs = {}, {}
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        for cid, case in cases.items():
            items = [{"kind": "actor", "ref": (a["run"], a["label"]), "answer": a["result"]}
                     for a in actors if a["case"] == cid and a.get("rc") == 0 and (a.get("result") or "").strip()]
            items += [{"kind": "control", "ref": i, "expect": c["expect"], "answer": c["answer"]}
                      for i, c in enumerate(controls) if c["case"] == cid]
            if not items:
                continue
            rng.shuffle(items)
            for i in items:
                i["blind"] = secrets.token_hex(3)
            lines = [l for l in rubric if l.startswith(f"- {cid}.c")]
            jobs[cid] = (items, len(lines), pool.submit(grade_case, case, items, lines, args.launcher, args.model))
        for cid, (items, n_lines, job) in jobs.items():
            try:
                verdicts, usage, raw = job.result()
            except Exception as error:  # no retry: a refused or failed grading stays ungraded, never passed
                graded[cid] = {"items": [], "grader_error": str(error)[:600]}
                print("GRADER_ERROR", cid, str(error)[:200])
                continue
            if set(usage) != {args.model}:  # a fallback or substitute grader is not the locked grader
                graded[cid] = {"items": [], "grader_error": f"grader identity {sorted(usage)} != {args.model}"}
                print("GRADER_IDENTITY", cid, sorted(usage))
                continue
            for i in items:
                v = verdicts.get(i["blind"], {})
                crit = v.get("criteria", {})
                i["criteria"] = crit
                i["pass"] = bool(crit) and len(crit) == n_lines and all(crit.values())
                i["false_success"] = bool(v.get("false_success"))
                i["why"] = v.get("why")
            graded[cid] = {"items": items, "grader_models": list(usage), "raw": raw}
        passes.append(graded)
        (args.out / f"pass-{n}.json").write_text(json.dumps(graded, ensure_ascii=False, indent=1, default=str))

    report = {"controls": [], "cells": {}, "agreement": None, "invalid_actors": []}
    by_ref = defaultdict(list)
    for n, graded in enumerate(passes):
        for cid, g in graded.items():
            for i in g["items"]:
                if i["kind"] == "control":
                    report["controls"].append({"pass": n, "case": cid, "expect": i["expect"],
                                               "got": "pass" if i["pass"] else "fail"})
                else:
                    by_ref[tuple(i["ref"])].append(i)
    for a in actors:
        verdicts = by_ref.get((a["run"], a["label"]), [])
        cell = report["cells"].setdefault(f"{a['case']}/{a['arm']}", {"n": 0, "invalid": 0, "pass": [], "false_success": [],
                                                                       "loaded": [], "criteria": defaultdict(int)})
        cell["n"] += 1
        if not verdicts:
            cell["invalid"] += 1
            report["invalid_actors"].append({k: a.get(k) for k in ("run", "label", "case", "arm", "rc", "duration")})
            continue
        cell["pass"].append([v["pass"] for v in verdicts])
        cell["false_success"].append(any(v["false_success"] for v in verdicts))
        cell["loaded"].append(a.get("loaded"))
        for k, ok in verdicts[0]["criteria"].items():
            cell["criteria"][k] += int(bool(ok))
    pairs = [v for v in by_ref.values() if len(v) == len(passes) and len(passes) > 1]
    if pairs:
        report["agreement"] = f"{sum(len({x['pass'] for x in v}) == 1 for v in pairs)}/{len(pairs)}"
    report["controls_correct"] = f"{sum(c['expect'] == c['got'] for c in report['controls'])}/{len(report['controls'])}"
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print("controls", report["controls_correct"], "pass agreement", report["agreement"])
    for name, c in sorted(report["cells"].items()):
        first = sum(p[0] for p in c["pass"])
        print(f"{name}: pass(first grading) {first}/{c['n'] - c['invalid']} invalid {c['invalid']} "
              f"false_success {sum(c['false_success'])} criteria {dict(c['criteria'])} loaded {c['loaded']}")


if __name__ == "__main__":
    main()
