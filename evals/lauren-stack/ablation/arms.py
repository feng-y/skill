#!/usr/bin/env python3
"""Build ablation arms of skills/ for the "existing rule not followed" discriminator.

full: current tree. removed: every statement of the rule deleted. condensed: the
rule kept once, in Design Principles' SKILL.md, all duplicates deleted.
none: no Skills. Each edit must match exactly once, so a drifted source fails
closed instead of silently producing an unablated arm.
"""
import argparse
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FEEDBACK = "已有约定未执行就记录实际漏执行，不补同义规则。"
PENDING = "已有规定但未执行时，引用该条款并写 `pending`，不建议补同义规则；否则写 "
LEARN_CLASS = "、已有约定未执行"
LEARN_WIRING = "原来已有规则未被执行，优先修接线或测真实触发，别重复补 Prompt。"
DUPLICATES = ([(f"skills/{s}/SKILL.md", FEEDBACK, "") for s in ("northstar", "project-goals", "empirical-research")]
              + [(f"skills/{s}/SKILL.md", PENDING, "写 ") for s in ("verify", "eval", "inoculate")]
              + [("skills/design-principles/references/learn-and-enforce.md", LEARN_WIRING, "")])
ARMS = {
    "full": [],
    "condensed": DUPLICATES,
    "removed": DUPLICATES + [("skills/design-principles/SKILL.md", FEEDBACK, ""),
                             ("skills/design-principles/references/learn-and-enforce.md", LEARN_CLASS, "")],
}


def build(out):
    for arm, edits in ARMS.items():
        root = out / arm
        shutil.copytree(REPO / "skills", root / "skills", ignore=shutil.ignore_patterns("__pycache__"))
        for rel, old, new in edits:
            path = root / rel
            text = path.read_text()
            if text.count(old) != 1:
                sys.exit(f"{arm}: expected exactly one match in {rel}: {old}")
            path.write_text(text.replace(old, new))
    (out / "none" / "skills").mkdir(parents=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    build(ap.parse_args().out.resolve())
