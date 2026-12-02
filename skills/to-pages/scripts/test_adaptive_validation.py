"""Focused tests for the default production acceptance scope and real launch avoidance."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

import check_dependencies
import render_report


def profile(html, suffix=".md", mode="auto", **options):
    parser=render_report.ReportFeatures()
    parser.feed(html)
    parser.close()
    args=argparse.Namespace(fragment=Path("source"+suffix),check_mode=mode,
                            chromium=options.get("chromium"),reuse_evidence=options.get("reuse_evidence",False))
    return render_report.validation_profile(args,parser)


class AdaptiveValidationTests(unittest.TestCase):
    def test_fixed_markdown_and_standard_chart_choose_static(self):
        self.assertEqual(profile("<p>Plain report</p>")[0],"static")
        self.assertEqual(profile('<figure class="report-chart"><svg class="data-chart"></svg>'
                                 '<table><tr>'+('<td>value</td>'*12)+'</tr></table></figure>')[0],"static")
        self.assertEqual(profile('<pre><code>&lt;svg&gt; &lt;img&gt;</code></pre>')[0],"static")

    def test_custom_or_complex_output_selects_focused(self):
        for markup,suffix,reason in [
            ("<p>Custom</p>",".html","custom_html"),
            ('<svg class="engineering"></svg>',".md","engineering_svg"),
            ('<img src="x.png">',".md","image"),
            ("<table><tr>"+("<td>1</td>"*6)+"</tr></table>",".md","wide_table"),
            ("<table>"+("<tr><td>1</td></tr>"*61)+"</table>",".md","large_table"),
            ("<table><tr><td>"+("x"*201)+"</td></tr></table>",".md","long_table_cell"),
            ('<table><tr><td colspan="2">X</td></tr></table>',".md","spanning_table"),
        ]:
            with self.subTest(reason=reason):
                selected,reasons=profile(markup,suffix)
                self.assertEqual(selected,"focused")
                self.assertIn(reason,reasons)
        self.assertEqual(profile("<p>Simple</p>",mode="full")[0],"full")
        self.assertEqual(profile("<p>Simple</p>",mode="focused")[0],"focused")
        self.assertEqual(profile("<p>Simple</p>",reuse_evidence=True)[0],"full")

    def test_installation_probe_does_not_start_browser(self):
        from playwright import sync_api
        with tempfile.TemporaryDirectory() as d:
            executable=Path(d)/"chromium"
            executable.touch()
            ctx=MagicMock()
            browser=ctx.__enter__.return_value.chromium
            browser.executable_path=str(executable)
            with patch.object(sync_api,"sync_playwright",return_value=ctx):
                result=check_dependencies.check(browser=True,launch=False)
                self.assertEqual(result["status"],"ready")
                self.assertEqual(result["browser_probe"],"installation_only")
                browser.launch.assert_not_called()
                result=check_dependencies.check(browser=True)
                browser.launch.assert_called_once()
                self.assertEqual(result["browser_probe"],"launch")

    def test_static_route_with_browser_missing_and_html_parity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=render_report.ASSETS/"markdown-example.md"
            out=root/"report.html"
            argv=["render_report.py",str(src),"--out",str(out),"--check-out",str(root/"checks")]
            output=io.StringIO()
            with patch.object(sys,"argv",argv), redirect_stdout(output), \
                 patch.dict(sys.modules,{"playwright":None,"playwright.sync_api":None}):
                status=render_report.main()
            receipt=json.loads(output.getvalue())
            self.assertEqual(status,0,receipt)
            self.assertEqual(receipt["verification_scope"],"static")
            self.assertEqual(receipt["browser_verification"],"not_required_by_policy")
            self.assertNotIn("browser_dependencies",receipt)
            self.assertNotIn("browser",receipt["checks"])
            self.assertEqual(receipt["checks"]["chart_integrity"]["exit_code"],0)
            self.assertFalse((root/"checks/browser").exists())
            from render_markdown import render_document
            self.assertEqual(out.read_text(encoding="utf-8"),render_document(src.read_text(encoding="utf-8")))

    def test_selected_browser_missing_is_unverified_not_static_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/"source.md"
            src.write_text("# Report\n\nPlain body.\n")
            output=io.StringIO()
            argv=["render_report.py",str(src),"--out",str(root/"out.html"),
                  "--check-out",str(root/"checks"),"--check-mode","focused"]
            with patch.object(sys,"argv",argv), redirect_stdout(output), \
                 patch.dict(sys.modules,{"playwright":None,"playwright.sync_api":None}):
                status=render_report.main()
            receipt=json.loads(output.getvalue())
            self.assertEqual(status,2,receipt)
            self.assertEqual(receipt["verification_scope"],"focused")
            self.assertEqual(receipt["browser_verification"],"dependencies_missing")
            self.assertTrue(receipt["browser_dependencies"]["requires_user_approval"])
            self.assertTrue((root/"out.html").is_file())


if __name__=="__main__":
    unittest.main()
