"""Check actual desktop/mobile layout, static rendering and optional copy behavior."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright
from render_markdown import render_document
from render_report import ASSETS

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    source=(ASSETS/"markdown-example.md").read_text(encoding="utf-8")
    html=render_document(source)
    (args.out/"report.html").write_text(html,encoding="utf-8")
    # A plain Markdown rendering of the identical fixture is a reference,
    # not a claim that the old publisher accepted Markdown.
    from markdown_it import MarkdownIt
    baseline=MarkdownIt("commonmark",{"html":False}).enable("table").render(source)
    (args.out/"plain-reference.html").write_text("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"+baseline,encoding="utf-8")
    # A real versioned design document in the same repository, rather than
    # copying reports from the owner's private site into public CI artifacts.
    actual=(ASSETS.parents[1]/"references/data-charts.md").read_text(encoding="utf-8")
    actual_html=render_document(actual)
    actual_plain=MarkdownIt("commonmark",{"html":False}).enable("table").render(actual)
    (args.out/"design-report.html").write_text(actual_html,encoding="utf-8")
    (args.out/"design-reference.html").write_text("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"+actual_plain,encoding="utf-8")
    with sync_playwright() as p:
        for browser_type,width,height in [(p.chromium,1440,900),(p.webkit,402,874)]:
            browser=browser_type.launch()
            try:
                for theme in ("light","dark"):
                    page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,java_script_enabled=False)
                    page.set_content(html)
                    assert page.locator("main").count()==1
                    assert page.locator("math").count()==2
                    assert page.locator("math mfrac").count()==1
                    assert page.locator("svg.data-chart").count()==1
                    assert page.locator(".code-block code .k").count()>0
                    assert page.locator(".code-copy:visible").count()==0
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                    for element in page.locator("math,svg.data-chart,.code-block").all():
                        box=element.bounding_box()
                        assert box and box["width"]>0 and box["height"]>0
                    page.screenshot(path=str(args.out/f"{browser_type.name}-{width}-{theme}.png"),full_page=True)
                    page.close()
                page=browser.new_page(viewport={"width":width,"height":height})
                page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{window.copiedCode=value}},configurable:true})")
                page.goto((args.out/"report.html").resolve().as_uri())
                first=page.locator(".code-block").first
                first.locator(".code-copy").click()
                page.wait_for_function("typeof window.copiedCode==='string'")
                assert page.evaluate("window.copiedCode")==first.locator("code").text_content()
                page.close()
                page=browser.new_page(viewport={"width":width,"height":height},color_scheme="light",java_script_enabled=False)
                page.goto((args.out/"plain-reference.html").resolve().as_uri())
                page.screenshot(path=str(args.out/f"reference-{browser_type.name}-{width}.png"),full_page=True)
                page.goto((args.out/"design-reference.html").resolve().as_uri())
                headings=page.locator("h1,h2,h3,h4,h5,h6").all_text_contents()
                rows=page.locator("table tr").count()
                page.screenshot(path=str(args.out/f"design-reference-{browser_type.name}-{width}.png"),full_page=True)
                page.goto((args.out/"design-report.html").resolve().as_uri())
                assert page.locator("h1,h2,h3,h4,h5,h6").all_text_contents()==headings
                assert page.locator("table tr").count()==rows
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                page.screenshot(path=str(args.out/f"design-report-{browser_type.name}-{width}.png"),full_page=True)
                page.close()
                print(f"{browser_type.name} {width}x{height}: static light/dark, geometry, copy and real design-report parity passed")
            finally:
                browser.close()

if __name__=="__main__":
    main()
