"""Deterministic launcher contract tests; fake executable records argv only.
No native agent, hook, wake, skill discovery, or delegation proof."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]

class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bin = self.root/'bin'
        self.bin.mkdir()
        for name in ('claude', 'codex'):
            p = self.bin/name
            p.write_text('#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:],ensure_ascii=False))\n')
            p.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin)+os.pathsep+os.environ['PATH'])
        self.loader = ROOT/'skills/load-bots/scripts/load-bot'
        self.task = '继续原始工作；只在已授权范围内收尾'

    def invoke(self, name, host, loader=None):
        p = subprocess.run([str(loader or self.loader), name, host, self.task],
                           cwd=self.root, env=self.env, check=True,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return json.loads(p.stdout), p.stderr

    def test_em_composition_claude(self):
        argv, _ = self.invoke('EM','--claude')
        self.assertEqual(argv[0], '--append-system-prompt')
        self.assertIn('# EM', argv[1])
        self.assertIn('# Autonomous Run', argv[1])
        self.assertEqual(argv[-1], self.task)
        self.assertNotIn('--dangerously-skip-permissions', argv)

    def test_em_composition_codex(self):
        argv, _ = self.invoke('em','--codex')
        self.assertEqual(argv[:3], ['exec','--skip-git-repo-check','-c'])
        self.assertTrue(argv[3].startswith('developer_instructions='))
        self.assertIn('# EM', argv[3])
        self.assertIn('# Autonomous Run', argv[3])
        self.assertEqual(argv[-1], self.task)

    def test_executor_does_not_load_continuation(self):
        argv, _ = self.invoke('Executor','--claude')
        self.assertIn('# Executor', argv[1])
        self.assertNotIn('# Autonomous Run', argv[1])

    def test_missing_sibling_is_explicit(self):
        dest = self.root/'load-bots'
        shutil.copytree(ROOT/'skills/load-bots', dest)
        argv, err = self.invoke('EM','--claude', dest/'scripts/load-bot')
        self.assertIn('# EM', argv[1])
        self.assertNotIn('# Autonomous Run', argv[1])
        self.assertIn('not installed', err)

if __name__ == '__main__':
    unittest.main()
