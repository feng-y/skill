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

    def test_local_stylesheet_with_remote_font_rejected(self):
        source = self.example("architecture").read_text(encoding="utf-8")
        p = self.work / "external-css.html"
        p.write_text(source.replace("</head>", '<link rel="stylesheet" href="remote-font.css"></head>'), encoding="utf-8")
        (self.work / "remote-font.css").write_text('@import url("https://fonts.googleapis.com/css2?family=Geist");', encoding="utf-8")
        self.assertIn("inline CSS in <style>", self.run_tool("self_check.py", "--offline", p, expected=1))

    def test_svg_animation_and_motion_markup_rejected(self):
        source = self.example("architecture").read_text(encoding="utf-8")
        fragments = [
            '<circle cx="900" cy="400" r="5"><animate attributeName="cx" values="900;910;900" dur="1s" repeatCount="indefinite"/></circle>',
            '<circle cx="900" cy="400" r="5"><animateMotion path="M0 0 L10 0" dur="1s" repeatCount="indefinite"/></circle>',
            '<circle cx="900" cy="400" r="5"><animateTransform attributeName="transform" type="translate" from="0 0" to="10 0" dur="1s"/></circle>',
            '<circle cx="900" cy="400" r="5"><set attributeName="fill" to="red" begin="1s"/></circle>',
            '<circle data-motion-item="1" cx="900" cy="400" r="5"/>',
            '<circle data-motion-action="play" cx="900" cy="400" r="5"/>',
            '<circle data-motion-custom="1" cx="900" cy="400" r="5"/>',
        ]
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                p = self.work / "motion.html"
                p.write_text(source.replace("</svg>", fragment + "</svg>"), encoding="utf-8")
                self.assertIn("static diagrams", self.run_tool("self_check.py", p, expected=1))

    def test_css_motion_rejected(self):
        source = self.example("architecture").read_text(encoding="utf-8")
        styles = [
            '@keyframes pulse { from { opacity: 0; } to { opacity: 1; } } circle { animation: pulse 1s infinite alternate; }',
            'circle { animation-name: pulse; animation-duration: 1s; }',
            'circle { -webkit-animation: pulse 1s infinite; }',
            'circle { transition: opacity 1s; } circle:hover { opacity: 0; }',
            'circle { transition-property: opacity; transition-duration: 1s; }',
            r'circle { \61nimation: pulse 1s infinite; }',
        ]
        for style in styles:
            with self.subTest(style=style):
                p = self.work / "css-motion.html"
                p.write_text(source.replace("</head>", "<style>" + style + "</style></head>"), encoding="utf-8")
                self.assertIn("CSS animation", self.run_tool("self_check.py", p, expected=1))
        p = self.work / "inline-motion.html"
        p.write_text(source.replace("</svg>", '<circle style="transition: opacity 1s" cx="900" cy="400" r="5"/></svg>'), encoding="utf-8")
        self.assertIn("CSS animation", self.run_tool("self_check.py", p, expected=1))

    def test_inert_motion_text_allowed(self):
        source = self.example("architecture").read_text(encoding="utf-8")
        extra = '<style>/* @keyframes pulse {} animation: pulse 1s */ .caption::after { content: "animation: pulse; transition: opacity"; }</style><!-- <animate/> <g data-motion-item> -->'
        p = self.work / "inert-motion.html"
        p.write_text(source.replace("</head>", extra + "</head>"), encoding="utf-8")
        self.run_tool("self_check.py", p)

    def test_geometry_clipped_label(self):
        p = self.work / "clipped.html"
        p.write_text('<svg><rect x="40" y="40" width="60" height="12" fill="#fff"/><rect x="80" y="30" width="120" height="60" fill="#fff" stroke="#000"/></svg>', encoding="utf-8")
        self.assertIn("clipped", self.run_tool("verify_geometry.py", p, expected=1))

    def test_geometry_independent_figures(self):
        # Each figure is valid; their local coordinates may overlap.
        first = '<svg><path d="M10 20 H110" marker-end="url(#a)"/></svg>'
        second = '<svg><path d="M10 20 H110" marker-end="url(#b)"/></svg>'
        p = self.work / "independent.html"
        p.write_text(first + "\n" + second, encoding="utf-8")
        self.run_tool("verify_geometry.py", p)
        # An actual duplicate path within a single figure still fails.
        p.write_text(first.replace("</svg>", '<path d="M10 20 H110" marker-end="url(#a)"/></svg>') + "\n" + second, encoding="utf-8")
        self.run_tool("verify_geometry.py", p, expected=1)

    def test_mermaid_extraction(self):
        p = self.work / "chart.mmd"
        p.write_text("flowchart LR\n  A[Submit] -->|accepted| B[Run]\n", encoding="utf-8")
        output = json.loads(self.run_tool("mermaid_extract.py", p, "--json"))
        serialized = json.dumps(output)
        for value in ("Submit", "Run", "accepted"):
            self.assertIn(value, serialized)

if __name__ == "__main__":
    unittest.main()
