"""Local loopback HTTP surface for the Chief Web: allowlisted DTOs over the existing core."""
from contextlib import closing
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__
from . import group
from .rook import fresh
from .store import SCHEMA_VERSION, Conflict, Store, decode, now
from .views import goal_roots, goal_summary, inspect_todo, valid_goal_name

PREFIX = "/api/chief/v1/"
DIST = Path(__file__).resolve().parent / "web_dist"
HOST = re.compile(r"(127\.0\.0\.1|localhost)(:\d{1,5})?", re.I)
MESSAGE_ID = re.compile(r"[0-9a-f]{32}")
MAX_TEXT = 16000
MAX_BODY = 4 * MAX_TEXT + 4096
TERMINAL = ("completed", "cancelled")
HELP_SOURCES = ("worker post / help", "worker post / decision", "worker post / review")
SECURITY = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self';"
            " connect-src 'self'; frame-ancestors 'none'; base-uri 'none'", "X-Content-Type-Options": "nosniff"}


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


class StartupError(Exception):
    pass


def open_store(root, write=False):
    # Store.__init__ runs DDL and migrations; the Web must never do that, so it borrows the read/tx methods only.
    s = Store.__new__(Store)
    s.root = root
    s.db = sqlite3.connect((root / "chief.db").as_uri() + ("?mode=rw" if write else "?mode=ro"),
                           uri=True, timeout=10, isolation_level=None)
    s.db.row_factory = sqlite3.Row
    s.db.execute("PRAGMA foreign_keys=ON")
    if write:
        s.db.execute("PRAGMA synchronous=FULL")
    if s.db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        s.close()
        raise ApiError(503, "unavailable", "Goal Profile schema differs from the Web package")
    return s


def goal_root(catalog, name):
    if not valid_goal_name(name):
        raise ApiError(400, "invalid", "Goal name must use lowercase letters, digits, - or _")
    root = catalog / name
    db = root / "chief.db"
    if root.is_symlink() or db.is_symlink():
        raise ApiError(403, "forbidden", "Goal Profile must be inside the local catalog")
    return root


def list_goals(catalog):
    result = []
    for candidate in goal_roots(catalog):
        try:
            root = goal_root(catalog, candidate.name)
            with closing(open_store(root)):
                result.append(goal_summary(root))
        except (ApiError, sqlite3.DatabaseError, TypeError):
            result.append({"goal": candidate.name, "unavailable": True})
    return result


def create_goal(catalog, b):
    root = goal_root(catalog, b["name"])
    if not b["goal"].strip() or not b["acceptance"].strip():
        raise ApiError(400, "invalid", "Goal and acceptance are required")
    if root.exists():
        raise Conflict("Goal name already exists; open that Goal to check its handoff")
    catalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Publish the Profile only after the existing Store has committed its first Todo.
    # A concurrent creation cannot replace a nonempty published Profile.
    with TemporaryDirectory(prefix=".goal-", dir=catalog) as temporary:
        staged = Path(temporary) / "profile"
        with closing(Store(staged)) as s:
            group.human_only(s)
            s.create_todo("work", b["goal"], b["acceptance"], [], auto=True)
        try:
            staged.rename(root)
        except OSError:
            if root.exists():
                raise Conflict("Goal name already exists; open that Goal to check its handoff") from None
            raise
    return goal_summary(root)


def exists(s, table, ident):
    if not s.row("SELECT 1 FROM " + table + " WHERE id=?", (ident,)):
        raise ApiError(404, "not_found", "unknown " + table.rstrip("s") + ": " + ident)


def served(s):
    p = s.profile()
    return {"profileId": p["id"], "generation": p["generation"], "servedAt": now(), "serviceVersion": __version__}


def todo_dto(s, t, workers, rook_configured):
    r, d, a, review = t["rook"], t["decision"], t["decision_answer"], t.get("latest_review")
    return {"id": t["id"], "project": t["project"], "goal": t["goal"], "acceptance": t["acceptance"],
            "priority": t["priority"], "status": t["status"], "mode": t["mode"], "revision": t["revision"],
            "specRef": t["spec_ref"], "nextAction": t["next_action"], "topicId": t["topic_id"],
            "unmetDependencies": t["unmet_dependencies"],
            "decision": {"id": t["decision_id"], "question": d, "basis": t["decision_basis"]} if d else None,
            "decisionAnswer": {k: a[k] for k in ("id", "question", "answer")} if a else None,
            "evidence": t["evidence"], "authority": t["authority"], "eligible": s.ready(t),
            "rook": {"task": r["task"], "revision": r["revision"], "status": r["status"], "specVersion": r["spec_version"],
                     "specConfirmed": r["spec_confirmed"], "observed": r["observed"], "error": r["error"],
                     "link": r["link"], "fresh": fresh(s, r)} if r else None,
            "localOnly": rook_configured and not r, "workers": workers.get(t["id"], []),
            "latestReview": {"id": review["id"], "state": review["state"], "headSha": review["head_sha"],
                             "updated": review["updated"]} if review else None,
            "updated": t["updated"]}


def todos(s, ids):
    workers = {}
    for w in s.workers(active_only=False):
        workers.setdefault(w["todo_id"], []).append(w["worker_id"])
    configured = bool(s.row("SELECT 1 FROM rook_account WHERE slot=1"))
    result = []
    for i in ids:
        t = s.todo(i)
        t["latest_review"] = s.row("SELECT id,state,head_sha,updated FROM delivery_reviews WHERE todo_id=?"
                                   " ORDER BY created DESC LIMIT 1", (i,))
        result.append(todo_dto(s, t, workers, configured))
    return result


def member_dto(m, profile, modes):
    native = m["native_session"]
    if not native and m["binding"].get("pi_id"):
        native = "pi:id:" + m["binding"]["pi_id"]
    return {"memberId": m["member_id"], "handle": m["handle"], "address": m["address"], "role": m["role"],
            "todoId": m["todo_id"],
            "status": (m.get("observed") or {}).get("status") or ("controller" if m["role"] == "chief" else "unobserved"),
            "mode": modes[m["todo_id"]] if m["todo_id"] else profile["mode"],
            "worktree": m["worktree"], "nativeSession": native}


def members(s, keep):
    profile = s.profile()
    modes = {r["id"]: r["mode"] for r in s.rows("SELECT id,mode FROM todos")}
    return [member_dto(m, profile, modes) for m in group.members(s) if keep(m)]


def message_dto(r):
    return {"id": r["id"], "kind": r["kind"], "speaker": r["speaker"], "displayName": r.get("display_name"),
            "target": r.get("target"), "todoId": r.get("todo"), "body": r["body"], "created": r["created"],
            "state": r.get("state"), "runtimeState": r.get("runtime_state"), "replyId": r.get("reply_id"),
            "threadId": r.get("thread_id"), "source": r.get("source")}


def attention(s, items):
    """Derived only from durable facts; ordinary progress is not attention."""
    out = []
    def add(source, kind, todo, title, detail, created):
        out.append({"sourceId": source, "kind": kind, "todoId": todo, "title": title, "detail": detail or "",
                    "created": created, "revision": revisions.get(todo)})
    revisions = {t["id"]: t["revision"] for t in items}
    for t in items:
        if t["status"] in TERMINAL:
            continue
        if t["decision"]:
            add("decision:" + t["decision"]["id"], "decision", t["id"], t["decision"]["question"], t["decision"]["basis"], t["updated"])
        if t["status"] == "reviewing":
            add("review:%s:%s" % (t["id"], t["revision"]), "review", t["id"], t["goal"], t["nextAction"], t["updated"])
        r = t["rook"]
        if r and (r["error"] or not r["fresh"]):
            add("rook:" + t["id"], "rook_stale", t["id"], r["task"], r["error"] or "Rook observation is stale", r["observed"])
    for p in s.rows("SELECT g.id,g.todo_id,g.body,g.source,g.created FROM group_native g JOIN inbox i ON i.id='post:'||g.id"
                    " WHERE g.kind='worker_post' AND i.settled=0 AND g.source IN (?,?,?) ORDER BY g.created",
                    HELP_SOURCES):
        add("post:" + p["id"], "worker_help", p["todo_id"], p["source"].removeprefix("worker post / "), p["body"], p["created"])
    for a in s.rows("SELECT id,todo_id,kind,state,receipt,created,updated FROM actions WHERE state IN ('unknown','prepared')"
                    " ORDER BY updated,id"):
        receipt = decode(a["receipt"]) or {}
        add("action:" + a["id"], "action_" + a["state"], a["todo_id"], a["kind"],
            str(receipt.get("error") or receipt.get("reason") or ""), a["created"] or a["updated"])
    p = s.profile()
    if p["health"] != "ready":
        add("health", "health", None, "Chief health", p["health"], p["observed_at"])
    return out


def query(q, allowed):
    params = parse_qs(q, keep_blank_values=True)
    if set(params) - allowed or any(len(v) != 1 for v in params.values()):
        raise ApiError(400, "invalid", "unsupported query parameter")
    return {k: v[0] for k, v in params.items()}


def get_state(s, q):
    q = query(q, {"todo", "thread", "limit", "includePatrol"})
    try:
        limit = min(500, max(1, int(q.get("limit", "80"))))
    except ValueError:
        raise ApiError(400, "invalid", "limit must be an integer")
    patrol = q.get("includePatrol", "false")
    if patrol not in ("true", "false"):
        raise ApiError(400, "invalid", "includePatrol must be true or false")
    p = s.profile()
    items = todos(s, [r["id"] for r in s.rows("SELECT id FROM todos ORDER BY priority DESC,updated DESC,id")])
    wake = s.open_wake()
    return {"served": served(s),
            "profile": {"id": p["id"], "mode": p["mode"], "health": p["health"], "generation": p["generation"],
                        "observedAt": p["observed_at"], "frozen": bool(p["transfer_id"])},
            "members": members(s, lambda m: not m["ended"]), "todos": items,
            "messages": [message_dto(r) for r in group.timeline(s, limit, q.get("todo") or None, q.get("thread") or None, patrol == "true")],
            "messageLimit": limit, "patrolCount": group.patrol_count(s),
            "unreadOutbox": s.row("SELECT COUNT(*) AS n FROM outbox WHERE seen=0")["n"],
            "attention": attention(s, items), "wake": {"id": wake["id"], "state": wake["state"]} if wake else None,
            "rookConfigured": bool(s.row("SELECT 1 FROM rook_account WHERE slot=1"))}


def topic_dto(s, topic_id):
    t = s.topic(topic_id)
    return {**{k: t[k] for k in ("id", "goal", "brief", "cursor", "created", "updated", "todos")},
            "pendingEvents": s.row("SELECT COUNT(*) AS n FROM inbox WHERE topic_id=? AND settled=0", (topic_id,))["n"]}


MEMORY = "SELECT id,kind,scope,source,updated{} FROM memory WHERE active=1"


def get_memory(s, q):
    query(q, set())
    return s.rows(MEMORY.format("") + " ORDER BY updated DESC,id")


def get_memory_item(s, memory_id):
    r = s.row(MEMORY.format(",body") + " AND id=?", (memory_id,))
    if not r:
        raise ApiError(404, "not_found", "unknown memory: " + memory_id)
    return r


def get_todo(s, todo_id):
    exists(s, "todos", todo_id)
    d = inspect_todo(s, todo_id)
    return {"todo": todos(s, [todo_id])[0], "topic": topic_dto(s, d["topic"]["id"]) if d["topic"] else None,
            "members": members(s, lambda m: m["todo_id"] == todo_id),
            "timers": [{"id": t["id"], "due": t["due"]} for t in d["timers"]], "memory": d["memory"],
            "worktrees": [{k: w[k] for k in ("path", "branch", "state")} for w in d["worktrees"]]}


def post_message(s, b):
    if not MESSAGE_ID.fullmatch(b["messageId"]):
        raise ApiError(400, "invalid", "messageId must be 32 lowercase hex characters")
    if b["recipient"] != "@chief" or not b["body"].strip():
        raise ApiError(400, "invalid", "send a nonempty message to @chief")
    # h=None: say only queues; the Chief Driver owns delivery.
    r = group.say(s, None, b["recipient"], b["body"], b["messageId"])
    return {"messageId": r["message_id"], "state": r["state"], "target": r["target"]}


def post_decision(s, b):
    exists(s, "todos", b["todoId"])
    if not b["answer"].strip():
        raise ApiError(400, "invalid", "answer is required")
    s.answer(b["todoId"], b["expectedRevision"], b["decisionId"], b["answer"])
    return todos(s, [b["todoId"]])[0]


GET = {"state": get_state, "memory": get_memory}
GET_ITEM = {"memory": get_memory_item, "todos": get_todo}
POST = {"messages": ({"recipient": str, "body": str, "messageId": str}, post_message),
        "decisions": ({"todoId": str, "decisionId": str, "expectedRevision": int, "answer": str}, post_decision)}


class Handler(BaseHTTPRequestHandler):
    server_version = "ChiefTime"
    sys_version = ""

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        try:
            self.route(method)
        except ApiError as e:
            self.reply(e.status, {"error": {"code": e.code, "message": str(e)}})
        except Conflict as e:
            self.reply(409, {"error": {"code": "conflict", "message": str(e)}})
        except sqlite3.OperationalError as e:
            self.reply(503, {"error": {"code": "unavailable", "message": "Chief profile unavailable: " + str(e)}})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self.log_error("unexpected %s", type(e).__name__)
            self.reply(500, {"error": {"code": "unknown", "message": "result unknown; read back before acting again"}})

    def route(self, method):
        host = self.headers.get("Host", "")
        if not HOST.fullmatch(host):
            raise ApiError(403, "forbidden", "Host must be 127.0.0.1 or localhost")
        url = urlsplit(self.path)
        if not url.path.startswith(PREFIX):
            if method != "GET":
                raise ApiError(404, "not_found", "no such route")
            return self.static(url.path)
        if method == "POST" and self.headers.get("Origin") != "http://" + host:
            raise ApiError(403, "forbidden", "cross-origin request refused")
        parts = [unquote(p) for p in url.path[len(PREFIX):].split("/")]
        if method == "POST" and parts == ["session"] and not url.query:
            return self.session(self.body({"capability": str}))
        if not self.authenticated():
            raise ApiError(401, "unauthenticated", "open the launch URL printed by chief-time serve")
        if parts == ["goals"] and not url.query:
            if method == "GET":
                return self.reply(200, list_goals(self.server.catalog))
            body = self.body({"name": str, "goal": str, "acceptance": str})
            return self.reply(201, create_goal(self.server.catalog, body))
        if len(parts) < 3 or parts[0] != "goals":
            raise ApiError(404, "not_found", "no such route")
        _, name, resource, *item = parts
        root = goal_root(self.server.catalog, name)
        if not (root / "chief.db").is_file():
            raise ApiError(404, "not_found", "unknown Goal")
        if method == "GET":
            handler = GET.get(resource) if not item else GET_ITEM.get(resource) if len(item) == 1 and item[0] else None
            if not handler:
                raise ApiError(404, "not_found", "no such route")
            with closing(open_store(root)) as s:
                s.db.execute("BEGIN")
                value = handler(s, item[0] if item else url.query)
            return self.reply(200, value)
        if item or resource not in POST or url.query:
            raise ApiError(404, "not_found", "no such route")
        fields, handler = POST[resource]
        body = self.body(fields)
        with closing(open_store(root, write=True)) as s:
            group.human_only(s)
            value = handler(s, body)
        self.reply(200, value)

    def body(self, fields):
        if self.headers.get_content_type() != "application/json":
            raise ApiError(400, "invalid", "Content-Type must be application/json")
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise ApiError(400, "invalid", "Content-Length required")
        if not 0 < size <= MAX_BODY:
            raise ApiError(400, "invalid", "request body too large or empty")
        try:
            b = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "invalid", "body is not JSON")
        if not isinstance(b, dict) or set(b) != set(fields):
            raise ApiError(400, "invalid", "body must have exactly: " + ", ".join(fields))
        for k, kind in fields.items():
            # bool is an int subclass; a revision must be a real integer.
            if not isinstance(b[k], kind) or isinstance(b[k], bool) or (kind is str and len(b[k]) > MAX_TEXT):
                raise ApiError(400, "invalid", "invalid " + k)
        return b

    def cookie_name(self):
        return "chief_time_%d" % self.server.server_address[1]

    def authenticated(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", ""))
        except CookieError:
            return False
        m = c.get(self.cookie_name())
        return bool(m) and m.value in self.server.sessions

    def session(self, b):
        if not secrets.compare_digest(b["capability"].encode(), self.server.capability.encode()):
            raise ApiError(401, "unauthenticated", "capability rejected; use the URL printed at startup")
        sid = secrets.token_urlsafe(32)
        self.server.sessions.add(sid)
        self.reply(200, {"authenticated": True},
                   {"Set-Cookie": "%s=%s; HttpOnly; SameSite=Strict; Path=/api/chief/v1/" % (self.cookie_name(), sid)})

    def static(self, path):
        parts = [p for p in unquote(path).split("/") if p]
        if any(p.startswith(".") for p in parts):
            raise ApiError(404, "not_found", "no such file")
        assets = parts[:1] == ["assets"]
        file = DIST.joinpath(*parts)
        if not file.is_file():
            if assets:
                raise ApiError(404, "not_found", "no such file")
            file = DIST / "index.html"
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_raw(200, file.read_bytes(), ctype,
                      {"Cache-Control": "public, max-age=31536000, immutable" if assets else "no-store"})

    def reply(self, status, value, headers=None):
        self.send_raw(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                      {"Cache-Control": "no-store", **(headers or {})})

    def send_raw(self, status, data, ctype, headers):
        self.send_response(status)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(data)), **SECURITY, **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)


def check_assets():
    if not (DIST / "index.html").is_file():
        raise StartupError("Web assets are not built into this install (%s missing); build skills/chief-time/web or install a release wheel" % (DIST / "index.html"))
    manifest = DIST / ".vite" / "manifest.json"
    if not manifest.is_file():
        raise StartupError("Web asset manifest missing (%s); rebuild the Web assets" % manifest)
    for entry in json.loads(manifest.read_text()).values():
        for name in [entry.get("file")] + entry.get("css", []) + entry.get("assets", []):
            if name and not (DIST / name).is_file():
                raise StartupError("Web asset %s listed in the manifest is missing; rebuild the Web assets" % name)


def make_server(catalog, host="127.0.0.1", port=8765):
    """Serve the Goal catalog independently of every Chief and Driver."""
    if host != "127.0.0.1":
        raise StartupError("serve requires 127.0.0.1; use an authorized loopback tunnel for remote access")
    if not 0 <= port <= 65535:
        raise StartupError("port must be between 0 and 65535")
    if "HC_TERMINAL_ID" in os.environ:
        raise StartupError("start Web from a user shell outside hc")
    catalog = Path(catalog).expanduser().resolve()
    check_assets()
    try:
        server = ThreadingHTTPServer((host, port), Handler)
    except OSError as e:
        raise StartupError("cannot listen on %s:%d: %s" % (host, port, e.strerror or e))
    server.catalog, server.capability, server.sessions = catalog, secrets.token_urlsafe(32), set()
    return server


def serve(catalog, host, port):
    try:
        server = make_server(catalog, host, port)
    except StartupError as e:
        print("chief-time serve: %s" % e, file=sys.stderr)
        return 2
    print("http://127.0.0.1:%d/#cap=%s" % (server.server_address[1], server.capability), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
