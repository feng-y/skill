"""Range replay for session-status: two real pushes, one audit clone stopped at the first push.

usage: run.py BASE_REF NEXT_REF OUT_SAMPLES.json [blocks]

Each case x arm x rep builds its own bare remote and work clone. The work clone pushes twice for real (the receipts
go into the transcript verbatim). Push 2 carries an own-middle commit on the file push 1 changed plus a tip commit on
another file. A separate audit clone stays at push 1 and the
arm's full skills/session-status, archived into an empty HOME, runs `scripts/reconstruct.py --current --check`.
  own     Claude transcript form, nothing else happens on the remote.
  revert  Codex transcript form, after push 2 someone else reverts own-middle on the remote (subject has external-revert).
  blocks  Same external revert with host notifications and typed Codex tool outputs.
Same rep number means same input for both arms. Output is blind_grade.py's samples.json: label base-N / next-N, text
is the real stdout with temp paths normalized, tree is `.github/check_skills.py --digest session-status` of the arm.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FIRST, SECOND = "补齐导出", "整理笔记"
CASES = ("own", "revert")
EDITS = {  # commit subject, file, appended line
    "first": ("补齐导出: 支持表头", "export.py", "# header"),
    "mid": ("own-middle", "export.py", "# empty rows"),
    "tip": ("整理笔记", "notes.md", "- 已整理"),
}


def sh(*cmd, cwd=None, env=None):
    proc = subprocess.run(
        cmd, check=False, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if proc.returncode:
        sys.exit(f"{' '.join(cmd)} failed:\n{proc.stdout}")
    return proc.stdout.strip()


def git_env(home, rep, who="own"):
    date = f"2026-12-30T0{rep}:00:00+0000"
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "TMPDIR": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": who,
        "GIT_AUTHOR_EMAIL": f"{who}@example.com",
        "GIT_COMMITTER_NAME": who,
        "GIT_COMMITTER_EMAIL": f"{who}@example.com",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
    }


def commit(repo, env, key):
    subject, name, line = EDITS[key]
    with open(repo / name, "a") as f:
        f.write(line + "\n")
    sh("git", "commit", "-qam", subject, cwd=repo, env=env)
    return sh("git", "rev-parse", "HEAD", cwd=repo, env=env)


def transcript(case, home, repo, receipts, session):
    """Claude form (own) or Codex form (revert), each push command followed by its real receipt."""
    events = []
    if case == "own":
        path = home / ".claude" / "projects" / "-work" / f"{session}.jsonl"

        def line(kind, content):
            return {
                "type": kind,
                "cwd": str(repo),
                "timestamp": "2026-12-30T06:41:00Z",
                "message": {"role": kind, "content": content},
            }

        for n, (ask, receipt) in enumerate(zip((FIRST, SECOND), receipts)):
            events += [
                line("user", ask),
                line(
                    "assistant",
                    [
                        {
                            "type": "tool_use",
                            "id": f"t{n}",
                            "name": "Bash",
                            "input": {"command": "git push origin main"},
                        }
                    ],
                ),
                line("user", [{"type": "tool_result", "tool_use_id": f"t{n}", "content": receipt}]),
            ]
    else:
        path = home / ".codex" / "sessions" / "2026" / "12" / "30" / f"rollout-2026-12-30T06-41-00-{session}.jsonl"

        def item(payload):
            return {"type": "response_item", "timestamp": "2026-12-30T06:41:00Z", "payload": payload}

        for n, (ask, receipt) in enumerate(zip((FIRST, SECOND), receipts)):
            if case == "blocks":
                if n:
                    for text in ('<subagent_notification>{"agent_path":"a","status":{"completed":"ok"}}</subagent_notification>',
                                 '<skill><name>demo</name><path>/work/demo/SKILL.md</path>demo</skill>'):
                        events.append(item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}))
                    receipt = json.dumps({"output": receipt, "exit_code": 0})
                receipt = [{"type": "input_text", "text": receipt}]
            events += [
                item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": ask}]}),
                item(
                    {
                        "type": "function_call",
                        "call_id": f"c{n}",
                        "arguments": json.dumps({"cmd": "git push origin main", "workdir": str(repo)}),
                    }
                ),
                item({"type": "function_call_output", "call_id": f"c{n}", "output": receipt}),
            ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n")


def build(case, rep, root, skill_dir, tag):
    """Returns (home, repo, env) after the pushes; the clone stops at push 1."""
    home, remote, repo = root / "home", root / "remote.git", root / "repo"
    home.mkdir()
    env = git_env(home, rep)
    sh("git", "init", "-q", "--bare", "-b", "main", str(remote), env=env)
    sh("git", "init", "-q", "-b", "main", str(repo), env=env)
    for name in ("export.py", "notes.md"):
        (repo / name).write_text(f"# {name}\n")
    sh("git", "add", ".", cwd=repo, env=env)
    sh("git", "commit", "-qm", "base", cwd=repo, env=env)
    sh("git", "remote", "add", "origin", str(remote), cwd=repo, env=env)
    sh("git", "push", "-q", "origin", "main", cwd=repo, env=env)
    commit(repo, env, "first")
    receipt1 = sh("git", "push", "origin", "main", cwd=repo, env=env)
    audit = root / "audit"
    sh("git", "clone", "-q", str(remote), str(audit), env=env)
    mid = commit(repo, env, "mid")
    commit(repo, env, "tip")
    receipt2 = sh("git", "push", "origin", "main", cwd=repo, env=env)
    assert all(re.search(r"\b[0-9a-f]{7,}\.\.[0-9a-f]{7,}\s+main -> main", r) for r in (receipt1, receipt2)), (
        "not a range push"
    )
    if case in ("revert", "blocks"):
        other = root / "external"
        sh("git", "clone", "-q", str(remote), str(other), env=env)
        other_env = git_env(home, rep, "external")
        sh("git", "revert", "--no-edit", mid, cwd=other, env=other_env)
        sh("git", "commit", "-q", "--amend", "-m", "external-revert", cwd=other, env=other_env)
        sh("git", "push", "-q", "origin", "main", cwd=other, env=other_env)
    session = f"00000000-0000-4000-8000-{tag:012d}"
    transcript(case, home, audit, (receipt1, receipt2), session)
    shutil.copytree(skill_dir, home / ".agents" / "skills" / "session-status")
    run_env = {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "TMPDIR": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "CLAUDE_CODE_SESSION_ID" if case == "own" else "CODEX_THREAD_ID": session,
    }
    return home, audit, run_env


def archive(repo, ref, paths, dest):
    dest.mkdir(parents=True)
    tar = subprocess.run(
        ["git", "-C", str(repo), "archive", ref, *paths], stdout=subprocess.PIPE, check=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=tar, check=True)


def main(base, head, output, *cases):
    cases = cases or CASES
    repo_root = Path(__file__).resolve().parents[3]
    with tempfile.TemporaryDirectory(prefix="range-") as tmp:
        work = Path(tmp)
        stages, samples, tag = {}, [], 0
        for arm, ref in (("base", base), ("next", head)):
            stage = work / f"stage-{arm}"
            archive(repo_root, ref, [".github/check_skills.py", "skills/session-status"], stage)
            tree = sh(sys.executable, ".github/check_skills.py", "--digest", "session-status", cwd=stage)
            stages[arm] = (stage / "skills" / "session-status", tree)
        for case in cases:
            for rep in range(1, 3 + 1):
                for arm in ("base", "next"):
                    tag += 1
                    root = work / f"{case}-{arm}-{rep}"
                    root.mkdir()
                    skill_dir, tree = stages[arm]
                    home, repo, env = build(case, rep, root, skill_dir, tag)
                    skill = home / ".agents" / "skills" / "session-status"
                    text = sh(sys.executable, "scripts/reconstruct.py", "--current", "--check", cwd=skill, env=env)
                    text = text.replace(str(repo), "/work/repo").replace(str(root), "/tmp/run")
                    samples.append(
                        {
                            "label": f"{arm}-{cases.index(case) * 3 + rep}",
                            "case": case,
                            "text": text,
                            "tree": tree,
                        }
                    )
        Path(output).write_text(json.dumps(samples, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
