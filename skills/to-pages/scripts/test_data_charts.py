"""Numeric geometry, artifact integrity and browser acceptance for data charts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from render_chart import render, render_many, verify_charts
from render_report import assemble

ROOT=Path(__file__).resolve().parent.parent
ASSETS=ROOT/"assets/report"
NS={"s":"http://www.w3.org/2000/svg"}
COMMON={"id":"test","title":"Test","unit":"ms","source":"Synthetic fixture"}


def spec(kind,**kw):
    return {**COMMON,"type":kind,**kw}


def series(name,values):
    return {"name":name,"values":values}


def svg(s):
    return ET.fromstring(render(s)).find("s:svg",NS)


def find_mark(plot,series_id,index):
    return next(x for x in plot.iter() if x.get("data-series")==series_id
                and x.get("data-index")==str(index))


def report_gallery():
    charts=render_many(json.loads((ASSETS/"chart-examples.json").read_text(encoding="utf-8")))
    body=(ASSETS/"composition-examples.html").read_text(encoding="utf-8")
    assert body.count("<!-- chart-gallery -->")==1
    # Each figure remains byte-identical to renderer output.
    return assemble(body.replace("<!-- chart-gallery -->",
                                  '<div class="report-grid">\n'+charts+'</div>'),
                    "数据表达与组合布局")


class DataCharts(unittest.TestCase):
    def test_grouped_bar_signed_and_missing(self):
        plot=svg(spec("bar",categories=["A","B","C"],
                      series=[series("one",[0,-4,None]),series("two",[8,4,2])]))
        a=find_mark(plot,"A",1)
        b=find_mark(plot,"B",0)
        self.assertAlmostEqual(float(a.get("x")),30)
        self.assertAlmostEqual(float(a.get("width")),80)
        self.assertAlmostEqual(float(b.get("x")),110)
        self.assertAlmostEqual(float(b.get("width")),160)
        self.assertEqual(find_mark(plot,"A",0).get("width"),"1")
        self.assertFalse(any(x.get("data-series")=="A" and x.get("data-index")=="2" for x in plot.iter()))

    def test_signed_stack_accumulates_separately(self):
        plot=svg(spec("stacked-bar",categories=["A","B","C"],
                     series=[series("a",[3,-2,None]),series("b",[4,-3,4]),series("c",[-1,2,2])]))
        # Range [-5, 7], scale 20 px per unit, zero at 130.
        self.assertAlmostEqual(float(find_mark(plot,"A",0).get("x")),130)
        self.assertAlmostEqual(float(find_mark(plot,"B",0).get("x")),190)
        self.assertAlmostEqual(float(find_mark(plot,"C",0).get("x")),110)
        self.assertAlmostEqual(float(find_mark(plot,"A",1).get("x")),90)
        self.assertAlmostEqual(float(find_mark(plot,"B",1).get("x")),30)
        self.assertFalse(any(x.get("data-index")=="2" for x in plot.iter()))

    def test_line_uses_actual_x_and_breaks_missing(self):
        plot=svg(spec("line",x=[0,1,4,10],x_label="minutes",
                      series=[series("a",[1,None,4,5])]))
        marks=[find_mark(plot,"A",i) for i in (0,2,3)]
        xs=[float(m.get("cx")) for m in marks]
        self.assertAlmostEqual((xs[1]-xs[0])/(xs[2]-xs[1]),4/6)
        path=plot.find("s:path",NS)
        self.assertEqual(path.get("d").count("M"),2)
        self.assertEqual(path.get("d").count("L"),1)

    def test_scatter_repeated_x_and_constant_compact_trend(self):
        plot=svg(spec("scatter",x=[0,0,2],x_label="x",series=[series("a",[1,2,3])]))
        self.assertEqual(find_mark(plot,"A",0).get("cx"),find_mark(plot,"A",1).get("cx"))
        self.assertIsNone(plot.find("s:path",NS))
        spark=svg(spec("sparkline",x=[0,1,4],x_label="x",series=[series("a",[7,7,7])]))
        self.assertLess(float(spark.get("viewBox").split()[-1]),100)
        ys=[find_mark(spark,"A",i).get("cy") for i in range(3)]
        self.assertEqual(len(set(ys)),1)

    def test_histogram_edges_and_density(self):
        plot=svg(spec("histogram",edges=[0,1,3,4],samples=[0,.5,1,2,3,4]))
        bins=[x for x in plot.iter() if x.get("data-count") is not None]
        self.assertEqual([int(b.get("data-count")) for b in bins],[2,2,2])
        widths=[float(b.get("width")) for b in bins]
        heights=[float(b.get("height")) for b in bins]
        self.assertAlmostEqual(widths[1],2*widths[0])
        self.assertAlmostEqual(heights[1],heights[0]/2)
        self.assertAlmostEqual(widths[0]*heights[0],widths[1]*heights[1])

    def test_heatmap_null_zero_and_shared_scale(self):
        plot=svg(spec("heatmap",rows=["a","b"],columns=["x","y"],values=[[0,None],[5,10]]))
        cells=[x for x in plot.iter() if x.get("data-row") is not None]
        self.assertEqual([c.get("data-value") for c in cells],["0","—","5","10"])
        self.assertEqual(cells[1].get("fill"),"none")
        self.assertEqual(cells[1].get("stroke-dasharray"),"2 2")
        self.assertLess(float(cells[0].get("fill-opacity")),float(cells[2].get("fill-opacity")))
        self.assertLess(float(cells[2].get("fill-opacity")),float(cells[3].get("fill-opacity")))

    def test_invalid_data_fails_closed(self):
        cases=[
            spec("line",x=[0,0],x_label="x",series=[series("a",[1,2])]),
            spec("bar",categories=["a"],series=[series("a",[True])]),
            spec("bar",categories=["a"],series=[series("a",[float("nan")])]),
            spec("bar",categories=["a"],series=[series("a",[None])]),
            spec("bar",categories=["a","a"],series=[series("a",[1,2])]),
            spec("histogram",edges=[0,0,1],samples=[0]),
            spec("histogram",edges=[0,1],samples=[2]),
            spec("heatmap",rows=["a"],columns=["b"],values=[[1,2]]),
            spec("stacked-bar",categories=["a"],series=[series("a",[1]),series("b",[None])]),
            spec("sparkline",x=[0,1],x_label="x",series=[series("a",[1,2]),series("b",[2,3])]),
        ]
        for s in cases:
            with self.subTest(kind=s["type"]),self.assertRaises(ValueError):
                render(s)

    def test_integrity_determinism_escaping_and_ids(self):
        s=spec("bar",categories=['<tag> & "quoted"'],series=[series("name",[12.3456789])])
        raw=render(s)
        self.assertEqual(raw,render(dict(reversed(list(s.items())))))
        self.assertIn("12.3456789",raw)
        self.assertIn("&lt;tag&gt;",raw)
        self.assertEqual(verify_charts(raw),(1,[]))
        self.assertTrue(verify_charts(raw.replace('data-value="12.3456789"','data-value="0"'))[1])
        self.assertTrue(verify_charts(raw.replace(">12.3456789</td>",">0</td>"))[1])
        self.assertTrue(verify_charts(raw+raw)[1])
        self.assertTrue(verify_charts('<svg class="data-chart"></svg>')[1])
        with self.assertRaises(ValueError):
            render_many([s,s])


class BrowserGallery(unittest.TestCase):
    def check(self,html,out,expected=0):
        out.mkdir(parents=True,exist_ok=True)
        report=out/"report.html"
        report.write_text(html,encoding="utf-8")
        cmd=[sys.executable,str(ROOT/"scripts/report_check.py"),str(report),"--out",str(out)]
        if os.environ.get("TO_PAGES_CHROMIUM"):
            cmd+=["--chromium",os.environ["TO_PAGES_CHROMIUM"]]
        p=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
        self.assertEqual(p.returncode,expected,p.stdout+p.stderr)
        return json.loads((out/"render.json").read_text(encoding="utf-8"))

    def test_gallery_all_viewports(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=self.check(report_gallery(),Path(tmp))
            self.assertEqual({(run["width"], run["theme"]) for run in r["runs"]},
                             {(w,t) for w in (320,390,402,768,1440) for t in ("light","dark")})
            self.assertEqual(len(r["runs"]),10)
            for run in r["runs"]:
                self.assertEqual(len(run["report"]["charts"]),7)
                self.assertEqual(run["svg_count"],7)
                self.assertEqual(run["report"]["deferred_tables"],7)
                self.assertEqual(len(run["report"]["progress"]),2)
                self.assertEqual(len(run["report"]["compositions"]),3)

    def test_bad_integrity_and_hidden_marks_and_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            html=report_gallery().replace('data-value="12.5"','data-value="0"',1)
            html=html.replace('value="8" max="10"','value="11" max="10"',1)
            html=html.replace("</head>",'<style>.data-chart [data-series]{opacity:0}</style></head>')
            r=self.check(html,Path(tmp),expected=1)
            self.assertTrue(any(i["code"]=="chart-data-integrity" for i in r["source_issues"]))
            self.assertTrue(all({"chart-mark-hidden","progress-range"}<=
                                {i["code"] for i in run["issues"]} for run in r["runs"]))


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--gallery":
        Path(sys.argv[2]).write_text(report_gallery(),encoding="utf-8")
    else:
        unittest.main()
