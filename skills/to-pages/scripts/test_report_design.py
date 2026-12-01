"""Report assembly and actual browser regressions (Playwright/Chromium required)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS=Path(__file__).resolve().parent
ASSETS=SCRIPTS.parent/"assets/report"


class ReportTests(unittest.TestCase):
    def assemble(self, fragment, out):
        proc=subprocess.run([sys.executable,str(SCRIPTS/"render_report.py"),str(fragment),
                             "--title","Report & <example>","--out",str(out)],
                            capture_output=True,text=True,timeout=30)
        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)

    def check(self, report, out, expected=0):
        cmd=[sys.executable,str(SCRIPTS/"report_check.py"),str(report),"--out",str(out)]
        if os.environ.get("TO_PAGES_CHROMIUM"):
            cmd+=["--chromium",os.environ["TO_PAGES_CHROMIUM"]]
        proc=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
        self.assertEqual(proc.returncode,expected,proc.stdout+proc.stderr)
        result=json.loads((out/"render.json").read_text())
        self.assertEqual({(r["width"],r["theme"]) for r in result["runs"]},
                         {(w,t) for w in (320,390,768,1440) for t in ("light","dark")})
        return result

    def test_assembly_deterministic_and_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=ASSETS/"examples.html"
            first,second=root/"first.html",root/"second.html"
            self.assemble(fragment,first)
            self.assemble(fragment,second)
            self.assertEqual(first.read_bytes(),second.read_bytes())
            html=first.read_text()
            self.assertIn(fragment.read_text(),html)
            self.assertIn((ASSETS/"base.css").read_text(),html)
            self.assertIn("<title>Report &amp; &lt;example&gt;</title>",html)
            bad=root/"bad.html"
            bad.write_text("<html><body>already complete</body></html>")
            proc=subprocess.run([sys.executable,str(SCRIPTS/"render_report.py"),str(bad),
                                 "--title","Test","--out",str(root/"bad-out.html")],
                                capture_output=True,text=True)
            self.assertNotEqual(proc.returncode,0)

    def test_examples_in_all_viewports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            report=root/"report.html"
            self.assemble(ASSETS/"examples.html",report)
            result=self.check(report,root/"check")
            self.assertEqual(result["status"],"pass",result)
            for r in result["runs"]:
                self.assertEqual(len(r["report"]["tables"]),4)
                self.assertEqual(r["svg_count"],1)
                self.assertEqual(r["report"]["toc_count"],1)
                self.assertTrue((root/"check"/r["screenshot"]).is_file())
                self.assertTrue(all(t["min_font"]>=13 for t in r["report"]["tables"]))
                self.assertGreaterEqual(r["report"]["tables"][1]["max_lines"],3)
                self.assertFalse(r["report"]["tables"][1]["scroll"])
                if r["width"]<=390:
                    self.assertTrue(r["report"]["tables"][3]["scroll"])
            self.assertNotEqual(result["runs"][0]["report"]["theme_paint"],
                                result["runs"][1]["report"]["theme_paint"])

    def test_report_without_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=root/"fragment.html"
            fragment.write_text('<header><h1>Plain report</h1></header><p>Readable content.</p>',encoding="utf-8")
            report=root/"report.html"
            self.assemble(fragment,report)
            result=self.check(report,root/"check")
            self.assertEqual(result["status"],"pass")
            self.assertTrue(all(r["svg_count"]==0 for r in result["runs"]))

    def test_real_layout_and_navigation_defects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=root/"bad-fragment.html"
            fragment.write_text('''<nav class="report-toc"><ul><li><a href="#missing">Bad anchor</a></li></ul></nav>
<table class="report-table fixed"><thead><tr><th scope="col">Name</th><th scope="col">Value</th></tr></thead><tbody>
<tr><th scope="row" style="vertical-align:middle">Object</th><td style="font-size:8px">tiny<br>second<br>third</td></tr>
<tr><th scope="row">Long</th><td style="white-space:nowrap">ExtremelyLongUnbrokenIdentifierThatWillOverflowTheCellWithoutWrappingAtNarrowViewports</td></tr>
</tbody></table>''',encoding="utf-8")
            report=root/"report.html"
            self.assemble(fragment,report)
            result=self.check(report,root/"check",expected=1)
            codes={i["code"] for r in result["runs"] for i in r["issues"]}
            self.assertTrue({"toc-anchor","table-cell-align","table-small-text","table-text-overflow"}<=codes,codes)


if __name__=="__main__":
    unittest.main()
