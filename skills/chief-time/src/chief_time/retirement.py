"""Normal native exit uses the existing Goal action and binding history."""
from . import identity, pi_session, rook
from .bridge import HCError, action_key
from .store import Conflict, decode, encode, now

EXIT = {"pi": "/quit", "claude-code": "/exit", "codex": "/quit"}


def _empty_input(h, address, app):
    """Refuse to exit over a draft or a native dialog; read the visible input line only."""
    from .handoff import native_prompt
    prompt = native_prompt(h, address)
    if prompt:
        raise Conflict("Worker has a native dialog: " + prompt)
    try:
        text = h.call("read", "--json", "--lines", "80", address).get("text", "")
    except (HCError, AttributeError, TypeError):
        raise Conflict("cannot read the Worker input line")
    marker = "❯" if app == "claude-code" else "›" if app == "codex" else None
    if not marker:
        return
    for line in reversed([x.strip() for x in text.splitlines() if x.strip()]):
        if not line.startswith(marker):
            continue
        rest = line[len(marker):].strip()
        if not rest or (app == "codex" and rest.lower().startswith("ask codex")):
            return
        raise Conflict("Worker input contains an unsent draft")
    raise Conflict("cannot verify the Worker input is empty")


def prepare(s, goal, generation, delivery):
    """Within completion's transaction, bind retirement to accepted native evidence."""
    record = s.row("SELECT * FROM group_native WHERE id=? AND todo_id=? AND role='worker' AND kind='native_reply'",
                   (delivery, goal["id"]))
    if not record or not (record["relation"] or "").startswith("chief-msg:"):
        raise Conflict("retirement requires the accepted reply ID from group-message")
    sent = s.row("SELECT * FROM actions WHERE id=? AND todo_id=? AND kind='send' AND state='confirmed'",
                 (record["relation"].split(":", 1)[1], goal["id"]))
    worker = s.row("SELECT * FROM workers WHERE worker_id=? AND todo_id=? AND route_state='bound'",
                   (record["worker_id"], goal["id"]))
    if not worker or not sent or sent["target"] != worker["binding"]:
        raise Conflict("accepted reply must be from the current bound Worker")
    binding = decode(worker["binding"])
    if binding.get("app") == "pi":
        if not binding.get("pi_ref") or record["session_id"] != binding["pi_id"]:
            raise Conflict("retirement requires a verified local Pi Session")
        leaf = record["source"].removeprefix("pi native transcript / ")
    elif binding.get("app") not in ("claude-code", "codex"):
        raise Conflict("normal retirement requires a supported native runtime")
    else:
        leaf = None
    intent = {"delivery": delivery, "evidence": goal["evidence"], "app": binding["app"]}
    if leaf is not None:
        intent["leaf"] = leaf
    key = action_key(goal["id"],goal["revision"],"retire",binding,intent)
    spec = rook.gate(s,goal,"retire")
    s.db.execute("""INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,created,worker_id,native_session,rook_spec)
                    VALUES(?,?,?,?,'retire',?,?,'prepared',?,?,?,?,?)""",
                 (key,goal["id"],generation,goal["revision"],encode(binding),encode(intent),now(),now(),
                  worker["worker_id"],binding.get("pi_id") or binding.get("session"),spec))


def admitted(s, h, action, binding):
    s.check_generation(action["generation"])
    goal = s.todo(action["todo_id"])
    if (goal["revision"] != action["revision"] or goal["mode"] != "auto" or
            goal["status"] != "completed" or "retire" not in goal["authority"]):
        raise Conflict("retirement lost Goal authority")
    rook.admitted(s,goal,action)
    if s.row("SELECT id FROM actions WHERE todo_id=? AND id<>? AND state IN ('prepared','unknown')",
             (goal["id"], action["id"])):
        raise Conflict("another unresolved action remains")
    if any(x["todo_id"] == goal["id"] for x in s.pending_launches()):
        raise Conflict("a confirmed launch is still awaiting association")
    worker = s.row("SELECT * FROM workers WHERE worker_id=? AND route_state='bound'",(action["worker_id"],))
    if not worker or worker["binding"] != action["target"]:
        raise Conflict("retirement lost Worker binding")
    t = h.checked(binding)
    if not identity.labels_match(t.get("labels") or {},s.profile()["id"],
                                 {"role":"worker","member_id":worker["worker_id"],"todo_id":goal["id"]}):
        raise Conflict("retirement lost native ownership")
    if (t.get("status") or {}).get("state") not in ("idle", "done"):
        raise Conflict("Worker is still executing or needs inspection")
    if binding.get("pi_ref"):
        if pi_session.checked(binding,t) != decode(action["intent"])["leaf"]:
            raise Conflict("native Session moved past the accepted delivery")
    else:
        _empty_input(h, binding["address"], binding["app"])


def observe(s, h, action, binding):
    terminal = h.read(binding["address"])
    if h.core(binding["address"]) != binding["core"] or any(
            terminal.get(k) != binding[k] for k in ("created_ms", "pid")):
        raise Conflict("cannot verify the original terminal's exit")
    if terminal["state"] != "finished":
        return
    if terminal.get("exit_code") != 0 or terminal.get("signal") or not terminal.get("finished_ms"):
        raise Conflict("native terminal did not exit normally")
    # The HC readback is the receipt for every supported runtime. Claude keeps
    # its native Session; Codex has none. Pi additionally keeps its Session file.
    receipt = {k: terminal.get(k) for k in ("address","created_ms","pid","state","exit_code","finished_ms")}
    receipt.update({"core": binding["core"], "app": binding["app"]})
    native_session = binding.get("pi_id") or binding.get("session")
    if native_session:
        receipt["session_id"] = native_session
    if binding.get("pi_file"):
        receipt["session_file"] = binding["pi_file"]
    with s.tx():
        if not s.row("SELECT id FROM actions WHERE id=? AND state='unknown'",(action["id"],)):
            return
        w = s.row("SELECT * FROM workers WHERE worker_id=?",(action["worker_id"],))
        if w and w["binding"] == action["target"]:
            s._archive_binding(w["worker_id"],w["todo_id"],binding,native_session,w["joined_at"],"normal exit")
            s.db.execute("DELETE FROM workers WHERE worker_id=?",(w["worker_id"],))
        s.db.execute("UPDATE actions SET state='confirmed',receipt=?,updated=? WHERE id=?",
                     (encode(receipt),now(),action["id"]))
        s._publish("retired:"+action["id"],action["todo_id"],"result",
                   "Worker exited normally and was archived: "+binding["address"])


def advance(s, h):
    for a in s.rows("SELECT * FROM actions WHERE kind='retire' AND state IN ('prepared','unknown')"):
        binding = decode(a["target"])
        try:
            if a["state"] == "prepared":
                admitted(s,h,a,binding)
                with s.tx():
                    if not s.db.execute("UPDATE actions SET state='unknown',updated=? WHERE id=? AND state='prepared'",
                                        (now(),a["id"])).rowcount:
                        continue
                # The committed claim survives process loss. Recheck authority
                # under the write lock before the sole external invocation.
                with s.tx():
                    if not s.row("SELECT id FROM actions WHERE id=? AND state='unknown'",(a["id"],)):
                        continue
                    try:
                        admitted(s,h,a,binding)
                    except (Conflict, HCError) as e:
                        s.db.execute("UPDATE actions SET state='absent',receipt=?,updated=? WHERE id=?",
                                     (encode({"before_send":str(e)}),now(),a["id"]))
                        s._publish("retire-attention:"+a["id"],a["todo_id"],"attention",str(e))
                        continue
                    h.send(binding,EXIT[binding["app"]],anonymous=True)
            observe(s,h,a,binding)
        except (Conflict, HCError) as e:
            with s.tx():
                s._publish("retire-attention:"+a["id"],a["todo_id"],"attention",str(e))
