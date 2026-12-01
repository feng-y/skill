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
                         {(w,t) for w in (320,390,402,768,1440) for t in ("light","dark")})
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

    def test_report_copy_helper_does_not_relax_static_diagrams(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            report=root/"report.html"
            self.assemble(ASSETS/"examples.html",report)
            source=report.read_text(encoding="utf-8")
            helper=(ASSETS/"copy-code.js").read_text(encoding="utf-8")
            script='<script data-to-pages-report-script="copy-code-v1">'+helper+"</script>"
            self.assertEqual(source.count(script),1)
            checker=ASSETS.parent/"diagrams/editorial/scripts/self_check.py"
            def verify(text, report_mode, expected):
                report.write_text(text,encoding="utf-8")
                args=[sys.executable,str(checker),"--offline"]
                if report_mode:
                    args.append("--report")
                proc=subprocess.run(args+[str(report)],capture_output=True,text=True,timeout=30)
                self.assertEqual(proc.returncode,expected,proc.stdout+proc.stderr)
                if expected:
                    self.assertIn("static",proc.stdout)
            verify(source,True,0)
            verify(source,False,1)
            verify(source.replace(script,""),False,0)
            for invalid in [
                source.replace(script,script.replace("已复制","altered")),
                source.replace(script,script+script),
                source.replace(script,script.replace("<script ","<script src=\"helper.js\" ")),
                source.replace(script,script.replace('data-to-pages-report-script="copy-code-v1"','data-to-pages-report-script="copy-code-v1" data-to-pages-report-script="copy-code-v1"')),
                source.replace(script,"<script>alert(1)</script>"),
                source.replace(script,"").replace("</svg>",script+"</svg>",1),
                source.replace(script,"").replace("</main>",script+"</main>",1),
                source.replace("</svg>",'<circle data-motion-item="1" cx="1" cy="1" r="1"/></svg>',1),
            ]:
                with self.subTest(case=invalid[-140:]):
                    verify(invalid,True,1)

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
                self.assertEqual(len(r["report"]["tasks"]),1)
                self.assertEqual(r["report"]["tasks"][0]["items"],2)
                self.assertEqual(r["report"]["tasks"][0]["fields"],6)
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


    def test_hidden_clipped_and_low_contrast_cells(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=root/"fragment.html"
            fragment.write_text('''<table class="report-table"><thead><tr><th scope="col">Item</th><th scope="col">Value</th></tr></thead><tbody>
<tr><th scope="row">Visible item</th><td class="mobile-hide">Retain this value on mobile</td></tr>
<tr><th scope="row">Transparent</th><td><span style="color:transparent">hidden fill</span></td></tr>
<tr><th scope="row">Invisible</th><td><span style="opacity:0">hidden opacity</span></td></tr>
<tr><th scope="row">Nested hidden</th><td>Visible <span style="display:none">hidden detail</span></td></tr>
<tr><th scope="row">Contrast</th><td style="color:var(--ground)">same color as page</td></tr>
<tr><th scope="row">Clipped</th><td><div style="height:12px;overflow:hidden">first<br>second<br>third</div></td></tr>
<tr class="mobile-hide"><th scope="row">Hidden row</th><td>important state</td></tr>
</tbody></table><details><summary>Optional evidence</summary><table><tbody><tr><td>Intentional collapsed appendix</td></tr></tbody></table></details>''',encoding="utf-8")
            report=root/"report.html"
            self.assemble(fragment,report)
            # Simulate a responsive override without changing the canonical CSS.
            report.write_text(report.read_text().replace("</head>",
                "<style>@media(max-width:640px){.mobile-hide{display:none}}</style></head>"),encoding="utf-8")
            result=self.check(report,root/"check",expected=1)
            for run in result["runs"]:
                codes={i["code"] for i in run["issues"]}
                self.assertTrue({"table-hidden-text","table-low-contrast","table-text-clipped"}<=codes,codes)
                self.assertEqual("table-hidden-cell" in codes,run["width"]<=640)
                self.assertNotIn("hidden-table",codes)
                self.assertEqual(run["report"]["deferred_tables"],1)
                for row in (3,4,5):
                    self.assertTrue(any(i["code"]=="table-hidden-text" and i["where"].endswith(f"row[{row}]/cell[2]")
                                        for i in run["issues"]))
                self.assertTrue(any(i["code"]=="table-low-contrast" and i["where"].endswith("row[6]/cell[2]")
                                    for i in run["issues"]))
                self.assertTrue(any(i["code"]=="table-hidden-text" and "transparent" in i["detail"]
                                    for i in run["issues"]))

    def test_editorial_style_overrides_require_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=root/"fragment.html"
            fragment.write_text('''<table class="report-table" style="background:var(--surface);border:1px solid var(--line);border-radius:8px;border-collapse:separate;line-height:1.9"><thead><tr><th scope="col">Item</th><th scope="col">Value</th></tr></thead>
<tbody><tr><th scope="row" style="padding-block:18px">One</th><td style="padding-block:18px">Two</td></tr></tbody></table>''',encoding="utf-8")
            report=root/"report.html"
            self.assemble(fragment,report)
            result=self.check(report,root/"check",expected=3)
            self.assertEqual(result["status"],"review")
            for run in result["runs"]:
                codes={i["code"] for i in run["issues"]}
                self.assertTrue({"table-style-chrome","table-style-density"}<=codes,codes)
                self.assertFalse(any(i["severity"]=="error" for i in run["issues"]))

    def test_task_fields_visibility_and_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fragment=root/"fragment.html"
            fragment.write_text('''<div class="task-list">
<div><h3>Hidden field</h3><dl><dt>状态</dt><dd style="display:none">待验证</dd></dl></div>
<div><h3>Missing field</h3><dl><dt>验收</dt></dl></div>
<div><h3>Misaligned field</h3><dl style="grid-template-columns:1fr"><dt>实施</dt><dd>执行内容</dd></dl></div>
<div><h3>Unreadable field</h3><dl><dt>结果</dt><dd style="color:var(--ground)">不可读</dd></dl></div>
</div>''',encoding="utf-8")
            report=root/"report.html"
            self.assemble(fragment,report)
            result=self.check(report,root/"check",expected=1)
            for run in result["runs"]:
                codes={i["code"] for i in run["issues"]}
                self.assertTrue({"task-hidden","task-fields","task-field-alignment","task-low-contrast"}<=codes,codes)

    def test_explicit_theme_overrides_system(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            report=root/"report.html"
            self.assemble(ASSETS/"examples.html",report)
            launch={}
            if os.environ.get("TO_PAGES_CHROMIUM"):
                launch["executable_path"]=os.environ["TO_PAGES_CHROMIUM"]
            paint="""() => {
                const style = e => getComputedStyle(e);
                return [style(document.documentElement).colorScheme, style(document.body).backgroundColor,
                  style(document.querySelector('main')).color, style(document.querySelector('table td')).color,
                  style(document.querySelector('table code')).backgroundColor,
                  style(document.querySelector('svg.engineering')).getPropertyValue('--accent').trim()];
            }"""
            with sync_playwright() as p:
                browser=p.chromium.launch(**launch)
                try:
                    page=browser.new_page(viewport={"width":390,"height":900},java_script_enabled=False)
                    page.set_content(report.read_text(encoding="utf-8"))
                    paints={}
                    for system in ("light","dark"):
                        page.emulate_media(color_scheme=system)
                        for explicit in (None,"light","dark"):
                            page.evaluate("""v=>v===null
                              ?document.documentElement.removeAttribute('data-theme')
                              :document.documentElement.setAttribute('data-theme',v)""",explicit)
                            paints[system,explicit]=page.evaluate(paint)
                    self.assertNotEqual(paints["light",None],paints["dark",None])
                    for system in ("light","dark"):
                        for explicit in ("light","dark"):
                            self.assertEqual(paints[system,explicit],paints[explicit,None])
                finally:
                    browser.close()


if __name__=="__main__":
    unittest.main()
