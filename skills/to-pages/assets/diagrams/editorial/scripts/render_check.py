#!/usr/bin/env python3
"""Check rendered static inline diagrams without resizing them to their viewBox."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path

CHECK = r'''minFont => {
  const issues = [], diagrams = [];
  const add = (severity, code, where, detail) => issues.push({severity, code, where, detail});
  const rect = e => e.getBoundingClientRect();
  const name = e => e.id || e.tagName + (e.textContent ? ':' + e.textContent.trim().slice(0, 40) : '');
  const visible = e => { const b = rect(e), s = getComputedStyle(e); return b.width > 0 && b.height > 0 && s.visibility === 'visible' && s.display !== 'none'; };
  const cumulativeOpacity = e => {
    let opacity=1;
    for(let a=e;a;a=a.parentElement) opacity*=Number(getComputedStyle(a).opacity);
    return opacity;
  };
  const contains = (a,b,p=1) => a.left-p<=b.left && a.right+p>=b.right && a.top-p<=b.top && a.bottom+p>=b.bottom;
  const overlap = (a,b) => Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top));
  const color = s => {
    if (s === 'transparent' || s === 'none') return [0,0,0,0];
    const m = /^rgba?\(([^)]+)\)$/.exec(s);
    if (!m) return null;
    const n = m[1].split(',').map(Number);
    return n.length>=3 && n.every(Number.isFinite) ? [n[0],n[1],n[2],n[3]??1] : null;
  };
  const blend = (f,b,a=1) => {
    if (!f || !b) return null;
    const k=f[3]*a;
    return [0,1,2].map(i=>f[i]*k+b[i]*(1-k)).concat(1);
  };
  const luminance = c => c.slice(0,3).map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
  const contrast = (a,b) => (Math.max(luminance(a),luminance(b))+.05)/(Math.min(luminance(a),luminance(b))+.05);
  const ids = new Map();
  for (const el of document.querySelectorAll('[id]')) {
    if (ids.has(el.id)) add('error','duplicate-id',el.id,'ID is not unique in the document');
    ids.set(el.id,el);
  }
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth+1)
    add('error','page-overflow','document',`${document.documentElement.scrollWidth} > ${document.documentElement.clientWidth}`);
  // Use an isolated shadow tree to normalize native path data without page CSS.
  const probeHost=document.createElement('div');
  probeHost.style.cssText='position:fixed;visibility:hidden;pointer-events:none;width:0;height:0;overflow:hidden';
  const probeRoot=probeHost.attachShadow({mode:'closed'});
  const probeSvg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const probePath=document.createElementNS(probeSvg.namespaceURI,'path');
  probeSvg.append(probePath); probeRoot.append(probeSvg); document.body.append(probeHost);
  const fragment=v=>/^url\(\s*["']?(?:[^#"'()]*?)#([^"'()]+)["']?\s*\)$/.exec(v||'')?.[1];
  const nativeStroke=e=>{
    const stroke=(e.getAttribute('stroke')||'').trim().toLowerCase();
    const width=e.getAttribute('stroke-width');
    return stroke && !['none','transparent'].includes(stroke) &&
      !(width!==null && Number(width.trim())===0);
  };
  const geometryTransformUncertain=e=>{
    for(let a=e;a && a.localName!=='svg';a=a.parentElement) {
      const raw=(a.getAttribute('transform')||'').trim();
      const computed=getComputedStyle(a);
      // The static checker understands only a single native translate().
      if(raw && !/^translate\(\s*[-+.\deE]+(?:[\s,]+[-+.\deE]+)?\s*\)$/.test(raw)) return true;
      if(computed.translate!=='none' || computed.rotate!=='none' || computed.scale!=='none') return true;
      if(!raw && computed.transform!=='none') return true;
      if(raw) {
        const t=a.transform?.baseVal;
        if(!t || t.numberOfItems!==1 || computed.transform==='none') return true;
        const expected=t.getItem(0).matrix, actual=new DOMMatrixReadOnly(computed.transform);
        if(['a','b','c','d','e','f'].some(k=>Math.abs(actual[k]-expected[k])>0.001)) return true;
      }
    }
    return false;
  };
  const svgs = [...document.querySelectorAll('svg')].filter(s=>!s.parentElement.closest('svg') && s.getAttribute('aria-hidden')!=='true');
  for (const [index,svg] of svgs.entries()) {
    const where = svg.id || `svg[${index+1}]`, bounds = rect(svg);
    if (!visible(svg)) { add('warning','hidden-svg',where,'Not visible in this viewport; not checked'); continue; }
    const vb=svg.viewBox.baseVal;
    if (!(vb.width>0 && vb.height>0)) add('error','viewbox',where,'Missing positive viewBox');
    const allTexts=[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs,marker,symbol,pattern,clipPath,mask') && t.textContent.trim());
    const texts=allTexts.filter(visible);
    for(const t of allTexts) {
      if(!visible(t) || cumulativeOpacity(t)===0)
        add('error','invisible-text',where+'/'+name(t),'Nonempty text is hidden or fully transparent');
    }
    if (!texts.length) add('warning','no-visible-text',where,'No visible labels; check whether this is an engineering diagram');
    const plates=[...svg.querySelectorAll('rect')].filter(t=>!t.closest('defs,marker,symbol,pattern,clipPath,mask') && visible(t));
    let paper=[255,255,255,1];
    const ancestors=[];
    for(let e=svg;e;e=e.parentElement) ancestors.unshift(e);
    for(const e of ancestors) paper=blend(color(getComputedStyle(e).backgroundColor),paper);
    const svgResult={where, width:Math.round(bounds.width), height:Math.round(bounds.height), text_count:texts.length, colors:[]};
    diagrams.push(svgResult);
    for (const [i,t] of texts.entries()) {
      const b=rect(t), s=getComputedStyle(t), matrix=t.getScreenCTM();
      const pos=`${where}/${name(t)}`;
      if (!contains(bounds,b)) add('error','text-clipped',pos,'Text extends beyond the SVG viewport');
      if (matrix) {
        const size=parseFloat(s.fontSize)*Math.min(Math.hypot(matrix.a,matrix.b),Math.hypot(matrix.c,matrix.d));
        if(size+0.05<minFont) add('error','small-text',pos,`${size.toFixed(1)} CSS px < ${minFont}`);
      }
      const node=t.closest('[data-role="node"]');
      const outline=node?.querySelector('rect');
      if(outline && !contains(rect(outline),b,0.5)) add('error','node-text-overflow',pos,'Text outside its node rectangle');
      for(const other of texts.slice(0,i)) {
        const ob=rect(other), a=overlap(b,ob);
        if(a>4 && a>0.12*Math.min(b.width*b.height,ob.width*ob.height))
          add('error','text-overlap',pos,`Overlaps ${name(other)}`);
      }
      // Conservative flat-paint estimate: preceding rectangles enclosing the entire text box.
      let bg=paper;
      for(const plate of plates) {
        if(!(plate.compareDocumentPosition(t)&Node.DOCUMENT_POSITION_FOLLOWING) || !contains(rect(plate),b)) continue;
        const p=getComputedStyle(plate);
        bg=blend(color(p.fill),bg,Number(p.fillOpacity)*Number(p.opacity));
      }
      const alpha=cumulativeOpacity(t);
      if(alpha>0 && alpha<Number(s.opacity))
        add('warning','group-opacity',pos,'Ancestor opacity changes contrast; review rendered text');
      const fg=blend(color(s.fill),bg,Number(s.fillOpacity)*alpha);
      svgResult.colors.push([s.fill,bg?.map(Math.round)]);
      if(fg && bg) {
        const ratio=contrast(fg,bg);
        if(ratio<4.5) add('error','low-contrast',pos,`${ratio.toFixed(2)} < 4.5 (flat paint estimate)`);
      } else add('warning','contrast-unknown',pos,'Paint not resolvable as flat RGB');
    }
    for(const e of svg.querySelectorAll('rect,circle,ellipse,path,line,polyline,polygon')) {
      if(e.closest('defs,marker,symbol,pattern,clipPath,mask')) continue;
      const b=rect(e), s=getComputedStyle(e);
      if(e.localName==='rect' && s.stroke!=='none' && parseFloat(s.strokeWidth)>0 &&
         !nativeStroke(e))
        add('warning','geometry-css-stroke',where+'/'+name(e),'Rendered stroke is active but native stroke/width is absent or disables it; static node routing coverage is incomplete');
      if(e.localName==='rect') {
        const changed=['x','y','width','height'].some(k=>{
          const native=e[k]?.baseVal?.value, computed=s.getPropertyValue(k);
          const match=/^([-+.\deE]+)px$/.exec(computed);
          return match ? Number.isFinite(native) && Math.abs(Number(match[1])-native)>0.01 :
            computed!=='auto' && computed!=='0' && !e.hasAttribute(k);
        });
        if(changed) add('warning','geometry-css-position',where+'/'+name(e),'Rendered rect geometry differs from native attributes');
      }
      if((e.localName==='rect'||e.localName==='path'||e.localName==='line') && geometryTransformUncertain(e))
        add('warning','geometry-transform',where+'/'+name(e),'Static routing does not cover this CSS or non-translate transform');
      if(s.visibility==='visible' && s.display!=='none' && (b.width>0 || b.height>0) && !contains(bounds,b))
        add('error','shape-clipped',`${where}/${name(e)}`,'Shape extends beyond the SVG viewport');
    }
    const nodes=[...svg.querySelectorAll('[data-role="node"]')].filter(visible);
    for(const [i,node] of nodes.entries()) {
      const plate=node.querySelector('rect');
      if(!plate) continue;
      for(const other of nodes.slice(0,i)) {
        const otherPlate=other.querySelector('rect');
        if(otherPlate && !node.contains(other) && !other.contains(node) && overlap(rect(plate),rect(otherPlate))>4)
          add('error','node-overlap',`${where}/${name(node)}`,`Overlaps ${name(other)}`);
      }
    }
    for(const e of svg.querySelectorAll('path,line,polyline,polygon')) {
      if(e.closest('defs,marker,symbol,pattern,clipPath,mask')) continue;
      for(const prop of ['markerStart','markerMid','markerEnd']) {
        const v=getComputedStyle(e)[prop];
        if(!v || v==='none') continue;
        const id=fragment(v), target=id&&document.getElementById(id);
        const attr=prop.replace(/[A-Z]/g,x=>'-'+x.toLowerCase());
        const raw=e.getAttribute(attr);
        if(!id || fragment(raw)!==id || prop==='markerMid' || !['path','line'].includes(e.localName))
          add('warning','geometry-css-marker',where+'/'+name(e),'Rendered marker is not covered by the static native start/end path/line checker');
        if(!target || target.localName!=='marker' || !svg.contains(target)) add('error','marker-reference',`${where}/${name(e)}`,v);
        if(e.localName==='path') {
          probePath.setAttribute('d',e.getAttribute('d')||'');
          if(getComputedStyle(probePath).d!==getComputedStyle(e).d)
            add('warning','geometry-css-path',where+'/'+name(e),'Rendered path differs from native d attribute; routing coverage is incomplete');
        }
      }
    }
    for(let e=svg.parentElement;e && e!==document.body;e=e.parentElement) {
      const style=getComputedStyle(e), b=rect(e);
      if(style.overflowX==='hidden'||style.overflowX==='clip') {
        if(bounds.left<b.left-1 || bounds.right>b.right+1) add('error','ancestor-clipping',where,name(e));
      } else if(['auto','scroll'].includes(style.overflowX) && e.scrollWidth>e.clientWidth+1) {
        add('warning','local-scroll',where,'Requires horizontal scrolling; review necessity');
      }
      if(['hidden','clip'].includes(style.overflowY) && (bounds.top<b.top-1||bounds.bottom>b.bottom+1)) add('error','ancestor-clipping',where,name(e));
    }
  }
  probeHost.remove();
  if(!diagrams.length) add('error','no-diagrams','document','No visible non-decorative inline SVG');
  return {diagrams,issues,svg_count:svgs.length};
}'''


def check(source, output, chromium=None, min_font=12, theme_attribute=None, *,
          viewports=(1440, 390), report_probe=None, source_probe=None, jobs=2):
    if type(jobs) is not int or not 1 <= jobs <= 4:
        raise ValueError("jobs must be between 1 and 4")
    output.mkdir(parents=True, exist_ok=True)
    source_bytes = source.read_bytes()
    html = source_bytes.decode("utf-8")
    source_issues = source_probe(html) if source_probe else []
    result = {"source": str(source), "sha256": hashlib.sha256(source_bytes).hexdigest(), "runs": [], "source_issues": source_issues, "limitations": [
        "Self-contained inline HTML only; scripts disabled, external resources blocked; host JS theme behavior not exercised.",
        "Contrast estimates flat text/rect paint only; gradients, paths behind text, masks, transforms and group compositing require visual review.",
        "Text/shape boxes, marked node rectangles and marker references checked; connector routing and engineering meaning still require existing geometry and source review.",
        "Screenshots are page-sized, local scroll content may extend outside screenshot.",
        "Report probes inspect visible table text and structural layout; closed details and print/assistive-device behavior require separate review."
    ]}
    async def capture():
        from playwright.async_api import async_playwright
        semaphore = asyncio.Semaphore(jobs)
        async with async_playwright() as p:
            browser = await p.chromium.launch(**({"executable_path": chromium} if chromium else {}))
            async def inspect(width, theme):
                async with semaphore:
                    context = await browser.new_context(viewport={"width":width,"height":900},
                                                        color_scheme=theme, java_script_enabled=False)
                    try:
                        blocked = set()
                        async def route_request(route):
                            url = route.request.url
                            if url.startswith("data:"):
                                await route.continue_()
                            else:
                                blocked.add(url)
                                await route.abort()
                        await context.route("**/*", route_request)
                        page = await context.new_page()
                        await page.set_content(html, wait_until="load", timeout=15000)
                        if theme_attribute:
                            await page.evaluate("([k,v])=>document.documentElement.setAttribute(k,v)", [theme_attribute,theme])
                        await page.evaluate("document.fonts.ready")
                        run = await page.evaluate(CHECK, min_font)
                        if report_probe is not None:
                            if run["svg_count"] == 0:
                                run["issues"] = [i for i in run["issues"] if i["code"] != "no-diagrams"]
                            report = await page.evaluate(report_probe)
                            run["issues"].extend(report.pop("issues"))
                            run["report"] = report
                        if blocked:
                            run["issues"].append({"severity":"warning","code":"blocked-resources","where":"document","detail":f"{len(blocked)} external resource request(s) blocked; cannot establish complete rendering"})
                        screenshot = f"{width}-{theme}.png"
                        await page.screenshot(path=output/screenshot, full_page=True, timeout=15000)
                        return {"width":width,"theme":theme,"screenshot":screenshot,**run}
                    finally:
                        await context.close()
            tasks = [asyncio.create_task(inspect(width,theme)) for width in viewports
                     for theme in ("light","dark")]
            try:
                # gather preserves input order, including light/dark pairings.
                return await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await browser.close()

    result["runs"] = asyncio.run(capture())
    for a,b in zip(result["runs"][::2],result["runs"][1::2]):
        if report_probe is not None and a["report"]["theme_paint"] == b["report"]["theme_paint"]:
            b["issues"].append({"severity":"warning","code":"report-theme-unchanged","where":"document","detail":"Report foreground and background did not change across themes"})
        light = {x["where"]: x for x in a["diagrams"]}
        for y in b["diagrams"]:
            if y["where"] in light and light[y["where"]]["colors"] == y["colors"]:
                b["issues"].append({"severity":"warning","code":"theme-unchanged","where":y["where"],"detail":"Text/flat background unchanged across themes; inspect host/theme mapping"})
    result["errors"] = sum(i["severity"]=="error" for r in result["runs"] for i in r["issues"]) + sum(i["severity"]=="error" for i in source_issues)
    result["warnings"] = sum(i["severity"]=="warning" for r in result["runs"] for i in r["issues"]) + sum(i["severity"]=="warning" for i in source_issues)
    result["status"] = "fail" if result["errors"] else "unverified" if any(i["code"]=="blocked-resources" for r in result["runs"] for i in r["issues"]) else "review" if result["warnings"] else "pass"
    (output/"render.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
    return result


def main(*, viewports=(1440, 390), report_probe=None, source_probe=None, description=None, focused_viewports=None):
    from render_evidence import EvidenceCache
    parser = argparse.ArgumentParser(description=description or __doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--chromium",help="Optional locally installed Chromium executable")
    parser.add_argument("--min-font",type=float,default=12)
    parser.add_argument("--theme-attribute",help="Optional root attribute for host theme, e.g. data-theme")
    parser.add_argument("--reuse-evidence",action="store_true",
                        help="Reuse complete prior evidence for identical input and matching local environment; not a fresh browser check")
    parser.add_argument("--jobs",type=int,choices=range(1,5),default=2,
                        help="Concurrent isolated viewport checks (1=sequential; same coverage)")
    if focused_viewports is not None:
        parser.add_argument("--profile",choices=("full","focused"),default="full",
                            help="Full existing matrix or focused desktop/mobile in both themes")
    args = parser.parse_args()
    if focused_viewports is not None and args.profile=="focused":
        viewports=focused_viewports
    if not args.source.is_file() or not 0 < args.min_font <= 100:
        parser.error("source must be a file and min-font must be in (0,100]")
    reused = False
    try:
        cache = EvidenceCache(args.source, args.chromium, args.min_font,
                              args.theme_attribute, viewports,
                              report_probe, source_probe,
                              Path(__file__), enabled=args.reuse_evidence)
        result = cache.restore(args.out)
        if result is not None:
            reused = True
        else:
            result = check(args.source,args.out,args.chromium,args.min_font,args.theme_attribute,
                           viewports=viewports, report_probe=report_probe, source_probe=source_probe, jobs=args.jobs)
            cache.store(result, args.out)
    except Exception as exc:
        failed = {"status":"unverified","reason":str(exc)}
        try:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out/"render.json").write_text(json.dumps(failed,ensure_ascii=False)+"\n",encoding="utf-8")
        except OSError:
            pass
        print(json.dumps(failed,ensure_ascii=False))
        return 2
    receipt = {k:result[k] for k in ("status","errors","warnings")}
    if args.reuse_evidence:
        receipt["evidence"] = "reused" if reused else "fresh"
    print(json.dumps(receipt,ensure_ascii=False))
    return {"pass": 0, "fail": 1, "unverified": 2, "review": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
