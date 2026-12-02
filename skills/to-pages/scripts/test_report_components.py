"""Six capability alignment: exercise real output, fallback and interactions."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from render_markdown import render_document
from report_components import render, evaluate
from render_chart import render as draw_chart, verify_charts

PIXEL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2MsAAAAASUVORK5CYII="

def component(kind, **fields):
    return dict(id=kind, type=kind, title=kind, **fields)

SPECS = [
    component("metrics",items=[{"label":"Pele","value":"11.94x","note":"20 diagrams","icon":"check"}]),
    component("comparison",items=[{"label":"Before","body":"Cold"},{"label":"After","body":"Batch"}]),
    component("timeline",items=[{"time":"2026-12-02","label":"Validation","body":"Complete"}]),
    component("steps",items=[{"label":"First","body":"Check source"},{"label":"Second","body":"Render"}]),
    component("citation",claim="20 diagrams have identical bytes.",sources=[{"label":"CI evidence","url":"https://github.com/feng-y/skill/actions/runs/46810679716","locator":"Pele benchmark"}]),
    component("chart",chart={"id":"chart-chart","type":"bar","title":"Latency","unit":"ms","source":"Synthetic test","categories":["A","B"],"series":[{"name":"Cold","values":[100,200]},{"name":"Warm","values":[10,20]}]}),
    component("gallery",layout="comparison",images=[{"src":PIXEL,"alt":"Before","caption":"Before"},{"src":PIXEL,"alt":"After","caption":"After","body":"Result","annotations":[{"x":50,"y":50,"label":"Changed region"}]}]),
    component("table",columns=[{"label":"Model","kind":"text"},{"label":"Latency","kind":"number"}],rows=[["alpha",30],["beta",10],["gamma",20],["=formula",None],["",0],["—",None],[None,-1],["001",2],["\t=bad",3]]),
    component("calculator",variables=[{"id":"build","label":"Build","min":0,"max":100,"step":10,"value":60},{"id":"other","label":"Other","min":5,"max":20,"step":5,"value":10}],expression={"op":"/","args":[{"op":"+","args":["build","other"]},"other"]},unit="x"),
]

def fence(spec, language="report-component"):
    mark=chr(96)*3
    return mark+language+"\n"+json.dumps(spec,ensure_ascii=False)+"\n"+mark

CHARTS = [
    dict(id="pie-extra",type="pie",title="Mix",unit="count",source="Synthetic",categories=["A","B","C"],values=[30,20,0]),
    dict(id="area-extra",type="area",title="Trend",unit="ms",source="Synthetic",x=[0,1,2,4,5],x_label="seconds",series=[{"name":"Latency","values":[2,-1,None,3,4]}]),
    dict(id="box-extra",type="box",title="Distribution",unit="ms",source="Synthetic",categories=["A","B"],boxes=[[1,2,3,4,5],[2,3,4,6,8]]),
    dict(id="waterfall-extra",type="waterfall",title="Delta",unit="ms",source="Synthetic",categories=["Build","Cache","Render"],start=5,deltas=[10,-4,2]),
]

def fixture():
    large = dict(id="large-table",type="table",title="Large table",
                 columns=[{"label":"Model","kind":"text"},{"label":"Latency","kind":"number"}],
                 rows=[[f"model-{i}",i] for i in range(1,61)])
    return "# Rich report\n\n"+ "\n\n".join([fence(s) for s in SPECS]+[fence(large)]+[fence(s,"report-chart") for s in CHARTS])

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    html=render_document(fixture())
    (args.out/"components.html").write_text(html,encoding="utf-8")
    checker=Path(__file__).resolve().parent.parent/"assets/diagrams/editorial/scripts/self_check.py"
    # Exercise the actual report safety gate, not a separate imitation.
    subprocess.run([sys.executable,str(checker),"--offline","--report",str(args.out/"components.html")],check=True)
    plain=render_document("# Plain\n\nLegacy paragraph.")
    assert "components-v1" not in plain and "tp-component" not in plain
    for source in [
        "# Heading\n\n"+fence(dict(SPECS[0],id="section-1")),
        fence(dict(SPECS[0],id="pie-extra-title"))+"\n\n"+fence(CHARTS[0],"report-chart"),
    ]:
        try: render_document(source)
        except ValueError as exc: assert "duplicate" in str(exc).lower(), str(exc)
        else: raise AssertionError("accepted global id collision")
    from render_report import assemble
    try: assemble('<div id="same"></div><svg id="same"></svg>',"Duplicate")
    except ValueError: pass
    else: raise AssertionError("accepted fragment id collision")
    for bad in [
        component("citation",claim="a",sources=[{"label":"a","url":"javascript:alert(1)"}]),
        component("gallery",images=[{"src":"https://example.invalid/image.png","alt":"a","caption":"a"}]),
        component("table",columns=[{"label":"A","kind":"number"}],rows=[["not numeric"]]),
        component("calculator",variables=[{"id":"x","label":"x","min":0,"max":10,"step":1,"value":0}],expression={"op":"/","args":[1,"x"]},unit="x"),
    ]:
        try: render(bad)
        except ValueError: pass
        else: raise AssertionError("accepted invalid component")
    assert evaluate({"op":"*","args":[3,"n"]},{"n":2})==6
    assert verify_charts(html)==(5,[])
    for chart in CHARTS:
        fragment=draw_chart(chart)
        assert verify_charts(fragment)==(1,[])
        assert verify_charts(fragment.replace("精确数据 / Exact values","altered"))[1]
    for bad in [
        dict(CHARTS[0],values=[-1,2,3]), dict(CHARTS[0],values=[0,0,0]),
        dict(CHARTS[2],boxes=[[5,1,2,3,4],[1,2,3,4,5]]),
        dict(CHARTS[3],deltas=[1,2]),
    ]:
        try: draw_chart(bad)
        except ValueError: pass
        else: raise AssertionError("invalid chart accepted")
    assert "&lt;script&gt;" in render(component("metrics",items=[{"label":"<script>","value":"1"}]))
    try: render_document(fixture()+"\n\n"+fence(SPECS[0]))
    except ValueError as exc: assert "Duplicate component id" in str(exc)
    else: raise AssertionError("accepted duplicate id")
    with sync_playwright() as p:
        for browser_type,width,height in [(p.chromium,1440,900),(p.webkit,402,874)]:
            browser=browser_type.launch()
            try:
                for theme in ("light","dark"):
                    static=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,java_script_enabled=False)
                    static.set_content(html)
                    assert static.locator(".tp-component").count()==len(SPECS)+1
                    assert static.locator("svg.data-chart").count()==5
                    assert static.locator(".tp-controls:visible").count()==0
                    assert static.locator("#table tbody tr:visible").count()==9
                    assert static.locator("#calculator [data-tp-result]").inner_text()=="7"
                    assert static.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                    static.screenshot(path=str(args.out/f"static-{browser_type.name}-{theme}.png"),full_page=True)
                    static.close()
                    page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme)
                    page.goto((args.out/"components.html").resolve().as_uri())
                    assert page.locator(".tp-controls:visible").count()==5
                    assert page.locator("#citation a").get_attribute("href").startswith("https://github.com/")
                    page.locator("#citation summary").click()
                    assert page.locator("#citation .tp-source-url").is_visible()
                    mark=page.locator('#chart svg [data-value]').first
                    mark.focus()
                    assert "Cold" in page.locator("#chart [data-tp-readout]").inner_text()
                    assert page.locator("#chart tbody tr.tp-chart-selected").count()==1
                    page.locator("#chart input[data-tp-series='0']").uncheck()
                    assert mark.evaluate("(node)=>getComputedStyle(node).visibility")=="hidden"
                    page.locator("#chart input[data-tp-action='zoom']").evaluate("(node)=>{node.value=200;node.dispatchEvent(new Event('input'))}")
                    assert page.locator("#chart svg").evaluate("(node)=>node.style.width")=="200%"
                    page.locator("#gallery input").evaluate("(node)=>{node.value=200;node.dispatchEvent(new Event('input'))}")
                    assert page.locator("#gallery .tp-image-content").first.evaluate("(node)=>node.style.width")=="200%"
                    assert page.locator("#gallery .tp-image-marker").count()==1
                    assert page.locator("#gallery .tp-annotations").inner_text()=="Changed region"
                    assert page.locator("#metrics .tp-icon").inner_text()=="✓"
                    search=page.locator("#table input")
                    search.fill("beta")
                    assert page.locator("#table tbody tr:visible").count()==1
                    search.fill("")
                    page.locator("#table button[data-tp-column='1']").click()
                    assert page.locator("#table tbody tr").first.get_attribute("data-tp-row") == "[null,-1]"
                    page.locator("#table button[data-tp-action='csv']").click()
                    assert "'=formula" in page.locator("#table .tp-csv").inner_text()
                    with page.expect_download() as event:
                        page.locator("#table button[data-tp-action='download']").click()
                    download=event.value
                    assert download.suggested_filename=="report-data.csv"
                    csv_text=download.path().read_bytes().decode("utf-8-sig")
                    for line in ['"beta",10','"",0','"—",',',-1','"001",2','"\'=formula",','"\'\t=bad",3']:
                        assert line in csv_text, (line,csv_text)
                    page.locator("#calculator input[data-tp-variable='build']").evaluate("(node)=>{node.value=30;node.dispatchEvent(new Event('input'))}")
                    assert page.locator("#calculator [data-tp-result]").inner_text()=="4"
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                    page.screenshot(path=str(args.out/f"active-{browser_type.name}-{theme}.png"),full_page=True)
                    page.close()
                    print("COMPONENT_ACCEPTANCE",browser_type.name,width,theme,"pass")
            finally:
                browser.close()

if __name__=="__main__":
    main()
