"""The chief-time CLI as a real bound Chief against the isolated real Rook API.

A real Claude Code terminal is launched through hc and activated as the Chief; every Chief command
runs with that terminal's HC_TERMINAL_ID, so actor() verifies the live hc identity and labels.
Human commands run from the calling terminal. Rook calls go through the configured rook-chat script
and the isolated node wrapper from rook_isolated.py. A real Worker terminal is launched only after
the Rook gate admits it, and every terminal started here is killed afterwards.

  python3 rook_isolated.py start --checkout <rook checkout> --user chiefiso --user workeriso --user otheriso
  CHIEF_ROOK_ISOLATED=/tmp/chief-rook-isolated CHIEF_E2E_HC=1 python3 -m unittest test_rook_cli_e2e -v
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")
STATE = os.environ.get("CHIEF_ROOK_ISOLATED", "")
READY = bool(STATE and os.environ.get("CHIEF_E2E_HC") and (Path(STATE) / "state.json").exists())


def hc(*args):
    return json.loads(subprocess.run(["hc", *args], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(READY, "needs rook_isolated.py running, hc, and CHIEF_E2E_HC=1 (launches real terminals)")
class RookCliEndToEnd(unittest.TestCase):
    def setUp(self):
        self.env = json.loads((Path(STATE) / "state.json").read_text())
        self.user = self.env["users"][0]
        self.tmp = tempfile.TemporaryDirectory()
        self.root = str(Path(self.tmp.name) / "profile")
        self.terminals = []
        probe = hc("run", "--json", "--bg", "--no-parent", "--no-notify", "--name", "ct-rook-e2e-" + uuid.uuid4().hex[:6],
                   "--cwd", self.tmp.name, "--", "zsh", "-ic", "pro_cc")
        self.chief = probe["address"]
        self.terminals.append(self.chief)
        self.outsider = hc("run", "--json", "--bg", "--no-parent", "--no-notify", "--name", "ct-rook-outsider-" + uuid.uuid4().hex[:6],
                           "--cwd", self.tmp.name, "--", "sleep", "600")["address"]
        self.terminals.append(self.outsider)
        for _ in range(40):
            t = hc("get", self.chief)
            if t.get("reported") and (t.get("status") or {}).get("app") == "claude-code":
                break
            time.sleep(1)
        else:
            self.fail("Chief probe never reported as claude-code")

    def tearDown(self):
        for t in self.terminals:
            subprocess.run(["hc", "kill", t], capture_output=True)
        self.tmp.cleanup()

    def run_cli(self, *args, chief=False, fault="", ok=True):
        env = {**os.environ, "PYTHONPATH": SRC, "CHIEF_ROOK_FAULT": fault}
        env["HC_TERMINAL_ID"] = self.chief if chief else self.outsider
        p = subprocess.run([sys.executable, "-m", "chief_time.cli", "--root", self.root, *args], capture_output=True, text=True, env=env, timeout=180)
        if ok:
            self.assertEqual(0, p.returncode, p.stderr)
            return json.loads(p.stdout)
        self.assertNotEqual(0, p.returncode, p.stdout)
        return json.loads(p.stderr.strip().splitlines()[-1])["error"]

    def mcp(self, *calls, chief=True):
        env = {**os.environ, "PYTHONPATH": SRC, "HC_TERMINAL_ID": self.chief if chief else self.outsider}
        lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}]
        lines += [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls, 1)]
        p = subprocess.run([sys.executable, "-m", "chief_time", "--root", self.root, "mcp"], env=env, timeout=300,
                           input="".join(json.dumps(x) + "\n" for x in lines), capture_output=True, text=True)
        replies = {r["id"]: r for r in map(json.loads, p.stdout.splitlines())}
        self.assertEqual("2025-06-18", replies[0]["result"]["protocolVersion"])
        return [replies[i] for i in range(1, len(calls) + 1)]

    def tool(self, name, **arguments):
        r = self.mcp(("tools/call", {"name": name, "arguments": arguments}))[0]["result"]
        self.assertFalse(r["isError"], r)
        return json.loads(r["content"][0]["text"])

    def rook_as_user(self, action, **fields):
        payload = json.dumps({"action": action, "expectedUsername": self.user, **fields})
        p = subprocess.run([self.env["nodes"][self.user], self.env["script"]], input=payload, capture_output=True, text=True)
        return json.loads(p.stdout)

    def test_bound_chief_delegated_goal_to_gated_real_launch(self):
        g = self.run_cli("activate", "--terminal", self.chief, "--auto")["generation"]
        self.run_cli("rook-account", self.user, "--script", self.env["script"], "--node", self.env["nodes"][self.user],
                     "--allow", "send", "--allow", "launch", "--allow", "accept")
        self.assertIn("run from the bound Chief terminal", self.run_cli("rook-create", "-", "--generation", str(g), ok=False),
                      "only the bound Chief terminal creates Rook Tasks")
        self.run_cli("profile-add", "sleeper", json.dumps(["sh", "-c", "sleep 300"]))
        goal = "用户原话：给导出加增量模式，并保证旧格式可读 " + uuid.uuid4().hex[:6]
        message = self.run_cli("say", "@chief", goal)["message_id"]
        spec = {"message": message, "title": "导出增量 " + uuid.uuid4().hex[:6], "description": goal,
                "projectId": self.env["projectId"], "authority": ["send", "launch"],
                "details": {"criteria": ["增量导出与全量结果一致", "旧格式可读"], "plan": "先读现状再改", "priority": "high",
                            "relatedUrl": "", "evidence": []}}
        spec_file = Path(self.tmp.name) / "spec.json"
        spec_file.write_text(json.dumps(spec, ensure_ascii=False))
        lost = self.run_cli("rook-create", str(spec_file), "--generation", str(g), chief=True, fault="lose-after:POST")
        self.assertEqual("unknown", lost["state"])
        done = self.run_cli("rook-advance", lost["intent"], "--generation", str(g), chief=True)
        self.assertEqual("ready", done["state"], done)
        todo = done["todo"]
        task = int(todo.split("-")[1])
        self.assertEqual(1, len([x for x in self.rook_as_user("listTasks", q=spec["title"], mine=True)["items"] if x["title"] == spec["title"]]))
        shown = self.run_cli("rook-show", todo, "--refresh")
        self.assertEqual(("todo", True, goal), (shown["status"], shown["spec_confirmed"], self.run_cli("inspect", todo)["todo"]["goal"]))
        self.assertEqual(goal, [x for x in self.rook_as_user("getTaskActivity", taskId=task, after=0)["items"]
                                if x["kind"] == "message"][0]["text"], "the Rook Task carries the user's words")
        changes = Path(self.tmp.name) / "changes.json"
        changes.write_text(json.dumps({"criteria": ["放宽：只要能编译"]}))
        self.assertIn("cannot change the user's Rook Spec fields",
                      self.run_cli("rook-update", todo, str(changes), "--generation", str(g), chief=True, ok=False))

        # The user edits the Spec criteria in Rook with the same SSO; dispatch is held until the Chief confirms it.
        current = self.rook_as_user("getTaskDetails", taskId=task)
        edited = self.rook_as_user("updateTaskDetails", taskId=task, revision=current["revision"],
                                   **{**current["details"], "criteria": current["details"]["criteria"] + ["用户追加：先补回归测试"]})
        self.assertEqual("updated", edited["outcome"])
        rev = self.run_cli("inspect", todo)["todo"]["revision"]
        refused = self.run_cli("launch", todo, "--profile", "sleeper", "--cwd", self.tmp.name, "--generation", str(g),
                               "--revision", str(rev), chief=True, ok=False)
        self.assertIn("Spec changed or is unconfirmed", refused)
        changed = self.run_cli("rook-show", todo)
        self.assertEqual(["增量导出与全量结果一致", "旧格式可读", "用户追加：先补回归测试"], changed["spec"]["criteria"])
        self.assertIn("read it again", self.run_cli("rook-confirm-spec", todo, shown["spec_version"], "--generation", str(g), chief=True, ok=False))
        self.run_cli("rook-confirm-spec", todo, changed["spec_version"], "--generation", str(g), chief=True)
        launched = self.run_cli("launch", todo, "--profile", "sleeper", "--cwd", self.tmp.name, "--generation", str(g),
                                "--revision", str(rev), chief=True)
        self.assertEqual("confirmed", launched["state"], launched)
        self.terminals.append(launched["receipt"]["address"])
        self.assertEqual("live", hc("get", launched["receipt"]["address"])["state"])

        said = self.run_cli("rook-act", todo, "message", "--text", "Chief：已按新计划派发", "--generation", str(g), chief=True)
        self.assertEqual("confirmed", said["state"])
        activity = self.rook_as_user("getTaskActivity", taskId=task, after=0)["items"]
        self.assertEqual("Chief：已按新计划派发", [x for x in activity if x["kind"] == "message"][-1]["text"])

        # A Worker asks on Rook; the Chief's poll sees it and replies on the same activity.
        worker = self.env["users"][1]

        def worker_call(action, **fields):
            payload = json.dumps({"action": action, "expectedUsername": worker, **fields})
            p = subprocess.run([self.env["nodes"][worker], self.env["script"]], input=payload, capture_output=True, text=True)
            return json.loads(p.stdout)

        def worker_rev():
            return worker_call("getTask", taskId=task)["task"]["revision"]

        self.assertNotIn("error", worker_call("claimTask", taskId=task, revision=worker_rev(), requestId=str(uuid.uuid4())))
        asked = worker_call("questionTask", taskId=task, revision=worker_rev(), requestId=str(uuid.uuid4()), text="接口要兼容旧版本吗？")
        self.assertNotIn("error", asked, asked)
        synced = self.run_cli("rook-sync")
        self.assertEqual(["question"], [e for x in synced if x.get("todo") == todo for e in x.get("events") or []])
        question = [x for x in self.run_cli("rook-activity", todo)["items"] if x["kind"] == "question"][-1]
        self.assertEqual(asked["eventId"], question["id"])
        replied = self.run_cli("rook-act", todo, "reply", "--text", "需要兼容", "--reply-to", str(question["id"]),
                               "--generation", str(g), chief=True)
        self.assertEqual("confirmed", replied["state"])
        reply = [x for x in self.rook_as_user("getTaskActivity", taskId=task, after=0)["items"] if x["kind"] == "reply"][-1]
        self.assertEqual(question["id"], reply["replyTo"])

    def test_bound_chief_files_the_delegation_under_its_topic_and_waits_quietly(self):
        sys.path.insert(0, SRC)
        from chief_time.store import Store
        g = self.run_cli("activate", "--terminal", self.chief, "--auto")["generation"]
        self.run_cli("rook-account", self.user, "--script", self.env["script"], "--node", self.env["nodes"][self.user],
                     "--allow", "send", "--allow", "launch")
        self.run_cli("note", "charter-1", "preference", "global", "发布前先跑回归", "user")
        goal = "用户原话：把报表导出改成异步 " + uuid.uuid4().hex[:6]
        message = self.run_cli("say", "@chief", goal)["message_id"]
        self.assertIn("ask the user", self.run_cli("topic-add", "T-chief", "Chief 自拟方向", "--generation", str(g), chief=True, ok=False))
        spec = {"message": message, "title": "异步导出 " + uuid.uuid4().hex[:6], "description": goal,
                "projectId": self.env["projectId"], "authority": ["send"],
                "details": {"criteria": ["导出不阻塞请求"], "plan": "先读现状", "priority": "high", "relatedUrl": "", "evidence": []}}
        spec_file = Path(self.tmp.name) / "spec.json"
        spec_file.write_text(json.dumps(spec, ensure_ascii=False))
        done = self.run_cli("rook-create", str(spec_file), "--generation", str(g), chief=True)
        self.assertEqual("ready", done["state"], done)
        todo, topic = done["todo"], "T-" + message[:8]
        self.assertEqual(topic, self.run_cli("inspect", todo)["todo"]["topic_id"])
        self.assertEqual(goal, self.run_cli("topic-show", topic)["goal"])

        s = Store(self.root)
        wake = s.prepare_wake(g)
        s.close()
        claimed = self.run_cli("claim", wake, "--generation", str(g), chief=True)
        self.assertEqual([topic], [t["id"] for t in claimed["topics"]])
        self.assertEqual(["charter-1"], [n["id"] for n in claimed["charter"]])
        self.assertIn("needs --generation", self.run_cli("topic-show", topic, "--advance", "--wake", wake, ok=False))
        read = self.run_cli("topic-show", topic, "--advance", "--generation", str(g), "--wake", wake, chief=True)["events"]
        self.assertIn("group:" + message, [e["id"] for e in read])
        self.assertEqual([e["id"] for e in read], [e["id"] for e in self.run_cli("topic-show", topic)["events"]],
                         "the cursor waits for the settle")
        rev = self.run_cli("inspect", todo)["todo"]["revision"]
        self.assertEqual([], self.mcp(("tools/list", {}), chief=False)[0]["result"]["tools"], "a non-member terminal gets no tools")
        listed = [t["name"] for t in self.mcp(("tools/list", {}))[0]["result"]["tools"]]
        self.assertEqual(22, len(listed))
        self.assertIn("run from the bound Chief terminal",
                      self.run_cli("wait", todo, "用户确认周五发布窗口", "--due", "600", "--revision", str(rev), "--generation", str(g), ok=False))
        opened = self.tool("set_waiting", todo=todo, condition="用户确认周五发布窗口", due_seconds=600, revision=rev, generation=g, wake=wake)
        self.assertEqual("用户确认周五发布窗口", opened["condition"])
        self.assertEqual({"topic": topic, "watching": [todo]}, self.tool("watch_todos", todos=[todo], topic=topic, generation=g))
        self.tool("settle_wake", wake=wake, summary="已建任务并等待 CI", notice="等待 CI", generation=g)
        self.assertEqual([], [e for e in self.run_cli("topic-show", topic)["events"] if e["id"] in {x["id"] for x in read}])

        self.run_cli("rook-sync")
        s = Store(self.root)
        s.event("obs-quiet", todo, "worker.inspect", {"status": "busy"})
        self.assertIsNone(s.prepare_wake(g), "an unchanged board and a routine observation do not wake a waiting goal")
        s.close()
        self.assertEqual("等待 CI", [m for m in self.run_cli("group") if m.get("notice")][-1]["notice"])
        self.assertEqual("wait", self.tool("close_waiting", todo=todo, reason="流水线已绿", generation=g)["closed"])


if __name__ == "__main__":
    unittest.main()
