"use strict";

let doc = null; // current editable document

// ---- number -> English words (mirrors app/generator/words.py) ----
const ONES = ["zero","one","two","three","four","five","six","seven","eight","nine",
  "ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen",
  "eighteen","nineteen"];
const TENS = ["","","twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"];
const SCALES = [[1e12,"trillion"],[1e9,"billion"],[1e6,"million"],[1e3,"thousand"]];

function underHundred(n){
  if(n<20) return ONES[n];
  const t=Math.floor(n/10), o=n%10;
  return TENS[t]+(o?"-"+ONES[o]:"");
}
function underThousand(n){
  const h=Math.floor(n/100), r=n%100;
  if(h&&r) return ONES[h]+" hundred and "+underHundred(r);
  if(h) return ONES[h]+" hundred";
  return underHundred(r);
}
function intToWords(n){
  n=Math.floor(n);
  if(n<1000) return underThousand(n);
  const parts=[]; let rem=n;
  for(const [v,name] of SCALES){
    if(rem>=v){ const c=Math.floor(rem/v); rem=rem%v; parts.push(underThousand(c)+" "+name); }
  }
  if(rem){ parts.push((rem<100?"and ":"")+underThousand(rem)); }
  return parts.join(" ");
}
function moneyInWords(amount){
  const cents=Math.round(amount*100);
  const whole=Math.floor(cents/100), cc=cents%100;
  let t=intToWords(whole);
  if(cc) t+=" and "+intToWords(cc)+" cents";
  return (t+" only.").toUpperCase();
}
function ciTotalSay(amount,currency){ return `TOTAL SAY IN ${currency} ${moneyInWords(amount)}`; }
function plTotalSay(n){ return `TOTAL SAYS ${intToWords(n).toUpperCase()} PACKAGES.`; }

// ---- helpers ----
const $ = id => document.getElementById(id);
const num = v => { const f=parseFloat(v); return isNaN(f)?0:f; };
const fmt = v => (v===null||v===undefined||v==="")?"":(Number.isInteger(v)?v:v);

// ---- upload ----
$("btnUpload").addEventListener("click", async () => {
  const pi=$("f_pi").files[0], bl=$("f_bl").files[0], ld=$("f_ld").files[0];
  $("uploadErr").textContent="";
  if(!pi||!bl||!ld){ $("uploadErr").textContent="请先选择三个文件。"; return; }
  const fd=new FormData(); fd.append("pi",pi); fd.append("bl",bl); fd.append("loading",ld);
  $("uploadStatus").textContent="解析中…"; $("btnUpload").disabled=true;
  try{
    const res=await fetch("/api/upload",{method:"POST",body:fd});
    if(!res.ok){ const e=await res.json().catch(()=>({detail:res.statusText})); throw new Error(e.detail||"解析失败"); }
    doc=await res.json();
    renderPreview();
    $("uploadStatus").textContent="解析完成 ✓";
    $("preview").style.display="block";
    $("preview").scrollIntoView({behavior:"smooth"});
  }catch(err){ $("uploadErr").textContent=String(err.message||err); $("uploadStatus").textContent=""; }
  finally{ $("btnUpload").disabled=false; }
});

// ---- render ----
const HEADER_FIELDS=["po_no","pi_no","date","currency","consignee_name","consignee_address",
  "shipped_from","shipped_to","product_category","trade_term","container_no","seal_no",
  "total_net_weight","total_gross_weight"];

function renderPreview(){
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el) el.value = doc[f]===null||doc[f]===undefined?"":doc[f]; });
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el) el.oninput=()=>{ doc[f]=el.value; recompute(); }; });

  // warnings
  const wbox=$("warnings");
  if(doc.warnings && doc.warnings.length){
    wbox.style.display="block";
    wbox.innerHTML="⚠️ 请人工核对：<ul>"+doc.warnings.map(w=>`<li>${w}</li>`).join("")+"</ul>";
  } else { wbox.style.display="none"; }

  renderLines(); renderExtras(); recompute();
}

function renderLines(){
  const tb=$("lines").querySelector("tbody"); tb.innerHTML="";
  doc.lines.forEach((l,i)=>{
    const tr=document.createElement("tr");
    tr.innerHTML=`
      <td><input type="text" value="${l.code??""}" data-k="code"></td>
      <td><input type="text" value="${l.size??""}" data-k="size"></td>
      <td><input type="number" value="${fmt(l.pkgs)}" data-k="pkgs" style="width:60px"></td>
      <td><input type="number" value="${fmt(l.pcs)}" data-k="pcs" style="width:80px"></td>
      <td><input type="number" step="0.001" value="${fmt(l.cbm)}" data-k="cbm" style="width:80px"></td>
      <td><input type="number" step="0.0001" value="${fmt(l.unit_price)}" data-k="unit_price" style="width:80px"></td>
      <td><input type="number" step="0.01" value="${fmt(l.amount)}" data-k="amount" style="width:90px"></td>
      <td><span class="link" data-del="${i}">删</span></td>`;
    tb.appendChild(tr);
    tr.querySelectorAll("input").forEach(inp=>{
      inp.oninput=()=>{
        const k=inp.dataset.k;
        l[k]=(k==="code"||k==="size")?inp.value:num(inp.value);
        if(k==="pcs"||k==="unit_price"){ l.amount=Math.round(l.pcs*l.unit_price*100)/100;
          const amtInp=tr.querySelector('[data-k="amount"]'); amtInp.value=fmt(l.amount); }
        recompute();
      };
    });
    tr.querySelector("[data-del]").onclick=()=>{ doc.lines.splice(i,1); renderLines(); recompute(); };
  });
}

function renderExtras(){
  const tb=$("extras").querySelector("tbody"); tb.innerHTML="";
  doc.extra_lines.forEach((e,i)=>{
    const tr=document.createElement("tr");
    tr.innerHTML=`
      <td><input type="text" value="${e.code??""}" data-k="code"></td>
      <td><input type="text" value="${e.note??""}" data-k="note"></td>
      <td><input type="number" step="0.01" value="${fmt(e.amount)}" data-k="amount" style="width:90px"></td>
      <td><span class="link" data-del="${i}">删</span></td>`;
    tb.appendChild(tr);
    tr.querySelectorAll("input").forEach(inp=>{
      inp.oninput=()=>{ const k=inp.dataset.k; e[k]=(k==="amount")?num(inp.value):inp.value; recompute(); };
    });
    tr.querySelector("[data-del]").onclick=()=>{ doc.extra_lines.splice(i,1); renderExtras(); recompute(); };
  });
}

$("addLine").onclick=()=>{ doc.lines.push({code:"",size:"",pkgs:0,pcs:0,cbm:0,unit_price:0,amount:0,
  net_weight:null,gross_weight:null}); renderLines(); recompute(); };
$("addExtra").onclick=()=>{ doc.extra_lines.push({code:"",note:"",amount:0}); renderExtras(); recompute(); };

function recompute(){
  const pkgs=doc.lines.reduce((s,l)=>s+num(l.pkgs),0);
  const pcs=doc.lines.reduce((s,l)=>s+num(l.pcs),0);
  const cbm=Math.round(doc.lines.reduce((s,l)=>s+num(l.cbm),0)*1000)/1000;
  const amt=Math.round((doc.lines.reduce((s,l)=>s+num(l.amount),0)
        + doc.extra_lines.reduce((s,e)=>s+num(e.amount),0))*100)/100;
  $("totalsLine").textContent=`合计：PKGS ${pkgs} | PCS ${pcs} | CBM ${cbm} | AMOUNT ${amt}`;
  $("ciWords").textContent="CI 金额大写： "+ciTotalSay(amt, doc.currency||"U.S.DOLLARS");
  $("plWords").textContent="PL 件数大写： "+plTotalSay(pkgs);
}

// ---- generate ----
$("btnGenerate").addEventListener("click", async () => {
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el){
    if(f==="total_net_weight"||f==="total_gross_weight") doc[f]=el.value===""?null:num(el.value);
    else doc[f]=el.value;
  }});
  const res=await fetch("/api/generate",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(doc)});
  if(!res.ok){ alert("生成失败"); return; }
  const blob=await res.blob();
  const a=document.createElement("a");
  a.href=URL.createObjectURL(blob);
  a.download=`CI_PL_${doc.pi_no||"document"}.xlsx`;
  a.click(); URL.revokeObjectURL(a.href);
});
