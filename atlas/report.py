"""Render a portable, self-contained history report; no web server or dependencies."""

import base64
import hashlib
import json


def _csp_hash(source: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(source.encode("utf-8")).digest()).decode("ascii")


def render(report: dict) -> str:
    """Render a schema-v1 history export as HTML safe to share or open offline.

    Escape the JSON data island independently of JS string escaping: HTML sees
    </script> even inside a JSON string. No repository field is HTML markup.
    """
    if report.get("schema_version") != 1:
        raise ValueError("Expected Checkout Atlas history report schema version 1.")
    for key, kind in (("run", dict), ("commits", list), ("findings", list), ("events", list)):
        if not isinstance(report.get(key), kind):
            raise ValueError(f"Expected {key} to be a {kind.__name__}.")
    data = json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    for raw, escaped in (("&", r"\u0026"), ("<", r"\u003c"), (">", r"\u003e")):
        data = data.replace(raw, escaped)
    # Hashes cover exactly the bytes between the fixed opening/closing tags.
    policy = (f"default-src 'none'; script-src '{_csp_hash(_JS)}'; "
              f"style-src '{_csp_hash(_CSS)}'; connect-src 'none'; "
              "base-uri 'none'; form-action 'none'; object-src 'none'")
    return (_START.replace("__POLICY__", policy) + "<style>" + _CSS + "</style>"
            + _BODY + '<script type="application/json" id="atlas-data">' + data
            + "</script><script>" + _JS + "</script></body></html>\n")


_START = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="__POLICY__">
<title>Checkout Atlas | Checkout history</title>"""

_BODY = """
</head><body><header><div class="wrap mast"><div class="identity">
<svg viewBox="0 0 40 40" width="36" height="36" aria-hidden="true"><rect width="40" height="40" rx="10" fill="#17485e"/>
<path d="m7 28 8-16 5 9 5-11 8 18M9 29l7-8 6 6 5-9 5 11" fill="none" stroke="#c0eee4" stroke-width="2.3" stroke-linejoin="round"/></svg>
<span>Checkout Atlas</span></div><div class="mast-right"><span class="offline"><i></i> Offline report</span>
<button type="button" id="print" class="print">Print view</button></div></div></header>
<main class="wrap"><section class="route" aria-labelledby="route-title"><div class="route-intro"><div class="ref"><svg viewBox="0 0 19 19" width="15" height="15" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="5" cy="3" r="2"/><circle cx="5" cy="15" r="2"/><circle cx="15" cy="5" r="2"/><path d="M5 5v8m0-1c8 0 10-1 10-5"/></g></svg><bdi id="ref"></bdi></div>
<h1 id="route-title">Checkout history</h1><p id="scope"></p>
<div class="figures"><div><strong id="k-commits">–</strong><span>Commits</span></div><div><strong id="k-active">–</strong><span>At tip</span></div><div><strong id="k-past">–</strong><span>Historical only</span></div></div></div>
<div class="plot-box"><div class="plot-head"><h2>First-parent route</h2><span class="plot-key"><i></i> Findings per tree</span></div>
<svg id="timeline" viewBox="0 0 620 135" preserveAspectRatio="none" role="img" aria-label="Finding counts by commit, oldest to newest. Choose a commit from the Commits tab for details."></svg>
<div class="plot-foot"><span id="chart-start"></span><span id="chart-end"></span></div></div></section>
<section class="workspace" aria-label="Browse indexed history">
<div class="browser"><div class="tabs" role="group" aria-label="Record type"><button id="tab-find" type="button" aria-pressed="true">Risk register <span id="n-find"></span></button><button id="tab-commit" type="button" aria-pressed="false">Commits <span id="n-commit"></span></button></div>
<div class="filters"><label class="sr" for="search">Search records</label><div class="searchbox"><svg viewBox="0 0 20 20" width="17" height="17" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/><path d="m12 12 5 5"/></svg><input id="search" type="search" placeholder="Search paths, rules, owners…" autocomplete="off" spellcheck="false"></div>
<div id="find-filters" class="selectors"><label><span class="sr">Presence at tip</span><select id="presence"><option value="">All presence</option><option value="active">At tip</option><option value="past">Historical only</option></select></label>
<label><span class="sr">Rule</span><select id="rule"><option value="">All rules</option></select></label>
<label><span class="sr">Governance status</span><select id="status"><option value="">All statuses</option><option value="open">Open</option><option value="planned">Planned</option><option value="accepted">Accepted</option></select></label></div></div>
<div class="list-meta"><span id="matched" aria-live="polite"></span><button type="button" id="reset" hidden>Clear filters</button></div><div id="ledger"></div><div id="pages"></div></div>
<aside class="reader" id="detail" aria-label="Record details" tabindex="-1"></aside></section>
<footer><span>Checkout Atlas</span><span>Portable history report <b>/</b> Schema 1</span></footer></main>
<noscript>This report needs JavaScript for filtering. Enable it locally or export the index as JSON.</noscript>
"""

_CSS = """
:root{color-scheme:light;--ink:#182e39;--muted:#4f6571;--line:#cbd7da;--ocean:#164c62;--sea:#18635d;--paper:#fff;--ground:#f0f4f4;--mono:ui-monospace,SFMono-Regular,Consolas,monospace;font:15px/1.45 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--ground)}
*{box-sizing:border-box}body{margin:0}.wrap{width:min(1450px,calc(100% - clamp(28px,7vw,112px)));margin:auto}header{height:72px;background:white;border-bottom:1px solid var(--line)}.mast,.mast-right,.identity,.ref,.plot-head,.plot-foot,.plot-key,.offline,.tabs,.selectors,.list-meta,.fact-chips,.row-top,.event,.kv,.pager,footer{display:flex;align-items:center}.mast{height:100%;justify-content:space-between}.identity{gap:12px;font-weight:720;font-size:22px;letter-spacing:-1px}.mast-right{gap:24px}.offline{gap:7px;color:var(--sea);font-size:13px}.offline i,.plot-key i{display:inline-block;width:8px;height:8px;border-radius:50%;background:currentColor}
button,input,select{font:inherit;color:inherit}button,select{cursor:pointer}button{background:none;border:0}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #b96413;outline-offset:2px}button:disabled{opacity:.4;cursor:default}.print,.selectors select,.pager button{border:1px solid #c1cfd2;background:white;border-radius:6px;padding:6px 11px;font-size:13px}.print:hover,.pager button:hover:not(:disabled){background:#eef4f3}.route{margin:26px 0 24px;background:#17485e;color:#f3faf7;border-radius:14px;display:grid;grid-template-columns:minmax(280px,.82fr) minmax(0,1.18fr);overflow:hidden}.route-intro{padding:27px 0 26px clamp(22px,2.6vw,42px)}.ref{width:fit-content;max-width:100%;gap:7px;background:#27596d;border:1px solid #548191;border-radius:20px;padding:3px 10px;font:12px var(--mono);color:#daedea}.ref bdi{overflow-wrap:anywhere}.route h1{font-size:clamp(31px,3.3vw,55px);line-height:1.05;letter-spacing:-.058em;margin:13px 0 9px}.route-intro p{margin:0;max-width:46ch;color:#d1e2e4;line-height:1.45;font-size:14px}.figures{display:flex;gap:clamp(18px,3vw,55px);margin-top:21px}.figures>div{display:grid}.figures strong{font-size:28px;line-height:1.05;font-weight:580;font-variant-numeric:tabular-nums}.figures span{font-size:12px;color:#c8dade;margin-top:4px}
.plot-box{align-self:stretch;display:flex;flex-direction:column;justify-content:center;min-width:0;padding:24px clamp(22px,2.5vw,39px) 22px clamp(20px,2vw,36px);background:repeating-linear-gradient(90deg,transparent 0 44px,#92c2ce0a 44px 45px)}.plot-head,.plot-foot{justify-content:space-between;gap:10px}.plot-head h2{margin:0;font-size:17px;font-weight:620;letter-spacing:-.02em}.plot-key{color:#c5e6df;font-size:12px;gap:6px}.plot-key i{width:11px;height:3px;border-radius:1px;background:#93e1cf}#timeline{width:100%;height:135px;display:block;margin:10px 0 1px;overflow:visible;cursor:crosshair}.chart-grid{stroke:#548092;stroke-dasharray:2 5;stroke-width:1}.chart-y{fill:#c4dce0;font:12px var(--mono)}.chart-area{fill:#64cbbb;fill-opacity:.17}.chart-line{fill:none;stroke:#94e2d0;stroke-linejoin:round;stroke-width:2.7}.chart-dot{fill:#b6edda;stroke:#17485e;stroke-width:2}.chart-focus{fill:#fcd999;stroke:#17485e;stroke-width:2.3}.plot-foot{padding-left:29px;font:11px var(--mono);color:#d9e7e7}
.workspace{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);background:white;border:1px solid #c2d1d5;border-radius:12px;overflow:hidden}.browser{min-width:0}.reader{min-width:0;background:#f7faf9;border-left:1px solid var(--line);padding:24px clamp(18px,2.2vw,34px) 26px;align-self:stretch}.tabs{border-bottom:1px solid var(--line);padding:0 21px;gap:23px}.tabs button{padding:19px 2px 14px;font-size:16px;letter-spacing:-.025em;color:#596e77;font-weight:620;border-bottom:3px solid transparent}.tabs button[aria-pressed=true]{color:var(--ocean);border-bottom-color:#277c79}.tabs button span{display:inline-block;margin-left:3px;background:#e8eeee;color:#4a616c;padding:1px 6px;border-radius:9px;font:11px var(--mono)}.filters{padding:18px 22px 8px}.searchbox{display:flex;align-items:center;gap:9px;border:1px solid #afc1c6;border-radius:7px;padding:0 11px;background:#fff}.searchbox svg{fill:none;stroke:#667f87;stroke-width:1.6;flex:none}.searchbox input{width:100%;border:0;background:transparent;min-width:0;padding:8px 0;line-height:1.4;font-size:14px}.searchbox:focus-within{outline:2px solid #43887f;outline-offset:1px}.searchbox input:focus{outline:none}.selectors{gap:7px;flex-wrap:wrap;margin-top:9px}.selectors select{max-width:100%;padding:5px 7px;font-size:12px}.list-meta{justify-content:space-between;min-height:32px;margin:0 22px;color:var(--muted);font-size:12px}.list-meta button{font-size:12px;text-decoration:underline;color:var(--sea)}
.row{display:block;position:relative;width:100%;text-align:left;min-width:0;border-top:1px solid #dde5e6;padding:13px 23px 14px}.row:hover{background:#f4f8f7}.row[aria-pressed=true]{background:#e5f3ee;box-shadow:inset 4px 0 #2d8273}.row-top{justify-content:space-between;gap:9px;margin-bottom:5px}.rule-word{font-size:12px;color:#506471}.row-name{display:block;font:14px/1.45 var(--mono);overflow-wrap:anywhere;unicode-bidi:isolate;white-space:pre-wrap}.commit-name{font:600 15px/1.4 "Segoe UI",system-ui,sans-serif}.pill{display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border-radius:12px;font:600 11px/1.45 "Segoe UI",system-ui,sans-serif;white-space:nowrap}.pill.live{color:#834515;background:#fae8cb}.pill.past{color:#3c645d;background:#e0eee7}.pill.flag{color:#38546a;background:#e5ecf3}.row-extra{font:11px var(--mono);color:var(--muted);margin-left:5px}.reader-kicker{margin:0 0 12px;font-size:13px;color:var(--sea);font-weight:620}.reader h2{font-size:clamp(23px,2vw,31px);font-weight:630;line-height:1.17;letter-spacing:-.045em;margin:0 0 11px;overflow-wrap:anywhere}.fact-chips{gap:7px;flex-wrap:wrap}.reader h3{font-size:14px;letter-spacing:-.017em;margin:21px 0 7px}.path-list{list-style:none;padding:9px 12px;margin:0;background:#ebf0f0;border-radius:6px}.path-list li,.long-id{font:13px/1.6 var(--mono);overflow-wrap:anywhere;white-space:pre-wrap;unicode-bidi:isolate}.path-list li+li{border-top:1px solid var(--line);padding-top:4px;margin-top:4px}.helper,.empty p,.note{font-size:13px;color:var(--muted);margin:8px 0;line-height:1.5}.note{white-space:pre-wrap;overflow-wrap:anywhere}.kv{gap:10px;align-items:baseline;justify-content:space-between;border-bottom:1px solid #dde6e5;padding:5px 0;font-size:13px;overflow-wrap:anywhere}.kv span{color:var(--muted)}.kv strong{font-weight:550;text-align:right;min-width:0}.events{margin:0;padding:0;list-style:none}.event{position:relative;gap:10px;align-items:flex-start;padding:6px 0}.event::before{content:"";width:8px;height:8px;border:2px solid #499787;border-radius:50%;flex:none;margin-top:6px;background:#f7faf9}.event:not(:last-child)::after{content:"";position:absolute;width:1px;background:#b9ccca;left:5px;top:22px;bottom:-8px}.event strong{font-size:13px;font-weight:620}.event p{margin:1px 0;color:var(--muted);font-size:12px}.linklike{color:#14665f;text-decoration:underline;text-underline-offset:2px;padding:0;text-align:left;overflow-wrap:anywhere;font:inherit}.event .linklike{font-size:12px}.pager{justify-content:center;gap:10px;flex-wrap:wrap;padding:11px;border-top:1px solid var(--line);font-size:12px}.empty{padding:18px 23px 27px}.empty strong{font-size:16px}footer{justify-content:space-between;color:var(--muted);font-size:12px;padding:18px 1px 26px;gap:10px}footer b{font-weight:400;color:#82979b;margin:0 6px}.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}[hidden]{display:none!important}
@media(max-width:850px){.route{grid-template-columns:1fr 1.08fr}.route-intro{padding:23px}.plot-box{padding:20px 18px 20px 0}.workspace{grid-template-columns:1fr .95fr}.tabs,.filters,.list-meta{padding-left:16px;padding-right:16px}.list-meta{margin:0}.row{padding-left:17px;padding-right:16px}}
@media(max-width:660px){header{height:59px}.identity{font-size:19px;gap:8px}.identity svg{width:30px}.mast-right{gap:10px}.offline{font-size:11px}.print{font-size:11px;padding:5px 7px}.route{display:block;margin:16px 0}.route-intro{padding:20px 20px 12px}.route h1{font-size:39px}.figures{gap:33px;margin-top:16px}.figures strong{font-size:23px}.plot-box{padding:13px 20px 17px;border-top:1px solid #366879}#timeline{height:83px;margin-top:5px}.plot-head h2{font-size:15px}.plot-key{font-size:11px}.workspace{display:block}.reader{border-left:0;border-top:1px solid var(--line)}.row{padding-block:10px}.reader h2{font-size:24px}.selectors{gap:5px}.plot-foot{font-size:10px}.tabs button{padding-top:15px}footer{font-size:10px}}
@media print{header,.print,.filters,.tabs,#pages,#reset,footer{display:none}.wrap{width:100%}.route{break-inside:avoid;color:black;background:white;border:1px solid #778}.route-intro p,.figures span,.plot-key,.plot-foot,.plot-head,.ref{color:black}.plot-box{background:#17485e;print-color-adjust:exact}.plot-head,.plot-key,.plot-foot{color:white}.workspace{display:block}.reader{border:0;border-top:1px solid #888}.row{break-inside:avoid}.row[aria-pressed=false]{display:none}.list-meta{display:none}}
"""

_JS = r"""
(() => {
"use strict";
const $=id=>document.getElementById(id);
const {run,commits,findings,events}=JSON.parse($("atlas-data").textContent);
const dict=new Map([
  ["alias",["Spelling collision","Case-folding or Unicode normalization can map these distinct spellings to the same path."]],
  ["windows-device",["Reserved device name","Windows reserves this component as a device, even with some extensions."]],
  ["windows-trailing",["Trailing dot or space","Windows may strip the last dot or space from this component. Trailing spaces appear as ␠."]],
  ["windows-character",["Restricted character","This component contains a character unavailable in ordinary Windows filenames."]],
  ["non-utf8",["Non-UTF-8 name","This path contains bytes outside UTF-8. Escaped byte values preserve the original spelling."]]
]);
const O=new Map(commits.map(x=>[x.oid,x])), F=new Map(findings.map(x=>[x.id,x]));
const grouped=(key)=>{const m=new Map();for(const e of events){if(!m.has(e[key]))m.set(e[key],[]);m.get(e[key]).push(e)}return m};
const byFinding=grouped("finding_id"),byCommit=grouped("oid");
// Render controls and undecodable bytes visibly. Do not normalize path spellings.
const vis=(v)=>String(v??"").replace(/[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u202a-\u202e\u2060-\u206f\ud800-\udfff\ufeff]/gu,c=>{
  const n=c.charCodeAt(0);return n>=0xdc80&&n<=0xdcff?"\\x"+(n-0xdc00).toString(16):"\\u"+n.toString(16).padStart(4,"0");
});
const pathText=x=>vis(x).replace(/ +(?=\/|$)/g,s=>"␠".repeat(s.length));
const node=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e};
const short=s=>String(s??"").slice(0,9);
const day=s=>vis(s).slice(0,10);
const label=r=>dict.get(r)?.[0]??vis(r);
const count=n=>Number(n||0).toLocaleString("en-US");
const state={tab:"find",id:null,page:0};const size=16;
const ordered=[...findings].sort((a,b)=>Number(b.active)-Number(a.active)||String(a.rule).localeCompare(String(b.rule))||vis(a.paths?.[0]).localeCompare(vis(b.paths?.[0])));
const recent=[...commits].reverse();
const btn=(txt,cl,fn)=>{const b=node("button",cl,txt);b.type="button";b.addEventListener("click",fn);return b};
const pill=(txt,cls)=>node("span","pill "+cls,txt);
const presence=f=>pill(f.active?"At tip":"Historical only",f.active?"live":"past");
const eventLabel={introduced:"Introduced",resolved:"Resolved",changed:"Membership changed",observed:"Observed at boundary"};
const boundaryText={root:"Indexed from the root commit along the first-parent chain.",window:"Limited history window. Findings at its start are observations, not proven introductions.",shallow:"Shallow history. Findings at the clone boundary are observations, not proven introductions."};
$("ref").textContent=vis(run.ref||"HEAD");$("scope").textContent=boundaryText[run.boundary]??"First-parent history; the starting boundary is unknown.";
$("n-find").textContent=count(findings.length);$("n-commit").textContent=count(commits.length);
$("k-commits").textContent=count(commits.length);$("k-active").textContent=count(findings.filter(f=>f.active).length);$("k-past").textContent=count(findings.filter(f=>!f.active).length);
for(const r of [...new Set(findings.map(f=>f.rule))].sort()){const o=node("option","",vis(r));o.value=r;$("rule").append(o)}
const chart=$("timeline"),ns="http://www.w3.org/2000/svg";
function svg(type,attrs,text){const z=document.createElementNS(ns,type);for(const [k,v] of Object.entries(attrs))z.setAttribute(k,String(v));if(text!==undefined)z.textContent=text;return z}
function route(){
 chart.replaceChildren();if(!commits.length){chart.append(svg("text",{x:32,y:72,class:"chart-y"},"No indexed commits"));return}
 const peak=commits.reduce((n,c)=>Math.max(n,c.finding_count),0),high=Math.max(1,peak),l=32,r=605,t=13,b=117,N=commits.length;
 const x=i=>N===1?(l+r)/2:l+i*(r-l)/(N-1),y=c=>b-c.finding_count*(b-t)/high;
 for(const tick of new Set([0,Math.round(high/2),high])){const h=b-tick*(b-t)/high;chart.append(svg("path",{d:`M${l} ${h} H${r}`,class:"chart-grid"}),svg("text",{x:l-8,y:h+4,class:"chart-y","text-anchor":"end"},tick))}
 // Bucket extrema preserve peaks without emitting one DOM element per commit.
 const points=new Set([0,N-1]);const stride=Math.max(1,Math.ceil(N/240));
 for(let i=0;i<N;i+=stride){let lo=i,hi=i;for(let j=i+1;j<Math.min(i+stride,N);j++){if(commits[j].finding_count<commits[lo].finding_count)lo=j;if(commits[j].finding_count>commits[hi].finding_count)hi=j}points.add(lo);points.add(hi)}
 const indices=[...points].sort((a,b)=>a-b);const line=indices.map((i,j)=>(j?"L":"M")+x(i).toFixed(2)+" "+y(commits[i]).toFixed(2)).join(" ");
 chart.append(svg("path",{d:line+` L${x(N-1)} ${b} L${x(0)} ${b} Z`,class:"chart-area"}),svg("path",{d:line,class:"chart-line"}));
 const focus=state.tab==="commit"?commits.findIndex(c=>c.oid===state.id):-1;
 for(const i of indices){if(N>25&&i!==0&&i!==N-1&&i!==focus)continue;
 const dot=svg("circle",{cx:x(i),cy:y(commits[i]),r:i===focus?5.8:4.5,class:i===focus?"chart-focus":"chart-dot"});dot.append(svg("title",{},short(commits[i].oid)+" | "+vis(commits[i].subject)+" | findings: "+commits[i].finding_count));chart.append(dot)}
 if(focus>=0&&!points.has(focus))chart.append(svg("circle",{cx:x(focus),cy:y(commits[focus]),r:5.8,class:"chart-focus"}));
 $("chart-start").textContent=(run.boundary==="root"?"Root":"Boundary")+" / "+short(commits[0].oid);$("chart-end").textContent="Tip / "+short(commits[N-1].oid);
}
chart.addEventListener("click",e=>{const n=commits.length;if(!n)return;const box=chart.getBoundingClientRect(),at=((e.clientX-box.left)*620/box.width-32)/573;select("commit",commits[Math.max(0,Math.min(n-1,Math.round(at*(n-1))))].oid,true)});
function filtered(){
 const term=$("search").value.trim().toLowerCase(),matches=v=>vis(v).toLowerCase().includes(term);
 if(state.tab==="commit")return recent.filter(c=>!term||[c.oid,c.subject,c.date,c.tree].some(matches));
 return ordered.filter(f=>{
 if($("presence").value&&f.active!==($("presence").value==="active"))return false;
 if($("rule").value&&f.rule!==$("rule").value)return false;if($("status").value&&f.status!==$("status").value)return false;
 return !term||[f.id,f.rule,label(f.rule),f.owner,f.note,f.status,...(f.paths||[]).map(pathText)].some(matches);
 });
}
const key=x=>state.tab==="commit"?x.oid:x.id;
function clear(){for(const id of ["search","presence","rule","status"])$(id).value="";state.page=0}
function select(tab,id,follow=false){
 const differs=state.tab!==tab;state.tab=tab;if(differs||follow)clear();
 state.id=id;const i=filtered().findIndex(x=>key(x)===id);state.page=Math.max(0,Math.floor(i/size));draw();
 if(window.matchMedia("(max-width:660px)").matches){$("detail").focus({preventScroll:true});$("detail").scrollIntoView({block:"start"})}
}
function swap(tab){if(tab===state.tab)return;state.tab=tab;state.id=null;clear();draw()}
$("tab-find").onclick=()=>swap("find");$("tab-commit").onclick=()=>swap("commit");$("print").onclick=()=>window.print();$("reset").onclick=()=>{clear();draw()};
for(const id of ["presence","rule","status"])$(id).onchange=()=>{state.page=0;state.id=null;draw()};$("search").oninput=()=>{state.page=0;state.id=null;draw()};
function empty(title,copy){const el=node("div","empty");el.append(node("strong","",title),node("p","",copy));return el}
function row(x,fc){
 const b=btn("","row",()=>select(state.tab,key(x)));b.setAttribute("aria-pressed",String(key(x)===state.id));const top=node("span","row-top");
 if(fc){top.append(node("span","rule-word",label(x.rule)),presence(x));b.append(top);
 const nm=node("span","row-name",pathText((x.paths||[])[0]??"—"));if((x.paths||[]).length>1)nm.append(node("span","row-extra","+"+(x.paths.length-1)+" more"));b.append(nm)}
 else{top.append(node("span","rule-word",short(x.oid)+" / "+day(x.date)),pill(count(x.finding_count)+" at tree",x.finding_count?"live":"past"));b.append(top,node("span","row-name commit-name",vis(x.subject)||"(no subject)"))}
 return b;
}
function kv(left,right,mono=false){const z=node("div","kv");z.append(node("span","",left),node("strong",mono?"long-id":"",vis(right)));return z}
function paths(list){const z=node("ul","path-list");for(const p of list||[])z.append(node("li","",pathText(p)));return z}
const sub=txt=>node("h3","",txt);
function findingDetail(r,f){
 r.append(node("p","reader-kicker","Finding detail"),node("h2","",label(f.rule)));const chips=node("div","fact-chips");chips.append(presence(f),pill(vis(f.status||"open"),"flag"));r.append(chips);
 if(dict.has(f.rule))r.append(node("p","helper",dict.get(f.rule)[1]));
 r.append(sub("Affected spellings"),paths(f.paths));
 if(f.owner||f.note){r.append(sub("Governance"));if(f.owner)r.append(kv("Owner",f.owner));if(f.note)r.append(node("p","note",vis(f.note)))}
 r.append(sub("History on this route"));const seq=node("ol","events");
 for(const e of byFinding.get(f.id)||[]){const c=O.get(e.oid),line=node("li","event"),info=node("div");info.append(node("strong","",eventLabel[e.kind]||vis(e.kind)),node("p","",day(c?.date)));
 info.append(btn(short(e.oid)+" / "+vis(c?.subject||"Inspect commit"),"linklike",()=>select("commit",e.oid,true)));line.append(info);seq.append(line)}
 if(!seq.childElementCount)r.append(node("p","helper","No transitions recorded in this window."));else r.append(seq);
 const details=node("details");details.append(node("summary","helper","Finding identifier"),node("div","long-id",vis(f.id)));r.append(details);
}
function commitDetail(r,c){
 r.append(node("p","reader-kicker","Commit detail"),node("h2","",vis(c.subject)||"(no subject)"));const ch=node("div","fact-chips");ch.append(pill(short(c.oid),"flag"),pill(count(c.finding_count)+" findings",c.finding_count?"live":"past"));r.append(ch,sub("Indexed snapshot"),kv("Commit date",c.date),kv("Leaf paths",count(c.path_count)),kv("Tree",c.tree,true));
 if(c.parent)r.append(kv("First parent",c.parent,true));else if(run.boundary!=="root"&&commits[0]?.oid===c.oid)r.append(kv("First parent","Outside the index"));
 const seq=node("ol","events");for(const e of byCommit.get(c.oid)||[]){const f=F.get(e.finding_id),line=node("li","event"),info=node("div");info.append(node("strong","",(eventLabel[e.kind]||vis(e.kind))+" / "+label(e.rule)));if(f) info.append(node("p","", ""),btn("Inspect finding","linklike",()=>select("find",e.finding_id,true)));
 if(e.previous_paths?.length)info.append(node("p","","Previous spellings"),paths(e.previous_paths));if(e.paths?.length)info.append(paths(e.paths));line.append(info);seq.append(line)}
 r.append(sub("Changes at this commit"));if(seq.childElementCount)r.append(seq);else r.append(node("p","helper","No finding transitions at this commit."));
 const details=node("details");details.append(node("summary","helper","Full commit identifier"),node("div","long-id",vis(c.oid)));r.append(details);
}
function draw(){
 const fc=state.tab==="find";$("tab-find").setAttribute("aria-pressed",String(fc));$("tab-commit").setAttribute("aria-pressed",String(!fc));$("find-filters").hidden=!fc;
 $("search").placeholder=fc?"Search paths, rules, owners…":"Search commit, date or subject…";const all=filtered();const total=fc?findings.length:commits.length;
 if(!all.some(x=>key(x)===state.id))state.id=all[0]?key(all[0]):null;const pageCount=Math.ceil(all.length/size);state.page=Math.min(Math.max(0,state.page),Math.max(0,pageCount-1));
 const from=state.page*size,to=Math.min(from+size,all.length);$("matched").textContent=(pageCount>1?(from+1)+"–"+to+" of ":"")+count(all.length)+" "+(fc?(all.length===1?"finding":"findings"):(all.length===1?"commit":"commits"))+(all.length!==total?" / "+count(total)+" indexed":"");
 $("reset").hidden=!["search","presence","rule","status"].some(id=>$(id).value);const list=$("ledger");list.replaceChildren();if(!all.length)list.append(empty(total?"No matching records":fc?"No findings in this history":"No commits indexed",total?"Clear filters or try another search.":fc?"Every indexed tree passed the configured path policy.":"Index a Git ref and export a new report."));
 for(const x of all.slice(from,to))list.append(row(x,fc));const pages=$("pages");pages.replaceChildren();if(pageCount>1){const p=node("div","pager");for(const [txt,delta] of [["Previous", -1],["Next",1]]){const b=btn(txt,"",()=>{state.page+=delta;state.id=key(all[state.page*size]);draw()});b.disabled=state.page+delta<0||state.page+delta>=pageCount;p.append(b)}p.append(node("span","","Page "+(state.page+1)+" of "+pageCount));pages.append(p)}
 const r=$("detail");r.replaceChildren();if(!state.id)r.append(empty("Record details",fc?"Select a finding to inspect its spellings and history.":"Select a commit to inspect its tree and changes."));else if(fc)findingDetail(r,F.get(state.id));else commitDetail(r,O.get(state.id));route();
}
draw();
})();
"""
