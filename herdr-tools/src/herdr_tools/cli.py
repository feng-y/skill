"""Local-first JSON interface. Native evidence is not a work/verification verdict."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

VERSION = 1
MAX_READ = 8 * 1024 * 1024
MAX_LINE = 1024 * 1024
MAX_BODY = 4000
MAX_EVENTS = 200
ADDRESS = re.compile(r"(?:[A-Za-z0-9_.-]+/)?t[0-9a-z]+$")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
APPS = {"claude-code": "claude", "claude": "claude", "codex": "codex", "pi": "pi"}

class Error(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def address(value):
    if not isinstance(value, str) or not ADDRESS.fullmatch(value):
        raise Error("invalid", "expected HC terminal address, optionally machine/t…")
    return value

def hc(*args, timeout=12):
    try:
        p = subprocess.run([os.environ.get("HERDR_HC", "hc"), *args], capture_output=True,
                           timeout=timeout, text=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error("unavailable", "HC unavailable or timed out") from exc
    if p.returncode:
        raise Error("unavailable", "HC operation did not return success")
    try:
        result = json.loads(p.stdout)
    except ValueError as exc:
        raise Error("unavailable", "HC returned non-JSON") from exc
    if not isinstance(result, dict):
        raise Error("unavailable", "unexpected HC response")
    return result

def terminal(addr):
    t = hc("get", address(addr), "--json")
    if t.get("state") != "live" or not t.get("reported") or not (t.get("status") or {}).get("app"):
        raise Error("not_agent", "terminal is not a live reporting Agent")
    return t

def identity(t, addr):
    fg = t.get("foreground") or {}
    status = t.get("status") or {}
    core = hc("server", "status")["core"]["id"]
    result = {"address": addr, "core": core, "created_ms": t.get("created_ms"),
              "pid": t.get("pid"), "foreground_pid": fg.get("pid"),
              "app": status.get("app")}
    if not all(result.get(k) is not None for k in ("core", "created_ms", "pid", "foreground_pid", "app")):
        raise Error("unresolved", "terminal identity incomplete")
    return result

def status_of(t):
    # hc get reports status as {app,state}; hc ls reports a bare state string
    # plus a separate agent field.
    status = t.get("status")
    if isinstance(status, str):
        return {"app": t.get("agent"), "state": status}
    if isinstance(status, dict):
        return {"app": status.get("app") or t.get("agent"), "state": status.get("state")}
    return {}

def describe(t, addr=None):
    status = status_of(t)
    fg = t.get("foreground") or {}
    labels = t.get("labels") or {}
    return {"address": addr or t.get("address"), "app": status.get("app"),
            "status": status.get("state"), "turn": t.get("turn"),
            "status_ms": t.get("status_ms"), "name": t.get("name"),
            "title": t.get("title"), "cwd": fg.get("cwd") or t.get("cwd"),
            "managed": bool(labels.get("chief.profile") or labels.get("chief.member"))}

def list_agents(local=False):
    rows = hc("ls", "--json").get("terminals")
    if not isinstance(rows, list):
        raise Error("unavailable", "HC did not return terminal inventory")
    agents = []
    for row in rows:
        addr = row.get("address")
        status = row.get("status")
        app = status if isinstance(status, str) else (status or {}).get("app")
        if not isinstance(addr, str) or not ADDRESS.fullmatch(addr) or not app:
            continue
        if local and "/" in addr:
            continue
        if row.get("state") != "live":
            continue
        try:
            # hc ls omits labels, title and foreground; only the full record
            # shows managed membership and the reporting app.
            row = hc("get", addr, "--json")
        except Error:
            continue
        agents.append(describe(row, addr))
    return {"agents": agents, "scope": "local" if local else "hc"}

def roots(fmt):
    home = Path.home()
    if fmt == "claude":
        return Path(os.environ.get("CLAUDE_CONFIG_DIR", str(home / ".claude"))) / "projects"
    if fmt == "codex":
        return Path(os.environ.get("CODEX_HOME", str(home / ".codex"))) / "sessions"
    return Path(os.environ.get("PI_CODING_AGENT_DIR", str(home / ".pi/agent"))) / "sessions"

def first(path):
    with path.open("rb") as f:
        raw = f.readline(MAX_LINE + 1)
    return json.loads(raw)

def session_id(path, fmt):
    if fmt == "pi":
        h = first(path)
        return h.get("id") if h.get("type") == "session" else None
    if fmt == "claude":
        return path.stem if UUID.fullmatch(path.stem) else None
    m = re.search("(" + UUID.pattern + r")\.jsonl$", path.name)
    return m.group(1) if m else None

def exact(fmt, sid):
    if not isinstance(sid, str) or not UUID.fullmatch(sid):
        return None
    root = roots(fmt)
    if fmt == "claude":
        paths = list(root.glob("*/" + sid + ".jsonl"))
    elif fmt == "codex":
        paths = list(root.glob("*/*/*/rollout-*-" + sid + ".jsonl"))
    else:
        paths = list(root.glob("*/*" + sid + "*.jsonl"))
    valid = []
    for p in paths:
        try:
            if p.is_file() and p.resolve().is_relative_to(root.resolve()) and session_id(p, fmt) == sid:
                valid.append(p.resolve())
        except (OSError, ValueError, TypeError):
            continue
    return valid[0] if len(set(valid)) == 1 else None

def proc_start(pid):
    # The comm field may contain spaces or parentheses.
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None

def claude_registry(pid):
    base = roots("claude").parent
    try:
        obj = json.loads((base / "sessions" / f"{pid}.json").read_text())
        start = proc_start(pid)
        if start is not None and start == str(obj.get("procStart")) and obj.get("pid") == pid:
            return obj.get("sessionId")
    except (OSError, ValueError, TypeError):
        pass
    return None

def process_tree(pid):
    """Bounded descendants of the reported foreground process, never global cwd matches."""
    if not isinstance(pid, int) or pid <= 0:
        return []
    seen, todo = set(), [pid]
    if not Path("/proc").is_dir():
        try:
            out = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=3)
            pairs = [tuple(map(int, row.split())) for row in out.stdout.splitlines() if len(row.split()) == 2]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pairs = []
    while todo and len(seen) < 64:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        try:
            if Path("/proc").is_dir():
                children = Path(f"/proc/{current}/task/{current}/children").read_text().split()
                todo.extend(int(x) for x in children)
            else:
                todo.extend(child for child, parent in pairs if parent == current)
        except (OSError, ValueError):
            pass
    return [pid] + sorted(seen - {pid})

def open_logs(pid, fmt):
    """Open files are a stronger signal than matching session title/cwd."""
    names = []
    for current in process_tree(pid):
        fd_dir = Path(f"/proc/{current}/fd")
        if fd_dir.is_dir():
            try:
                fds = list(fd_dir.iterdir())
            except OSError:
                fds = []
            for fd in fds:
                try:
                    names.append(os.readlink(fd))
                except OSError:
                    pass
        else:
            try:
                p = subprocess.run(["lsof", "-Fn", "-p", str(current)], capture_output=True,
                                   text=True, timeout=2)
                names.extend(x[1:] for x in p.stdout.splitlines() if x.startswith("n"))
            except (OSError, subprocess.TimeoutExpired):
                pass
    root = roots(fmt).resolve()
    found = set()
    for name in names:
        try:
            p = Path(name).resolve(strict=True)
            if p.suffix == ".jsonl" and p.is_relative_to(root) and session_id(p, fmt):
                found.add(p)
        except (OSError, ValueError, TypeError):
            continue
    return sorted(found)

def pi_ref(pid):
    """Only a live native reference determines the Pi active branch."""
    try:
        data = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
        ref = next(x.split(b"=", 1)[1].decode() for x in data if x.startswith(b"CHIEF_PI_SESSION_REF="))
        obj = json.loads(Path(ref).read_text())
        path = Path(obj["sessionFile"]).resolve(strict=True)
        if obj["pid"] == pid and session_id(path, "pi") == obj["id"] and path.is_relative_to(roots("pi").resolve()):
            return path, obj.get("leafId")
    except (StopIteration, OSError, ValueError, KeyError, TypeError):
        pass
    return None

def resolve(t, ident):
    fmt = APPS.get(ident["app"])
    if not fmt:
        raise Error("unsupported", "runtime has no native parser")
    pid = ident["foreground_pid"]
    labels = t.get("labels") or {}
    refs = []
    leaf = None
    if fmt == "pi":
        ref = pi_ref(pid)
        if ref:
            path, leaf = ref
            return {"format": fmt, "session": session_id(path, fmt), "path": path, "leaf": leaf, "source": "pi_live_ref"}
    if fmt == "claude":
        for current in process_tree(pid):
            p = exact(fmt, claude_registry(current))
            if p:
                refs.append((p, "claude_registry"))
    label = labels.get("alma.session", "")
    if labels.get("alma.session.fg") == str(pid) and label.startswith(fmt + ":id:"):
        p = exact(fmt, label.split(":", 2)[2])
        if p:
            refs.append((p, "pid_bound_label"))
    opened = open_logs(pid, fmt)
    if len(opened) > 1:
        raise Error("ambiguous", "multiple native logs are open")
    if opened:
        refs.append((opened[0], "open_file"))
    if not refs:
        raise Error("unresolved", "no authoritative live native session; title and cwd alone are insufficient")
    if len({p for p, _ in refs}) != 1:
        raise Error("ambiguous", "native session evidence disagrees")
    path, source = refs[0]
    return {"format": fmt, "session": session_id(path, fmt), "path": path, "leaf": leaf, "source": source}

def text_of(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(x.get("text", "") for x in value if isinstance(x, dict)
                         and x.get("type") in ("text", "input_text", "output_text") and isinstance(x.get("text"), str))
    return ""

def bounded(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, default=str)
    return value[:MAX_BODY], len(value) > MAX_BODY

def event(kind, body, at, rid, **fields):
    body, truncated = bounded(body)
    return {"kind": kind, "text": body, "timestamp": at, "native_id": str(rid or ""),
            "truncated": truncated, **fields}

def blocks(msg, stamp, rid):
    content = msg.get("content")
    role = msg.get("role")
    if role not in ("user", "assistant", "toolResult"):
        return []
    result = []
    if role == "toolResult":
        return [event("tool_result", text_of(content), stamp, rid,
                      call_id=msg.get("toolCallId"), tool=msg.get("toolName"), is_error=msg.get("isError"))]
    for i, block in enumerate(content if isinstance(content, list) else [{"type":"text", "text":content}]):
        if not isinstance(block, dict):
            continue
        typ = block.get("type")
        bid = f"{rid or ''}:{i}"
        if typ in ("text", "input_text", "output_text") and isinstance(block.get("text"), str):
            result.append(event(role, block["text"], stamp, bid))
        elif typ in ("tool_use", "toolCall"):
            args = block.get("input", block.get("arguments", {}))
            result.append(event("tool_call", args, stamp, bid, call_id=block.get("id"), tool=block.get("name")))
        elif typ == "tool_result":
            body = text_of(block.get("content"))
            result.append(event("tool_result", body, stamp, bid, call_id=block.get("tool_use_id"),
                                is_error=block.get("is_error")))
    return result

def parse_record(fmt, obj):
    stamp = obj.get("timestamp")
    typ = obj.get("type")
    if fmt == "claude":
        if obj.get("isSidechain") or obj.get("isMeta") or obj.get("promptSource") == "system" or typ not in ("user", "assistant"):
            return []
        msg = obj.get("message") or {}
        if msg.get("role") == "user":
            text = text_of(msg.get("content"))
            if text.startswith(("<system-reminder", "<local-command", "<task-notification", "<agent-message", "<command-")):
                return []
        return blocks(msg, stamp, obj.get("uuid"))
    if fmt == "pi":
        if typ == "compaction":
            return [event("boundary", "compaction", stamp, obj.get("id"))]
        if typ == "message":
            return blocks(obj.get("message") or {}, stamp, obj.get("id"))
        return []
    p = obj.get("payload") or {}
    if typ == "response_item":
        subtype = p.get("type")
        if subtype == "message" and p.get("role") in ("user", "assistant"):
            text = text_of(p.get("content"))
            if p["role"] == "user" and text.startswith(("<environment_context", "<user_instructions", "<permissions", "<skills_instructions", "<codex_internal_context")):
                return []
            return blocks(p, stamp, p.get("id"))
        if subtype in ("function_call", "custom_tool_call"):
            return [event("tool_call", p.get("arguments", p.get("input", "")), stamp, p.get("id"),
                          call_id=p.get("call_id"), tool=p.get("name"))]
        if subtype in ("function_call_output", "custom_tool_call_output"):
            body = p.get("output", "")
            match = re.search(r"(?:Process exited with code|Exit code:)\s*(-?\d+)", str(body)[:500])
            return [event("tool_result", body, stamp, p.get("id"), call_id=p.get("call_id"),
                          is_error=int(match.group(1)) != 0 if match else None)]
    if typ == "event_msg" and p.get("type") == "task_complete":
        # Completion is a boundary, not a second copy of assistant prose.
        return [event("turn_end", "", stamp, p.get("turn_id"))]
    return []

def file_key(path):
    st = path.stat()
    return f"{st.st_dev}:{st.st_ino}", st.st_size

def pi_active(path, leaf):
    inode, size = file_key(path)
    if size > MAX_READ:
        raise Error("limit", "Pi branch exceeds bounded read; no incomplete branch is inferred")
    records = {}
    last = None
    with path.open("rb") as f:
        for raw in f:
            if not raw.endswith(b"\n"):
                break
            obj = json.loads(raw)
            if obj.get("id") and obj.get("type") != "session":
                if obj["id"] in records:
                    raise Error("ambiguous", "duplicate Pi entry identity")
                records[obj["id"]] = obj
                last = obj["id"]
    if leaf is None:
        parents = {o.get("parentId") for o in records.values()}
        tips = set(records) - parents
        if len(tips) > 1:
            raise Error("ambiguous", "Pi has multiple branches without a live leaf reference")
        leaf = last
    chain = []
    seen = set()
    while leaf:
        if leaf in seen or leaf not in records:
            raise Error("unresolved", "Pi active branch is incomplete")
        seen.add(leaf)
        chain.append(records[leaf])
        leaf = records[leaf].get("parentId")
    return list(reversed(chain)), inode, size

def anchor(path, offset):
    """Bind a byte cursor to preceding file bytes, detecting typical truncate/regrow."""
    with path.open("rb") as f:
        start = max(0, offset - 4096)
        f.seek(start)
        return hashlib.sha256(f.read(offset - start)).hexdigest()

def read_events(ref, binding, cursor=None, limit=80):
    if not 1 <= limit <= MAX_EVENTS:
        raise Error("invalid", "limit must be 1–200")
    path, fmt = ref["path"], ref["format"]
    inode, size = file_key(path)
    token = digest(binding)
    events = []
    if fmt == "pi":
        chain, inode, size = pi_active(path, ref.get("leaf"))
        rows = [r for obj in chain for r in parse_record(fmt, obj)]
        # Pi branch change resets instead of showing sibling history as a delta.
        previous = cursor if isinstance(cursor, dict) else {}
        prefix = previous.get("count", 0)
        valid = (previous.get("binding") == token and previous.get("inode") == inode
                 and isinstance(prefix, int) and 0 <= prefix <= len(rows)
                 and previous.get("prefix") == digest(rows[:prefix]))
        start = prefix if valid else max(0, len(rows) - limit)
        end = min(len(rows), start + limit)
        events = rows[start:end]
        return {"events": events, "cursor": {"binding": token, "inode": inode, "count": end, "prefix": digest(rows[:end])},
                "reset": not valid, "history_truncated": not valid and start > 0, "more": end < len(rows)}
    previous = cursor if isinstance(cursor, dict) else {}
    offset = previous.get("offset")
    valid = (previous.get("binding") == token and previous.get("inode") == inode
             and type(offset) is int and 0 <= offset <= size
             and previous.get("anchor") == anchor(path, offset))
    start = offset if valid else max(0, size - MAX_READ)
    history_truncated = not valid and start > 0
    with path.open("rb") as f:
        f.seek(start)
        if not valid and start:
            f.readline()
        while f.tell() < size and f.tell() - start < MAX_READ:
            pos = f.tell()
            raw = f.readline(MAX_LINE + 1)
            if len(raw) > MAX_LINE:
                # Do not silently skip an oversized native record.
                if events:
                    f.seek(pos)
                    break
                raise Error("limit", "native record exceeds bounded read")
            if not raw.endswith(b"\n"):
                f.seek(pos)
                break
            try:
                obj = json.loads(raw)
                rows = parse_record(fmt, obj) if isinstance(obj, dict) else []
            except (ValueError, TypeError, AttributeError):
                rows = [event("gap", "unreadable native record", None, str(pos))]
            for i, r in enumerate(rows):
                r["event_id"] = f"{inode}:{pos}:{i}"
            if valid and events and len(events) + len(rows) > limit:
                f.seek(pos)
                break
            if len(rows) > MAX_EVENTS:
                raise Error("limit", "one native record exceeds event limit")
            events.extend(rows)
            if not valid and len(events) > limit:
                history_truncated = True
                events = events[-limit:]
            if valid and len(events) >= limit:
                break
        end = f.tell()
    return {"events": events, "cursor": {"binding": token, "inode": inode, "offset": end, "anchor": anchor(path, end)},
            "reset": not valid, "history_truncated": history_truncated, "more": end < size}

def observations(events):
    calls = {r.get("call_id"): r for r in events if r["kind"] == "tool_call" and r.get("call_id")}
    results = {r.get("call_id"): r for r in events if r["kind"] == "tool_result" and r.get("call_id")}
    errors = [r for r in events if r["kind"] == "tool_result" and r.get("is_error") is True]
    pending = [r for k, r in calls.items() if k not in results and r.get("tool") in ("AskUserQuestion", "request_user_input")]
    resources = set()
    for r in events:
        if r["kind"] == "assistant":
            resources.update(x.rstrip(".,;:)]}。，；：") for x in re.findall(r"https?://[^\s<>\"']+", r["text"]))
    edited = set()
    tests = []
    artifacts = set()
    for r in events:
        if r["kind"] == "assistant":
            artifacts.update(re.findall(r"(?:/|~/)[^\s<>\"']+\.(?:md|html|pdf|json|png|svg)\b", r["text"]))
        if r["kind"] != "tool_call":
            continue
        tool = r.get("tool")
        try:
            args = json.loads(r["text"])
        except ValueError:
            args = {}
        if not isinstance(args, dict):
            args = {}
        if tool in ("Edit", "Write", "MultiEdit", "edit", "write"):
            name = args.get("file_path") or args.get("path")
            if isinstance(name, str) and r.get("call_id") in results and results[r["call_id"]].get("is_error") is not True:
                edited.add(name)
        if tool == "apply_patch" and r.get("call_id") in results and results[r["call_id"]].get("is_error") is not True:
            edited.update(re.findall(r"(?m)^\*\*\* (?:Update|Add|Delete) File: ([^\n]+)", r["text"]))
        if tool not in ("Bash", "bash", "exec_command", "shell", "exec", "local_shell"):
            continue
        command = args.get("command") or args.get("cmd") or ""
        if not isinstance(command, str):
            continue
        if not re.search(r"\b(?:pytest|unittest|cargo test|go test|npm (?:run )?test|pnpm (?:run )?test|ctest)\b", command):
            continue
        outcome = results.get(r.get("call_id"))
        # A command observed in a log is not proof that the intended tests ran.
        # Pipelines and shell composition can hide an exit code.
        state = "unknown"
        if outcome and outcome.get("is_error") is True:
            state = "tool_error"
        elif outcome and outcome.get("is_error") is False and not re.search(r"[|;&\n]", command):
            state = "tool_returned_without_error"
        tests.append({"command": command[:MAX_BODY], "state": state, "call_id": r.get("call_id")})
    return {"tool_calls": len(calls), "tool_results": len(results), "observed_errors": errors[-5:],
            "observed_edit_paths": sorted(edited)[:40], "test_commands": tests[-10:],
            "question_candidates": pending[-5:], "resources": sorted(resources)[:40],
            "artifact_mentions": sorted(artifacts)[:40],
            "last_reply": next((r for r in reversed(events) if r["kind"] == "assistant"), None),
            "scope": "returned_event_window", "verification": "not_a_verdict"}

def pending_evidence(t, addr, observation=None):
    state = (t.get("status") or {}).get("state")
    if state not in ("blocked", "waiting", "needs_input", "attention"):
        return {"state": "unknown", "screen": None}
    screen = hc("read", "--json", "--lines", "25", addr)
    body, cut = bounded(screen.get("text", ""))
    # Do not classify a permission prompt from prose alone or pretend it is an
    # executable request. Expose the exact terminal evidence and native candidates.
    return {"state": "waiting", "screen": body, "truncated": cut or not screen.get("complete"),
            "question_candidates": (observation or {}).get("question_candidates", [])}

def snapshot(addr, cursor=None, limit=80):
    t = terminal(addr)
    ident = identity(t, addr)
    info = describe(t, addr)
    try:
        ref = resolve(t, ident)
    except Error as exc:
        if exc.code not in ("unresolved", "ambiguous", "unsupported"):
            raise
        return {"agent": info, "identity": ident, "native": {"state": exc.code, "reason": str(exc)},
                "events": [], "observation": None, "pending": pending_evidence(t, addr)}
    binding = {**ident, "session": ref["session"], "log": str(ref["path"])}
    page = read_events(ref, binding, cursor, limit)
    # Reject stale native reads (including same-process session switches).
    latest = terminal(addr)
    now_ident = identity(latest, addr)
    now_ref = resolve(latest, now_ident)
    if now_ident != ident or now_ref["path"] != ref["path"] or now_ref["session"] != ref["session"] or (ref["format"] == "pi" and now_ref.get("leaf") != ref.get("leaf")):
        raise Error("changed", "agent/session changed during read; inspect again")
    obs = observations(page["events"])
    # A missing result is not a permission request or evidence that an Agent is blocked.
    pending = pending_evidence(latest, addr, obs)
    return {"agent": describe(latest, addr), "identity": ident,
            "native": {"state": "resolved", "session": ref["session"], "source": ref["source"],
                       "binding": digest(binding)}, **page, "observation": obs, "pending": pending}

def send(addr, expected, message):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected) or not isinstance(message, str) or not message.strip() or len(message.encode()) > 24000 or "\0" in message or message.startswith("-"):
        raise Error("invalid", "binding and bounded nonempty message required")
    t = terminal(addr)
    ident = identity(t, addr)
    ref = resolve(t, ident)
    if ref["source"] == "pid_bound_label":
        raise Error("unresolved", "label alone cannot authorize a native send")
    binding = digest({**ident, "session": ref["session"], "log": str(ref["path"])})
    if expected != binding:
        raise Error("changed", "agent/session no longer matches inspected binding")
    # HC has an idle guard, but not an atomic native-session compare-and-send.
    # Do not use force or turn terminal keystrokes into approval actions.
    latest = terminal(addr)
    latest_ident = identity(latest, addr)
    latest_ref = resolve(latest, latest_ident)
    if latest_ref["source"] == "pid_bound_label" or digest({**latest_ident, "session": latest_ref["session"], "log": str(latest_ref["path"])}) != binding:
        raise Error("changed", "agent/session changed before send")
    if (latest.get("status") or {}).get("state") != "idle":
        raise Error("not_ready", "guarded send requires idle; inspect before another attempt")
    try:
        receipt = hc("send", "--json", "--if", "idle", addr, message, timeout=80)
    except Error as exc:
        raise Error("unconfirmed", "send outcome unknown; inspect before retrying") from exc
    return {"submission": "hc_returned", "binding": binding, "receipt": receipt,
            "native_delivery": "unconfirmed", "atomic_session_check": False}

def dispatch(args):
    op = args.command
    if op == "list":
        return list_agents(args.local)
    if op == "doctor":
        return {"protocol": VERSION, "core": hc("server", "status")["core"]["id"]}
    addr = address(args.address)
    if "/" in addr:
        machine, local = addr.split("/", 1)
        # Execute on the actual owning host so process/log evidence is never guessed locally.
        argv = ["herdr-tools", op, local]
        if op == "inspect":
            argv += ["--limit", str(args.limit)]
            if args.cursor:
                argv += ["--cursor", args.cursor]
        else:
            argv += ["--binding=" + args.binding, "--message=" + args.message]
        remote = hc("exec", "--json", "--timeout", "90", "--on", machine, "--", *argv, timeout=95)
        import base64
        if remote.get("truncated") or remote.get("timed_out"):
            raise Error("unconfirmed" if op == "send" else "unavailable", "remote helper did not return a complete result")
        try:
            result = json.loads(base64.b64decode(remote["stdout"]))
        except (ValueError, KeyError, TypeError) as exc:
            raise Error("unconfirmed" if op == "send" else "unavailable", "remote helper unavailable or incomplete") from exc
        if result.get("protocol") != VERSION:
            raise Error("unconfirmed" if op == "send" else "unavailable", "remote helper version mismatch")
        if not result.get("ok"):
            err = result.get("error") or {}
            raise Error(err.get("code", "unavailable"), err.get("message", "remote helper failed"))
        if remote.get("code") != 0:
            raise Error("unconfirmed" if op == "send" else "unavailable", "remote helper did not exit successfully")
        value = result["result"]
        if "agent" in value:
            value["agent"]["address"] = addr
        return value
    if op == "send":
        return send(addr, args.binding, args.message)
    try:
        cursor = json.loads(args.cursor) if args.cursor else None
    except ValueError as exc:
        raise Error("invalid", "cursor must be JSON") from exc
    return snapshot(addr, cursor, args.limit)

def main():
    p = argparse.ArgumentParser(prog="herdr-tools")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("list").add_argument("--local", action="store_true")
    read = sub.add_parser("inspect")
    read.add_argument("address")
    read.add_argument("--cursor")
    read.add_argument("--limit", type=int, default=80)
    write = sub.add_parser("send")
    write.add_argument("address")
    write.add_argument("--binding", required=True)
    write.add_argument("--message", required=True)
    args = p.parse_args()
    try:
        value = {"protocol": VERSION, "ok": True, "result": dispatch(args)}
    except Error as exc:
        value = {"protocol": VERSION, "ok": False, "error": {"code": exc.code, "message": str(exc)}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        value = {"protocol": VERSION, "ok": False, "error": {"code": "unavailable", "message": type(exc).__name__}}
    print(json.dumps(value, ensure_ascii=False))
    return 0 if value["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
