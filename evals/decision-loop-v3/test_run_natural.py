#!/usr/bin/env python3
"""Offline checks for run_natural.py identity and Skill-load parsing; no model calls."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_natural import parse_events, tree_identity


def git(root, *a):
    subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)


def repo(tmp):
    root = pathlib.Path(tmp)
    (root / "skills/alpha").mkdir(parents=True)
    (root / "skills/alpha/SKILL.md").write_text("v1\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "v1")
    return root


class IdentityTest(unittest.TestCase):
    def test_clean_checkout_is_commit_bound(self):
        with tempfile.TemporaryDirectory() as t:
            ident = tree_identity(repo(t))
            self.assertTrue(ident["commit_bound"])
            self.assertEqual(len(ident["git"]), 40)

    def test_dirty_checkout_is_not_bound_to_head(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            clean = tree_identity(root)
            (root / "skills/alpha/SKILL.md").write_text("v2 uncommitted\n")
            dirty = tree_identity(root)
            self.assertFalse(dirty["commit_bound"])
            self.assertIsNone(dirty["git"])
            self.assertEqual(dirty["dirty_head"], clean["git"])
            self.assertNotEqual(dirty["skills_sha256"], clean["skills_sha256"])

    def test_untracked_skill_file_is_dirty(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            (root / "skills/alpha/extra.md").write_text("new\n")
            self.assertFalse(tree_identity(root)["commit_bound"])

    def test_ignored_but_copied_file_is_dirty(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            (root / ".gitignore").write_text("skills/alpha/local.md\n")
            git(root, "add", ".gitignore")
            git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "ignore local file")
            (root / "skills/alpha/local.md").write_text("not in HEAD\n")
            self.assertFalse(tree_identity(root)["commit_bound"])

    def test_pycache_does_not_make_tree_dirty(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            (root / ".gitignore").write_text("__pycache__/\n")
            git(root, "add", ".gitignore")
            git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "ignore caches")
            (root / "skills/alpha/__pycache__").mkdir()
            (root / "skills/alpha/__pycache__/x.pyc").write_bytes(b"x")
            self.assertTrue(tree_identity(root)["commit_bound"])

    def test_pycache_lookalike_filename_still_counts(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            rel = pathlib.Path("skills/alpha/notes__pycache__.md")
            (root / rel).write_text("committed\n")
            git(root, "add", str(rel))
            git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "add notes")
            (root / rel).write_text("modified\n")
            self.assertFalse(tree_identity(root)["commit_bound"])

    def test_rename_into_pycache_is_dirty(self):
        with tempfile.TemporaryDirectory() as t:
            root = repo(t)
            git(root, "config", "status.renames", "true")
            (root / "skills/alpha/__pycache__").mkdir()
            git(root, "mv", "skills/alpha/SKILL.md", "skills/alpha/__pycache__/notes.md")
            self.assertFalse(tree_identity(root)["commit_bound"])

    def test_generated_arm_outside_git_has_digest_only(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            (root / "skills/alpha").mkdir(parents=True)
            (root / "skills/alpha/SKILL.md").write_text("ablated\n")
            ident = tree_identity(root)
            self.assertEqual((ident["commit_bound"], ident["git"], ident["dirty_head"]), (False, None, None))
            self.assertEqual(len(ident["skills_sha256"]), 64)


def use(uid, skill="design-principles"):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": uid, "name": "Skill", "input": {"skill": skill}, "caller": {"type": "direct"}}]}}


def result(uid, ok=True, is_error=None):
    part = {"type": "tool_result", "tool_use_id": uid, "content": f"Launching skill: x" if ok else "Unknown skill"}
    if is_error is not None:
        part["is_error"] = is_error
    return {"type": "user", "message": {"content": [part]}, "tool_use_result": {"success": ok, "commandName": "x"}}


def parse(*events):
    return parse_events([json.dumps(e) for e in events], "/ws")


class LoadTest(unittest.TestCase):
    def test_successful_result_counts(self):
        r = parse(use("u1"), result("u1"))
        self.assertEqual((r["requested"], r["loaded"]), (["design-principles"], ["design-principles"]))

    def test_error_result_does_not_count(self):
        self.assertEqual(parse(use("u1"), result("u1", ok=False, is_error=True))["loaded"], [])

    def test_unsuccessful_meta_does_not_count(self):
        self.assertEqual(parse(use("u1"), result("u1", ok=False))["loaded"], [])

    def test_missing_result_does_not_count(self):
        r = parse(use("u1"))
        self.assertEqual((r["requested"], r["loaded"]), (["design-principles"], []))

    def test_result_for_other_call_does_not_count(self):
        self.assertEqual(parse(use("u1"), result("u2"))["loaded"], [])


if __name__ == "__main__":
    unittest.main()
