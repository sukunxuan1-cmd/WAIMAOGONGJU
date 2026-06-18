"use strict";

let doc = null;            // current editable document
let templates = [];       // template summaries
let editing = null;       // full TemplateConfig being edited

// ---- number -> English words (mirrors app/generator/words.py) ----
const ONES = ["zero","one","two","three","four","five","six","seven","eight","nine",
  "ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen",
  "eighteen","nineteen"];
const TENS = ["","","twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"];
const SCALES = [[1e12,"trillion"],[1e9,"billion"],[1e6,"million"],[1e3,"thousand"]];
function underHundred(n){ if(n<20) return ONES[n]; const t=Math.floor(n/10),o=n%10;
  return TENS[t]+(o?"-"+ONES[o]:""); }
function underThousand(n){ const h=Math.floor(n/100),r=n%100;
  if(h&&r) return ONES[h]+" hundred and "+underHundred(r);
  if(h) return ONES[h]+" hundred"; return underHundred(r); }
function intToWords(n){ n=Math.floor(n); if(n<1000) return underThousand(n);
  const parts=[]; let rem=n;
  for(const [v,name] of SCALES){ if(rem>=v){ const c=Math.floor(rem/v); rem=rem%v; parts.push(underThousand(c)+" "+name); } }
  if(rem){ parts.push((rem<100?"and ":"")+underThousand(rem)); } return parts.join(" "); }
function moneyInWords(a){ const cents=Math.round(a*100),whole=Math.floor(cents/100),cc=cents%100;
  let t=intToWords(whole); if(cc) t+=" and "+intToWords(cc)+" cents"; return (t+" only.").toUpperCase(); }
function ciTotalSay(a,c){ return `TOTAL SAY IN ${c} ${moneyInWords(a)}`; }
function plTotalSay(n){ return `TOTAL SAYS ${intToWords(n).toUpperCase()} PACKAGES.`; }

// ---- helpers ----
const $ = id => document.getElementById(id);
const num = v => { const f=parseFloat(v); return isNaN(f)?0:f; };
const fmt = v => (v===null||v===undefined||v==="")?"":v;
const KEY_OPTS = [["code","产品CODE"],["size","尺寸"],["pkgs","包数"],["pcs","件数"],
  ["cbm","CBM体积"],["unit_price","单价"],["amount","金额"],["net_weight","净重"],["gross_weight","毛重"]];

// ---- nav ----
$("nav-gen").onclick = () => switchView("gen");
$("nav-tpl").onclick = () => { switchView("tpl"); loadTemplateList(); };
function switchView(v){
  $("nav-gen").classList.toggle("active", v==="gen");
  $("nav-tpl").classList.toggle("active", v==="tpl");
  $("view-generate").style.display = v==="gen" ? "block" : "none";
  $("view-templates").style.display = v==="tpl" ? "block" : "none";
}

// ---- load template options for the selector ----
async function loadTemplates(){
  templates = await (await fetch("/api/templates")).json();
  const sel = $("tplSelect"); sel.innerHTML="";
  templates.forEach(t=>{ const o=document.createElement("option");
    o.value=t.id; o.textContent=t.name+(t.is_default?"（默认）":""); sel.appendChild(o); });
}
$("tplSelect").onchange = ()=>{ if(doc) recompute(); };

// ================= 生成 =================
$("btnUpload").addEventListener("click", async () => {
  const pi=$("f_pi").files[0], bl=$("f_bl").files[0], ld=$("f_ld").files[0];
  $("uploadErr").textContent="";
  if(!pi||!bl||!ld){ $("uploadErr").textContent="请先选择三个文件。"; return; }
  const fd=new FormData(); fd.append("pi",pi); fd.append("bl",bl); fd.append("loading",ld);
  $("uploadStatus").textContent="解析中…"; $("btnUpload").disabled=true;
  try{
    await loadTemplates();
    const res=await fetch("/api/upload",{method:"POST",body:fd});
    if(!res.ok){ const e=await res.json().catch(()=>({detail:res.statusText})); throw new Error(e.detail||"解析失败"); }
    doc=await res.json();
    if(doc.matched_template_id){ $("tplSelect").value=doc.matched_template_id;
      const t=templates.find(x=>x.id===doc.matched_template_id);
      $("tplMatchHint").textContent = t ? `（按收货人自动匹配：${t.name}）` : ""; }
    renderPreview();
    $("uploadStatus").textContent="解析完成 ✓";
    $("preview").style.display="block";
    $("preview").scrollIntoView({behavior:"smooth"});
  }catch(err){ $("uploadErr").textContent=String(err.message||err); $("uploadStatus").textContent=""; }
  finally{ $("btnUpload").disabled=false; }
});

const HEADER_FIELDS=["po_no","pi_no","date","currency","consignee_name","consignee_address",
  "shipped_from","shipped_to","product_category","trade_term","container_no","seal_no",
  "total_net_weight","total_gross_weight"];

function renderPreview(){
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el) el.value = (doc[f]===null||doc[f]===undefined)?"":doc[f]; });
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el) el.oninput=()=>{
    if(f==="total_gross_weight"){ doc.total_gross_weight = el.value===""?null:num(el.value);
      // net weight follows gross - 1000 unless user typed net afterwards
      doc.total_net_weight = el.value===""?null:Math.round((num(el.value)-1000)*1000)/1000;
      $("total_net_weight").value = doc.total_net_weight===null?"":doc.total_net_weight;
    } else if(f==="total_net_weight"){ doc.total_net_weight = el.value===""?null:num(el.value);
    } else { doc[f]=el.value; }
    recompute();
  }; });

  const wbox=$("warnings");
  if(doc.warnings && doc.warnings.length){ wbox.style.display="block";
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
    tr.querySelectorAll("input").forEach(inp=>{ inp.oninput=()=>{
      const k=inp.dataset.k; l[k]=(k==="code"||k==="size")?inp.value:num(inp.value);
      if(k==="pcs"||k==="unit_price"){ l.amount=Math.round(l.pcs*l.unit_price*100)/100;
        tr.querySelector('[data-k="amount"]').value=fmt(l.amount); }
      recompute(); }; });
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
    tr.querySelectorAll("input").forEach(inp=>{ inp.oninput=()=>{
      const k=inp.dataset.k; e[k]=(k==="amount")?num(inp.value):inp.value; recompute(); }; });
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

$("btnGenerate").addEventListener("click", async () => {
  HEADER_FIELDS.forEach(f=>{ const el=$(f); if(el){
    if(f==="total_net_weight"||f==="total_gross_weight") doc[f]=el.value===""?null:num(el.value);
    else doc[f]=el.value; }});
  const body={ doc: doc, template_id: $("tplSelect").value || "default" };
  const res=await fetch("/api/generate",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body)});
  if(!res.ok){
    let msg="生成失败";
    try{ const e=await res.json(); if(e.detail) msg = typeof e.detail==="string"?e.detail:JSON.stringify(e.detail); }catch(_){}
    alert(msg); return;
  }
  const blob=await res.blob();
  const a=document.createElement("a"); a.href=URL.createObjectURL(blob);
  a.download=`CI_PL_${doc.pi_no||"document"}.xlsx`; a.click(); URL.revokeObjectURL(a.href);
});

// ================= 模板管理 =================
async function loadTemplateList(){
  templates = await (await fetch("/api/templates")).json();
  const ul=$("tplList"); ul.innerHTML="";
  templates.forEach(t=>{ const li=document.createElement("li");
    li.innerHTML=`${t.name}<br><span class="tag">${t.is_default?"默认 · ":""}匹配: ${(t.customer_match||[]).join(", ")||"—"}</span>`;
    li.onclick=()=>openEditor(t.id, li); ul.appendChild(li); });
}

async function openEditor(id, li){
  document.querySelectorAll("#tplList li").forEach(x=>x.classList.remove("active"));
  if(li) li.classList.add("active");
  editing = await (await fetch("/api/templates/"+id)).json();
  editing._isNew = false;
  renderEditor();
}

$("btnNewTpl").onclick = async ()=>{
  // base a new template on the default layout
  const base = await (await fetch("/api/templates/default")).json();
  base.id = "tpl_"+Date.now();
  base.name = "新版式";
  base.customer_match = [];
  base.is_default = false;
  base._isNew = true;
  editing = base;
  document.querySelectorAll("#tplList li").forEach(x=>x.classList.remove("active"));
  renderEditor();
};

function colEditor(sheetKey){
  const sheet = editing[sheetKey];
  const opts = KEY_OPTS.map(([k,l])=>`<option value="${k}">${k} (${l})</option>`).join("");
  const rows = sheet.columns.map((c,i)=>`
    <tr data-i="${i}">
      <td><select data-k="key" style="width:130px">${opts}</select></td>
      <td><input data-k="group" value="${c.group??""}" style="width:130px"></td>
      <td><input data-k="label" value="${c.label??""}" style="width:90px"></td>
      <td><input data-k="width" type="number" value="${c.width??10}" style="width:55px"></td>
      <td><input data-k="total" type="checkbox" ${sheet.total_keys.includes(c.key)?"checked":""}></td>
      <td><span class="link" data-act="up">↑</span> <span class="link" data-act="down">↓</span>
          <span class="link" data-act="del">删</span></td>
    </tr>`).join("");
  return `
    <h3 class="sub">${sheetKey.toUpperCase()} 列设置</h3>
    <div class="grid2" style="margin-bottom:8px">
      <div class="field"><label>标题</label><input data-sheet="${sheetKey}" data-f="title" value="${sheet.title}"></div>
      <div class="field"><label>大写行</label>
        <select data-sheet="${sheetKey}" data-f="words">
          <option value="money" ${sheet.words==="money"?"selected":""}>金额大写 (CI)</option>
          <option value="packages" ${sheet.words==="packages"?"selected":""}>件数大写 (PL)</option>
          <option value="none" ${sheet.words==="none"?"selected":""}>无</option>
        </select></div>
    </div>
    <label style="font-size:12px"><input type="checkbox" data-sheet="${sheetKey}" data-f="show_trade_term"
       ${sheet.show_trade_term?"checked":""}> 显示贸易条款行</label>
    &nbsp;&nbsp;
    <label style="font-size:12px"><input type="checkbox" data-sheet="${sheetKey}" data-f="show_extras"
       ${sheet.show_extras?"checked":""}> 显示附加费用行</label>
    <table data-cols="${sheetKey}" style="margin-top:8px">
      <thead><tr><th>字段</th><th>上表头(分组)</th><th>下表头</th><th>宽</th><th>合计</th><th>操作</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <span class="link" data-addcol="${sheetKey}">+ 增加列</span>`;
}

function renderEditor(){
  const t=editing;
  $("tplEditor").innerHTML = `
    <div class="grid2">
      <div class="field"><label>版式 ID</label><input id="e_id" value="${t.id}" ${t._isNew?"":"readonly"}></div>
      <div class="field"><label>版式名称</label><input id="e_name" value="${t.name}"></div>
      <div class="field"><label>客户匹配关键词（逗号分隔，匹配收货人）</label>
        <input id="e_match" value="${(t.customer_match||[]).join(", ")}"></div>
      <div class="field"><label>币种</label><input id="e_currency" value="${t.currency}"></div>
      <div class="field"><label>净重 = 毛重 − ?(kg)</label><input id="e_offset" type="number" value="${t.net_offset}"></div>
      <div class="field"><label>该客户默认版式</label>
        <select id="e_default"><option value="true" ${t.is_default?"selected":""}>是</option>
        <option value="false" ${!t.is_default?"selected":""}>否</option></select></div>
      <div class="field"><label>品名覆盖（留空=用PI解析）</label><input id="e_cat" value="${t.product_category||""}"></div>
      <div class="field"><label>贸易条款覆盖（留空=用默认）</label><input id="e_term" value="${t.trade_term_default||""}"></div>
    </div>
    <div class="field" style="margin-top:10px"><label>固定条款/注释（每行一条，显示在表格下方）</label>
      <textarea id="e_notes" rows="3">${(t.notes||[]).join("\n")}</textarea></div>
    ${colEditor("ci")}
    ${colEditor("pl")}
    <div class="row-actions" style="margin-top:16px">
      <button class="btn" id="btnSaveTpl">保存版式</button>
      ${t.id==="default"||t._isNew?"":'<button class="btn danger sm" id="btnDelTpl">删除</button>'}
      <span class="muted" id="tplSaveMsg"></span>
    </div>`;

  // column key selects need their value set (option text differs)
  document.querySelectorAll('[data-cols] tbody tr').forEach(tr=>{
    const sheetKey = tr.closest("table").dataset.cols, i=+tr.dataset.i;
    tr.querySelector('[data-k="key"]').value = editing[sheetKey].columns[i].key;
  });
  wireEditor();
}

function wireEditor(){
  ["ci","pl"].forEach(sk=>{
    const table=document.querySelector(`[data-cols="${sk}"]`);
    table.querySelectorAll("tbody tr").forEach(tr=>{
      const i=+tr.dataset.i;
      tr.querySelectorAll("[data-k]").forEach(inp=>{ inp.onchange=()=>collectEditor(); });
      tr.querySelector('[data-act="up"]').onclick=()=>{ moveCol(sk,i,-1); };
      tr.querySelector('[data-act="down"]').onclick=()=>{ moveCol(sk,i,1); };
      tr.querySelector('[data-act="del"]').onclick=()=>{ editing[sk].columns.splice(i,1); collectEditor(); renderEditor(); };
    });
    document.querySelector(`[data-addcol="${sk}"]`).onclick=()=>{
      editing[sk].columns.push({key:"code",group:"",label:"",width:10,align:"center"});
      collectEditor(); renderEditor(); };
  });
  $("btnSaveTpl").onclick=saveTemplate;
  if($("btnDelTpl")) $("btnDelTpl").onclick=deleteTemplate;
}

function moveCol(sk,i,dir){ const arr=editing[sk].columns; const j=i+dir;
  if(j<0||j>=arr.length) return; [arr[i],arr[j]]=[arr[j],arr[i]]; collectEditor(); renderEditor(); }

function collectEditor(){
  editing.id = $("e_id").value.trim();
  editing.name = $("e_name").value;
  editing.customer_match = $("e_match").value.split(",").map(s=>s.trim()).filter(Boolean);
  editing.currency = $("e_currency").value;
  editing.net_offset = num($("e_offset").value);
  editing.is_default = $("e_default").value==="true";
  editing.product_category = $("e_cat").value;
  editing.trade_term_default = $("e_term").value;
  editing.notes = $("e_notes").value.split("\n").map(s=>s.trim()).filter(Boolean);
  ["ci","pl"].forEach(sk=>{
    const sheet=editing[sk];
    document.querySelectorAll(`[data-sheet="${sk}"]`).forEach(el=>{
      const f=el.dataset.f; sheet[f]= el.type==="checkbox"?el.checked:el.value; });
    const table=document.querySelector(`[data-cols="${sk}"]`);
    const cols=[]; const totals=[];
    table.querySelectorAll("tbody tr").forEach(tr=>{
      const key=tr.querySelector('[data-k="key"]').value;
      cols.push({ key, group:tr.querySelector('[data-k="group"]').value,
        label:tr.querySelector('[data-k="label"]').value,
        width:num(tr.querySelector('[data-k="width"]').value)||10, align:"center" });
      if(tr.querySelector('[data-k="total"]').checked) totals.push(key);
    });
    sheet.columns=cols; sheet.total_keys=totals;
  });
}

async function saveTemplate(){
  collectEditor();
  if(!editing.id){ $("tplSaveMsg").textContent="请填写版式 ID"; return; }
  const isNew=editing._isNew;
  const url = isNew ? "/api/templates" : "/api/templates/"+editing.id;
  const method = isNew ? "POST" : "PUT";
  const payload={...editing}; delete payload._isNew;
  const res=await fetch(url,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  if(!res.ok){ const e=await res.json().catch(()=>({detail:res.statusText}));
    $("tplSaveMsg").textContent="保存失败："+(e.detail||""); return; }
  editing._isNew=false;
  $("tplSaveMsg").textContent="已保存 ✓";
  await loadTemplateList();
}

async function deleteTemplate(){
  if(!confirm("确认删除该版式？")) return;
  const res=await fetch("/api/templates/"+editing.id,{method:"DELETE"});
  if(!res.ok){ alert("删除失败（默认版式不可删）"); return; }
  editing=null; $("tplEditor").innerHTML='<p class="muted">选择左侧一套版式进行编辑，或新建。</p>';
  await loadTemplateList();
}

// initial
loadTemplates();
