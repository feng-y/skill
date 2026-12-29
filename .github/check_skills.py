#!/usr/bin/env python3
"""Repository gate for Skill surfaces. Stdlib only; run from the repo root.

static (always): every skills/*/SKILL.md has frontmatter name == directory and a
description; the README entry table lists exactly the installed Skills; relative
Markdown links (and heading anchors) in current-truth documents resolve.

--base REF: every Skill whose files changed since REF must be named, with its
current tree digest, by an `skill-tree <name> <digest>` line somewhere under evals/.
Removing or renaming a top-level Skill (AGENTS.md breaking migration) also
requires a CHANGELOG.md change.
The digest only binds evidence to the exact candidate; reviewers still judge the
evidence itself.
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
CURRENT_DOCS = ["README.md", "AGENTS.md", "CLAUDE.md", "evals/feedback/LEDGER.md",
                "evals/harness/README.md", "evals/decision-loop-v3/README.md"]
CURRENT_GLOBS = ["skills/*/SKILL.md", "skills/*/references/*.md", "evals/lauren-stack/**/*.md"]
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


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
    listed = set(re.findall(r"\]\(skills/([^/]+)/SKILL\.md\)", (ROOT / "README.md").read_text()))
    if listed != set(names):
        errors.append(f"README.md entry table {sorted(listed)} != installed skills {names}")
    docs = [ROOT / d for d in CURRENT_DOCS if (ROOT / d).is_file()]
    docs += [p for g in CURRENT_GLOBS for p in ROOT.glob(g)]
    for doc in docs:
        for target in LINK.findall(doc.read_text()):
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
    corpus = "\n".join(p.read_text(errors="ignore") for p in ROOT.glob("evals/**/*")
                       if p.is_file() and p.suffix in {".md", ".json", ".jsonl", ".txt"})
    for name in sorted(changed):
        if not (ROOT / "skills" / name / "SKILL.md").exists():
            continue
        d = digest(name)
        if f"skill-tree {name} {d}" not in corpus:
            errors.append(f"skills/{name} changed; no evals/ record names `skill-tree {name} {d}` "
                          "(missing or stale evidence for this exact candidate)")
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="git ref to diff Skill changes against")
    ap.add_argument("--digest", metavar="SKILL", help="print the tree digest of one Skill and exit")
    args = ap.parse_args()
    if args.digest:
        print(f"skill-tree {args.digest} {digest(args.digest)}")
        return 0
    errors = check_static() + (check_evidence(args.base) if args.base else [])
    for e in errors:
        print("FAIL", e)
    print("OK" if not errors else f"{len(errors)} failure(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
