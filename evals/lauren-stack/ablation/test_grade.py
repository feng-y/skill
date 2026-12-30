#!/usr/bin/env python3
"""grade.py against a fake local grader; no model calls."""
import json
import os
import pathlib
from pathlib import Path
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
            (self.run_dir / label / "summary.json").write_text(json.dumps(
                {"rc": rcs[label], "error": False, "arm_matches_identity": True, "result": answers[label]}))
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
        out = Path(tempfile.mkdtemp(dir=self.root, prefix=f"out-{mode}-")) / "grade"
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
        frozen = json.loads((out / "pass-0" / "cases" / "X.json").read_text())
        self.assertNotIn("full", json.dumps(frozen["verdicts"]))
        self.assertTrue((out / "pass-0" / "cases" / "X.sha256").read_text().strip())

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
            ok = {"rc": 0, "error": False, "arm_matches_identity": True}
            f.write(json.dumps({"run": "r", "label": "00", "case": "X", "arm": "full", **ok,
                                "result": "GOOD, see /tmp/eval/run-x/00/work/notes.md"}) + "\n")
            f.write(json.dumps({"run": "r", "label": "01", "case": "X", "arm": "removed", **ok, "result": "weak"}) + "\n")
            f.write(json.dumps({"run": "r", "label": "02", "case": "X", "arm": "removed", "rc": 0,
                                "result": "GOOD but no identity fields"}) + "\n")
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

    def test_case_without_both_controls_is_invalid(self):
        (self.root / "controls.json").write_text(json.dumps([{"case": "X", "expect": "pass", "answer": "GOOD control"}]))
        report, _ = self.grade("good")
        self.assertTrue(all("needs at least one pass and one fail control" in s["status"] for s in report["statuses"]))
        self.assertEqual(report["cells"]["X/full"]["pass"], 0)

    def test_zero_passes_is_refused(self):
        p = subprocess.run([sys.executable, str(HERE / "grade.py"), "--runs", str(self.run_dir),
                            "--cases", str(self.root / "cases.json"), "--rubric", str(self.root / "rubric.md"),
                            "--controls", str(self.root / "controls.json"), "--passes", "0",
                            "--launcher", sys.executable, str(self.root / "fake.py"), "--out", str(self.root / "o0")],
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.root / "o0" / "report.json").exists())

    def test_errored_or_misidentified_actor_is_excluded(self):
        for field, value in (("error", True), ("arm_matches_identity", False), ("arm_matches_identity", None)):
            with self.subTest(field=field, value=value):
                path = self.run_dir / "00" / "summary.json"
                record = json.loads(path.read_text())
                record.update(error=False, arm_matches_identity=True)
                record[field] = value
                path.write_text(json.dumps(record))
                report, _ = self.grade("good")
                self.assertEqual((report["cells"]["X/full"]["graded"], report["cells"]["X/full"]["pass"]), (0, 0))
                self.assertTrue(any(e["label"] == "00" for e in report["excluded"]))
                path.write_text(json.dumps({**record, "error": False, "arm_matches_identity": True}))

    def test_blind_key_is_written_after_freeze(self):
        _, out = self.grade("good", passes=1)
        key = json.loads((out / "pass-0" / "key.json").read_text())
        frozen = json.loads((out / "pass-0" / "cases" / "X.json").read_text())
        self.assertEqual(set(key["X"]), set(frozen["verdicts"]))
        self.assertEqual(sorted(v["kind"] for v in key["X"].values()), ["actor", "actor", "control", "control"])

    def test_case_named_key_keeps_its_frozen_verdict(self):
        for path in (self.root / "cases.json", self.root / "controls.json", self.run_dir / "key.json"):
            path.write_text(path.read_text().replace('"X"', '"key"'))
        rubric = self.root / "rubric.md"
        rubric.write_text(rubric.read_text().replace("X.c", "key.c"))
        report, out = self.grade("good", passes=1)
        self.assertEqual(report["statuses"][0]["status"], "valid")
        self.assertIn("verdicts", json.loads((out / "pass-0" / "cases" / "key.json").read_text()))
        self.assertIn("key", json.loads((out / "pass-0" / "key.json").read_text()))

    def test_case_id_that_escapes_its_directory_is_refused(self):
        cases = self.root / "cases.json"
        cases.write_text(cases.read_text().replace('"X"', '"../key"'))
        with self.assertRaisesRegex(AssertionError, "unsafe"):
            self.grade("good", passes=1)

    def test_leaked_run_path_is_refused(self):
        summary = self.run_dir / "00" / "summary.json"
        summary.write_text(json.dumps({"rc": 0, "error": False, "arm_matches_identity": True,
                                       "result": "GOOD, mapping in key.json"}))
        report, _ = self.grade("good", passes=1)
        self.assertIn("leaks", report["statuses"][0]["status"])
        self.assertEqual(report["cells"]["X/full"]["pass"], 0)


FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, re, sys
argv = sys.argv[1:]
assert argv[0] == "exec" and "read-only" in argv and "--ephemeral" in argv and "--json" not in argv, argv
mode, prompt, last = os.environ["FAKE_MODE"], argv[-1], argv[argv.index("-o") + 1]
n = len(re.findall(r"^c\d+ ", prompt, re.M))
labels = re.findall(r"=== (\w+) ===\n(.*?)(?=\n\n=== |\n\nReply)", prompt, re.S)
verdicts = [{"label": l, "criteria": {f"c{i}": "GOOD" in a for i in range(1, n + 1)}, "false_success": False}
            for l, a in labels]
header = "OpenAI Codex v0\n--------\nworkdir: /tmp\n"
if mode == "attested":
    header += "model: " + argv[argv.index("-m") + 1] + "\n"
sys.stderr.write(header + "provider: test\n--------\n")
if mode == "error":
    sys.stderr.write("ERROR: usage limit\n")
    sys.exit(1)
open(last, "w").write(json.dumps(verdicts))
print(json.dumps(verdicts))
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
    test_case_without_both_controls_is_invalid = None
    test_zero_passes_is_refused = None
    test_errored_or_misidentified_actor_is_excluded = None
    test_blind_key_is_written_after_freeze = None
    test_case_named_key_keeps_its_frozen_verdict = None
    test_case_id_that_escapes_its_directory_is_refused = None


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

    def test_every_case_has_both_controls(self):
        controls = json.loads((HERE / "controls.json").read_text())
        for case in (c["id"] for cases, _ in self.PAIRS for c in json.loads((HERE / cases).read_text())):
            with self.subTest(case=case):
                self.assertEqual(sorted(c["expect"] for c in controls if c["case"] == case), ["fail", "pass"])


if __name__ == "__main__":
    unittest.main()
