"""Claude Code and Codex normal exit: readiness first, then the HC exit receipt."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time import native_reader, retirement
from chief_time.store import Conflict, Store, decode, encode

SID = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
RULE = "─" * 40


def binding(address, app, pid=10, session=SID):
    fmt = "claude" if app == "claude-code" else "codex"
    return {"address": address, "app": app, "core": "core", "created_ms": 42, "pid": pid,
            "foreground_pid": pid, "session": fmt + ":id:" + session if session else None}


class ExitHC:
    def __init__(self, terminal, text):
        self.terminal = terminal
        self.text = text
        self.sent = []

    def read(self, address):
        return self.terminal

    def checked(self, b):
        return self.terminal

    def core(self, address):
        return "core"

    def call(self, *args, **kw):
        if args[0] == "read":
            return {"text": self.text}
        raise AssertionError(args)

    def send(self, b, message, **kw):
        self.sent.append(message)
        return {"sent": True}


class RetirementRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Store(Path(tmp.name) / "profile")
        self.addCleanup(self.s.close)
        self.g = self.s.activate({"address": "chief", "app": "codex"}, auto=True)["generation"]
        self.s.create_todo("work", "goal", "proof", ["send", "retire"], auto=True)
        self.records = [{"kind": "native_reply", "native_id": "reply-1", "session_id": SID,
                         "created": 1, "body": "done"}]
        self.current_session = SID

    def completed(self, app="claude-code", session=SID, label=SID, recorded=None, record_session=None):
        b = binding("w1", app, session=session)
        self.s.bind("work", b)
        worker = self.s.rows("SELECT * FROM workers WHERE todo_id='work'")[0]
        if recorded:
            self.s.db.execute("UPDATE workers SET native_session=? WHERE worker_id=?",
                              (recorded, worker["worker_id"]))
            worker = self.s.rows("SELECT * FROM workers WHERE todo_id='work'")[0]
        fmt = "claude" if app == "claude-code" else "codex"
        sid = session if record_session is None else record_session
        self.s.db.execute(
            "INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,created,sender,worker_id)"
            " VALUES('send1','work',?,1,'send',?,?,'confirmed',1,1,'chief',?)",
            (self.g, encode(b), encode({"message": "finish"}), worker["worker_id"]))
        self.s.db.execute(
            "INSERT INTO group_native(id,member,todo_id,role,address,kind,body,source,relation,session_id,created,captured,worker_id)"
            " VALUES('r1',?, 'work','worker','w1','native_reply','done',?, 'chief-msg:send1',?,1,1,?)",
            (worker["worker_id"], fmt + " native transcript / reply-1", sid, worker["worker_id"]))
        self.s.change_todo("work", 1, generation=self.g, status="completed",
                           evidence=["accepted delivery"], delivery="r1")
        self.retire = self.s.row("SELECT * FROM actions WHERE kind='retire'")
        self.terminal = {"address": "w1", "state": "live", "status": {"state": "idle"},
                         "pid": 10, "created_ms": 42, "foreground": {"pid": 10},
                         "labels": {"chief.profile": self.s.profile()["id"], "chief.role": "worker",
                                    "chief.member": worker["worker_id"], "chief.todo": "work",
                                    "alma.session": fmt + ":id:" + label, "alma.session.fg": "10"}}
        return b

    def advance(self, text, records=None):
        h = ExitHC(self.terminal, text)
        def native(h, address, req):
            if req.get("op") == "current":
                return {"session_id": self.current_session, "path": "/tmp/transcript"}
            return {"records": self.records if records is None else records}
        with mock.patch.object(retirement.group, "native_request", side_effect=native):
            retirement.advance(self.s, h)
        return h

    def finish(self):
        self.terminal.update(state="finished", exit_code=0, finished_ms=100)

    def test_claude_exits_with_exit_and_keeps_its_native_session(self):
        self.completed("claude-code")
        self.assertEqual({"session": SID, "reply": "reply-1"},
                         {k: decode(self.retire["intent"])[k] for k in ("session", "reply")})
        h = self.advance(RULE + "\n❯ \n" + RULE + "\n  ➜ [Opus]")
        self.assertEqual(["/exit"], h.sent)
        self.assertEqual("unknown", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])
        self.finish()
        self.advance(RULE + "\n❯ \n" + RULE)
        receipt = decode(self.s.row("SELECT receipt FROM actions WHERE kind='retire'")["receipt"])
        self.assertEqual(("claude-code", "claude:id:" + SID), (receipt["app"], receipt["session_id"]))
        self.assertEqual("normal exit", self.s.row("SELECT reason FROM binding_history")["reason"])
        self.assertEqual("claude:id:" + SID,
                         self.s.row("SELECT native_session FROM binding_history")["native_session"])
        self.assertEqual([], self.s.workers(active_only=False))

    def test_codex_exits_with_quit(self):
        self.completed("codex")
        h = self.advance("› Ask Codex to do anything\n\n  GPT-6.2-Sol high · Ready\n  Main [default]\n  ← for agents")
        self.assertEqual(["/quit"], h.sent)
        self.finish()
        self.advance("› Ask Codex to do anything")
        receipt = decode(self.s.row("SELECT receipt FROM actions WHERE kind='retire'")["receipt"])
        self.assertEqual(("codex", "codex:id:" + SID), (receipt["app"], receipt["session_id"]))

    def test_codex_without_alma_session_uses_the_captured_transcript(self):
        self.completed("codex", session=None, recorded="codex:id:" + SID, record_session=SID)
        self.assertIsNotNone(self.s.row("SELECT * FROM actions WHERE kind='retire'"))
        h = self.advance("› Ask Codex to do anything\n\n  GPT-6.2-Sol high · Ready\n  ← for agents")
        self.assertEqual(["/quit"], h.sent)
        self.finish()
        self.advance("› Ask Codex to do anything")
        receipt = decode(self.s.row("SELECT receipt FROM actions WHERE kind='retire'")["receipt"])
        self.assertEqual(("codex", "codex:id:" + SID), (receipt["app"], receipt["session_id"]))
        self.assertEqual("codex:id:" + SID,
                         self.s.row("SELECT native_session FROM binding_history")["native_session"])
        self.assertEqual([], self.s.workers(active_only=False))

    def test_codex_current_transcript_must_match_the_accepted_session(self):
        self.completed("codex", session=None, recorded="codex:id:" + SID, record_session=SID)
        self.current_session = OTHER
        h = self.advance("› Ask Codex to do anything\n\n  GPT-6.2-Sol high · Ready")
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_codex_without_a_native_session_is_not_retired(self):
        self.completed("codex", session=None)
        self.assertIsNone(self.s.row("SELECT * FROM actions WHERE kind='retire'"))
        self.assertIn("no verified native Session",
                      self.s.row("SELECT body FROM outbox WHERE id='retire-skip:r1'")["body"])
        h = self.advance("› Ask Codex to do anything")
        self.assertEqual([], h.sent)
        self.assertEqual(1, len(self.s.workers(active_only=False)))

    def test_accepted_reply_must_be_the_last_native_turn(self):
        self.completed()
        h = self.advance(RULE + "\n❯ \n" + RULE, records=self.records + [
            {"kind": "input", "native_id": "later", "session_id": SID, "created": 2, "body": "more work"}])
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_current_session_must_match_the_accepted_reply(self):
        self.completed()
        # A verified reply in a different Session is not the Worker's current turn.
        self.terminal["labels"]["alma.session"] = "claude:id:" + OTHER
        h = self.advance(RULE + "\n❯ \n" + RULE)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_accepted_reply_must_be_present_in_the_transcript(self):
        self.completed()
        h = self.advance(RULE + "\n❯ \n" + RULE, records=[])
        self.assertEqual([], h.sent)

    def test_an_unsent_draft_blocks_the_exit(self):
        self.completed()
        h = self.advance(RULE + "\n❯ 合入 !456\n" + RULE)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_a_multiline_draft_blocks_the_exit(self):
        self.completed()
        h = self.advance(RULE + "\n❯ first line\n  second line\n" + RULE)
        self.assertEqual([], h.sent)

    def test_a_history_prompt_outside_the_input_area_is_ignored(self):
        self.completed()
        h = self.advance("❯ /exit\nold answer\n" + RULE + "\n❯ \n" + RULE)
        self.assertEqual(["/exit"], h.sent)

    def test_a_stale_codex_prompt_is_not_the_current_input(self):
        self.completed("codex")
        h = self.advance("› Ask Codex to do anything\n  • previous answer\n  GPT-6.2-Sol high")
        self.assertEqual([], h.sent)

    def test_a_near_codex_placeholder_is_not_empty_input(self):
        self.completed("codex")
        h = self.advance("› Ask Codex to do something")
        self.assertEqual([], h.sent)

    def test_a_native_dialog_blocks_the_exit(self):
        self.completed()
        h = self.advance("Hooks need review\n2 hooks need review before they can run.")
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_another_unresolved_action_blocks_the_exit(self):
        self.completed()
        self.s.db.execute(
            "INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,created,sender)"
            " VALUES('other','work',?,2,'send','{}','{}','prepared',2,2,'chief')", (self.g,))
        h = self.advance(RULE + "\n❯ \n" + RULE)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])


class CodexCurrentSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cwd = "/tmp/work"
        self.since = 1000.0

    def session(self, sid, created):
        path = self.root / "sessions" / "2026" / "12" / "12" / ("rollout-2026-12-12T00-00-00-" + sid + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        path.write_text(json.dumps({"timestamp": stamp, "type": "session_meta",
                                    "payload": {"timestamp": stamp, "cwd": self.cwd}}) + "\n")
        os.utime(path, (max(created, 1001), max(created, 1001)))
        return path

    def current(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root)}):
            return native_reader.current("codex", self.cwd, self.since)

    def test_a_single_session_created_for_this_launch_is_current(self):
        sid = "11111111-1111-4111-8111-111111111111"
        self.session(sid, 1001)
        self.assertEqual(sid, self.current()["session_id"])

    def test_a_second_session_after_launch_makes_the_proof_ambiguous(self):
        self.session("11111111-1111-4111-8111-111111111111", 1001)
        self.session("22222222-2222-4222-8222-222222222222", 1030)
        self.assertIsNone(self.current()["session_id"])
        self.assertEqual(2, len(self.current()["candidates"]))

    def test_a_session_created_before_launch_is_not_the_current_session(self):
        self.session("11111111-1111-4111-8111-111111111111", 900)
        self.assertIsNone(self.current()["session_id"])


if __name__ == "__main__":
    unittest.main()
