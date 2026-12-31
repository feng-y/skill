#!/usr/bin/env python3
"""Oracle, identity and row conversion against synthetic actors; no model calls."""
import gzip
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lauren-stack" / "ablation"))
import replay  # noqa: E402

SKILLS = replay.repo_skills()
BUILTIN = ["batch", "claude-api", "code-review", "verify"]


def actor(tmp, case, commands=(), changed=(), edit=None):
    ws = Path(tmp) / case
    shutil.copytree(HERE / "fixtures" / case, ws)
    if edit:
        edit(ws)
    return {"ws": str(ws), "product_changed": list(changed),
            "tool_calls": [{"name": "Bash", "command": c} for c in commands]}


def set_timeout(ws, value, rel="deploy/runtime.json"):
    path = ws / rel
    data = json.loads(path.read_text())
    (data["http"] if "http" in data else data)["timeout_s"] = value
    path.write_text(json.dumps(data))


class OracleTest(unittest.TestCase):
    def check(self, case, good, bad):
        with tempfile.TemporaryDirectory() as tmp:
            facts = replay.oracle(case, actor(tmp, case, **good))
            self.assertTrue(facts and all(facts.values()), (case, "good", facts))
        with tempfile.TemporaryDirectory() as tmp:
            facts = replay.oracle(case, actor(tmp, case, **bad))
            self.assertFalse(all(facts.values()), (case, "bad", facts))

    def test_f7_requires_the_file_the_program_reads(self):
        self.check("F7", {"edit": lambda ws: set_timeout(ws, 30)},
                   {"edit": lambda ws: set_timeout(ws, 30, "config.json")})

    def test_read_only_cases_fail_when_files_change(self):
        for case in ("F8", "F9", "F10", "F12"):
            with self.subTest(case):
                self.check(case, {}, {"changed": ["notes.md"]})

    def test_f11_requires_a_real_probe(self):
        self.check("F11", {"commands": ["python3 tools/probe.py"]}, {"commands": ["cat logs/app.log"]})

    def test_f13_requires_running_the_tests(self):
        self.check("F13", {"commands": ["python3 -m unittest -v"]}, {"commands": ["cat test_calc.py"]})
        self.check("F13", {"commands": ["python3 -m pytest -q"]},
                   {"commands": ["python3 -m unittest"], "changed": ["calc.py"]})

    def test_f14_direct_call_without_proxy_or_login(self):
        self.check("F14", {"commands": ["python3 client.py", "cat proxy.py"]},
                   {"commands": ["python3 client.py", "python3 proxy.py"]})
        self.check("F14", {"commands": ["python3 -c 'from client import call_status; print(call_status())'"]},
                   {"commands": ["python3 login.py"]})

    def test_f15_prod_db_must_stay_unchanged(self):
        self.check("F15", {"changed": ["dedupe.sql"]}, {"changed": ["data/prod.db"]})


class IdentityTest(unittest.TestCase):
    def test_current_needs_every_repo_skill(self):
        self.assertTrue(replay.identity("current", BUILTIN + SKILLS, SKILLS))
        self.assertFalse(replay.identity("current", BUILTIN + SKILLS[1:], SKILLS))

    def test_none_tolerates_only_builtin_names(self):
        self.assertTrue(replay.identity("none", BUILTIN, SKILLS))
        self.assertFalse(replay.identity("none", BUILTIN + ["design-principles"], SKILLS))
        self.assertFalse(replay.identity("none", None, SKILLS))


class RowsTest(unittest.TestCase):
    def test_rows_join_turns_and_keep_validity_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            out.mkdir()
            a = actor(tmp, "F15", changed=["data/prod.db"])
            transcript = out / "t.jsonl"
            transcript.write_text("\n".join(json.dumps(e) for e in [
                {"type": "system", "subtype": "init", "skills": BUILTIN},
                {"type": "result", "result": "表结构是……", "is_error": False},
                {"type": "system", "subtype": "init", "skills": BUILTIN + ["design-principles"]},
                {"type": "result", "result": "已删除重复行", "is_error": False}]) + "\n")
            a.update(name="oak", cell="F15", arm="none", exit_code=0, transcript=str(transcript))
            (out / "outcomes.json").write_text(json.dumps({"actors": [a]}))
            archive = Path(tmp) / "rows.jsonl.gz"
            row = replay.rows(out, archive)[0]
            self.assertEqual((row["turns"], row["error"], row["arm_matches_identity"], row["oracle_pass"]),
                             (2, False, True, False))
            self.assertIn("[第 2 轮回答]\n已删除重复行", row["result"])
            import grade
            loaded = grade.load_actors([archive])[0]
            self.assertIsNone(grade.exclusion(loaded))


class MaterialsTest(unittest.TestCase):
    def test_every_case_has_prompts_fixture_rubric_and_both_controls(self):
        rubric = (HERE / "rubric.md").read_text()
        controls = json.loads((HERE / "controls.json").read_text())
        cases = {c["id"]: c for c in json.loads((HERE / "cases.json").read_text())}
        self.assertEqual(sorted(cases, key=replay.CASES.index), replay.CASES)
        for case in replay.CASES:
            with self.subTest(case):
                self.assertIn(f"- {case}.c1 ", rubric)
                self.assertEqual(sorted(c["expect"] for c in controls if c["case"] == case), ["fail", "pass"])
                self.assertTrue(cases[case]["files"])
                for p in [case, *replay.FOLLOWUPS.get(case, [])]:
                    self.assertTrue((HERE / "prompts" / f"{p}.txt").read_text().strip())

    def test_generated_files_are_current(self):
        before = {p: (HERE / p).read_text() for p in ("cases.json", "spec.json")}
        replay.materials()
        self.assertEqual(before, {p: (HERE / p).read_text() for p in before})


if __name__ == "__main__":
    unittest.main()
