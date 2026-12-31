"""Mechanical role dispatch only; no model/session execution."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LOADER = ROOT / 'skills/load-bots/scripts/load-bot'
BOTS = LOADER.parent.parent / 'bots'

class LauncherTest(unittest.TestCase):
    def test_native_role_argv(self):
        task = '实际测一下这个变化是否值得，不要实施。'
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            for name in ('claude', 'codex'):
                stub = bin_dir / name
                stub.write_text('#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n')
                stub.chmod(0o755)
            env = dict(os.environ, PATH=f'{tmp}:{os.environ["PATH"]}')
            for role in ('Research', 'Executor', 'EM', 'Perf-Demon', 'Lander'):
                for agent in ('claude', 'codex'):
                    with self.subTest(role=role, agent=agent):
                        result = subprocess.run([str(LOADER), role, f'--{agent}', task],
                                                env=env, check=True, capture_output=True, text=True)
                        args = json.loads(result.stdout)
                        soul = (BOTS / role.lower() / 'SOUL.md').read_text().rstrip('\n')
                        expected = soul if agent == 'claude' else f'developer_instructions={soul}'
                        self.assertIn(expected, args)
                        self.assertEqual(args[-1], task)
                        self.assertEqual(args.count(task), 1)
            result = subprocess.run([str(LOADER), 'no-such-role', '--codex', task],
                                    env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('no bot', result.stderr)

    def test_template_existing_methods(self):
        template = json.loads((BOTS / 'research/template.json').read_text())
        self.assertEqual(template['name'], 'Research')
        self.assertFalse(template['automations'])
        self.assertFalse(template['includePstack'])
        for name in template['skills']:
            self.assertTrue((ROOT / 'skills' / name / 'SKILL.md').is_file())

if __name__ == '__main__':
    unittest.main()
