/* to-pages components-v1: fixed offline enhancement; no network or evaluation. */
(()=>{
  "use strict";
  const nodes=(root,query)=>Array.from(root.querySelectorAll(query));
  const finite=n=>typeof n==="number"&&Number.isFinite(n)&&Math.abs(n)<=1e12;
  const expr=(node,values,depth=0)=>{
    if(depth>8)throw Error("expression depth");
    if(finite(node))return node;
    if(typeof node==="string"&&Object.hasOwn(values,node))return values[node];
    if(!node||!Array.isArray(node.args)||node.args.length!==2)throw Error("expression");
    const a=expr(node.args[0],values,depth+1),b=expr(node.args[1],values,depth+1);
    let n;
    switch(node.op){case "+":n=a+b;break;case "-":n=a-b;break;case "*":n=a*b;break;case "/":n=a/b;break;default:throw Error("operation");}
    if(!finite(n))throw Error("undefined");
    return n;
  };
  const csvCell=value=>{
    // Prefix potential spreadsheet formulas, including leading whitespace.
    if(/^[\s]*[=+\-@]/.test(value)&&!/^[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?$/i.test(value))value="'"+value;
    return '"'+value.replaceAll('"','""')+'"';
  };
  function activate(root){
    const readout=root.querySelector("[data-tp-readout]");
    const kind=root.dataset.tpComponent;
    const zoom=root.querySelector('input[data-tp-action="zoom"]');
    if(zoom)zoom.addEventListener("input",()=>{
      const value=Number(zoom.value);
      if(!Number.isFinite(value)||value<100||value>300)return;
      for(const item of nodes(root,kind==="chart"?"svg.data-chart":".tp-image-content")){
        item.style.width=value+"%";item.style.maxWidth="none";
      }
    });
    if(kind==="chart"){
      const figure=root.querySelector("figure[data-chart-spec]");
      const spec=JSON.parse(figure.dataset.chartSpec);
      const svg=figure.querySelector("svg");
      const rows=nodes(figure,"tbody tr");
      const details=figure.querySelector("details");
      let selectedRow=null;
      for(const mark of nodes(svg,"[data-value],[data-count]")){
        const show=()=>{
          const d=mark.dataset;
          const index=Number(d.index);
          const series=typeof d.series==="string"?"ABCD".indexOf(d.series):-1;
          const label=spec.categories?.[index]??spec.x?.[index]??(d.row!==undefined?spec.rows?.[Number(d.row)]+" / "+spec.columns?.[Number(d.column)]:"区间 "+(index+1));
          const name=spec.series?.[series]?.name;
          const value=d.count!==undefined?"频数 "+d.count:(d.value+" "+spec.unit);
          readout.textContent=(name?name+" · ":"")+label+"： "+value;
          if(selectedRow)selectedRow.classList.remove("tp-chart-selected");
          selectedRow=rows[d.row!==undefined?Number(d.row):index]||null;
          if(selectedRow)selectedRow.classList.add("tp-chart-selected");
        };
        mark.setAttribute("tabindex","0");
        mark.addEventListener("pointerenter",show);
        mark.addEventListener("focus",show);
        mark.addEventListener("click",()=>{show();if(details)details.open=true;});
      }
      for(const input of nodes(root,"input[data-tp-series]")){
        input.addEventListener("change",()=>{
          const i=Number(input.dataset.tpSeries);
          if(!Number.isInteger(i)||i<0||i>3)return;
          for(const mark of nodes(svg,"[data-series],path[stroke]")){
            if(mark.dataset.series==="ABCD"[i]||mark.getAttribute("stroke")==="var(--chart-"+(i+1)+")")
              mark.style.visibility=input.checked?"":"hidden";
          }
        });
      }
    }else if(kind==="table"){
      const table=root.querySelector("table"),tbody=table.tBodies[0],original=Array.from(tbody.rows);
      const search=root.querySelector('input[data-tp-action="filter"]');
      const csv=root.querySelector(".tp-csv");
      let sortIndex=-1,ascending=true,numberSort=false;
      const refresh=()=>{
        const query=search.value.trim().toLocaleLowerCase();
        const ordered=original.slice();
        if(sortIndex>=0)ordered.sort((a,b)=>{
          const x=a.cells[sortIndex].textContent,y=b.cells[sortIndex].textContent;
          const missingX=x==="—",missingY=y==="—";
          if(missingX!==missingY)return missingX?1:-1;
          const diff=numberSort&&!missingX?Number(x)-Number(y):x.localeCompare(y);
          return ascending?diff:-diff;
        });
        for(const row of ordered){row.hidden=!row.textContent.toLocaleLowerCase().includes(query);tbody.append(row);}
        const visible=ordered.filter(r=>!r.hidden);
        readout.textContent="显示 "+visible.length+" / "+original.length+" 行";
        if(!csv.hidden)writeCsv();
      };
      function writeCsv(){
        const rows=[Array.from(table.tHead.rows[0].cells),...Array.from(tbody.rows).filter(r=>!r.hidden).map(r=>Array.from(r.cells))];
        const value=rows.map(cells=>cells.map(cell=>csvCell(cell.textContent)).join(",")).join("\r\n");
        csv.textContent=value;
        return value;
      }
      search.addEventListener("input",refresh);
      for(const button of nodes(root,'button[data-tp-action="sort"]')){
        button.addEventListener("click",()=>{
          const i=Number(button.dataset.tpColumn);
          if(!Number.isInteger(i)||i<0||i>=table.tHead.rows[0].cells.length)return;
          ascending=i===sortIndex?!ascending:true;
          sortIndex=i;numberSort=button.dataset.tpKind==="number";
          for(const cell of table.tHead.rows[0].cells)cell.removeAttribute("aria-sort");
          table.tHead.rows[0].cells[i].setAttribute("aria-sort",ascending?"ascending":"descending");
          refresh();
        });
      }
      root.querySelector('button[data-tp-action="csv"]').addEventListener("click",()=>{
        csv.hidden=!csv.hidden;if(!csv.hidden)writeCsv();
      });
      root.querySelector('button[data-tp-action="download"]').addEventListener("click",()=>{
        // Only a direct click can create this local, generated file. No URL or
        // filename supplied by report data is used for navigation.
        const value=writeCsv();
        csv.hidden=false;
        try{
          const url=URL.createObjectURL(new Blob(["\ufeff",value],{type:"text/csv;charset=utf-8"}));
          const a=document.createElement("a");
          a.href=url;a.download="report-data.csv";root.append(a);a.click();a.remove();
          setTimeout(()=>URL.revokeObjectURL(url),1000);
        }catch{/* selectable CSV remains available */}
      });
    }else if(kind==="calculator"){
      const inputs=nodes(root,"input[data-tp-variable]");
      const outputs=nodes(root,"[data-tp-variable-value]");
      const expression=JSON.parse(root.dataset.tpExpression);
      const result=root.querySelector("[data-tp-result]");
      const update=()=>{
        const values=Object.create(null);
        for(const input of inputs)values[input.dataset.tpVariable]=Number(input.value);
        for(const output of outputs)output.textContent=String(values[output.dataset.tpVariableValue]);
        try{result.textContent=String(Number(expr(expression,values).toPrecision(8)));}
        catch{result.textContent="未定义";}
      };
      for(const input of inputs)input.addEventListener("input",update);
      update();
    }
    for(const item of nodes(root,".tp-controls"))item.hidden=false;
  }
  for(const root of nodes(document,".tp-component[data-tp-component]")){
    try{activate(root);}catch{/* retain original static content if enhancement fails */}
  }
})();
