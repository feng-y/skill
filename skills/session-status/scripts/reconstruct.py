#!/usr/bin/env python3
"""Rebuild a session's goal skeleton from its raw transcript instead of the current context.

usage: reconstruct.py (TRANSCRIPT.jsonl | --current) [--check]

Prints, from a Claude Code or Codex transcript:
  1. every user turn in order (the goal skeleton; recent side work cannot crowd out the first request),
  2. where the work went over time (repositories touched per quarter of the session),
  3. what was delivered (git pushes, opened MR/PR links).
--check reads each pushed branch live and reports pushes that were later reverted or changed by others.
Stdlib only. Skip rules and --current follow design-principles/scripts/session_turns.py; Skills install
independently, so this script does not import it.
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

NOISE = ("<local-command", "<system-reminder", "<task-notification", "<agent-message", "[SYSTEM NOTIFICATION",
         "Another Claude session sent a message", "<environment_context", "<user_instructions", "<permissions",
         "<recommended_plugins", "<turn_aborted", "<codex_internal_context", "<skills_instructions",
         "<multi_agent_mode", "# AGENTS.md", "Caveat:", "[Image: source:")
COMMAND = re.compile(r"<command-name>(/[^<]+)</command-name>(?:.*?<command-args>([^<]*)</command-args>)?", re.S)
SHELL = re.compile(r"<bash-input>(.*?)</bash-input>", re.S)
PUSH = re.compile(r"^\s+([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})\s+(\S+)\s+->\s+(\S+)", re.M)
NEW_BRANCH = re.compile(r"^\s+\*\s+\[new branch\]\s+(\S+)\s+->\s+(\S+)", re.M)
LINK = re.compile(r'https?://[^\s"\\<>]+?/(?:-/merge_requests|pull)/\d+')
CD = re.compile(r"(?:^|&&|;)\s*cd\s+([^\s;&|]+)")
PATH = re.compile(r"(/(?:code|root|home|tmp|var)/[\w./@+-]+)")


def _text(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in ("text", "input_text"))


def _user_text(text):
    """User-authored text, or a bracketed marker for commands and compactions; None for host noise."""
    text = text.strip()
    if text.startswith("This session is being continued from a previous conversation"):
        return "[compaction]"
    command, shell = COMMAND.search(text), SHELL.search(text)
    if command:
        return f"[command {command.group(1).strip()} {(command.group(2) or '').strip()}]".replace(" ]", "]")
    if shell:
        return f"[shell] {shell.group(1).strip()}"
    if not text or text.startswith(NOISE):
        return None
    return re.sub(r"\s+", " ", text)


def _codex_injection(text):
    if re.fullmatch(r"<skill>\s*<name>[^<]+</name>\s*<path>[^<]+</path>.*</skill>", text, re.S):
        return True
    notice = re.fullmatch(r"<subagent_notification>(.*)</subagent_notification>", text, re.S)
    if not notice:
        return False
    try:
        data = json.loads(notice.group(1))
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and "status" in data and ("agent_path" in data or "agent_id" in data)


def _codex_block(text, call, sessions):
    # An exec_command result can itself be a JSON string inside a text block.
    if text.lstrip().startswith("{"):
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return text
        running = "chunk_id" in data and type(data.get("session_id")) is int
        if isinstance(data.get("output"), str) and (type(data.get("exit_code")) is int or running):
            if running:
                sessions[str(data["session_id"])] = call
            return data["output"]
    return text


def read_events(path):
    """Normalize both transcript formats to (kind, payload) events in order."""
    calls, sessions = {}, {}
    session_cwd = ""
    for line in Path(path).read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if d.get("type") == "session_meta" and isinstance(d.get("payload"), dict):
            session_cwd = d["payload"].get("cwd", "")
        elif d.get("type") in ("user", "assistant") and isinstance(d.get("message"), dict):
            msg, cwd = d["message"], d.get("cwd", "")
            content = msg.get("content")
            if d["type"] == "user":
                if isinstance(content, list) and any(b.get("type") == "tool_result" for b in content if isinstance(b, dict)):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            out = b.get("content")
                            yield "result", {"call": calls.get(b.get("tool_use_id"), {}), "text": _text(out) if out else ""}
                    continue
                text = _user_text(_text(content))
                if text:
                    yield "user", {"text": text, "ts": d.get("timestamp", "")}
            elif isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        call = {"input": b.get("input") or {}, "cwd": cwd}
                        calls[b.get("id")] = call
                        yield "call", call
        elif d.get("type") == "response_item" and isinstance(d.get("payload"), dict):
            p = d["payload"]
            if p.get("type") == "message" and p.get("role") == "user":
                content = _text(p.get("content") or []).strip()
                if _codex_injection(content):
                    continue
                text = _user_text(content)
                if text:
                    yield "user", {"text": text, "ts": d.get("timestamp", "")}
            elif p.get("type") in ("function_call", "custom_tool_call"):
                raw = p.get("arguments") or p.get("input") or ""
                try:
                    args = json.loads(raw) if isinstance(raw, str) and raw.startswith("{") else {"command": raw}
                except ValueError:
                    args = {"command": raw}
                call = {"input": args, "cwd": ""}
                wait = re.search(r'write_stdin\(\{\s*"?session_id"?\s*:\s*(\d+)', _command(call))
                session = str(args.get("session_id", "")) if isinstance(args, dict) else ""
                calls[p.get("call_id")] = sessions.get(wait[1] if wait else session, call)
                yield "call", call
            elif p.get("type") in ("function_call_output", "custom_tool_call_output"):
                call = calls.get(p.get("call_id"), {})
                out = p.get("output")
                if isinstance(out, list):
                    out = "\n".join(_codex_block(b["text"], call, sessions) for b in out if isinstance(b, dict)
                                    and b.get("type") in ("text", "input_text", "output_text")
                                    and isinstance(b.get("text"), str))
                text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
                for session in re.findall(r'^\{"session":\s*(\d+)\}$', text, re.M):
                    sessions[session] = call
                yield "result", {"call": call, "text": text, "session_cwd": session_cwd}


def _command(call):
    value = call.get("input", {}).get("command") or call.get("input", {}).get("cmd") or ""
    return " ".join(value) if isinstance(value, list) else str(value)


def _cwd(call):
    base = call.get("input", {}).get("workdir") or call.get("cwd") or ""
    match = CD.search(_command(call))
    if not match:
        return base
    return os.path.normpath(os.path.join(base, match.group(1))) if base else match.group(1)


def repo_of(path, cache={}):
    """Nearest ancestor holding .git; falls back to the first three path parts."""
    if not path:
        return ""
    if path not in cache:
        p = Path(path)
        root = next((str(q) for q in [p, *p.parents] if (q / ".git").exists()), None)
        cache[path] = root or "/".join(path.split("/")[:4])
    return cache[path]


def _destination(url):
    url = url.split("?", 1)[0].split("#", 1)[0]
    return re.sub(r"^((?:\w+://)?)[^/]*@", r"\1", url)


def _receipts(text, call, repo, turn):
    commands = re.findall(r"\bpush\b[^;&|\n]*", _command(call))
    previews = [bool(re.search(r"\s(?:--dry-run|-n)\b", cmd)) for cmd in commands]
    if previews and all(previews):
        return
    modes = call.setdefault("push_modes", iter(previews))
    # Fetch uses the same ref lines as push, but starts its block with From.
    destination = ""
    for line in text.splitlines():
        if line == "Everything up-to-date" or line.startswith("To "):
            preview = next(modes, False)
            destination = _destination(line[3:].strip()) if not preview and line.startswith("To ") else ""
            continue
        if not destination:
            continue
        update = PUSH.fullmatch(line)
        new = NEW_BRANCH.fullmatch(line)
        if update:
            old, sha, _, branch = update.groups()
        elif new:
            source, branch = new.groups()
            old, sha = "", source if re.fullmatch("[0-9a-f]{40}", source) else ""
        else:
            if not line.startswith((" - ", " + ", " ! ", " = ", " * ")):
                destination = ""
            continue
        yield {"repo": repo, "branch": branch, "old": old, "sha": sha, "turn": turn,
               "destination": destination}


def reconstruct(path):
    users, work, pushes, links, calls_seen = [], [], [], [], 0
    for kind, ev in read_events(path):
        if kind == "user":
            users.append(ev)
        elif kind == "call":
            calls_seen += 1
            targets = [ev["input"].get("file_path", "")] if ev["input"].get("file_path") else []
            targets += PATH.findall(_command(ev)) or ([_cwd(ev)] if _cwd(ev) else [])
            for target in dict.fromkeys(filter(None, targets)):
                work.append((len(users), repo_of(target)))
        elif kind == "result":
            text = ev["text"] or ""
            call = ev["call"]
            repo = repo_of(_cwd(call))
            if not os.path.isabs(repo):
                repo = repo_of(ev.get("session_cwd", ""))
            pushes.extend(_receipts(text, call, repo, len(users)))
            links += [(len(users), url) for url in LINK.findall(text)]
    total = max(len(users), 1)
    quarters = defaultdict(Counter)
    for turn, repo in work:
        quarters[min(3, turn * 4 // total)][repo] += 1
    return {"users": users, "quarters": quarters, "pushes": pushes,
            "links": list(dict.fromkeys(url for _, url in links))}


def _git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


def check_pushes(pushes):
    """For each push, whether its commit is still on the remote branch (or its default branch) and what later
    commits by others touched the same files (e.g. a revert)."""
    repos = {p["repo"] for p in pushes if p["repo"] and p["sha"]}
    origins = {repo: _git(repo, "remote", "get-url", "origin") for repo in repos}
    fetched = {}
    ours = defaultdict(set)
    resolved = []
    for p in pushes:
        repo = p["repo"]
        origin = origins.get(repo)
        if not p["sha"] or not origin or (p.get("destination") and p["destination"] != _destination(origin)):
            resolved.append((p, None, None))
            continue
        if repo not in fetched:
            fetched[repo] = _git(repo, "fetch", "-q", "origin") is not None
        if not fetched[repo]:
            resolved.append((p, None, None))
            continue
        branch_commits = ours[origin, p["branch"]]
        sha = _git(repo, "rev-parse", "--verify", "-q", p["sha"] + "^{commit}")
        resolved.append((p, sha, branch_commits))
        if sha:
            branch_commits.add(sha)
            if p.get("old"):
                span = _git(repo, "rev-list", "--first-parent", f"{p['old']}..{sha}")
                branch_commits.update((span or "").split())

    findings = []
    for p, sha, branch_commits in resolved:
        refs = (f"origin/{p['branch']}", "origin/HEAD", "origin/main", "origin/master")
        target = sha and next((ref for ref in refs if _git(p["repo"], "rev-parse", "--verify", "-q", ref)), None)
        if not target:
            findings.append({**p, "state": "unverifiable"})
            continue
        if _git(p["repo"], "merge-base", "--is-ancestor", sha, target) is None:
            findings.append({**p, "state": f"not on {target}"})
            continue
        files = (_git(p["repo"], "show", "--name-only", "--format=", sha) or "").split("\n")
        log = _git(p["repo"], "log", "--format=%H %h %s", f"{sha}..{target}", "--", *filter(None, files))
        later = [line.partition(" ")[2] for line in (log or "").split("\n")
                 if line and line.partition(" ")[0] not in branch_commits]
        findings.append({**p, "state": f"changed later on {target}" if later else "intact", "later": later})
    return findings


def render(result, findings=None):
    out = ["## 用户轮次（目标骨架，按时间）"]
    first = next((i for i, u in enumerate(result["users"], 1) if not u["text"].startswith("[")), None)
    for i, u in enumerate(result["users"], 1):
        mark = " ← 最早请求" if i == first else ""
        out.append(f"{i}. [{u['ts'][:16]}] {u['text'][:240]}{mark}")
    out.append("\n## 工作量分布（按会话四分段统计工具调用涉及的仓库）")
    for q in range(4):
        top = ", ".join(f"{repo} ×{n}" for repo, n in result["quarters"].get(q, Counter()).most_common(4))
        out.append(f"- 第 {q + 1} 段：{top or '无'}")
    out.append("\n## 交付物")
    for p in result["pushes"]:
        out.append(f"- push {p.get('destination') or p['repo']} {p['branch']} {p['sha'] or '(new branch)'}（第 {p['turn']} 轮后）")
    out += [f"- link {url}" for url in result["links"]]
    if findings is not None:
        out.append("\n## 交付物现场核对")
        for f in findings:
            line = f"- {f['state']}: {f.get('destination') or f['repo']} {f['branch']} {f['sha'] or '(new branch)'}"
            out.append(line + "".join(f"\n  - {c}" for c in f.get("later", [])))
    return "\n".join(out)


def current_transcript():
    """The calling session's transcript, bound by the session id its host exports; never guessed by mtime."""
    home = Path.home()
    claude = os.environ.get("CLAUDE_CODE_SESSION_ID")
    codex = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    found = list((home / ".claude" / "projects").glob(f"*/{claude}.jsonl")) if claude else []
    found += list((home / ".codex" / "sessions").glob(f"*/*/*/rollout-*-{codex}.jsonl")) if codex else []
    if len(found) != 1:
        sys.exit(f"cannot identify the calling session ({len(found)} matching transcripts); name the transcript")
    return found[0]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    result = reconstruct(current_transcript() if argv[0] == "--current" else argv[0])
    print(render(result, check_pushes(result["pushes"]) if "--check" in argv else None))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
