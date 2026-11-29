"""Smoke-test the bundled editorial subset using only an isolated skill copy.

Run: python3 scripts/test_editorial.py -v
"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SKILL = Path(__file__).resolve().parent.parent
REL = Path("assets/diagrams/editorial")
TYPES = ["architecture","architecture-delta","layers","sequence","swimlane","data-flow","event-modeling","state","dependency","deployment","requirement-traceability","timeline"]

class EditorialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.work = Path(cls.temp.name)
        cls.root = cls.work / "to-pages" / REL
        shutil.copytree(SKILL / REL, cls.root)
        cls.home = cls.work / "home"
        cls.home.mkdir()
        cls.env = {**os.environ, "HOME": str(cls.home), "XDG_CACHE_HOME": str(cls.home / "cache"), "PYTHONPATH": "", "PYTHONNOUSERSITE": "1"}
        cls.env.pop("TO_PAGES_STATECHART_DIR", None)

    def run_tool(self, tool, *args, expected=0):
        proc = subprocess.run([sys.executable, "-I", str(self.root / "scripts" / tool), *map(str, args)], cwd=self.work, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        return proc.stdout

    def example(self, name):
        return self.root / "assets" / ("example-" + name + ".html")

    def test_examples_and_exports(self):
        for name in TYPES:
            with self.subTest(name=name):
                path = self.example(name)
                self.assertTrue((self.root / "references" / ("type-" + name + ".md")).is_file())
                self.run_tool("self_check.py", "--offline", path)
                self.run_tool("verify_geometry.py", path)
                svg = self.work / (name + ".svg")
                self.run_tool("export_svg.py", path, svg, "--system-fonts")
                self.assertEqual(ET.parse(svg).getroot().tag, "{http://www.w3.org/2000/svg}svg")
                self.assertNotIn("fonts.googleapis.com", svg.read_text(encoding="utf-8"))
                self.assertNotIn("fonts.gstatic.com", svg.read_text(encoding="utf-8"))

    def test_remote_font_and_script_rejected(self):
        source = self.example("architecture").read_text(encoding="utf-8")
        for extra in ['<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist">', '<script>alert(1)</script>']:
            with self.subTest(extra=extra):
                p = self.work / "unsafe.html"
                p.write_text(source.replace("</head>", extra + "</head>"), encoding="utf-8")
                self.run_tool("self_check.py", p, expected=1)

    def test_geometry_clipped_label(self):
        p = self.work / "clipped.html"
        p.write_text('<svg><rect x="40" y="40" width="60" height="12" fill="#fff"/><rect x="80" y="30" width="120" height="60" fill="#fff" stroke="#000"/></svg>', encoding="utf-8")
        self.assertIn("clipped", self.run_tool("verify_geometry.py", p, expected=1))

    def test_mermaid_extraction(self):
        p = self.work / "chart.mmd"
        p.write_text("flowchart LR\n  A[Submit] -->|accepted| B[Run]\n", encoding="utf-8")
        output = json.loads(self.run_tool("mermaid_extract.py", p, "--json"))
        serialized = json.dumps(output)
        for value in ("Submit", "Run", "accepted"):
            self.assertIn(value, serialized)

if __name__ == "__main__":
    unittest.main()
