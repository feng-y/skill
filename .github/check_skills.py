#!/usr/bin/env python3
"""Repository gate for Skill surfaces. Stdlib only; run from the repo root.

static (always): every skills/*/SKILL.md has frontmatter name == directory and a
description; the README entry table lists exactly the installed Skills; relative
Markdown links (and heading anchors) in current-truth documents resolve.

--base REF: every Skill whose files changed since REF needs a row in
evals/skill-evidence.jsonl for its exact current tree digest with decision adopt,
controls pass and blind complete, pointing at an existing results file.
Removing or renaming a top-level Skill (AGENTS.md breaking migration) also
requires a CHANGELOG.md change.
An adopt row must also name its blind_grade.py artifacts (proof); the outcome is
recomputed from them, and their rubric must already be on the base.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
CURRENT_DOCS = ["README.md", "AGENTS.md", "CLAUDE.md", "evals/feedback/LEDGER.md",
                "evals/harness/README.md", "evals/decision-loop-v3/README.md"]
CURRENT_GLOBS = ["skills/*/SKILL.md", "skills/*/references/*.md", "evals/lauren-stack/**/*.md"]
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)|^\s{0,3}\[[^\]]+\]:\s*<?([^>\s]+)>?", re.M)


FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)


def entry_table(text):
    """The first contiguous Markdown table that links a Skill; other tables do not count."""
    block = []
    for line in FENCE.sub("", text).splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        if any(re.search(r"\]\(skills/[^/]+/SKILL\.md\)", l) for l in block):
            return "\n".join(block)
        block = []
    return ""


def skills():
    return sorted(p.parent.name for p in ROOT.glob("skills/*/SKILL.md"))


def frontmatter(path):
    text = path.read_text()
    if not text.startswith("---\n") or "\n---" not in text[4:]:
        return {}
    block = text[4:text.index("\n---", 4)]
    return {k.strip(): v.strip().strip('"') for k, _, v in
            (line.partition(":") for line in block.splitlines()) if _}


def anchors(path):
    out = set()
    for line in path.read_text().splitlines():
        m = re.match(r"#+\s+(.*)", line)
        if m:
            slug = re.sub(r"[^\w\- ]", "", m.group(1).strip().lower()).replace(" ", "-")
            out.add(slug)
    return out


def check_static():
    errors = []
    names = skills()
    for name in names:
        meta = frontmatter(ROOT / "skills" / name / "SKILL.md")
        if meta.get("name") != name or not meta.get("description"):
            errors.append(f"skills/{name}/SKILL.md: frontmatter needs name: {name} and a description")
    listed = set(re.findall(r"\]\(skills/([^/]+)/SKILL\.md\)", entry_table((ROOT / "README.md").read_text())))
    if listed != set(names):
        errors.append(f"README.md entry table {sorted(listed)} != installed skills {names}")
    docs = [ROOT / d for d in CURRENT_DOCS if (ROOT / d).is_file()]
    docs += [p for g in CURRENT_GLOBS for p in ROOT.glob(g)]
    for doc in docs:
        for target in (a or b for a, b in LINK.findall(FENCE.sub("", doc.read_text()))):
            if re.match(r"[a-z]+:", target) or target.startswith("#") and not target[1:]:
                continue
            file, _, anchor = target.partition("#")
            dest = (doc.parent / file).resolve() if file else doc
            rel = doc.relative_to(ROOT)
            if not dest.exists():
                errors.append(f"{rel}: broken link {target}")
            elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                errors.append(f"{rel}: missing anchor {target}")
    return errors


def digest(name):
    root = ROOT / "skills" / name
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(p.relative_to(root).as_posix().encode() + b"\0" +
                     hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n")
    return h.hexdigest()[:16]


MANIFEST = "evals/skill-evidence.jsonl"
FIELDS = {"skill": None, "tree": None, "decision": {"adopt", "reject", "inconclusive"},
          "controls": {"pass", "fail", "missing"}, "blind": {"complete", "incomplete", "invalid"}, "results": None}


def committed(rel):
    """A repo-relative regular file (not a directory or symlink) committed at HEAD."""
    path = Path(rel)
    if path.is_absolute() or ".." in path.parts:
        return False
    entry = subprocess.run(["git", "ls-tree", "HEAD", "--", path.as_posix()], cwd=ROOT,
                           capture_output=True, text=True).stdout.split()
    return len(entry) >= 3 and entry[0] in ("100644", "100755") and entry[1] == "blob"


def load_manifest(errors):
    """One JSON object per line with exactly FIELDS; any malformed row fails the gate."""
    path, rows = ROOT / MANIFEST, []
    for n, line in enumerate(path.read_text().splitlines() if path.exists() else [], 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            errors.append(f"{MANIFEST}:{n}: not JSON")
            continue
        proof = row.pop("proof", None) if isinstance(row, dict) else None
        bad = (not isinstance(row, dict) or set(row) != set(FIELDS)
               or proof is not None and not (isinstance(proof, dict) and set(proof) == {"tag", "baseline", "candidate"}
                                             and all(isinstance(v, str) and v for v in proof.values()))
               or any(allowed and row[k] not in allowed for k, allowed in FIELDS.items())
               or not all(isinstance(row[k], str) and row[k] for k in FIELDS))
        if bad:
            errors.append(f"{MANIFEST}:{n}: needs exactly {sorted(FIELDS)} with allowed values")
        elif not committed(row["results"]):
            errors.append(f"{MANIFEST}:{n}: results {row['results']} must be a repo-relative file committed at HEAD")
        else:
            rows.append({**row, "proof": proof})
    return rows, errors


def recompute(proof, tree, base):
    """Why the committed blind_grade.py artifacts do not support adopting `tree`; None if they do.

    Reads <tag>-config.json (rubric and controls), -samples.json, -key.json and -verdicts.jsonl
    at HEAD. This rejects a claim its own artifacts contradict; it cannot detect forged artifacts.
    """
    def show(ref, part):
        return subprocess.run(["git", "show", f"{ref}:{proof['tag']}-{part}"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout
    try:
        rubric = show("HEAD", "config.json")
        samples, key = json.loads(show("HEAD", "samples.json")), json.loads(show("HEAD", "key.json"))
        verdicts = [json.loads(line) for line in show("HEAD", "verdicts.jsonl").splitlines()]
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return f"grading artifacts {proof['tag']}-* are missing or not JSON at HEAD"
    try:
        if show(base, "config.json") != rubric:
            raise ValueError
    except (subprocess.CalledProcessError, ValueError):
        return "the rubric must already be on the base unchanged; land rubric edits in an earlier change"
    config, by_label = json.loads(rubric), {s["label"]: s for s in samples}
    controls = {f"CTRL:{c}:{n}": (c, ctl["expect"]) for c, v in config.items() for n, ctl in enumerate(v["controls"])}
    if len(by_label) != len(samples) or sorted(key.values()) != sorted([*by_label, *controls]):
        return "key does not match the samples and controls one to one"
    models = {v["model"] for v in verdicts}
    if len(models) < 2:
        return "needs at least 2 graders"
    if sorted((v["model"], v["id"]) for v in verdicts) != sorted((m, i) for m in models for i in key):
        return "needs exactly one verdict per grader and item"

    arms = {proof["baseline"]: {}, proof["candidate"]: {}}
    for v in verdicts:
        label, got = key[v["id"]], v["verdict"]
        case = controls[label][0] if label in controls else by_label[label]["case"]
        items = config[case]["items"]
        if not isinstance(got, dict) or set(got) != {*items, "note"} or any(type(got[k]) is not bool for k in items):
            return f"malformed verdict for {label}"
        if label in controls:
            if any(got[k] != want for k, want in controls[label][1].items()):
                return f"control {label} misjudged by {v['model']}"
            continue
        arm = label.rsplit("-", 1)[0]
        if arm == proof["candidate"] and by_label[label].get("tree") != tree:
            return f"sample {label} was not run on tree {tree}"
        if arm in arms:
            for k in items:
                arms[arm].setdefault((case, k), []).append(got[k])
    old, new = arms[proof["baseline"]], arms[proof["candidate"]]
    if not new or old.keys() != new.keys() or min(map(len, [*old.values(), *new.values()])) < 3 * len(models):
        return "baseline and candidate need the same cases with at least 3 runs each"
    for case in {c for c, _ in new}:
        wants = [ctl["expect"] for ctl in config[case]["controls"]]
        if not all({True, False} <= {w.get(k) for w in wants} for k in config[case]["items"]):
            return f"case {case} needs a passing and a failing control for every item"
    worse = [f"{c}.{k}" for c, k in sorted(new) if sum(new[c, k]) * len(old[c, k]) < sum(old[c, k]) * len(new[c, k])]
    return f"candidate regresses on {', '.join(worse)}" if worse else None


def check_evidence(base):
    fork = subprocess.run(["git", "merge-base", base, "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    diff = subprocess.run(["git", "diff", "--name-status", f"{base}...HEAD", "--", "skills/"],
                          capture_output=True, text=True, check=True).stdout.splitlines()
    changed, structural = set(), False
    for line in diff:
        status, *paths = line.split("\t")
        for path in paths:
            parts = path.split("/")
            changed.add(parts[1])
            if parts[2:] == ["SKILL.md"] and status[0] in "DR":
                structural = True
    errors = []
    if structural:
        touched = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD", "--", "CHANGELOG.md"],
                                 capture_output=True, text=True, check=True).stdout.strip()
        if not touched:
            errors.append("a top-level Skill was removed or renamed without a CHANGELOG.md entry")
    rows, errors = load_manifest(errors)
    for name in sorted(changed):
        if not (ROOT / "skills" / name / "SKILL.md").exists():
            continue
        d = digest(name)
        matches = [r for r in rows if r["skill"] == name and r["tree"] == d]
        if not matches:
            errors.append(f"skills/{name} changed; {MANIFEST} has no row for tree {d} "
                          "(missing or stale evidence for this exact candidate)")
            continue
        adopted = [r for r in matches if (r["decision"], r["controls"], r["blind"]) == ("adopt", "pass", "complete")]
        if adopted:
            r = adopted[-1]
            why = recompute(r["proof"], d, fork) if r["proof"] else "adopt needs proof {tag, baseline, candidate}"
            if why:
                errors.append(f"skills/{name} tree {d}: {why}")
        else:
            r = matches[-1]
            errors.append(f"skills/{name} tree {d}: evidence is decision={r['decision']} controls={r['controls']} "
                          f"blind={r['blind']}; needs adopt/pass/complete")
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="git ref to diff Skill changes against")
    ap.add_argument("--digest", metavar="SKILL", help="print the tree digest of one Skill and exit")
    args = ap.parse_args()
    if args.digest:
        print(digest(args.digest))
        return 0
    errors = check_static() + (check_evidence(args.base) if args.base else [])
    for e in errors:
        print("FAIL", e)
    print("OK" if not errors else f"{len(errors)} failure(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
