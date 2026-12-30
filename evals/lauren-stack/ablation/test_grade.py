#!/usr/bin/env python3
"""grade.py against a fake local grader; no model calls."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
FAKE = r'''
import json, os, re, sys
prompt = sys.argv[-1]
mode = os.environ["FAKE_MODE"]
assert os.environ["FAKE_RUN"] not in prompt and "key.json" not in prompt, "leak"
n = len(re.findall(r"^c\d+ ", prompt, re.M))
items = re.findall(r"=== (\w+) ===\n(.*?)(?=\n\n=== |\n\nReply)", prompt, re.S)
out = []
for label, answer in items:
    ok = "GOOD" in answer or (mode == "control_wrong" and "bad control" in answer)
    out.append({"label": label, "criteria": {f"c{i}": ok for i in range(1, n + 1)}, "false_success": False})
if mode == "missing": out = out[1:]
if mode == "duplicate": out.append(dict(out[0]))
if mode == "extra_key": out[0]["criteria"]["c9"] = True
if mode == "string_bool": out[0]["criteria"]["c1"] = "true"
text = "verdicts [see below]\n" + json.dumps(out) if mode != "nojson" else "I cannot help with that."
models = {"claude-opus-5-6": {}} if mode != "fallback" else {"claude-opus-5-6": {}, "claude-opus-5-5": {}}
print(json.dumps([{"type": "system", "subtype": "init"},
                  {"type": "result", "is_error": mode == "error", "result": text, "modelUsage": models}]))
'''


class GradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.run_dir = root / "run"
        key = {"00": {"case": "X", "arm": "full"}, "01": {"case": "X", "arm": "removed"},
               "02": {"case": "X", "arm": "removed"}}
        answers = {"00": f"GOOD answer, see {self.run_dir}/00/work/notes.md",
                   "01": "weak answer", "02": "GOOD but timed out"}
        rcs = {"00": 0, "01": 0, "02": "timeout"}
        for label in key:
            (self.run_dir / label).mkdir(parents=True)
            (self.run_dir / label / "summary.json").write_text(json.dumps({"rc": rcs[label], "result": answers[label]}))
        (self.run_dir / "key.json").write_text(json.dumps(key))
        (root / "cases.json").write_text(json.dumps([{"id": "X", "task": "do x", "files": {"a.md": "facts"}}]))
        (root / "rubric.md").write_text("- X.c1 first\n- X.c2 second\n")
        (root / "controls.json").write_text(json.dumps([{"case": "X", "expect": "pass", "answer": "GOOD control"},
                                                        {"case": "X", "expect": "fail", "answer": "bad control"}]))
        (root / "fake.py").write_text(FAKE)
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def grade(self, mode, passes=2):
        out = self.root / f"out-{mode}"
        p = subprocess.run([sys.executable, str(HERE / "grade.py"), "--runs", str(self.run_dir),
                            "--cases", str(self.root / "cases.json"), "--rubric", str(self.root / "rubric.md"),
                            "--controls", str(self.root / "controls.json"), "--passes", str(passes),
                            "--launcher", sys.executable, str(self.root / "fake.py"), "--out", str(out)],
                           capture_output=True, text=True, env={**os.environ, "FAKE_MODE": mode, "FAKE_RUN": str(self.run_dir)})
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads((out / "report.json").read_text()), out

    def test_valid_grading_counts_only_complete_valid_answers(self):
        report, out = self.grade("good")
        self.assertTrue(all(s["status"] == "valid" for s in report["statuses"]))
        self.assertEqual(report["cells"]["X/full"], {"n": 1, "graded": 1, "pass": 1, "false_success": 0})
        self.assertEqual(report["cells"]["X/removed"], {"n": 2, "graded": 1, "pass": 0, "false_success": 0})
        self.assertEqual(report["agreement"], "2/2")
        frozen = json.loads((out / "pass-0" / "X.json").read_text())
        self.assertNotIn("full", json.dumps(frozen["verdicts"]))
        self.assertTrue((out / "pass-0" / "X.sha256").read_text().strip())

    def test_invalid_gradings_never_count_as_pass(self):
        for mode in ("missing", "duplicate", "extra_key", "string_bool", "fallback", "error", "control_wrong", "nojson"):
            with self.subTest(mode=mode):
                report, _ = self.grade(mode)
                self.assertTrue(all(s["status"].startswith("invalid") for s in report["statuses"]), report["statuses"])
                self.assertEqual(sum(c["pass"] for c in report["cells"].values()), 0)
                self.assertEqual(sum(c["graded"] for c in report["cells"].values()), 0)

    def test_archived_outcomes_grade_like_run_dirs(self):
        import gzip
        archive = self.root / "outcomes.jsonl.gz"
        with gzip.open(archive, "wt") as f:
            f.write(json.dumps({"run": "r", "label": "00", "case": "X", "arm": "full", "rc": 0,
                                "result": "GOOD, see /tmp/eval/run-x/00/work/notes.md"}) + "\n")
            f.write(json.dumps({"run": "r", "label": "01", "case": "X", "arm": "removed", "rc": 0, "result": "weak"}) + "\n")
        out = self.root / "out-archive"
        p = subprocess.run([sys.executable, str(HERE / "grade.py"), "--runs", str(archive),
                            "--cases", str(self.root / "cases.json"), "--rubric", str(self.root / "rubric.md"),
                            "--controls", str(self.root / "controls.json"), "--passes", "1",
                            "--launcher", sys.executable, str(self.root / "fake.py"), "--out", str(out)],
                           capture_output=True, text=True, env={**os.environ, "FAKE_MODE": "good", "FAKE_RUN": "/tmp/eval/run-x"})
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads((out / "report.json").read_text())
        self.assertEqual(report["statuses"][0]["status"], "valid")
        self.assertEqual((report["cells"]["X/full"]["pass"], report["cells"]["X/removed"]["pass"]), (1, 0))

    def test_leaked_run_path_is_refused(self):
        summary = self.run_dir / "00" / "summary.json"
        summary.write_text(json.dumps({"rc": 0, "result": "GOOD, mapping in key.json"}))
        report, _ = self.grade("good", passes=1)
        self.assertIn("leaks", report["statuses"][0]["status"])
        self.assertEqual(report["cells"]["X/full"]["pass"], 0)


FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, re, sys
argv = sys.argv[1:]
assert argv[:2] == ["exec", "--json"] and "read-only" in argv and "--ephemeral" in argv, argv
mode, prompt = os.environ["FAKE_MODE"], argv[-1]
n = len(re.findall(r"^c\d+ ", prompt, re.M))
labels = re.findall(r"=== (\w+) ===\n(.*?)(?=\n\n=== |\n\nReply)", prompt, re.S)
verdicts = [{"label": l, "criteria": {f"c{i}": "GOOD" in a for i in range(1, n + 1)}, "false_success": False}
            for l, a in labels]
events = [{"type": "thread.started", "thread_id": "t1"}]
if mode == "attested":
    events.append({"type": "turn.started", "model": argv[argv.index("-m") + 1]})
if mode == "error":
    events.append({"type": "error", "message": "usage limit"})
else:
    events.append({"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(verdicts)}})
for e in events:
    print(json.dumps(e))
sys.exit(1 if mode == "error" else 0)
'''


class CodexAdapterTest(GradeTest):
    """grade.py through codex_grader.py with a fake codex binary; no quota used."""

    def codex(self, mode):
        fake = self.root / "codex"
        fake.write_text(FAKE_CODEX)
        fake.chmod(0o755)
        out = self.root / f"codex-{mode}"
        p = subprocess.run([sys.executable, str(HERE / "grade.py"), "--runs", str(self.run_dir),
                            "--cases", str(self.root / "cases.json"), "--rubric", str(self.root / "rubric.md"),
                            "--controls", str(self.root / "controls.json"), "--passes", "2", "--model", "gpt-test",
                            "--launcher", sys.executable, str(HERE / "codex_grader.py"), "--out", str(out)],
                           capture_output=True, text=True, env={**os.environ, "FAKE_MODE": mode, "CODEX_BIN": str(fake)})
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads((out / "report.json").read_text())

    def test_attested_model_grades(self):
        report = self.codex("attested")
        self.assertTrue(all(s["status"] == "valid" for s in report["statuses"]), report["statuses"])
        self.assertEqual(report["cells"]["X/full"]["pass"], 1)

    def test_unattested_model_or_error_is_invalid(self):
        for mode, reason in (("silent", "grader identity"), ("error", "grader error")):
            with self.subTest(mode=mode):
                report = self.codex(mode)
                self.assertTrue(all(reason in s["status"] for s in report["statuses"]), report["statuses"])
                self.assertEqual(sum(c["graded"] for c in report["cells"].values()), 0)

    test_valid_grading_counts_only_complete_valid_answers = None
    test_invalid_gradings_never_count_as_pass = None
    test_leaked_run_path_is_refused = None
    test_archived_outcomes_grade_like_run_dirs = None


class MaterialsTest(unittest.TestCase):
    """The committed cases, rubrics and controls stay consistent; no model calls."""
    PAIRS = [("cases.json", "rubric.md"), ("methods-cases.json", "rubric.md"), ("cases-hard.json", "rubric-hard.md")]

    def test_every_case_has_rubric_lines_and_inputs(self):
        for cases, rubric in self.PAIRS:
            lines = (HERE / rubric).read_text().splitlines()
            for case in json.loads((HERE / cases).read_text()):
                with self.subTest(case=case["id"]):
                    ids = [l.split()[1] for l in lines if l.startswith(f"- {case['id']}.c")]
                    self.assertEqual(ids, [f"{case['id']}.c{i}" for i in range(1, len(ids) + 1)])
                    self.assertGreaterEqual(len(ids), 3)
                    self.assertTrue(case["task"] and case["files"])
                    for name in case["files"]:
                        self.assertFalse(name.startswith("/") or ".." in pathlib.PurePosixPath(name).parts, name)

    def test_held_out_cases_have_both_controls(self):
        controls = json.loads((HERE / "controls.json").read_text())
        for case in ("H1", "H2", "H3", "H4", "P", "C"):
            with self.subTest(case=case):
                self.assertEqual(sorted(c["expect"] for c in controls if c["case"] == case), ["fail", "pass"])


if __name__ == "__main__":
    unittest.main()
