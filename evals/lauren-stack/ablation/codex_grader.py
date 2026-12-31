#!/usr/bin/env python3
"""Launcher adapter so grade.py can call `codex exec` with the arguments it passes to Claude.

grade.py appends: -p --model M --tools "" --no-session-persistence --output-format json PROMPT.
This runs `codex exec -s read-only --ephemeral -m M -o FILE PROMPT` in the caller's (empty) cwd
and prints one Claude-shaped result event. Codex's --json events carry no model name, so
modelUsage comes from the `model:` line of Codex's own startup header. That is the model the
client sent, not a server attestation; with no such line, grade.py marks the case invalid.
"""
import json
import os
import re
import subprocess
import sys
import tempfile


def main(argv):
    model, prompt = argv[argv.index("--model") + 1], argv[-1]
    codex = os.environ.get("CODEX_BIN", "codex")
    with tempfile.TemporaryDirectory() as tmp:
        last = os.path.join(tmp, "last.txt")
        proc = subprocess.run([codex, "exec", "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
                               "-m", model, "-o", last, prompt],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        text = open(last).read() if os.path.exists(last) else ""
    header = re.search(r"^model: (\S+)$", proc.stderr, re.M)
    failed = proc.returncode != 0 or not text.strip()
    print(json.dumps([{"type": "result", "is_error": failed,
                       "result": proc.stderr[-300:] if failed else text,
                       "modelUsage": {header.group(1): {}} if header else {}}]))


if __name__ == "__main__":
    main(sys.argv[1:])
