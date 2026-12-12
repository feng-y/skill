"""Claude Code and Codex normal exit: readiness first, then the HC exit receipt."""
import json
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time import retirement
from chief_time.store import Conflict, Store, decode, encode


def binding(address, app, pid=10, session=None):
    return {"address": address, "app": app, "core": "core", "created_ms": 42, "pid": pid,
            "foreground_pid": pid, "session": session}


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

    def completed(self, app="claude-code", session=None):
        b = binding("w1", app, session=session)
        self.s.bind("work", b)
        worker = self.s.rows("SELECT * FROM workers WHERE todo_id='work'")[0]
        self.s.db.execute(
            "INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,created,sender,worker_id)"
            " VALUES('send1','work',?,1,'send',?,?,'confirmed',1,1,'chief',?)",
            (self.g, encode(b), encode({"message": "finish"}), worker["worker_id"]))
        self.s.db.execute(
            "INSERT INTO group_native(id,member,todo_id,role,address,kind,body,source,relation,session_id,created,captured,worker_id)"
            " VALUES('r1',?, 'work','worker','w1','native_reply','done','test','chief-msg:send1',?,1,1,?)",
            (worker["worker_id"], session, worker["worker_id"]))
        self.s.change_todo("work", 1, generation=self.g, status="completed",
                           evidence=["accepted delivery"], delivery="r1")
        self.retire = self.s.row("SELECT * FROM actions WHERE kind='retire'")
        self.terminal = {"address": "w1", "state": "live", "status": {"state": "idle"},
                         "pid": 10, "created_ms": 42,
                         "labels": {"chief.profile": self.s.profile()["id"], "chief.role": "worker",
                                    "chief.member": worker["worker_id"], "chief.todo": "work"}}
        return b

    def finish(self):
        self.terminal.update(state="finished", exit_code=0, finished_ms=100)

    def test_claude_exits_with_exit_and_keeps_its_native_session(self):
        b = self.completed("claude-code", "claude:id:session-1")
        h = ExitHC(self.terminal, "❯ ")
        retirement.advance(self.s, h)
        self.assertEqual(["/exit"], h.sent)
        self.assertEqual("unknown", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])
        self.finish()
        retirement.advance(self.s, h)
        receipt = decode(self.s.row("SELECT receipt FROM actions WHERE kind='retire'")["receipt"])
        self.assertEqual(("claude-code", "claude:id:session-1"), (receipt["app"], receipt["session_id"]))
        self.assertEqual("normal exit", self.s.row("SELECT reason FROM binding_history")["reason"])
        self.assertEqual("claude:id:session-1", self.s.row("SELECT native_session FROM binding_history")["native_session"])
        self.assertEqual([], self.s.workers(active_only=False))

    def test_codex_exits_with_quit(self):
        self.completed("codex")
        h = ExitHC(self.terminal, "› Ask Codex to do anything")
        retirement.advance(self.s, h)
        self.assertEqual(["/quit"], h.sent)
        self.finish()
        retirement.advance(self.s, h)
        receipt = decode(self.s.row("SELECT receipt FROM actions WHERE kind='retire'")["receipt"])
        self.assertEqual("codex", receipt["app"])
        self.assertNotIn("session_id", receipt)

    def test_an_unsent_draft_blocks_the_exit(self):
        self.completed()
        h = ExitHC(self.terminal, "❯ 合入 !456")
        retirement.advance(self.s, h)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_a_native_dialog_blocks_the_exit(self):
        self.completed()
        h = ExitHC(self.terminal, "Hooks need review\n2 hooks need review before they can run.")
        retirement.advance(self.s, h)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])

    def test_another_unresolved_action_blocks_the_exit(self):
        self.completed()
        self.s.db.execute(
            "INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,created,sender)"
            " VALUES('other','work',?,2,'send','{}','{}','prepared',2,2,'chief')", (self.g,))
        h = ExitHC(self.terminal, "❯ ")
        retirement.advance(self.s, h)
        self.assertEqual([], h.sent)
        self.assertEqual("prepared", self.s.row("SELECT state FROM actions WHERE kind='retire'")["state"])


if __name__ == "__main__":
    unittest.main()
