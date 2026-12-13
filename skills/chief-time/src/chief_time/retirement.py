"""Normal native exit uses the existing Goal action and binding history."""
import re
from . import group, identity, pi_session, rook
from .bridge import HCError, action_key
from .store import Conflict, decode, encode, now

EXIT = {"pi": "/quit", "claude-code": "/exit", "codex": "/quit"}
FORMAT = {"claude-code": "claude", "codex": "codex"}
CODEX_PLACEHOLDER = "Ask Codex to do anything"
CODEX_FOOTER = re.compile(r"^(?:GPT-|Claude\b|gpt-|\d+% left|Context\b|Main \[|←|↑|↓|Bypass|·|\? for|/model|Tokens\b|Model:|Directory:|Ready\b|Worked\b|Auto\b)")


def _rule(line):
    stripped = line.strip()
    return len(stripped) >= 10 and set(stripped) <= {"─", "═"}


def _empty_input(h, address, app):
    """Refuse to exit over a draft or a native dialog; inspect only the current input area."""
    from .handoff import native_prompt
    prompt = native_prompt(h, address)
    if prompt:
        raise Conflict("Worker has a native dialog: " + prompt)
    try:
        text = h.call("read", "--json", "--lines", "80", address).get("text", "")
    except (HCError, AttributeError, TypeError):
        raise Conflict("cannot read the Worker input area")
    lines = text.splitlines()
    if app == "claude-code":
        # The current editor sits between the last two horizontal rules. History
        # above them, including an old prompt line, is never the input area.
        rules = [i for i, line in enumerate(lines) if _rule(line)]
        if len(rules) < 2:
            raise Conflict("cannot locate the Worker input area")
        block = [line.strip() for line in lines[rules[-2] + 1:rules[-1]] if line.strip()]
        marked = [line for line in block if line.startswith("❯")]
        if len(marked) != 1 or block != marked:
            raise Conflict("Worker input contains an unsent draft")
        if marked[0][1:].strip():
            raise Conflict("Worker input contains an unsent draft")
        return
    if app != "codex":
        return
    # Codex draws no rule around its editor. Only the last prompt marker may be
    # the current one, and everything after it must be the status footer.
    marks = [i for i, line in enumerate(lines) if line.strip().startswith("›")]
    if not marks:
        raise Conflict("cannot locate the Worker input area")
    rest = lines[marks[-1]].strip()[1:].strip()
    if rest and rest != CODEX_PLACEHOLDER:
        raise Conflict("Worker input contains an unsent draft")
    for line in lines[marks[-1] + 1:]:
        if line.strip() and not CODEX_FOOTER.match(line.strip()):
            raise Conflict("Worker input contains an unsent draft")


def _native_proof(h, terminal, binding, intent):
    """The accepted reply must still be the last valid turn of the current Session."""
    fmt = FORMAT.get(binding.get("app"))
    session = intent.get("session")
    reply = intent.get("reply")
    if not fmt or not session or not reply:
        raise Conflict("accepted reply has no verified native Session")
    if fmt == "codex":
        # Codex has no alma.session label. The newest transcript for this
        # working directory is the native Session the terminal is writing.
        current = group.native_request(h, binding["address"],
                                       {"op": "current", "format": fmt,
                                        "cwd": intent.get("worktree") or "",
                                        "since": binding.get("created_ms", 0) / 1000})
        if not current or current.get("session_id") != session:
            raise Conflict("current native Session is not the accepted Session")
    elif group.native_label(terminal, fmt) != session:
        raise Conflict("current native Session is not the accepted Session")
    batch = group.native_request(h, binding["address"],
                                 {"op": "read", "format": fmt, "session_id": session})
    records = (batch or {}).get("records") or []
    found = [i for i, r in enumerate(records)
             if r.get("kind") == "native_reply" and r.get("native_id") == reply and
             r.get("session_id") in (None, session)]
    if len(found) != 1:
        raise Conflict("accepted reply is not in the current native Session")
    for record in records[found[0] + 1:]:
        if record.get("kind") in ("input", "native_reply", "boundary") and record.get(
                "session_id") in (None, session):
            raise Conflict("native Session moved past the accepted delivery")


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
    intent = {"delivery": delivery, "evidence": goal["evidence"], "app": binding["app"]}
    if binding.get("app") == "pi":
        if not binding.get("pi_ref") or record["session_id"] != binding["pi_id"]:
            raise Conflict("retirement requires a verified local Pi Session")
        intent["leaf"] = record["source"].removeprefix("pi native transcript / ")
    elif binding.get("app") in FORMAT:
        fmt = FORMAT[binding["app"]]
        source = record["source"] or ""
        prefix = fmt + " native transcript / "
        session = record["session_id"]
        want = fmt + ":id:" + (session or "")
        bound = identity.canonical(binding.get("session"))
        recorded = identity.canonical(worker["native_session"])
        # A Codex terminal exposes no alma.session label. The accepted native
        # reply and the member's captured transcript Session are the identity
        # evidence; the current-Session proof is rechecked before exit.
        if (not session or (bound != want if bound else recorded != want) or
                not source.startswith(prefix) or not source.removeprefix(prefix)):
            # No auto-exit without an exact, recorded native Session.
            s._publish("retire-skip:" + delivery, goal["id"], "attention",
                       "Worker was not retired: accepted reply has no verified native Session")
            return
        intent.update({"session": session, "reply": source.removeprefix(prefix),
                       "worktree": worker["worktree"] or goal.get("project") or ""})
    else:
        raise Conflict("normal retirement requires a supported native runtime")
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
    intent = decode(action["intent"])
    if intent.get("app") != binding.get("app"):
        raise Conflict("retirement intent does not match the Worker runtime")
    if binding.get("pi_ref"):
        if pi_session.checked(binding,t) != intent["leaf"]:
            raise Conflict("native Session moved past the accepted delivery")
    else:
        _native_proof(h, t, binding, intent)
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
    # The HC readback is the receipt for every supported runtime. Claude carries
    # alma.session, Codex carries the admitted transcript Session in the intent,
    # and Pi additionally keeps its Session file.
    receipt = {k: terminal.get(k) for k in ("address","created_ms","pid","state","exit_code","finished_ms")}
    receipt.update({"core": binding["core"], "app": binding["app"]})
    native_session = binding.get("pi_id") or binding.get("session")
    intent = decode(action["intent"])
    if not native_session and intent.get("session") and binding.get("app") in FORMAT:
        native_session = FORMAT[binding["app"]] + ":id:" + intent["session"]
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
