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
The row binds a recorded outcome to the exact candidate; reviewers still check the
results file behind it.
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
        bad = (not isinstance(row, dict) or set(row) != set(FIELDS)
               or any(allowed and row[k] not in allowed for k, allowed in FIELDS.items())
               or not all(isinstance(row[k], str) and row[k] for k in FIELDS))
        if bad:
            errors.append(f"{MANIFEST}:{n}: needs exactly {sorted(FIELDS)} with allowed values")
        elif not committed(row["results"]):
            errors.append(f"{MANIFEST}:{n}: results {row['results']} must be a repo-relative file committed at HEAD")
        else:
            rows.append(row)
    return rows, errors


def check_evidence(base):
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
        elif not any(r["decision"] == "adopt" and r["controls"] == "pass" and r["blind"] == "complete"
                     for r in matches):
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
