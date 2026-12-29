#!/usr/bin/env python3
"""Positive and negative controls for check_skills.py on throwaway git repos."""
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

    def digest_line(self, n):
        return self.run("--digest", n)[1].strip()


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

    def test_self_reported_pass_without_binding_fails(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.write("evals/x/RESULTS.md", "alpha: PASS 11/11, all green\nskill-tree alpha 0000000000000000\n")
            r.commit("claim pass")
            rc, out = r.run("--base", "HEAD~1")
            self.assertEqual(rc, 1)
            self.assertIn("skills/alpha changed", out)

    def test_bound_evidence_passes_and_goes_stale_on_next_edit(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
            r.write("evals/x/RESULTS.md", f"candidate {r.digest_line('alpha')}\n")
            r.commit("edit with evidence")
            self.assertEqual(r.run("--base", "HEAD~1")[0], 0)
            r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra again\n")
            r.commit("edit after evidence")
            rc, out = r.run("--base", "HEAD~2")
            self.assertEqual(rc, 1)
            self.assertIn("stale evidence", out)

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
