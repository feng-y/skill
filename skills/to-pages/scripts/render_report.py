#!/usr/bin/env python3
"""Render Markdown or assemble a trusted, native HTML fragment."""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from string import Template

ASSETS = Path(__file__).resolve().parent.parent / "assets/report"


class FragmentCheck(HTMLParser):
    """Prevent accidentally wrapping a complete page or replacing the design CSS."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.errors = []
        self.svg_depth = 0
        self.ids = set()

    def handle_decl(self, decl):
        if decl.lower().startswith("doctype"):
            self.errors.append("expected body fragment, not a complete HTML document")

    def handle_starttag(self, tag, attrs):
        ids = [value for key,value in attrs if key == "id"]
        for ident in ids:
            if not ident or any(ch.isspace() for ch in ident) or ident in self.ids:
                self.errors.append("invalid or duplicate document id: " + str(ident))
            self.ids.add(ident)
        if tag in {"html", "head", "body", "main", "style", "link", "script", "base", "meta", "title"}:
            # SVG title is allowed inside SVG; see depth tracking below.
            if tag != "title" or not self.svg_depth:
                self.errors.append("unsupported fragment tag: " + tag)
        if tag == "svg":
            self.svg_depth += 1

    def handle_endtag(self, tag):
        if tag == "svg" and self.svg_depth:
            self.svg_depth -= 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)


def assemble(fragment: str, title: str, *, extra_css: str = "") -> str:
    parser = FragmentCheck()
    parser.feed(fragment)
    parser.close()
    if parser.errors:
        raise ValueError("; ".join(dict.fromkeys(parser.errors)))
    components = 'data-tp-component="' in fragment and 'class="tp-component"' in fragment
    if components:
        extra_css += "\n" + (ASSETS / "components-v1.css").read_text(encoding="utf-8")
    result = Template((ASSETS / "template.html").read_text(encoding="utf-8")).substitute(
        title=escape(title), css=(ASSETS / "base.css").read_text(encoding="utf-8") + ("\n"+extra_css if extra_css else ""), body=fragment
    )
    if "<pre" in fragment.lower() and "<code" in fragment.lower():
        script = '<script data-to-pages-report-script="copy-code-v1">'+(ASSETS / "copy-code.js").read_text(encoding="utf-8")+"</script>"
        result = result.removesuffix("</body>\n</html>\n") + script + "\n</body>\n</html>\n"
    if components:
        script = '<script data-to-pages-report-script="components-v1">'+(ASSETS / "components-v1.js").read_text(encoding="utf-8")+"</script>"
        result = result.removesuffix("</body>\n</html>\n") + script + "\n</body>\n</html>\n"
    return result


class ReportFeatures(HTMLParser):
    """Classify actual generated markup, not keywords in the input prose."""
    def __init__(self):
        super().__init__()
        self.svg = self.engineering = self.helper = False
        self.reasons = set()
        self.figures = []
        self.tables = []
        self.cell_lengths = []

    def handle_starttag(self,tag,attrs):
        data=dict(attrs)
        classes=(data.get("class") or "").split()
        if tag=="svg":
            self.svg=True
            self.engineering |= "data-chart" not in classes
            if self.engineering:
                self.reasons.add("engineering_svg")
        if tag=="img":
            self.reasons.add("image")
        if tag=="figure":
            self.figures.append("report-chart" in classes)
        if tag=="script" and data.get("data-to-pages-report-script"):
            self.helper=True
        if tag=="table":
            self.tables.append({"chart":any(self.figures),"rows":0,"columns":0})
        elif self.tables:
            table=self.tables[-1]
            if tag=="tr":
                table["rows"]+=1
                table["columns"]=0
                if not table["chart"] and table["rows"]>60:
                    self.reasons.add("large_table")
            elif tag in ("td","th"):
                self.cell_lengths.append(0)
                table["columns"]+=1
                if not table["chart"]:
                    if table["columns"]>=6:
                        self.reasons.add("wide_table")
                    if data.get("rowspan") or data.get("colspan"):
                        self.reasons.add("spanning_table")

    def handle_data(self,data):
        if self.cell_lengths and self.tables and not self.tables[-1]["chart"]:
            self.cell_lengths[-1]+=len(data)
            if self.cell_lengths[-1]>200:
                self.reasons.add("long_table_cell")

    def handle_endtag(self,tag):
        if tag=="figure" and self.figures:
            self.figures.pop()
        elif tag=="table" and self.tables:
            self.tables.pop()
        elif tag in ("td","th") and self.cell_lengths:
            self.cell_lengths.pop()


def validation_profile(args, features):
    if args.check_mode=="full" or args.chromium or args.reuse_evidence:
        return "full", ["explicit_full"]
    if args.check_mode=="focused":
        return "focused", ["explicit_focused"]
    reasons=set(features.reasons)
    if args.fragment.suffix.lower()!=".md":
        reasons.add("custom_html")
    return ("focused",sorted(reasons)) if reasons else ("static",["canonical_markdown"])


def run_report_checks(args, result, receipt, started):
    """Use static checks for fixed templates; add actual browser evidence on demand."""
    root=Path(__file__).resolve().parent
    scripts=ASSETS.parent/"diagrams/editorial/scripts"
    out=args.check_out
    features=ReportFeatures()
    features.feed(result)
    features.close()
    profile,reasons=validation_profile(args,features)
    receipt["verification_scope"]=profile
    receipt["profile_reasons"]=reasons
    receipt["browser_verification"]="not_required_by_policy" if profile=="static" else "pending"
    # Static document/diagram validation remains mandatory even when a browser
    # is not selected. Deterministic chart data is also verified from the HTML.
    checks=[("static",scripts/"self_check.py",["--offline","--report",str(args.out)])]
    if features.engineering:
        checks.append(("geometry",scripts/"verify_geometry.py",[str(args.out)]))
    if features.svg:
        from render_chart import verify_charts
        t=time.monotonic()
        count,issues=verify_charts(result)
        receipt["timings_ms"]["chart_integrity"]=round((time.monotonic()-t)*1000)
        log=out/"chart-integrity.json"
        log.write_text(json.dumps({"charts":count,"issues":issues},ensure_ascii=False)+"\n",encoding="utf-8")
        receipt["checks"]["chart_integrity"]={"exit_code":1 if issues else 0,"log":str(log)}
    if profile!="static":
        from check_dependencies import check
        t=time.monotonic()
        browser=check(browser=True,chromium=args.chromium,launch=False)
        receipt["timings_ms"]["dependencies"]+=round((time.monotonic()-t)*1000)
        receipt["browser_dependencies"]=browser
        if not browser["missing"]:
            argv=[str(args.out),"--out",str(out/"browser"),"--profile",profile]
            if args.chromium:
                argv+=["--chromium",args.chromium]
            if args.reuse_evidence:
                argv+=["--reuse-evidence"]
            checks.append(("browser",root/"report_check.py",argv))
        else:
            receipt["browser_verification"]="dependencies_missing"
    for name,script,argv in checks:
        t=time.monotonic()
        proc=subprocess.run([sys.executable,str(script),*argv],capture_output=True,text=True)
        receipt["timings_ms"][name]=round((time.monotonic()-t)*1000)
        log=out/(name+".log")
        log.write_text(proc.stdout+proc.stderr,encoding="utf-8")
        receipt["checks"][name]={"exit_code":proc.returncode,"log":str(log)}
        if name=="browser":
            evidence=out/"browser"/"render.json"
            if evidence.is_file():
                receipt["checks"][name]["evidence"]=str(evidence)
            receipt["browser_verification"]={0:"pass",1:"fail",2:"unverified",3:"review"}.get(proc.returncode,"failed")
            if proc.returncode==0:
                receipt["browser_cases"]=4 if profile=="focused" else 10
    codes=[v["exit_code"] for v in receipt["checks"].values()]
    if any(v not in (0,2,3) for v in codes):
        status,code="fail",1
    elif receipt["dependencies"]["missing"] or receipt.get("browser_dependencies",{}).get("missing") or 2 in codes:
        status,code="unverified",2
    elif 3 in codes:
        status,code="review",3
    else:
        status,code="pass",0
    receipt["status"]=status
    receipt["timings_ms"]["total"]=round((time.monotonic()-started)*1000)
    print(json.dumps(receipt,ensure_ascii=False))
    return code


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fragment", type=Path)
    ap.add_argument("--title")
    ap.add_argument("--assets-dir", type=Path, help="Explicit directory of relative image assets for Markdown preview")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--check-out",type=Path,help="New local evidence directory: probe, render and run existing report checks in one command")
    ap.add_argument("--check-mode",choices=("auto","focused","full"),default="auto",help="Auto selects static or focused verification; full preserves all ten browser cases")
    ap.add_argument("--chromium",help="Custom Chromium for integrated report checks (implies full)")
    ap.add_argument("--reuse-evidence",action="store_true",help="Explicitly reuse identical full browser evidence")
    args = ap.parse_args()
    if (args.chromium or args.reuse_evidence or args.check_mode!="auto") and not args.check_out:
        ap.error("Explicit check options require --check-out")
    started=time.monotonic()
    receipt=None
    if args.check_out:
        from check_dependencies import check
        args.check_out=args.check_out.expanduser().resolve()
        args.out=args.out.expanduser().resolve()
        if args.check_out.exists() or args.out.is_relative_to(args.check_out) or args.fragment.resolve().is_relative_to(args.check_out):
            ap.error("--check-out must be a new evidence directory separate from source and output")
        if args.assets_dir and args.check_out.is_relative_to(args.assets_dir.resolve()):
            ap.error("Keep check evidence outside the report asset directory")
        dependencies=check(markdown=args.fragment.suffix.lower()==".md")
        receipt={"dependencies":dependencies,"checks":{},"timings_ms":{"dependencies":round((time.monotonic()-started)*1000)}}
        if "markdown_render_dependencies" in dependencies["missing"]:
            receipt["status"]="dependencies_missing"
            print(json.dumps(receipt,ensure_ascii=False))
            return 2
        args.check_out.mkdir(mode=0o700,parents=True)
    render_started=time.monotonic()
    if args.fragment.resolve() == args.out.resolve():
        ap.error("input and output must differ")
    try:
        source = args.fragment.read_text(encoding="utf-8")
        if args.fragment.suffix.lower() == ".md":
            from render_markdown import render_document
            assets = ()
            if args.assets_dir is not None:
                root = args.assets_dir.resolve()
                if not root.is_dir() or root != args.fragment.resolve().parent:
                    raise ValueError("--assets-dir must be the Markdown file parent")
                assets = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not p.is_symlink() and not any(q.is_symlink() for q in p.parents if q != root)]
            result = render_document(source, args.title, assets=assets)
        else:
            if not args.title:
                ap.error("--title is required for HTML fragments")
            result = assemble(source, args.title)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result, encoding="utf-8")
    if receipt is not None:
        receipt.update(local_report=str(args.out),sha256=hashlib.sha256(result.encode("utf-8")).hexdigest())
        receipt["timings_ms"]["render"]=round((time.monotonic()-render_started)*1000)
        return run_report_checks(args,result,receipt,started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
