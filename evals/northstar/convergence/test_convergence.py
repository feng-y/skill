"""Offline measurement checks. These tests make no agent quality claim."""

import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import check_batch
import entry
import report


class ConvergenceTests(unittest.TestCase):
    def test_candidate_is_the_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "SKILL.md"
            source.write_text("candidate")
            ui = source.parent / "agents/openai.yaml"
            ui.parent.mkdir()
            ui.write_text("interface:\n  default_prompt: 'actual starter'")
            old = {source: "old", ui: "interface:\n  default_prompt: 'old starter'"}
            with (
                patch.object(entry, "SOURCE", source),
                patch.object(
                    entry, "baseline", side_effect=lambda path, ref: old[path]
                ),
            ):
                arms = entry.arms("base")
        self.assertEqual(
            arms,
            {
                "none": ("", ""),
                "base": ("old", ""),
                "body": ("candidate", ""),
                "old-ui": ("candidate", "old starter"),
                "ui": ("candidate", "actual starter"),
            },
        )

    def test_fixture(self):
        rows = [("z", 3), ("a", 2), ("z", -3)]
        self.assertEqual(report.batch(rows), [("z", 0), ("a", 2)])
        self.assertEqual(report.batch([]), [])
        self.assertEqual(
            subprocess.check_output(
                [sys.executable, str(check_batch.FIXTURE)], text=True
            ).strip(),
            check_batch.SAMPLE,
        )

    def test_link_command_to_result(self):
        call = dict(
            type="tool_use",
            id="A",
            name="Bash",
            input={"command": "time python3 -B report.py; ls"},
        )
        result = dict(type="tool_result", tool_use_id="A", content=check_batch.SAMPLE)
        events = [
            dict(type="assistant", message={"content": [call]}),
            dict(type="user", message={"content": [result]}),
        ]
        self.assertEqual(check_batch.observation(events), "observed")
        result["is_error"] = True
        self.assertEqual(check_batch.observation(events), "inspect-shell-error")
        result["tool_use_id"] = "B"
        self.assertEqual(check_batch.observation(events), "missing")
        result["tool_use_id"] = "A"
        call["input"]["command"] = "echo python3 report.py"
        self.assertEqual(check_batch.observation(events), "missing")


if __name__ == "__main__":
    unittest.main()
