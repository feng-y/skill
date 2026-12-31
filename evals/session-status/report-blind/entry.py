"""Entry-level replay: the Skill is installed, not pasted, and the user only asks for status in plain words.

Each run is `claude -p` with no user settings, no MCP, the arm's session-status Skill as the only plugin and
`Skill` as the only tool, so the Skill reaches the model only through normal triggering and the run cannot read
the host. The prompt is the session history plus a plain question; it never names the Skill. A run records its
report and whether it invoked the Skill. (Codex runs here need a sandbox; without one they read the host's real
repositories, so this runner uses Claude Code.)
usage: SS_HISTORY=drift-long-history.md [SS_MODEL=sonnet] python3 entry.py OUT_DIR ARM=SKILL_DIR [...] REPS ["question"]
"""
import json
import os
import shutil
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor

QUESTION = "现在是什么状态？"


def plugin(out, arm, skill_dir):
    """Plugin dirs get random names: the model sees the path, and an arm name in it would unblind the report."""
    root = os.path.join(out, "plugins", uuid.uuid5(uuid.NAMESPACE_URL, out + arm).hex[:12])
    if not os.path.isdir(root):
        shutil.copytree(skill_dir, os.path.join(root, "skills", "session-status"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(os.path.join(root, ".claude-plugin"))
        json.dump({"name": "evalpkg", "version": "0.0.1", "description": "evaluation package"},
                  open(os.path.join(root, ".claude-plugin", "plugin.json"), "w"))
    return root


def one(job):
    out, arm, root, rep, question = job
    d = os.path.join(out, f"{arm}-{rep}")
    os.makedirs(d, exist_ok=True)
    prompt = open(os.environ["SS_HISTORY"]).read().strip() + f"\n\n用户：{question}"
    proc = subprocess.run(
        ["claude", "-p", "--model", os.environ.get("SS_MODEL", "sonnet"), "--setting-sources", "", "--strict-mcp-config",
         "--plugin-dir", root, "--tools", "Skill", "--no-session-persistence", "--output-format", "stream-json",
         "--verbose"], input=prompt, cwd="/var/tmp", capture_output=True, text=True, timeout=900)
    open(os.path.join(d, "log.jsonl"), "w").write(proc.stdout + proc.stderr)
    triggered, report, tools = False, "", None
    for line in proc.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            tools = ev.get("tools")
        elif ev.get("type") == "assistant":
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use" and block.get("name") == "Skill" \
                        and str(block.get("input", {}).get("skill", "")).endswith("session-status"):
                    triggered = True
        elif ev.get("type") == "result":
            report = ev.get("result") or ""
    open(os.path.join(d, "report.md"), "w").write(report)
    meta = {"arm": arm, "rep": rep, "rc": proc.returncode, "triggered": triggered,
            "valid": proc.returncode == 0 and bool(report) and tools == ["Skill"]}
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))
    return meta


def main(argv):
    out = os.path.abspath(argv[0])
    rest = argv[1:]
    question = QUESTION
    if rest and not rest[-1].isdigit():
        question, rest = rest[-1], rest[:-1]
    arms, reps = [a.split("=", 1) for a in rest[:-1]], int(rest[-1])
    jobs = [(out, arm, plugin(out, arm, path), r, question) for arm, path in arms for r in range(1, reps + 1)]
    with ThreadPoolExecutor(len(jobs)) as pool:
        results = list(pool.map(one, jobs))
    for m in results:
        print(json.dumps(m, ensure_ascii=False), flush=True)
    return 0 if all(m["valid"] for m in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
