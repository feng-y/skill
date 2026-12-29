"""Regression checks for the relocated Design Principles reader. Run from the repo root."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
READER = HERE.parents[1] / "skills/design-principles/scripts/session_turns.py"


def read(case, *args):
    return subprocess.check_output(
        [sys.executable, READER, *args, HERE / case / "work.jsonl"], text=True
    ).splitlines()


class ReaderTest(unittest.TestCase):
    def test_mid_turn_retraction(self):
        lines = read("quiet", "--statements")
        self.assertEqual([s.split()[0] for s in lines[1:]], ["L2", "L5", "L6", "L8"])
        self.assertIn("撤回", lines[2])
        self.assertNotIn("waiting", "".join(lines))

    def test_codex_roles_and_clipping(self):
        lines = read("before", "--statements", "--width", "5")
        self.assertEqual([s.split()[0] for s in lines[1:]], ["L3", "L4", "L6", "L8", "L10", "L13"])
        self.assertTrue(lines[1].endswith("[…]"))

    def test_turn_contract(self):
        rows = [json.loads(s) for s in read("quiet", "--json")]
        self.assertEqual([r["line"] for r in rows], [1, 7])
        self.assertEqual(rows[0]["work"]["tool_calls"], 1)
        self.assertIn("摘要", rows[1]["preceding_assistant"])
        self.assertIn("2 Human turns", read("quiet")[0])


if __name__ == "__main__":
    unittest.main()
