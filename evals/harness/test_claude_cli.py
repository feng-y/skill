#!/usr/bin/env python3
"""analyze() on transcript shapes seen from real Claude Code runs; no model calls."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_cli import analyze  # noqa: E402


class AnalyzeTest(unittest.TestCase):
    def test_plain_text_system_message_is_skipped(self):
        events = [
            {"type": "system", "subtype": "init", "skills": []},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                                           "input": {"command": "ls"}}]}},
            {"type": "system", "subtype": "permission_denied", "message": "requires explicit approval"},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "done"}]}},
            {"type": "result", "result": "done", "is_error": False, "total_cost_usd": 0.01},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text("\n".join(json.dumps(e) for e in events) + "\n")
            actor = analyze({"transcript": str(path)})
        self.assertEqual([c["name"] for c in actor["tool_calls"]], ["Bash"])
        self.assertEqual(actor["final"]["result"], "done")


if __name__ == "__main__":
    unittest.main()
