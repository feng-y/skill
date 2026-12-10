#!/usr/bin/env python3
"""Convert standard weekly-report Markdown headings and lists into plain text."""

import argparse
import re
import sys
from pathlib import Path


def render(source: str) -> str:
    lines = []
    for line in source.splitlines():
        if re.match(r"^\s*(?:```|~~~)", line):
            raise ValueError("Expected the report body, not a fenced Markdown block")
        heading = re.match(r"^ {0,3}#{1,6}[ \t]+(.+)$", line)
        if heading:
            lines.append(heading.group(1))
            continue
        lines.append(re.sub(r"^(\s*)[-+*][ \t]+", r"\1• ", line))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        sys.stdout.write(render(args.report.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
