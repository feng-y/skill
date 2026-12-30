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
        self.commit("base")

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
                "blind": "complete", "results": "evals/x/RESULTS.md", **over}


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
