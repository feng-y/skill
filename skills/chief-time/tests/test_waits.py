import sys
import tempfile
import time
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time.store import Store, Conflict
from chief_time.views import brief, claim_context, inspect_todo


def binding(address="t1", pid=100):
    return {"address": address, "core": "core-test", "created_ms": 1, "pid": pid,
            "foreground_pid": pid, "app": "claude-code", "session": None}


class WaitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(str(Path(self.tmp.name) / "profile"))
        self.g = self.s.activate(binding(), auto=True)["generation"]
        self.s.create_todo("a", "ship", "proof", ["send"], auto=True)

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def drain(self):
        wake = self.s.prepare_wake(self.g)
        if wake:
            events = self.s.claim(wake, self.g)
            self.s.settle(wake, self.g, "seen", quiet=True)
            return [e["kind"] for e in events]
        return []

    def wait(self, condition="user confirms the Friday release window", due=600):
        return self.s.set_wait("a", self.s.todo("a")["revision"], self.g, condition, due)

    def test_routine_observation_during_a_wait_does_not_wake(self):
        self.drain()
        self.wait()
        self.s.event("obs-1", "a", "worker.inspect", {"status": "busy"})
        self.assertIsNone(self.s.prepare_wake(self.g))
        row = self.s.row("SELECT settled,disposition FROM inbox WHERE id='obs-1'")
        self.assertEqual(1, row["settled"])
        self.assertTrue(row["disposition"].startswith("recorded during wait "))

    def test_an_armed_eta_timer_keeps_routine_observations_quiet_until_it_fires(self):
        self.drain()
        self.s.timer("pipeline-eta", "a", time.time() + 2400, {"reason": "check pipeline 9917 at its ETA"})
        self.s.event("obs-2", "a", "worker.inspect", {"status": "idle"})
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.assertEqual("recorded before timer pipeline-eta; no wake",
                         self.s.row("SELECT disposition FROM inbox WHERE id='obs-2'")["disposition"])
        self.s.event("post-1", "a", "worker.post", {"text": "pipeline failed"})
        self.assertEqual(["worker.post"], self.drain())

    def test_a_watching_topic_lists_the_todos_it_hears_about(self):
        self.s.create_topic("T1", "export rework")
        self.s.create_topic("T2", "release desk")
        self.s.change_todo("a", self.s.todo("a")["revision"], topic="T1")
        self.s.watch(["a"], "T2", self.g)
        self.assertEqual((["a"], []), (self.s.topic("T1")["todos"], self.s.topic("T1")["watching"]))
        self.assertEqual(([], ["a"]), (self.s.topic("T2")["todos"], self.s.topic("T2")["watching"]))

    def test_a_real_change_releases_the_wait_and_wakes(self):
        self.drain()
        self.wait()
        self.s.event("spec", "a", "rook.spec_changed", {"version": "x@2"})
        self.assertIsNone(self.s.open_wait("a"))
        self.assertEqual(["rook.spec_changed"], self.drain())
        closed = self.s.row("SELECT closed_by FROM waits WHERE todo_id='a'")
        self.assertEqual("rook.spec_changed", closed["closed_by"])

    def test_the_due_check_wakes_once_with_the_condition(self):
        self.drain()
        w = self.wait()
        self.assertEqual(1, self.s.fire_timers(time.time() + 601))
        self.assertEqual(0, self.s.fire_timers(time.time() + 1200))
        wake = self.s.prepare_wake(self.g)
        events = self.s.claim(wake, self.g)
        self.assertEqual([("wait.due", "user confirms the Friday release window")], [(e["kind"], e["payload"]["condition"]) for e in events])
        self.assertEqual("wait.due", self.s.row("SELECT closed_by FROM waits WHERE id=?", (w["id"],))["closed_by"])

    def test_rearming_the_same_condition_is_one_wait(self):
        first = self.wait()
        again = self.wait()
        self.assertEqual(first["id"], again["id"])
        other = self.wait("release window opens")
        self.assertNotEqual(first["id"], other["id"])
        self.assertEqual("replaced", self.s.row("SELECT closed_by FROM waits WHERE id=?", (first["id"],))["closed_by"])
        self.assertEqual(1, self.s.row("SELECT COUNT(*) AS n FROM timers WHERE id LIKE 'wait:%' AND fired=0 AND cancelled=0")["n"])

    def test_a_wait_replaces_the_generic_follow_up(self):
        self.drain()
        self.assertTrue(self.s.ensure_followups(delay=1))
        self.wait()
        self.assertEqual([], self.s.ensure_followups(delay=1))
        self.assertEqual(["wait:"], [r["id"][:5] for r in self.s.rows("SELECT id FROM timers WHERE fired=0 AND cancelled=0")])

    def test_a_wait_needs_a_condition_and_a_bounded_due(self):
        rev = self.s.todo("a")["revision"]
        with self.assertRaises(Conflict):
            self.s.set_wait("a", rev, self.g, " ", 600)
        with self.assertRaises(Conflict):
            self.s.set_wait("a", rev, self.g, "x", 5)
        with self.assertRaises(Conflict):
            self.s.set_wait("a", rev + 1, self.g, "x", 600)

    def test_chief_closes_a_wait_only_with_its_observed_reason(self):
        self.wait()
        with self.assertRaises(Conflict):
            self.s.close_wait("a", self.g, " ")
        self.assertEqual({"todo": "a", "closed": "wait", "reason": "user confirmed in chat"},
                         self.s.close_wait("a", self.g, "user confirmed in chat"))
        self.assertIsNone(self.s.open_wait("a"))
        with self.assertRaises(Conflict):
            self.s.close_wait("a", self.g, "again")

    def test_user_decision_closes_on_the_users_own_later_message(self):
        early = self.s.group_input("unrelated earlier line")
        t = self.s.ask("a", self.s.todo("a")["revision"], self.g, "Ship on Friday?", "release risk")
        with self.assertRaises(Conflict):
            self.s.answer_from_chat("a", self.g, early)
        reply = self.s.group_input("yes, Friday")
        out = self.s.answer_from_chat("a", self.g, reply)
        self.assertEqual({"todo": "a", "closed": "decision", "source": reply}, out)
        after = self.s.todo("a")
        self.assertEqual(("active", None, "yes, Friday"), (after["status"], after["decision"], after["decision_answer"]["answer"]))
        self.assertEqual(1, self.s.row("SELECT seen FROM outbox WHERE id=?", ("decision:" + t["decision_id"],))["seen"])
        self.assertEqual("yes, Friday", self.s.row("SELECT body FROM outbox WHERE id=?", ("answer:" + t["decision_id"],))["body"])
        self.s.create_todo("b", "other", "proof", ["send"], auto=True)
        self.s.ask("b", self.s.todo("b")["revision"], self.g, "Which region?", "latency")
        with self.assertRaises(Conflict):
            self.s.answer_from_chat("b", self.g, reply)

    def test_completing_the_todo_closes_its_wait(self):
        self.wait()
        self.s.change_todo("a", self.s.todo("a")["revision"], status="completed", evidence=["accepted by user"])
        self.assertEqual("todo completed", self.s.row("SELECT closed_by FROM waits WHERE todo_id='a'")["closed_by"])

    def test_brief_and_inspect_show_the_open_wait(self):
        w = self.wait()
        self.assertEqual([w["id"]], [r["id"] for r in brief(self.s)["waits"]])
        self.assertEqual("user confirms the Friday release window", inspect_todo(self.s, "a")["wait"]["condition"])

    def test_notice_is_one_short_line_on_a_visible_settlement(self):
        self.s.event("e1", "a", "todo.changed", {})
        wake = self.s.prepare_wake(self.g)
        self.s.claim(wake, self.g)
        for bad in ({"notice": "x" * 81}, {"notice": "a\nb"}, {"notice": "ok", "quiet": True}):
            with self.assertRaises(Conflict):
                self.s.settle(wake, self.g, "done", **bad)
        self.s.settle(wake, self.g, "done", notice="PR opened for ship")
        self.assertEqual("PR opened for ship", self.s.row("SELECT notice FROM outbox WHERE id=?", ("wake:" + wake,))["notice"])


class WatchAndTopicCursorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(str(Path(self.tmp.name) / "profile"))
        self.g = self.s.activate(binding(), auto=True)["generation"]
        self.s.create_topic("T1", "first direction")
        self.s.create_topic("T2", "second direction")
        self.s.create_todo("a", "ship", "proof", ["send"], auto=True, topic="T1")
        self.s.topic_events("T1", advance=True)

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def test_watch_moves_follow_ups_to_the_watching_topic(self):
        self.s.event("before", "a", "todo.changed", {})
        self.s.watch(["a"], "T2", self.g)
        self.s.event("after", "a", "todo.changed", {})
        topics = {r["id"]: r["topic_id"] for r in self.s.rows("SELECT id,topic_id FROM inbox WHERE id IN ('before','after')")}
        self.assertEqual({"before": "T1", "after": "T2"}, topics)

    def test_topic_check_in_wakes_that_topic(self):
        self.s.timer("t2-check", None, time.time(), {"reason": "look at T2"}, topic="T2")
        self.s.fire_timers(time.time() + 1)
        self.assertEqual("T2", self.s.row("SELECT topic_id FROM inbox WHERE id='timer:t2-check'")["topic_id"])
        with self.assertRaises(Conflict):
            self.s.timer("orphan", None, time.time(), {"reason": "x"})
        with self.assertRaises(Conflict):
            self.s.timer("wait:forged", "a", time.time(), {"reason": "x"})

    def test_an_automatic_read_moves_the_cursor_only_when_its_wake_settles(self):
        self.s.event("e1", "a", "todo.changed", {})
        wake = self.s.prepare_wake(self.g)
        events = self.s.claim(wake, self.g)
        context = claim_context(self.s, wake, events)
        self.assertEqual([("T1", {"todo.changed": 1})], [(t["id"], t["since"]) for t in context["topics"]])
        with self.assertRaises(Conflict):
            self.s.read_topic_in_wake("T1", "not-a-wake", self.g)
        self.assertEqual(["e1"], [e["id"] for e in self.s.read_topic_in_wake("T1", wake, self.g)])
        self.assertEqual(["e1"], [e["id"] for e in self.s.topic_events("T1")], "unsettled read keeps the cursor")
        self.s.settle(wake, self.g, "handled")
        self.assertEqual([], self.s.topic_events("T1"))
        self.assertEqual(wake, self.s.topic("T1")["cursor_wake"])

    def test_a_turn_that_dies_before_settling_rereads_the_same_events(self):
        self.s.event("e1", "a", "todo.changed", {})
        wake = self.s.prepare_wake(self.g)
        self.s.claim(wake, self.g)
        self.s.read_topic_in_wake("T1", wake, self.g)
        self.s.recover_running(wake, self.g, "turn ended without settle")
        self.assertEqual(["e1"], [e["id"] for e in self.s.topic_events("T1")])

    def test_claim_context_carries_topic_memory_and_the_charter(self):
        self.s.note("n-topic", "lesson", "topic:T1", "staging DB is shared", "user")
        self.s.note("n-pref", "preference", "global", "never deploy on Friday", "user")
        self.s.note("n-other", "lesson", "topic:T2", "other direction", "user")
        self.s.event("e1", "a", "todo.changed", {})
        wake = self.s.prepare_wake(self.g)
        context = claim_context(self.s, wake, self.s.claim(wake, self.g))
        self.assertEqual(["n-topic"], [m["id"] for m in context["topics"][0]["memory"]])
        self.assertEqual(["n-pref"], [m["id"] for m in context["charter"]])
        self.assertIn("n-topic", [m["id"] for m in inspect_todo(self.s, "a")["memory"]])


class DelegationTopicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(str(Path(self.tmp.name) / "profile"))
        self.g = self.s.activate(binding(), auto=True)["generation"]

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def topic_for(self, mid, topic=None):
        with self.s.tx():
            return self.s.delegation_topic(mid, topic)

    def test_the_users_delegation_becomes_its_own_topic_once(self):
        mid = self.s.group_input("把导出重构做完并上线验证", "m1234567890")
        tid = self.topic_for(mid)
        self.assertEqual("T-m1234567", tid)
        t = self.s.topic(tid)
        self.assertEqual(("把导出重构做完并上线验证", mid), (t["goal"], t["source"]))
        self.assertEqual(tid, self.topic_for(mid, {"id": "ignored-second-time"}))
        self.assertEqual(tid, self.s.row("SELECT topic_id FROM inbox WHERE id=?", ("group:" + mid,))["topic_id"])

    def test_an_existing_topic_is_associated_not_invented(self):
        self.s.create_topic("T1", "direction")
        mid = self.s.group_input("另一个子任务", "m2")
        self.assertEqual("T1", self.topic_for(mid, "T1"))
        with self.assertRaises(Conflict):
            self.topic_for(mid, "T-missing")
        with self.assertRaises(Conflict):
            self.topic_for("no-such-message")
        with self.assertRaises(Conflict):
            self.topic_for(mid, {"goal": "Chief-authored direction"})

    def test_a_create_intent_without_a_topic_keeps_its_pre_topic_request_id(self):
        from chief_time import rook
        spec = {"message": "m1", "title": "t", "description": "d", "projectId": "P1", "authority": ["send"],
                "details": {"criteria": ["c"], "plan": "p", "priority": "high", "relatedUrl": "", "evidence": []}}
        self.assertEqual("6ccfe7e5-1578-446b-90e9-8a455bddf06c",
                         rook.request_id("chiefiso", "createTask", rook._desired(spec)),
                         "the requestId cc554a2 computed for this spec; a change would duplicate a replayed Rook Task")


if __name__ == "__main__":
    unittest.main()
