#!/usr/bin/env python3
"""Check a static report at desktop, tablet and phone widths in both themes."""
import sys
from pathlib import Path

# Share the existing browser lifecycle, screenshot capture and SVG checks.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assets/diagrams/editorial/scripts"))
from render_check import main

REPORT = r'''() => {
  const issues=[], tables=[];
  const add=(severity,code,where,detail)=>issues.push({severity,code,where,detail});
  const root=document.querySelector('main.report') || document.querySelector('main') || document.body;
  const canonical=root.classList.contains('report');
  const bounds=e=>e.getBoundingClientRect();
  const visible=e=>{const r=bounds(e),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility==='visible'&&s.display!=='none'};
  const px=v=>Number.parseFloat(v)||0;
  const textRects=cell=>{
    const walker=document.createTreeWalker(cell,NodeFilter.SHOW_TEXT);
    const found=[];
    for(let n=walker.nextNode();n;n=walker.nextNode()){
      if(!n.textContent.trim() || !n.parentElement || !visible(n.parentElement)) continue;
      const start=n.textContent.search(/\S/), end=n.textContent.trimEnd().length;
      const range=document.createRange(); range.setStart(n,start); range.setEnd(n,end);
      for(const r of range.getClientRects()){
        if(r.width>0&&r.height>0)found.push({rect:r,font:px(getComputedStyle(n.parentElement).fontSize)});
      }
    }
    return found;
  };
  for(const [index,table] of [...root.querySelectorAll('table')].entries()){
    const where='table['+(index+1)+']';
    if(!visible(table)){
      if(!table.closest('details:not([open])')) add('warning','hidden-table',where,'Table is not visible in this viewport');
      continue;
    }
    const b=bounds(table), rows=[...table.rows], wrap=table.closest('.table-wrap');
    const needsScroll=wrap && wrap.scrollWidth>wrap.clientWidth+1;
    const explicitScroll=wrap && wrap.classList.contains('scroll') &&
      ['auto','scroll'].includes(getComputedStyle(wrap).overflowX);
    if(needsScroll && !explicitScroll)
      add('error','table-unplanned-overflow',where,'Table exceeds its wrapper without an explicit scroll policy');
    if(needsScroll && explicitScroll){
      if(wrap.tabIndex<0 || wrap.getAttribute('role')!=='region' || !wrap.getAttribute('aria-label'))
        add('error','table-scroll-access',where,'Scrollable comparison needs a focusable named region');
      const old=wrap.scrollLeft;
      wrap.scrollLeft=wrap.scrollWidth;
      if(Math.abs(wrap.scrollLeft)<1 || bounds(table).right>bounds(wrap).right+2)
        add('error','table-scroll-incomplete',where,'Cannot reach the final column');
      wrap.scrollLeft=old;
    }
    if(!needsScroll && (b.left<bounds(root).left-2 || b.right>bounds(root).right+2))
      add('error','table-outside-report',where,'Table exceeds the report content width');
    for(let a=table.parentElement;a&&a!==root;a=a.parentElement){
      if(['hidden','clip'].includes(getComputedStyle(a).overflowX) &&
         (b.left<bounds(a).left-2 || b.right>bounds(a).right+2))
        add('error','table-clipped',where,'An ancestor clips the table');
    }
    if(!table.tHead || !table.querySelector('th[scope="col"]'))
      add('warning','table-headers',where,'Use semantic column headers for comparison');
    let smallest=null, maxLines=0, maxRowHeight=0, maxBaselineSpread=0;
    for(const [ri,row] of rows.entries()){
      const firstTops=[];
      maxRowHeight=Math.max(maxRowHeight,bounds(row).height);
      for(const [ci,cell] of [...row.cells].entries()){
        if(!visible(cell))continue;
        const at=where+'/row['+(ri+1)+']/cell['+(ci+1)+']';
        const cr=bounds(cell), s=getComputedStyle(cell), rects=textRects(cell);
        if(canonical && s.verticalAlign!=='top')
          add('error','table-cell-align',at,'Canonical editorial cells must align at top');
        if(!rects.length)continue;
        const left=cr.left+px(s.paddingLeft)+px(s.borderLeftWidth);
        const right=cr.right-px(s.paddingRight)-px(s.borderRightWidth);
        const top=cr.top+px(s.paddingTop)+px(s.borderTopWidth);
        const bottom=cr.bottom-px(s.paddingBottom)-px(s.borderBottomWidth);
        for(const {rect:r,font} of rects){
          smallest=smallest===null?font:Math.min(smallest,font);
          if(font<13) add('error','table-small-text',at,'Rendered text is '+font+' CSS px (minimum 13)');
          if(r.left<left-2 || r.right>right+2 || r.top<top-2 || r.bottom>bottom+2)
            add('error','table-text-overflow',at,'A text run exceeds the cell content box');
        }
        const first=Math.min(...rects.map(r=>r.rect.top));
        if(cell.rowSpan===1) firstTops.push(first);
        const lines=new Set(rects.map(r=>Math.round(r.rect.top/3)));
        maxLines=Math.max(maxLines,lines.size);
        if(s.textOverflow==='ellipsis')
          add('error','table-ellipsis',at,'Engineering table content must not be truncated');
        if(cell.classList.contains('num') && (s.textAlign!=='right' || !s.fontVariantNumeric.includes('tabular-nums')))
          add('error','table-numeric-align',at,'Numeric column lacks right alignment or tabular numerals');
      }
      if(firstTops.length>1){
        const spread=Math.max(...firstTops)-Math.min(...firstTops);
        maxBaselineSpread=Math.max(maxBaselineSpread,spread);
        if(canonical && spread>6) add('error','table-first-line',where+'/row['+(ri+1)+']','First text lines are offset by '+spread.toFixed(1)+'px');
      }
    }
    tables.push({where,rows:rows.length,width:Math.round(b.width),available:Math.round(wrap?wrap.clientWidth:bounds(root).width),
      scroll:!!needsScroll,min_font:smallest,max_lines:maxLines,max_row_height:Math.round(maxRowHeight),
      max_first_line_spread:Math.round(maxBaselineSpread*10)/10});
  }
  const toc=[...document.querySelectorAll('nav.report-toc,nav.toc')];
  for(const [i,nav] of toc.entries()){
    if(!visible(nav))add('error','toc-hidden','toc['+(i+1)+']','Section navigation is unavailable');
    for(const link of nav.querySelectorAll('a[href]')){
      const href=link.getAttribute('href');
      let target=null;
      try{if(href.startsWith('#')&&href.length>1)target=document.getElementById(decodeURIComponent(href.slice(1)))}catch{}
      if(!target)add('error','toc-anchor','toc['+(i+1)+']','Missing local section target: '+href);
    }
    if(visible(nav)&&getComputedStyle(nav).position==='fixed'){
      const n=bounds(nav),r=bounds(root);
      if(n.left<r.right-1&&n.right>r.left+1)add('error','toc-overlap','toc['+(i+1)+']','Fixed navigation overlaps report content');
      if(n.right>document.documentElement.clientWidth+1)add('error','toc-clipped','toc['+(i+1)+']','Navigation exceeds viewport');
    }
  }
  const body=getComputedStyle(document.body);
  return {tables,toc_count:toc.length,theme_paint:[body.backgroundColor,getComputedStyle(root).color],issues};
}'''


if __name__ == "__main__":
    raise SystemExit(main(viewports=(1440,768,390,320), report_probe=REPORT, description=__doc__))
