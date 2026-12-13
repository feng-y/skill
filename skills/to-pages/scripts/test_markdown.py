"""Local render tests; no publishing/network required."""
from html.parser import HTMLParser
from pathlib import Path
import os
import sqlite3
from time import perf_counter
from unittest.mock import patch
import tempfile
import unittest
from render_markdown import render_document, safe_mathml
from render_chart import verify_charts
from render_report import assemble, ASSETS
import to_pages as pages


class CodeText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.active=False
        self.parts=[]
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        if tag=="code":
            self.active=True
    def handle_endtag(self,tag):
        if tag=="code":
            self.active=False
    def handle_data(self,data):
        if self.active:
            self.parts.append(data)


class MarkdownTests(unittest.TestCase):
    def test_example_is_deterministic_and_static(self):
        source=(ASSETS/"markdown-example.md").read_text(encoding="utf-8")
        html=render_document(source)
        self.assertEqual(html,render_document(source))
        for value in ['<h1 id="section-1">','<th scope="col">','table-wrap scroll',
                      'class="code-copy" hidden','<math','<mfrac','data-latex=','class="report-chart',
                      'data-theme="dark"','<span class="k">def</span>']:
            self.assertIn(value,html)
        self.assertEqual(verify_charts(html),(1,[]))
        self.assertNotIn("<script src=",html)
        self.assertIn("opaque  code <tag>\n  preserve indentation\n", "".join(CodeText(html).parts))

    def test_component_cache_parity_edits_and_corruption(self):
        source = (ASSETS/"markdown-example.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CACHE_HOME":tmp,"TO_PAGES_NO_CACHE":"0"}):
            with patch.dict(os.environ, {"TO_PAGES_NO_CACHE":"1"}):
                baseline = render_document(source)
            cold, warm, edited = {}, {}, {}
            self.assertEqual(render_document(source, cache_stats=cold), baseline)
            self.assertGreater(cold["misses"], 0)
            self.assertEqual(render_document(source, cache_stats=warm), baseline)
            self.assertEqual(warm["misses"], 0)
            self.assertGreater(warm["hits"], 0)
            changed = source + "\n\nAn unrelated paragraph.\n"
            cached = render_document(changed, cache_stats=edited)
            with patch.dict(os.environ, {"TO_PAGES_NO_CACHE":"1"}):
                self.assertEqual(cached, render_document(changed))
            self.assertEqual(edited["misses"], 0)
            db_path = Path(tmp)/"to-pages/render-components/components.sqlite3"
            with sqlite3.connect(db_path) as db:
                db.execute("UPDATE fragments SET body=?", (b"invalid cached output",))
            repair = {}
            self.assertEqual(render_document(source, cache_stats=repair), baseline)
            self.assertGreater(repair["misses"], 0)
            self.assertEqual(verify_charts(baseline), (1, []))

    def test_render_component_benchmark(self):
        # Actual mixed-report fixture plus a larger synthetic revision workload.
        # No fixed wall-clock threshold on shared CI runners.
        source = (ASSETS/"markdown-example.md").read_text(encoding="utf-8")
        for i in range(48):
            source += "\n\n~~~python\n" + ("def step_"+str(i)+"(value):\n    return value + "+str(i)+"\n")*32 + "~~~\n"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CACHE_HOME":tmp,"TO_PAGES_NO_CACHE":"0"}):
            with patch.dict(os.environ, {"TO_PAGES_NO_CACHE":"1"}):
                start = perf_counter()
                baseline = render_document(source)
                cold_ms = (perf_counter()-start)*1000
            render_document(source)
            stats = {}
            start = perf_counter()
            warm = render_document(source, cache_stats=stats)
            warm_ms = (perf_counter()-start)*1000
            self.assertEqual(baseline, warm)
            self.assertEqual(stats["misses"], 0)
            print("RICH_RENDER_BENCHMARK", {"uncached_ms":round(cold_ms,2),
                  "warm_ms":round(warm_ms,2),"speedup":round(cold_ms/max(warm_ms,0.001),2),
                  "source_bytes":len(source.encode()),"output_bytes":len(warm.encode()),**stats}, flush=True)

    def test_no_untrusted_html_or_remote_image(self):
        h=render_document('<script>alert(1)</script>\n\n[bad](javascript:alert(1))')
        self.assertNotIn("<script>",h)
        self.assertIn("&lt;script&gt;",h)
        self.assertNotIn('href="javascript:',h)
        for img in ["https://example.com/x.png","../x.png","/x.png","x.png?test=1","missing.png"]:
            with self.assertRaises(ValueError):
                render_document("![img]("+img+")",assets=["x.png"])
        self.assertIn('src="img.png"',render_document("![img](img.png)",assets=["img.png"]))
        with self.assertRaises(ValueError):
            safe_mathml('<math xmlns="http://www.w3.org/1998/Math/MathML"><mi href="https://example.com">x</mi></math>',"x")

    def test_publish_source_contract(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            md=root/"entry.md";md.write_text("# Title\n\nHello",encoding="utf-8")
            a=pages.source_files(md)
            self.assertEqual(set(a),{"index.html"})
            self.assertEqual(a,pages.source_files(md))
            self.assertIn(b"<h1",a["index.html"])
            html=root/"entry.html";html.write_bytes(b"<html>existing</html>")
            self.assertEqual(pages.source_files(html),{"index.html":b"<html>existing</html>"})
            md.unlink();html.unlink()
            (root/"index.md").write_text("# Photo\n\n![asset](a.png)",encoding="utf-8")
            (root/"a.png").write_bytes(b"test-image")
            out=pages.source_files(root)
            self.assertEqual(set(out),{"index.html","a.png"})
            self.assertIn(b'src="a.png"',out["index.html"])
            self.assertEqual(out["a.png"],b"test-image")
            self.assertNotIn("index.md",out)

    def test_publication_preflight_checks_raw_source_before_highlighting(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"report.md"
            path.write_text("~~~python\nendpoint = server."+"internal\n~~~",encoding="utf-8")
            with self.assertRaisesRegex(pages.PagesError,"internal hostname"):
                pages.source_files(path)
            path.write_text("~~~sql\nUPDATE warehouse.monthly_activity SET a = 1;\n~~~",encoding="utf-8")
            with self.assertRaisesRegex(pages.PagesError, "identifier in Markdown source"):
                pages.source_files(path)
            path.write_text("~~~python\na = 1\n~~~",encoding="utf-8")
            self.assertIn("index.html",pages.source_files(path))
        from publication_review import review_inputs
        review_inputs({"index.html":render_document((ASSETS/"markdown-example.md").read_text(encoding="utf-8")).encode()}, ())

    def test_real_existing_html_preserved(self):
        source=ASSETS.parents[3]/"evals/to-pages-svg/acceptance-report.html"
        self.assertEqual(pages.source_files(source)["index.html"],source.read_bytes())

    def test_fragment_preservation(self):
        fragment='<table><tbody><tr><th rowspan="2">Object</th><td>First</td></tr><tr><td>Second</td></tr></tbody></table>'
        self.assertIn(fragment,assemble(fragment,"Span table"))
        raw="~~~python\nx = 1  # comment\n  y = 2\n~~~\n"
        html=render_document(raw)
        self.assertEqual("".join(CodeText(html).parts),"x = 1  # comment\n  y = 2\n")


if __name__=="__main__":
    unittest.main()
