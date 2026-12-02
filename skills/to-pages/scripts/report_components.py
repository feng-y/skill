"""Typed, opt-in report components. No arbitrary HTML or code in inputs."""
import json
import math
import re
from html import escape
from urllib.parse import urlsplit

from render_chart import parse, render as render_chart, validate as validate_chart

ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,79}\Z")
TYPES = {"metrics", "comparison", "timeline", "steps", "citation", "chart", "gallery", "table", "calculator"}
ICONS = {"check":"✓", "warning":"!", "info":"i", "clock":"◷", "code":"⌘", "chart":"▥"}


def need(ok, message):
    if not ok:
        raise ValueError("report-component: " + message)


def fields(obj, required, optional=()):
    need(isinstance(obj, dict) and set(required) <= set(obj) <= set(required) | set(optional), "invalid fields")


def text(value, limit=4000):
    need(isinstance(value, str) and 0 < len(value) <= limit, "invalid text")
    return escape(value, quote=True)


def arr(value, maxsize=30, minsize=1):
    need(isinstance(value, list) and minsize <= len(value) <= maxsize, "invalid list length")
    return value


def num(value):
    need(type(value) in (int, float) and abs(value) <= 1e12 and math.isfinite(value), "invalid number")
    return value


def payload(value):
    return escape(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False), quote=True)


def title(spec):
    return "<h3>" + text(spec["title"], 240) + "</h3>"


def root(spec, body, **attrs):
    ident = spec["id"]
    a = "".join(f' data-tp-{k}="{v}"' for k, v in attrs.items())
    return f'<section class="tp-component" id="{ident}" data-tp-component="{spec["type"]}"{a}>' + body + "</section>"


def controls(body):
    return '<div class="tp-controls" hidden>' + body + '</div>'


def button(action, label, extra=""):
    return f'<button type="button" data-tp-control="1" data-tp-action="{action}"{extra}>{label}</button>'


def evaluate(expr, values, depth=0):
    need(depth <= 8, "expression too deep")
    if type(expr) in (int, float):
        return num(expr)
    if isinstance(expr, str):
        need(expr in values, "unknown variable")
        return values[expr]
    fields(expr, ("op", "args"))
    op = expr["op"]
    need(op in ("+", "-", "*", "/"), "unsupported operation")
    args = arr(expr["args"], 2, 2)
    a, b = (evaluate(x, values, depth+1) for x in args)
    need(op != "/" or b != 0, "division by zero")
    result = a+b if op == "+" else a-b if op == "-" else a*b if op == "*" else a/b
    return num(result)


def render(spec, assets=()):
    need(isinstance(spec, dict) and isinstance(spec.get("id"), str) and ID.fullmatch(spec["id"]), "invalid id")
    kind = spec.get("type")
    need(isinstance(kind, str) and kind in TYPES, "unknown component")
    base = ("id", "type", "title")
    need("title" in spec, "missing title")
    heading = title(spec)
    if kind in ("metrics", "comparison", "timeline", "steps"):
        fields(spec, base+("items",))
        items = arr(spec["items"], 12)
        out = []
        for item in items:
            if kind == "metrics":
                fields(item, ("label", "value"), ("note","icon"))
                icon = ""
                if "icon" in item:
                    need(isinstance(item["icon"],str) and item["icon"] in ICONS, "unknown icon")
                    icon = '<span class="tp-icon" aria-hidden="true">'+ICONS[item["icon"]]+'</span> '
                out.append('<div class="metric"><span>'+icon+text(item["label"])+'</span><strong>'+text(item["value"])+'</strong>'+
                           ('<span>'+text(item["note"])+'</span>' if "note" in item else '')+'</div>')
            else:
                fields(item, ("label","body"), ("time",) if kind=="timeline" else ())
                label, body = text(item["label"]), text(item["body"])
                if kind == "comparison":
                    out.append("<section><h3>"+label+"</h3><p>"+body+"</p></section>")
                else:
                    when = '<span class="time-label">'+text(item["time"])+'</span>' if "time" in item else ""
                    need(kind != "timeline" or bool(when), "timeline requires time")
                    out.append("<li>"+when+"<strong>"+label+"</strong><p>"+body+"</p></li>")
        tag = "ol" if kind in ("timeline", "steps") else "div"
        return root(spec, heading+f'<{tag} class="{kind}">'+"".join(out)+f'</{tag}>')
    if kind == "citation":
        fields(spec, base+("claim","sources"))
        refs = []
        for i, source in enumerate(arr(spec["sources"], 12), 1):
            fields(source, ("label","url"), ("locator","note"))
            url = source["url"]
            need(isinstance(url,str) and len(url)<=2048 and not re.search(r"[\s\\\x00-\x1f]",url), "invalid source URL")
            u = urlsplit(url)
            need(u.scheme=="https" and u.hostname and not u.username and not u.password and u.port in (None,443), "HTTPS source required")
            href = text(url,2048)
            # Visible full locator survives no-script and restricted sharing.
            refs.append(f'<li><a class="tp-citation-link" data-tp-citation="1" rel="noreferrer" href="{href}">{text(source["label"])}</a>'+
                        (' · '+text(source["locator"]) if "locator" in source else '')+
                        ('<p>'+text(source["note"])+'</p>' if "note" in source else '')+
                        f'<small class="tp-source-url">{href}</small></li>')
        return root(spec, heading+'<p>'+text(spec["claim"])+'</p><details class="evidence"><summary>依据（'+str(len(refs))+'）</summary><ol>'+"".join(refs)+"</ol></details>")
    if kind == "chart":
        fields(spec, base+("chart",))
        chart=spec["chart"]
        validate_chart(chart)
        need(chart["id"]==spec["id"]+"-chart", "chart id must be component id + -chart")
        # Preserve the existing verified chart fragment exactly.
        toolbar = '<label>图表缩放 <input data-tp-control="1" data-tp-action="zoom" type="range" min="100" max="300" step="25" value="100"></label>'
        if chart.get("series") and chart["type"] != "stacked-bar":
            for i,s in enumerate(chart["series"]):
                toolbar += f'<label><input data-tp-control="1" data-tp-series="{i}" type="checkbox" checked> {text(s["name"])}</label>'
        return root(spec, heading+controls(toolbar)+'<p class="tp-chart-value" data-tp-readout="1" aria-live="polite">精确数值见图后数据表。</p><div class="tp-plot">'+render_chart(chart)+'</div>')
    if kind == "gallery":
        from render_markdown import validate_image
        fields(spec, base+("images",), ("layout",))
        layout=spec.get("layout","grid")
        need(layout in ("grid","comparison","inline"), "invalid gallery layout")
        items=[]
        for image in arr(spec["images"],12):
            fields(image,("src","alt","caption"),("body","annotations"))
            src=image["src"]
            need(isinstance(src,str), "invalid image")
            validate_image(src,set(assets))
            # Local paths and data images only, no injected markup.
            markers, notes = [], []
            if "annotations" in image:
                for i, mark in enumerate(arr(image["annotations"],20),1):
                    fields(mark,("x","y","label"))
                    x,y=num(mark["x"]),num(mark["y"])
                    need(0<=x<=100 and 0<=y<=100,"annotation coordinates must be percentages")
                    markers.append(f'<span class="tp-image-marker" aria-hidden="true" style="left:{x}%;top:{y}%">{i}</span>')
                    notes.append("<li>"+text(mark["label"])+"</li>")
            items.append('<figure><div class="tp-image"><div class="tp-image-content"><img src="'+escape(src,quote=True)+'" alt="'+text(image["alt"])+'" loading="lazy">'+"".join(markers)+'</div></div>'+
                         '<figcaption>'+text(image["caption"])+'</figcaption>'+
                         ('<p>'+text(image["body"])+'</p>' if "body" in image else '')+
                         ('<ol class="tp-annotations">'+"".join(notes)+'</ol>' if notes else '')+'</figure>')
        return root(spec, heading+controls('<label>图片缩放 <input data-tp-control="1" data-tp-action="zoom" type="range" min="100" max="300" step="25" value="100"></label>')+
                    f'<div class="tp-gallery tp-gallery-{layout}">'+"".join(items)+"</div>")
    if kind == "table":
        fields(spec, base+("columns","rows"))
        columns=arr(spec["columns"],12)
        rows=arr(spec["rows"],500)
        heads=[]
        numeric=[]
        for i,col in enumerate(columns):
            fields(col,("label","kind"))
            need(col["kind"] in ("text","number"), "column kind must be text or number")
            numeric.append(col["kind"]=="number")
            heads.append('<th scope="col"'+(' class="num"' if numeric[-1] else '')+'>'+text(col["label"])+'</th>')
        body=[]
        for row in rows:
            need(isinstance(row,list) and len(row)==len(columns), "row width mismatch")
            cells=[]
            for i,v in enumerate(row):
                if v is None: val="—"
                elif numeric[i]: val=escape(str(num(v)))
                else:
                    need(isinstance(v,str) and len(v)<=4000,"invalid text cell")
                    val=escape(v,quote=True)
                cells.append('<td'+(' class="num"' if numeric[i] else '')+'>'+val+'</td>')
            body.append('<tr data-tp-row="'+payload(row)+'">'+"".join(cells)+"</tr>")
        toolbar='<label>搜索 <input data-tp-control="1" data-tp-action="filter" type="search" maxlength="200"></label>'
        for i,col in enumerate(columns):
            toolbar+=button("sort","按 "+text(col["label"])+" 排序",f' data-tp-column="{i}" data-tp-kind="{col["kind"]}"')
        toolbar+=button("csv","查看 CSV")+button("download","导出 CSV")
        return root(spec,heading+controls(toolbar)+'<p data-tp-readout="1" aria-live="polite">共 '+str(len(rows))+' 行</p>'+
                    '<div class="table-wrap scroll tp-data-table" tabindex="0" role="region" aria-label="数据表"><table><thead><tr>'+"".join(heads)+
                    '</tr></thead><tbody>'+"".join(body)+'</tbody></table></div><pre class="tp-csv" hidden></pre>', columns=payload(columns))
    fields(spec, base+("variables","expression","unit"))
    variables=arr(spec["variables"],8)
    values={}
    ranges=[]
    static=[]
    for var in variables:
        fields(var,("id","label","min","max","step","value"))
        key=var["id"]
        need(isinstance(key,str) and ID.fullmatch(key) and key not in values,"invalid variable id")
        lo,hi,step,v=(num(var[k]) for k in ("min","max","step","value"))
        need(lo<hi and 0<step<=hi-lo and lo<=v<=hi and (hi-lo)/step<=10000 and
             abs((v-lo)/step-round((v-lo)/step))<1e-6,"invalid variable bounds")
        values[key]=v
        label=text(var["label"])
        static.append(f'<li>{label}：<span data-tp-variable-value="{key}">{v}</span>（{lo}–{hi}）</li>')
        ranges.append(f'<label>{label} <input data-tp-control="1" data-tp-variable="{key}" type="range" min="{lo}" max="{hi}" step="{step}" value="{v}"></label>')
    result=evaluate(spec["expression"],values)
    unit=text(spec["unit"],80)
    return root(spec,heading+'<ul>'+"".join(static)+'</ul>'+controls("".join(ranges))+
                f'<p class="metric"><strong data-tp-result="1" aria-live="polite">{result:.8g}</strong> {unit}</p>',
                expression=payload(spec["expression"]))
