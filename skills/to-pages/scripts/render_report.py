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
    def __init__(self):
        super().__init__()
        self.svg = self.engineering = self.helper = False

    def handle_starttag(self,tag,attrs):
        data=dict(attrs)
        if tag=="svg":
            self.svg=True
            self.engineering |= "data-chart" not in (data.get("class") or "").split()
        if tag=="script" and data.get("data-to-pages-report-script"):
            self.helper=True


def run_report_checks(args, result, receipt, started):
    """Invoke the same existing verifiers, never substitute a cheaper check."""
    root=Path(__file__).resolve().parent
    scripts=ASSETS.parent/"diagrams/editorial/scripts"
    out=args.check_out
    features=ReportFeatures()
    features.feed(result)
    features.close()
    checks=[]
    if features.svg or features.helper:
        checks.append(("static",scripts/"self_check.py",["--offline","--report",str(args.out)]))
    if features.engineering:
        checks.append(("geometry",scripts/"verify_geometry.py",[str(args.out)]))
    if not receipt["dependencies"]["missing"]:
        argv=[str(args.out),"--out",str(out/"browser")]
        if args.chromium:
            argv+=["--chromium",args.chromium]
        if args.reuse_evidence:
            argv+=["--reuse-evidence"]
        checks.append(("browser",root/"report_check.py",argv))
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
    codes=[v["exit_code"] for v in receipt["checks"].values()]
    if any(v not in (0,2,3) for v in codes):
        status,code="fail",1
    elif receipt["dependencies"]["missing"] or 2 in codes:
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
    ap.add_argument("--chromium",help="Custom Chromium for integrated report checks")
    ap.add_argument("--reuse-evidence",action="store_true",help="Explicitly reuse identical full browser evidence")
    args = ap.parse_args()
    if (args.chromium or args.reuse_evidence) and not args.check_out:
        ap.error("--chromium and --reuse-evidence require --check-out")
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
        dependencies=check(markdown=args.fragment.suffix.lower()==".md",browser=True,chromium=args.chromium)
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
