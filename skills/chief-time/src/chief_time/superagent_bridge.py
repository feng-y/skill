"""SuperAgent effect bridge: one JSON request on stdin, one JSON reply on stdout.

It reuses Hoopoe's HC adapter and Todo store against an explicit isolated root.
It never writes Hoopoe's inbox or actions ledger: SuperAgent owns the effect journal.
Exit 0 answers the request, 2 rejects it, 3 means the external outcome is unknown.
"""
import json
import os
import sys
import time
from pathlib import Path

from .bridge import HC, HCError
from .store import Conflict, Store, decode

MARKER = "[superagent-op:{}]"
# hc send waits for a person's draft for up to 60 s server-side; a lost send may land until then.
SETTLE_MS = 90_000
RETRYABLE = {"not_ready_before_call", "status_mismatch", "blocked", "cancelled"}
FINAL = {"finished", "not_found"}


class Rejected(Exception):
    pass


def production_roots():
    state = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "chief"
    roots = {state.resolve()}
    if os.environ.get("CHIEF_HOME"):
        roots.add(Path(os.environ["CHIEF_HOME"]).expanduser().resolve())
    return roots


def isolated_store(root):
    if not root or not os.path.isabs(root):
        raise Rejected("an absolute isolated root is required")
    path = Path(root).resolve()
    if any(path == p or p in path.parents for p in production_roots()):
        raise Rejected("refusing a production Chief Profile")
    return Store(path)


def managed_store(root):
    from .deployment import engine
    if not root or not os.path.isabs(root):
        raise Rejected("an absolute Profile root is required")
    if engine(root) != "superagent":
        raise Rejected("this Profile is not on the SuperAgent engine")
    return Store(Path(root).resolve())


def poll(req):
    """One fact pass of the native driver without its wake and send steps."""
    from . import cli, identity
    from . import group as group_chat
    store = managed_store(req["root"])
    if store.profile()["mode"] != "stopped":
        hc = HC()
        identity.reconcile(store, hc)
        group_chat.sync(store, hc)
        cli.observe_workers(store, hc)
    p = store.profile()
    return {"profile": p["id"], "mode": p["mode"],
            "todos": [r["id"] for r in store.rows("SELECT id FROM todos WHERE status NOT IN ('completed','cancelled') ORDER BY id")],
            "events": [{"id": e["id"], "todo": e["todo_id"], "topic": e["topic_id"], "kind": e["kind"],
                        "payload": decode(e["payload"]), "created": e["created"]} for e in store.pending_events()]}


def ack(req):
    managed_store(req["root"]).hand_to_superagent(list(req["ids"]))
    return {"acked": len(req["ids"])}


def binding_for(store, todo_id, address):
    for w in store.workers(active_only=False):
        if w["todo_id"] == todo_id and w["address"] == address:
            return w["binding"]
    raise Rejected("worker is not bound to this Todo")


def setup(req):
    store = isolated_store(req["root"])
    try:
        store.todo(req["todo"])
    except Conflict:
        store.create_todo(req["todo"], req["goal"], req["acceptance"], ["send"], auto=True)
    binding = HC().identify(req["address"])
    store.bind(req["todo"], binding)
    t = store.todo(req["todo"])
    return {"todo": t["id"], "revision": t["revision"], "authority": t["authority"], "binding": binding}


def observe(req):
    store = isolated_store(req["root"])
    t = store.todo(req["todo"])
    hc = HC()
    events = []
    for w in store.workers(active_only=False):
        if w["todo_id"] != t["id"]:
            continue
        seen = hc.observe(w["binding"])
        status = seen.get("status")
        if status == "working":
            continue
        stamp = seen.get("status_ms") if status in ("idle", "done", "blocked", "error") else seen.get("turn")
        # The payload is a pure function of the observation, so a re-observation is the same event.
        events.append({"eventId": "hc:{}:{}:{}".format(w["address"], stamp, status), "kind": "worker." + str(status),
                       "payload": {"todo": t["id"], "address": w["address"], "status": status,
                                   "turn": seen.get("turn"), "statusMs": seen.get("status_ms")}})
    return {"events": events}


def todo(req):
    t = isolated_store(req["root"]).todo(req["todo"])
    return {k: t[k] for k in ("id", "goal", "acceptance", "status", "mode", "authority", "revision")}


def authorize(req):
    store = isolated_store(req["root"])
    t = store.todo(req["todo"])
    if not store.ready(t):
        return {"decision": "deny", "reason": "Todo is not automatically managed"}
    # A consumed person approval stands in for the automatic send authority, never for readiness.
    if "send" not in t["authority"] and not req.get("approved"):
        return {"decision": "deny", "reason": "Todo no longer grants automatic send"}
    binding_for(store, t["id"], req["address"])
    return {"decision": "allow", "revision": t["revision"]}


def send(req):
    store = isolated_store(req["root"])
    binding = binding_for(store, req["todo"], req["address"])
    text = req["text"] + "\n\n" + MARKER.format(req["operationId"])
    try:
        r = HC().send(binding, text, ready_only=True)
    except Conflict as e:
        return {"status": "failed", "retryable": False, "error": str(e)}
    except HCError as e:
        if e.kind in RETRYABLE:
            return {"status": "failed", "retryable": True, "error": e.kind}
        if e.kind in FINAL:
            return {"status": "failed", "retryable": False, "error": e.kind}
        raise
    return {"status": "confirmed", "receipt": {"turn": r.get("turn"), "started": r.get("started"),
                                               "address": req["address"]}}


def status(req):
    store = isolated_store(req["root"])
    binding_for(store, req["todo"], req["address"])
    screen = HC().screen(req["address"], lines=int(req.get("lines", 200)))
    if MARKER.format(req["operationId"]) in screen["text"]:
        return {"status": "confirmed", "receipt": {"evidence": "marker on worker screen", "address": req["address"]}}
    settled = time.time() * 1000 >= float(req["since"]) + float(req.get("settleMs", SETTLE_MS))
    return {"status": "absent" if settled and screen["complete"] else "unknown"}


def revoke(req):
    store = isolated_store(req["root"])
    t = store.todo(req["todo"])
    store.change_todo(t["id"], t["revision"], authority=[a for a in t["authority"] if a != "send"])
    t = store.todo(req["todo"])
    return {"todo": t["id"], "revision": t["revision"], "authority": t["authority"]}


OPS = {"poll": poll, "ack": ack, "setup": setup, "observe": observe, "todo": todo, "authorize": authorize, "send": send, "status": status, "revoke": revoke}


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
    json.dump(reply, sys.stdout)
    sys.stdout.write("\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
