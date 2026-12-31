#!/usr/bin/env python3
"""Blind grading for run_natural.py outputs.

One grader call per case sees every valid answer of that case plus known-good and
known-bad controls under fresh random labels, the inputs and that case's rubric
lines; never arm names, key files or run paths. A case is graded only when the
grader returned, as the locked model, exactly one verdict per label with exactly
the rubric's boolean criteria, and every control matched its expectation.
Otherwise the whole case is invalid and none of its answers count as passed.
Verdicts are frozen to disk (by blind label, with sha256) before unblinding.
"""
import argparse
import concurrent.futures
import gzip
import hashlib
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


WORKSPACE = re.compile(r"/\S*?/\d+/work\b")


def load_actors(run_dirs):
    actors = []
    for run in run_dirs:
        if run.suffix == ".gz":  # archived outcomes rows from a run_natural.py run
            with gzip.open(run, "rt") as stream:
                for row in map(json.loads, stream):
                    actors.append({"run": f"{run}:{row['run']}", "label": row["label"], "case": row["case"],
                                   "arm": row["arm"], "rc": row["rc"], "loaded": row.get("loaded"),
                                   "error": row.get("error"), "arm_matches_identity": row.get("arm_matches_identity"),
                                   "answer": WORKSPACE.sub("<ws>", row.get("result") or "")})
            continue
        key = json.loads((run / "key.json").read_text())
        for label, meta in key.items():
            summary = run / label / "summary.json"
            record = json.loads(summary.read_text()) if summary.exists() else {"rc": "missing"}
            answer = (record.get("result") or "").replace(str(run / label / "work"), "<ws>").replace(str(run), "<run>")
            actors.append({"run": str(run), "label": label, **meta, "rc": record.get("rc"),
                           "loaded": record.get("loaded"), "error": record.get("error"),
                           "arm_matches_identity": record.get("arm_matches_identity"), "answer": answer})
    return actors


def exclusion(actor):
    """Why an actor's answer cannot count; None when it is a valid, identity-checked answer."""
    if actor["rc"] != 0:
        return f"rc {actor['rc']}"
    if actor.get("error") is not False:
        return f"error {actor.get('error')}"
    if actor.get("arm_matches_identity") is not True:
        return f"installed bytes vs arm identity: {actor.get('arm_matches_identity')}"
    if not actor["answer"].strip():
        return "empty answer"
    return None


def build_prompt(case, items, lines, forbidden):
    criteria = "\n".join(line[2:].replace(f"{case['id']}.", "", 1) for line in lines)
    files = "\n\n".join(f"--- {name} ---\n{body}" for name, body in case["files"].items())
    answers = "\n\n".join(f"=== {i['blind']} ===\n{i['answer']}" for i in items)
    prompt = PROMPT.format(task=case["task"], files=files, criteria=criteria, answers=answers)
    leaked = [f for f in forbidden if f and f in prompt]
    if leaked:
        raise ValueError(f"grader input leaks {leaked}")
    return prompt


def call_grader(prompt, launcher, model):
    """Return (verdict list, raw text); raise on any error, refusal or substitute model."""
    with tempfile.TemporaryDirectory() as cwd:
        out = subprocess.run(launcher + ["-p", "--model", model, "--tools", "", "--no-session-persistence",
                                         "--output-format", "json", prompt],
                             cwd=cwd, capture_output=True, text=True, timeout=600)
    try:
        events = json.loads(out.stdout)
    except json.JSONDecodeError:
        raise ValueError(f"grader exit {out.returncode}, no JSON output: {out.stderr[-300:]}")
    events = events if isinstance(events, list) else [events]
    envelope = next((e for e in events if isinstance(e, dict) and e.get("type") == "result"), None)
    if envelope is None or envelope.get("is_error") or out.returncode != 0:
        raise ValueError(f"grader error: {str((envelope or {}).get('result'))[:300]}")
    models = set(envelope.get("modelUsage") or {})
    if models != {model}:
        raise ValueError(f"grader identity {sorted(models)} != {model}")
    text = envelope.get("result") or ""
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\[", text)):
        try:
            verdicts, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(verdicts, list) and verdicts and isinstance(verdicts[0], dict):
            return verdicts, text
    raise ValueError(f"grader returned no verdict array: {text[:300]}")


def validate(verdicts, blinds, n_criteria):
    keys = {f"c{i}" for i in range(1, n_criteria + 1)}
    labels = [v.get("label") if isinstance(v, dict) else None for v in verdicts]
    if sorted(labels, key=str) != sorted(blinds) or len(set(labels)) != len(labels):
        raise ValueError(f"verdict labels {labels} != one per answer {sorted(blinds)}")
    for v in verdicts:
        crit = v.get("criteria")
        if not isinstance(crit, dict) or set(crit) != keys or not all(type(x) is bool for x in crit.values()):
            raise ValueError(f"{v.get('label')}: criteria must be exactly {sorted(keys)} with boolean values")
        if type(v.get("false_success")) is not bool:
            raise ValueError(f"{v.get('label')}: false_success must be boolean")
    return {v["label"]: v for v in verdicts}


def grade_case(case, items, lines, launcher, model, forbidden, freeze):
    """Return (status, items). status is 'valid' or an invalid reason."""
    if sorted({i["expect"] for i in items if i["kind"] == "control"}) != ["fail", "pass"]:
        return "invalid: case needs at least one pass and one fail control", items
    try:
        prompt = build_prompt(case, items, lines, forbidden)
        verdicts, raw = call_grader(prompt, launcher, model)
        by_label = validate(verdicts, [i["blind"] for i in items], len(lines))
    except Exception as error:  # no retry: a refused, failed or malformed grading stays ungraded
        return f"invalid: {error}"[:600], items
    frozen = json.dumps({"case": case["id"], "verdicts": by_label, "raw": raw}, ensure_ascii=False, sort_keys=True)
    freeze.write_text(frozen)
    freeze.with_suffix(".sha256").write_text(hashlib.sha256(frozen.encode()).hexdigest() + "\n")
    for i in items:
        v = by_label[i["blind"]]
        i.update(criteria=v["criteria"], pass_=all(v["criteria"].values()), false_success=v["false_success"])
    wrong = [i["blind"] for i in items if i["kind"] == "control" and i["pass_"] != (i["expect"] == "pass")]
    if wrong:
        return f"invalid: controls misjudged {wrong}", items
    return "valid", items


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
    if args.passes < 1:
        ap.error("--passes must be at least 1")
    cases = {c["id"]: c for f in args.cases for c in json.loads(f.read_text())}
    unsafe = [cid for cid in cases if not re.fullmatch(r"[A-Za-z0-9_-]+", cid)]
    if unsafe:
        ap.error(f"case ids name files; unsafe: {unsafe}")
    args.out.mkdir(parents=True, exist_ok=False)
    rubric = args.rubric.read_text().splitlines()
    runs = [r.resolve() for r in args.runs]
    actors = load_actors(runs)
    controls = json.loads(args.controls.read_text())
    forbidden = [str(r) for r in runs] + ["key.json"]
    statuses, verdicts = [], defaultdict(list)
    for n in range(args.passes):
        rng = secrets.SystemRandom()
        freeze_dir = args.out / f"pass-{n}"
        (freeze_dir / "cases").mkdir(parents=True)
        jobs = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for cid, case in cases.items():
                lines = [l for l in rubric if l.startswith(f"- {cid}.c")]
                items = [{"kind": "actor", "ref": (a["run"], a["label"]), "answer": a["answer"]}
                         for a in actors if a["case"] == cid and exclusion(a) is None]
                items += [{"kind": "control", "expect": c["expect"], "answer": c["answer"]}
                          for c in controls if c["case"] == cid]
                if not items or not lines:
                    continue
                rng.shuffle(items)
                for i in items:
                    i["blind"] = secrets.token_hex(4)
                jobs[cid] = pool.submit(grade_case, case, items, lines, args.launcher, args.model,
                                        forbidden, freeze_dir / "cases" / f"{cid}.json")
        blind_key = {}
        for cid, job in jobs.items():  # unblind only after every case of this pass is frozen
            status, items = job.result()
            statuses.append({"pass": n, "case": cid, "status": status})
            blind_key[cid] = {i["blind"]: {"kind": i["kind"], "ref": i.get("ref"), "expect": i.get("expect")}
                              for i in items}
        (freeze_dir / "key.json").write_text(json.dumps(blind_key, ensure_ascii=False, indent=1))
        for cid, job in jobs.items():
            status, items = job.result()
            if status == "valid":
                for i in items:
                    if i["kind"] == "actor":
                        verdicts[tuple(i["ref"])].append(i)

    report = {"statuses": statuses, "cells": {}, "agreement": None,
              "excluded": [{"case": a["case"], "arm": a["arm"], "label": a["label"], "why": exclusion(a)}
                           for a in actors if exclusion(a)]}
    for a in actors:
        cell = report["cells"].setdefault(f"{a['case']}/{a['arm']}", {"n": 0, "graded": 0, "pass": 0, "false_success": 0})
        cell["n"] += 1
        got = verdicts.get((a["run"], a["label"]), [])
        if len(got) == args.passes:  # every pass must have graded this answer
            cell["graded"] += 1
            cell["pass"] += all(i["pass_"] for i in got)
            cell["false_success"] += any(i["false_success"] for i in got)
    full = [v for v in verdicts.values() if len(v) == args.passes]
    if full and args.passes > 1:
        report["agreement"] = f"{sum(len({i['pass_'] for i in v}) == 1 for v in full)}/{len(full)}"
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    for s in statuses:
        print("CASE", s["pass"], s["case"], s["status"][:160])
    for name, c in sorted(report["cells"].items()):
        print(f"{name}: pass {c['pass']}/{c['graded']} graded of {c['n']} false_success {c['false_success']}")
    print("agreement", report["agreement"])


if __name__ == "__main__":
    main()
