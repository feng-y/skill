"""A finished Chief is replaced once; a native dialog is never typed into."""
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time.store import Store
from chief_time import cli, deployment


def binding(address, pid=1, app="codex"):
    return {"address": address, "core": "core", "created_ms": pid * 100, "pid": pid,
            "foreground_pid": pid, "app": app, "session": None}


class RecoveryHC:
    def __init__(self):
        self.terminals = {}
        self.calls = []
        self.next_terminal = "new"

    def add(self, b, state="live", status="idle", text=""):
        self.terminals[b["address"]] = {
            "address": b["address"], "state": state, "reported": True,
            "status": {"state": status, "app": b["app"]} if state == "live" else None,
            "cwd": "/chief", "foreground": {"pid": b["foreground_pid"], "cwd": "/chief"},
            "binding": b, "labels": {}, "text": text}
        return b

    def read(self, address):
        if address not in self.terminals:
            from chief_time.bridge import HCError
            raise HCError("missing", "not_found")
        return self.terminals[address]

    def core(self, address):
        return "core"

    def identify(self, address, t=None):
        return dict((t or self.read(address))["binding"])

    def checked(self, b):
        t = self.read(b["address"])
        from chief_time.bridge import same_identity
        if t["state"] != "live" or not same_identity(b, t["binding"]):
            from chief_time.store import Conflict
            raise Conflict("identity changed")
        return t

    def session_directory(self, machine=None):
        return {}

    def call(self, *args, **kw):
        self.calls.append(args)
        if args[0] == "ls":
            return {"terminals": [{"address": a, "state": t["state"]} for a, t in self.terminals.items()]}
        if args[0] == "label":
            t = self.read(args[1])
            for value in args[2:]:
                key, val = value.split("=", 1)
                t["labels"][key] = val
            return {}
        if args[0] == "read":
            return {"text": self.terminals[args[1]]["text"]}
        if args[0] == "run":
            name = args[args.index("--name") + 1] if "--name" in args else ""
            if name.startswith("chief-ctl-"):
                b = binding(self.next_terminal, 99)
                self.add(b)
                return {"address": self.next_terminal}
            return {"address": "loop"}
        raise AssertionError(args)


class ChiefRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name))
        self.addCleanup(self.s.close)
        self.h = RecoveryHC()
        self.old = binding("old", 1)
        self.h.add(self.old)
        self.s.activate(self.old, auto=True)
        p = self.s.profile()
        self.h.terminals["old"]["labels"] = {"chief.profile": p["id"], "chief.member": p["id"],
                                             "chief.role": "controller"}
        self.s.save_launch_profile("codex", ["codex"])
        self.s.create_todo("t", "recover", "proof", [], auto=True)
        self.s.event("e1", "t", "todo.changed", {})

    def test_a_finished_controller_is_replaced_once_and_keeps_history(self):
        generation = self.s.profile()["generation"]
        wake = self.s.prepare_wake(generation)
        self.s.delivery(wake, "uncertain", {"reason": "no durable claim observed"})
        self.s.set_mode("stopped")
        self.h.terminals["old"]["state"] = "finished"
        result = deployment.start(self.s, self.h, None, "codex", None, True, False)
        self.assertEqual("started", result["state"])
        p = self.s.profile()
        self.assertEqual(("auto", "new"), (p["mode"], p["binding"]["address"]))
        history = self.s.row("SELECT * FROM binding_history WHERE member_id=?", (p["id"],))
        self.assertEqual("explicit replacement", history["reason"])
        self.assertEqual("old", __import__("json").loads(history["binding"])["address"])
        self.assertEqual("abandoned", self.s.row("SELECT state FROM wakes WHERE id=?", (wake,))["state"])
        self.assertEqual(0, self.s.row("SELECT COUNT(*) n FROM inbox WHERE settled=0 AND wake_id IS NOT NULL")["n"])
        self.assertEqual(1, sum("chief-ctl-" in (a[a.index("--name") + 1] if "--name" in a else "") for a in self.h.calls))
        self.assertTrue(any("chief-loop-" in (a[a.index("--name") + 1] if "--name" in a else "") for a in self.h.calls))

    def test_a_live_unusable_controller_is_not_duplicated(self):
        self.s.set_mode("stopped")
        self.h.terminals["old"]["binding"] = binding("old", 7)
        self.h.terminals["old"]["labels"] = {}
        with self.assertRaisesRegex(Exception, "live"):
            deployment.start(self.s, self.h, None, "codex", None, True, False)
        self.assertEqual("old", self.s.profile()["binding"]["address"])
        self.assertFalse(any("chief-ctl-" in (a[a.index("--name") + 1] if "--name" in a else "") for a in self.h.calls))

    def test_an_idle_hook_dialog_blocks_the_wake_before_send(self):
        self.h.terminals["old"]["text"] = ("SessionStart hooks\n2 hooks need review before they can run.\n"
                                           "space/enter toggle · esc back")
        result = cli.tick(self.s, self.h)
        self.assertEqual({"state": "native_dialog", "prompt": "hooks_review"}, result)
        self.assertFalse([a for a in self.h.calls if a[0] == "send"])
        self.assertEqual(0, self.s.row("SELECT COUNT(*) n FROM wakes")["n"])


if __name__ == "__main__":
    unittest.main()
