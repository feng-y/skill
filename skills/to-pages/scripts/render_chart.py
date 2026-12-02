#!/usr/bin/env python3
"""Deterministic, bounded data charts for native HTML reports (stdlib only)."""
import argparse
import html
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re

WIDTH = 288
LEFT, RIGHT, TOP, BOTTOM = 70, 270, 14, 154
KINDS = {"bar", "stacked-bar", "line", "scatter", "histogram", "heatmap", "sparkline", "pie", "area", "box", "waterfall"}
SERIES = "ABCD"
DASH = ("none", "6 3", "2 3", "8 3 2 3")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pairs(items):
    out = {}
    for key, value in items:
        require(key not in out, f"duplicate JSON key: {key}")
        out[key] = value
    return out


def parse(text):
    return json.loads(text, object_pairs_hook=pairs)


def string(value, name, limit=240):
    require(isinstance(value, str) and value.strip() and len(value) <= limit
            and all(ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF for c in value),
            f"{name}: expected nonempty text (max {limit} characters)")
    return value


def number(value, name):
    require(type(value) in (int, float) and abs(value) <= 1e12 and math.isfinite(value),
            f"{name}: expected finite number in [-1e12,1e12]")
    return value


def values(raw, name, low=1, high=240, nullable=False):
    require(isinstance(raw, list) and low <= len(raw) <= high,
            f"{name}: expected {low}..{high} entries")
    return [None if nullable and v is None else number(v, name) for v in raw]


def labels(raw, name, high=12):
    require(isinstance(raw, list) and 1 <= len(raw) <= high, f"{name}: expected 1..{high} labels")
    result = [string(v, name, 160) for v in raw]
    require(len(set(result)) == len(result), f"{name}: duplicate labels")
    return result


def schema(obj, required, optional=()):
    require(isinstance(obj, dict), "expected JSON object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    require(not missing and not extra, f"missing {sorted(missing)}, unsupported {sorted(extra)}")


def validate(spec):
    require(isinstance(spec, dict), "expected chart object")
    kind = spec.get("type")
    require(isinstance(kind, str) and kind in KINDS, "unsupported chart type")
    common = ("id", "type", "title", "unit", "source")
    extra = {
        "bar": ("categories", "series"), "stacked-bar": ("categories", "series"),
        "line": ("x", "x_label", "series"), "scatter": ("x", "x_label", "series"),
        "sparkline": ("x", "x_label", "series"), "area": ("x", "x_label", "series"),
        "pie": ("categories", "values"), "box": ("categories", "boxes"),
        "waterfall": ("categories", "deltas", "start"),
        "histogram": ("samples", "edges"), "heatmap": ("rows", "columns", "values"),
    }[kind]
    schema(spec, common + extra)
    require(isinstance(spec["id"], str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", spec["id"]),
            "id must be unique, start with a letter, and contain at most 64 ASCII identifier characters")
    for key in ("title", "unit", "source"):
        string(spec[key], key, 600 if key == "source" else 160)
    if kind == "pie":
        cats=labels(spec["categories"],"categories",4)
        data=values(spec["values"],"pie values",len(cats),len(cats))
        require(all(v>=0 for v in data) and sum(data)>0,"pie values must be nonnegative with a positive total")
        return
    if kind == "box":
        cats=labels(spec["categories"],"categories",12)
        require(isinstance(spec["boxes"],list) and len(spec["boxes"])==len(cats),"box count mismatch")
        for box in spec["boxes"]:
            stats=values(box,"five-number summary",5,5)
            require(all(a<=b for a,b in zip(stats,stats[1:])),"box statistics must be ordered min,Q1,median,Q3,max")
        return
    if kind == "waterfall":
        cats=labels(spec["categories"],"categories",12)
        start=number(spec["start"],"start")
        deltas=values(spec["deltas"],"deltas",len(cats),len(cats))
        total=start
        for delta in deltas:
            total=number(total+delta,"running total")
        return
    if kind == "histogram":
        edges = values(spec["edges"], "edges", 2, 25)
        samples = values(spec["samples"], "samples", 1, 10000)
        require(all(a < b for a,b in zip(edges, edges[1:])), "edges must strictly increase")
        require(all(edges[0] <= v <= edges[-1] for v in samples), "sample outside declared bins")
        require(all(math.isfinite(len(samples)/(b-a)) for a,b in zip(edges,edges[1:])),
                "bin width too small")
        return
    if kind == "heatmap":
        rows, cols = labels(spec["rows"], "rows", 16), labels(spec["columns"], "columns", 12)
        require(isinstance(spec["values"], list) and len(spec["values"]) == len(rows), "heatmap row count mismatch")
        matrix = [values(row, "heatmap row", len(cols), len(cols), True) for row in spec["values"]]
        require(any(v is not None for row in matrix for v in row), "heatmap has no observations")
        return
    if kind in ("bar", "stacked-bar"):
        xs = labels(spec["categories"], "categories")
    else:
        xs = values(spec["x"], "x", 2, 240)
        string(spec["x_label"], "x_label", 160)
        if kind != "scatter":
            require(all(a < b for a,b in zip(xs,xs[1:])), "line/sparkline x must strictly increase")
    ss = spec["series"]
    require(isinstance(ss, list) and 1 <= len(ss) <= (1 if kind in ("sparkline","area") else 4), "invalid series count")
    names = []
    observed = []
    for s in ss:
        schema(s, ("name", "values"))
        names.append(string(s["name"], "series name", 160))
        observed.extend(values(s["values"], "series values", len(xs), len(xs), True))
    require(len(set(names)) == len(names), "duplicate series names")
    require(any(v is not None for v in observed), "no observations")
    if kind == "stacked-bar":
        require(any(all(s["values"][i] is not None for s in ss) for i in range(len(xs))),
                "no complete stack; use grouped bars or supply all constituents")


def esc(s):
    return html.escape(str(s), quote=True)


def exact(v):
    return "—" if v is None else str(v)


def f(v):
    # Geometry, not data labels. Avoid negative zero and scientific SVG syntax.
    return format(0 if abs(v) < 0.000005 else v, ".5f").rstrip("0").rstrip(".") or "0"


def short(v, precision=4):
    return format(0 if v == 0 else v, f".{precision}g")


def interval(lo, hi, zero=False):
    if zero:
        lo, hi = min(0,lo), max(0,hi)
    if lo == hi:
        if zero:
            return 0, 1
        delta = max(abs(lo)*.05, 1e-9)
        lo, hi = lo-delta, hi+delta
    require(math.isfinite(hi-lo) and hi > lo, "invalid axis range")
    return lo, hi


def ticks(domain):
    lo,hi=domain
    mid=lo+(hi-lo)/2
    points=[lo,mid,hi]
    for p in range(4,9):
        names=[short(v,p) for v in points]
        if len(set(names))==len(names) and max(map(len,names))<=8:
            return list(zip(points,names))
    # Use explicit relative offset outside the plot only if caller converts data.
    raise ValueError("axis tick labels exceed small-chart budget; choose a clearer unit/offset")


def scale(domain, start, end):
    lo,hi=domain
    return lambda v: start+(v-lo)/(hi-lo)*(end-start)


def txt(x,y,s,anchor="start"):
    return f'<text x="{f(x)}" y="{f(y)}" text-anchor="{anchor}" font-size="12" fill="currentColor">{esc(s)}</text>'


def line(x1,y1,x2,y2,color="var(--chart-grid)",width=1, dash="none"):
    return (f'<line x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}" '
            f'stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>')


def rect(x,y,w,h,color,attributes=""):
    return (f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" '
            f'fill="{color}"{attributes}/>')


def color(i):
    return f"var(--chart-{i+1})"


def point(x,y,i,attrs):
    # Shape and dash distinctions in addition to hue.
    if i == 0:
        return f'<circle cx="{f(x)}" cy="{f(y)}" r="2.7" fill="{color(i)}"{attrs}/>'
    if i == 1:
        return rect(x-2.5,y-2.5,5,5,color(i),attrs)
    offsets = [(0,-3),(3,3),(-3,3)] if i == 2 else [(0,-3),(3,0),(0,3),(-3,0)]
    points = " ".join(f"{f(x+a)},{f(y+b)}" for a,b in offsets)
    return f'<polygon points="{points}" fill="{color(i)}"{attrs}/>'


def data_attr(key, value):
    return f' data-{key}="{esc(exact(value))}"'


def x_axis(domain, x, y, left=LEFT, right=RIGHT):
    out=[line(left,y,right,y,"var(--muted)")]
    for value,label in ticks(domain):
        pos=x(value)
        out.extend([line(pos,y,pos,y+4,"var(--muted)"),txt(pos,y+19,label,
                       "start" if value==domain[0] else "end" if value==domain[1] else "middle")])
    return out


def xy_axes(xd,yd,x,y,bottom=BOTTOM):
    out=x_axis(xd,x,bottom)
    for value,label in ticks(yd):
        pos=y(value)
        out.extend([line(LEFT,pos,RIGHT,pos),txt(LEFT-6,pos+4,label,"end")])
    return out


def compact_label(label,index,budget=20):
    named=f"#{index+1} {label}"
    width=sum(12 if ord(c)>255 else 7 for c in named)
    return named if width<=budget else f"#{index+1}"


def table(headers, rows, numeric=()):
    # Keep exact values in a native data table, with keyboard-scroll for wider tables.
    h=[]
    for i,s in enumerate(headers):
        cls=' class="num"' if i in numeric else ""
        h.append(f'<th scope="col"{cls}>{esc(s)}</th>')
    h="".join(h)
    # HTML data table: row key is text, numeric data never rounded.
    body=[]
    for row in rows:
        cells=[f'<th scope="row">{esc(exact(row[0]))}</th>']
        for i,v in enumerate(row[1:],1):
            cls=' class="num"' if i in numeric else ""
            cells.append(f'<td{cls}>{esc(exact(v))}</td>')
        body.append("<tr>"+"".join(cells)+"</tr>")
    return ('<div class="table-wrap scroll" tabindex="0" role="region" aria-label="Exact chart data, scroll horizontally if needed" '
            f'style="--table-min-width:{max(288, len(headers)*100)}px"><table class="report-table"><caption>精确数据 / Exact values</caption>'
            f'<thead><tr>{h}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def legend(ss, kind):
    if not ss:
        return ""
    symbols=("●","■","▲","◆")
    items=[]
    for i,s in enumerate(ss):
        mark=symbols[i] if kind in ("line","scatter","sparkline") else SERIES[i]
        items.append(f'<li><span class="chart-key chart-series-{i+1}">{mark}</span> {SERIES[i]} · {esc(s["name"])}</li>')
    return '<ul class="chart-legend" aria-label="Series legend">'+"".join(items)+"</ul>"


def bars(spec):
    ss=spec["series"]
    cats=spec["categories"]
    stacked=spec["type"]=="stacked-bar"
    complete=[all(s["values"][i] is not None for s in ss) for i in range(len(cats))]
    if stacked:
        lo=min(sum(min(0,s["values"][i]) for s in ss) for i in range(len(cats)) if complete[i])
        hi=max(sum(max(0,s["values"][i]) for s in ss) for i in range(len(cats)) if complete[i])
    else:
        valid=[v for s in ss for v in s["values"] if v is not None]
        lo,hi=min(valid),max(valid)
    domain=interval(lo,hi,True)
    left,right=30,270
    x=scale(domain,left,right)
    y=4
    marks=[]
    for i,cat in enumerate(cats):
        marks.append(txt(4,y+12,compact_label(cat,i,260)))
        y+=20
        if stacked:
            if not complete[i]:
                marks.append(txt(left,y+12,"—"))
            else:
                neg=pos=0
                for j,s in enumerate(ss):
                    v=s["values"][i]
                    a=pos if v>=0 else neg
                    b=a+v
                    if v>=0: pos=b
                    else: neg=b
                    attrs=data_attr("series",SERIES[j])+data_attr("index",i)+data_attr("value",v)
                    if v!=0:
                        marks.append(rect(min(x(a),x(b)),y,abs(x(b)-x(a)),13,color(j),attrs))
                if pos==neg==0:
                    marks.append(line(x(0),y,x(0),y+13,"currentColor",2))
            y+=22
        else:
            for j,s in enumerate(ss):
                v=s["values"][i]
                marks.append(txt(5,y+11,SERIES[j]))
                if v is None:
                    marks.append(txt(left,y+11,"—"))
                else:
                    attrs=data_attr("series",SERIES[j])+data_attr("index",i)+data_attr("value",v)
                    if v==0:
                        marks.append(rect(x(0)-.5,y,1,12,color(j),attrs))
                    else:
                        marks.append(rect(min(x(0),x(v)),y,abs(x(v)-x(0)),12,color(j),attrs))
                y+=17
            y+=6
    axis_y=y+1
    body=[line(x(0),24,x(0),axis_y,"var(--chart-grid)")]+marks+x_axis(domain,x,axis_y,left,right)
    rows=[[f"#{i+1} {cat}"]+[s["values"][i] for s in ss] for i,cat in enumerate(cats)]
    note=("正负分侧堆叠；每侧由零线起按图例顺序，任何缺失项使整组不绘制。"
          if stacked else "共享零基线；系列字母对应图例。— 表示缺失，零值为细线。")
    return axis_y+25, body, table(["分类"]+[s["name"] for s in ss],rows,range(1,len(ss)+1)),note


def xy(spec):
    xs=spec["x"]
    ss=spec["series"]
    valid=[v for s in ss for v in s["values"] if v is not None]
    xd,yd=interval(min(xs),max(xs)),interval(min(valid),max(valid),spec["type"]=="area")
    bottom=58 if spec["type"]=="sparkline" else BOTTOM
    x,y=scale(xd,LEFT,RIGHT),scale(yd,bottom,TOP)
    out=xy_axes(xd,yd,x,y,bottom)
    for j,s in enumerate(ss):
        coords=[]
        for i,(xx,yy) in enumerate(zip(xs,s["values"])):
            if yy is None:
                coords.append(None)
            else:
                coords.append((x(xx),y(yy)))
        if spec["type"]=="area":
            # Close each contiguous observed segment to the zero baseline.
            # Missing observations break the fill exactly as they break lines.
            segment=[]
            for coord in coords+[None]:
                if coord is not None:
                    segment.append(coord)
                elif segment:
                    start_x,end_x=segment[0][0],segment[-1][0]
                    area="M"+f(start_x)+" "+f(y(0))+" "+" ".join("L"+f(a)+" "+f(b) for a,b in segment)+" L"+f(end_x)+" "+f(y(0))+" Z"
                    out.append(f'<path d="{area}" fill="{color(j)}" fill-opacity=".18" stroke="{color(j)}" stroke-width=".4"/>')
                    segment=[]
        if spec["type"]!="scatter":
            path=[]
            move=True
            for xyv in coords:
                if xyv is None:
                    move=True
                    continue
                path.append(("M" if move else "L")+f(xyv[0])+" "+f(xyv[1]))
                move=False
            if path:
                out.append(f'<path d="{" ".join(path)}" fill="none" stroke="{color(j)}" stroke-width="1.8" stroke-dasharray="{DASH[j]}"/>')
        for i,coord in enumerate(coords):
            if coord is not None:
                out.append(point(*coord,j,data_attr("series",SERIES[j])+data_attr("index",i)+data_attr("x",xs[i])+data_attr("value",s["values"][i])))
    rows=[[xx]+[s["values"][i] for s in ss] for i,xx in enumerate(xs)]
    note="横轴："+spec["x_label"]+"；真实数值间距，— 表示缺失。"
    if spec["type"]!="scatter":
        note+="缺失点不连线。"
    if spec["type"]=="sparkline":
        note+="单序列趋势，保留坐标范围，不与其他尺度直接比较。"
    if spec["type"]=="area":
        note+="面积以零为基线；缺失值断开填充；单系列，不做堆叠。"
    return bottom+27,out,table([spec["x_label"]]+[s["name"] for s in ss],rows,range(1,len(ss)+1)),note


def histogram(spec):
    from bisect import bisect_right
    edges=spec["edges"]
    counts=[0]*(len(edges)-1)
    for v in spec["samples"]:
        counts[min(bisect_right(edges,v)-1,len(counts)-1)]+=1
    density=[n/(b-a) for n,a,b in zip(counts,edges,edges[1:])]
    xd=(edges[0],edges[-1])
    yd=interval(0,max(density),True)
    x,y=scale(xd,LEFT,RIGHT),scale(yd,BOTTOM,TOP)
    out=xy_axes(xd,yd,x,y)
    for i,(a,b,n,d) in enumerate(zip(edges,edges[1:],counts,density)):
        out.append(rect(x(a),y(d),x(b)-x(a),BOTTOM-y(d),color(0),
                        ' stroke="var(--ground)" stroke-width=".5"'+data_attr("index",i)+data_attr("count",n)))
    rows=[[f"[{a}, {b}{']' if i==len(counts)-1 else ')'}",n,repr(d)] for i,(a,b,n,d) in enumerate(zip(edges,edges[1:],counts,density))]
    note=f"样本数 {len(spec['samples'])}；横轴单位 {spec['unit']}，纵轴为频数密度（count / bin width）；面积与频数成正比。左闭右开，最后箱含右端点。"
    return BOTTOM+27,out,table(["区间","频数","频数密度"],rows,(1,2)),note


def heatmap(spec):
    matrix=spec["values"]
    rows,cols=spec["rows"],spec["columns"]
    observed=[v for row in matrix for v in row if v is not None]
    lo,hi=min(observed),max(observed)
    left=38
    cell=min(22,(RIGHT-left)/len(cols))
    require(cell>=14,"too many heatmap columns")
    out=[]
    for j in range(len(cols)):
        out.append(txt(left+cell*(j+.5),15,str(j+1),"middle"))
    for i,row in enumerate(matrix):
        top=22+i*cell
        out.append(txt(28,top+cell*.5+4,str(i+1),"end"))
        for j,v in enumerate(row):
            attrs=data_attr("row",i)+data_attr("column",j)+data_attr("value",v)
            if v is None:
                out.append(rect(left+j*cell+1,top+1,cell-2,cell-2,"none",' stroke="var(--muted)" stroke-width=".6" stroke-dasharray="2 2"'+attrs))
            else:
                opacity=.6 if lo==hi else .14+.78*(v-lo)/(hi-lo)
                out.append(rect(left+j*cell+1,top+1,cell-2,cell-2,color(0),f' fill-opacity="{f(opacity)}"'+attrs))
    data=[[f"{i+1} · {r}"]+matrix[i] for i,r in enumerate(rows)]
    note=f"统一数值尺度 {exact(lo)} – {exact(hi)} {spec['unit']}；填充强度越高表示数值越大，虚线空框表示缺失。行列编号对应下方精确数据。"
    if lo==hi:
        note+="所有已观测值相同。"
    return 28+len(rows)*cell,out,table(["行 / 列"]+[f"{i+1} · {v}" for i,v in enumerate(cols)],data,range(1,len(cols)+1)),note


def pie(spec):
    cats,data=spec["categories"],spec["values"]
    total=sum(data)
    cx,cy,r=86,86,65
    marks=[]
    angle=-math.pi/2
    for i,value in enumerate(data):
        if value:
            part=value/total
            end=angle+2*math.pi*part
            attrs=data_attr("index",i)+data_attr("value",value)
            if part==1:
                marks.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color(i)}"{attrs}/>')
            else:
                a=(cx+r*math.cos(angle),cy+r*math.sin(angle))
                b=(cx+r*math.cos(end),cy+r*math.sin(end))
                d=f'M {cx} {cy} L {f(a[0])} {f(a[1])} A {r} {r} 0 {1 if part>.5 else 0} 1 {f(b[0])} {f(b[1])} Z'
                marks.append(f'<path d="{d}" fill="{color(i)}" stroke="var(--ground)" stroke-width="1"{attrs}/>')
            angle=end
        marks.append(rect(168,22+i*34,12,12,color(i)))
        marks.append(txt(186,33+i*34,f'#{i+1} {short(100*value/total)}%'))
    rows=[[f"#{i+1} {cat}",v,repr(100*v/total)] for i,(cat,v) in enumerate(zip(cats,data))]
    return 172,marks,table(["分类","数值","比例 (%)"],rows,(1,2)),"非负构成；扇形按原始数值占总量比例绘制，零值仅在表中保留。"


def boxplot(spec):
    cats,boxes=spec["categories"],spec["boxes"]
    domain=interval(min(b[0] for b in boxes),max(b[-1] for b in boxes))
    x=scale(domain,30,270)
    body=[]
    for i,(cat,stats) in enumerate(zip(cats,boxes)):
        low,q1,median,q3,high=stats
        y=34+i*38
        body.extend([txt(4,y-12,compact_label(cat,i,260)),line(x(low),y,x(high),y,"var(--muted)",1.5),
            line(x(low),y-6,x(low),y+6,"var(--muted)"),line(x(high),y-6,x(high),y+6,"var(--muted)"),
            rect(x(q1),y-7,max(.5,x(q3)-x(q1)),14,color(0),' fill-opacity=".35"'+data_attr("index",i)+data_attr("value",median)),
            line(x(median),y-8,x(median),y+8,"currentColor",2)])
    end=34+len(cats)*38-17
    rows=[[f"#{i+1} {cat}"]+stats for i,(cat,stats) in enumerate(zip(cats,boxes))]
    return end+25,body+x_axis(domain,x,end,30,270),table(["分类","Min","Q1","Median","Q3","Max"],rows,(1,2,3,4,5)),"输入为明确的五数概括；不从样本自动计算分位数、不推断离群值。"


def waterfall(spec):
    cats,deltas=spec["categories"],spec["deltas"]
    total=spec["start"]
    changes=[]
    for delta in deltas:
        changes.append((total,total+delta))
        total+=delta
    domain=interval(min([0,spec["start"]]+[v for pair in changes for v in pair]),
                    max([0,spec["start"]]+[v for pair in changes for v in pair]),True)
    x=scale(domain,30,270)
    end=38+len(cats)*38-12
    body=[line(x(0),20,x(0),end,"var(--chart-grid)")]
    for i,(cat,(a,b),delta) in enumerate(zip(cats,changes,deltas)):
        y=29+i*38
        body.append(txt(4,y-10,compact_label(cat,i,260)))
        body.append(rect(min(x(a),x(b)),y,max(.5,abs(x(a)-x(b))),13,color(0 if delta>=0 else 2),
                         data_attr("index",i)+data_attr("value",delta)))
        if i+1<len(cats):
            body.append(line(x(b),y+13,x(b),y+38,"var(--muted)",1,"3 2"))
    rows=[[f"#{i+1} {cat}",delta,a,b] for i,(cat,delta,(a,b)) in enumerate(zip(cats,deltas,changes))]
    note=f"起始值 {exact(spec['start'])}，最终值 {exact(total)}；每段从上一步累计值起算，蓝绿与紫色分别表示增减。"
    return end+25,body+x_axis(domain,x,end,30,270),table(["步骤","变化","起始","累计"],rows,(1,2,3)),note


def render(spec):
    validate(spec)
    kind=spec["type"]
    if kind in ("bar","stacked-bar"):
        h,body,data,note=bars(spec)
    elif kind in ("line","scatter","sparkline","area"):
        h,body,data,note=xy(spec)
    elif kind == "pie":
        h,body,data,note=pie(spec)
    elif kind == "box":
        h,body,data,note=boxplot(spec)
    elif kind == "waterfall":
        h,body,data,note=waterfall(spec)
    elif kind=="histogram":
        h,body,data,note=histogram(spec)
    else:
        h,body,data,note=heatmap(spec)
    ident=spec["id"]
    payload=esc(json.dumps(spec,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False))
    title=esc(spec["title"])
    description=esc(note+" 精确数值见图后数据表。")
    svg=(f'<svg class="data-chart" data-chart-type="{kind}" id="{ident}-plot" xmlns="http://www.w3.org/2000/svg" '
         f'viewBox="0 0 {WIDTH} {f(h)}" role="img" aria-labelledby="{ident}-title {ident}-desc">'
         f'<title id="{ident}-title">{title}</title><desc id="{ident}-desc">{description}</desc>'
         +"".join(body)+"</svg>")
    return (f'<figure class="report-chart" data-chart-spec="{payload}" id="{ident}">'
            f'<h3>{title} <span class="muted">({esc(spec["unit"])})</span></h3>'
            +legend(spec.get("series"),kind)+svg+
            f'<figcaption>{esc(note)}<br/>来源：{esc(spec["source"])}</figcaption>'
            f'<details><summary>查看精确数据</summary>{data}</details></figure>')


class ChartParser(HTMLParser):
    """Bind generated data, marks, legend and fallback table to the same source."""
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source=source
        self.offsets=[0]+[m.end() for m in re.finditer("\n",source)]
        self.active=None
        self.ids=set()
        self.issues=[]
        self.count=0

    def pos(self):
        line,col=self.getpos()
        return self.offsets[line-1]+col

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        classes=a.get("class","").split()
        if tag=="figure" and ("report-chart" in classes or "data-chart-spec" in a):
            if self.active:
                self.issues.append("nested chart figures are unsupported")
                return
            self.active=(self.pos(),a)
        if tag=="svg" and ("data-chart" in classes or "data-chart-type" in a) and not self.active:
            self.issues.append("data chart SVG is outside a generated figure")

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)

    def handle_endtag(self,tag):
        if tag!="figure" or not self.active:
            return
        start,a=self.active
        self.active=None
        self.count+=1
        ident=a.get("id","chart")
        try:
            require(ident not in self.ids,"duplicate chart id")
            self.ids.add(ident)
            spec=parse(a.get("data-chart-spec",""))
            expected=render(spec)
            end=self.source.find(">",self.pos())+1
            require(self.source[start:end]==expected,"chart does not match deterministic rendering of embedded data")
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            self.issues.append(f"{ident}: {exc}")


def verify_charts(source):
    p=ChartParser(source)
    p.feed(source)
    p.close()
    if p.active:
        p.issues.append("unclosed data chart figure")
    return p.count,p.issues


def source_issues(source):
    _,issues=verify_charts(source)
    return [{"severity":"error","code":"chart-data-integrity","where":"document","detail":s} for s in issues]


def render_many(value):
    specs=value if isinstance(value,list) else [value]
    require(1<=len(specs)<=40,"expected 1..40 charts")
    seen=set()
    figures=[]
    for spec in specs:
        figure=render(spec)
        require(spec["id"] not in seen,"duplicate chart id")
        seen.add(spec["id"])
        figures.append(figure)
    return "\n".join(figures)+"\n"


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",nargs="?",type=Path)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--check",type=Path)
    args=ap.parse_args()
    try:
        if args.check:
            require(not args.input and not args.out,"--check is exclusive with rendering")
            count,issues=verify_charts(args.check.read_text(encoding="utf-8"))
            print(json.dumps({"charts":count,"issues":issues},ensure_ascii=False))
            return 1 if issues or not count else 0
        require(args.input is not None and args.out is not None,"input and --out required")
        require(args.input.resolve()!=args.out.resolve(),"input and output must differ")
        result=render_many(parse(args.input.read_text(encoding="utf-8")))
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(result,encoding="utf-8")
        return 0
    except (ValueError,TypeError,KeyError,OSError,OverflowError) as exc:
        ap.error(str(exc))


if __name__=="__main__":
    raise SystemExit(main())
