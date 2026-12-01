"""Browser acceptance for the canonical SVG examples and material failure modes.

Run: python3 scripts/test_render_check.py -v (requires Playwright/Chromium).
Set TO_PAGES_CHROMIUM to a locally installed Chromium executable if needed.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

EDITORIAL = Path(__file__).resolve().parent.parent / "assets/diagrams/editorial"
EXAMPLES = ["template", "example-architecture", "example-data-flow", "example-sequence", "example-state"]


class RenderTests(unittest.TestCase):
    def run_check(self, source, out, expected=0):
        command = [sys.executable, str(EDITORIAL / "scripts/render_check.py"), str(source), "--out", str(out)]
        if os.environ.get("TO_PAGES_CHROMIUM"):
            command += ["--chromium", os.environ["TO_PAGES_CHROMIUM"]]
        proc = subprocess.run(command, capture_output=True, text=True, timeout=90)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        result = json.loads((out / "render.json").read_text(encoding="utf-8"))
        self.assertEqual({(r["width"], r["theme"]) for r in result["runs"]}, {(1440,"light"),(1440,"dark"),(390,"light"),(390,"dark")})
        for r in result["runs"]:
            self.assertTrue((out / r["screenshot"]).is_file())
        return result

    def combined(self):
        first = (EDITORIAL / "assets/example-architecture.html").read_text(encoding="utf-8")
        second = (EDITORIAL / "assets/example-sequence.html").read_text(encoding="utf-8")
        svg = re.search(r"<svg\b.*?</svg>", second, re.S).group()
        return first.replace("</main>", svg + "\n</main>")

    def test_canonical_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in EXAMPLES:
                with self.subTest(name=name):
                    result = self.run_check(EDITORIAL / "assets" / (name + ".html"), Path(tmp) / name)
                    self.assertEqual(result["status"], "pass", result)
                    self.assertTrue(all(len(run["diagrams"]) == 1 for run in result["runs"]))

    def test_all_diagrams_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "combined.html"
            source.write_text(self.combined(), encoding="utf-8")
            result = self.run_check(source, root / "out")
            self.assertEqual(result["status"], "pass", result)
            self.assertTrue(all(len(run["diagrams"]) == 2 for run in result["runs"]))

    def test_material_defects_in_second_diagram(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "bad.html"
            bad = self.combined().replace('id="seq-arrow"', 'id="arch-arrow"')
            bad = bad.replace('font-size="14" text-anchor="middle">提交请求', 'font-size="4" text-anchor="middle">提交请求')
            bad = bad.replace('</svg>\n</main>', '''<g data-role="node"><rect x="15" y="12" width="90" height="35" fill="none" stroke="currentColor"/></g>
<text x="170" y="135" text-anchor="middle" font-size="14" fill="#fff">重叠文字</text>
<text x="335" y="260" font-size="14" fill="currentColor">越界文字</text>
<rect x="335" y="10" width="25" height="20" fill="currentColor"/>
</svg>\n</main>''')
            source.write_text(bad, encoding="utf-8")
            result = self.run_check(source, root / "out", expected=1)
            codes = {i["code"] for r in result["runs"] for i in r["issues"] if i["severity"] == "error"}
            self.assertTrue({"duplicate-id", "marker-reference", "small-text", "low-contrast", "text-overlap", "text-clipped", "shape-clipped", "node-overlap"} <= codes, codes)

    def test_export_preserves_theme_paint(self):
        # Compare actual computed paint, not only XML well-formedness.
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            source = EDITORIAL / "assets/example-architecture.html"
            exported = Path(tmp) / "architecture.svg"
            proc = subprocess.run(
                [sys.executable, str(EDITORIAL / "scripts/export_svg.py"), str(source),
                 str(exported), "--system-fonts"], capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            launch = {}
            if os.environ.get("TO_PAGES_CHROMIUM"):
                launch["executable_path"] = os.environ["TO_PAGES_CHROMIUM"]
            paint = """() => Array.from(document.querySelectorAll('svg text, svg rect, svg marker path, svg > path'),
                          el => [el.localName, getComputedStyle(el).fill, getComputedStyle(el).stroke,
                                 getComputedStyle(el).fillOpacity])"""
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(**launch)
                try:
                    paints = {}
                    for theme in ("light", "dark"):
                        context = browser.new_context(color_scheme=theme, java_script_enabled=False)
                        try:
                            page = context.new_page()
                            page.goto(source.as_uri(), wait_until="load")
                            original = page.evaluate(paint)
                            self.assertTrue(original)
                            page.goto(exported.as_uri(), wait_until="load")
                            standalone = page.evaluate(paint)
                            self.assertEqual(standalone, original, theme)
                            paints[theme] = standalone
                        finally:
                            context.close()
                    self.assertNotEqual(paints["light"], paints["dark"])
                finally:
                    browser.close()

    def test_css_geometry_only_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "css-only.html"
            source.write_text(self.combined().replace(
                'marker-end="url(#seq-arrow)"', 'style="marker-end:url(#seq-arrow)"'),
                encoding="utf-8")
            result = self.run_check(source, root / "out", expected=3)
            self.assertEqual(result["status"], "review")
            self.assertTrue(any(i["code"] == "geometry-css-marker"
                                for run in result["runs"] for i in run["issues"]))

    def test_css_overrides_native_geometry_require_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "overrides.html"
            html = self.combined().replace(
                'fill-opacity="0.08" stroke="var(--muted)" stroke-width="1.3"',
                'fill-opacity="0.08" stroke="none" stroke-width="0" style="stroke:var(--muted);stroke-width:1.3"',
                1,
            )
            # Override attributes, rather than merely adding CSS-only geometry.
            html = html.replace('<rect x="8" y="8" width="118"',
                                '<rect style="x:9px" x="8" y="8" width="118"', 1)
            html = html.replace('id="seq-service"', 'style="transform:translateX(-1px)" id="seq-service"', 1)
            html = html.replace('d="M67 96 H273"', 'd="M67 96 H273" style=\'d:path("M67 96 H272")\'', 1)
            # Exact fragment matching: #seq-arrow-other must not match #seq-arrow.
            html = html.replace('stroke-dasharray="5 4" marker-end="url(#seq-arrow)"',
                                'stroke-dasharray="5 4" marker-end="url(#seq-arrow-other)" style="marker-end:url(#seq-arrow)"', 1)
            source.write_text(html, encoding="utf-8")
            result = self.run_check(source, root / "out", expected=3)
            codes = {i["code"] for run in result["runs"] for i in run["issues"]}
            self.assertTrue({"geometry-css-stroke", "geometry-css-position",
                             "geometry-transform", "geometry-css-path", "geometry-css-marker"} <= codes, codes)

    def test_css_geometry_and_hidden_text_are_not_clean_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "css.html"
            html = self.combined().replace(
                'marker-end="url(#seq-arrow)"',
                'style="marker-end:url(#seq-arrow)"',
            ).replace('<g id="seq-client"', '<g opacity="0" id="seq-client"')
            source.write_text(html, encoding="utf-8")
            result = self.run_check(source, root / "out", expected=1)
            codes = {i["code"] for run in result["runs"] for i in run["issues"]}
            self.assertIn("geometry-css-marker", codes)
            self.assertIn("invisible-text", codes)

    def test_blocked_external_resources_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "external.html"
            html = self.combined().replace("</main>", '<img src="https://example.invalid/asset.png"></main>')
            source.write_text(html, encoding="utf-8")
            result = self.run_check(source, root / "out", expected=2)
            self.assertEqual(result["status"], "unverified")
            self.assertTrue(any(i["code"] == "blocked-resources" for run in result["runs"] for i in run["issues"]))

    def test_page_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "wide.html"
            source.write_text(self.combined().replace("svg.engineering {", "svg.engineering { min-width:1000px;"), encoding="utf-8")
            result = self.run_check(source, root / "out", expected=1)
            self.assertTrue(any(i["code"] == "page-overflow" for r in result["runs"] if r["width"] == 390 for i in r["issues"]))


if __name__ == "__main__":
    unittest.main()
