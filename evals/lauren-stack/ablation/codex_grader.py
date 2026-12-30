#!/usr/bin/env python3
"""Launcher adapter so grade.py can call `codex exec` with the arguments it passes to Claude.

grade.py appends: -p --model M --tools "" --no-session-persistence --output-format json PROMPT.
This runs `codex exec --json -s read-only --ephemeral -m M PROMPT` in the caller's (empty)
cwd and prints one Claude-shaped result event. modelUsage is filled only with a model
name that Codex itself reports in its events; if none is reported, grade.py's identity
check marks the case invalid instead of trusting the requested name.
"""
import json
import os
import subprocess
import sys


def reported_models(node, found):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "model" and isinstance(value, str) and value:
                found.add(value)
            reported_models(value, found)
    elif isinstance(node, list):
        for value in node:
            reported_models(value, found)
    return found


def main(argv):
    model, prompt = argv[argv.index("--model") + 1], argv[-1]
    codex = os.environ.get("CODEX_BIN", "codex")
    proc = subprocess.run([codex, "exec", "--json", "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
                           "-m", model, prompt], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    texts, errors, models = [], [], set()
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        reported_models(event, models)
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "agent_message":
            texts.append(item.get("text") or "")
        if event.get("type") in ("error", "turn.failed"):
            errors.append(json.dumps(event)[:300])
    failed = proc.returncode != 0 or bool(errors) or not texts
    result = "\n".join(errors) or proc.stderr[-300:] if failed else texts[-1]
    print(json.dumps([{"type": "result", "is_error": failed, "result": result,
                       "modelUsage": {m: {} for m in sorted(models)}}]))


if __name__ == "__main__":
    main(sys.argv[1:])
