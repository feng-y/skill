"""Deterministic, offline Markdown -> native report fragment.

Markdown is a content input, not executable HTML. Rich engineering relations
and complex span tables remain the responsibility of the author/HTML fragment.
"""
from html import escape
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit
import re
from render_cache import ComponentCache, renderer_identity
import xml.etree.ElementTree as ET

MATH_NS = "http://www.w3.org/1998/Math/MathML"
MATH_TAGS = set("math mrow mi mn mo mtext mspace ms mfrac msqrt mroot msub msup msubsup munder mover munderover mmultiscripts mprescripts none mtable mtr mtd mlabeledtr mstyle merror mpadded mphantom menclose mfenced semantics annotation".split())
MATH_ATTRS = set("display displaystyle scriptlevel mathvariant mathsize mathcolor mathbackground stretchy symmetric fence separator lspace rspace form movablelimits largeop accent accentunder maxsize minsize width height depth linethickness numalign denomalign bevelled columnalign rowalign columnspacing rowspacing columnlines rowlines columnspan rowspan columnwidth frame framespacing equalrows equalcolumns align notation open close separators voffset lquote rquote encoding".split())


def dependencies():
    try:
        from markdown_it import MarkdownIt
        from mdit_py_plugins.dollarmath import dollarmath_plugin
        from latex2mathml.converter import convert
        from pygments import lex
        from pygments.lexers import get_lexer_by_name
        from pygments.formatters import HtmlFormatter
        from pygments.token import STANDARD_TYPES
        from pygments.util import ClassNotFound
    except ImportError as exc:
        raise ValueError("Markdown rendering requires: python3 -m pip install -r <skill-dir>/scripts/requirements-render.txt") from exc
    return MarkdownIt, dollarmath_plugin, convert, lex, get_lexer_by_name, HtmlFormatter, STANDARD_TYPES, ClassNotFound


def safe_mathml(xml, source):
    root = ET.fromstring(xml)
    if root.tag != "{"+MATH_NS+"}math":
        raise ValueError("Math conversion did not produce MathML")
    def element(e, outer=False):
        tag = e.tag.removeprefix("{"+MATH_NS+"}")
        if not e.tag.startswith("{"+MATH_NS+"}") or tag not in MATH_TAGS:
            raise ValueError("Unsupported MathML element")
        attrs = []
        for k, v in e.attrib.items():
            if k not in MATH_ATTRS:
                raise ValueError("Unsupported MathML attribute")
            attrs.append(f' {k}="{escape(v, quote=True)}"')
        if outer:
            attrs += [f' xmlns="{MATH_NS}"',f' data-latex="{escape(source, quote=True)}"']
        return "<"+tag+"".join(attrs)+">"+escape(e.text or "")+"".join(element(child)+escape(child.tail or "") for child in e)+"</"+tag+">"
    return element(root, True)


def validate_image(raw, assets):
    # Offline reports must not pull remote images or arbitrary neighboring files.
    u = urlsplit(raw)
    if re.fullmatch(r"data:image/(?:png|gif|jpeg|webp);base64,[A-Za-z0-9+/=\s]+", raw, re.I):
        return
    if u.scheme or u.netloc or u.query or u.fragment or u.path.startswith("/"):
        raise ValueError("Markdown images must be local files in the report directory or supported inline images")
    path = unquote(u.path)
    p = PurePosixPath(path)
    if "\\" in path or any(part==".." for part in p.parts) or str(p) not in assets:
        raise ValueError("Markdown image not in report assets: "+path)
    if p.suffix.lower() not in {".png",".jpg",".jpeg",".gif",".webp",".avif",".svg"}:
        raise ValueError("Unsupported Markdown image type")


def render_fragment(source, title=None, assets=(), *, cache_stats=None):
    # Keep the original Markdown parser/ID/image validation on every input;
    # reuse only pure, expensive component transformations.
    deps = dependencies()
    identity = renderer_identity()
    with ComponentCache(identity, stats=cache_stats) as cache:
        return _render_fragment(source, title, assets, deps, cache)


def _render_fragment(source, title, assets, deps, cache):
    MarkdownIt, dollarmath_plugin, convert, lex, get_lexer, Formatter, types, ClassNotFound = deps
    assets = set(assets)
    md = MarkdownIt("commonmark", {"html":False,"linkify":False,"typographer":False}).enable(["table","strikethrough"])

    def math_render(text, options):
        if len(text)>16000:
            raise ValueError("Math expression exceeds 16000 characters")
        try:
            display = "block" if options["display_mode"] else "inline"
            return cache.get("math", [display, text],
                             lambda: safe_mathml(convert(text, display=display), text))
        except Exception as exc:
            raise ValueError("Unable to render MathML; use a supported LaTeX expression") from exc

    md.use(dollarmath_plugin, allow_labels=False, allow_space=False, allow_digits=False, renderer=math_render)

    def highlight(code, language):
        return cache.get("code", [language, code], lambda: highlight_uncached(code, language))

    def highlight_uncached(code, language):
        if not language:
            return escape(code)
        try:
            lexer = get_lexer(language, stripnl=False, ensurenl=False)
        except ClassNotFound:
            return escape(code)
        chunks = list(lex(code, lexer))
        # Do not let a lexer normalize code bytes silently.
        if "".join(v for _,v in chunks)!=code:
            return escape(code)
        out=[]
        for kind, value in chunks:
            while kind not in types:
                kind=kind.parent
            cls=types[kind]
            e=escape(value)
            out.append(f'<span class="{cls}">{e}</span>' if cls else e)
        return "".join(out)

    chart_ids=set()
    component_ids=set()
    def fence(tokens, idx, options, env):
        token=tokens[idx]
        language=token.info.strip().split(maxsplit=1)[0] if token.info.strip() else ""
        if language=="report-component":
            from report_components import render
            from render_chart import parse
            spec=parse(token.content)
            component=render(spec,assets)
            ident=spec["id"]
            if ident in component_ids or ident in chart_ids:
                raise ValueError("Duplicate component id")
            component_ids.add(ident)
            if spec["type"]=="chart":
                chart_id=spec["chart"]["id"]
                if chart_id in chart_ids or chart_id in component_ids:
                    raise ValueError("Duplicate chart id")
                chart_ids.add(chart_id)
            return component+"\n"
        if language=="report-chart":
            from render_chart import parse, render
            spec=parse(token.content)
            if not isinstance(spec,dict):
                raise ValueError("report-chart fence expects one chart spec")
            # Validation is still executed on every input, including a hit.
            from render_chart import validate
            validate(spec)
            if spec["id"] in chart_ids or spec["id"] in component_ids:
                raise ValueError("Duplicate chart id")
            chart_ids.add(spec["id"])
            return cache.get("chart", spec, lambda: render(spec))+"\n"
        return ('<figure class="code-block"><figcaption class="code-header"><span>'+escape(language or "code")+
                '</span><button type="button" class="code-copy" hidden>复制</button><span class="code-copy-status" role="status"></span></figcaption>'+
                '<pre tabindex="0"><code>'+highlight(token.content,language)+'</code></pre></figure>\n')

    md.renderer.rules["fence"]=fence
    md.renderer.rules["code_block"]=fence
    tokens=md.parse(source)
    heading_count=0
    first_h1=None
    for i,t in enumerate(tokens):
        if t.type=="heading_open":
            heading_count+=1
            t.attrSet("id","section-"+str(heading_count))
            if t.tag=="h1" and first_h1 is None and i+1<len(tokens):
                first_h1=tokens[i+1].content.strip()
        if t.type=="th_open":
            t.attrSet("scope","col")
        if t.type=="td_open" and t.attrGet("style")=="text-align:right" and i+1<len(tokens):
            if re.fullmatch(r"[+-]?\d[\d,.]*(?:\s?[%a-zA-Zμ]+)?",tokens[i+1].content.strip()):
                t.attrSet("class","num")
        for child in t.children or []:
            if child.type=="image":
                validate_image(child.attrGet("src") or "",assets)

    # Wide tables remain native tables, with an independently scrollable region.
    # We never collapse cells or invent columns; span tables use HTML input.
    for i,t in enumerate(tokens):
        if t.type=="table_open":
            n=0
            for j in range(i+1,len(tokens)):
                if tokens[j].type=="tr_close":
                    break
                if tokens[j].type=="th_open":
                    n+=1
            t.meta["wide"]=n>=4
            if n>=4:
                t.attrSet("class","report-table")
    def table_open(tokens,idx,options,env):
        t=tokens[idx]
        prefix='<div class="table-wrap scroll" tabindex="0" role="region" aria-label="宽表，可横向滚动">' if t.meta.get("wide") else '<div class="table-wrap">'
        return prefix+md.renderer.renderToken(tokens,idx,options,env)
    def table_close(tokens,idx,options,env):
        return md.renderer.renderToken(tokens,idx,options,env)+"</div>\n"
    md.renderer.rules["table_open"]=table_open
    md.renderer.rules["table_close"]=table_close
    fragment=md.renderer.render(tokens,md.options,{})
    resolved=title or first_h1 or "技术报告"
    if first_h1 is None:
        fragment="<header><h1>"+escape(resolved)+"</h1></header>\n"+fragment

    # Both themes are emitted at generation time, with no browser dependencies.
    # Class selector specificity is deliberately scoped to code token spans.
    light=Formatter(style="default").get_style_defs(".report .code-block")
    dark=Formatter(style="monokai").get_style_defs(".report .code-block")
    # Avoid Pygments' background and font size rules overriding canonical CSS.
    def token_css(css):
        return "\n".join(line for line in css.splitlines()
            if re.match(r"^\.report \.code-block \.[A-Za-z][A-Za-z0-9]*\s*\{",line)
            and "background" not in line)
    css=token_css(light)+"\n@media(prefers-color-scheme:dark){\n"+token_css(dark).replace(".report ",':root:not([data-theme="light"]) .report ')+"\n}\n"+token_css(dark).replace(".report ",':root[data-theme="dark"] .report ')
    return fragment,resolved,css


def render_document(source, title=None, assets=(), *, cache_stats=None):
    from render_report import assemble
    fragment,title,css=render_fragment(source,title,assets,cache_stats=cache_stats)
    return assemble(fragment,title,extra_css=css)
