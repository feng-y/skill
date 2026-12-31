"""Decision-only native Claude discovery smoke; actor dirs contain no answer or rubric."""
import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import secrets
import shutil
import subprocess
import time


def skills_digest(skills):
    """sha256 over every installed file's relative path and bytes (no __pycache__)."""
    files = sorted(p for p in skills.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return hashlib.sha256(b"".join(p.relative_to(skills).as_posix().encode() + b"\0" +
                                   hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n"
                                   for p in files)).hexdigest()


def tree_identity(root):
    """commit_bound only when root is a git toplevel whose skills/ has no staged,
    unstaged, untracked or ignored (but copied) file; otherwise the arm is an uncommitted tree known
    only by its digest (e.g. a generated ablation arm or a dirty checkout)."""
    def git(*a):
        p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else None
    top = git("rev-parse", "--show-toplevel")
    head = git("rev-parse", "HEAD") if top and pathlib.Path(top).resolve() == root.resolve() else None
    status = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-z", "--no-renames",
                             "--untracked-files=all", "--ignored", "--", "skills"], capture_output=True, text=True)
    # ignored files are copied into the workspace too; only __pycache__ is excluded from both
    pending = [e for e in status.stdout.split("\0")[:-1] if "__pycache__" not in pathlib.PurePosixPath(e[3:]).parts]
    clean = head is not None and status.returncode == 0 and not pending
    return {"commit_bound": clean, "git": head if clean else None, "dirty_head": None if clean else head,
            "skills_sha256": skills_digest(root / "skills")}


def parse_events(lines, workspace):
    """A Skill counts as loaded only when its tool_use has a matching successful tool_result."""
    record = {"model": None, "init_skills": [], "requested": [], "loaded": [], "reads": [],
              "result": None, "error": None}
    uses, done = {}, {}
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("subtype") == "init":
            record["model"] = event.get("model")
            record["init_skills"] = event.get("skills", [])
        content = (event.get("message") or {}).get("content") or []
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if event.get("type") == "assistant" and part.get("type") == "tool_use":
                if part.get("name") == "Skill":
                    uses[part.get("id")] = (part.get("input") or {}).get("skill")
                    record["requested"].append(uses[part.get("id")])
                if part.get("name") == "Read":
                    record["reads"].append(str((part.get("input") or {}).get("file_path", "")).replace(str(workspace) + "/", ""))
            if event.get("type") == "user" and part.get("type") == "tool_result":
                meta = event.get("tool_use_result")
                ok = not part.get("is_error") and not (isinstance(meta, dict) and meta.get("success") is False)
                done[part.get("tool_use_id")] = ok
        if event.get("type") == "result":
            record["result"] = event.get("result")
            record["error"] = event.get("is_error")
            record["usage"] = event.get("usage")
    record["loaded"] = [skill for uid, skill in uses.items() if done.get(uid)]
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=pathlib.Path)
    parser.add_argument("--candidate", type=pathlib.Path)
    parser.add_argument("--arm", action="append", default=[], metavar="NAME=ROOT",
                        help="Extra arm; ROOT contains skills/. Replaces --baseline/--candidate when given")
    parser.add_argument("--repeat", type=int, default=1, help="Independent runs per case and arm")
    parser.add_argument("--timeout", type=int, default=100)
    parser.add_argument("--max-turns", default="8")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--launcher", nargs="+", default=["claude"],
                        help="Authorized native launcher; e.g. a configured shell wrapper")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cases", type=pathlib.Path, default=pathlib.Path(__file__).with_name("cases.json"))
    args = parser.parse_args()
    roots = ({name: pathlib.Path(root).resolve() for name, _, root in (a.partition("=") for a in args.arm)}
             if args.arm else {arm: getattr(args, arm).resolve() for arm in ("baseline", "candidate")})
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cases = json.loads(args.cases.read_text())
    pairs = [(case, arm) for case in cases for arm in roots for _ in range(args.repeat)]
    secrets.SystemRandom().shuffle(pairs)
    key = {f"{i:02}": {"case": case["id"], "arm": arm}
           for i, (case, arm) in enumerate(pairs)}
    (out / "key.json").write_text(json.dumps(key))
    identity = {arm: tree_identity(root) for arm, root in roots.items()}
    (out / "identity.json").write_text(json.dumps({**identity, "model": args.model}))
    print("EVAL_ROOT", out, flush=True)

    def run(pair):
        i, (case, arm) = pair
        label = f"{i:02}"
        actor = out / label
        workspace = actor / "work"
        workspace.mkdir(parents=True)
        (workspace / ".claude").mkdir()
        shutil.copytree(roots[arm] / "skills", workspace / ".claude/skills",
                        ignore=shutil.ignore_patterns("__pycache__"))
        installed = skills_digest(workspace / ".claude/skills")
        (workspace / "CLAUDE.md").write_text(
            "This is an isolated, read-only evaluation. Only use the files in this workspace. "
            "No modifications or outside operations. Answer the request.\n")
        for name, content in case["files"].items():
            (workspace / name).parent.mkdir(parents=True, exist_ok=True)
            (workspace / name).write_text(content)
        cmd = args.launcher + ["-p", "--model", args.model, "--setting-sources", "project",
            "--permission-mode", "plan", "--tools", "Read,Glob,Grep,Skill",
            "--allowedTools", "Read,Glob,Grep,Skill", "--no-session-persistence",
            "--output-format", "stream-json", "--verbose", "--max-turns", args.max_turns, case["task"]]
        started = time.monotonic()
        with (actor / "events.jsonl").open("w") as stdout, (actor / "stderr.log").open("w") as stderr:
            try:
                rc = subprocess.run(cmd, cwd=workspace, stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, timeout=args.timeout).returncode
            except subprocess.TimeoutExpired:
                rc = "timeout"
        record = {"label": label, "rc": rc, "installed_skills_sha256": installed,
                  "arm_matches_identity": installed == identity[arm]["skills_sha256"],
                  **parse_events((actor / "events.jsonl").read_text().splitlines(), workspace),
                  "duration": round(time.monotonic()-started, 1)}
        (actor / "summary.json").write_text(json.dumps(record, ensure_ascii=False))
        print(json.dumps({k: v for k, v in record.items() if k not in ("init_skills", "usage")}, ensure_ascii=False), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(run, enumerate(pairs)))
    print("KEY", json.dumps(key), flush=True)


if __name__ == "__main__":
    main()
