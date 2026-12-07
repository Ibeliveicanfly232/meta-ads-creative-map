"""Дашборд из вкладок поверх данных hooks_report.py (сам отчёт хуков не меняется).

- Обзор: исходный hooks_*.html как есть (во фрейме).
- Карта креативов: время по горизонтали, каждое тело — дорожка, внутри дорожки строка на каждый хук.
  Кружок — ролик (размер = охват EU, цвет = тип), ветки — новые хуки на теле, пунктир между дорожками —
  перенос хука на другое тело. Масштаб, перетаскивание, фильтры, клик — карточка ролика.
- Что растёт: новые ролики за 7/14/30 дней, новое по дням (реальные данные), набор охвата по дням и прирост
  за 7 дней (пока модель: Meta отдаёт только итог на дату сбора, история по дням копится в reach_history).
- География и аудитория: пол и возраст охвата, аудитория тел, по каждой стране — объявления, активные, охват (только ЕС и Великобритания), сравнение iOS и Android,
  группы Тир-1 Европа, англоязычные, Тир-1 Азия, Латинская Америка. Данные — из базы и замера geo_probe.py.
- Скейл: рейтинг тел или хуков по темпу (охват EU на день показа) и по поведению рекламодателя;
  сортировка по любому столбцу в обе стороны:
  объявления, языки, новые хуки, срок жизни, мини-таймлайн запусков, статус.

Охват — eu_total_reach из Ad Library: накопленный к дате среза, динамики по дням нет.

    python board_report.py --src data/reports/hooks_wos_ios.html --out data/reports/board_wos_ios.html
"""
import argparse
import json
import os

from history_report import load

PAGE = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Креативы — __TITLE__</title>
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
/* карта */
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
/* скейл */
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:middle}
th{font-size:12px;color:var(--text-secondary);font-weight:600;white-space:nowrap;cursor:pointer;position:sticky;top:46px;background:var(--surface-1);z-index:5}
th.on:after{content:" ↓"}th.on.up:after{content:" ↑"}
.tab{white-space:nowrap}.upd{display:flex;flex-wrap:wrap;gap:4px 18px;padding:5px 20px;font-size:12px;color:var(--text-secondary);background:var(--chip);border-bottom:1px solid var(--border)}.upd b{color:var(--text-primary);font-weight:600}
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
<div class="top"><b id="ttl">__TITLE__</b><select id="proj" hidden title="Проект и платформа" style="font:inherit;font-weight:600;font-size:15px;padding:3px 6px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)"></select>
 <button class="tab" data-t="overview">Обзор</button><button class="tab" data-t="map">Карта креативов</button><button class="tab" data-t="scale">Скейл</button><button class="tab" data-t="grow">Что растёт</button><button class="tab" data-t="geo" id="tab-geo">География и аудитория</button><button class="tab" data-t="cmp" id="tab-cmp" hidden>Сравнение проектов</button>
 <label class="geof" id="geo-f" hidden>Охват считать по <select id="f-geo"></select></label>
 <span class="meta" id="meta"></span></div>
<div class="upd" id="upd" hidden></div>
<div id="p-overview" hidden><iframe data-src="__MAIN__" title="Обзор"></iframe></div>
<div id="p-work" class="wrap" hidden>
 <div class="card filters">
  <div class="fg"><label>Язык ролика</label><div class="chips" id="f-lang"></div></div>
  <div class="fg"><label>Тип креатива</label><div class="chips" id="f-kind"></div></div>
  <div class="fg" id="fg-us"><label title="По США Meta не отдаёт охват — известно только, показывалось ли объявление там. «Только США»: шёл в США и не шёл в странах Тир-1 Европы; порог охвата для них не применяется.">США (факт показа, без охвата)</label><div class="chips" id="f-us"></div></div>
  <div class="fg ms"><label>Первый показ</label><div class="chips" id="f-per"></div></div>
  <div class="fg ms"><label>Охват ролика от</label><select id="f-reach"><option value="0">любой</option><option value="1000">1 тыс</option><option value="10000" selected>10 тыс</option><option value="100000">100 тыс</option><option value="1000000">1 млн</option></select></div>
  <div class="fg ms"><label>&nbsp;</label><label class="muted"><input type="checkbox" id="f-act"> только с активными объявлениями</label></div>
 </div>
 <div id="p-map" hidden></div>
 <div id="p-scale" hidden></div>
 <div id="p-grow" hidden></div>
</div>
<div id="p-geo" class="wrap" hidden></div>
<div id="p-cmp" class="wrap" hidden></div>
<div class="tip" id="tip"></div><div class="det" id="det"></div>
<script src="boards.js"></script>
<script>
const D=__DATA__,WIN="__WIN__",C=__GEO__;
const V=D.videos,SNAP=D.snap,RECENT=D.recent_d||14;
const KINDS=["новое тело","новый хук на старом теле","перенос хука на другое тело","локализация","перезапуск"];
const KSHORT=["новое тело","новый хук","перенос хука","локализация","перезапуск"];
const KCOL=["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)"];
const MG=["янв","фев","мар","апр","мая","июн","июл","авг","сен","окт","ноя","дек"];
const dn=s=>Math.round(Date.parse(s+"T00:00:00Z")/864e5),ds=n=>new Date(n*864e5).toISOString().slice(0,10);
const dd=n=>{const d=new Date(n*864e5);return d.getUTCDate()+" "+MG[d.getUTCMonth()]};
const S0=dn(SNAP),W0=dn(WIN);
const fmt=n=>Math.round(n).toLocaleString("ru-RU");
const fr=n=>n>=1e6?(n/1e6).toFixed(n>=1e7?0:1).replace(".",",")+" млн":n>=1e3?Math.round(n/1e3)+" тыс":String(Math.round(n));
const pl=(n,a,b,c)=>{const m=n%10,h=n%100;return m===1&&h!==11?a:m>=2&&m<=4&&(h<12||h>14)?b:c};
const el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else if(k.startsWith("on"))e[k]=v;else e.setAttribute(k,v)}for(const x of c)if(x!=null&&x!==false)e.append(x);return e};
const NS="http://www.w3.org/2000/svg";const sv=(t,a={},style)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(style)e.setAttribute("style",style);return e};
// простой http.server сбрасывает соединения при пачке запросов — повторяем загрузку кадра
const img=src=>{const i=el("img",{src,loading:"lazy",alt:""});let n=0;i.onerror=()=>{if(n++<4)setTimeout(()=>{i.src=src+"?r="+n},300*n+Math.random()*400)};return i};
const adUrl=v=>"https://www.facebook.com/ads/library/?id="+v.ad;
const $=id=>document.getElementById(id);

V.forEach(v=>{v.s=dn(v.start);v.alive=v.active>0;v.e=v.alive?S0:dn(v.stop||SNAP);v.life=v.e-v.s+1;v.k=KINDS.indexOf(v.kind)});
// подписи Х…/Т… — те же, что в основном отчёте (по убыванию числа роликов)
function labels(key,p){const c={};V.forEach(v=>{if(v[key]!=null)c[v[key]]=(c[v[key]]||0)+1});const ids=Object.keys(c).sort((a,b)=>c[b]-c[a]||a-b);const m={};ids.forEach((id,k)=>m[id]=p+(k+1));return m}
const HL=labels("hook","Х"),BL=labels("body","Т");
$("meta").textContent=`срез на ${dd(S0)} ${SNAP.slice(0,4)} · ${fmt(V.length)} ${pl(V.length,"ролик","ролика","роликов")}`;

// ---- фильтры
const st={lang:new Set(),kind:new Set(),us:"",from:0,reach:10000,act:false,tab:"overview",geo:""};
const LANGS=Object.entries(V.reduce((a,v)=>(a[v.lang||"?"]=(a[v.lang||"?"]||0)+1,a),{})).sort((a,b)=>b[1]-a[1]);
LANGS.forEach(([l,n])=>{const b=el("button",{class:"chip","aria-pressed":"false",text:`${l} · ${n}`});b.onclick=()=>{st.lang.has(l)?st.lang.delete(l):st.lang.add(l);b.setAttribute("aria-pressed",st.lang.has(l));draw()};$("f-lang").append(b)});
KINDS.forEach((k,i)=>{const b=el("button",{class:"chip","aria-pressed":"false"},el("span",{class:"dot",style:`background:${KCOL[i]}`}),KSHORT[i]);b.onclick=()=>{st.kind.has(k)?st.kind.delete(k):st.kind.add(k);b.setAttribute("aria-pressed",st.kind.has(k));draw()};$("f-kind").append(b)});
[["всё",0],[`с ${dd(W0)}`,W0],["30 дней",S0-30],["14 дней",S0-14]].forEach(([t,f],i)=>{const b=el("button",{class:"chip","aria-pressed":String(i===0),text:t});b.onclick=()=>{st.from=f;$("f-per").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));draw()};$("f-per").append(b)});
$("f-reach").onchange=e=>{st.reach=+e.target.value;draw()};$("f-act").onchange=e=>{st.act=e.target.checked;draw()};
// США: «только США» — ролик шёл в США и не шёл ни в одной стране Тир-1 Европы; охват EU у таких почти нулевой, порог охвата к ним не применяется
const usOk=(v,g=st.us)=>!g||(g==="in"?v.us_ads>0:g==="out"?v.geo==="eu":v.geo==="us");
if(D.geo_known)[["","все"],["in","идёт в США"],["out","не идёт в США"],["only","только США"]].forEach(([val,lab],i)=>{
 const b=el("button",{class:"chip","aria-pressed":String(i===0),text:val?`${lab} · ${V.filter(v=>usOk(v,val)).length}`:lab});
 b.onclick=()=>{st.us=val;$("f-us").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));draw()};$("f-us").append(b)});
else $("fg-us").style.display="none";
const filtered=()=>V.filter(v=>(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v)&&v.s>=st.from&&(st.us==="only"||v.reach>=st.reach)&&(!st.act||v.alive));

// заголовок таблицы: клик — сортировка, повторный клик — в обратную сторону
const hdr=(cols,s,redraw)=>{const hr=el("tr");cols.forEach(([k,t,c])=>{const on=k&&k===s.sort;const th=el("th",{class:(c||"")+(on?(s.dir>0?" on up":" on"):""),text:t,title:k?"Сортировать; повторный клик — в обратную сторону":""});
 if(k)th.onclick=()=>{if(s.sort===k)s.dir=-(s.dir||-1);else{s.sort=k;s.dir=-1}redraw()};else th.style.cursor="default";hr.append(th)});return hr};
// охват по выбранным странам (разбивка Meta по объявлению); без выбора — общий охват ЕС и Великобритании
const T1=new Set("GB DE FR IT ES NL SE NO DK FI CH AT BE IE".split(" ")),T2=new Set("PL PT CZ GR HU RO SK SI HR LU".split(" "));
const tier=c=>T1.has(c)?"t1":T2.has(c)?"t2":"rest";
V.forEach(v=>v.reach0=v.reach);
function applyGeo(){const g=st.geo;V.forEach(v=>{v.reach=!g?v.reach0:Object.entries(v.rc||{}).reduce((a,[c,r])=>a+(g==="t1"||g==="t2"||g==="rest"?(tier(c)===g?r:0):c===g?r:0),0)})}

// ---- группы
function mk(vs,key){const M=new Map();vs.slice().sort((a,b)=>a.s-b.s||a.i-b.i).forEach(v=>{const id=v[key];if(id==null)return;if(!M.has(id))M.set(id,[]);M.get(id).push(v)});
 const L=key==="body"?BL:HL,C=key==="body"?D.body_centers:D.hook_centers;
 return [...M].map(([id,m])=>{const g={key,id,m,label:L[id],n:m.length,first:m[0].s,last:m[m.length-1].s,end:Math.max(...m.map(v=>v.e)),alive:m.some(v=>v.alive),
  reach:m.reduce((a,v)=>a+v.reach,0),best:Math.max(...m.map(v=>v.reach)),ads:m.reduce((a,v)=>a+v.ads,0),active:m.reduce((a,v)=>a+v.active,0),us:m.reduce((a,v)=>a+(v.us_ads||0),0),
  langs:new Set(m.map(v=>v.lang||"?")).size,other:new Set(m.map(v=>key==="body"?v.hook:v.body).filter(x=>x!=null)).size};
  g.life=g.end-g.first+1;g.tempo=g.reach/g.life;
  g.status=!g.alive?2:S0-g.last<=RECENT?0:1;
  const c=C[id];g.center=c!=null&&V[c]&&V[c][key]===id?V[c]:m[0];g.frame=key==="body"?g.center.th_body:g.center.th[0];return g})}
const STAT=[["льют сейчас","var(--good)","▲"],["держат, новых нет","var(--warning)","■"],["остановили","var(--other)","✕"]];
const badge=s=>el("span",{class:"badge"},el("span",{class:"dot",style:`background:${STAT[s][1]};margin:0`}),STAT[s][2]+" "+STAT[s][0]);

const tip=$("tip");
function showTip(e,title,rows){tip.replaceChildren(el("b",{text:title}),...rows.map(([l,v])=>el("div",{},el("span",{class:"muted",text:l}),el("span",{text:String(v)}))));
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-300)+"px";tip.style.top=Math.min(e.clientY+14,innerHeight-170)+"px"}
const hideTip=()=>tip.style.display="none";

// ---- карточка ролика
function detail(v){const d=$("det");if(!v){d.style.display="none";ms.sel=null;return}
 d.replaceChildren(el("button",{class:"x",text:"×",onclick:()=>{detail(null);drawMap()}}),
  el("div",{class:"fr"},...v.th.map(img),img(v.th_body)),
  el("div",{},el("span",{class:"dot",style:`background:${KCOL[v.k]}`}),el("b",{text:v.kind})),
  v.title?el("div",{class:"muted",text:"«"+v.title.slice(0,90)+"»"}):null,
  el("dl",{},...[["хук",v.hook==null?"без хука":HL[v.hook]+(v.hook_known?` · ${v.hook_s} с`:" · не отделён")],["тело",BL[v.body]],["язык",(v.lang||"?")+(v.voice?" · с озвучкой":" · без озвучки")],
   ["первый показ",dd(v.s)],["в показе",v.alive?`${v.life} дн, идёт`:`${v.life} дн, до ${dd(v.e)}`],["объявлений",`${v.ads} (активных ${v.active})`],
   ["охват EU",fmt(v.reach)+` · ${fr(v.reach/v.life)} в день`]].flatMap(([a,b])=>[el("dt",{text:a}),el("dd",{text:b})])),
  el("div",{style:"margin-top:8px"},el("a",{href:adUrl(v),target:"_blank",text:"Открыть в Ad Library ↗"})));
 d.style.display="block"}

// ================= Карта
const ms={top:20,sort:"reach",zoom:1,sel:null,hl:null,focus:null,open:new Set(),all:false};
const ROW=20,PAD=8,AXH=26,HEAD=56,GAP=6;
// блоки внутри раскрытого тела: с чего тело началось, какие хуки к нему приклеили новые, какие перенесли с других тел
const BANDS=[["base","исходный ролик","var(--s1)"],["new","новые хуки","var(--s2)"],["move","перенос хука","var(--s3)"]];
function drawMap(){const root=$("p-map");const keepScroll=root.querySelector(".scroll")?root.querySelector(".scroll").scrollLeft:null;
 const vs=filtered();let G=mk(vs,"body");
 const S={reach:(a,b)=>b.reach-a.reach,tempo:(a,b)=>b.tempo-a.tempo,n:(a,b)=>b.n-a.n||b.reach-a.reach,first:(a,b)=>a.first-b.first,last:(a,b)=>b.last-a.last||b.reach-a.reach};
 G.sort(S[ms.sort]);const total=G.length;let shown=ms.top?G.slice(0,ms.top):G;
 if(ms.focus!=null&&!shown.some(g=>g.id===ms.focus)){const f=G.find(g=>g.id===ms.focus);if(f)shown=[f,...shown]}
 // панель управления
 const sel=(opts,val,on)=>{const s=el("select");opts.forEach(([v,t])=>s.append(el("option",{value:v,text:t})));s.value=val;s.onchange=e=>on(e.target.value);return s};
 const bar=el("div",{class:"card",style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px"},
  el("label",{class:"muted"},"Тел на карте ",sel([[10,"10"],[20,"20"],[40,"40"],[0,"все"]],ms.top,v=>{ms.top=+v;drawMap()})),
  el("button",{class:"btn",text:ms.all?"Свернуть все":"Раскрыть все",onclick:()=>{ms.all=!ms.all;ms.open.clear();drawMap()}}),
  el("label",{class:"muted"},"Порядок ",sel([["reach","по охвату"],["tempo","по темпу (охват в день)"],["n","по числу роликов"],["first","по первому показу"],["last","по свежему запуску"]],ms.sort,v=>{ms.sort=v;drawMap()})),
  el("span",{class:"muted",text:`показано ${shown.length} из ${total} ${pl(total,"тела","тел","тел")} · ${shown.reduce((a,g)=>a+g.n,0)} ${pl(shown.reduce((a,g)=>a+g.n,0),"ролик","ролика","роликов")}`}),
  el("span",{style:"margin-left:auto;display:flex;gap:12px;flex-wrap:wrap"},...KINDS.map((k,i)=>el("span",{},el("span",{class:"dot",style:`background:${KCOL[i]}`}),KSHORT[i]))));
 if(!shown.length){root.replaceChildren(bar,el("p",{class:"muted",text:"По этим фильтрам роликов нет."}));return}
 // раскладка: дорожка = тело, строка внутри = хук (по порядку появления)
 let y=AXH;const lanes=shown.map(g=>{const hooks=[];g.m.forEach(v=>{const h=v.hook==null?"none":v.hook;if(!hooks.includes(h))hooks.push(h)});
  const open=ms.all||ms.open.has(g.id);const L={g,y,open,rows:[],bands:[]};
  if(!open){L.h=HEAD}else{const root=g.m[0],rk=root.hook==null?"none":root.hook;
   const kindOf=h=>{if(h===rk)return "base";const m=g.m.filter(v=>(v.hook==null?"none":v.hook)===h);return m.some(v=>v.k===2)?"move":h==="none"?"base":"new"};
   let yy=y+HEAD;BANDS.forEach(([b,name,col])=>{const hs=hooks.filter(h=>kindOf(h)===b);if(!hs.length)return;
    const top=yy;hs.forEach(h=>{L.rows.push({h,y:yy+PAD+ROW/2});yy+=ROW});yy+=PAD*2;L.bands.push({name,col,y:top,h:yy-top,n:hs.length,base:b==="base"});yy+=GAP});
   L.h=yy-y}
  y+=L.h;L.hooks=hooks;return L});
 const H=y+AXH;
 // ось начинается не раньше окна сбора: ролики, запущенные до него, стоят у левого края
 const d0=Math.max(W0-3,Math.min(...shown.map(g=>g.first))-3),d1=S0+4;
 const labs=el("div",{class:"labs"},el("div",{class:"axh"}),...lanes.map(L=>{const g=L.g;
  const b=el("div",{class:"lab"+(L.open?" open":""),style:`height:${L.h}px`,title:L.open?"Свернуть":"Раскрыть: хуки по блокам"},
   el("div",{class:"lab-h"},el("span",{class:"car",text:L.open?"▾":"▸"}),img(g.frame),
    el("div",{},el("b",{text:g.label})," ",el("span",{class:"dot",style:`background:${STAT[g.status][1]}`,title:STAT[g.status][0]}),
     el("div",{class:"muted",text:`${g.n} ${pl(g.n,"ролик","ролика","роликов")} · ${g.other} ${pl(g.other,"хук","хука","хуков")}`}),el("div",{class:"muted",text:"охват "+fr(g.reach)}))),
   ...L.bands.map(B=>el("div",{class:"band-l",style:`top:${B.y-L.y}px;height:${B.h}px;border-color:${B.col}`},el("span",{text:B.name+(B.base?"":" · "+B.n)}))));
  b.onclick=()=>toggle(g.id);return b}));
 const scroll=el("div",{class:"scroll"});
 root.replaceChildren(bar,el("div",{class:"map"},labs,scroll),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Дорожка — "}),"одно тело. Свёрнутая показывает все его ролики одной строкой. Клик по телу слева или по самой дорожке раскрывает его: строка — один хук, строки собраны в цветные блоки. Повторный клик сворачивает."),
   el("li",{},el("b",{text:"Блоки — "}),"синий: с чего тело началось. Оранжевый: новые хуки, которых раньше не было нигде. Зелёный: хуки, которые уже стояли на другом теле и перенесены сюда."),
   el("li",{},el("b",{text:"Кружок — "}),"ролик на дате первого показа; размер — охват EU, цвет — тип. Тонкая линия вправо — сколько дней ролик в показе."),
   el("li",{},el("b",{text:"Ветка — "}),"новый хук на теле. Пунктир между дорожками — тот же хук перенесли на другое тело."),
   el("li",{},el("b",{text:"Серая зона — "}),`до ${dd(W0)}: график начинается с начала сбора. Ролики, запущенные раньше, стоят у левого края; точная дата — в подсказке.`),
   el("li",{},el("b",{text:"Управление — "}),"наведите на кружок: подсветятся все ролики с этим хуком. Клик по кружку — карточка ролика.")));
 const W=Math.max(600,scroll.clientWidth)*ms.zoom;const X=n=>12+(Math.max(n,d0)-d0)/(d1-d0)*(W-24);
 const svg=sv("svg",{width:W,height:H});scroll.append(svg);
 // фон: зона до окна, дорожки, месяцы
 if(d0<W0)svg.append(sv("rect",{x:0,y:AXH,width:X(W0),height:H-AXH*2},"fill:var(--pre)"));
 const toggle=id=>{ms.all=false;ms.open.has(id)?ms.open.delete(id):ms.open.add(id);drawMap()};
 lanes.forEach((L,i)=>{if(ms.focus===L.g.id&&!L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:L.h},"fill:var(--chip)"));else if(i%2&&!L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:L.h},"fill:var(--lane)"));
  if(L.open)svg.append(sv("rect",{x:0,y:L.y,width:W,height:HEAD},"fill:var(--chip);fill-opacity:.6"));
  L.bands.forEach(B=>svg.append(sv("rect",{x:0,y:B.y,width:W,height:B.h},`fill:${B.col};fill-opacity:.09`)));
  svg.append(sv("line",{x1:0,x2:W,y1:L.y+L.h,y2:L.y+L.h},"stroke:var(--axis)"))});
 const span=d1-d0,stepD=span/ms.zoom>150?0:span/ms.zoom>50?7:1; // 0 — только месяцы
 {let t=new Date(d0*864e5);let d=Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,1)/864e5;while(d<d1){svg.append(sv("line",{x1:X(d),x2:X(d),y1:0,y2:H},"stroke:var(--axis)"));
   if(X(S0)-X(d)>95||X(d)>X(S0))[16,H-8].forEach(yy=>{const tx=sv("text",{x:X(d)+4,y:yy});tx.textContent="1 "+MG[new Date(d*864e5).getUTCMonth()];svg.append(tx)});
   const n=new Date(d*864e5);d=Date.UTC(n.getUTCFullYear(),n.getUTCMonth()+1,1)/864e5}
  if(stepD)for(let d=Math.ceil(d0/7)*7+4;d<d1;d+=7){if(new Date(d*864e5).getUTCDate()<4)continue;svg.append(sv("line",{x1:X(d),x2:X(d),y1:AXH,y2:H-AXH},"stroke:var(--grid)"));
   const tx=sv("text",{x:X(d)+3,y:16},"opacity:.7");tx.textContent=new Date(d*864e5).getUTCDate();svg.append(tx)}
  svg.append(sv("line",{x1:X(S0),x2:X(S0),y1:0,y2:H},"stroke:var(--s1);stroke-dasharray:3 3"));const ts=sv("text",{x:X(S0)-4,y:16,"text-anchor":"end"},"fill:var(--s1)");ts.textContent="срез "+dd(S0);svg.append(ts)}
 // узлы
 const mxR=Math.max(1,...shown.flatMap(g=>g.m.map(v=>v.reach)));const rad=v=>3+13*Math.sqrt(v.reach/mxR);
 const pos=new Map();const firstOf=new Map(); // hook -> [{lane,v}]
 // клик по дорожке (не по кружку) раскрывает и сворачивает тело — как клик по телу слева
 const gHit=sv("g");lanes.forEach(L=>{const r=sv("rect",{x:0,y:L.y,width:W,height:L.h,class:"lanehit"});const t=sv("title");t.textContent=L.open?"Свернуть":"Раскрыть: хуки по блокам";r.append(t);
  r.onclick=()=>{if(!ms._moved)toggle(L.g.id)};gHit.append(r)});
 const gLinks=sv("g"),gLife=sv("g"),gNodes=sv("g");svg.append(gHit,gLife,gLinks,gNodes);gLife.style.pointerEvents=gLinks.style.pointerEvents="none";
 lanes.forEach(L=>{const root0=L.g.m[0];const mid=L.y+HEAD/2;
  // свёрнутое тело и шапка раскрытого: все ролики одной строкой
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
 // перенос хука между телами
 firstOf.forEach((arr,h)=>{if(arr.length<2)return;arr.sort((a,b)=>a.s-b.s||a.i-b.i);for(let i=1;i<arr.length;i++){const [x0,y0]=pos.get(arr[i-1].i),[x1,y1]=pos.get(arr[i].i);const mx=(x0+x1)/2;
   const p=sv("path",{d:`M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}`,fill:"none","data-h":h},"stroke:var(--s3);stroke-width:1.4;stroke-dasharray:5 4;opacity:.75");gLinks.append(p)}});
 const all=shown.flatMap(g=>g.m).sort((a,b)=>b.reach-a.reach);
 all.forEach(v=>{const [x,yy]=pos.get(v.i);
  gLife.append(sv("line",{x1:x,x2:X(v.e+1),y1:yy,y2:yy,"data-h":v.hook==null?"":v.hook},`stroke:${KCOL[v.k]};stroke-width:2;opacity:.28`));
  const c=sv("circle",{cx:x,cy:yy,r:rad(v),class:"node"+(ms.sel===v.i?" sel":""),"data-h":v.hook==null?"":v.hook},`fill:${KCOL[v.k]};fill-opacity:.9`);
  c.onmousemove=e=>{showTip(e,`${v.hook==null?"без хука":HL[v.hook]} + ${BL[v.body]} · ${KSHORT[v.k]}`,[["первый показ",dd(v.s)],["в показе",v.life+" дн"+(v.alive?", идёт":"")],["язык",v.lang||"?"],["объявлений",v.ads],["охват EU",fmt(v.reach)]]);
   if(v.hook!=null&&ms.hl!==v.hook){ms.hl=v.hook;gNodes.querySelectorAll(".node").forEach(n=>n.classList.toggle("dim",n.dataset.h!==String(v.hook)))}};
  c.onmouseleave=()=>{hideTip();ms.hl=null;gNodes.querySelectorAll(".dim").forEach(n=>n.classList.remove("dim"))};
  c.onclick=e=>{e.stopPropagation();ms.sel=v.i;gNodes.querySelectorAll(".sel").forEach(n=>n.classList.remove("sel"));c.classList.add("sel");detail(v)};
  gNodes.append(c)});
 // перетаскивание
 let drag=null;scroll.onmousedown=e=>{if(e.target.classList.contains("node"))return;ms._moved=false;drag=[e.clientX,scroll.scrollLeft];scroll.classList.add("drag")};
 scroll.onmousemove=e=>{if(drag){if(Math.abs(e.clientX-drag[0])>4)ms._moved=true;scroll.scrollLeft=drag[1]-(e.clientX-drag[0])}};
 scroll.onmouseup=scroll.onmouseleave=()=>{drag=null;scroll.classList.remove("drag")};
 scroll.scrollLeft=keepScroll!=null&&ms._z===ms.zoom?keepScroll:scroll.scrollWidth;ms._z=ms.zoom;
 if(ms._scrollTo){ms._scrollTo=false;const f=root.querySelectorAll(".lab")[lanes.findIndex(L=>L.g.id===ms.focus)];if(f)f.scrollIntoView({block:"center"})}}

// ================= Скейл
const ss={unit:"body",sort:"tempo",dir:-1,minlife:3};
function spark(g,d0){const W=200,H=24,X=n=>4+(Math.max(n,d0)-d0)/(S0+1-d0)*(W-8);const s=sv("svg",{width:W,height:H});
 if(d0<W0)s.append(sv("rect",{x:0,y:0,width:X(W0),height:H},"fill:var(--pre)"));
 s.append(sv("line",{x1:X(g.first),x2:X(g.end),y1:H/2,y2:H/2},`stroke:${g.alive?"var(--text-secondary)":"var(--axis)"};stroke-width:${g.alive?2:1.5}`));
 g.m.forEach(v=>s.append(sv("circle",{cx:X(v.s),cy:H/2,r:3.2},`fill:${KCOL[v.k]};stroke:var(--surface-1);stroke-width:.8`)));return s}
function drawScale(){const root=$("p-scale");const vs=filtered();const isB=ss.unit==="body";
 let G=mk(vs,ss.unit).filter(g=>g.life>=ss.minlife);
 const S={label:g=>-(+g.label.slice(1)),tempo:g=>g.tempo,reach:g=>g.reach,ads:g=>g.ads,us:g=>g.us,langs:g=>g.langs,other:g=>g.other,n:g=>g.n,life:g=>g.life,last:g=>g.last,status:g=>-g.status};
 G.sort((a,b)=>(S[ss.sort](a)-S[ss.sort](b))*ss.dir||b.reach-a.reach);
 const now=G.filter(g=>g.status===0),hold=G.filter(g=>g.status===1),sum=a=>a.reduce((x,g)=>x+g.reach,0),tot=sum(G)||1;
 const top5=G.slice().sort((a,b)=>b.reach-a.reach).slice(0,5);
 const segBtn=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);drawScale()};return b}));
 const bar=el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin-bottom:12px"},
  el("span",{class:"muted"},"Что смотрим ",segBtn([["body","Тела"],["hook","Хуки"]],()=>ss.unit,v=>ss.unit=v)),
  el("span",{class:"muted"},"В показе не меньше ",segBtn([[1,"1 дн"],[3,"3 дн"],[7,"7 дн"],[14,"14 дн"]],()=>ss.minlife,v=>ss.minlife=v)),
  el("span",{class:"muted",text:`${G.length} ${isB?pl(G.length,"тело","тела","тел"):pl(G.length,"хук","хука","хуков")}`}));
 const kp=(v,l)=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l}));
 const kpis=el("div",{class:"kpis"},kp(String(now.length),`льют сейчас: в показе и новый ролик за ${RECENT} дн`),kp(String(hold.length),"держат: в показе, новых роликов нет"),
  kp(Math.round(sum(top5)/tot*100)+"%",`охвата дают 5 крупнейших ${isB?"тел":"хуков"}`),kp(Math.round(sum(now)/tot*100)+"%","охвата — у тех, что льют сейчас"));
 const d0=W0;const mxT=Math.max(1,...G.map(g=>g.tempo));
 const cols=[["","кадр"],["label",isB?"тело":"хук"],["tempo","темп: охват EU в день","n"],["reach","охват EU","n"],["ads","объявл.","n"],...(D.us_col?[["us","в США, объявл.","n"]]:[]),["langs","языков","n"],["other",isB?"хуков":"тел","n"],["n","роликов","n"],["life","живёт, дн","n"],["last",`запуски (с ${dd(d0)})`],["status","статус"]];
 const hr=hdr(cols,ss,drawScale);
 const tb=el("tbody");G.slice(0,150).forEach(g=>{const tr=el("tr",{class:"go",title:isB?"Показать тело на карте":""},
   el("td",{},img(g.frame)),el("td",{},el("b",{text:g.label})),
   el("td",{},el("div",{class:"tb"},el("i",{style:`width:${Math.max(2,g.tempo/mxT*120)}px`}),el("span",{text:fr(g.tempo)}))),
   el("td",{class:"n",text:fr(g.reach)}),el("td",{class:"n",text:`${g.ads}`+(g.active?` (${g.active})`:"")}),D.us_col&&el("td",{class:"n",text:g.us?`${g.us} · ${Math.round(g.us/g.ads*100)}%`:"—"}),el("td",{class:"n",text:g.langs}),el("td",{class:"n",text:g.other}),el("td",{class:"n",text:g.n}),
   el("td",{class:"n",text:g.life+(g.alive?"+":"")}),el("td",{},spark(g,d0)),el("td",{},badge(g.status)));
  tr.onclick=()=>{if(isB){ms.focus=g.id;ms.open.add(g.id);ms._scrollTo=true;go("map")}else{const b=g.m.slice().sort((a,b)=>b.reach-a.reach)[0];ms.focus=b.body;ms.open.add(b.body);ms._scrollTo=true;ms.sel=b.i;go("map");detail(b)}};tb.append(tr)});
 root.replaceChildren(bar,kpis,el("div",{class:"card",style:"padding:0 0 4px;overflow:visible"},el("table",{},el("thead",{},hr),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Темп — "}),`охват EU всех роликов ${isB?"тела":"хука"}, делённый на дни от первого показа до последнего дня показа. Сравнивает старые и свежие на равных. Средний за жизнь, а не текущий: охват в Ad Library — только итог на дату среза.`),
   el("li",{},el("b",{text:"Признаки ставки — "}),"много объявлений на одном материале, перевод на языки, новые хуки, долгая жизнь. Так рекламодатель сам показывает, во что верит."),
   el("li",{},el("b",{text:"Объявл. — "}),"всего, в скобках активные. «+» у жизни — ещё в показе."),
   D.us_col&&el("li",{},el("b",{text:"В США — "}),"сколько объявлений шло в США и их доля от всех. Охвата по США Meta не отдаёт: это число объявлений, а не объём. Кампании, идущие только в США, в библиотеке не видны."),
   el("li",{},el("b",{text:"Запуски — "}),"точка — новый ролик (цвет — тип), линия — период показа. Серая зона — до окна сбора."),
   el("li",{},el("b",{text:"Сортировка — "}),"клик по заголовку столбца; повторный клик меняет направление (↓ по убыванию, ↑ по возрастанию)."),
   el("li",{},el("b",{text:"Клик по строке — "}),isB?"тело на карте.":"лучший ролик хука на карте."),
   el("li",{},el("b",{text:"Ограничение — "}),`охват только по ЕС; ролики, остановленные до ${dd(W0)}, в выборку не попали.`)))}

// ================= Что растёт (макет: набор охвата по дням смоделирован)
const gr={days:30,sort:"d7",dir:-1,act:false};
const rnd=(i,k)=>{const x=Math.sin(i*12.9898+k*78.233)*43758.5453;return x-Math.floor(x)};
// Реальны дата запуска, дата остановки и итоговый охват. Форма кривой — предположение: быстрый набор и выход на плато.
function curve(v){const n=v.e-v.s+1,tau=3+rnd(v.i,1)*12,lag=Math.floor(rnd(v.i,2)*3),f=t=>t<=lag?0:1-Math.exp(-(t-lag)/tau),fn=f(n)||1,a=[];
 for(let t=0;t<=S0-v.s;t++)a.push(v.reach*Math.min(1,f(Math.min(t+1,n))/fn));return a}
function growChart(vs){const top=vs.slice().sort((a,b)=>b.reach-a.reach).slice(0,12);if(!top.length)return el("p",{class:"muted",text:"Нет роликов за период."});
 const W=Math.max(720,Math.min(1280,(document.documentElement.clientWidth||1200)-64)),H=300,L=52,R=70,T=10,B=26,mx=Math.max(1,...top.map(v=>v.reach)),X=t=>L+t/gr.days*(W-L-R),Y=r=>T+(H-T-B)*(1-r/mx);
 const svg=sv("svg",{width:W,height:H,style:"display:block;max-width:100%"});
 [0,.25,.5,.75,1].forEach(t=>{const y=Y(mx*t);svg.append(sv("line",{x1:L,x2:W-R,y1:y,y2:y,stroke:"var(--grid)"}));const tx=sv("text",{x:L-6,y:y+4,"text-anchor":"end","font-size":11});tx.textContent=fr(mx*t);svg.append(tx)});
 for(let t=0;t<=gr.days;t+=gr.days>14?5:1){const tx=sv("text",{x:X(t),y:H-8,"text-anchor":"middle","font-size":11});tx.textContent=t?t+" дн":"запуск";svg.append(tx)}
 top.forEach(v=>{const c=v.c,pts=c.map((r,t)=>`${X(t).toFixed(1)},${Y(r).toFixed(1)}`).join(" ");
  const pl_=sv("polyline",{points:`${X(0)},${Y(0)} `+pts,fill:"none",stroke:KCOL[v.k],"stroke-width":v.alive?2.2:1.4,"stroke-dasharray":v.alive?"":"4 3","stroke-linejoin":"round",opacity:.9});
  const hit=sv("polyline",{points:pts,fill:"none",stroke:"transparent","stroke-width":10,style:"cursor:pointer"});
  hit.onmousemove=e=>showTip(e,`${BL[v.body]}${v.hook!=null?" · "+HL[v.hook]:""} · ${v.kind}`,[["запуск",dd(v.s)],["охват",fmt(v.reach)],["за последние 7 дн (модель)",fmt(v.d7)],["статус",v.alive?"в показе":"остановлен"]]);
  hit.onmouseleave=hideTip;hit.onclick=()=>toMap(v);
  const tx=sv("text",{x:X(c.length-1)+5,y:Y(v.reach)+4,"font-size":11});tx.textContent=BL[v.body];svg.append(pl_,hit,tx)});
 return svg}
function toMap(v){ms.focus=v.body;ms.open.add(v.body);ms._scrollTo=true;ms.sel=v.i;go("map");detail(v)}
function drawGrow(){const root=$("p-grow");
 const vs=V.filter(v=>S0-v.s<gr.days&&(!gr.act||v.alive)&&(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v));
 vs.forEach(v=>{v.c=curve(v);const n=v.c.length;v.d7=v.reach-(n>7?v.c[n-8]:0);v.tempo=v.reach/Math.max(1,v.life)});
 const seg=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([x,t])=>{const b=el("button",{"aria-pressed":String(get()===x),text:t});b.onclick=()=>{set(x);drawGrow()};return b}));
 const bar=el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin-bottom:12px"},
  el("span",{class:"muted"},"Запущены за ",seg([[7,"7 дн"],[14,"14 дн"],[30,"30 дн"]],()=>gr.days,x=>gr.days=x)),
  el("span",{class:"muted"},seg([[false,"все"],[true,"только в показе"]],()=>gr.act,x=>gr.act=x)),
  el("span",{class:"muted",text:`${vs.length} ${pl(vs.length,"ролик","ролика","роликов")}`}));
 const kp=(v,l)=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l}));
 const n10=vs.filter(v=>v.reach>=1e4).length,live=vs.filter(v=>v.alive).length;
 const kpis=el("div",{class:"kpis"},kp(String(vs.length),`новых роликов за ${gr.days} дн`),kp(`${n10} · ${vs.length?Math.round(n10/vs.length*100):0}%`,"дошли до 10 тыс охвата"),
  kp(String(live),"ещё в показе"),kp(fr(vs.reduce((a,v)=>a+v.d7,0)),"прирост охвата за 7 дней — модель"));
 const S={label:v=>-(+BL[v.body].slice(1)),kind:v=>-v.k,lang:v=>v.lang||"",s:v=>v.s,reach:v=>v.reach,tempo:v=>v.tempo,d7:v=>v.d7,status:v=>+v.alive};
 const rows=vs.slice().sort((a,b)=>gr.sort==="lang"?String(S.lang(a)).localeCompare(S.lang(b))*-gr.dir:(S[gr.sort](a)-S[gr.sort](b))*gr.dir||b.reach-a.reach);
 const cols=[["","начало · конец хука · тело"],["label","тело · хук"],["kind","тип креатива"],["lang","язык"],["s","запуск"],["reach","охват","n"],["tempo","в день","n"],["d7","за 7 дн — модель"],["","набор по дням — модель"],["status","статус"]];
 const mxD=Math.max(1,...vs.map(v=>v.d7));
 const mini=v=>{const W=120,H=24,c=v.c,inc=c.map((r,t)=>r-(t?c[t-1]:0)),m=Math.max(1,...inc),s=sv("svg",{width:W,height:H}),bw=W/Math.max(gr.days,c.length);
  inc.forEach((x,t)=>s.append(sv("rect",{x:t*bw,y:H-Math.max(1,x/m*H),width:Math.max(1,bw-1),height:Math.max(1,x/m*H),fill:KCOL[v.k],opacity:.8})));return s};
 const tb=el("tbody");rows.slice(0,100).forEach(v=>{const tr=el("tr",{class:"go",title:"Показать ролик на карте"},
   el("td",{style:"white-space:nowrap"},img(v.th[0])," ",img(v.th[2])," ",img(v.th_body)),el("td",{},el("b",{text:BL[v.body]}),v.hook!=null?" · "+HL[v.hook]:""),
   el("td",{style:"white-space:nowrap"},el("span",{class:"dot",style:`background:${KCOL[v.k]}`})," "+KSHORT[v.k]),el("td",{text:v.lang||"?"}),el("td",{style:"white-space:nowrap",text:dd(v.s)}),
   el("td",{class:"n",text:fmt(v.reach)}),el("td",{class:"n",text:fmt(v.tempo)}),
   el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,v.d7/mxD*90)}px;background:${KCOL[v.k]}`}),el("span",{text:fr(v.d7)}))),
   el("td",{},mini(v)),el("td",{},el("span",{class:"badge"},el("span",{class:"dot",style:`background:${v.alive?"var(--good)":"var(--other)"};margin:0`}),v.alive?"в показе":"остановлен")));
  tr.onclick=()=>toMap(v);tb.append(tr)});
 // новое по дням — реальные данные
 const days=[];for(let d=S0;d>S0-7;d--){const m=V.filter(v=>v.s===d&&(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&usOk(v));if(m.length)days.push([d,m])}
 const dayBlock=el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},el("b",{text:"Новое по дням — последние 7 дней"}),
  el("p",{class:"muted",style:"margin:2px 0 6px;font-size:12px",text:"Реальные данные: ролики по дате первого показа. Клик по кадру — ролик на карте."}),
  ...days.map(([d,m])=>el("div",{class:"dayrow"},el("b",{text:dd(d)}),el("span",{style:"width:230px;flex:none"},`${m.length} ${pl(m.length,"ролик","ролика","роликов")}: `+KINDS.map((k,i)=>[m.filter(v=>v.k===i).length,KSHORT[i]]).filter(x=>x[0]).map(x=>x[1]+" "+x[0]).join(", ")),
   el("span",{class:"th"},...m.slice().sort((a,b)=>a.k-b.k||b.reach-a.reach).slice(0,14).map(v=>{const i=img(v.th[0]);i.title=`${BL[v.body]} · ${v.kind} · охват ${fmt(v.reach)}`;i.style.borderBottom=`3px solid ${KCOL[v.k]}`;i.onclick=()=>toMap(v);return i})))),
  days.length?null:el("p",{class:"muted",text:"За последние 7 дней новых роликов нет."}));
 root.replaceChildren(
  el("div",{class:"model"},el("b",{text:"Это макет. "}),"Настоящие здесь — дата запуска, итоговый охват, статус и блок «Новое по дням». Смоделировано — как охват набирался по дням и прирост за 7 дней: Meta отдаёт только итог на дату сбора. Ежедневный сбор идёт с 7 декабря; когда накопится неделя, кривые и прирост станут настоящими, вид останется таким же."),
  bar,kpis,dayBlock,
  el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},el("b",{text:"Как набирают охват 12 самых крупных новых роликов"}),
   el("p",{class:"muted",style:"margin:2px 0 8px;font-size:12px",text:"По горизонтали — дни от запуска, по вертикали — накопленный охват. Цвет — тип креатива, подпись — тело. Сплошная линия — в показе, пунктир — остановлен. Форма кривой — модель."}),growChart(vs)),
  el("div",{class:"card",style:"padding:0 0 4px;overflow:visible"},el("table",{},el("thead",{},hdr(cols,gr,drawGrow)),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"За 7 дн — "}),"сколько охвата ролик добавил за последнюю неделю. По нему видно, что растёт сейчас, а не набрало когда-то. Пока модель."),
   el("li",{},el("b",{text:"В день — "}),"итоговый охват, делённый на дни показа. Реальное число."),
   el("li",{},el("b",{text:"Чего пока нет — "}),"«новое для страны»: ролик уже шёл в других странах и впервые появился в этой. Для этого нужна история по странам, она тоже копится с 7 декабря."),
   el("li",{},el("b",{text:"Сортировка — "}),"клик по заголовку столбца; повторный клик меняет направление.")))}

// ================= Аудитория (в разделе «География и аудитория»)
const LOC={DE:"de",AT:"de",FR:"fr",PL:"pl",ES:"es",IT:"it",NL:"nl",PT:"pt",SE:"sv",DK:"da",FI:"fi",CZ:"cs",RO:"ro",HU:"hu",GR:"el",BG:"bg"};
function locShare(cc){const l=LOC[cc];if(!l)return null;let a=0,b=0;V.forEach(v=>{const r=(v.rc||{})[cc]||0;a+=r;if(v.lang===l)b+=r});return a?b/a:null}
const as={sort:"reach",dir:-1};
function audBlock(){const A=D.aud;if(!A)return null;
 const tot=A.ages.reduce((a,g)=>a+A.demo[g][0]+A.demo[g][1],0)||1,male=A.ages.reduce((a,g)=>a+A.demo[g][0],0)/tot,young=A.ages.slice(0,2).reduce((a,g)=>a+A.demo[g][0]+A.demo[g][1],0)/tot;
 const mx=Math.max(1,...A.ages.flatMap(g=>A.demo[g])),p=x=>Math.round(x*100)+"%";
 const pyr=el("div",{class:"pyr"},el("div",{class:"l muted",text:"мужчины"}),el("div",{class:"a"}),el("div",{class:"r muted",text:"женщины"}),
  ...A.ages.flatMap(g=>[el("div",{class:"l"},p(A.demo[g][0]/tot),el("i",{style:`width:${A.demo[g][0]/mx*100}%;max-width:calc(100% - 40px);background:var(--s1)`})),el("div",{class:"a",text:g}),
   el("div",{class:"r"},el("i",{style:`width:${A.demo[g][1]/mx*100}%;max-width:calc(100% - 40px);background:var(--s5)`}),p(A.demo[g][1]/tot))]));
 const cs=Object.entries(V.reduce((a,v)=>{for(const[c,r]of Object.entries(v.rc||{}))a[c]=(a[c]||0)+r;return a},{})).sort((a,b)=>b[1]-a[1]),ct=cs.reduce((a,x)=>a+x[1],0)||1;
 const nm=cc=>((C&&C.rows.find(r=>r.cc===cc))||{name:cc}).name;
 const G=mk(V.filter(v=>v.au),"body").sort((a,b)=>b.reach-a.reach).slice(0,20);
 G.forEach(g=>{const m=g.m.reduce((a,v)=>a+v.au[0],0),f=g.m.reduce((a,v)=>a+v.au[1],0),y=g.m.reduce((a,v)=>a+v.au[2],0),o=g.m.reduce((a,v)=>a+v.au[3],0);g.fs=f/Math.max(1,m+f);g.os=o/Math.max(1,y+o)});
 const fs0=1-male,os0=1-young,S={label:g=>-(+g.label.slice(1)),reach:g=>g.reach,fs:g=>g.fs,os:g=>g.os};
 G.sort((a,b)=>(S[as.sort](a)-S[as.sort](b))*as.dir);
 const cell=(x,x0,col)=>{const d=Math.round((x-x0)*100);return el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,x*160)}px;background:${col}`}),el("span",{},p(x),Math.abs(d)>=3?el("span",{class:"dlt",style:`color:${d>0?"var(--good)":"var(--text-secondary)"}`,text:(d>0?"+":"−")+Math.abs(d)+" п.п."}):null)))};
 const tb=el("tbody");G.forEach(g=>{const tr=el("tr",{class:"go",title:"Показать тело на карте"},el("td",{},img(g.frame)),el("td",{},el("b",{text:g.label})),el("td",{class:"n",text:fr(g.reach)}),cell(g.fs,fs0,"var(--s5)"),cell(g.os,os0,"var(--s3)"));
  tr.onclick=()=>{ms.focus=g.id;ms.open.add(g.id);ms._scrollTo=true;go("map")};tb.append(tr)});
 return el("div",{},
  el("div",{class:"kpis"},...[[p(male),"охвата — мужчины"],[p(young),"охвата — возраст 18–34"],[p(A.demo["25-34"][0]/tot),"ядро: мужчины 25–34"],[p(cs.slice(0,5).reduce((a,x)=>a+x[1],0)/ct),"охвата дают 5 стран: "+cs.slice(0,5).map(x=>nm(x[0])).join(", ")]].map(([v,l])=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l})))),
  el("div",{class:"two"},
   el("div",{class:"card",style:"padding:12px 14px;margin:0"},el("b",{text:"Пол и возраст"}),el("p",{class:"muted",style:"margin:2px 0 10px;font-size:12px",text:"Доля от всего охвата в ЕС и Великобритании."}),pyr),
   el("div",{class:"card",style:"padding:12px 0 4px;margin:0;overflow:visible"},el("b",{style:"padding:0 14px",text:"Какая аудитория у тел"}),
    el("p",{class:"muted",style:"margin:2px 14px 6px;font-size:12px",text:`20 самых охватных тел. Рядом с долей — отклонение от среднего по игре (женщины ${p(fs0)}, 35+ ${p(os0)}), если оно от 3 п.п.`}),
    el("table",{},el("thead",{},hdr([["","кадр"],["label","тело"],["reach","охват","n"],["fs","доля женщин"],["os","доля 35+"]],as,drawGeo)),tb))))}

// ================= Страны
const gs={grp:new Set(),sort:"reach",dir:-1,m:"l",share:false,pf:null};
const GCOL=["#257de0","#f47230","#00b894","#f2a600","#ee7fac","#8e5bd8","#12a5c4","#c0392b","#7a9a01","#8d6e63"];
function geoChart(rows,me){const PN={ios:"iOS",android:"Android"},pf=gs.pf||me,key=gs.m+"_"+pf,nW=C.weeks.length;
 const sum=r=>r[key].reduce((a,b)=>a+b,0);
 const byG=!gs.grp.size;
 const top=byG?[]:[...rows].sort((a,b)=>sum(b)-sum(a)).filter(r=>sum(r)>0),head=top.slice(0,10),rest=top.slice(10);
 const ser=byG?C.groups.map((g,i)=>({name:g,col:GCOL[i],v:C.gser[g][key]})):head.map((r,i)=>({name:r.name,col:GCOL[i],v:r[key]}));
 if(rest.length)ser.push({name:`остальные (${rest.length})`,col:"var(--other)",v:C.weeks.map((_,k)=>rest.reduce((a,r)=>a+r[key][k],0))});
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
  hit.onmousemove=e=>showTip(e,`неделя с ${dd(w)}`,[[`всего ${PN[pf]}, без повторов`,fmt(C.total[key][k])],...ser.map(x2=>[x2.name,fmt(x2.v[k])+(colSum[k]?` · ${Math.round(x2.v[k]/colSum[k]*100)}%`:"")]).filter((_,i)=>ser[i].v[k]>0)]);
  hit.onmouseleave=hideTip;svg.append(g,hit);
  if(k%Math.ceil(nW/10)===0){const tx=sv("text",{x:L+k*pw+pw/2,y:H-7,"text-anchor":"middle","font-size":11,fill:"var(--text-secondary,#888)"});tx.textContent=dd(w);svg.append(tx)}});
 const seg=(opts,cur,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(v===cur),text:t});b.onclick=()=>{set(v);drawGeo()};return b}));
 return el("div",{class:"card",style:"padding:12px 14px;margin:0 0 12px"},
  el("div",{style:"display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:8px"},
   el("b",{text:(gs.m==="l"?"Новые объявления по неделям":"Объявления в показе по неделям")+(byG?" и группам стран":" и странам")}),
   seg([["l","запуски"],["a","в показе"]],gs.m,v=>gs.m=v),seg([[false,"число"],[true,"доля"]],gs.share,v=>gs.share=v),seg([["ios","iOS"],["android","Android"]],pf,v=>gs.pf=v)),
  svg,
  el("div",{style:"display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:12px"},...ser.map(x=>el("span",{},el("i",{style:`display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;background:${x.col}`}),x.name+" · "+fmt(x.v.reduce((a,b)=>a+b,0))))),
  el("p",{class:"muted",style:"margin:8px 0 0;font-size:12px"},(byG?"Столбец — неделя, цвет — группа стран. Нажмите на карточку группы сверху, чтобы разложить её по странам. ":"Столбец — неделя, цвет — страна (10 самых крупных в выбранных группах, остальные серым). ")+"Одно объявление идёт сразу в нескольких странах и считается в каждой, поэтому высота столбца больше числа объявлений; число без повторов — в подсказке. Данные — только объявления, которые показывались в ЕС или Великобритании."))}
function drawGeo(){const root=$("p-geo");const me=C.platform,ot=me==="ios"?"android":"ios",PN={ios:"iOS",android:"Android"};
 const rows=C.rows.filter(r=>!gs.grp.size||gs.grp.has(r.group));
 const tot=k=>C.rows.reduce((a,r)=>a+(r[k]||0),0);const reachAll=tot("reach_"+me)||1;
 // сводка по группам
 const G=C.groups.map(g=>{const m=C.rows.filter(r=>r.group===g);return {g,n:m.length,ads:C.group_ads[g]||{},reach:m.reduce((a,r)=>a+(r["reach_"+me]||0),0),has:m.some(r=>r.eu)}});
 const cards=el("div",{class:"kpis"},...G.map(x=>{const b=el("button",{class:"kpi",style:"text-align:left;cursor:pointer;font:inherit;color:inherit"+(gs.grp.has(x.g)?";border-color:var(--s1);background:var(--chip)":"")},
   el("div",{class:"l",text:x.g+" · "+x.n+" "+pl(x.n,"страна","страны","стран")}),el("div",{class:"v",text:fmt(x.ads[me]||0)}),
   el("div",{class:"l",text:`объявлений ${PN[me]} · ${PN[ot]}: ${fmt(x.ads[ot]||0)}`}),
   el("div",{class:"l",text:x.has?`охват ${PN[me]}: ${fr(x.reach)} (${Math.round(x.reach/reachAll*100)}%)`:"охват Meta не публикует"}));
  b.onclick=()=>{gs.grp.has(x.g)?gs.grp.delete(x.g):gs.grp.add(x.g);drawGeo()};return b}));
 const S={reach:r=>r["reach_"+me]||0,ads:r=>r["ads_"+me]||0,act:r=>r["act_"+me]||0,oads:r=>r["ads_"+ot]||0,oreach:r=>r["reach_"+ot]||0,share:r=>(r["ads_"+me]||0)/Math.max(1,(r["ads_"+me]||0)+(r["ads_"+ot]||0)),name:r=>r.name,loc:r=>r.loc==null?-1:r.loc};
 rows.forEach(r=>r.loc=locShare(r.cc));
 rows.sort((a,b)=>gs.sort==="name"?a.name.localeCompare(b.name,"ru")*-gs.dir:(S[gs.sort](a)-S[gs.sort](b))*gs.dir||(b["ads_"+me]||0)-(a["ads_"+me]||0));
 const mxR=Math.max(1,...rows.map(S.reach)),mxA=Math.max(1,...rows.map(r=>Math.max(S.ads(r),S.oads(r))));
 const cols=[["name","страна"],["","группа"],["ads",`объявлений ${PN[me]}`,"n"],["act","активных","n"],["reach",`охват ${PN[me]}`],["loc","на языке страны","n"],["oads",`объявлений ${PN[ot]}`,"n"],["oreach",`охват ${PN[ot]}`,"n"],["share",`доля ${PN[me]} в объявлениях`]];
 const hr=hdr(cols,gs,drawGeo);
 const tb=el("tbody");rows.forEach(r=>{const a=S.ads(r),o=S.oads(r),sh=a+o?a/(a+o):0;
  tb.append(el("tr",{},el("td",{},el("b",{text:r.name})," ",el("span",{class:"muted",text:r.cc})),el("td",{class:"muted",text:r.group}),
   el("td",{},el("div",{class:"tb",style:"min-width:150px"},el("i",{style:`width:${Math.max(1,a/mxA*90)}px;background:var(--s1)`}),el("span",{text:fmt(a)+(r.cut?"+":"")}))),
   el("td",{class:"n",text:fmt(S.act(r))}),
   el("td",{},r.eu?el("div",{class:"tb"},el("i",{style:`width:${Math.max(1,S.reach(r)/mxR*120)}px;background:var(--s3)`}),el("span",{text:fr(S.reach(r))})):el("span",{class:"muted",text:"нет данных"})),
   el("td",{class:"n",text:r.loc==null?"":Math.round(r.loc*100)+"%"}),
   el("td",{class:"n",text:fmt(o)+(r.cut?"+":"")}),el("td",{class:"n",text:r.eu?fr(S.oreach(r)):"—"}),
   el("td",{},a+o?el("div",{class:"tb",style:"min-width:120px"},el("span",{style:"display:flex;width:80px;height:10px;border-radius:3px;overflow:hidden;background:var(--s2)"},el("i",{style:`width:${sh*100}%;background:var(--s1);border-radius:0;display:block;height:10px`})),el("span",{text:Math.round(sh*100)+"%"})):"—")))});
 root.replaceChildren(
  el("p",{class:"muted",style:"margin:0 0 10px;max-width:1000px"},`Где идёт реклама: объявления с показами с ${dd(W0)}. Эта страница — про ${PN[me]}, ${PN[ot]} дан для сравнения. Нажмите на группу, чтобы оставить только её страны.`),
  audBlock(),cards,geoChart(rows,me),el("div",{class:"card",style:"padding:0 0 4px"},el("table",{},el("thead",{},hr),tb)),
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Объявлений — "}),"сколько объявлений приложения показывалось в стране. Одно объявление обычно идёт сразу во многих странах, поэтому суммы по странам больше общего числа. «+» — API оборвал ответ, реальное число больше."),
   el("li",{},el("b",{text:"Охват — "}),"сумма охвата объявлений в этой стране. Meta публикует его только для стран ЕС и Великобритании; для США, Азии и Латинской Америки известно только число объявлений."),
   el("li",{},el("b",{text:"На языке страны — "}),"доля охвата в стране от роликов на её языке (язык ролика — по озвучке и тексту в кадре). Остальное — в основном английские ролики."),
   el("li",{},el("b",{text:"Группа, число сверху — "}),"разных объявлений в группе, без повторов между странами."),
   el("li",{},el("b",{text:`Доля ${PN[me]} — `}),"синяя часть полосы; оранжевая — "+PN[ot]+". Показывает, на какую платформу в стране делают ставку."),
   el("li",{},el("b",{text:"Ограничение — "}),"в данные попадают объявления, которые показывались в ЕС или Великобритании. Реклама только для США или Азии видна лишь частично и только пока активна."),
   C.note?el("li",{},el("b",{text:"Источник — "}),C.note):null))}

// ---- вкладки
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
// выбор стран для охвата: вся ЕС, группы, отдельные страны
const HASRC=V.some(v=>v.rc);
{const cs=Object.entries(V.reduce((a,v)=>{for(const[c,r]of Object.entries(v.rc||{}))a[c]=(a[c]||0)+r;return a},{})).sort((a,b)=>b[1]-a[1]);
 const nm=cc=>((C&&C.rows.find(r=>r.cc===cc))||{name:cc}).name;
 const og=(lab,items)=>el("optgroup",{label:lab},...items.map(([v,t])=>el("option",{value:v,text:t})));
 $("f-geo").append(el("option",{value:"",text:"вся ЕС и Великобритания"}),og("Группы стран",[["t1","Тир-1 Европа: "+[...T1].join(" ")],["t2","Тир-2 Европа: "+[...T2].join(" ")],["rest","Остальная Европа: все прочие страны ЕС"]]),
  og("Тир-1 Европа",cs.filter(([c])=>tier(c)==="t1").map(([c])=>[c,nm(c)])),og("Тир-2 Европа",cs.filter(([c])=>tier(c)==="t2").map(([c])=>[c,nm(c)])),
  og("Остальная Европа",cs.filter(([c])=>tier(c)==="rest").map(([c])=>[c,nm(c)])));
 // строка обновления данных: что изменилось с предыдущего сбора
 const U=D.upd;if(U){const nv=V.filter(v=>v.s>dn(U.prev)).length,it=(a,b)=>el("span",{},a,el("b",{text:b}));
  $("upd").append(it("Данные обновлены ",dd(dn(U.last))),it("предыдущий сбор ",U.prev?dd(dn(U.prev)):"—"),it("новых объявлений в базе ","+"+fmt(U.added)),
   it(`из них запущено после ${dd(dn(U.prev))}: `,fmt(U.launched)+` (роликов: ${nv})`),it("остановлено с прошлого сбора ",fmt(U.stopped)),it("сейчас в показе ",fmt(U.active)));
  $("upd").title="Новые в базе — объявления, которые впервые попали в сбор. Их может быть больше, чем запущенных: при расширении окна сбора добавляются старые объявления.";$("upd").hidden=false}
 $("f-geo").onchange=e=>{st.geo=e.target.value;applyGeo();draw()}}
// ---- проекты: переключатель в шапке и вкладка сравнения (общий список — boards.js, его дописывает каждая сборка дашборда)
const BOARDS=(window.BOARDS||[]).slice().sort((a,b)=>a.name.localeCompare(b.name)||a.platform.localeCompare(b.platform));
const HERE=decodeURIComponent(location.pathname.split("/").pop()),PF={ios:"iOS",android:"Android"};
if(BOARDS.length>1&&BOARDS.some(b=>b.file===HERE)){const s=$("proj");BOARDS.forEach(b=>s.append(el("option",{value:b.file,text:`${b.name} · ${PF[b.platform]||b.platform}`})));
 s.value=HERE;s.onchange=()=>{location.href=s.value+"#"+st.tab};s.hidden=false;$("ttl").hidden=true;$("tab-cmp").hidden=false}
// главная /intel/ на сервере открывает последний просмотренный дашборд
if(BOARDS.some(b=>b.file===HERE))try{localStorage.setItem("intel_board",HERE)}catch(e){}
// строки роликов проекта из boards.js (см. compact() в board_report.py)
BOARDS.forEach(b=>{b.S=dn(b.snap);b.W=dn(b.window);b.V=(b.v||[]).map(r=>({s:r[0],e:r[1],alive:!!r[2],k:r[3],lang:r[4],reach:r[5],ads:r[6],us:r[7],geo:r[8],st:r[9],body:r[10]}))});
const CMPOK=BOARDS.length>0&&BOARDS.every(b=>b.v);
const cs={per:30,lang:new Set(),kind:new Set(),reach:0,us:"",act:false,sort:"new",dir:-1,sel:new Set(BOARDS.some(b=>b.file===HERE)?[HERE]:[]),metric:"new",weeks:0,shared:true};
const CMET=[["new","новые ролики"],["fresh","новое содержание"],["ads","запуски объявлений"],["live","ролики в показе"],["reach","охват EU новых"]];
const wk=n=>n-((n+3)%7); // понедельник недели (1970-01-01 — четверг)
const cmpUsOk=(b,v)=>!cs.us||!b.geo_known||(cs.us==="in"?v.us>0:cs.us==="out"?v.geo==="eu":v.geo==="us");
const cmpVs=b=>b.V.filter(v=>(!cs.lang.size||cs.lang.has(v.lang))&&(!cs.kind.size||cs.kind.has(v.k))&&cmpUsOk(b,v)&&(cs.us==="only"||v.reach>=cs.reach)&&(!cs.act||v.alive));
// показатели проекта за период [a, z] (номера дней, включительно)
function cmpStat(b,vs,a,z){const nw=vs.filter(v=>v.s>=a&&v.s<=z),kc=KINDS.map((_,i)=>nw.filter(v=>v.k===i).length);
 const launches=vs.reduce((x,v)=>x+v.st.filter(d=>d>=a&&d<=z).length,0),days=z-a+1;
 const life=vs.map(v=>v.e-v.s+1).sort((x,y)=>x-y),ads=vs.reduce((x,v)=>x+v.ads,0);
 return {new:nw.length,kc,fresh:kc[0]+kc[1]+kc[2],launches,days,adsw:launches/days*7,reachNew:nw.reduce((x,v)=>x+v.reach,0),
  liveNew:nw.filter(v=>v.alive).length,live:vs.filter(v=>v.alive).length,vids:vs.length,bodies:new Set(vs.map(v=>v.body)).size,ads,
  life:life.length?life[life.length>>1]:0,reach:vs.reduce((x,v)=>x+v.reach,0),us:vs.reduce((x,v)=>x+v.us,0)}}
function drawCmp(){const root=$("p-cmp");const pc=(a,b)=>b?Math.round(a/b*100)+"%":"—";
 if(!CMPOK){root.replaceChildren(el("p",{class:"muted",text:"Пересоберите дашборды (шаг board): в boards.js нет данных роликов для сравнения."}));return}
 const rd=()=>drawCmp();
 const chipSet=(items,set)=>el("div",{class:"chips"},...items.map(([v,t,col])=>{const b=el("button",{class:"chip","aria-pressed":String(set.has(v))},col&&el("span",{class:"dot",style:`background:${col}`}),t);b.onclick=()=>{set.has(v)?set.delete(v):set.add(v);rd()};return b}));
 const chipOne=(items,get,set)=>el("div",{class:"chips"},...items.map(([v,t])=>{const b=el("button",{class:"chip","aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);rd()};return b}));
 const segBtn=(opts,get,set)=>el("span",{class:"seg"},...opts.map(([v,t])=>{const b=el("button",{"aria-pressed":String(get()===v),text:t});b.onclick=()=>{set(v);rd()};return b}));
 const langs=Object.entries(BOARDS.reduce((a,b)=>{b.V.forEach(v=>a[v.lang]=(a[v.lang]||0)+1);return a},{})).sort((a,b)=>b[1]-a[1]);
 const anyUs=BOARDS.some(b=>b.geo_known);
 const reachSel=el("select",{},...[[0,"любой"],[1000,"1 тыс"],[10000,"10 тыс"],[100000,"100 тыс"],[1000000,"1 млн"]].map(([v,t])=>el("option",{value:v,text:t})));
 reachSel.value=cs.reach;reachSel.onchange=e=>{cs.reach=+e.target.value;rd()};
 const act=el("input",{type:"checkbox"});act.checked=cs.act;act.onchange=e=>{cs.act=e.target.checked;rd()};
 const filt=el("div",{class:"card filters"},
  el("div",{class:"fg"},el("label",{text:"Период для «новых»"}),chipOne([[7,"7 дней"],[14,"14 дней"],[30,"30 дней"],[60,"60 дней"],[90,"90 дней"],[0,"всё окно"]],()=>cs.per,v=>cs.per=v)),
  el("div",{class:"fg"},el("label",{text:"Язык ролика"}),chipSet(langs.map(([l,n])=>[l,`${l} · ${n}`]),cs.lang)),
  el("div",{class:"fg"},el("label",{text:"Тип креатива"}),chipSet(KINDS.map((k,i)=>[i,KSHORT[i],KCOL[i]]),cs.kind)),
  anyUs&&el("div",{class:"fg"},el("label",{text:"США (факт показа)"}),chipOne([["","все"],["in","идёт в США"],["out","не идёт"],["only","только США"]],()=>cs.us,v=>cs.us=v)),
  el("div",{class:"fg"},el("label",{text:"Охват ролика от"}),reachSel),
  el("div",{class:"fg"},el("label",{}," "),el("label",{class:"muted"},act," только с активными объявлениями")));
 // таблица
 const R=BOARDS.map(b=>{const vs=cmpVs(b),a=cs.per?b.S-cs.per+1:b.W;return {b,vs,a,x:cmpStat(b,vs,Math.max(a,b.W),b.S),short:cs.per&&a<b.W}});
 const pn=cs.per?`${cs.per} дн`:"окно";
 const cols=[["name","проект"],["adsw","объявл. в неделю","n"],["new",`новых роликов, ${pn}`,"n"],...KSHORT.map((k,i)=>["k"+i,k,"n"]),["fresh","новое содержание","n"],["reachNew",`охват EU новых`,"n"],["liveNew","новых в показе","n"],
  ["vids","всего роликов","n"],["bodies","тел","n"],["rpa","роликов на объявл.","n"],["live","в показе","n"],["life","жизнь, дн","n"],["reach","охват EU","n"],...(anyUs?[["us","в США","n"]]:[]),["","окно с"],["","срез"],["",""]];
 const tips={adsw:"запусков объявлений в среднем за неделю за выбранный период",new:"уникальные видеофайлы с первым показом за выбранный период",fresh:"новое тело + новый хук + перенос хука — без локализаций и перезапусков",
  reachNew:"охват EU роликов, запущенных за период (накопленный к дате среза)",liveNew:"доля новых роликов, у которых есть активные объявления",vids:"уникальных видеофайлов в окне сбора (с учётом фильтров)",
  rpa:"сколько уникальных роликов приходится на одно объявление: чем меньше, тем чаще один ролик запускают повторно",live:"доля роликов с активными объявлениями",life:"медиана: от первого показа до последнего дня показа",reach:"сумма по всем роликам окна",us:"доля объявлений, которые шли в США; охвата по США нет"};
 KINDS.forEach((k,i)=>tips["k"+i]=k);
 const SV={name:r=>r.b.name+r.b.platform,adsw:r=>r.x.adsw,new:r=>r.x.new,fresh:r=>r.x.fresh,reachNew:r=>r.x.reachNew,liveNew:r=>r.x.new?r.x.liveNew/r.x.new:-1,vids:r=>r.x.vids,bodies:r=>r.x.bodies,
  rpa:r=>r.x.ads?r.x.vids/r.x.ads:0,live:r=>r.x.vids?r.x.live/r.x.vids:0,life:r=>r.x.life,reach:r=>r.x.reach,us:r=>r.x.ads?r.x.us/r.x.ads:0};KINDS.forEach((_,i)=>SV["k"+i]=r=>r.x.kc[i]);
 const f=SV[cs.sort]||SV.new;R.sort((p,q)=>{const a=f(p),b=f(q);return (typeof a==="string"?a.localeCompare(b):a-b)*cs.dir});
 const hr=hdr(cols,cs,rd);[...hr.children].forEach((th,i)=>{const k=cols[i][0];if(tips[k])th.title=tips[k]+". Клик — сортировка";if(k.startsWith("k"))th.prepend(el("span",{class:"dot",style:`background:${KCOL[+k.slice(1)]}`}))});
 const tb=el("tbody");R.forEach(r=>{const{b,x}=r,cur=b.file===HERE,on=cs.sel.has(b.file);const td=t=>el("td",{class:"n",text:t});
  const open=el("a",{href:b.file+"#scale",text:cur?"этот":"открыть ↗",title:"Открыть дашборд проекта"});open.onclick=e=>e.stopPropagation();
  const tr=el("tr",{class:"go",title:"Показать динамику по неделям; повторный клик — убрать",style:(on?"background:var(--chip);box-shadow:inset 3px 0 0 var(--s1)":"")},
   el("td",{style:"white-space:nowrap"},el("input",{type:"checkbox",...(on?{checked:""}:{}),style:"margin:0 6px 0 0;pointer-events:none"}),el("b",{text:b.name})," · "+(PF[b.platform]||b.platform)),
   td(x.adsw.toFixed(x.adsw<10?1:0).replace(".",",")),td(fmt(x.new)+(r.short?"*":"")),...x.kc.map(n=>td(n||"—")),td(`${x.fresh} · ${pc(x.fresh,x.new)}`),td(x.reachNew?fr(x.reachNew):"—"),td(pc(x.liveNew,x.new)),
   td(fmt(x.vids)),td(fmt(x.bodies)),td(x.ads?(x.vids/x.ads).toFixed(2).replace(".",","):"—"),td(pc(x.live,x.vids)),td(x.life),td(fr(x.reach)),anyUs&&td(b.geo_known&&x.ads?pc(x.us,x.ads):"—"),
   el("td",{text:dd(b.W)}),el("td",{text:dd(b.S)}),el("td",{},open));
  tr.onclick=()=>{on?cs.sel.delete(b.file):cs.sel.add(b.file);rd()};tb.append(tr)});
 // динамика по неделям
 const sel=R.filter(r=>cs.sel.has(r.b.file)).sort((p,q)=>p.b.name.localeCompare(q.b.name)||p.b.platform.localeCompare(q.b.platform));
 const dyn=el("div");
 if(!sel.length)dyn.append(el("p",{class:"muted",style:"margin:4px 0 12px",text:"Нажмите на строку проекта — ниже появится его динамика по неделям. Можно выбрать несколько и сравнить."}));
 else{const zS=Math.max(...sel.map(r=>r.b.S)),zEnd=wk(zS),zAll=wk(Math.min(...sel.map(r=>r.b.W)));
  const z0=cs.weeks?Math.max(zAll,zEnd-(cs.weeks-1)*7):zAll;const W=[];for(let w=z0;w<=zEnd;w+=7)W.push(w);
  // значение недели: массив по типам для «новых», иначе число; null — неделя вне окна сбора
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
     hit.onmousemove=e=>showTip(e,`${b.name} · ${PF[b.platform]||b.platform}: ${dd(a)} – ${dd(z)}`+(full?"":" (неполная неделя)"),
      Array.isArray(v)?[["всего",tot(v)],...v.map((n,k)=>[KSHORT[k],n]).filter(([,n])=>n)]:[[CMET.find(m=>m[0]===cs.metric)[1],fv(v)]]);
     hit.onmouseleave=hideTip;svg.append(hit)}
    if(i%step===0){const t=sv("text",{x:L+i*bw+bw/2,y:h-B+14,"text-anchor":"middle"},"fill:var(--text-secondary);font-size:11px");t.textContent=dd(wd);svg.append(t)}});
   svg.append(sv("line",{x1:L,x2:w-4,y1:h-B,y2:h-B},"stroke:var(--axis)"));
   const sumAll=vals.reduce((p,q)=>p+tot(q),0),wks=vals.filter(v=>v!=null).length;
   return el("div",{class:"card"},el("div",{style:"display:flex;gap:10px;align-items:baseline;margin-bottom:6px"},el("b",{text:`${b.name} · ${PF[b.platform]||b.platform}`}),
    el("span",{class:"muted",style:"font-size:12px",text:cs.metric==="live"?`в среднем ${fmt(sumAll/Math.max(1,wks))} в неделю`:`за ${wks} ${pl(wks,"неделю","недели","недель")}: ${fv(sumAll)}, в среднем ${fv(sumAll/Math.max(1,wks))} в неделю`})),svg)};
  // таблица по неделям: строки — недели (свежие сверху), по каждому проекту — новые / по сути / запуски / в показе
  const wt=el("tbody");W.slice().reverse().forEach(wd=>{const tr=el("tr",{},el("td",{style:"white-space:nowrap",text:`${dd(wd)} – ${dd(Math.min(wd+6,zS))}`+(wd+6>zS?" (неполная)":"")}));
   sel.forEach(r=>{const{b,vs}=r,a=Math.max(wd,b.W),z=Math.min(wd+6,b.S);if(z<a){tr.append(el("td",{class:"n muted",text:"—",colspan:"4"}));return}
    const nw=vs.filter(v=>v.s>=a&&v.s<=z),fresh=nw.filter(v=>v.k>=0&&v.k<3).length;
    tr.append(el("td",{class:"n",text:nw.length||"·"}),el("td",{class:"n",text:fresh||"·"}),el("td",{class:"n",text:vs.reduce((x,v)=>x+v.st.filter(d=>d>=a&&d<=z).length,0)||"·"}),el("td",{class:"n",text:vs.filter(v=>v.s<=z&&v.e>=a).length||"·"}))});
   wt.append(tr)});
  const wh1=el("tr",{},el("th",{text:"неделя",rowspan:"2"}),...sel.map(r=>el("th",{colspan:"4",style:"text-align:center;border-left:1px solid var(--grid)",text:`${r.b.name} · ${PF[r.b.platform]||r.b.platform}`})));
  const wh2=el("tr",{},...sel.flatMap(()=>["новых","нов. содерж.","объявл.","в показе"].map((t,i)=>el("th",{class:"n",text:t,style:i?"":"border-left:1px solid var(--grid)"}))));
  [wh1,wh2].forEach(x=>[...x.children].forEach(th=>th.style.cursor="default"));
  dyn.append(el("div",{style:"display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin:4px 0 10px"},
    el("b",{style:"font-size:14px",text:"Динамика по неделям"}),
    el("span",{class:"muted"},"Показатель ",segBtn(CMET,()=>cs.metric,v=>cs.metric=v)),
    el("span",{class:"muted"},"Недель ",segBtn([[8,"8"],[13,"13"],[26,"26"],[0,"всё окно"]],()=>cs.weeks,v=>cs.weeks=v)),
    sel.length>1&&el("span",{class:"muted"},"Шкала ",segBtn([[true,"общая"],[false,"своя"]],()=>cs.shared,v=>cs.shared=v))),
   el("div",{style:"display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:0 12px"},...ser.map(chart)),
   el("div",{class:"card",style:"padding:0 0 4px;overflow-x:auto"},el("table",{class:"cmp"},el("thead",{},wh1,wh2),wt)))}
 root.replaceChildren(filt,el("div",{class:"card",style:"padding:0 0 4px;overflow-x:auto"},el("table",{class:"cmp"},el("thead",{},hr),tb)),dyn,
  el("ul",{class:"notes"},
   el("li",{},el("b",{text:"Строка — "}),"игра и платформа; iOS и Android считаются раздельно. Клик по строке добавляет проект в динамику по неделям, «открыть ↗» — его дашборд."),
   el("li",{},el("b",{text:"Период — "}),"«новые», запуски объявлений, «новое содержание» и охват новых считаются за выбранные дни до даты среза каждого проекта. «*» — окно сбора короче периода, считается от начала окна. Остальные столбцы — за всё окно."),
   el("li",{},el("b",{text:"Фильтры — "}),"действуют на все столбцы и на динамику. Порог охвата по умолчанию выключен: свежие ролики ещё не успели набрать охват."),
   el("li",{},el("b",{text:"Объявление и ролик — "}),"объявление — запись в Ad Library, ролик — уникальный видеофайл. Один ролик обычно запускают многими объявлениями, поэтому «сколько креативов делают» — это ролики и особенно «новое содержание»."),
   el("li",{},el("b",{text:"Новое содержание — "}),"новые ролики, в которых изменился сам видеоряд: новое тело, новый хук на старом теле или перенос хука на другое тело. Локализации (тот же ролик на другом языке) и перезапуски (тот же ролик в новом файле) сюда не входят."),
   el("li",{},el("b",{text:"Недели — "}),"с понедельника. Бледный столбик — неполная неделя (начало окна сбора или неделя среза), серая заливка — неделя вне окна сбора проекта. В первые недели окна «новое тело» завышено: что крутилось до окна, мы не видим."),
   el("li",{},el("b",{text:"Ролики в показе — "}),"ролики, которые показывались хотя бы день за неделю. Охват EU новых — накопленный к дате среза, поэтому у свежих недель он ещё растёт."),
   el("li",{},el("b",{text:"Страны — "}),"в данных только объявления, которые показывались в ЕС или Великобритании; охват — только по ним.")))}
{const h=location.hash.slice(1);if(["overview","map","scale","grow"].includes(h)||(h==="geo"&&C)||(h==="cmp"&&!$("tab-cmp").hidden))st.tab=h}
if(!C)$("tab-geo").hidden=true;
let rz;addEventListener("resize",()=>{clearTimeout(rz);rz=setTimeout(()=>{if(st.tab==="map")drawMap()},150)});
draw();
</script></body></html>"""


NAMES = {"GB": "Великобритания", "DE": "Германия", "FR": "Франция", "IT": "Италия", "ES": "Испания", "NL": "Нидерланды",
         "SE": "Швеция", "NO": "Норвегия", "DK": "Дания", "FI": "Финляндия", "CH": "Швейцария", "AT": "Австрия",
         "BE": "Бельгия", "IE": "Ирландия", "US": "США", "CA": "Канада", "AU": "Австралия", "NZ": "Новая Зеландия",
         "JP": "Япония", "KR": "Корея", "TW": "Тайвань", "HK": "Гонконг", "SG": "Сингапур", "BR": "Бразилия",
         "MX": "Мексика", "AR": "Аргентина", "CL": "Чили", "CO": "Колумбия", "TR": "Турция", "SA": "Саудовская Аравия",
         "AE": "ОАЭ", "ID": "Индонезия", "IN": "Индия", "PL": "Польша", "PT": "Португалия", "GR": "Греция",
         "CZ": "Чехия", "HU": "Венгрия", "RO": "Румыния", "BG": "Болгария", "HR": "Хорватия", "SK": "Словакия",
         "SI": "Словения", "LT": "Литва", "LV": "Латвия", "EE": "Эстония", "LU": "Люксембург", "MT": "Мальта",
         "CY": "Кипр", "RE": "Реюньон", "GF": "Французская Гвиана", "GP": "Гваделупа", "MQ": "Мартиника",
         "YT": "Майотта", "MF": "Сен-Мартен", "AX": "Аландские острова"}
GROUPS = {"Тир-1 Европа": "GB DE FR IT ES NL SE NO DK FI CH AT BE IE", "Тир-2 Европа": "PL PT CZ GR HU RO SK SI HR LU",
          "Англоязычные": "US CA AU NZ",
          "Тир-1 Азия": "JP KR TW HK SG", "Латинская Америка": "BR MX AR CL CO"}


def countries(app_name, platform, dbp, probe_path, window_start, snap):
    """Сводка по странам из базы (охват по странам ЕС и Великобритании) и замера geo_probe.py (число объявлений)."""
    import collections
    con = connect(dbp)
    rows = con.execute("""SELECT a.id, p.platform, a.ad_delivery_stop_time IS NULL, a.raw,
            CAST(a.ad_delivery_start_time AS DATE), CAST(a.ad_delivery_stop_time AS DATE) FROM ads a JOIN ad_app p USING (id)
        WHERE p.app = ? AND p.platform IN ('ios', 'android') AND p.method IN ('store_id', 'official_page', 'payer+name')""",
                       [app_name]).fetchall()
    con.close()
    plat = {r[0]: r[1] for r in rows}
    active = {r[0] for r in rows if r[2]}
    reach = collections.defaultdict(lambda: collections.Counter())   # страна -> платформа -> охват
    seen = collections.defaultdict(set)                               # страна -> id (по разбивке охвата)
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
        ids = (set(probe.get(cc, ())) & set(plat)) | seen[cc]   # замер бывает оборван, разбивка охвата его дополняет
        group = g_of.get(cc) or ("Остальная Европа" if eu else "Прочие")
        by_group[group] |= ids
        r = dict(cc=cc, name=NAMES.get(cc, cc), group=group, eu=eu, cut=not eu and len(probe.get(cc, ())) == 1000)
        for pf in ("ios", "android"):
            r[f"ads_{pf}"] = sum(1 for i in ids if plat[i] == pf)
            r[f"act_{pf}"] = sum(1 for i in ids if plat[i] == pf and i in active)
            r[f"reach_{pf}"] = reach[cc][pf] if eu else 0
        out.append(r)
    # недели (с понедельника) от начала окна до среза: запуски и объявления в показе по странам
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
    gser = {g: series(ids) for g, ids in by_group.items()}   # группа без повторов между её странами
    order = [*GROUPS, "Остальная Европа", "Прочие"]
    return dict(platform=platform, rows=out, weeks=[(w - ep).days for w in weeks], total=tot, gser=gser, groups=[g for g in order if by_group.get(g)],
                group_ads={g: {pf: sum(1 for i in ids if plat[i] == pf) for pf in ("ios", "android")} for g, ids in by_group.items()},
                note=("число объявлений — замер по странам " + os.path.basename(probe_path) + "; для стран без замера — по разбивке охвата."
                      if probe else "число объявлений — по разбивке охвата, только страны ЕС и Великобритания."))


def connect(dbp):
    """База только для чтения. Если её держит другой процесс (идёт загрузка) — читаем временную копию."""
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
        print("база занята другим процессом — читаю копию")
        return duckdb.connect(f"{d}/db.duckdb")


def app_of(out):
    """Приложение и платформа — из имени файла board_<приложение>_<платформа>[_добавка].html и projects.toml."""
    import re
    import config
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    app = config.load().get(m[1]) if m else None
    return (app, m[1], m[2]) if app else None


def update_for(out, dbp):
    """Что изменилось с предыдущего сбора: дни сбора — по first_seen объявлений."""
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
        print(f"строка обновления пропущена: {type(e).__name__}: {str(e)[:120]}")
        return None


def audience_for(out, dbp, D):
    """Охват каждого ролика по странам, полу и возрасту (разбивка Meta по объявлению): поля rc и au у роликов
    и общая таблица пол × возраст. md5 ролика берётся из пути его кадра."""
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
    except Exception as e:  # noqa: BLE001 — база занята или нет данных: дашборд собирается без аудитории
        print(f"аудитория пропущена: {type(e).__name__}: {str(e)[:120]}")
        return None


def geo_for(out, dbp, probe, window_start, snap):
    """Приложение и платформа — из имени файла board_<приложение>_<платформа>.html и projects.toml."""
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
    except Exception as e:  # noqa: BLE001 — база занята другим процессом или нет данных: дашборд собирается без вкладки
        print(f"вкладка «Страны» пропущена: {type(e).__name__}: {str(e)[:120]}")
        return None


def summary(D):
    """Показатели проекта для вкладки «Сравнение проектов»."""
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
    """Ролики проекта в сжатом виде для вкладки «Сравнение проектов»: фильтры и динамика по неделям считаются в браузере.
    Строка: [день первого показа, последний день показа, в показе 0/1, тип, язык, охват EU, объявлений, объявлений в США,
    гео (eu/us/…), дни запуска объявлений, тело]. Дни — номера дней от 1970-01-01, как dn() в странице."""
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
    """Общий список дашбордов boards.js рядом с отчётами: по нему работают переключатель проекта и сравнение.
    Пробные сборки (имя с хвостом вроде _nov) в список не попадают."""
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
    print(f"{path}: дашбордов в списке {len(items)}")


def countries_label(out):
    """Страны сбора приложения из projects.toml — для подписи в шапке."""
    import re
    m = re.search(r"board_(.+?)_(ios|android)(?:_\w+)?\.html$", os.path.basename(out))
    try:
        import config
        cs = config.load()[m[1]]["countries"]
        return ", ".join(cs) if len(cs) <= 6 else f"{', '.join(cs[:3])} +{len(cs) - 3}"
    except Exception:  # noqa: BLE001 — имя файла не по шаблону или приложения нет в конфиге
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/reports/hooks_wos_ios.html", help="hooks_*.html или JSON из hooks_report.py --json")
    ap.add_argument("--out", default="data/reports/board_wos_ios.html")
    ap.add_argument("--title", default="Whiteout Survival, iOS")
    ap.add_argument("--window-start", default="2026-11-01", help="с какой даты в выборке объявления (окно сбора)")
    ap.add_argument("--db", default=os.getenv("DB_PATH", "data/adlib.duckdb"), help="база для вкладки «Страны»")
    ap.add_argument("--probe", help="замер geo_probe.py (по умолчанию geo_probe_<приложение>.json рядом с отчётом)")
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
    print(f"{a.out}: {len(D['videos'])} роликов, {len(html) // 1024} КБ")
    update_index(a.out, D, a.window_start)


if __name__ == "__main__":
    main()
