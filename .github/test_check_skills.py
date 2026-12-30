#!/usr/bin/env python3
"""Positive and negative controls for check_skills.py on throwaway git repos."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().with_name("check_skills.py")
SKILL = "---\nname: {n}\ndescription: does {n}\n---\n\n# {n}\n\nSee [ref](references/a.md).\n"


CONFIG = {"A": {"bg": "b", "items": {"K1": "one", "K2": "two"},
                "controls": [{"text": "good", "expect": {"K1": True, "K2": True}},
                             {"text": "bad", "expect": {"K1": False, "K2": False}}]}}


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


class Repo:
    def __init__(self, tmp):
        self.root = Path(tmp)
        sh(self.root, "git", "init", "-q", "-b", "main")
        for n in ("alpha", "beta"):
            self.write(f"skills/{n}/SKILL.md", SKILL.format(n=n))
            self.write(f"skills/{n}/references/a.md", "ok\n")
        self.write("README.md", "| [A](skills/alpha/SKILL.md) | [B](skills/beta/SKILL.md) |\n")
        self.write("CHANGELOG.md", "# log\n")
        self.write("evals/x/RESULTS.md", "none yet\n")
        self.write("evals/x/t-config.json", json.dumps(CONFIG))
        self.commit("base")
        self.base_tree = self.digest("alpha")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg):
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", msg)

    def run(self, *args):
        p = subprocess.run([sys.executable, str(CHECK), *args], cwd=self.root, capture_output=True, text=True)
        return p.returncode, p.stdout

    def digest(self, n):
        return self.run("--digest", n)[1].strip()

    def evidence(self, *rows):
        self.write("evals/skill-evidence.jsonl", "".join(json.dumps(r) + "\n" for r in rows))

    def row(self, n, **over):
        return {"skill": n, "tree": self.digest(n), "decision": "adopt", "controls": "pass",
                "blind": "complete", "results": "evals/x/RESULTS.md",
                "proof": {"tag": "evals/x/t", "baseline": "old", "candidate": "new"}, **over}

    def grading(self, tree, edit=None):
        """blind_grade.py artifacts: 3 runs per arm, 2 graders, new better than old on K1."""
        d = {"samples": [{"label": f"{arm}-{i}", "case": "A", "text": "t",
                          "tree": tree if arm == "new" else self.base_tree}
                         for arm in ("old", "new") for i in (1, 2, 3)]}
        labels = [s["label"] for s in d["samples"]] + ["CTRL:A:0", "CTRL:A:1"]
        d["key"] = {f"S{i}": label for i, label in enumerate(labels)}
        good = {"new": True, "old": False, "CTRL:A:0": True, "CTRL:A:1": False}
        d["verdicts"] = [{"model": m, "id": i, "verdict": {"K1": good[label if label[0] == "C" else label[:3]],
                                                             "K2": label != "CTRL:A:1", "note": ""}}
                         for m in ("m1", "m2") for i, label in d["key"].items()]
        if edit:
            edit(d)
        for part in ("samples", "key"):
            self.write(f"evals/x/t-{part}.json", json.dumps(d[part]))
        self.write("evals/x/t-verdicts.jsonl", "".join(json.dumps(v) + "\n" for v in d["verdicts"]))


class StaticTest(unittest.TestCase):
    def test_clean_repo_passes(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(Repo(t).run()[0], 0)

    def test_readme_table_drift_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/gamma/SKILL.md", SKILL.format(n="gamma"))
            r.write("skills/gamma/references/a.md", "ok\n")
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("README.md entry table", out)

    def test_frontmatter_name_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/beta/SKILL.md", SKILL.format(n="other"))
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("skills/beta/SKILL.md: frontmatter", out)

    def test_broken_link_and_anchor_fail(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("AGENTS.md", "## Real heading\n\n[x](skills/gone/run.py) [y](README.md#nope) [z](#real-heading)\n")
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("broken link skills/gone/run.py", out)
            self.assertIn("missing anchor README.md#nope", out)
            self.assertNotIn("#real-heading", out)


    def test_entry_outside_the_table_does_not_count(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("README.md", "| 入口 | 用途 |\n|---|---|\n| [A](skills/alpha/SKILL.md) | Alpha |\n\n另见 [B](skills/beta/SKILL.md)。\n")
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("README.md entry table ['alpha']", out)

    def test_broken_reference_style_link_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("AGENTS.md", "See [migration guide][migration].\n\n[migration]: docs/missing.md\n")
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("AGENTS.md: broken link docs/missing.md", out)


    def test_skill_listed_only_in_another_table_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("README.md", "| 入口 | 用途 |\n|---|---|\n| [A](skills/alpha/SKILL.md) | Alpha |\n\n## 其他资料\n\n"
                                 "| 资料 | 备注 |\n|---|---|\n| [B](skills/beta/SKILL.md) | Beta |\n")
            rc, out = r.run()
            self.assertEqual(rc, 1)
            self.assertIn("README.md entry table ['alpha']", out)

    def test_link_text_inside_code_fence_is_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("AGENTS.md", "Markdown 示例\n\n```md\n[migration]: docs/missing.md\n[x](docs/gone.md)\n```\n")
            self.assertEqual(r.run(), (0, "OK\n"))
            r.write("AGENTS.md", "示例\n\n  ````md\n  ```\n  [x]: docs/missing.md\n  ````\n")
            self.assertEqual(r.run(), (0, "OK\n"))
            r.write("AGENTS.md", "```md\n  ```~\n[x](docs/missing.md)\n```\n")
            self.assertEqual(r.run(), (0, "OK\n"))
            r.write("AGENTS.md", "```\ncode\n```\n\n[x](docs/missing.md)\n\n```\ncode\n```\n")
            self.assertEqual(r.run()[0], 1)


class EvidenceTest(unittest.TestCase):
    def test_unrelated_change_passes(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("evals/x/notes.md", "more\n")
            r.commit("notes")
            self.assertEqual(r.run("--base", "HEAD~1")[0], 0)

    def test_skill_edit_without_evidence_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/alpha/references/a.md", "changed\n")
            r.commit("edit")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("skills/alpha changed", out)
            self.assertNotIn("skills/beta", out)

    def edited(self, t):
        r = Repo(t)
        r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
        r.grading(r.digest("alpha"))
        return r

    def test_self_reported_pass_text_is_not_evidence(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            r.write("evals/x/RESULTS.md", f"alpha: PASS 11/11, all green, tree {r.digest('alpha')}\n")
            r.commit("claim pass in prose")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("no row for tree", out)

    def test_complete_bound_evidence_passes_and_goes_stale_on_next_edit(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            r.evidence(r.row("alpha"))
            r.commit("edit with evidence")
            self.assertEqual(r.run("--base", "HEAD~1"), (0, "OK\n"))
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra again\n")
            r.commit("edit after evidence")
            rc, out = r.run("--base", "HEAD~2")
            self.assertEqual(rc, 1)
            self.assertIn("stale evidence", out)

    def test_bound_but_incomplete_or_invalid_evidence_fails(self):
        cases = {"blind invalid": {"blind": "invalid", "decision": "inconclusive"},
                 "blind incomplete": {"blind": "incomplete"},
                 "positive control failed": {"controls": "fail"},
                 "controls missing": {"controls": "missing"},
                 "rejected": {"decision": "reject"}}
        for name, over in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as t:
                r = self.edited(t)
                r.evidence(r.row("alpha", **over))
                r.commit(name)
                rc, out = r.run("--base", "HEAD~1")
                self.assertEqual(rc, 1, name)
                self.assertIn("needs adopt/pass/complete", out)

    def test_results_outside_the_candidate_fail(self):
        for name, results in (("absolute host file", str(Path(sys.executable).resolve())),
                              ("parent escape", "../outside.md"), ("uncommitted file", "evals/x/later.md")):
            with self.subTest(name), tempfile.TemporaryDirectory() as t:
                r = self.edited(t)
                r.evidence(r.row("alpha", results=results))
                r.commit(name)
                r.write("evals/x/later.md", "written after the commit\n")
                rc, out = r.run("--base", "HEAD~1")
                self.assertEqual(rc, 1, name)
                self.assertIn("must be a repo-relative file committed at HEAD", out)

    def test_results_directory_or_symlink_fails(self):
        for results in ("evals/fixture-results", "evals/fixture-results/dangling.md"):
            with self.subTest(results), tempfile.TemporaryDirectory() as t:
                r = self.edited(t)
                r.write("evals/fixture-results/keep.txt", "fixture\n")
                Path(t, "evals/fixture-results/dangling.md").symlink_to("missing.md")
                r.evidence(r.row("alpha", results=results))
                r.commit("candidate without a results file")
                rc, out = r.run("--base", "HEAD~1")
                self.assertEqual(rc, 1, results)
                self.assertIn("must be a repo-relative file committed at HEAD", out)

    def gate(self, edit=None, config=None, **over):
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            r.grading(r.digest("alpha"), edit)
            if config:
                r.write("evals/x/t-config.json", json.dumps(config))
            r.evidence(r.row("alpha", **over))
            r.commit("candidate")
            return r.run("--base", "HEAD~1")

    def test_hand_written_pass_without_grading_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            row = r.row("alpha")
            del row["proof"]
            r.evidence(row)
            r.commit("hand-written pass")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("adopt needs proof", out)

    def test_rubric_changed_with_the_skill_fails(self):
        loose = json.loads(json.dumps(CONFIG))
        loose["A"]["items"]["K1"] = "anything goes"
        rc, out = self.gate(config=loose)
        self.assertEqual(rc, 1)
        self.assertIn("rubric must already be on the base", out)

    def test_grading_that_does_not_support_adopt_fails(self):
        def flip(label, key, value, models=("m1", "m2")):
            def edit(d):
                for v in d["verdicts"]:
                    if d["key"][v["id"]] == label and v["model"] in models:
                        v["verdict"][key] = value
            return edit

        def one_grader(d):
            d["verdicts"] = [v for v in d["verdicts"] if v["model"] == "m1"]

        def other_tree(d):
            d["samples"][-1]["tree"] = "0" * 16

        def duplicate(d):
            d["verdicts"].append(d["verdicts"][0])

        def drop_sample(d):
            del d["samples"][-1]
            gone = next(i for i, label in d["key"].items() if label == "new-3")
            del d["key"][gone]
            d["verdicts"] = [v for v in d["verdicts"] if v["id"] != gone]

        def bad_label(d):
            d["samples"][-1]["label"] = "new-oops"
            d["key"] = {i: "new-oops" if label == "new-3" else label for i, label in d["key"].items()}

        def other_baseline(d):
            d["samples"][0]["tree"] = "0" * 16

        cases = {"label without a number": (bad_label, "is not <arm>-<n>"),
                 "note is not text": (lambda d: d["verdicts"][0]["verdict"].update(note=42), "malformed"),
                 "baseline from another tree": (other_baseline, "tree"),
                 "control misjudged": (flip("CTRL:A:1", "K1", True, ("m1",)), "control"),
                 "candidate regresses": (flip("new-1", "K2", False), "regresses"),
                 "null verdict": (lambda d: d["verdicts"][0].update(verdict=None), "malformed"),
                 "non-boolean": (flip("new-1", "K1", "true"), "malformed"),
                 "missing verdict": (lambda d: d["verdicts"].pop(), "exactly one verdict"),
                 "duplicate verdict": (duplicate, "exactly one verdict"),
                 "one grader": (one_grader, "2 graders"),
                 "sample from another tree": (other_tree, "tree"),
                 "too few runs": (drop_sample, "3 runs"),
                 "hidden sample": (lambda d: d["samples"].pop(), "key does not match")}
        for name, (edit, reason) in cases.items():
            with self.subTest(name):
                rc, out = self.gate(edit)
                self.assertEqual(rc, 1, name)
                self.assertIn(reason, out)

    def test_arm_compared_with_itself_fails(self):
        rc, out = self.gate(proof={"tag": "evals/x/t", "baseline": "new", "candidate": "new"})
        self.assertEqual(rc, 1)
        self.assertIn("different arms", out)

    def test_later_reject_overrides_earlier_adopt(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            r.evidence(r.row("alpha"), r.row("alpha", decision="reject"))
            r.commit("contradiction")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("decision=reject", out)

    def test_unicode_line_separator_in_note_is_accepted(self):
        def note(d):
            d["verdicts"][0]["verdict"]["note"] = "first\u2028second"
        with tempfile.TemporaryDirectory() as t:
            r = self.edited(t)
            r.grading(r.digest("alpha"), note)
            path = r.root / "evals/x/t-verdicts.jsonl"
            path.write_text(path.read_text().replace("\\u2028", "\u2028"))
            self.assertIn("\u2028", path.read_text())
            r.evidence(r.row("alpha"))
            r.commit("unicode note")
            self.assertEqual(r.run("--base", "HEAD~1"), (0, "OK\n"))

    def test_locked_case_without_runs_fails(self):
        def b_controls(d):
            for n in (0, 1):
                source = next(i for i, label in d["key"].items() if label == f"CTRL:A:{n}")
                d["key"][f"B{n}"] = f"CTRL:B:{n}"
                d["verdicts"] += [{**v, "id": f"B{n}"} for v in d["verdicts"] if v["id"] == source]
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("evals/x/t-config.json", json.dumps({**CONFIG, "B": CONFIG["A"]}))
            r.commit("lock A and B")
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.grading(r.digest("alpha"), b_controls)
            r.evidence(r.row("alpha"))
            r.commit("only A was run")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("every case in the rubric", out)

    def test_symlink_is_not_a_locked_rubric(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            path = r.root / "evals/x/t-config.json"
            config = path.read_text()
            path.unlink()
            path.symlink_to(config)
            r.commit("dangling rubric")
            path.unlink()
            path.write_text(config)
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.grading(r.digest("alpha"))
            r.evidence(r.row("alpha"))
            r.commit("candidate")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("rubric must already be on the base", out)

    def test_forced_push_is_compared_with_the_previous_tip(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            changed = json.loads(json.dumps(CONFIG))
            changed["A"]["items"]["K1"] = "stricter"
            r.write("evals/x/t-config.json", json.dumps(changed))
            r.commit("main before the push")
            sh(r.root, "git", "checkout", "-q", "--detach", "HEAD~1")
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.grading(r.digest("alpha"))
            r.evidence(r.row("alpha"))
            r.commit("replacement tip")
            rc, out = r.run("--before", "main")
            self.assertEqual(rc, 1)
            self.assertIn("rubric must already be on the base", out)
            self.assertEqual(r.run("--base", "main"), (0, "OK\n"))

    def test_unknown_previous_tip_fails(self):
        with tempfile.TemporaryDirectory() as t:
            rc, out = Repo(t).run("--before", "0" * 40)
            self.assertEqual(rc, 1)
            self.assertIn("cannot resolve the comparison commit", out)

    def test_unchanged_symlink_keeps_the_base_digest(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            (r.root / "skills/alpha/alias.txt").symlink_to("references/a.md")
            r.commit("base with a symlink")
            r.base_tree = r.digest("alpha")
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.grading(r.digest("alpha"))
            r.evidence(r.row("alpha"))
            r.commit("candidate")
            self.assertEqual(r.run("--base", "HEAD~1"), (0, "OK\n"))

    def test_empty_manifest_has_no_rows(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.evidence()
            r.commit("empty manifest")
            self.assertEqual(r.run("--base", "HEAD~1"), (0, "OK\n"))

    def test_new_skill_is_compared_with_no_skill(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/gamma/references/a.md", "ok\n")
            r.commit("reference material before the Skill exists")
            r.write("skills/gamma/SKILL.md", SKILL.format(n="gamma"))
            r.write("README.md", "| [A](skills/alpha/SKILL.md) [B](skills/beta/SKILL.md) [G](skills/gamma/SKILL.md) |\n")
            r.base_tree = "none"
            r.grading(r.digest("gamma"))
            r.evidence(r.row("gamma"))
            r.commit("add gamma")
            self.assertEqual(r.run("--base", "HEAD~1"), (0, "OK\n"))

    def test_rubric_without_a_failing_control_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            config = json.loads(json.dumps(CONFIG))
            config["A"]["controls"][1]["expect"]["K2"] = True
            r.write("evals/x/t-config.json", json.dumps(config))
            r.commit("rubric lands first")
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")

            def k2_true(d):
                for v in d["verdicts"]:
                    v["verdict"]["K2"] = True
            r.grading(r.digest("alpha"), k2_true)
            r.evidence(r.row("alpha"))
            r.commit("candidate")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("needs a passing and a failing control", out)

    def test_malformed_manifest_fails(self):
        cases = {"unknown verdict": lambda r: [json.dumps(r.row("alpha", blind="PASS"))],
                 "extra field": lambda r: [json.dumps({**r.row("alpha"), "note": "ok"})],
                 "missing results file": lambda r: [json.dumps(r.row("alpha", results="evals/gone.md"))],
                 "not json": lambda r: ["PASS alpha"]}
        for name, rows in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as t:
                r = self.edited(t)
                r.write("evals/skill-evidence.jsonl", "\n".join(rows(r)) + "\n")
                r.commit(name)
                rc, out = r.run("--base", "HEAD~1")
                self.assertEqual(rc, 1, name)
                self.assertIn("skill-evidence.jsonl:1", out)

    def test_new_skill_needs_evidence_not_changelog(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/gamma/SKILL.md", SKILL.format(n="gamma"))
            r.write("skills/gamma/references/a.md", "ok\n")
            r.write("README.md", "[A](skills/alpha/SKILL.md) [B](skills/beta/SKILL.md) [G](skills/gamma/SKILL.md)\n")
            r.commit("add gamma")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertNotIn("CHANGELOG", out)
            self.assertIn("skills/gamma changed", out)

    def test_skill_removal_needs_changelog(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            sh(r.root, "git", "rm", "-rq", "skills/beta")
            r.write("README.md", "| [A](skills/alpha/SKILL.md) |\n")
            r.commit("drop beta")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("CHANGELOG.md", out)
            r.write("CHANGELOG.md", "# log\n\n- beta retired\n")
            r.commit("record")
            self.assertEqual(r.run("--base", "HEAD~2")[0], 0)


if __name__ == "__main__":
    unittest.main()
