"""Exercise real local HTTP requests against private temporary Goal Profiles."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chief_time import web_api
from chief_time.store import Store


class WebApiTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.catalog = self.base / "goals"
        dist = self.base / "dist"
        (dist / ".vite").mkdir(parents=True)
        (dist / "index.html").write_text("<title>Chief</title>")
        (dist / ".vite/manifest.json").write_text('{"index.html":{"file":"index.html"}}')
        for mock in (patch.object(web_api, "DIST", dist),
                     patch.object(web_api.Handler, "log_message", lambda *a: None),
                     patch.dict(os.environ)):
            mock.start()
            self.addCleanup(mock.stop)
        os.environ.pop("HC_TERMINAL_ID", None)
        self.server = web_api.make_server(self.catalog, port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.cookie = None

    def stop_server(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, path, body=None, *, host=None, origin=None, auth=True):
        host = host or f"127.0.0.1:{self.port}"
        headers = {"Host": host}
        if auth and self.cookie:
            headers["Cookie"] = self.cookie
        if body is not None:
            headers.update({"Origin": origin or "http://" + host, "Content-Type": "application/json"})
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)) as c:
            c.request("GET" if body is None else "POST", "/api/chief/v1/" + path,
                      None if body is None else json.dumps(body), headers)
            r = c.getresponse()
            return r.status, json.loads(r.read()), r.getheader("Set-Cookie")

    def login(self):
        status, _, cookie = self.request("session", {"capability": self.server.capability})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly; SameSite=Strict; Path=/api/chief/v1/", cookie)
        self.cookie = cookie.split(";", 1)[0]

    def create(self, name="first", text="first goal"):
        return self.request("goals", {"name": name, "goal": text, "acceptance": "test output"})

    def test_auth_and_origin_guards_leave_catalog_untouched(self):
        self.assertEqual(self.request("goals")[0], 401)
        self.assertEqual(self.request("session", {"capability": "bad"})[0], 401)
        self.login()
        self.assertEqual(self.request("goals", host="example.test")[0], 403)
        self.assertEqual(self.request("goals", {}, origin="http://localhost:9999")[0], 403)
        # A browser can reach the loopback server through an authorized local forward
        # that maps a different port, without weakening the exact Origin match.
        self.assertEqual(self.request("goals", host="127.0.0.1:9999")[0], 200)
        self.assertFalse(self.catalog.exists())
        with self.assertRaises(web_api.StartupError):
            web_api.make_server(self.catalog, host="0.0.0.0")
        with patch.dict(os.environ, {"HC_TERMINAL_ID": "t-test"}):
            with self.assertRaises(web_api.StartupError):
                web_api.make_server(self.catalog)

    def test_goal_creation_publishes_once_without_running_chief(self):
        self.login()
        for name in ("../outside", "UPPER", ""):
            self.assertEqual(self.create(name)[0], 400)
        self.assertEqual(self.create(text="   ")[0], 400)
        self.assertFalse(self.catalog.exists())
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda _: self.create(), range(2)))
        self.assertEqual(sorted(r[0] for r in replies), [201, 409])
        self.assertEqual(self.create("other", "other goal")[0], 201)
        goals = self.request("goals")[1]
        self.assertEqual([g["goal"] for g in goals], ["first", "other"])
        with closing(web_api.open_store(self.catalog / "first")) as s:
            self.assertEqual(s.profile()["mode"], "stopped")
            self.assertIsNone(s.profile()["binding"])
            t = s.todo("work")
            self.assertEqual((t["goal"], t["mode"], t["authority"]), ("first goal", "auto", []))
            self.assertEqual(s.row("SELECT kind FROM inbox")["kind"], "todo.changed")
        self.assertEqual(sorted(p.name for p in self.catalog.iterdir()), ["first", "other"])

    def test_messages_and_revision_guarded_decisions_stay_in_profile(self):
        self.login()
        for name in ("first", "other"):
            self.assertEqual(self.create(name)[0], 201)
        root = self.catalog / "first"
        with closing(Store(root)) as s:
            generation = s.activate({"address": "t-fixture", "app": "pi"}, auto=True)["generation"]
            t = s.ask("work", 1, generation, "Which format?", "Recommend JSON")
        route = "goals/first/messages"
        message = {"recipient": "@chief", "body": "unique", "messageId": "0" * 32}
        for _ in range(2):
            self.assertEqual(self.request(route, message)[0], 200)
        self.assertEqual(self.request(route, {**message, "body": "different"})[0], 409)
        self.assertEqual(self.request(route, {**message, "recipient": "t-worker"})[0], 400)
        rows = self.request("goals/first/state")[1]["messages"]
        self.assertEqual([r["body"] for r in rows if r["kind"] == "human_input"], ["unique"])
        self.assertEqual(self.request("goals/other/state")[1]["messages"], [])
        decision = {"todoId": "work", "decisionId": t["decision_id"], "expectedRevision": t["revision"], "answer": "JSON"}
        self.assertEqual(self.request("goals/other/decisions", decision)[0], 409)
        self.assertEqual(self.request("goals/first/decisions", {**decision, "expectedRevision": 1})[0], 409)
        self.assertEqual(self.request("goals/first/decisions", decision)[0], 200)
        self.assertEqual(self.request("goals/first/decisions", decision)[0], 409)
        with closing(web_api.open_store(root)) as s:
            self.assertEqual(s.todo("work")["decision_answer"]["answer"], "JSON")
            self.assertEqual(s.row("SELECT count(*) n FROM inbox WHERE kind='decision.answered'")["n"], 1)
        with closing(web_api.open_store(root, write=True)) as s:
            s.db.execute("UPDATE chief SET transfer_id='export' WHERE slot=1")
        self.assertTrue(self.request("goals/first/state")[1]["profile"]["frozen"])
        self.assertEqual(self.request(route, {**message, "messageId": "1" * 32})[0], 409)

    def test_unknown_incompatible_and_linked_paths_never_create_or_migrate(self):
        self.login()
        self.assertEqual(self.request("goals/missing/state")[0], 404)
        self.assertFalse(self.catalog.exists())
        self.assertEqual(self.create()[0], 201)
        root = self.catalog / "first"
        (self.catalog / "linked").symlink_to(root, target_is_directory=True)
        self.assertEqual(self.request("goals/linked/state")[0], 403)
        self.assertEqual(self.request("goals/%2e%2e/state")[0], 400)
        with closing(sqlite3.connect(root / "chief.db")) as db:
            db.execute("PRAGMA user_version=1")
        self.assertEqual(self.request("goals/first/state")[0], 503)
        self.assertEqual(self.request("goals")[1][0], {"goal": "first", "unavailable": True})
        with closing(sqlite3.connect(root / "chief.db")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
