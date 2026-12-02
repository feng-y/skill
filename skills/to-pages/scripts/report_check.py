#!/usr/bin/env python3
"""Check a static report at desktop, tablet and phone widths in both themes."""
import sys
from pathlib import Path

# Share the existing browser lifecycle, screenshot capture and SVG checks.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assets/diagrams/editorial/scripts"))
from render_check import main
from render_chart import source_issues

REPORT = r'''() => {
  const issues=[], tables=[], tasks=[], seen=new Set();
  let deferredTables=0,deferredTasks=0;
  const add=(severity,code,where,detail)=>{
    const key=JSON.stringify([severity,code,where,detail]);
    if(!seen.has(key)){seen.add(key);issues.push({severity,code,where,detail});}
  };
  const root=document.querySelector('main.report') || document.querySelector('main') || document.body;
  const canonical=root.classList.contains('report');
  const bounds=e=>e.getBoundingClientRect();
  const px=v=>Number.parseFloat(v)||0;
  // Closed disclosure content is deliberately deferred, not silently lost.
  const closedDisclosure=e=>{
    for(let a=e;a;a=a.parentElement){
      if(a.matches('details:not([open])')){
        const summary=[...a.children].find(x=>x.localName==='summary');
        if(!summary||!summary.contains(e)) return true;
      }
    }
    return false;
  };
  const hiddenReason=e=>{
    if(getComputedStyle(e).visibility!=='visible')return 'visibility';
    for(let a=e;a;a=a.parentElement){
      const s=getComputedStyle(a);
      if(s.display==='none'||s.contentVisibility==='hidden')return 'display/content-visibility';
      if(Number(s.opacity)===0)return 'opacity:0';
    }
    return null;
  };
  const visible=e=>{const r=bounds(e);return r.width>0&&r.height>0&&!hiddenReason(e)};
  const rgba=v=>{
    if(v==='transparent')return [0,0,0,0];
    const m=/^rgba?\(([^)]+)\)$/.exec(v);
    if(!m)return null;
    const a=m[1].split(',').map(Number);
    return (a.length===3||a.length===4)&&a.every(Number.isFinite)?[a[0],a[1],a[2],a[3]??1]:null;
  };
  const blend=(fg,bg)=>{
    if(!fg)return null;
    if(fg[3]===1)return [fg[0],fg[1],fg[2]];
    if(!bg)return null;
    return fg.slice(0,3).map((v,i)=>v*fg[3]+bg[i]*(1-fg[3]));
  };
  const luminance=a=>a.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
    .reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
  const checkPaint=(el,where,kind)=>{
    const chain=[];
    for(let a=el;a;a=a.parentElement)chain.unshift(a);
    // Only claim contrast for flat, normally composited backgrounds.
    let bg=[255,255,255], uncertain=false;
    const table=el.closest('table');
    // Columns are painted under cells but are not cell ancestors.
    if(table&&[...table.querySelectorAll('col,colgroup')].some(col=>{
      const s=getComputedStyle(col),c=rgba(s.backgroundColor);
      return !c||c[3]>0||s.backgroundImage!=='none';
    }))uncertain=true;
    for(const a of chain){
      const s=getComputedStyle(a);
      if(s.backgroundImage!=='none'||s.mixBlendMode!=='normal'||s.filter!=='none'||
         s.backdropFilter!=='none'||s.maskImage!=='none'||s.clipPath!=='none'||
         s.backgroundClip==='text'||s.textShadow!=='none'||Number(s.opacity)!==1)
        uncertain=true;
      bg=blend(rgba(s.backgroundColor),bg);
    }
    const s=getComputedStyle(el);
    const fill=rgba(s.webkitTextFillColor||s.color);
    if(fill&&fill[3]===0){
      add('error',kind+'-hidden-text',where,'Text fill is transparent');
      return;
    }
    const fg=blend(fill,bg);
    if(uncertain||!fg||!bg){
      add('warning',kind+'-paint-unverified',where,'Non-flat paint, opacity or clipping requires visual review');
      return;
    }
    const l1=luminance(fg),l2=luminance(bg);
    const ratio=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);
    if(ratio<4.5)
      add('error',kind+'-low-contrast',where,'Flat text/background contrast '+ratio.toFixed(2)+' < 4.5');
  };
  const textRects=(scope,where,kind)=>{
    const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
    const found=[],painted=new Set();
    for(let n=walker.nextNode();n;n=walker.nextNode()){
      const el=n.parentElement;
      if(!n.textContent.trim()||!el||el.closest('style,script,template')||closedDisclosure(el))continue;
      const reason=hiddenReason(el);
      if(reason){add('error',kind+'-hidden-text',where,'Nonempty text is hidden: '+reason);continue;}
      const start=n.textContent.search(/\S/),end=n.textContent.trimEnd().length;
      const range=document.createRange();range.setStart(n,start);range.setEnd(n,end);
      const rects=[...range.getClientRects()].filter(r=>r.width>0&&r.height>0);
      if(!rects.length){add('error',kind+'-hidden-text',where,'Nonempty text has no rendered box');continue;}
      const s=getComputedStyle(el),font=px(s.fontSize);
      if(!painted.has(el)){
        painted.add(el);checkPaint(el,where,kind);
        if(canonical&&kind==='table'){
          const ratio=px(s.lineHeight)/font;
          if(!(ratio>=1.4&&ratio<=1.65)||font>15.5)
            add('warning','table-style-density',where,'Text size/line-height differs from editorial baseline');
        }
      }
      for(const r of rects){
        if(font<13)add('error',kind+'-small-text',where,'Rendered text is '+font+' CSS px (minimum 13)');
        // A descendant may clip text even when the containing cell still fits.
        for(let a=el;a&&a!==document.body&&a!==document.documentElement;a=a.parentElement){
          const style=getComputedStyle(a);
          if(style.display==='inline'||style.display==='contents')continue;
          const b=bounds(a);
          const allowedScroll=kind==='table'&&a.matches('.table-wrap.scroll')&&
            ['auto','scroll'].includes(style.overflowX);
          const clipX=!allowedScroll&&['hidden','clip','scroll','auto'].includes(style.overflowX);
          const clipY=!allowedScroll&&['hidden','clip','scroll','auto'].includes(style.overflowY);
          if((clipX&&(r.left<b.left-2||r.right>b.right+2))||
             (clipY&&(r.top<b.top-2||r.bottom>b.bottom+2)))
            add('error',kind+'-text-clipped',where,'A text run is clipped by an ancestor');
          if(style.textOverflow==='ellipsis'||(style.webkitLineClamp!=='none'&&px(style.webkitLineClamp)>0))
            add('error',kind+'-ellipsis',where,'Text truncation policy hides engineering content');
          if(style.transform!=='none')
            add('warning',kind+'-transform-unverified',where,'Transformed text size/geometry needs visual review');
        }
        found.push({rect:r,font});
      }
    }
    return found;
  };
  const firstTop=r=>r.length?Math.min(...r.map(x=>x.rect.top)):null;
  const checkBox=(scope,rects,where,kind)=>{
    const cr=bounds(scope),s=getComputedStyle(scope);
    const left=cr.left+px(s.paddingLeft)+px(s.borderLeftWidth);
    const right=cr.right-px(s.paddingRight)-px(s.borderRightWidth);
    const top=cr.top+px(s.paddingTop)+px(s.borderTopWidth);
    const bottom=cr.bottom-px(s.paddingBottom)-px(s.borderBottomWidth);
    for(const {rect:r} of rects)
      if(r.left<left-2||r.right>right+2||r.top<top-2||r.bottom>bottom+2)
        add('error',kind+'-text-overflow',where,'A text run exceeds the content box');
  };
  const editorialPaint=(el,where)=>{
    const s=getComputedStyle(el),bg=rgba(s.backgroundColor);
    // Allow only the canonical sticky header paint in an opt-in data table;
    // body cells, other tables and all geometry/contrast checks stay strict.
    const sticky=el.matches('.tp-component[data-tp-component="table"] .tp-data-table thead th')
      &&s.position==='sticky'&&s.top==='0px'&&bg&&bg[3]===1&&
      s.backgroundColor===getComputedStyle(document.body).backgroundColor;
    if(!bg||(bg[3]>0&&!sticky)||s.backgroundImage!=='none'||px(s.borderTopLeftRadius)>0||
       px(s.borderTopRightRadius)>0||px(s.borderBottomLeftRadius)>0||px(s.borderBottomRightRadius)>0||
       px(s.borderLeftWidth)>0||px(s.borderRightWidth)>0)
      add('warning','table-style-chrome',where,'Background, rounding or vertical border overrides editorial styling');
  };
  for(const [index,table] of [...root.querySelectorAll('table')].entries()){
    const where='table['+(index+1)+']';
    if(closedDisclosure(table)){deferredTables++;continue;}
    if(!visible(table)){
      add('error','hidden-table',where,'Table is not visible in this viewport');
      continue;
    }
    if(canonical){
      editorialPaint(table,where);
      if(getComputedStyle(table).borderCollapse!=='collapse')
        add('warning','table-style-chrome',where,'Expected collapsed editorial borders');
      for(const layer of table.querySelectorAll('thead,tbody,tfoot,tr,col,colgroup')){
        if(layer.closest('table')!==table)continue;
        const s=getComputedStyle(layer),bg=rgba(s.backgroundColor);
        if(!bg||bg[3]>0||s.backgroundImage!=='none')
          add('warning','table-style-chrome',where,'Row or column background overrides editorial styling');
        if(['col','colgroup'].includes(layer.localName)&&
           (s.visibility==='collapse'||s.display==='none'))
          add('error','table-hidden-cell',where,'A column is hidden or collapsed');
      }
    }
    const caption=table.caption;
    if(caption&&!closedDisclosure(caption)){
      if(!visible(caption))add('error','table-hidden-text',where+'/caption','Table caption is hidden');
      else checkBox(caption,textRects(caption,where+'/caption','table'),where+'/caption','table');
    }
    const b=bounds(table), rows=[...table.rows], wrap=table.closest('.table-wrap');
    const needsScroll=wrap && wrap.scrollWidth>wrap.clientWidth+1;
    if(wrap&&wrap.matches('.tp-data-table')&&wrap.scrollHeight>wrap.clientHeight+1){
      const old=wrap.scrollTop, last=table.rows[table.rows.length-1], head=table.tHead?.rows[0]?.cells[0];
      wrap.scrollTop=wrap.scrollHeight;
      if(!last||!head||wrap.scrollTop<1||bounds(last).bottom>bounds(wrap).bottom+2||
         bounds(last).top<bounds(head).bottom-2||Math.abs(bounds(head).top-bounds(wrap).top)>3)
        add('error','table-vertical-scroll-incomplete',where,'Cannot reach final row with sticky header intact');
      wrap.scrollTop=old;
    }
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
        const at=where+'/row['+(ri+1)+']/cell['+(ci+1)+']';
        if(!visible(cell)){
          add('error','table-hidden-cell',at,'A logical cell is hidden or collapsed');
          continue;
        }
        const s=getComputedStyle(cell),rects=textRects(cell,at,'table');
        if(canonical){
          editorialPaint(cell,at);
          if([s.paddingTop,s.paddingBottom].some(v=>px(v)<6||px(v)>12))
            add('warning','table-style-density',at,'Vertical padding differs from editorial baseline');
        }
        if(canonical && s.verticalAlign!=='top')
          add('error','table-cell-align',at,'Canonical editorial cells must align at top');
        if(!rects.length)continue;
        checkBox(cell,rects,at,'table');
        for(const {font} of rects)smallest=smallest===null?font:Math.min(smallest,font);
        const first=firstTop(rects);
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
  for(const [i,list] of [...root.querySelectorAll('.task-list')].entries()){
    const where='task-list['+(i+1)+']';
    if(closedDisclosure(list)){deferredTasks++;continue;}
    if(!visible(list)){add('error','task-hidden',where,'Task list is hidden');continue;}
    const items=[...list.children];
    let fields=0;
    for(const [j,item] of items.entries()){
      const at=where+'/task['+(j+1)+']';
      if(!visible(item)){add('error','task-hidden',at,'Task is hidden');continue;}
      const title=item.querySelector(':scope > h3'),dl=item.querySelector(':scope > dl');
      if(!title||!title.textContent.trim()||!dl){
        add('error','task-fields',at,'Expected a task heading and definition list');continue;
      }
      if(!visible(title)||!visible(dl))add('error','task-hidden',at,'Task heading or fields are hidden');
      checkBox(title,textRects(title,at+'/title','task'),at+'/title','task');
      const parts=[...dl.children];
      if(!parts.length||parts.length%2!==0)
        add('error','task-fields',at,'Expected nonempty dt/dd pairs');
      for(let k=0;k<parts.length;k+=2){
        const dt=parts[k],dd=parts[k+1],pos=at+'/field['+(k/2+1)+']';
        if(dt.localName!=='dt'||dd?.localName!=='dd'||!dt.textContent.trim()||!dd.textContent.trim()){
          add('error','task-fields',pos,'Missing field label or value');continue;
        }
        fields++;
        if(!visible(dt)||!visible(dd)){add('error','task-hidden',pos,'Field label or value is hidden');continue;}
        const a=textRects(dt,pos+'/label','task'),b=textRects(dd,pos+'/value','task');
        checkBox(dt,a,pos+'/label','task');checkBox(dd,b,pos+'/value','task');
        const l=bounds(dt),r=bounds(dd);
        if(r.left<l.right-1||firstTop(a)===null||firstTop(b)===null||
           Math.abs(firstTop(a)-firstTop(b))>6)
          add('error','task-field-alignment',pos,'Label and value do not share a readable field row');
        if(r.right>bounds(list).right+2||l.left<bounds(list).left-2)
          add('error','task-field-overflow',pos,'Field exceeds task-list width');
      }
    }
    if(!items.length)add('error','task-fields',where,'Empty task list');
    tasks.push({where,items:items.length,fields});
  }
  const compositions=[];
  for(const [i,group] of [...root.querySelectorAll('.report-grid,.comparison')].entries()){
    const where='composition['+(i+1)+']';
    if(closedDisclosure(group))continue;
    if(!visible(group)){add('error','composition-hidden',where,'Composition is hidden');continue;}
    const g=bounds(group),children=[...group.children],placed=[];
    let last=null;
    if(!children.length)add('error','composition-empty',where,'No children');
    for(const [j,child] of children.entries()){
      const at=where+'/item['+(j+1)+']';
      if(!visible(child)){add('error','composition-hidden',at,'Composition child is hidden');continue;}
      const b=bounds(child);
      if(b.left<g.left-2||b.right>g.right+2)add('error','composition-overflow',at,'Child exceeds available width');
      if(last&&(b.top<last.top-2||(Math.abs(b.top-last.top)<2&&b.left<last.left-2)))
        add('error','composition-order',at,'Visual order differs from DOM order');
      if(g.width<624&&last&&b.top<last.bottom-2)
        add('error','composition-narrow',at,'Narrow layout must stack without overlap');
      for(const prev of placed){
        if(Math.min(prev.right,b.right)-Math.max(prev.left,b.left)>2&&
           Math.min(prev.bottom,b.bottom)-Math.max(prev.top,b.top)>2)
          add('error','composition-overlap',at,'Composition children overlap');
      }
      placed.push(b);last=b;
    }
    compositions.push({where,items:children.length,width:Math.round(g.width)});
  }
  const progress=[];
  for(const [i,item] of [...root.querySelectorAll('.progress-item')].entries()){
    const where='progress['+(i+1)+']';
    if(closedDisclosure(item))continue;
    const p=item.querySelector('progress'), heading=item.querySelector('.progress-heading');
    const value=p?.getAttribute('value'),max=p?.getAttribute('max');
    if(!p||!heading||!heading.textContent.trim()||!visible(item)||!visible(heading)||!visible(p))
      add('error','progress-hidden',where,'Progress and its visible heading are required');
    if(value===null||max===null||value===undefined||max===undefined||
       !value.trim()||!max.trim()||!Number.isFinite(Number(value))||!Number.isFinite(Number(max))||
       Number(max)<=0||Number(value)<0||Number(value)>Number(max))
      add('error','progress-range',where,'Progress requires observed numerator and positive denominator');
    if(p&&!p.getAttribute('aria-label')&&!p.getAttribute('aria-labelledby')&&!p.labels?.length)
      add('error','progress-label',where,'Progress requires a readable accessible label');
    if(heading)checkBox(heading,textRects(heading,where,'progress'),where,'progress');
    progress.push({where,value,max});
  }
  for(const [i,list] of [...root.querySelectorAll('.timeline,.steps')].entries()){
    const where='sequence['+(i+1)+']';
    if(closedDisclosure(list))continue;
    if(!visible(list)||!list.children.length)add('error','sequence-hidden',where,'Sequence is hidden or empty');
    if(list.localName!=='ol')add('error','sequence-order',where,'Use a native ordered list');
    for(const [j,item] of [...list.children].entries()){
      const at=where+'/item['+(j+1)+']';
      if(item.localName!=='li'||!visible(item)||!item.textContent.trim())
        add('error','sequence-hidden',at,'Missing or hidden sequence item');
      if(list.classList.contains('timeline')&&!item.querySelector('time,.time-label'))
        add('error','timeline-time',at,'Timeline needs a time or relative-time label');
      checkBox(item,textRects(item,at,'sequence'),at,'sequence');
    }
  }
  for(const [i,item] of [...root.querySelectorAll('.evidence')].entries()){
    const where='evidence['+(i+1)+']';
    if(closedDisclosure(item))continue;
    if(!visible(item)||!item.querySelector('.source'))
      add('error','evidence-source',where,'Visible evidence and source/unknown status required');
    checkBox(item,textRects(item,where,'evidence'),where,'evidence');
  }
  const charts=[];
  for(const [i,figure] of [...root.querySelectorAll('figure.report-chart')].entries()){
    const where=figure.id||'chart['+(i+1)+']';
    if(closedDisclosure(figure))continue;
    const svg=figure.querySelector('svg.data-chart');
    if(!visible(figure)||!svg||!visible(svg)||!figure.querySelector('details > summary'))
      add('error','chart-hidden',where,'Chart or exact-value disclosure is unavailable');
    if(!svg)continue;
    const shapes=[...svg.querySelectorAll('rect,path,circle,line,polygon')].filter(e=>!e.closest('defs'));
    let marks=0;
    for(const mark of shapes){
      const s=getComputedStyle(mark),b=bounds(mark);
      const zeroBin=mark.getAttribute('data-count')==='0';
      if(hiddenReason(mark)||(!zeroBin&&b.width===0&&b.height===0))
        add('error','chart-mark-hidden',where,'A plotted mark is hidden');
      const filled=rgba(s.fill),stroked=rgba(s.stroke);
      const paint=(filled&&filled[3]*Number(s.fillOpacity)>0)||(stroked&&stroked[3]*Number(s.strokeOpacity)>0&&px(s.strokeWidth)>0);
      if(!paint&&!zeroBin)add('error','chart-mark-hidden',where,'A plotted mark has no visible paint');
      if(mark.hasAttribute('data-value')||mark.hasAttribute('data-count'))marks++;
    }
    for(const el of figure.querySelectorAll('h3,figcaption,.chart-legend,details > summary')){
      if(!closedDisclosure(el))checkBox(el,textRects(el,where,'chart'),where,'chart');
    }
    charts.push({where,type:svg.getAttribute('data-chart-type'),marks});
  }
  const components=[];
  for(const [i,component] of [...root.querySelectorAll('.tp-component[data-tp-component]')].entries()){
    const where=component.id||'component['+(i+1)+']';
    const kind=component.dataset.tpComponent;
    if(!visible(component))add('error','component-hidden',where,'Component is not visible');
    const r=bounds(component), rb=bounds(root);
    if(r.left<rb.left-2||r.right>rb.right+2)
      add('error','component-overflow',where,'Component exceeds report width');
    for(const controls of component.querySelectorAll('.tp-controls'))
      if(visible(controls))add('error','component-fallback',where,'Inactive controls must be hidden');
    for(const image of component.querySelectorAll('img')){
      if(!visible(image)||!image.complete||image.naturalWidth===0)
        add('error','component-image',where,'Image is not decoded and visible');
    }
    if(kind==='calculator'&&!component.querySelector('[data-tp-result]')?.textContent.trim())
      add('error','component-fallback',where,'Missing static calculator result');
    components.push({where,kind});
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
  return {tables,tasks,charts,compositions,progress,components,deferred_tables:deferredTables,deferred_tasks:deferredTasks,toc_count:toc.length,theme_paint:[body.backgroundColor,getComputedStyle(root).color],issues};
}'''


if __name__ == "__main__":
    raise SystemExit(main(viewports=(1440,768,402,390,320), focused_viewports=(1440,402), report_probe=REPORT, source_probe=source_issues, description=__doc__))
