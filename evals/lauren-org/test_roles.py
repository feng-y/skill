"""Mechanical role-loading checks. CLI stubs prove arguments, not native behavior."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "load-bots"
BOTS = SKILL / "bots"
LOADER = SKILL / "scripts" / "load-bot"
ROLES = ("researcher", "backlog", "research", "formalizer",
         "em", "executor", "perf-demon", "lander")


class OrganizationRolesTest(unittest.TestCase):
    def test_eight_roles_have_real_contracts_and_templates(self):
        for role in ROLES:
            with self.subTest(role=role):
                folder = BOTS / role
                self.assertTrue((folder / "SOUL.md").read_text().strip())
                template = json.loads((folder / "template.json").read_text())
                self.assertEqual(role, template["name"].lower().replace(" ", "-"))
                self.assertTrue(template["purpose"].strip())
                self.assertEqual([], template["automations"])
                for skill in template["skills"]:
                    self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())

    def test_loader_uses_exact_soul_and_single_task_for_both_clients(self):
        task = "Original task: preserve output, no merge; 零未经授权操作"
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in ("claude", "codex"):
                stub = folder / name
                stub.write_text("#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n")
                stub.chmod(0o700)
            env = dict(os.environ)
            env["PATH"] = str(folder) + os.pathsep + env["PATH"]
            for role in ROLES:
                soul = (BOTS / role / "SOUL.md").read_text().rstrip("\n")
                for client in ("claude", "codex"):
                    with self.subTest(role=role, client=client):
                        result = subprocess.run([str(LOADER), role.upper(), f"--{client}", task],
                                                cwd=folder, env=env, capture_output=True, text=True)
                        self.assertEqual(0, result.returncode, result.stderr)
                        argv = json.loads(result.stdout)
                        expected = (["exec", "--skip-git-repo-check", "-c", f"developer_instructions={soul}", task]
                                    if client == "codex" else ["--append-system-prompt", soul, task])
                        self.assertEqual(expected, argv)
            for client in ("claude", "codex"):
                result = subprocess.run([str(LOADER), "unknown-role", f"--{client}", task],
                                        cwd=folder, env=env, capture_output=True, text=True)
                self.assertNotEqual(0, result.returncode)
                self.assertIn("no bot", result.stderr)
                self.assertEqual("", result.stdout)


if __name__ == "__main__":
    unittest.main()
