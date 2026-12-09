"""A Topic owns a direction, its brief and an event cursor; a Todo is one task under it."""
import sys
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time.store import Store, Conflict


def binding(address="t1", pid=100):
    return {"address": address, "core": "core-test", "created_ms": 1, "pid": pid,
            "foreground_pid": pid, "app": "claude-code", "session": None}


class TopicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(self.tmp.name)
        self.g = self.s.activate(binding(), auto=True)["generation"]

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def test_topic_owns_multiple_todos_and_brief_groups_them(self):
        from chief_time.views import brief, inspect_todo
        self.s.create_topic("T1", "direction", brief="ship the export rework")
        self.s.create_todo("a", "one", "proof", ["send"], auto=True, topic="T1")
        self.s.create_todo("b", "two", "proof", ["send"], auto=True, topic="T1")
        self.s.create_todo("c", "loose", "proof", ["send"], auto=True)
        self.assertEqual({"a", "b"}, set(self.s.topic("T1")["todos"]))
        data = brief(self.s)
        self.assertEqual([("T1", {"a", "b"})], [(t["id"], set(t["todos"])) for t in data["topics"]])
        self.assertEqual("T1", inspect_todo(self.s, "a")["topic"]["id"])
        self.assertIsNone(inspect_todo(self.s, "c")["topic"])

    def test_since_last_turn_uses_the_topic_cursor(self):
        self.s.create_topic("T1", "direction")
        self.s.create_todo("a", "one", "proof", ["send"], auto=True, topic="T1")
        self.assertEqual(["todo:a:1"], [e["id"] for e in self.s.topic_events("T1")])
        self.assertEqual(["todo:a:1"], [e["id"] for e in self.s.topic_events("T1")],
                         "a read without advance does not move the cursor")
        self.s.topic_events("T1", advance=True)
        self.assertEqual([], self.s.topic_events("T1"))
        self.s.event("later", "a", "worker.post", {"note": "x"})
        self.assertEqual(["later"], [e["id"] for e in self.s.topic_events("T1")])

    def test_unknown_topic_is_rejected_before_any_effect(self):
        with self.assertRaisesRegex(Conflict, "unknown topic"):
            self.s.create_todo("a", "one", "proof", ["send"], auto=True, topic="nope")
        self.assertFalse(self.s.row("SELECT id FROM todos WHERE id='a'"))

    def test_automatic_chief_cannot_move_a_todo_to_another_topic(self):
        self.s.create_topic("T1", "direction")
        self.s.create_topic("T2", "other direction")
        self.s.create_todo("a", "one", "proof", ["send"], auto=True, topic="T1")
        t = self.s.todo("a")
        with self.assertRaisesRegex(Conflict, "cannot change user authority"):
            self.s.change_todo("a", t["revision"], generation=self.g, topic="T2")
        self.assertEqual("T1", self.s.todo("a")["topic_id"])

    def test_cli_creates_and_shows_a_topic(self):
        import json
        import os
        import subprocess
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
        env.pop("HC_TERMINAL_ID", None)

        def run(*args):
            p = subprocess.run([sys.executable, "-m", "chief_time.cli", "--root", self.tmp.name, *args],
                               capture_output=True, text=True, env=env)
            self.assertEqual(0, p.returncode, p.stderr)
            return json.loads(p.stdout)

        self.assertEqual("T1", run("topic-add", "T1", "direction", "--brief", "first direction")["id"])
        run("add", "a", "one", "--acceptance", "proof", "--auto", "--topic", "T1")
        shown = run("topic-show", "T1", "--advance")
        self.assertEqual(["a"], shown["todos"])
        self.assertEqual(["todo:a:1"], [e["id"] for e in shown["events"]])
        self.assertEqual([], run("topic-show", "T1")["events"])
        self.assertEqual("T1", run("inspect", "a")["topic"]["id"])

    def test_v7_profile_migrates_with_its_todos(self):
        self.s.create_todo("a", "one", "proof", ["send"], auto=True)
        self.s.db.execute("ALTER TABLE todos DROP COLUMN topic_id")
        self.s.db.execute("DROP TABLE topics")
        self.s.db.execute("PRAGMA user_version=7")
        self.s.close()
        old = Store(self.tmp.name)
        try:
            self.assertEqual(8, old.db.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual(("one", None), (old.todo("a")["goal"], old.todo("a")["topic_id"]))
            old.create_topic("T1", "direction")
            self.assertEqual("T1", old.change_todo("a", 1, topic="T1")["topic_id"])
        finally:
            old.close()


if __name__ == "__main__":
    unittest.main()
