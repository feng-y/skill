/* Optional enhancement; the code itself is already static and readable. */
(()=>{"use strict";
for(const pre of document.querySelectorAll(".report pre")){
 const code=pre.querySelector(":scope > code");if(!code)continue;
 let figure=pre.closest(".code-block");
 if(!figure){figure=document.createElement("figure");figure.className="code-block";pre.before(figure);figure.append(pre);}
 let header=figure.querySelector(".code-header");
 if(!header){header=document.createElement("figcaption");header.className="code-header";
  const label=document.createElement("span");label.textContent=(code.className.match(/(?:^|\s)language-([^\s]+)/)||[])[1]||"code";header.append(label);figure.prepend(header);}
 let button=header.querySelector(".code-copy");
 if(!button){button=document.createElement("button");button.type="button";button.className="code-copy";button.textContent="复制";header.append(button);}
 let status=header.querySelector(".code-copy-status");
 if(!status){status=document.createElement("span");status.className="code-copy-status";status.setAttribute("role","status");header.append(status);}
 button.hidden=false;
 button.addEventListener("click",async()=>{
  const value=code.textContent;try{if(!navigator.clipboard)throw Error();await navigator.clipboard.writeText(value);status.textContent="已复制";}
  catch{const range=document.createRange();range.selectNodeContents(code);const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);status.textContent="已选中，请复制";}
 });
}
})();
