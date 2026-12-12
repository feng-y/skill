"""ChatGPT handoff into a catalog Thread: creation, idempotency, conflicts and receipts on real Profiles."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time import handoff
from chief_time.store import Conflict, Store


class HC:
    def __init__(self):
        self.calls = []

    def checked(self, binding):
        return {}

    def call(self, *args):
        self.calls.append(args)
        return {}


class HandoffTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.catalog = self.base / "goals"
        self.plan = self.base / "plan.md"
        self.plan.write_text("# Plan\n只读检查。\n")
        self.starts = []

        def start(s, h, terminal, profile, cwd, automatic, replace):
            self.starts.append(profile)
            s.activate({"address": "t9"}, auto=True)
            return {"state": "started"}

        for mock in (patch.object(handoff, "start", start), patch.dict(os.environ)):
            mock.start()
            self.addCleanup(mock.stop)
        os.environ.pop("HC_TERMINAL_ID", None)
        os.environ["CHIEF_TIME_WEB_URL"] = "http://127.0.0.1:1"

    def body(self, **kw):
        return {"requestId": "req-1", "source": {"system": "chatgpt", "conversation": "conv-a", "turn": "7"},
                "project": "Chief Time", "title": "只读检查", "summary": "检查打包并生成临时报告",
                "artifacts": [{"path": str(self.plan)}], **kw}

    def test_first_handoff_creates_one_thread_and_repeat_is_idempotent(self):
        first = handoff.handoff(self.catalog, HC(), self.body())
        self.assertTrue(first["created"])
        self.assertEqual("queued", first["message"]["state"])
        self.assertEqual("started", first["chief"]["state"])
        self.assertEqual("http://127.0.0.1:1/?thread=" + first["thread"], first["link"])
        self.assertNotIn("cap=", json.dumps(first))
        again = handoff.handoff(self.catalog, HC(), self.body())
        self.assertFalse(again["created"])
        self.assertEqual((first["thread"], first["message"]["id"]), (again["thread"], again["message"]["id"]))
        self.assertEqual(["chief"], self.starts)
        root = self.catalog / first["thread"]
        with closing(Store(root)) as s:
            inputs = s.rows("SELECT body FROM group_inputs")
            self.assertEqual(0, s.row("SELECT COUNT(*) n FROM todos")["n"])
        self.assertEqual(1, len(inputs))
        self.assertIn(str(self.plan), inputs[0]["body"])
        self.assertIn("只读检查", inputs[0]["body"])
        self.assertEqual(1, len(handoff.meta(root)["artifacts"]))

    def test_followup_from_same_source_maps_to_same_thread_and_conflicts_are_visible(self):
        first = handoff.handoff(self.catalog, HC(), self.body())
        follow = handoff.handoff(self.catalog, HC(), self.body(requestId="req-2", summary="追加：附上耗时"))
        self.assertEqual(first["thread"], follow["thread"])
        self.assertNotEqual(first["message"]["id"], follow["message"]["id"])
        with self.assertRaisesRegex(Conflict, "different content"):
            handoff.handoff(self.catalog, HC(), self.body(summary="同一个 requestId 的另一内容"))
        other = handoff.handoff(self.catalog, HC(), self.body(source={"system": "chatgpt", "conversation": "conv-b"}))
        self.assertNotEqual(first["thread"], other["thread"])
        self.assertEqual(2, len(list(self.catalog.glob("*/chief.db"))))

    def test_an_artifact_is_recorded_once_per_file_version_with_every_citing_request(self):
        first = handoff.handoff(self.catalog, HC(), self.body())
        handoff.handoff(self.catalog, HC(), self.body())
        handoff.handoff(self.catalog, HC(), self.body(requestId="req-2", summary="追加：同一方案"))
        root = self.catalog / first["thread"]
        items = handoff.meta(root)["artifacts"]
        self.assertEqual([["req-1", "req-2"]], [a["requests"] for a in items])
        self.plan.write_text("# Plan v2\n")
        handoff.handoff(self.catalog, HC(), self.body(requestId="req-3", summary="追加：方案已更新"))
        items = handoff.meta(root)["artifacts"]
        v1, v2 = (hashlib.sha256(b).hexdigest() for b in ("# Plan\n只读检查。\n".encode(), b"# Plan v2\n"))
        self.assertEqual([(["req-1", "req-2"], v1), (["req-3"], v2)], [(a["requests"], a["sha256"]) for a in items])

    def test_duplicates_written_before_identity_merge_are_folded(self):
        a = {"title": "plan.md", "path": "/p/plan.md", "sha256": "ab", "size": 3}
        legacy = [dict(a, request="req-1"), dict(a, request="req-2"), {"title": "x", "url": "https://x.test/a", "version": "1", "request": "req-1"},
                  {"title": "x", "url": "https://x.test/a", "version": "2", "request": "req-2"}]
        self.assertEqual([dict(a, requests=["req-1", "req-2"]), {"title": "x", "url": "https://x.test/a", "version": "1", "requests": ["req-1"]},
                          {"title": "x", "url": "https://x.test/a", "version": "2", "requests": ["req-2"]}], handoff.merge_artifacts(legacy))

    def test_delegated_handoff_pins_the_artifact_in_sqlite(self):
        delegate = {"id": "work", "goal": "检查方案", "acceptance": "有真实报告"}
        first = handoff.handoff(self.catalog, HC(), self.body(delegate=delegate))
        root = self.catalog / first["thread"]
        with closing(Store(root)) as s:
            rows = s.rows("SELECT id,todo_id,source_key FROM artifacts")
            self.assertEqual(1, len(rows))
            self.assertEqual(("work", "file:" + str(self.plan.resolve())), (rows[0]["todo_id"], rows[0]["source_key"]))
            self.assertIn(first["artifactCache"]["state"], ("written", "unchanged"))
            self.assertEqual([["req-1"]], [a["requests"] for a in s.artifact_list()])
        cache = handoff.meta(root)["artifacts"]
        self.assertTrue(cache[0]["artifact_id"])
        self.assertTrue(cache[0]["version_id"])
        again = handoff.handoff(self.catalog, HC(), self.body(delegate=delegate))
        self.assertFalse(again["created"])
        with closing(Store(root)) as s:
            self.assertEqual(1, s.row("SELECT COUNT(*) n FROM artifacts")["n"])
            self.assertEqual(1, s.row("SELECT COUNT(*) n FROM artifact_versions")["n"])

    def test_thread_link_uses_the_configured_entry_or_says_it_has_none(self):
        os.environ.pop("CHIEF_TIME_WEB_URL")
        first = handoff.handoff(self.catalog, HC(), self.body())
        self.assertEqual((None, "not_configured"), (first["link"], first["web"]))
        handoff.record_web_url(self.catalog, "http://127.0.0.1:2")
        status = handoff.status(self.catalog, first["thread"], "req-1")
        self.assertEqual(("http://127.0.0.1:2/?thread=" + first["thread"], "unreachable"), (status["link"], status["web"]))
        os.environ["CHIEF_TIME_WEB_URL"] = "http://127.0.0.1:3/"
        self.assertEqual("http://127.0.0.1:3/?thread=" + first["thread"], handoff.status(self.catalog, first["thread"])["link"])

    def test_invalid_request_creates_nothing(self):
        for bad in (self.body(artifacts=[{"path": "/no/such/plan.md"}]), self.body(summary=" "),
                    self.body(artifacts=[{"url": "https://x.test/a?token=1"}]), self.body(extra=1)):
            with self.assertRaises(Conflict):
                handoff.handoff(self.catalog, HC(), bad)
        self.assertEqual([], list(self.catalog.glob("*")))

    def test_delegate_creates_the_authorized_todo_once(self):
        d = {"goal": "生成临时报告", "acceptance": "报告文件存在且列出命令输出", "allow": ["launch", "send"]}
        r = handoff.handoff(self.catalog, HC(), self.body(delegate=d))
        handoff.handoff(self.catalog, HC(), self.body(delegate=d))
        with closing(Store(self.catalog / r["thread"])) as s:
            t = s.todo("work")
        self.assertEqual((["launch", "send"], "auto"), (sorted(t["authority"]), t["mode"]))
        with self.assertRaisesRegex(Conflict, "different scope"):
            handoff.handoff(self.catalog, HC(), self.body(requestId="req-3", delegate={**d, "allow": ["send"]}))

    def test_receipt_follows_the_durable_wake(self):
        r = handoff.handoff(self.catalog, HC(), self.body())
        state = lambda: handoff.status(self.catalog, r["thread"], "req-1")["message"]
        with closing(Store(self.catalog / r["thread"])) as s:
            g = s.profile()["generation"]
            s.db.execute("UPDATE inbox SET settled=1 WHERE kind='chief.started'")
            wake = s.prepare_wake(g)
            self.assertEqual(("queued", wake), (state()["state"], state()["wake"]))
            s.delivery(wake, "awaiting", {"started": True})
            self.assertEqual("delivered", state()["state"])
            s.claim(wake, g)
            s.settle(wake, g, "已读取方案并回复")
            self.assertEqual(("processed", "outbox:wake:" + wake), (state()["state"], state()["record"]))
            s.db.execute("INSERT INTO group_native(id,member,role,address,kind,body,source,relation,created,captured)"
                         " VALUES('r1','m','chief','t9','native_reply','收到','codex','chief-wake:'||?,1,1)", (wake,))
            self.assertEqual(("replied", "native:r1"), (state()["state"], state()["reply"]))

    def test_blocked_chief_is_reported_and_nothing_is_queued(self):
        def blocked(*a):
            raise Conflict("native runtime not installed")
        with patch.object(handoff, "start", blocked):
            r = handoff.handoff(self.catalog, HC(), self.body())
        self.assertEqual(("blocked", "not_queued"), (r["chief"]["state"], r["message"]["state"]))
        again = handoff.handoff(self.catalog, HC(), self.body())
        self.assertEqual(("started", "queued"), (again["chief"]["state"], again["message"]["state"]))

    def test_herdr_labels_are_applied_to_the_chief_on_every_request(self):
        h = HC()
        r = handoff.handoff(self.catalog, h, self.body())
        name = "chief-" + r["thread"]
        self.assertEqual({"state": "labelled", "space": name, "tab": name, "keep": True}, r["chief"]["herdr"])
        handoff.handoff(self.catalog, h, self.body(), herdr=("chief-time", "thread-x"))
        handoff.handoff(self.catalog, h, self.body())
        keep, labelled = ("keep", "t9", "--json"), ("label", "t9", "--json", "herdr.space=chief-time", "herdr.tab=thread-x")
        self.assertEqual([keep, ("label", "t9", "--json", "herdr.space=" + name, "herdr.tab=" + name), keep, labelled, keep, labelled], h.calls)

    def test_a_chief_waiting_on_a_native_dialog_names_it_and_is_already_shown_in_herdr(self):
        class Dialog(HC):
            def call(self, *args):
                super().call(*args)
                return {"text": "\n  Hooks need review\n  4 hooks are new or changed.\n"} if args[0] == "read" else {}
        h = Dialog()
        with patch.object(handoff, "start", lambda *a: {"state": "waiting_for_native_readiness", "address": "t8"}), \
                patch.object(handoff.time, "sleep", lambda _: None):
            r = handoff.handoff(self.catalog, h, self.body())
        self.assertEqual(("waiting_for_native_readiness", "hooks_review", "labelled", "not_queued"),
                         (r["chief"]["state"], r["chief"]["prompt"], r["chief"]["herdr"]["state"], r["message"]["state"]))
        self.assertIn(("keep", "t8", "--json"), h.calls)
        self.assertFalse([c for c in h.calls if c[0] in ("send", "keys")], "the dialog is left to the user")


if __name__ == "__main__":
    unittest.main()
