"""Focused contract tests independent of a live HC installation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from herdr_tools import cli as c

def write(path, records, mode="w"):
    with path.open(mode, encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record) + "\n")

def claude(kind, rid, content, **extra):
    return {"type": kind, "uuid": rid, "timestamp": "2026-12-13T00:00:00Z",
            "message": {"role": kind, "content": content}, **extra}

def codex(kind, **fields):
    return {"type": "response_item", "payload": {"type": kind, **fields}}

class HerdrContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "session.jsonl"
        self.binding = {"address": "t1", "session": "one"}
        self.ref = {"path": self.path, "format": "claude"}

    def test_claude_tools_correlation_and_private_reasoning_excluded(self):
        rows = []
        for obj in (
            claude("user", "u", [{"type": "text", "text": "fix it"}]),
            claude("assistant", "a", [{"type": "thinking", "thinking": "hidden"}, {"type": "tool_use", "id": "x", "name": "Bash", "input": {"command": "pytest -q"}}]),
            claude("user", "r", [{"type": "tool_result", "tool_use_id": "x", "content": "failed", "is_error": True}]),
            claude("assistant", "f", [{"type": "text", "text": "See https://example.test/pr/1 and /tmp/report.html"}]),
            claude("assistant", "s", [{"type": "text", "text": "sidechain"}], isSidechain=True),
        ):
            rows.extend(c.parse_record("claude", obj))
        self.assertEqual([r["kind"] for r in rows], ["user", "tool_call", "tool_result", "assistant"])
        facts = c.observations(rows)
        self.assertEqual(facts["tool_calls"], 1)
        self.assertEqual(facts["observed_errors"][0]["call_id"], "x")
        self.assertEqual(facts["test_commands"][0]["state"], "tool_error")
        self.assertEqual(facts["resources"], ["https://example.test/pr/1"])
        self.assertEqual(facts["artifact_mentions"], ["/tmp/report.html"])
        self.assertEqual(facts["verification"], "not_a_verdict")

    def test_codex_response_and_tool_results(self):
        records = [
            codex("message", role="user", content=[{"type": "input_text", "text": "<environment_context>skip"}]),
            codex("reasoning", summary=[{"type": "summary_text", "text": "skip"}]),
            codex("function_call", name="exec_command", call_id="c", arguments='{"command":"pytest"}'),
            codex("function_call_output", call_id="c", output="Process exited with code 0\nok"),
            codex("message", role="assistant", content=[{"type": "output_text", "text": "done"}]),
            {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": "turn", "last_agent_message": "done"}},
        ]
        rows = [r for obj in records for r in c.parse_record("codex", obj)]
        self.assertEqual([r["kind"] for r in rows], ["tool_call", "tool_result", "assistant", "turn_end"])
        self.assertEqual(c.observations(rows)["test_commands"][0]["state"], "tool_returned_without_error")

    def test_cursor_partial_line_and_truncate_regrow(self):
        write(self.path, [claude("user", "u", "one")])
        a = c.read_events(self.ref, self.binding)
        self.assertTrue(a["reset"])
        obj = json.dumps(claude("assistant", "a", "two"))
        with self.path.open("a") as f:
            f.write(obj[:20])
        b = c.read_events(self.ref, self.binding, a["cursor"])
        self.assertFalse(b["reset"])
        self.assertEqual(b["events"], [])
        self.assertEqual(b["cursor"], a["cursor"])
        with self.path.open("a") as f:
            f.write(obj[20:] + "\n")
        d = c.read_events(self.ref, self.binding, b["cursor"])
        self.assertEqual([r["text"] for r in d["events"]], ["two"])
        self.assertFalse(d["reset"])
        write(self.path, [claude("user", "x", "new" * 1000)])
        e = c.read_events(self.ref, self.binding, d["cursor"])
        self.assertTrue(e["reset"])
        self.assertTrue(e["events"][0]["text"].startswith("new"))

    def test_cursor_binding_and_page_boundaries(self):
        write(self.path, [claude("user", "u", "one")])
        a = c.read_events(self.ref, self.binding)
        write(self.path, [claude("assistant", str(i), str(i)) for i in range(5)], "a")
        b = c.read_events(self.ref, self.binding, a["cursor"], 2)
        self.assertEqual([r["text"] for r in b["events"]], ["0", "1"])
        self.assertTrue(b["more"])
        d = c.read_events(self.ref, self.binding, b["cursor"], 2)
        self.assertEqual([r["text"] for r in d["events"]], ["2", "3"])
        self.assertTrue(c.read_events(self.ref, {"session": "different"}, d["cursor"])["reset"])

    def test_pi_branch_switch_and_ambiguity(self):
        write(self.path, [{"type": "session", "id": "s"},
                          {"type": "message", "id": "u", "parentId": None, "message": {"role": "user", "content": "first"}},
                          {"type": "message", "id": "a", "parentId": "u", "message": {"role": "assistant", "content": "A"}},
                          {"type": "message", "id": "b", "parentId": "u", "message": {"role": "assistant", "content": "B"}}])
        ref = {"path": self.path, "format": "pi", "leaf": "a"}
        a = c.read_events(ref, self.binding)
        self.assertEqual([r["text"] for r in a["events"]], ["first", "A"])
        b = c.read_events({**ref, "leaf": "b"}, self.binding, a["cursor"])
        self.assertTrue(b["reset"])
        self.assertEqual([r["text"] for r in b["events"]], ["first", "B"])
        with self.assertRaises(c.Error) as exc:
            c.read_events({**ref, "leaf": None}, self.binding)
        self.assertEqual(exc.exception.code, "ambiguous")

    def test_ambiguous_resolution_refuses_guess(self):
        with patch.object(c, "process_tree", return_value=[12]), patch.object(c, "claude_registry", return_value=None), patch.object(c, "open_logs", return_value=[Path("/a"), Path("/b")]):
            with self.assertRaises(c.Error) as exc:
                c.resolve({"title": "same"}, {"app": "claude-code", "foreground_pid": 12})
            self.assertEqual(exc.exception.code, "ambiguous")

    def test_list_scope_includes_unmanaged(self):
        rows = [{"address": "t1", "state": "live", "status": {"app": "codex", "state": "idle"}},
                {"address": "remote/t2", "state": "live", "status": {"app": "pi", "state": "working"}},
                {"address": "t3", "state": "live"}]
        with patch.object(c, "hc", return_value={"terminals": rows}):
            self.assertEqual([x["address"] for x in c.list_agents()["agents"]], ["t1", "remote/t2"])
            self.assertEqual([x["address"] for x in c.list_agents(True)["agents"]], ["t1"])
            self.assertFalse(c.list_agents()["agents"][0]["managed"])

    def test_send_requires_fresh_binding_idle_and_native_evidence(self):
        ident = {"address": "t1", "core": "c"}
        ref = {"session": "s", "path": self.path, "source": "open_file"}
        key = c.digest({**ident, "session": "s", "log": str(self.path)})
        with patch.object(c, "terminal", return_value={"status": {"state": "idle"}}), patch.object(c, "identity", return_value=ident), patch.object(c, "resolve", return_value=ref), patch.object(c, "hc", return_value={"ok": True}) as hc:
            with self.assertRaises(c.Error):
                c.send("t1", "a" * 64, "hello")
            hc.assert_not_called()
            result = c.send("t1", key, "hello")
            self.assertEqual(result["native_delivery"], "unconfirmed")
            hc.assert_called_once_with("send", "--json", "--if", "idle", "t1", "hello", timeout=80)
        with patch.object(c, "terminal", return_value={"status": {"state": "working"}}), patch.object(c, "identity", return_value=ident), patch.object(c, "resolve", return_value=ref), patch.object(c, "hc") as hc:
            with self.assertRaises(c.Error) as exc:
                c.send("t1", key, "hello")
            self.assertEqual(exc.exception.code, "not_ready")
            hc.assert_not_called()

    def test_send_race_no_dispatch(self):
        ident = {"address": "t1", "core": "c"}
        ref = {"session": "s", "path": self.path, "source": "open_file"}
        key = c.digest({**ident, "session": "s", "log": str(self.path)})
        with patch.object(c, "terminal", return_value={"status": {"state": "idle"}}), patch.object(c, "identity", return_value=ident), patch.object(c, "resolve", side_effect=[ref, {**ref, "session": "new"}]), patch.object(c, "hc") as hc:
            with self.assertRaises(c.Error) as exc:
                c.send("t1", key, "hello")
            self.assertEqual(exc.exception.code, "changed")
            hc.assert_not_called()

    def test_list_reads_hc_ls_string_status_and_full_record(self):
        rows = [{"address": "t1", "agent": "codex", "state": "live", "status": "done"},
                {"address": "t2", "agent": "zsh", "state": "live"}]
        full = {"address": "t1", "state": "live", "status": {"app": "codex", "state": "done"},
                "labels": {"chief.member": "m"}, "title": "T"}
        def fake(*args, **kwargs):
            return {"terminals": rows} if args[0] == "ls" else full
        with patch.object(c, "hc", side_effect=fake):
            agents = c.list_agents()["agents"]
        self.assertEqual(agents, [{"address": "t1", "app": "codex", "status": "done", "turn": None,
                                   "status_ms": None, "name": None, "title": "T", "cwd": None, "managed": True}])


if __name__ == "__main__":
    unittest.main()
