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


def tree_identity(root):
    """Git HEAD when available, plus a digest of the installed skills/ tree."""
    files = sorted(p for p in (root / "skills").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    digest = hashlib.sha256(b"".join(p.relative_to(root).as_posix().encode() + b"\0" +
                                     hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n" for p in files))
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    return {"git": head.stdout.strip() if head.returncode == 0 else None, "skills_sha256": digest.hexdigest()}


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
        shutil.copytree(roots[arm] / "skills", workspace / ".claude/skills")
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
        record = {"label": label, "rc": rc, "model": None, "init_skills": [],
                  "loaded": [], "reads": [], "result": None, "error": None,
                  "duration": round(time.monotonic()-started, 1)}
        for line in (actor / "events.jsonl").read_text().splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("subtype") == "init":
                record["model"] = event.get("model")
                record["init_skills"] = event.get("skills", [])
            if event.get("type") == "assistant":
                for part in event.get("message", {}).get("content", []):
                    if part.get("type") == "tool_use" and part.get("name") == "Skill":
                        record["loaded"].append(part.get("input", {}).get("skill"))
                    if part.get("type") == "tool_use" and part.get("name") == "Read":
                        record["reads"].append(str(part.get("input", {}).get("file_path", "")).replace(str(workspace)+"/", ""))
            if event.get("type") == "result":
                record["result"] = event.get("result")
                record["error"] = event.get("is_error")
                record["usage"] = event.get("usage")
        (actor / "summary.json").write_text(json.dumps(record, ensure_ascii=False))
        print(json.dumps({k: v for k, v in record.items() if k not in ("init_skills", "usage")}, ensure_ascii=False), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(run, enumerate(pairs)))
    print("KEY", json.dumps(key), flush=True)


if __name__ == "__main__":
    main()
