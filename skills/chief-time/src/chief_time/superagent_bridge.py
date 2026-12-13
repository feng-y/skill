"""SuperAgent host bridge: one JSON request on stdin, one JSON reply on stdout.

Exit 0 answers the request, 2 rejects it, 3 means the external outcome is unknown.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .bridge import HC, HCError
from .store import Conflict, Store, decode, engine

CHECKS = (("git", "diff"), ("git", "log"), ("git", "status"), ("git", "show"), ("python3", "-m", "pytest"),
          ("python3", "-m", "unittest"), ("pytest",), ("node", "--test"), ("npm", "test"))
TAIL = 6000


class Rejected(Exception):
    pass


def managed_store(root):
    if not root or not os.path.isabs(root):
        raise Rejected("an absolute Profile root is required")
    if engine(root) != "superagent":
        raise Rejected("this Profile is not on the SuperAgent engine")
    return Store(Path(root).resolve())


def poll(req):
    """One fact pass of the native driver without its wake and send steps."""
    from . import cli, identity, retirement
    from . import group as group_chat
    store = managed_store(req["root"])
    if store.profile()["mode"] != "stopped":
        hc = HC()
        identity.reconcile(store, hc)
        group_chat.sync(store, hc)
        cli.observe_workers(store, hc)
        retirement.advance(store, hc)
    p = store.profile()
    return {"profile": p["id"], "mode": p["mode"],
            "todos": [r["id"] for r in store.rows("SELECT id FROM todos WHERE status NOT IN ('completed','cancelled') ORDER BY id")],
            "events": [{"id": e["id"], "todo": e["todo_id"], "topic": e["topic_id"], "kind": e["kind"],
                        "payload": decode(e["payload"]), "created": e["created"]} for e in store.pending_events()]}


def ack(req):
    managed_store(req["root"]).hand_to_superagent(list(req["ids"]))
    return {"acked": len(req["ids"])}


def bound(store, todo_id, address):
    for w in store.workers():
        if w["todo_id"] == todo_id and w["address"] == address:
            return w
    raise Rejected("worker is not bound to this Todo")


def cwd_of(address):
    t = HC().read(address)
    return (t.get("foreground") or {}).get("cwd") or t.get("cwd")


def run(argv, cwd, timeout=300):
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {"exit": p.returncode, "tail": (p.stdout + p.stderr)[-TAIL:]}
    except subprocess.TimeoutExpired:
        return {"exit": None, "tail": "timed out after {}s".format(timeout)}


def environment(*args):
    exe = os.environ.get("CHIEF_SUPERAGENT_ENVIRONMENT") or shutil.which("superagent-environment")
    if not exe:
        raise Rejected("superagent-environment is not installed")
    p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=120)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError:
        return p.returncode, {"ok": False, "reason": "superagent-environment returned no JSON", "tail": (p.stdout + p.stderr)[-TAIL:]}


def target_of(g):
    return ["--home", g["home"], "--claude-dir", g["claude_dir"]]


def grants(store):
    return [{**g, "doctor": environment("doctor", *target_of(g))[1] if not g["revoked"] else None}
            for g in store.rows("SELECT * FROM environment_grants ORDER BY created")]


def brief(req):
    from .views import inspect_todo
    store = managed_store(req["root"])
    replies = store.rows("SELECT id,kind,body,address,created FROM group_native WHERE todo_id=? ORDER BY created DESC,id DESC LIMIT 6",
                         (req["todo"],))
    workspaces = []
    for w in store.workers():
        if w["todo_id"] != req["todo"]:
            continue
        try:
            cwd = cwd_of(w["address"])
        except (HCError, Conflict) as e:
            workspaces.append({"address": w["address"], "error": str(e)})
            continue
        evidence = {name: run(argv, cwd, 30) for name, argv in (
            ("status", ["git", "status", "--short"]), ("log", ["git", "log", "--oneline", "-5"]),
            ("diffstat", ["git", "diff", "--stat", "HEAD"]), ("diff", ["git", "diff", "HEAD"]))}
        workspaces.append({"address": w["address"], "cwd": cwd, **evidence})
    environment_facts = grants(store) if "environment" in store.todo(req["todo"])["authority"] else []
    return {"generation": store.profile()["generation"], "inspect": inspect_todo(store, req["todo"]), "environment": environment_facts,
            "replies": [{**r, "body": r["body"][-4000:]} for r in replies], "workspaces": workspaces}


def authorize(req):
    store = managed_store(req["root"])
    t = store.todo(req["todo"])
    if not store.ready(t):
        return {"decision": "deny", "reason": "Todo is not automatically managed or awaits a decision"}
    if req["kind"] == "hoopoe.send":
        if "send" not in t["authority"]:
            return {"decision": "deny", "reason": "Todo does not grant automatic send"}
        bound(store, t["id"], req["target"])
    if req["kind"] == "hoopoe.environment":
        if "environment" not in t["authority"]:
            return {"decision": "deny", "reason": "Todo does not grant environment repair"}
        if not store.row("SELECT id FROM environment_grants WHERE id=? AND revoked IS NULL", (req["target"],)):
            return {"decision": "deny", "reason": "no active user grant " + req["target"]}
    return {"decision": "allow", "revision": t["revision"]}


def action_id(operation_id):
    return hashlib.sha256(operation_id.encode()).hexdigest()[:40]


def send(req):
    from .group import marked
    store = managed_store(req["root"])
    w = bound(store, req["todo"], req["target"])
    aid, generation = action_id(req["operationId"]), store.profile()["generation"]
    try:
        store.prepare_action(generation, req["todo"], req["revision"], aid, "send", w["binding"], {"message": req["text"]})
        target = store.begin_action(aid, generation)["target"]
    except Conflict as e:
        store.cancel_action(aid, str(e))
        return {"status": "failed", "retryable": False, "error": str(e), "action": aid}
    try:
        r = HC().send(target, marked(req["text"], "chief-msg", aid), ready_only=True)
    except Conflict as e:
        store.action_result(aid, "absent", {"error": str(e)})
        return {"status": "failed", "retryable": False, "error": str(e), "action": aid}
    except HCError as e:
        if e.kind == "not_ready_before_call":
            store.action_result(aid, "absent", {"error": str(e)})
            return {"status": "failed", "retryable": True, "error": e.kind, "action": aid}
        store.action_result(aid, "unknown", {"error": str(e)})
        raise HCError("action " + aid + ": " + str(e), e.kind)
    if not (isinstance(r, dict) and r.get("started") is True):
        store.action_result(aid, "unknown", r or {"reason": "empty receipt"})
        raise HCError("action " + aid + ": hc did not report a started turn", "unconfirmed")
    store.action_result(aid, "confirmed", r)
    return {"status": "confirmed", "receipt": {"action": aid, "turn": r.get("turn"), "address": req["target"]}}


def status(req):
    store = managed_store(req["root"])
    aid = action_id(req["operationId"])
    store.cancel_action(aid, "SuperAgent status found no call in flight")
    a = store.row("SELECT state,receipt FROM actions WHERE id=? AND kind='send'", (aid,))
    if not a or a["state"] in ("cancelled", "absent"):
        return {"status": "absent"}
    if a["state"] == "confirmed":
        return {"status": "confirmed", "receipt": {"action": aid, **(decode(a["receipt"]) or {})}}
    return {"status": "unknown", "action": aid}


def repair(req):
    store = managed_store(req["root"])
    g = store.row("SELECT * FROM environment_grants WHERE id=?", (req["target"],))
    if not g:
        return {"status": "failed", "retryable": False, "error": "unknown environment grant"}
    aid, generation = action_id(req["operationId"]), store.profile()["generation"]
    target = {"grant": g["id"], **{k: g[k] for k in ("runtime", "home", "claude_dir", "operation")}}
    before = environment("doctor", *target_of(g))[1]
    try:
        if store.row("SELECT id FROM actions WHERE id=? AND state='unknown'", (aid,)):
            store.recheck_environment(aid, generation)
        else:
            store.prepare_action(generation, req["todo"], req["revision"], aid, "environment", target,
                                 {"version": before.get("version"), "operation": req["operationId"]})
            store.begin_action(aid, generation)
    except Conflict as e:
        store.cancel_action(aid, str(e))
        return {"status": "failed", "retryable": False, "error": str(e), "action": aid}
    code, installed = environment("install", *target_of(g))
    after = environment("doctor", *target_of(g))[1]
    receipt = {"action": aid, "before": before, "install": installed, "after": after}
    if code == 0 and after.get("ok"):
        store.action_result(aid, "confirmed", receipt)
        return {"status": "confirmed", "receipt": receipt}
    if after == before:
        store.action_result(aid, "absent", receipt)
        return {"status": "failed", "retryable": False, "error": installed.get("reason") or "installer refused", "action": aid}
    store.action_result(aid, "unknown", receipt)
    raise HCError("action " + aid + ": the installer changed the target but it is not healthy", "environment_partial")


def repair_status(req):
    store = managed_store(req["root"])
    aid = action_id(req["operationId"])
    store.cancel_action(aid, "SuperAgent status found no repair in flight")
    a = store.row("SELECT state,target,receipt FROM actions WHERE id=? AND kind='environment'", (aid,))
    if not a or a["state"] in ("cancelled", "absent"):
        return {"status": "absent"}
    if a["state"] == "confirmed":
        return {"status": "confirmed", "receipt": decode(a["receipt"])}
    after = environment("doctor", *target_of(decode(a["target"])))[1]
    if after.get("ok"):
        store.action_result(aid, "confirmed", {"action": aid, "after": after, "settled": "doctor"})
        return {"status": "confirmed", "receipt": {"action": aid, "after": after}}
    return {"status": "unknown", "action": aid}


def update(req):
    store = managed_store(req["root"])
    wanted = {k: req[k] for k in ("status", "next_action", "evidence", "delivery") if req.get(k) is not None}
    try:
        t = store.change_todo(req["todo"], req["revision"], generation=store.profile()["generation"], **wanted)
    except Conflict as e:
        t = store.todo(req["todo"])
        if all(t[k] == v for k, v in wanted.items() if k != "delivery"):
            return {"status": "confirmed", "receipt": {"revision": t["revision"], "applied": "earlier"}}
        return {"status": "failed", "retryable": False, "error": str(e)}
    return {"status": "confirmed", "receipt": {"revision": t["revision"], "status": t["status"]}}


def ask(req):
    store = managed_store(req["root"])
    try:
        t = store.ask(req["todo"], req["revision"], store.profile()["generation"], req["question"], req["basis"],
                      req.get("options") or (), ask_key=req["operationId"])
    except Conflict as e:
        return {"status": "failed", "retryable": False, "error": str(e)}
    return {"status": "confirmed", "receipt": {"revision": t["revision"], "decision": t["decision"]}}


def check(req):
    store = managed_store(req["root"])
    argv = [str(a) for a in req["argv"]]
    if not any(tuple(argv[:len(prefix)]) == prefix for prefix in CHECKS):
        return {"status": "failed", "retryable": False, "error": "check command is not on the allowlist"}
    w = bound(store, req["todo"], req["target"])
    return {"status": "confirmed", "receipt": {"argv": argv, **run(argv, cwd_of(w["address"]))}}


OPS = {"poll": poll, "ack": ack, "brief": brief, "authorize": authorize, "send": send, "status": status, "repair": repair, "repair_status": repair_status, "update": update, "ask": ask, "check": check}


def main():
    try:
        req = json.load(sys.stdin)
        op = OPS.get(req.get("op"))
        if not op:
            raise Rejected("unknown op")
        reply, code = op(req), 0
    except (Rejected, Conflict, KeyError, ValueError) as e:
        reply, code = {"error": type(e).__name__, "message": str(e)}, 2
    except HCError as e:
        reply, code = {"error": "unknown", "kind": e.kind, "message": str(e)}, 3
    json.dump(reply, sys.stdout, default=str)
    sys.stdout.write("\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
