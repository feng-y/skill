#!/usr/bin/env python3
"""Render Markdown or assemble a trusted, native HTML fragment."""
import argparse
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


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fragment", type=Path)
    ap.add_argument("--title")
    ap.add_argument("--assets-dir", type=Path, help="Explicit directory of relative image assets for Markdown preview")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
