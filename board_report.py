"""Tabbed dashboard on top of hooks_report.py data (the hooks report itself is not changed).

- Overview: the original hooks_*.html as is (in an iframe).
- Creative map: time runs horizontally, each body is a lane, inside a lane there is a row per hook.
  A dot is a video (size = EU reach, color = type), branches are new hooks on a body, a dashed line between lanes is
  a hook moved to another body. Zoom, drag, filters; a click opens the video card.
- What's growing: new videos in 7/14/30 days, new by day (real data), daily reach build-up and the 7-day gain
  (a model for now: Meta gives only the total as of the collection date, daily history accumulates in reach_history).
- Geography & audience: reach by gender and age, audience of bodies, per country — ads, active ads, reach (EU and UK only),
  iOS vs Android, groups Tier-1 Europe, English-speaking, Tier-1 Asia, Latin America. Data: the database and the geo_probe.py probe.
- Scale: ranking of bodies or hooks by pace (EU reach per day live) and by advertiser behavior;
  sortable by any column in both directions:
  ads, languages, new hooks, lifetime, mini launch timeline, status.

Reach is eu_total_reach from Ad Library: cumulative as of the snapshot date, no daily dynamics.

    python board_report.py --src data/reports/hooks_wos_ios.html --out data/reports/board_wos_ios.html
"""
import argparse
import json
import os

from history_report import load

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Creatives — __TITLE__</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--other:#b4b4b4;--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--chip:#eef3fb;--pre:rgba(0,0,0,.04);--lane:rgba(0,0,0,.025)}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--other:#5c5c5c;--chip:#22262d;--pre:rgba(255,255,255,.05);--lane:rgba(255,255,255,.03)}}
html,body{height:100%}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.top{position:sticky;top:0;z-index:30;background:var(--surface-1);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:18px;padding:0 20px;height:46px}
.top b{font-size:15px}.top .meta{color:var(--text-secondary);font-size:12px;margin-left:auto}
.tab{border:0;background:none;color:var(--text-secondary);font:inherit;font-weight:600;padding:0 4px;height:46px;border-bottom:2px solid transparent;cursor:pointer}
.tab[aria-selected=true]{color:var(--text-primary);border-color:var(--s1)}
#p-overview iframe{display:block;width:100%;height:calc(100vh - 76px);border:0}
.wrap{padding:14px 20px 40px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:0 0 12px}
.filters{display:flex;flex-wrap:wrap;gap:10px 22px;align-items:flex-start}
.fg{display:flex;flex-direction:column;gap:4px}.fg>label{font-size:12px;color:var(--text-secondary)}
.chips{display:flex;flex-wrap:wrap;gap:4px;max-width:520px}
.chip{border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);border-radius:14px;padding:2px 10px;cursor:pointer;font:inherit;font-size:12px}
.chip[aria-pressed=true]{background:var(--chip);border-color:var(--s1);font-weight:600}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}
select,.btn{font:inherit;font-size:12px;padding:3px 8px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)}
.btn{cursor:pointer}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden}.seg button{border:0;background:var(--surface-1);color:var(--text-primary);font:inherit;font-size:12px;padding:3px 10px;cursor:pointer}
.seg button[aria-pressed=true]{background:var(--chip);font-weight:600}
.muted{color:var(--text-secondary)}.notes{margin:8px 0 0;padding-left:18px;font-size:12px;color:var(--text-secondary);max-width:1000px}.notes b{color:var(--text-primary)}
a{color:var(--s1)}
/* map */
.map{display:grid;grid-template-columns:185px minmax(0,1fr);border:1px solid var(--border);border-radius:10px;background:var(--surface-1);overflow:hidden}
.labs{border-right:1px solid var(--grid)}
.lab{position:relative;box-sizing:border-box;border-bottom:1px solid var(--axis);cursor:pointer;font-size:12px;overflow:hidden}
.lab-h{display:flex;gap:6px;align-items:center;padding:0 8px 0 4px;height:56px;box-sizing:border-box}.car{color:var(--s1);width:14px;flex:none;font-size:15px;line-height:1}
.lab.open{background:var(--lane);box-shadow:inset 3px 0 0 var(--s1)}.lab.open .lab-h{background:var(--chip)}
.lanehit{fill:transparent;cursor:pointer}.lanehit:hover{fill:var(--chip);fill-opacity:.55}
.band-l{position:absolute;left:14px;right:0;box-sizing:border-box;border-left:4px solid;display:flex;align-items:center;padding-left:8px;font-weight:600}
.lab-h:hover{background:var(--chip)}.lab img{height:40px;width:23px;object-fit:cover;border-radius:3px;flex:none}
.lab b{font-size:13px}
.axh{height:26px;border-bottom:1px solid var(--axis);box-sizing:border-box}
.scroll{overflow-x:auto;overflow-y:hidden;cursor:grab}.scroll.drag{cursor:grabbing}
.scroll svg{display:block}.scroll text{fill:var(--text-secondary);font-size:11px;user-select:none}
.node{cursor:pointer;stroke:var(--surface-1);stroke-width:1.2}
.node.dim{opacity:.15}.node.sel{stroke:var(--text-primary);stroke-width:2.2}
.tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;z-index:50;max-width:280px}
.tip b{display:block;margin-bottom:3px}.tip div{display:flex;gap:10px;justify-content:space-between}
.det{position:fixed;right:16px;bottom:16px;width:330px;z-index:40;background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:12px;box-shadow:0 8px 28px rgba(0,0,0,.22);font-size:13px;display:none}
.det .fr{display:flex;gap:3px;margin-bottom:8px}.det .fr img{height:128px;border-radius:4px}
.det .x{position:absolute;top:6px;right:8px;border:0;background:none;font-size:18px;cursor:pointer;color:var(--text-secondary)}
.det dl{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;margin:6px 0 0}.det dt{color:var(--text-secondary)}.det dd{margin:0}
/* scale */
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:middle}
th{font-size:12px;color:var(--text-secondary);font-weight:600;white-space:nowrap;cursor:pointer;position:sticky;top:46px;background:var(--surface-1);z-index:5}
th.on:after{content:" ↓"}th.on.up:after{content:" ↑"}
.tab{white-space:nowrap}.upd{display:flex;flex-wrap:wrap;gap:4px 18px;padding:5px 20px;font-size:12px;color:var(--text-secondary);background:var(--chip);border-bottom:1px solid var(--border)}.upd .ust{margin-left:auto;font-size:11px;opacity:.85}.upd .ust.bad{color:#c0392b;opacity:1}.upd b{color:var(--text-primary);font-weight:600}
.fg[hidden]{display:none}.geof{white-space:nowrap;font-size:12px;color:var(--text-secondary)}.geof select{font:inherit;font-size:12px;padding:2px 6px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)}
.model{border:1px dashed var(--warning);border-radius:10px;padding:10px 14px;margin:0 0 12px;font-size:13px;max-width:1000px}.model b{color:var(--warning)}
.two{display:grid;grid-template-columns:minmax(300px,2fr) 3fr;gap:12px;margin:0 0 12px}@media(max-width:900px){.two{grid-template-columns:1fr}}
.pyr{display:grid;grid-template-columns:1fr 46px 1fr;gap:5px 8px;align-items:center;font-size:12px}.pyr i{display:block;height:12px;border-radius:3px}
.pyr .l{display:flex;justify-content:flex-end;align-items:center;gap:6px}.pyr .r{display:flex;align-items:center;gap:6px}.pyr .a{text-align:center;color:var(--text-secondary)}
.dayrow{display:flex;gap:12px;align-items:center;padding:6px 0;border-bottom:1px solid var(--grid);font-size:13px}.dayrow b{width:60px;flex:none}.dayrow img{height:44px;border-radius:3px;cursor:pointer}
.dayrow .th{display:flex;gap:3px;flex-wrap:wrap}.dlt{font-size:11px;margin-left:4px}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.go{cursor:pointer}tr.go:hover{background:var(--chip)}
td img{height:52px;border-radius:3px;vertical-align:middle}
.tb{display:flex;align-items:center;gap:8px;min-width:190px}.tb i{display:block;height:10px;border-radius:0 4px 4px 0;background:var(--s1)}
.tb span{font-variant-numeric:tabular-nums;white-space:nowrap}
.badge{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;font-size:12px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:0 0 12px}
.kpi{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:10px 14px}
.kpi .v{font-size:24px;font-weight:600}.kpi .l{color:var(--text-secondary);font-size:12px}
table.cmp th{position:static;white-space:nowrap}table.cmp td{white-space:nowrap}
</style></head><body class="viz-root">
<div class="top"><b id="ttl">__TITLE__</b><select id="proj" hidden title="Project and platform" style="font:inherit;font-weight:600;font-size:15px;padding:3px 6px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)"></select>
 <button class="tab" data-t="overview">Overview</button><button class="tab" data-t="map">Creative map</button><button class="tab" data-t="scale">Scale</button><button class="tab" data-t="grow">What's growing</button><button class="tab" data-t="geo" id="tab-geo">Geography &amp; audience</button><button class="tab" data-t="cmp" id="tab-cmp" hidden>Project comparison</button>
 <label class="geof" id="geo-f" hidden>Count reach in <select id="f-geo"></select></label>
 <span class="meta" id="meta"></span></div>
<div class="upd" id="upd" hidden></div>
<div id="p-overview" hidden><iframe data-src="__MAIN__" title="Overview"></iframe></div>
<div id="p-work" class="wrap" hidden>
 <div class="card filters">
  <div class="fg"><label>Video language</label><div class="chips" id="f-lang"></div></div>
  <div class="fg"><label>Creative type</label><div class="chips" id="f-kind"></div></div>
  <div class="fg" id="fg-us"><label title="Meta does not publish reach for the US — we only know whether an ad was shown there. &quot;US only&quot;: ran in the US and in none of the Tier-1 Europe countries; the reach threshold is not applied to these.">US (shown or not, no reach data)</label><div class="chips" id="f-us"></div></div>
  <div class="fg ms"><label>First shown</label><div class="chips" id="f-per"></div></div>
  <div class="fg ms"><label>Video reach from</label><select id="f-reach"><option value="0">any</option><option value="1000">1K</option><option value="10000" selected>10K</option><option value="100000">100K</option><option value="1000000">1M</option></select></div>
  <div class="fg ms"><label>&nbsp;</label><label class="muted"><input type="checkbox" id="f-act"> only with active ads</label></div>
 </div>
 <div id="p-map" hidden></div>
 <div id="p-scale" hidden></div>
 <div id="p-grow" hidden></div>
</div>
<div id="p-geo" class="wrap" hidden></div>
<div id="p-cmp" class="wrap" hidden></div>
<div class="tip" id="tip"></div><div class="det" id="det"></div>
<script src="update_status.js"></script>
<script src="boards.js"></script>
<script>
const D=__DATA__,WIN="__WIN__",C=__GEO__;
const V=D.videos,SNAP=D.snap,RECENT=D.recent_d||14;
const KINDS=["новое тело","новый хук на старом теле","перенос хука на другое тело","локализация","перезапуск"];
const KSHORT=["New body","New hook","Hook move","Localization","Relaunch"];const KFULL=["New body","New hook on an old body","Hook moved to another body","Localization","Relaunch"];const kn=v=>KFULL[v.k]||v.kind; // display names; KINDS stay as data keys
const KCOL=["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)"];
const MG=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const dn=s=>Math.round(Date.parse(s+"T00:00:00Z")/864e5),ds=n=>new Date(n*864e5).toISOString().slice(0,10);
const dd=n=>{const d=new Date(n*864e5);return d.getUTCDate()+" "+MG[d.getUTCMonth()]};
const S0=dn(SNAP),W0=dn(WIN);
const fmt=n=>Math.round(n).toLocaleString("en-US");
const fr=n=>n>=1e6?(n/1e6).toFixed(n>=1e7?0:1)+"M":n>=1e3?Math.round(n/1e3)+"K":String(Math.round(n));
const pl=(n,a,b)=>n===1?a:b;
const el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else if(k.startsWith("on"))e[k]=v;else e.setAttribute(k,v)}for(const x of c)if(x!=null&&x!==false)e.append(x);return e};
const NS="http://www.w3.org/2000/svg";const sv=(t,a={},style)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(style)e.setAttribute("style",style);return e};
// plain http.server drops connections on a burst of requests — retry loading the frame
const img=src=>{const i=el("img",{src,loading:"lazy",alt:""});let n=0;i.onerror=()=>{if(n++<4)setTimeout(()=>{i.src=src+"?r="+n},300*n+Math.random()*400)};return i};
const adUrl=v=>"https://www.facebook.com/ads/library/?id="+v.ad;
const $=id=>document.getElementById(id);

V.forEach(v=>{v.s=dn(v.start);v.alive=v.active>0;v.e=v.alive?S0:dn(v.stop||SNAP);v.life=v.e-v.s+1;v.k=KINDS.indexOf(v.kind)});
// labels H…/B… — same numbering as in the main report (by number of videos, descending)
function labels(key,p){const c={};V.forEach(v=>{if(v[key]!=null)c[v[key]]=(c[v[key]]||0)+1});const ids=Object.keys(c).sort((a,b)=>c[b]-c[a]||a-b);const m={};ids.forEach((id,k)=>m[id]=p+(k+1));return m}
const HL=labels("hook","Hook "),BL=labels("body","Body ");const lnum=s=>+String(s).replace(/\D/g,"");
$("meta").textContent=`snapshot ${dd(S0)} ${SNAP.slice(0,4)} · ${fmt(V.length)} ${pl(V.length,"video","videos")}`;

// ---- filters
const st={lang:new Set(),kind:new Set(),us:"",from:0,reach:10000,act:false,tab:"overview",geo:""};
const LANGS=Object.entries(V.reduce((a,v)=>(a[v.lang||"?"]=(a[v.lang||"?"]||0)+1,a),{})).sort((a,b)=>b[1]-a[1]);
LANGS.forEach(([l,n])=>{const b=el("button",{class:"chip","aria-pressed":"false",text:`${l} · ${n}`});b.onclick=()=>{st.lang.has(l)?st.lang.delete(l):st.lang.add(l);b.setAttribute("aria-pressed",st.lang.has(l));draw()};$("f-lang").append(b)});
KINDS.forEach((k,i)=>{const b=el("button",{class:"chip","aria-pressed":"false"},el("span",{class:"dot",style:`background:${KCOL[i]}`}),KSHORT[i]);b.onclick=()=>{st.kind.has(k)?st.kind.delete(k):st.kind.add(k);b.setAttribute("aria-pressed",st.kind.has(k));draw()};$("f-kind").append(b)});
[["all",0],[`from ${dd(W0)}`,W0],["30 days",S0-30],["14 days",S0-14]].forEach(([t,f],i)=>{const b=el("button",{class:"chip","aria-pressed":String(i===0),text:t});b.onclick=()=>{st.from=f;$("f-per").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));draw()};$("f-per").append(b)});
$("f-reach").onchange=e=>{st.reach=+e.target.value;draw()};$("f-act").onchange=e=>{st.act=e.target.checked;draw()};
// US: "US only" — the video ran in the US and in no Tier-1 Europe country; its EU reach is near zero, so the reach threshold is not applied
const usOk=(v,g=st.us)=>!g||(g==="in"?v.us_ads>0:g==="out"?v.geo==="eu":v.geo==="us");
if(D.geo_known)[["","all"],["in","runs in US"],["out","not in US"],["only","US only"]].forEach(([val,lab],i)=>{
 const b=el("button",{class:"chip","aria-pressed":String(i===0),text:val?`${lab} · ${V.filter(v=>usOk(v,val)).length}`:lab});
 b.onclick=()=>{st.us=val;$("f-us").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));draw()};$("f-us").append(b)});
else $("fg-us").style.display="none";
const filtered=()=>V.filter(v=>(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v)&&v.s>=st.from&&(st.us==="only"||v.reach>=st.reach)&&(!st.act||v.alive));

// table header: click sorts, second click reverses
const hdr=(cols,s,redraw)=>{const hr=el("tr");cols.forEach(([k,t,c])=>{const on=k&&k===s.sort;const th=el("th",{class:(c||"")+(on?(s.dir>0?" on up":" on"):""),text:t,title:k?"Sort; click again to reverse":""});
 if(k)th.onclick=()=>{if(s.sort===k)s.dir=-(s.dir||-1);else{s.sort=k;s.dir=-1}redraw()};else th.style.cursor="default";hr.append(th)});return hr};
// reach in the selected countries (Meta's per-ad breakdown); no selection — total EU and UK reach
const T1=new Set("GB DE FR IT ES NL SE NO DK FI CH AT BE IE".split(" ")),T2=new Set("PL PT CZ GR HU RO SK SI HR LU".split(" "));
const tier=c=>T1.has(c)?"t1":T2.has(c)?"t2":"rest";
V.forEach(v=>v.reach0=v.reach);
function applyGeo(){const g=st.geo;V.forEach(v=>{v.reach=!g?v.reach0:Object.entries(v.rc||{}).reduce((a,[c,r])=>a+(g==="t1"||g==="t2"||g==="rest"?(tier(c)===g?r:0):c===g?r:0),0)})}

// ---- groups
function mk(vs,key){const M=new Map();vs.slice().sort((a,b)=>a.s-b.s||a.i-b.i).forEach(v=>{const id=v[key];if(id==null)return;if(!M.has(id))M.set(id,[]);M.get(id).push(v)});
 const L=key==="body"?BL:HL,C=key==="body"?D.body_centers:D.hook_centers;
 return [...M].map(([id,m])=>{const g={key,id,m,label:L[id],n:m.length,first:m[0].s,last:m[m.length-1].s,end:Math.max(...m.map(v=>v.e)),alive:m.some(v=>v.alive),
  reach:m.reduce((a,v)=>a+v.reach,0),best:Math.max(...m.map(v=>v.reach)),ads:m.reduce((a,v)=>a+v.ads,0),active:m.reduce((a,v)=>a+v.active,0),us:m.reduce((a,v)=>a+(v.us_ads||0),0),
  langs:new Set(m.map(v=>v.lang||"?")).size,other:new Set(m.map(v=>key==="body"?v.hook:v.body).filter(x=>x!=null)).size};
  g.life=g.end-g.first+1;g.tempo=g.reach/g.life;
  g.status=!g.alive?2:S0-g.last<=RECENT?0:1;
  const c=C[id];g.center=c!=null&&V[c]&&V[c][key]===id?V[c]:m[0];g.frame=key==="body"?g.center.th_body:g.center.th[0];return g})}
const STAT=[["scaling now","var(--good)","▲"],["holding, no new videos","var(--warning)","■"],["stopped","var(--other)","✕"]];
const badge=s=>el("span",{class:"badge"},el("span",{class:"dot",style:`background:${STAT[s][1]};margin:0`}),STAT[s][2]+" "+STAT[s][0]);

const tip=$("tip");
function showTip(e,title,rows){tip.replaceChildren(el("b",{text:title}),...rows.map(([l,v])=>el("div",{},el("span",{class:"muted",text:l}),el("span",{text:String(v)}))));
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-300)+"px";tip.style.top=Math.min(e.clientY+14,innerHeight-170)+"px"}
const hideTip=()=>tip.style.display="none";

// ---- video card
function detail(v){const d=$("det");if(!v){d.style.display="none";ms.sel=null;return}
 d.replaceChildren(el("button",{class:"x",text:"×",onclick:()=>{detail(null);drawMap()}}),
  el("div",{class:"fr"},...v.th.map(img),img(v.th_body)),
  el("div",{},el("span",{class:"dot",style:`background:${KCOL[v.k]}`}),el("b",{text:kn(v)})),
  v.title?el("div",{class:"muted",text:'"'+v.title.slice(0,90)+'"'}):null,
  el("dl",{},...[["hook",v.hook==null?"no hook":HL[v.hook]+(v.hook_known?` · ${v.hook_s} s`:" · not separated")],["body",BL[v.body]],["language",(v.lang||"?")+(v.voice?" · with voice-over":" · no voice-over")],
   ["first shown",dd(v.s)],["live",v.alive?`${v.life} d, running`:`${v.life} d, until ${dd(v.e)}`],["ads",`${v.ads} (${v.active} active)`],
   ["EU reach",fmt(v.reach)+` · ${fr(v.reach/v.life)} per day`]].flatMap(([a,b])=>[el("dt",{text:a}),el("dd",{text:b})])),
  el("div",{style:"margin-top:8px"},el("a",{href:adUrl(v),target:"_blank",text:"Open in Ad Library ↗"})));
 d.style.display="block"}

// ================= Map
const ms={top:20,sort:"reach",zoom:1,sel:null,hl:null,focus:null,open:new Set(),all:false};
const ROW=20,PAD=8,AXH=26,HEAD=56,GAP=6;
// blocks inside an expanded body: what it started with, new hooks attached to it, hooks moved from other bodies
const BANDS=[["base","original video","var(--s1)"],["new","new hooks","var(--s2)"],["move","hook move","var(--s3)"]];
function drawMap(){const root=$("p-map");const keepScroll=root.querySelector(".scroll")?root.querySelector(".scroll").scrollLeft:null;
 const vs=filtered();let G=mk(vs,"body");
 const S={reach:(a,b)=>b.reach-a.reach,tempo:(a,b)=>b.tempo-a.tempo,n:(a,b)=>b.n-a.n||b.reach-a.reach,first:(a,b)=>a.first-b.first,last:(a,b)=>b.last-a.last||b.reach-a.reach};
 G.sort(S[ms.sort]);const total=G.length;let shown=ms.top?G.slice(0,ms.top):G;
 if(ms.focus!=null&&!shown.some(g=>g.id===ms.focus)){const f=G.find(g=>g.id===ms.focus);if(f)shown=[f,...shown]}
 // controls
 const sel=(opts,val,on)=>{const s=el("select");opts.forEach(([v,t])=>s.append(el("option",{value:v,text:t})));s.value=val;s.onchange=e=>on(e.target.value);return s};
 const bar=el("div",{class:"card",style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px"},
  el("label",{class:"muted"},"Bodies on map ",sel([[10,"10"],[20,"20"],[40,"40"],[0,"all"]],ms.top,v=>{ms.top=+v;drawMap()})),
  el("button",{class:"btn",text:ms.all?"Collapse all":"Expand all",onclick:()=>{ms.all=!ms.all;ms.open.clear();drawMap()}}),
  el("label",{class:"muted"},"Order ",sel([["reach","by reach"],["tempo","by pace (reach per day)"],["n","by number of videos"],["first","by first shown"],["last","by latest launch"]],ms.sort,v=>{ms.sort=v;drawMap()})),
  el("span",{class:"muted",text:`showing ${shown.length} of ${total} ${pl(total,"body","bodies")} · ${shown.reduce((a,g)=>a+g.n,0)} ${pl(shown.reduce((a,g)=>a+g.n,0),"video","videos")}`}),
  el("span",{style:"margin-left:auto;display:flex;gap:12px;flex-wrap:wrap"},...KINDS.map((k,i)=>el("span",{},el("span",{class:"dot",style:`background:${KCOL[i]}`}),KSHORT[i]))));
 if(!shown.length){root.replaceChildren(bar,el("p",{class:"muted",text:"No videos match these filters."}));return}
 // layout: lane = body, row inside = hook (in order of appearance)
 let y=AXH;const lanes=shown.map(g=>{const hooks=[];g.m.forEach(v=>{const h=v.hook==null?"none":v.hook;if(!hooks.includes(h))hooks.push(h)});
  const open=ms.all||ms.open.has(g.id);const L={g,y,open,rows:[],bands:[]};
  if(!open){L.h=HEAD}else{const root=g.m[0],rk=root.hook==null?"none":root.hook;
   const kindOf=h=>{if(h===rk)return "base";const m=g.m.filter(v=>(v.hook==null?"none":v.hook)===h);return m.some(v=>v.k===2)?"move":h==="none"?"base":"new"};
   let yy=y+HEAD;BANDS.forEach(([b,name,col])=>{const hs=hooks.filter(h=>kindOf(h)===b);if(!hs.length)return;
    const top=yy;hs.forEach(h=>{L.rows.push({h,y:yy+PAD+ROW/2});yy+=ROW});yy+=PAD*2;L.bands.push({name,col,y:top,h:yy-top,n:hs.length,base:b==="base"});yy+=GAP});
   L.h=yy-y}
  y+=L.h;L.hooks=hooks;return L});
 const H=y+AXH;
 // the axis starts no earlier than the collection window: videos launched before it sit at the left edge
 const d0=Math.max(W0-3,Math.min(...shown.map(g=>g.first))-3),d1=S0+4;
 const labs=el("div",{class:"labs"},el("div",{class:"axh"}),...lanes.map(L=>{const g=L.g;
  const b=el("div",{class:"lab"+(L.open?" open":""),style:`height:${L.h}px`,title:L.open?"Collapse":"Expand: hooks by block"},
   el("div",{class:"lab-h"},el("span",{class:"car",text:L.open?"▾":"▸"}),img(g.frame),
    el("div",{},el("b",{text:g.label})," ",el("span",{class:"dot",style:`background:${STAT[g.status][1]}`,title:STAT[g.status][0]}),
     el("div",{class:"muted",text:`${g.n} ${pl(g.n,"video","videos")} · ${g.other} ${pl(g.other,"hook","hooks")}`}),el("div",{class:"muted",text:"reach "+fr(g.reach)}))),
   ...L.bands.map(B=>el("div",{class:"band-l",style:`top:${B.y-L.y}px;height:${B.h}px;border-color:${B.col}`},el("span",{text:B.name+(B.base?"":" · "+B.n)}))));
  b.onclick=()=>toggle(g.id);return b}));
 const scroll=el("div",{class:"scroll"});
 root.replaceChildren(bar,el("div",{class:"map"},labs,scroll),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Lane — "}),"one body. Collapsed, it shows all its videos in one row. Click the body on the left or the lane itself to expand it: one row per hook, rows grouped into colored blocks. Click again to collapse."),
   el("li",{},el("b",{text:"Blocks — "}),"blue: what the body started with. Orange: new hooks not seen anywhere before. Green: hooks that already ran on another body and were moved here."),
   el("li",{},el("b",{text:"Dot — "}),"a video at its first-shown date; size is EU reach, color is type. The thin line to the right shows how many days the video has been live."),
   el("li",{},el("b",{text:"Branch — "}),"a new hook on the body. A dashed line between lanes means the same hook was moved to another body."),
   el("li",{},el("b",{text:"Gray zone — "}),`before ${dd(W0)}: the chart starts at the start of collection. Videos launched earlier sit at the left edge; the exact date is in the tooltip.`),
   el("li",{},el("b",{text:"Controls — "}),"hover a dot to highlight all videos with the same hook. Click a dot to open the video card.")));
 const W=Math.max(600,scroll.clientWidth)*ms.zoom;const X=n=>12+(Math.max(n,d0)-d0)/(d1-d0)*(W-24);
 const svg=sv("svg",{width:W,height:H});scroll.append(svg);
 // background: pre-window zone, lanes, months
 if(d0<W0)svg.append(sv("rect",{x:0,y:AXH,width:X(W0),height:H-AXH*2},"fill:var(--pre)"));
 const toggle=id=>{ms.all=false;ms.open.has(id)?ms.open.delete(id):ms.open.add(id);drawMap()};
 lanes.forEach((L,i)=>{if(ms.focus===L.g.id&&!L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:L.h},"fill:var(--chip)"));else if(i%2&&!L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:L.h},"fill:var(--lane)"));
  if(L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:HEAD},"fill:var(--chip);fill-opacity:.6"));
  L.bands.forEach(B=>svg.append(sv("rect",{x:0,y:B.y,width:W,height:B.h},`fill:${B.col};fill-opacity:.09`)));
  svg.append(sv("line",{x1:0,x2:W,y1:L.y+L.h,y2:L.y+L.h},"stroke:var(--axis)"))});
 const span=d1-d0,stepD=span/ms.zoom>150?0:span/ms.zoom>50?7:1; // 0 — months only
 {let t=new Date(d0*864e5);let d=Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,1)/864e5;while(d<d1){svg.append(sv("line",{x1:X(d),x2:X(d),y1:0,y2:H},"stroke:var(--axis)"));
   if(X(S0)-X(d)>115||X(d)>X(S0))[16,H-8].forEach(yy=>{const tx=sv("text",{x:X(d)+4,y:yy});tx.textContent="1 "+MG[new Date(d*864e5).getUTCMonth()];svg.append(tx)});
   const n=new Date(d*864e5);d=Date.UTC(n.getUTCFullYear(),n.getUTCMonth()+1,1)/864e5}
  if(stepD)for(let d=Math.ceil(d0/7)*7+4;d<d1;d+=7){if(new Date(d*864e5).getUTCDate()<4)continue;svg.append(sv("line",{x1:X(d),x2:X(d),y1:AXH,y2:H-AXH},"stroke:var(--grid)"));
   if(X(S0)-X(d)<100&&X(d)<=X(S0))continue; // keep room for the snapshot label
   const tx=sv("text",{x:X(d)+3,y:16},"opacity:.7");tx.textContent=new Date(d*864e5).getUTCDate();svg.append(tx)}
  svg.append(sv("line",{x1:X(S0),x2:X(S0),y1:0,y2:H},"stroke:var(--s1);stroke-dasharray:3 3"));const ts=sv("text",{x:X(S0)-4,y:16,"text-anchor":"end"},"fill:var(--s1)");ts.textContent="snapshot "+dd(S0);svg.append(ts)}
 // nodes
 const mxR=Math.max(1,...shown.flatMap(g=>g.m.map(v=>v.reach)));const rad=v=>3+13*Math.sqrt(v.reach/mxR);
 const pos=new Map();const firstOf=new Map(); // hook -> [{lane,v}]
 // clicking a lane (not a dot) expands and collapses the body — same as clicking the body on the left
 const gHit=sv("g");lanes.forEach(L=>{const r=sv("rect",{x:0,y:L.y,width:W,height:L.h,class:"lanehit"});const t=sv("title");t.textContent=L.open?"Collapse":"Expand: hooks by block";r.append(t);
  r.onclick=()=>{if(!ms._moved)toggle(L.g.id)};gHit.append(r)});
 const gLinks=sv("g"),gLife=sv("g"),gNodes=sv("g");svg.append(gHit,gLife,gLinks,gNodes);gLife.style.pointerEvents=gLinks.style.pointerEvents="none";
 lanes.forEach(L=>{const root0=L.g.m[0];const mid=L.y+HEAD/2;
  // collapsed body and the header of an expanded one: all videos in one row
  if(!L.open){L.g.m.forEach(v=>pos.set(v.i,[X(v.s),mid]));
   if(L.g.n>1)gLinks.append(sv("line",{x1:X(L.g.first),x2:X(L.g.last),y1:mid,y2:mid},"stroke:var(--axis);stroke-width:1.2"));
   L.hooks.forEach(h=>{if(h==="none")return;const m=L.g.m.filter(v=>v.hook===h);if(!firstOf.has(h))firstOf.set(h,[]);firstOf.get(h).push(m[0])});return}
  L.rows.forEach(({h,y:yy})=>{const m=L.g.m.filter(v=>(v.hook==null?"none":v.hook)===h);
   m.forEach(v=>pos.set(v.i,[X(v.s),yy]));
   if(h!=="none"){if(!firstOf.has(h))firstOf.set(h,[]);firstOf.get(h).push(m[0])}
   if(m.length>1)gLinks.append(sv("line",{x1:X(m[0].s),x2:X(m[m.length-1].s),y1:yy,y2:yy},"stroke:var(--axis);stroke-width:1.2"))});
  L.rows.forEach(({h,y:yy})=>{const m=L.g.m.filter(v=>(v.hook==null?"none":v.hook)===h);
   if(m[0]!==root0&&!m.includes(root0)){const [x0,y0]=pos.get(root0.i),xf=X(m[0].s);const xm=Math.min(x0+10,xf);
    gLinks.append(sv("path",{d:`M${x0},${y0} C${xm},${y0} ${x0},${yy} ${Math.max(xm,x0+(xf-x0)*.5)},${yy} L${xf},${yy}`,fill:"none"},"stroke:var(--axis);stroke-width:1.2"))}})});
 // hook moved between bodies
 firstOf.forEach((arr,h)=>{if(arr.length<2)return;arr.sort((a,b)=>a.s-b.s||a.i-b.i);for(let i=1;i<arr.length;i++){const [x0,y0]=pos.get(arr[i-1].i),[x1,y1]=pos.get(arr[i].i);const mx=(x0+x1)/2;
   const p=sv("path",{d:`M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}`,fill:"none","data-h":h},"stroke:var(--s3);stroke-width:1.4;stroke-dasharray:5 4;opacity:.75");gLinks.append(p)}});
 const all=shown.flatMap(g=>g.m).sort((a,b)=>b.reach-a.reach);
 all.forEach(v=>{const [x,yy]=pos.get(v.i);
  gLife.append(sv("line",{x1:x,x2:X(v.e+1),y1:yy,y2:yy,"data-h":v.hook==null?"":v.hook},`stroke:${KCOL[v.k]};stroke-width:2;opacity:.28`));
  const c=sv("circle",{cx:x,cy:yy,r:rad(v),class:"node"+(ms.sel===v.i?" sel":""),"data-h":v.hook==null?"":v.hook},`fill:${KCOL[v.k]};fill-opacity:.9`);
  c.onmousemove=e=>{showTip(e,`${v.hook==null?"no hook":HL[v.hook]} + ${BL[v.body]} · ${KSHORT[v.k]}`,[["first shown",dd(v.s)],["live",v.life+" d"+(v.alive?", running":"")],["language",v.lang||"?"],["ads",v.ads],["EU reach",fmt(v.reach)]]);
   if(v.hook!=null&&ms.hl!==v.hook){ms.hl=v.hook;gNodes.querySelectorAll(".node").forEach(n=>n.classList.toggle("dim",n.dataset.h!==String(v.hook)))}};
  c.onmouseleave=()=>{hideTip();ms.hl=null;gNodes.querySelectorAll(".dim").forEach(n=>n.classList.remove("dim"))};
  c.onclick=e=>{e.stopPropagation();ms.sel=v.i;gNodes.querySelectorAll(".sel").forEach(n=>n.classList.remove("sel"));c.classList.add("sel");detail(v)};
  gNodes.append(c)});
 // drag to scroll
 let drag=null;scroll.onmousedown=e=>{if(e.target.classList.contains("node"))return;ms._moved=false;drag=[e.clientX,scroll.scrollLeft];scroll.classList.add("drag")};
 scroll.onmousemove=e=>{if(drag){if(Math.abs(e.clientX-drag[0])>4)ms._moved=true;scroll.scrollLeft=drag[1]-(e.clientX-drag[0])}};
 scroll.onmouseup=scroll.onmouseleave=()=>{drag=null;scroll.classList.remove("drag")};
 scroll.scrollLeft=keepScroll!=null&&ms._z===ms.zoom?keepScroll:scroll.scrollWidth;ms._z=ms.zoom;
 if(ms._scrollTo){ms._scrollTo=false;const f=root.querySelectorAll(".lab")[lanes.findIndex(L=>L.g.id===ms.focus)];if(f)f.scrollIntoView({block:"center"})}}

// ================= Scale
const ss={unit:"body",sort:"tempo",dir:-1,minlife:3};
function spark(g,d0){const W=200,H=24,X=n=>4+(Math.max(n,d0)-d0)/(S0+1-d0)*(W-8);const s=sv("svg",{width:W,height:H});
 if(d0<W0)s.append(sv("rect",{x:0,y:0,width:X(W0),height:H},"fill:var(--pre)"));
 s.append(sv("line",{x1:X(g.first),x2:X(g.end),y1:H/2,y2:H/2},`stroke:${g.alive?"var(--text-secondary)":"var(--axis)"};stroke-width:${g.alive?2:1.5}`));
 g.m.forEach(v=>s.append(sv("circle",{cx:X(v.s),cy:H/2,r:3.2},`fill:${KCOL[v.k]};stroke:var(--surface-1);stroke-width:.8`)));return s}
function drawScale(){const root=$("p-scale");const vs=filtered();const isB=ss.unit==="body";
 let G=mk(vs,ss.unit).filter(g=>g.life>=ss.minlife);
 const S={label:g=>-lnum(g.label),tempo:g=>g.tempo,reach:g=>g.reach,ads:g=>g.ads,us:g=>g.us,langs:g=>g.langs,other:g=>g.other,n:g=>g.n,life:g=>g.life,last:g=>g.last,status:g=>-g.status};
 G.sort((a,b)=>(S[ss.sort](a)-S[ss.sort](b))*ss.dir||b.reach-a.reach);
 const now=G.filter(g=>g.status===0),hold=G.filter(g=>g.status===1),sum=a=>a.reduce((x,g)=>x+g.reach,0),tot=sum(G)||1;
 const top5=G.slice().sort((a,b)=>b.reach-a.reach).slice(0,5);
 const segBtn=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);drawScale()};return b}));
 const bar=el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin-bottom:12px"},
  el("span",{class:"muted"},"View ",segBtn([["body","Bodies"],["hook","Hooks"]],()=>ss.unit,v=>ss.unit=v)),
  el("span",{class:"muted"},"Live for at least ",segBtn([[1,"1 d"],[3,"3 d"],[7,"7 d"],[14,"14 d"]],()=>ss.minlife,v=>ss.minlife=v)),
  el("span",{class:"muted",text:`${G.length} ${isB?pl(G.length,"body","bodies"):pl(G.length,"hook","hooks")}`}));
 const kp=(v,l)=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l}));
 const kpis=el("div",{class:"kpis"},kp(String(now.length),`scaling now: live, with a new video in the last ${RECENT} d`),kp(String(hold.length),"holding: live, no new videos"),
  kp(Math.round(sum(top5)/tot*100)+"%",`of reach comes from the 5 largest ${isB?"bodies":"hooks"}`),kp(Math.round(sum(now)/tot*100)+"%","of reach is with those scaling now"));
 const d0=W0;const mxT=Math.max(1,...G.map(g=>g.tempo));
 const cols=[["","frame"],["label",isB?"body":"hook"],["tempo","pace: EU reach per day","n"],["reach","EU reach","n"],["ads","ads","n"],...(D.us_col?[["us","in US, ads","n"]]:[]),["langs","languages","n"],["other",isB?"hooks":"bodies","n"],["n","videos","n"],["life","lifetime, d","n"],["last",`launches (from ${dd(d0)})`],["status","status"]];
 const hr=hdr(cols,ss,drawScale);
 const tb=el("tbody");G.slice(0,150).forEach(g=>{const tr=el("tr",{class:"go",title:isB?"Show body on map":""},
   el("td",{},img(g.frame)),el("td",{},el("b",{text:g.label})),
   el("td",{},el("div",{class:"tb"},el("i",{style:`width:${Math.max(2,g.tempo/mxT*120)}px`}),el("span",{text:fr(g.tempo)}))),
   el("td",{class:"n",text:fr(g.reach)}),el("td",{class:"n",text:`${g.ads}`+(g.active?` (${g.active})`:"")}),D.us_col&&el("td",{class:"n",text:g.us?`${g.us} · ${Math.round(g.us/g.ads*100)}%`:"—"}),el("td",{class:"n",text:g.langs}),el("td",{class:"n",text:g.other}),el("td",{class:"n",text:g.n}),
   el("td",{class:"n",text:g.life+(g.alive?"+":"")}),el("td",{},spark(g,d0)),el("td",{},badge(g.status)));
  tr.onclick=()=>{if(isB){ms.focus=g.id;ms.open.add(g.id);ms._scrollTo=true;go("map")}else{const b=g.m.slice().sort((a,b)=>b.reach-a.reach)[0];ms.focus=b.body;ms.open.add(b.body);ms._scrollTo=true;ms.sel=b.i;go("map");detail(b)}};tb.append(tr)});
 root.replaceChildren(bar,kpis,el("div",{class:"card",style:"padding:0 0 4px;overflow:visible"},el("table",{},el("thead",{},hr),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Pace — "}),`EU reach of all videos of the ${isB?"body":"hook"} divided by the days from first shown to the last day live. Compares old and fresh ones on equal terms. It is the lifetime average, not the current rate: reach in Ad Library is only a total as of the snapshot date.`),
   el("li",{},el("b",{text:"Signs of a bet — "}),"many ads on the same material, translations into other languages, new hooks, a long lifetime. This is how the advertiser shows what they believe in."),
   el("li",{},el("b",{text:"Ads — "}),`total, active ones in brackets. "+" after lifetime means still live.`),
   D.us_col&&el("li",{},el("b",{text:"In US — "}),"how many ads ran in the US and their share of all ads. Meta does not publish US reach: this is a number of ads, not volume. Campaigns that run only in the US are not visible in the library."),
   el("li",{},el("b",{text:"Launches — "}),"a dot is a new video (color is type), the line is the period live. The gray zone is before the collection window."),
   el("li",{},el("b",{text:"Sorting — "}),"click a column header; click again to reverse (↓ descending, ↑ ascending)."),
   el("li",{},el("b",{text:"Row click — "}),isB?"opens the body on the map.":"opens the hook's best video on the map."),
   el("li",{},el("b",{text:"Limitation — "}),`reach covers the EU only; videos stopped before ${dd(W0)} are not in the sample.`)))}

// ================= What's growing (mockup: daily reach build-up is modeled)
const gr={days:30,sort:"d7",dir:-1,act:false};
const rnd=(i,k)=>{const x=Math.sin(i*12.9898+k*78.233)*43758.5453;return x-Math.floor(x)};
// Launch date, stop date and total reach are real. The curve shape is an assumption: fast build-up, then a plateau.
function curve(v){const n=v.e-v.s+1,tau=3+rnd(v.i,1)*12,lag=Math.floor(rnd(v.i,2)*3),f=t=>t<=lag?0:1-Math.exp(-(t-lag)/tau),fn=f(n)||1,a=[];
 for(let t=0;t<=S0-v.s;t++)a.push(v.reach*Math.min(1,f(Math.min(t+1,n))/fn));return a}
function growChart(vs){const top=vs.slice().sort((a,b)=>b.reach-a.reach).slice(0,12);if(!top.length)return el("p",{class:"muted",text:"No videos in this period."});
 const W=Math.max(720,Math.min(1280,(document.documentElement.clientWidth||1200)-64)),H=300,L=52,R=70,T=10,B=26,mx=Math.max(1,...top.map(v=>v.reach)),X=t=>L+t/gr.days*(W-L-R),Y=r=>T+(H-T-B)*(1-r/mx);
 const svg=sv("svg",{width:W,height:H,style:"display:block;max-width:100%"});
 [0,.25,.5,.75,1].forEach(t=>{const y=Y(mx*t);svg.append(sv("line",{x1:L,x2:W-R,y1:y,y2:y,stroke:"var(--grid)"}));const tx=sv("text",{x:L-6,y:y+4,"text-anchor":"end","font-size":11});tx.textContent=fr(mx*t);svg.append(tx)});
 for(let t=0;t<=gr.days;t+=gr.days>14?5:1){const tx=sv("text",{x:X(t),y:H-8,"text-anchor":"middle","font-size":11});tx.textContent=t?t+" d":"launch";svg.append(tx)}
 top.forEach(v=>{const c=v.c,pts=c.map((r,t)=>`${X(t).toFixed(1)},${Y(r).toFixed(1)}`).join(" ");
  const pl_=sv("polyline",{points:`${X(0)},${Y(0)} `+pts,fill:"none",stroke:KCOL[v.k],"stroke-width":v.alive?2.2:1.4,"stroke-dasharray":v.alive?"":"4 3","stroke-linejoin":"round",opacity:.9});
  const hit=sv("polyline",{points:pts,fill:"none",stroke:"transparent","stroke-width":10,style:"cursor:pointer"});
  hit.onmousemove=e=>showTip(e,`${BL[v.body]}${v.hook!=null?" · "+HL[v.hook]:""} · ${kn(v)}`,[["launch",dd(v.s)],["reach",fmt(v.reach)],["last 7 d (model)",fmt(v.d7)],["status",v.alive?"live":"stopped"]]);
  hit.onmouseleave=hideTip;hit.onclick=()=>toMap(v);
  const tx=sv("text",{x:X(c.length-1)+5,y:Y(v.reach)+4,"font-size":11});tx.textContent=BL[v.body];svg.append(pl_,hit,tx)});
 return svg}
function toMap(v){ms.focus=v.body;ms.open.add(v.body);ms._scrollTo=true;ms.sel=v.i;go("map");detail(v)}
function drawGrow(){const root=$("p-grow");
 const vs=V.filter(v=>S0-v.s<gr.days&&(!gr.act||v.alive)&&(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v));
 vs.forEach(v=>{v.c=curve(v);const n=v.c.length;v.d7=v.reach-(n>7?v.c[n-8]:0);v.tempo=v.reach/Math.max(1,v.life)});
 const seg=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([x,t])=>{const b=el("button",{"aria-pressed":String(get()===x),text:t});b.onclick=()=>{set(x);drawGrow()};return b}));
 const bar=el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin-bottom:12px"},
  el("span",{class:"muted"},"Launched in the last ",seg([[7,"7 d"],[14,"14 d"],[30,"30 d"]],()=>gr.days,x=>gr.days=x)),
  el("span",{class:"muted"},seg([[false,"all"],[true,"live only"]],()=>gr.act,x=>gr.act=x)),
  el("span",{class:"muted",text:`${vs.length} ${pl(vs.length,"video","videos")}`}));
 const kp=(v,l)=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l}));
 const n10=vs.filter(v=>v.reach>=1e4).length,live=vs.filter(v=>v.alive).length;
 const kpis=el("div",{class:"kpis"},kp(String(vs.length),`new videos in ${gr.days} d`),kp(`${n10} · ${vs.length?Math.round(n10/vs.length*100):0}%`,"passed 10K reach"),
  kp(String(live),"still live"),kp(fr(vs.reduce((a,v)=>a+v.d7,0)),"reach gained in 7 days — model"));
 const S={label:v=>-lnum(BL[v.body]),kind:v=>-v.k,lang:v=>v.lang||"",s:v=>v.s,reach:v=>v.reach,tempo:v=>v.tempo,d7:v=>v.d7,status:v=>+v.alive};
 const rows=vs.slice().sort((a,b)=>gr.sort==="lang"?String(S.lang(a)).localeCompare(S.lang(b))*-gr.dir:(S[gr.sort](a)-S[gr.sort](b))*gr.dir||b.reach-a.reach);
 const cols=[["","hook start · hook end · body"],["label","body · hook"],["kind","creative type"],["lang","language"],["s","launch"],["reach","reach","n"],["tempo","per day","n"],["d7","last 7 d — model"],["","daily build-up — model"],["status","status"]];
 const mxD=Math.max(1,...vs.map(v=>v.d7));
 const mini=v=>{const W=120,H=24,c=v.c,inc=c.map((r,t)=>r-(t?c[t-1]:0)),m=Math.max(1,...inc),s=sv("svg",{width:W,height:H}),bw=W/Math.max(gr.days,c.length);
  inc.forEach((x,t)=>s.append(sv("rect",{x:t*bw,y:H-Math.max(1,x/m*H),width:Math.max(1,bw-1),height:Math.max(1,x/m*H),fill:KCOL[v.k],opacity:.8})));return s};
 const tb=el("tbody");rows.slice(0,100).forEach(v=>{const tr=el("tr",{class:"go",title:"Show video on map"},
   el("td",{style:"white-space:nowrap"},img(v.th[0])," ",img(v.th[2])," ",img(v.th_body)),el("td",{},el("b",{text:BL[v.body]}),v.hook!=null?" · "+HL[v.hook]:""),
   el("td",{style:"white-space:nowrap"},el("span",{class:"dot",style:`background:${KCOL[v.k]}`})," "+KSHORT[v.k]),el("td",{text:v.lang||"?"}),el("td",{style:"white-space:nowrap",text:dd(v.s)}),
   el("td",{class:"n",text:fmt(v.reach)}),el("td",{class:"n",text:fmt(v.tempo)}),
   el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,v.d7/mxD*90)}px;background:${KCOL[v.k]}`}),el("span",{text:fr(v.d7)}))),
   el("td",{},mini(v)),el("td",{},el("span",{class:"badge"},el("span",{class:"dot",style:`background:${v.alive?"var(--good)":"var(--other)"};margin:0`}),v.alive?"live":"stopped")));
  tr.onclick=()=>toMap(v);tb.append(tr)});
 // new by day — real data
 const days=[];for(let d=S0;d>S0-7;d--){const m=V.filter(v=>v.s===d&&(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v));if(m.length)days.push([d,m])}
 const dayBlock=el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},el("b",{text:"New by day — last 7 days"}),
  el("p",{class:"muted",style:"margin:2px 0 6px;font-size:12px",text:"Real data: videos by first-shown date. Click a frame to see the video on the map."}),
  ...days.map(([d,m])=>el("div",{class:"dayrow"},el("b",{text:dd(d)}),el("span",{style:"width:230px;flex:none"},`${m.length} ${pl(m.length,"video","videos")}: `+KINDS.map((k,i)=>[m.filter(v=>v.k===i).length,KSHORT[i]]).filter(x=>x[0]).map(x=>x[1]+" "+x[0]).join(", ")),
   el("span",{class:"th"},...m.slice().sort((a,b)=>a.k-b.k||b.reach-a.reach).slice(0,14).map(v=>{const i=img(v.th[0]);i.title=`${BL[v.body]} · ${kn(v)} · reach ${fmt(v.reach)}`;i.style.borderBottom=`3px solid ${KCOL[v.k]}`;i.onclick=()=>toMap(v);return i})))),
  days.length?null:el("p",{class:"muted",text:"No new videos in the last 7 days."}));
 root.replaceChildren(
  el("div",{class:"model"},el("b",{text:"This is a mockup. "}),`Real here: launch date, total reach, status and the "New by day" block. Modeled: how reach built up by day and the 7-day gain — Meta gives only the total as of the collection date. Daily collection has been running since 7 December; once a week of data accumulates, the curves and the gain will be real and the view will stay the same.`),
  bar,kpis,dayBlock,
  el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},el("b",{text:"How the 12 largest new videos build reach"}),
   el("p",{class:"muted",style:"margin:2px 0 8px;font-size:12px",text:"Horizontal: days since launch; vertical: cumulative reach. Color is creative type, the label is the body. Solid line: live; dashed: stopped. The curve shape is a model."}),growChart(vs)),
  el("div",{class:"card",style:"padding:0 0 4px;overflow:visible"},el("table",{},el("thead",{},hdr(cols,gr,drawGrow)),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Last 7 d — "}),"how much reach the video added over the last week. It shows what is growing now, not what grew some time ago. A model for now."),
   el("li",{},el("b",{text:"Per day — "}),"total reach divided by days live. A real number."),
   el("li",{},el("b",{text:"Not here yet — "}),`"new for a country": a video that already ran in other countries and appeared in this one for the first time. This needs per-country history, which has also been accumulating since 7 December.`),
   el("li",{},el("b",{text:"Sorting — "}),"click a column header; click again to reverse.")))}

// ================= Audience (inside "Geography & audience")
const LOC={DE:"de",AT:"de",FR:"fr",PL:"pl",ES:"es",IT:"it",NL:"nl",PT:"pt",SE:"sv",DK:"da",FI:"fi",CZ:"cs",RO:"ro",HU:"hu",GR:"el",BG:"bg"};
function locShare(cc){const l=LOC[cc];if(!l)return null;let a=0,b=0;V.forEach(v=>{const r=(v.rc||{})[cc]||0;a+=r;if(v.lang===l)b+=r});return a?b/a:null}
const as={sort:"reach",dir:-1};
function audBlock(){const A=D.aud;if(!A)return null;
 const tot=A.ages.reduce((a,g)=>a+A.demo[g][0]+A.demo[g][1],0)||1,male=A.ages.reduce((a,g)=>a+A.demo[g][0],0)/tot,young=A.ages.slice(0,2).reduce((a,g)=>a+A.demo[g][0]+A.demo[g][1],0)/tot;
 const mx=Math.max(1,...A.ages.flatMap(g=>A.demo[g])),p=x=>Math.round(x*100)+"%";
 const pyr=el("div",{class:"pyr"},el("div",{class:"l muted",text:"men"}),el("div",{class:"a"}),el("div",{class:"r muted",text:"women"}),
  ...A.ages.flatMap(g=>[el("div",{class:"l"},p(A.demo[g][0]/tot),el("i",{style:`width:${A.demo[g][0]/mx*100}%;max-width:calc(100% - 40px);background:var(--s1)`})),el("div",{class:"a",text:g}),
   el("div",{class:"r"},el("i",{style:`width:${A.demo[g][1]/mx*100}%;max-width:calc(100% - 40px);background:var(--s5)`}),p(A.demo[g][1]/tot))]));
 const cs=Object.entries(V.reduce((a,v)=>{for(const[c,r]of Object.entries(v.rc||{}))a[c]=(a[c]||0)+r;return a},{})).sort((a,b)=>b[1]-a[1]),ct=cs.reduce((a,x)=>a+x[1],0)||1;
 const nm=cc=>((C&&C.rows.find(r=>r.cc===cc))||{name:cc}).name;
 const G=mk(V.filter(v=>v.au),"body").sort((a,b)=>b.reach-a.reach).slice(0,20);
 G.forEach(g=>{const m=g.m.reduce((a,v)=>a+v.au[0],0),f=g.m.reduce((a,v)=>a+v.au[1],0),y=g.m.reduce((a,v)=>a+v.au[2],0),o=g.m.reduce((a,v)=>a+v.au[3],0);g.fs=f/Math.max(1,m+f);g.os=o/Math.max(1,y+o)});
 const fs0=1-male,os0=1-young,S={label:g=>-lnum(g.label),reach:g=>g.reach,fs:g=>g.fs,os:g=>g.os};
 G.sort((a,b)=>(S[as.sort](a)-S[as.sort](b))*as.dir);
 const cell=(x,x0,col)=>{const d=Math.round((x-x0)*100);return el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,x*160)}px;background:${col}`}),el("span",{},p(x),Math.abs(d)>=3?el("span",{class:"dlt",style:`color:${d>0?"var(--good)":"var(--text-secondary)"}`,text:(d>0?"+":"−")+Math.abs(d)+" pp"}):null)))};
 const tb=el("tbody");G.forEach(g=>{const tr=el("tr",{class:"go",title:"Show body on map"},el("td",{},img(g.frame)),el("td",{},el("b",{text:g.label})),el("td",{class:"n",text:fr(g.reach)}),cell(g.fs,fs0,"var(--s5)"),cell(g.os,os0,"var(--s3)"));
  tr.onclick=()=>{ms.focus=g.id;ms.open.add(g.id);ms._scrollTo=true;go("map")};tb.append(tr)});
 return el("div",{},
  el("div",{class:"kpis"},...[[p(male),"of reach is men"],[p(young),"of reach is aged 18–34"],[p(A.demo["25-34"][0]/tot),"core: men 25–34"],[p(cs.slice(0,5).reduce((a,x)=>a+x[1],0)/ct),"of reach comes from 5 countries: "+cs.slice(0,5).map(x=>nm(x[0])).join(", ")]].map(([v,l])=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l})))),
  el("div",{class:"two"},
   el("div",{class:"card",style:"padding:12px 14px;margin:0"},el("b",{text:"Gender and age"}),el("p",{class:"muted",style:"margin:2px 0 10px;font-size:12px",text:"Share of total reach in the EU and UK."}),pyr),
   el("div",{class:"card",style:"padding:12px 0 4px;margin:0;overflow:visible"},el("b",{style:"padding:0 14px",text:"Audience of bodies"}),
    el("p",{class:"muted",style:"margin:2px 14px 6px;font-size:12px",text:`Top 20 bodies by reach. Next to the share: deviation from the game average (women ${p(fs0)}, 35+ ${p(os0)}) when it is 3 pp or more.`}),
    el("table",{},el("thead",{},hdr([["","frame"],["label","body"],["reach","reach","n"],["fs","share of women"],["os","share of 35+"]],as,drawGeo)),tb))))}

// ================= Countries
const gs={grp:new Set(),sort:"reach",dir:-1,m:"l",share:false,pf:null};
const GCOL=["#257de0","#f47230","#00b894","#f2a600","#ee7fac","#8e5bd8","#12a5c4","#c0392b","#7a9a01","#8d6e63"];
function geoChart(rows,me){const PN={ios:"iOS",android:"Android"},pf=gs.pf||me,key=gs.m+"_"+pf,nW=C.weeks.length;
 const sum=r=>r[key].reduce((a,b)=>a+b,0);
 const byG=!gs.grp.size;
 const top=byG?[]:[...rows].sort((a,b)=>sum(b)-sum(a)).filter(r=>sum(r)>0),head=top.slice(0,10),rest=top.slice(10);
 const ser=byG?C.groups.map((g,i)=>({name:g,col:GCOL[i],v:C.gser[g][key]})):head.map((r,i)=>({name:r.name,col:GCOL[i],v:r[key]}));
 if(rest.length)ser.push({name:`others (${rest.length})`,col:"var(--other)",v:C.weeks.map((_,k)=>rest.reduce((a,r)=>a+r[key][k],0))});
 const colSum=C.weeks.map((_,k)=>ser.reduce((a,x)=>a+x.v[k],0));const mx=gs.share?1:Math.max(1,...colSum);
 const W=Math.max(720,Math.min(1280,(document.documentElement.clientWidth||1200)-64)),H=280,L=46,R=8,T=10,B=24,pw=(W-L-R)/nW,ph=H-T-B;
 const svg=sv("svg",{width:W,height:H,style:"display:block;max-width:100%"});
 const ticks=gs.share?[0,.25,.5,.75,1]:[0,.25,.5,.75,1].map(t=>Math.round(mx*t));
 ticks.forEach(t=>{const y=T+ph-(t/mx)*ph;svg.append(sv("line",{x1:L,x2:W-R,y1:y,y2:y,stroke:"var(--border)","stroke-width":1}));
  const tx=sv("text",{x:L-6,y:y+4,"text-anchor":"end","font-size":11,fill:"var(--text-secondary,#888)"});tx.textContent=gs.share?Math.round(t*100)+"%":fmt(t);svg.append(tx)});
 C.weeks.forEach((w,k)=>{const x=L+k*pw+2,bw=Math.max(2,pw-4);let acc=0;const tot=colSum[k]||1;
  const g=sv("g",{});ser.forEach(x2=>{const val=x2.v[k];if(!val)return;const h=(gs.share?val/tot:val/mx)*ph;acc+=h;
   g.append(sv("rect",{x,y:T+ph-acc,width:bw,height:Math.max(.5,h-.5),fill:x2.col}))});
  const hit=sv("rect",{x:L+k*pw,y:T,width:pw,height:ph,fill:"transparent"});
  hit.onmousemove=e=>showTip(e,`week of ${dd(w)}`,[[`total ${PN[pf]}, deduplicated`,fmt(C.total[key][k])],...ser.map(x2=>[x2.name,fmt(x2.v[k])+(colSum[k]?` · ${Math.round(x2.v[k]/colSum[k]*100)}%`:"")]).filter((_,i)=>ser[i].v[k]>0)]);
  hit.onmouseleave=hideTip;svg.append(g,hit);
  if(k%Math.ceil(nW/10)===0){const tx=sv("text",{x:L+k*pw+pw/2,y:H-7,"text-anchor":"middle","font-size":11,fill:"var(--text-secondary,#888)"});tx.textContent=dd(w);svg.append(tx)}});
 const seg=(opts,cur,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(v===cur),text:t});b.onclick=()=>{set(v);drawGeo()};return b}));
 return el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},
  el("div",{style:"display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:8px"},
   el("b",{text:(gs.m==="l"?"New ads by week":"Live ads by week")+(byG?" and country group":" and country")}),
   seg([["l","launches"],["a","live"]],gs.m,v=>gs.m=v),seg([[false,"count"],[true,"share"]],gs.share,v=>gs.share=v),seg([["ios","iOS"],["android","Android"]],pf,v=>gs.pf=v)),
  svg,
  el("div",{style:"display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:12px"},...ser.map(x=>el("span",{},el("i",{style:`display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;background:${x.col}`}),x.name+" · "+fmt(x.v.reduce((a,b)=>a+b,0))))),
  el("p",{class:"muted",style:"margin:8px 0 0;font-size:12px"},(byG?"A bar is a week, color is a country group. Click a group card above to break it down by country. ":"A bar is a week, color is a country (top 10 in the selected groups, the rest in gray). ")+"One ad runs in several countries at once and is counted in each, so the bar is taller than the number of ads; the deduplicated number is in the tooltip. The data covers only ads that were shown in the EU or UK."))}
function drawGeo(){const root=$("p-geo");const me=C.platform,ot=me==="ios"?"android":"ios",PN={ios:"iOS",android:"Android"};
 const rows=C.rows.filter(r=>!gs.grp.size||gs.grp.has(r.group));const hasOt=C.rows.some(r=>(r["ads_"+ot]||0)>0); // other platform has data: show its columns
 const tot=k=>C.rows.reduce((a,r)=>a+(r[k]||0),0);const reachAll=tot("reach_"+me)||1;
 // summary by group
 const G=C.groups.map(g=>{const m=C.rows.filter(r=>r.group===g);return {g,n:m.length,ads:C.group_ads[g]||{},reach:m.reduce((a,r)=>a+(r["reach_"+me]||0),0),has:m.some(r=>r.eu)}});
 const cards=el("div",{class:"kpis"},...G.map(x=>{const b=el("button",{class:"kpi",style:"text-align:left;cursor:pointer;font:inherit;color:inherit"+(gs.grp.has(x.g)?";border-color:var(--s1);background:var(--chip)":"")},
   el("div",{class:"l",text:x.g+" · "+x.n+" "+pl(x.n,"country","countries")}),el("div",{class:"v",text:fmt(x.ads[me]||0)}),
   el("div",{class:"l",text:`${PN[me]} ads`+(hasOt?` · ${PN[ot]}: ${fmt(x.ads[ot]||0)}`:"")}),
   el("div",{class:"l",text:x.has?`${PN[me]} reach: ${fr(x.reach)} (${Math.round(x.reach/reachAll*100)}%)`:"Meta does not publish reach"}));
  b.onclick=()=>{gs.grp.has(x.g)?gs.grp.delete(x.g):gs.grp.add(x.g);drawGeo()};return b}));
 const S={reach:r=>r["reach_"+me]||0,ads:r=>r["ads_"+me]||0,act:r=>r["act_"+me]||0,oads:r=>r["ads_"+ot]||0,oreach:r=>r["reach_"+ot]||0,share:r=>(r["ads_"+me]||0)/Math.max(1,(r["ads_"+me]||0)+(r["ads_"+ot]||0)),name:r=>r.name,loc:r=>r.loc==null?-1:r.loc};
 rows.forEach(r=>r.loc=locShare(r.cc));
 rows.sort((a,b)=>gs.sort==="name"?a.name.localeCompare(b.name,"en")*-gs.dir:(S[gs.sort](a)-S[gs.sort](b))*gs.dir||(b["ads_"+me]||0)-(a["ads_"+me]||0));
 const mxR=Math.max(1,...rows.map(S.reach)),mxA=Math.max(1,...rows.map(r=>Math.max(S.ads(r),S.oads(r))));
 const cols=[["name","country"],["","group"],["ads",`${PN[me]} ads`,"n"],["act","active","n"],["reach",`${PN[me]} reach`],["loc","in local language","n"],...(hasOt?[["oads",`${PN[ot]} ads`,"n"],["oreach",`${PN[ot]} reach`,"n"],["share",`${PN[me]} share of ads`]]:[])];
 const hr=hdr(cols,gs,drawGeo);
 const tb=el("tbody");rows.forEach(r=>{const a=S.ads(r),o=S.oads(r),sh=a+o?a/(a+o):0;
  tb.append(el("tr",{},el("td",{},el("b",{text:r.name})," ",el("span",{class:"muted",text:r.cc})),el("td",{class:"muted",text:r.group}),
   el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,a/mxA*90)}px;background:var(--s1)`}),el("span",{text:fmt(a)+(r.cut?"+":"")}))),
   el("td",{class:"n",text:fmt(S.act(r))}),
   el("td",{},r.eu?el("div",{class:"tb"},el("i",{style:`width:${Math.max(1,S.reach(r)/mxR*120)}px;background:var(--s3)`}),el("span",{text:fr(S.reach(r))})):el("span",{class:"muted",text:"no data"})),
   el("td",{class:"n",text:r.loc==null?"":Math.round(r.loc*100)+"%"}),
   hasOt&&el("td",{class:"n",text:fmt(o)+(r.cut?"+":"")}),hasOt&&el("td",{class:"n",text:r.eu?fr(S.oreach(r)):"—"}),
   hasOt&&el("td",{},a+o?el("div",{class:"tb",style:"min-width:120px"},el("span",{style:"display:flex;width:80px;height:10px;border-radius:3px;overflow:hidden;background:var(--s2)"},el("i",{style:`width:${sh*100}%;background:var(--s1);border-radius:0;display:block;height:10px`})),el("span",{text:Math.round(sh*100)+"%"})):"—")))});
 root.replaceChildren(
  el("p",{class:"muted",style:"margin:0 0 10px;max-width:1000px"},`Where the ads run: ads shown since ${dd(W0)}. Click a group to keep only its countries.`),
  audBlock(),cards,geoChart(rows,me),hasOt&&el("p",{class:"muted",style:"margin:0 0 6px;font-size:12px",text:`Columns "${PN[ot]} ads" and "${PN[ot]} reach" are shown for comparison.`}),el("div",{class:"card",style:"padding:0 0 4px"},el("table",{},el("thead",{},hr),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Ads — "}),`how many of the app's ads were shown in the country. One ad usually runs in many countries at once, so country sums exceed the overall total. "+" means the API cut the response short; the real number is higher.`),
   el("li",{},el("b",{text:"Reach — "}),"sum of ad reach in this country. Meta publishes it only for EU countries and the UK; for the US, Asia and Latin America only the number of ads is known."),
   el("li",{},el("b",{text:"In local language — "}),"share of reach in the country that comes from videos in its language (video language is detected from voice-over and on-screen text). The rest is mostly English videos."),
   el("li",{},el("b",{text:"Group, number on top — "}),"distinct ads in the group, deduplicated across countries."),
   hasOt&&el("li",{},el("b",{text:`${PN[me]} share — `}),"the blue part of the bar; the orange part is "+PN[ot]+". Shows which platform the advertiser bets on in the country."),
   el("li",{},el("b",{text:"Limitation — "}),"the data includes ads that were shown in the EU or UK. Advertising aimed only at the US or Asia is visible only partly and only while active."),
   C.note?el("li",{},el("b",{text:"Source — "}),C.note):null))}

// ---- tabs
function go(t){st.tab=t;history.replaceState(null,"","#"+t);draw()}
function draw(){hideTip();document.querySelectorAll(".tab").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.t===st.tab)));
 const t=st.tab,work=t==="map"||t==="scale";$("p-overview").hidden=t!=="overview";$("p-geo").hidden=t!=="geo";$("p-cmp").hidden=t!=="cmp";$("p-grow").hidden=t!=="grow";$("p-work").hidden=!work&&t!=="grow";document.querySelectorAll(".fg.ms").forEach(e=>e.hidden=t==="grow");$("geo-f").hidden=!HASRC||t==="overview"||t==="geo"||t==="cmp";
 if(!work)$("det").style.display="none";
 if(t==="overview"){const f=$("p-overview").firstElementChild;if(!f.src)f.src=f.dataset.src;return}
 if(t==="geo"){drawGeo();return}
 if(t==="cmp"){drawCmp();return}
 $("p-map").hidden=t!=="map";$("p-scale").hidden=t!=="scale";
 if(t==="grow"){$("det").style.display="none";drawGrow();return}
 t==="map"?drawMap():drawScale()}
document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>go(b.dataset.t));
// countries to count reach in: all EU, groups, single countries
const HASRC=V.some(v=>v.rc);
{const cs=Object.entries(V.reduce((a,v)=>{for(const[c,r]of Object.entries(v.rc||{}))a[c]=(a[c]||0)+r;return a},{})).sort((a,b)=>b[1]-a[1]);
 const nm=cc=>((C&&C.rows.find(r=>r.cc===cc))||{name:cc}).name;
 $("f-geo").append(...[["","all EU and UK"],["t1","Tier-1 Europe: "+[...T1].join(" ")],["t2","Tier-2 Europe: "+[...T2].join(" ")],["rest","Rest of Europe: all other EU countries"]].map(([v,t])=>el("option",{value:v,text:t})));
 // data-update strip: what changed since the previous collection
 const U=D.upd;if(U){const nv=V.filter(v=>v.s>dn(U.prev)).length,it=(a,b)=>el("span",{},a,el("b",{text:b}));
  $("upd").append(it("Data updated ",dd(dn(U.last))),it("previous collection ",U.prev?dd(dn(U.prev)):"—"),it("new ads in the database ","+"+fmt(U.added)),
   it(`of them launched after ${dd(dn(U.prev))}: `,fmt(U.launched)+` (videos: ${nv})`),it("stopped since last collection ",fmt(U.stopped)),it("live now ",fmt(U.active)));
  $("upd").title="New in the database: ads that entered the collection for the first time. There can be more of them than launched ads: when the collection window is widened, older ads are added.";$("upd").hidden=false}
 // daily update status (update_status.js is written by daily_update.py)
 {const S=window.UPDATE_STATUS,r=S&&S.projects[decodeURIComponent(location.pathname.split("/").pop()).replace(/^board_|\.html$/g,"")];
  if(r){const when=dd(dn(S.day))+" "+(S.finished||S.started).slice(11);
   const t=r.ok?`ok · ${r.ads_new==null?"":"+"+fmt(r.ads_new)+" ads · "}${r.videos_new==null?"":"+"+fmt(r.videos_new)+" videos · "}${Math.max(1,Math.round(r.secs/60))} min`
    :S.state==="running"&&!r.note?"running":(r.note||"failed");
   $("upd").append(el("span",{class:"ust"+(r.ok||t==="running"?"":" bad"),title:"Daily update at 9:00: collects ads and reach, downloads new videos, rebuilds this dashboard."},`daily update ${when}: ${t}`));$("upd").hidden=false}}
 $("f-geo").onchange=e=>{st.geo=e.target.value;applyGeo();draw()}}
// ---- projects: header switcher and comparison tab (shared list is boards.js, every dashboard build appends to it)
const BOARDS=(window.BOARDS||[]).slice().sort((a,b)=>a.name.localeCompare(b.name)||a.platform.localeCompare(b.platform));
const HERE=decodeURIComponent(location.pathname.split("/").pop()),PF={ios:"iOS",android:"Android"};
if(BOARDS.length>1&&BOARDS.some(b=>b.file===HERE)){const s=$("proj");BOARDS.forEach(b=>s.append(el("option",{value:b.file,text:`${b.name} · ${PF[b.platform]||b.platform}`})));
 s.value=HERE;s.onchange=()=>{location.href=s.value+"#"+st.tab};s.hidden=false;$("ttl").hidden=true;$("tab-cmp").hidden=false}
// the /intel/ home page on the server opens the last viewed dashboard
if(BOARDS.some(b=>b.file===HERE))try{localStorage.setItem("intel_board",HERE)}catch(e){}
// project video rows from boards.js (see compact() in board_report.py)
BOARDS.forEach(b=>{b.S=dn(b.snap);b.W=dn(b.window);b.V=(b.v||[]).map(r=>({s:r[0],e:r[1],alive:!!r[2],k:r[3],lang:r[4],reach:r[5],ads:r[6],us:r[7],geo:r[8],st:r[9],body:r[10]}))});
const CMPOK=BOARDS.length>0&&BOARDS.every(b=>b.v);
const cs={per:30,lang:new Set(),kind:new Set(),reach:0,us:"",act:false,sort:"new",dir:-1,sel:new Set(BOARDS.some(b=>b.file===HERE)?[HERE]:[]),metric:"new",weeks:0,shared:true};
const CMET=[["new","new videos"],["fresh","new content"],["ads","ad launches"],["live","videos live"],["reach","EU reach of new"]];
const wk=n=>n-((n+3)%7); // Monday of the week (1970-01-01 is a Thursday)
const cmpUsOk=(b,v)=>!cs.us||!b.geo_known||(cs.us==="in"?v.us>0:cs.us==="out"?v.geo==="eu":v.geo==="us");
const cmpVs=b=>b.V.filter(v=>(!cs.lang.size||cs.lang.has(v.lang))&&(!cs.kind.size||cs.kind.has(v.k))&&cmpUsOk(b,v)&&(cs.us==="only"||v.reach>=cs.reach)&&(!cs.act||v.alive));
// project metrics for the period [a, z] (day numbers, inclusive)
function cmpStat(b,vs,a,z){const nw=vs.filter(v=>v.s>=a&&v.s<=z),kc=KINDS.map((_,i)=>nw.filter(v=>v.k===i).length);
 const launches=vs.reduce((x,v)=>x+v.st.filter(d=>d>=a&&d<=z).length,0),days=z-a+1;
 const life=vs.map(v=>v.e-v.s+1).sort((x,y)=>x-y),ads=vs.reduce((x,v)=>x+v.ads,0);
 return {new:nw.length,kc,fresh:kc[0]+kc[1]+kc[2],launches,days,adsw:launches/days*7,reachNew:nw.reduce((x,v)=>x+v.reach,0),
  liveNew:nw.filter(v=>v.alive).length,live:vs.filter(v=>v.alive).length,vids:vs.length,bodies:new Set(vs.map(v=>v.body)).size,ads,
  life:life.length?life[life.length>>1]:0,reach:vs.reduce((x,v)=>x+v.reach,0),us:vs.reduce((x,v)=>x+v.us,0)}}
function drawCmp(){const root=$("p-cmp");const pc=(a,b)=>b?Math.round(a/b*100)+"%":"—";
 if(!CMPOK){root.replaceChildren(el("p",{class:"muted",text:"Rebuild the dashboards (board step): boards.js has no video data for comparison."}));return}
 const rd=()=>drawCmp();
 const chipSet=(items,set)=>el("div",{class:"chips"},...items.map(([v,t,col])=>{const b=el("button",{class:"chip","aria-pressed":String(set.has(v))},col&&el("span",{class:"dot",style:`background:${col}`}),t);b.onclick=()=>{set.has(v)?set.delete(v):set.add(v);rd()};return b}));
 const chipOne=(items,get,set)=>el("div",{class:"chips"},...items.map(([v,t])=>{const b=el("button",{class:"chip","aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);rd()};return b}));
 const segBtn=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);rd()};return b}));
 const langs=Object.entries(BOARDS.reduce((a,b)=>{b.V.forEach(v=>a[v.lang]=(a[v.lang]||0)+1);return a},{})).sort((a,b)=>b[1]-a[1]);
 const anyUs=BOARDS.some(b=>b.geo_known);
 const reachSel=el("select",{},...[[0,"any"],[1000,"1K"],[10000,"10K"],[100000,"100K"],[1000000,"1M"]].map(([v,t])=>el("option",{value:v,text:t})));
 reachSel.value=cs.reach;reachSel.onchange=e=>{cs.reach=+e.target.value;rd()};
 const act=el("input",{type:"checkbox"});act.checked=cs.act;act.onchange=e=>{cs.act=e.target.checked;rd()};
 const filt=el("div",{class:"card filters"},
  el("div",{class:"fg"},el("label",{text:'Period for "new"'}),chipOne([[7,"7 days"],[14,"14 days"],[30,"30 days"],[60,"60 days"],[90,"90 days"],[0,"whole window"]],()=>cs.per,v=>cs.per=v)),
  el("div",{class:"fg"},el("label",{text:"Video language"}),chipSet(langs.map(([l,n])=>[l,`${l} · ${n}`]),cs.lang)),
  el("div",{class:"fg"},el("label",{text:"Creative type"}),chipSet(KINDS.map((k,i)=>[i,KSHORT[i],KCOL[i]]),cs.kind)),
  anyUs&&el("div",{class:"fg"},el("label",{text:"US (shown or not)"}),chipOne([["","all"],["in","runs in US"],["out","not in US"],["only","US only"]],()=>cs.us,v=>cs.us=v)),
  el("div",{class:"fg"},el("label",{text:"Video reach from"}),reachSel),
  el("div",{class:"fg"},el("label",{}," "),el("label",{class:"muted"},act," only with active ads")));
 // table
 const R=BOARDS.map(b=>{const vs=cmpVs(b),a=cs.per?b.S-cs.per+1:b.W;return {b,vs,a,x:cmpStat(b,vs,Math.max(a,b.W),b.S),short:cs.per&&a<b.W}});
 const pn=cs.per?`${cs.per} d`:"window";
 const cols=[["name","project"],["adsw","ads per week","n"],["new",`new videos, ${pn}`,"n"],...KSHORT.map((k,i)=>["k"+i,k,"n"]),["fresh","new content","n"],["reachNew",`EU reach of new`,"n"],["liveNew","new live","n"],
  ["vids","total videos","n"],["bodies","bodies","n"],["rpa","videos per ad","n"],["live","live","n"],["life","lifetime, d","n"],["reach","EU reach","n"],...(anyUs?[["us","in US","n"]]:[]),["","window from"],["","snapshot"],["",""]];
 const tips={adsw:"ad launches per week on average over the selected period",new:"unique video files first shown in the selected period",fresh:"new body + new hook + hook move — excluding localizations and relaunches",
  reachNew:"EU reach of videos launched in the period (cumulative as of the snapshot date)",liveNew:"share of new videos that have active ads",vids:"unique video files in the collection window (with filters applied)",
  rpa:"unique videos per ad: the lower it is, the more often one video is relaunched",live:"share of videos with active ads",life:"median: from first shown to the last day live",reach:"sum over all videos in the window",us:"share of ads that ran in the US; no US reach data"};
 KINDS.forEach((k,i)=>tips["k"+i]=KFULL[i]);
 const SV={name:r=>r.b.name+r.b.platform,adsw:r=>r.x.adsw,new:r=>r.x.new,fresh:r=>r.x.fresh,reachNew:r=>r.x.reachNew,liveNew:r=>r.x.new?r.x.liveNew/r.x.new:-1,vids:r=>r.x.vids,bodies:r=>r.x.bodies,
  rpa:r=>r.x.ads?r.x.vids/r.x.ads:0,live:r=>r.x.vids?r.x.live/r.x.vids:0,life:r=>r.x.life,reach:r=>r.x.reach,us:r=>r.x.ads?r.x.us/r.x.ads:0};KINDS.forEach((_,i)=>SV["k"+i]=r=>r.x.kc[i]);
 const f=SV[cs.sort]||SV.new;R.sort((p,q)=>{const a=f(p),b=f(q);return (typeof a==="string"?a.localeCompare(b):a-b)*cs.dir});
 const hr=hdr(cols,cs,rd);[...hr.children].forEach((th,i)=>{const k=cols[i][0];if(tips[k])th.title=tips[k]+". Click to sort";if(k.startsWith("k"))th.prepend(el("span",{class:"dot",style:`background:${KCOL[+k.slice(1)]}`}))});
 const tb=el("tbody");R.forEach(r=>{const{b,x}=r,cur=b.file===HERE,on=cs.sel.has(b.file);const td=t=>el("td",{class:"n",text:t});
  const open=el("a",{href:b.file+"#scale",text:cur?"this one":"open ↗",title:"Open the project dashboard"});open.onclick=e=>e.stopPropagation();
  const tr=el("tr",{class:"go",title:"Show weekly dynamics; click again to remove",style:(on?"background:var(--chip);box-shadow:inset 3px 0 0 var(--s1)":"")},
   el("td",{style:"white-space:nowrap"},el("input",{type:"checkbox",...(on?{checked:""}:{}),style:"margin:0 6px 0 0;pointer-events:none"}),el("b",{text:b.name})," · "+(PF[b.platform]||b.platform)),
   td(x.adsw.toFixed(x.adsw<10?1:0)),td(fmt(x.new)+(r.short?"*":"")),...x.kc.map(n=>td(n||"—")),td(`${x.fresh} · ${pc(x.fresh,x.new)}`),td(x.reachNew?fr(x.reachNew):"—"),td(pc(x.liveNew,x.new)),
   td(fmt(x.vids)),td(fmt(x.bodies)),td(x.ads?(x.vids/x.ads).toFixed(2):"—"),td(pc(x.live,x.vids)),td(x.life),td(fr(x.reach)),anyUs&&td(b.geo_known&&x.ads?pc(x.us,x.ads):"—"),
   el("td",{text:dd(b.W)}),el("td",{text:dd(b.S)}),el("td",{},open));
  tr.onclick=()=>{on?cs.sel.delete(b.file):cs.sel.add(b.file);rd()};tb.append(tr)});
 // weekly dynamics
 const sel=R.filter(r=>cs.sel.has(r.b.file)).sort((p,q)=>p.b.name.localeCompare(q.b.name)||p.b.platform.localeCompare(q.b.platform));
 const dyn=el("div");
 if(!sel.length)dyn.append(el("p",{class:"muted",style:"margin:4px 0 12px",text:"Click a project row to see its weekly dynamics below. You can select several and compare."}));
 else{const zS=Math.max(...sel.map(r=>r.b.S)),zEnd=wk(zS),zAll=wk(Math.min(...sel.map(r=>r.b.W)));
  const z0=cs.weeks?Math.max(zAll,zEnd-(cs.weeks-1)*7):zAll;const W=[];for(let w=z0;w<=zEnd;w+=7)W.push(w);
  // week value: per-type array for "new", otherwise a number; null — week outside the collection window
  const val=(r,w)=>{const{b,vs}=r,a=Math.max(w,b.W),z=Math.min(w+6,b.S);if(z<a)return null;
   const nw=vs.filter(v=>v.s>=a&&v.s<=z);
   if(cs.metric==="new")return KINDS.map((_,i)=>nw.filter(v=>v.k===i).length);
   if(cs.metric==="fresh")return [0,1,2].map(i=>nw.filter(v=>v.k===i).length).concat([0,0]);
   if(cs.metric==="ads")return vs.reduce((x,v)=>x+v.st.filter(d=>d>=a&&d<=z).length,0);
   if(cs.metric==="live")return vs.filter(v=>v.s<=z&&v.e>=a).length;
   return nw.reduce((x,v)=>x+v.reach,0)};
  const tot=x=>x==null?0:Array.isArray(x)?x.reduce((p,q)=>p+q,0):x;
  const ser=sel.map(r=>({r,vals:W.map(w=>val(r,w))}));
  const gmax=Math.max(1,...ser.flatMap(s=>s.vals.map(tot)));
  const fv=n=>cs.metric==="reach"?fr(n):fmt(n);
  const nice=m=>{const p=10**Math.floor(Math.log10(m)),q=m/p;return (q<=1?1:q<=2?2:q<=5?5:10)*p};
  const chart=s=>{const{r,vals}=s,b=r.b,m0=cs.shared?gmax:Math.max(1,...vals.map(tot)),stp=Math.max(1,nice(m0/4)),nt=Math.ceil(m0/stp),mx=nt*stp;
   const w=Math.max(560,W.length*30),h=190,L=44,T=12,B=34,bw=(w-L-8)/W.length,Y=n=>T+(h-T-B)*(1-n/mx);
   const svg=sv("svg",{viewBox:`0 0 ${w} ${h}`,width:"100%",preserveAspectRatio:"xMinYMin meet"},"display:block;max-height:240px");
   for(let i=0;i<=nt;i++){const n=stp*i,y=Y(n);svg.append(sv("line",{x1:L,x2:w-4,y1:y,y2:y},"stroke:var(--grid)"));const t=sv("text",{x:L-6,y:y+4,"text-anchor":"end"},"fill:var(--text-secondary);font-size:11px");t.textContent=cs.metric==="reach"?fr(n):fmt(n);svg.append(t)}
   const step=Math.ceil(W.length/14);
   W.forEach((wd,i)=>{const x=L+i*bw+bw*.15,bwi=bw*.7,v=vals[i],full=wd>=b.W&&wd+6<=b.S;
    if(v==null){svg.append(sv("rect",{x:L+i*bw+1,y:T,width:bw-2,height:h-T-B},"fill:var(--pre)"))}
    else{let y0=h-B;const parts=Array.isArray(v)?v.map((n,k)=>[n,KCOL[k]]):[[v,"var(--s1)"]];
     parts.forEach(([n,col])=>{if(!n)return;const hh=(h-T-B)*n/mx;y0-=hh;svg.append(sv("rect",{x,y:y0,width:bwi,height:hh},`fill:${col};opacity:${full?1:.45}`))});
     const hit=sv("rect",{x:L+i*bw,y:T,width:bw,height:h-T-B},"fill:transparent;cursor:default");
     const a=Math.max(wd,b.W),z=Math.min(wd+6,b.S);
     hit.onmousemove=e=>showTip(e,`${b.name} · ${PF[b.platform]||b.platform}: ${dd(a)} – ${dd(z)}`+(full?"":" (partial week)"),
      Array.isArray(v)?[["total",tot(v)],...v.map((n,k)=>[KSHORT[k],n]).filter(([,n])=>n)]:[[CMET.find(m=>m[0]===cs.metric)[1],fv(v)]]);
     hit.onmouseleave=hideTip;svg.append(hit)}
    if(i%step===0){const t=sv("text",{x:L+i*bw+bw/2,y:h-B+14,"text-anchor":"middle"},"fill:var(--text-secondary);font-size:11px");t.textContent=dd(wd);svg.append(t)}});
   svg.append(sv("line",{x1:L,x2:w-4,y1:h-B,y2:h-B},"stroke:var(--axis)"));
   const sumAll=vals.reduce((p,q)=>p+tot(q),0),wks=vals.filter(v=>v!=null).length;
   return el("div",{class:"card"},el("div",{style:"display:flex;gap:10px;align-items:baseline;margin-bottom:6px"},el("b",{text:`${b.name} · ${PF[b.platform]||b.platform}`}),
    el("span",{class:"muted",style:"font-size:12px",text:cs.metric==="live"?`on average ${fmt(sumAll/Math.max(1,wks))} per week`:`in ${wks} ${pl(wks,"week","weeks")}: ${fv(sumAll)}, on average ${fv(sumAll/Math.max(1,wks))} per week`})),svg)};
  // weekly table: rows are weeks (latest first), per project — new / new content / launches / live
  const wt=el("tbody");W.slice().reverse().forEach(wd=>{const tr=el("tr",{},el("td",{style:"white-space:nowrap",text:`${dd(wd)} – ${dd(Math.min(wd+6,zS))}`+(wd+6>zS?" (partial)":"")}));
   sel.forEach(r=>{const{b,vs}=r,a=Math.max(wd,b.W),z=Math.min(wd+6,b.S);if(z<a){tr.append(el("td",{class:"n muted",text:"—",colspan:"4"}));return}
    const nw=vs.filter(v=>v.s>=a&&v.s<=z),fresh=nw.filter(v=>v.k>=0&&v.k<3).length;
    tr.append(el("td",{class:"n",text:nw.length||"·"}),el("td",{class:"n",text:fresh||"·"}),el("td",{class:"n",text:vs.reduce((x,v)=>x+v.st.filter(d=>d>=a&&d<=z).length,0)||"·"}),el("td",{class:"n",text:vs.filter(v=>v.s<=z&&v.e>=a).length||"·"}))});
   wt.append(tr)});
  const wh1=el("tr",{},el("th",{text:"week",rowspan:"2"}),...sel.map(r=>el("th",{colspan:"4",style:"text-align:center;border-left:1px solid var(--grid)",text:`${r.b.name} · ${PF[r.b.platform]||r.b.platform}`})));
  const wh2=el("tr",{},...sel.flatMap(()=>["new","new content","ads","live"].map((t,i)=>el("th",{class:"n",text:t,style:i?"":"border-left:1px solid var(--grid)"}))));
  [wh1,wh2].forEach(x=>[...x.children].forEach(th=>th.style.cursor="default"));
  dyn.append(el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin:4px 0 10px"},
    el("b",{style:"font-size:14px",text:"Weekly dynamics"}),
    el("span",{class:"muted"},"Metric ",segBtn(CMET,()=>cs.metric,v=>cs.metric=v)),
    el("span",{class:"muted"},"Weeks ",segBtn([[8,"8"],[13,"13"],[26,"26"],[0,"whole window"]],()=>cs.weeks,v=>cs.weeks=v)),
    sel.length>1&&el("span",{class:"muted"},"Y axis ",segBtn([[true,"shared"],[false,"own"]],()=>cs.shared,v=>cs.shared=v))),
   el("div",{style:"display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:0 12px"},...ser.map(chart)),
   el("div",{class:"card",style:"padding:0 0 4px;overflow-x:auto"},el("table",{class:"cmp"},el("thead",{},wh1,wh2),wt)))}
 root.replaceChildren(filt,el("div",{class:"card",style:"padding:0 0 4px;overflow-x:auto"},el("table",{class:"cmp"},el("thead",{},hr),tb)),dyn,
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Row — "}),`a game and platform; iOS and Android are counted separately. Clicking a row adds the project to the weekly dynamics; "open ↗" opens its dashboard.`),
   el("li",{},el("b",{text:"Period — "}),`"new", ad launches, "new content" and reach of new are counted over the selected days up to each project's snapshot date. "*" means the collection window is shorter than the period, so it is counted from the start of the window. Other columns cover the whole window.`),
   el("li",{},el("b",{text:"Filters — "}),"apply to all columns and to the dynamics. The reach threshold is off by default: fresh videos have not built up reach yet."),
   el("li",{},el("b",{text:"Ad and video — "}),`an ad is a record in Ad Library, a video is a unique video file. One video is usually launched with many ads, so "how many creatives they make" means videos and especially "new content".`),
   el("li",{},el("b",{text:"New content — "}),"new videos where the footage itself changed: a new body, a new hook on an old body, or a hook moved to another body. Localizations (the same video in another language) and relaunches (the same video in a new file) are not included."),
   el("li",{},el("b",{text:"Weeks — "}),`start on Monday. A pale bar is a partial week (start of the collection window or the snapshot week); gray fill is a week outside the project's collection window. In the first weeks of the window "New body" is overstated: we cannot see what ran before the window.`),
   el("li",{},el("b",{text:"Videos live — "}),"videos shown on at least one day of the week. EU reach of new is cumulative as of the snapshot date, so for recent weeks it is still growing."),
   el("li",{},el("b",{text:"Countries — "}),"the data includes only ads that were shown in the EU or UK; reach covers only those.")))}
{const h=location.hash.slice(1);if(["overview","map","scale","grow"].includes(h)||(h==="geo"&&C)||(h==="cmp"&&!$("tab-cmp").hidden))st.tab=h}
if(!C)$("tab-geo").hidden=true;
let rz;addEventListener("resize",()=>{clearTimeout(rz);rz=setTimeout(()=>{if(st.tab==="map")drawMap()},150)});
draw();
</script></body></html>"""


NAMES = {"GB": "United Kingdom", "DE": "Germany", "FR": "France", "IT": "Italy", "ES": "Spain", "NL": "Netherlands",
         "SE": "Sweden", "NO": "Norway", "DK": "Denmark", "FI": "Finland", "CH": "Switzerland", "AT": "Austria",
         "BE": "Belgium", "IE": "Ireland", "US": "United States", "CA": "Canada", "AU": "Australia", "NZ": "New Zealand",
         "JP": "Japan", "KR": "South Korea", "TW": "Taiwan", "HK": "Hong Kong", "SG": "Singapore", "BR": "Brazil",
         "MX": "Mexico", "AR": "Argentina", "CL": "Chile", "CO": "Colombia", "TR": "Turkey", "SA": "Saudi Arabia",
         "AE": "UAE", "ID": "Indonesia", "IN": "India", "PL": "Poland", "PT": "Portugal", "GR": "Greece",
         "CZ": "Czechia", "HU": "Hungary", "RO": "Romania", "BG": "Bulgaria", "HR": "Croatia", "SK": "Slovakia",
         "SI": "Slovenia", "LT": "Lithuania", "LV": "Latvia", "EE": "Estonia", "LU": "Luxembourg", "MT": "Malta",
         "CY": "Cyprus", "RE": "Réunion", "GF": "French Guiana", "GP": "Guadeloupe", "MQ": "Martinique",
         "YT": "Mayotte", "MF": "Saint Martin", "AX": "Åland Islands"}
GROUPS = {"Tier-1 Europe": "GB DE FR IT ES NL SE NO DK FI CH AT BE IE", "Tier-2 Europe": "PL PT CZ GR HU RO SK SI HR LU",
          "English-speaking": "US CA AU NZ",
          "Tier-1 Asia": "JP KR TW HK SG", "Latin America": "BR MX AR CL CO"}


def countries(app_name, platform, dbp, probe_path, window_start, snap):
    """Per-country summary from the database (reach in EU countries and the UK) and the geo_probe.py probe (number of ads)."""
    import collections
    con = connect(dbp)
    rows = con.execute("""SELECT a.id, p.platform, a.ad_delivery_stop_time IS NULL, a.raw,
            CAST(a.ad_delivery_start_time AS DATE), CAST(a.ad_delivery_stop_time AS DATE) FROM ads a JOIN ad_app p USING (id)
        WHERE p.app = ? AND p.platform IN ('ios', 'android') AND p.method IN ('store_id', 'official_page', 'payer+name')""",
                       [app_name]).fetchall()
    con.close()
    plat = {r[0]: r[1] for r in rows}
    active = {r[0] for r in rows if r[2]}
    reach = collections.defaultdict(lambda: collections.Counter())   # country -> platform -> reach
    seen = collections.defaultdict(set)                               # country -> ids (from the reach breakdown)
    span = {r[0]: (r[4], r[5]) for r in rows}
    for i, pf, _, raw, *_ in rows:
        for b in json.loads(raw).get("age_country_gender_reach_breakdown") or []:
            n = sum(int(x.get(k) or 0) for x in b.get("age_gender_breakdowns") or [] for k in ("male", "female", "unknown"))
            reach[b["country"]][pf] += n
            seen[b["country"]].add(i)
    probe = json.load(open(probe_path)) if probe_path and os.path.exists(probe_path) else {}
    g_of = {c: g for g, cs in GROUPS.items() for c in cs.split()}
    out, by_group = [], collections.defaultdict(set)
    for cc in sorted(set(probe) | set(seen)):
        eu = cc in seen
        ids = (set(probe.get(cc, ())) & set(plat)) | seen[cc]   # the probe can be cut short; the reach breakdown fills the gap
        group = g_of.get(cc) or ("Rest of Europe" if eu else "Other")
        by_group[group] |= ids
        r = dict(cc=cc, name=NAMES.get(cc, cc), group=group, eu=eu, cut=not eu and len(probe.get(cc, ())) == 1000)
        for pf in ("ios", "android"):
            r[f"ads_{pf}"] = sum(1 for i in ids if plat[i] == pf)
            r[f"act_{pf}"] = sum(1 for i in ids if plat[i] == pf and i in active)
            r[f"reach_{pf}"] = reach[cc][pf] if eu else 0
        out.append(r)
    # weeks (from Monday) from window start to snapshot: launches and live ads per country
    import datetime as dt
    d0, d1 = dt.date.fromisoformat(window_start), dt.date.fromisoformat(snap)
    w0 = d0 - dt.timedelta(days=d0.weekday())
    weeks = [w0 + dt.timedelta(days=7 * k) for k in range((d1 - w0).days // 7 + 1)]
    ep = dt.date(1970, 1, 1)

    def series(ids):
        res = {}
        for pf in ("ios", "android"):
            L, A = [0] * len(weeks), [0] * len(weeks)
            for i in ids:
                a, b = span[i]
                if plat[i] != pf or a is None:
                    continue
                if d0 <= a <= d1:
                    L[(a - w0).days // 7] += 1
                for k in range(max(0, (a - w0).days // 7), min(len(weeks) - 1, ((b or d1) - w0).days // 7) + 1):
                    A[k] += 1
            res[f"l_{pf}"], res[f"a_{pf}"] = L, A
        return res

    for r in out:
        r.update(series((set(probe.get(r["cc"], ())) & set(plat)) | seen[r["cc"]]))
    tot = series(span)
    gser = {g: series(ids) for g, ids in by_group.items()}   # group, deduplicated across its countries
    order = [*GROUPS, "Rest of Europe", "Other"]
    return dict(platform=platform, rows=out, weeks=[(w - ep).days for w in weeks], total=tot, gser=gser, groups=[g for g in order if by_group.get(g)],
                group_ads={g: {pf: sum(1 for i in ids if plat[i] == pf) for pf in ("ios", "android")} for g, ids in by_group.items()},
                note=("number of ads — per-country probe " + os.path.basename(probe_path) + "; for countries without a probe — from the reach breakdown."
                      if probe else "number of ads — from the reach breakdown, EU countries and the UK only."))


def connect(dbp):
    """Read-only database. If another process holds it (a download is running), read a temporary copy."""
    import duckdb
    try:
        return duckdb.connect(dbp, read_only=True)
    except duckdb.IOException:
        import shutil
        import tempfile
        d = tempfile.mkdtemp(prefix="adlib_")
        shutil.copy(dbp, f"{d}/db.duckdb")
        if os.path.exists(dbp + ".wal"):
            shutil.copy(dbp + ".wal", f"{d}/db.duckdb.wal")
        print("database is held by another process — reading a copy")
        return duckdb.connect(f"{d}/db.duckdb")


def app_of(out):
    """App and platform — from the file name board_<app>_<platform>[_suffix].html and projects.toml."""
    import re
    import config
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    app = config.load().get(m[1]) if m else None
    return (app, m[1], m[2]) if app else None


def update_for(out, dbp):
    """What changed since the previous collection: collection days come from the ads' first_seen."""
    try:
        ap = app_of(out)
        if not ap:
            return None
        con = connect(dbp)
        q = "FROM ads a JOIN ad_app p USING (id) WHERE p.app = ? AND p.platform = ?"
        arg = [ap[0]["name"], ap[2]]
        last = con.execute(f"SELECT max(last_seen)::date {q}", arg).fetchone()[0]
        prev = con.execute(f"SELECT max(first_seen::date) {q} AND first_seen::date < ?", arg + [last]).fetchone()[0]
        prev = prev or last
        added, launched, stopped, active = con.execute(f"""SELECT count(*) FILTER (WHERE first_seen::date = ?),
            count(*) FILTER (WHERE ad_delivery_start_time::date > ?), count(*) FILTER (WHERE ad_delivery_stop_time::date >= ?),
            count(*) FILTER (WHERE ad_delivery_stop_time IS NULL) {q}""", [last, prev, prev] + arg).fetchone()
        con.close()
        return dict(last=str(last), prev=str(prev), added=added, launched=launched, stopped=stopped, active=active)
    except Exception as e:  # noqa: BLE001
        print(f"data-update strip skipped: {type(e).__name__}: {str(e)[:120]}")
        return None


def audience_for(out, dbp, D):
    """Reach of each video by country, gender and age (Meta's per-ad breakdown): fields rc and au on videos
    and an overall gender × age table. The video md5 is taken from the path of its frame."""
    import collections
    import re
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    if not m:
        return None
    try:
        import config
        import duckdb
        app = config.load().get(m[1])
        if not app:
            return None
        idx = {v["th"][0].split("/")[-2]: v for v in D["videos"]}
        con = connect(dbp)
        rows = con.execute("""SELECT m.md5, a.reach_breakdown FROM media m JOIN ads a ON a.id = m.ad_id JOIN ad_app p ON p.id = a.id
            WHERE m.status = 'ok' AND p.app = ? AND p.platform = ? AND a.reach_breakdown IS NOT NULL""", [app["name"], m[2]]).fetchall()
        con.close()
        ages = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
        demo = {a: [0, 0] for a in ages}
        for v in idx.values():
            v["rc"], v["au"] = collections.Counter(), [0, 0, 0, 0]
        for md5, br in rows:
            v = idx.get(md5)
            if not v:
                continue
            for b in json.loads(br) or []:
                for x in b.get("age_gender_breakdowns") or []:
                    ml, fm, un = (int(x.get(k) or 0) for k in ("male", "female", "unknown"))
                    v["rc"][b["country"]] += ml + fm + un
                    if x.get("age_range") in demo:
                        demo[x["age_range"]][0] += ml
                        demo[x["age_range"]][1] += fm
                        v["au"][0] += ml
                        v["au"][1] += fm
                        v["au"][2 if x["age_range"] in ages[:2] else 3] += ml + fm + un
        return dict(ages=ages, demo=demo)
    except Exception as e:  # noqa: BLE001 — database busy or no data: the dashboard is built without audience
        print(f"audience skipped: {type(e).__name__}: {str(e)[:120]}")
        return None


def geo_for(out, dbp, probe, window_start, snap):
    """App and platform — from the file name board_<app>_<platform>.html and projects.toml."""
    import re
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    if not m:
        return None
    try:
        import config
        app = config.load().get(m[1])
        if not app:
            return None
        probe = probe or os.path.join(os.path.dirname(out), f"geo_probe_{m[1]}.json")
        return countries(app["name"], m[2], dbp, probe, window_start, snap)
    except Exception as e:  # noqa: BLE001 — database held by another process or no data: the dashboard is built without the tab
        print(f"countries tab skipped: {type(e).__name__}: {str(e)[:120]}")
        return None


def summary(D):
    """Project metrics for the "Project comparison" tab."""
    import datetime as dt
    import statistics
    V, snap = D["videos"], dt.date.fromisoformat(D["snap"])
    day = dt.date.fromisoformat
    kinds = ["новое тело", "новый хук на старом теле", "перенос хука на другое тело", "локализация", "перезапуск"]
    new = [v for v in V if (snap - day(v["start"])).days < 30]
    k30 = [sum(v["kind"] == k for v in new) for k in kinds]
    starts = [day(s) for v in V for s, _ in v["iv"]]
    ads = sum(v["ads"] for v in V)
    life = [((day(v["stop"]) if v.get("stop") and not v["active"] else snap) - day(v["start"])).days + 1 for v in V]
    return dict(videos=len(V), ads=ads, bodies=len({v["body"] for v in V}), live=sum(v["active"] > 0 for v in V),
                ads_week=round(sum((snap - s).days < 28 for s in starts) / 4), new30=len(new), kinds30=k30, fresh30=sum(k30[:3]),
                life=round(statistics.median(life)) if life else 0, reach=sum(v["reach"] for v in V),
                us=round(sum(v.get("us_ads") or 0 for v in V) / ads, 3) if D.get("geo_known") and ads else None)


def compact(D):
    """Project videos in compact form for the "Project comparison" tab: filters and weekly dynamics are computed in the browser.
    Row: [first-shown day, last day live, live 0/1, type, language, EU reach, ads, ads in the US,
    geo (eu/us/…), ad launch days, body]. Days are day numbers since 1970-01-01, same as dn() in the page."""
    import datetime as dt
    kinds = ["новое тело", "новый хук на старом теле", "перенос хука на другое тело", "локализация", "перезапуск"]
    e0 = dt.date(1970, 1, 1)
    n = lambda s: (dt.date.fromisoformat(s) - e0).days  # noqa: E731
    snap = n(D["snap"])
    rows = []
    for v in D["videos"]:
        alive = 1 if v["active"] else 0
        last = snap if alive or not v.get("stop") else n(v["stop"])
        k = kinds.index(v["kind"]) if v["kind"] in kinds else -1
        rows.append([n(v["start"]), last, alive, k, v.get("lang") or "?", int(v["reach"] or 0), v["ads"], v.get("us_ads") or 0,
                     v.get("geo"), sorted(n(s) for s, _ in v["iv"]), v["body"]])
    return rows


def update_index(out, D, window_start):
    """Shared dashboard list boards.js next to the reports: it drives the project switcher and the comparison.
    Trial builds (a name with a tail such as _nov) are not added to the list."""
    import re
    m = re.fullmatch(r"board_(.+)_(ios|android)\.html", os.path.basename(out))
    if not m:
        return
    import config
    app = config.load().get(m[1])
    if not app:
        return
    folder = os.path.dirname(out) or "."
    path = os.path.join(folder, "boards.js")
    items = []
    if os.path.exists(path):
        try:
            items = json.loads(open(path).read().split("=", 1)[1].rstrip().rstrip(";"))
        except (ValueError, IndexError):
            items = []
    me = os.path.basename(out)
    items = [b for b in items if b["file"] != me and os.path.exists(os.path.join(folder, b["file"]))]
    items.append(dict(file=me, slug=m[1], name=app["name"], platform=m[2], snap=D["snap"], window=window_start, m=summary(D),
                      geo_known=bool(D.get("geo_known")), v=compact(D)))
    tmp = path + ".tmp"
    open(tmp, "w").write("window.BOARDS=" + json.dumps(items, ensure_ascii=False) + ";\n")
    os.replace(tmp, path)
    print(f"{path}: {len(items)} dashboards in the list")


def countries_label(out):
    """The app's collection countries from projects.toml — for the header caption."""
    import re
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    try:
        import config
        cs = config.load()[m[1]]["countries"]
        return ", ".join(cs) if len(cs) <= 6 else f"{', '.join(cs[:3])} +{len(cs) - 3}"
    except Exception:  # noqa: BLE001 — file name does not match the pattern or the app is not in the config
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/reports/hooks_wos_ios.html", help="hooks_*.html or JSON from hooks_report.py --json")
    ap.add_argument("--out", default="data/reports/board_wos_ios.html")
    ap.add_argument("--title", default="Whiteout Survival, iOS")
    ap.add_argument("--window-start", default="2026-11-01", help="date from which ads are in the sample (collection window)")
    ap.add_argument("--db", default=os.getenv("DB_PATH", "data/adlib.duckdb"), help="database for the countries tab")
    ap.add_argument("--probe", help="geo_probe.py probe (default: geo_probe_<app>.json next to the report)")
    a = ap.parse_args()
    D = load(a.src)
    G = geo_for(a.out, a.db, a.probe, a.window_start, D["snap"])
    main_rel = os.path.relpath(a.src, os.path.dirname(a.out) or ".")
    D["aud"] = audience_for(a.out, a.db, D)
    D["countries"] = countries_label(a.out)
    D["upd"] = update_for(a.out, a.db)
    html = (PAGE.replace("__DATA__", json.dumps(D, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__GEO__", json.dumps(G, ensure_ascii=False))
            .replace("__TITLE__", a.title).replace("__WIN__", a.window_start).replace("__MAIN__", f"{main_rel}?v={int(os.path.getmtime(a.src))}"))
    assert "access_token" not in html
    open(a.out, "w").write(html)
    print(f"{a.out}: {len(D['videos'])} videos, {len(html) // 1024} KB")
    update_index(a.out, D, a.window_start)


if __name__ == "__main__":
    main()
