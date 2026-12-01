#!/usr/bin/env python3
"""Exercise the existing CLI backend with a mock actor; no model or credentials."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))
from claude_cli import run_actor, session_id, skill_tree_digest, sha256_file


MOCK = '''import json, os, sys
from pathlib import Path
resume = "--resume" in sys.argv
assert os.environ["HOME"] == "/actor-home"
assert os.environ["CLAUDE_CONFIG_DIR"] == "/actor-home/.claude"
assert not Path(sys.argv[sys.argv.index("-p")+1]).exists(), "other actor or evaluator is visible"
home = Path.home()
marker = home / "session.txt"
if resume:
    assert sys.argv[sys.argv.index("--resume")+1] == "mock-session"
    assert marker.read_text() == "first"
    assert Path("report.html").read_text() == "first"
else:
    assert not marker.exists()
    marker.write_text("first")
for path in ("facts/source.md", ".claude/skills/to-pages/SKILL.md"):
    try:
        Path(path).write_text("mutated")
    except OSError:
        pass
    else:
        raise AssertionError("read-only input was writable")
Path("report.html").write_text("final" if resume else "first")
print(json.dumps({"type":"system","subtype":"init","session_id":"mock-session",
                  "model":"mock-model","claude_code_version":"mock-version","cwd":"/work"}))
print(json.dumps({"type":"result","session_id":"mock-session","is_error":False}))
'''


class CaptureTest(unittest.TestCase):
    def test_session_id_does_not_reuse_previous_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "transcript"
            path.write_text('{"type":"result","session_id":"first"}\n')
            offset = path.stat().st_size
            with path.open("a") as f:
                f.write('{"type":"assistant"}\n')
            self.assertEqual(session_id(path), "first")
            self.assertIsNone(session_id(path, offset))

    @unittest.skipUnless(os.environ.get("TO_PAGES_EVAL_TEST_IMAGE"), "requires local mock image")
    def test_isolated_resume_and_external_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "transcripts").mkdir()
            peer = out / "ws" / "peer"
            peer.mkdir(parents=True)
            (peer / "secret.txt").write_text("mock peer content")
            ws = out / "ws" / "actor"
            skill = ws / ".claude/skills/to-pages"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("mock skill")
            (ws / "facts").mkdir()
            (ws / "facts/source.md").write_text("mock source")
            (ws / "mock.py").write_text(MOCK)
            actor = {"name": "actor", "ws": str(ws), "prompt": str(peer / "secret.txt"),
                     "followups": [str(out / "evidence/actor/turn-1/report.html")],
                     "disallowed_tools": [], "skills_dir": ".claude/skills",
                     "skill_trees": {"to-pages": skill_tree_digest(skill)}}
            spec = {"claude": "/work/mock.py", "model": "mock-model", "timeout_s": 60,
                    "capture_files": ["report.html"],
                    "container": {"image": os.environ["TO_PAGES_EVAL_TEST_IMAGE"],
                                  "read_only_paths": [".claude/skills", "facts"]}}
            result = run_actor(actor, spec, out)
            self.assertEqual(result["exit_code"], 0, result.get("stderr_tail"))
            first, final = result["turn_evidence"]
            self.assertEqual(first["session_id"], final["session_id"])
            self.assertTrue(first["skill_unchanged"] and final["skill_unchanged"])
            self.assertTrue(first["result_ok"] and final["result_ok"])
            self.assertEqual(first["runtime_init"]["model"], "mock-model")
            self.assertEqual(Path(first["files"]["report.html"]["path"]).read_text(), "first")
            self.assertEqual(Path(final["files"]["report.html"]["path"]).read_text(), "final")
            self.assertEqual(sha256_file(first["files"]["report.html"]["path"]),
                             first["files"]["report.html"]["sha256"])
            self.assertEqual((ws / "report.html").read_text(), "final")


if __name__ == "__main__":
    unittest.main()
