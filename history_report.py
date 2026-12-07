"""Альтернативный вид отчёта по хукам и телам: история каждого хука и тела, лента изменений, доход до скейла.

hooks_report.py не меняется: этот отчёт берёт его данные (const D из hooks_*.html или JSON из
hooks_report.py --json) и пишет два файла, исходный hooks_*.html не трогает:
- history_*.html — блок отдельной страницей;
- hooks_plus_*.html — основной отчёт как есть + этот блок внизу. Фильтры основного отчёта (язык, период,
  тип…) действуют и на блок, у меток Х…/Т… в его таблицах появляется «история ↓».
После пересборки hooks_*.html (например, когда досчитается язык по видеоряду) запустить заново.

- История: поиск хука или тела; все его ролики на календаре (полосы — периоды показа объявлений);
  связки — какие хуки клеили к телу или на какие тела ставили хук, по порядку появления.
- Лента: новые ролики по неделям с контекстом: что раньше было на этом теле, где раньше стоял этот хук.
- Скейл: доля роликов, тел или хуков, набравших порог охвата EU, по месяцам запуска; сколько живёт
  победитель и сколько итераций его продлевают.

Охват — eu_total_reach из Ad Library: охват в ЕС за всё время объявления (не показы), сумма по объявлениям.

    python history_report.py --src data/reports/hooks_wos_ios.html --out data/reports/history_wos_ios.html
"""
import argparse
import json
import os
import re


def load(src):
    if src.endswith(".json"):
        return json.load(open(src))
    m = re.search(r"^const D = (.*);$", open(src).read(), re.M)
    if not m:
        raise SystemExit(f"в {src} нет данных отчёта (строка const D = ...)")
    return json.loads(m[1])


SHELL = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>История хуков и тел — __TITLE__</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--other:#b4b4b4;--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--chip:#eef3fb}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--other:#5c5c5c;--chip:#22262d}}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
</style></head><body class="viz-root">__BLOCK__</body></html>"""

# стили блока: каждый селектор получает префикс #hx (& и :root — сам блок), чтобы не задеть страницу, куда он встроен
CSS = r"""
:root{--pre:rgba(0,0,0,.035)}
@media (prefers-color-scheme:dark){:root{--pre:rgba(255,255,255,.04)}}
&{max-width:1440px;margin:0 auto;padding:20px;box-sizing:border-box}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:0 0 8px}h3{font-size:13px;margin:14px 0 6px;color:var(--text-secondary);font-weight:600}
.lead{margin:0;color:var(--text-secondary)}a{color:var(--s1)}.muted{color:var(--text-secondary)}
.how{margin-top:4px;color:var(--text-secondary);font-size:13px}.how summary{cursor:pointer;color:var(--s1);width:max-content}
.how ul,.notes{margin:6px 0 0;padding-left:18px;max-width:980px;font-size:13px;color:var(--text-secondary)}.how li,.notes li{margin:2px 0}.how b,.notes b{color:var(--text-primary);font-weight:600}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin:12px 0}
.bar{display:flex;flex-wrap:wrap;gap:10px 24px;align-items:center;margin:12px 0}
.ctl{display:flex;gap:8px;align-items:center;font-size:12px;color:var(--text-secondary)}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden}.seg button{border:0;background:var(--surface-1);color:var(--text-primary);font:inherit;font-size:12px;padding:3px 10px;cursor:pointer}
.seg button[aria-pressed=true]{background:var(--chip);font-weight:600;box-shadow:inset 0 -2px 0 var(--s1)}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--grid);margin-top:6px}.hxtab{border:0;background:none;color:var(--text-secondary);font:inherit;font-size:15px;font-weight:600;padding:8px 14px;border-bottom:2px solid transparent;cursor:pointer;margin-bottom:-1px}
.hxtab[aria-selected=true]{color:var(--text-primary);border-color:var(--s1)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:12px 0}
.kpi{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:10px 14px}.kpi .l{color:var(--text-secondary);font-size:12px}
.kpi .v{font-size:26px;font-weight:600;font-variant-numeric:tabular-nums}.kpi .v small{font-size:13px;font-weight:400;color:var(--text-secondary);margin-left:6px}.kpi .s{font-size:12px;color:var(--text-secondary);margin-top:2px}
input[type=search],select{font:inherit;padding:4px 8px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)}
svg text{fill:var(--text-secondary);font-size:11px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--text-secondary);margin:6px 0}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;z-index:20;max-width:300px}
.tip b{display:block;margin-bottom:3px;color:var(--text-primary)}.tip div{display:flex;gap:10px;justify-content:space-between;color:var(--text-primary)}
.kindtag{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px}
.lk{border:0;background:none;padding:0;font:inherit;font-weight:600;color:var(--s1);cursor:pointer}.lk:hover{text-decoration:underline}
.badge{display:inline-flex;align-items:center;gap:4px;font-size:12px;white-space:nowrap;border:1px solid var(--border);border-radius:10px;padding:0 7px;color:var(--text-secondary)}
.badge.win{border-color:var(--s1);color:var(--text-primary)}.badge i{width:7px;height:7px;border-radius:50%;display:inline-block}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:5px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:middle}
th{font-size:12px;color:var(--text-secondary);font-weight:600;white-space:nowrap}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.go{cursor:pointer}tr.go:hover{background:var(--chip)}
.th img{height:56px;border-radius:3px;margin-right:2px;vertical-align:middle}
/* история */
.hist{display:grid;grid-template-columns:330px minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:900px){.hist{grid-template-columns:1fr}}
.side{position:sticky;top:10px;background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:10px}
.side input{width:100%;box-sizing:border-box;margin-bottom:8px}.side .bar{margin:0 0 8px;gap:8px}
.list{max-height:calc(100vh - 170px);overflow:auto;margin:0 -4px}
.li{display:flex;gap:8px;padding:5px 6px;border-radius:8px;cursor:pointer;align-items:center}.li:hover{background:var(--chip)}.li[aria-current=true]{background:var(--chip);box-shadow:inset 3px 0 0 var(--s1)}
.li img{height:50px;width:28px;object-fit:cover;border-radius:3px;flex:none}.li .t{font-weight:600}.li .d{font-size:12px;color:var(--text-secondary)}
.head{display:flex;gap:14px;align-items:flex-start}.head .th{display:flex;gap:2px;flex:none}.head .th img{height:120px;margin:0}
.stats{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;margin-top:6px}.stats span b{font-variant-numeric:tabular-nums}
.pl{display:flex;flex-wrap:wrap;gap:8px}.pc{display:flex;gap:6px;border:1px solid var(--border);border-radius:8px;padding:5px;width:250px;font-size:12px;background:var(--surface-1)}
.pc img{height:58px;border-radius:3px}.pc .tag{color:var(--text-secondary)}
.tl{margin-top:4px}.tl-row{display:grid;grid-template-columns:230px minmax(0,1fr) 92px;gap:10px;align-items:center;border-bottom:1px solid var(--grid);padding:3px 0}
.tl-row .lab{display:flex;gap:6px;align-items:center;font-size:12px;min-width:0}.tl-row .lab img{height:44px;border-radius:3px}
.tl-row .lab .tx{min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.track{position:relative;height:30px}.tick{position:absolute;top:0;bottom:0;border-left:1px solid var(--grid)}
.pre{position:absolute;top:0;bottom:0;left:0;background:var(--pre)}
.seg-bar{position:absolute;top:11px;height:8px;border-radius:4px;min-width:3px}
.tl-axis{border-bottom:1px solid var(--axis)}.tl-axis .track{height:18px}.tl-axis .tick span{position:absolute;top:0;left:4px;font-size:11px;color:var(--text-secondary);white-space:nowrap}
.tl-row .rc{text-align:right;font-size:12px;font-variant-numeric:tabular-nums}
/* лента */
.week h3{margin:18px 0 6px;color:var(--text-primary);font-size:14px}.week h3 span{color:var(--text-secondary);font-weight:400;margin-left:8px}
.ev{display:grid;grid-template-columns:62px 150px 108px minmax(0,1fr) 120px;gap:10px;align-items:center;border-bottom:1px solid var(--grid);padding:5px 0;font-size:13px}
.ev .th img{height:52px}.ev .r{text-align:right;font-variant-numeric:tabular-nums}
.chips{display:flex;flex-wrap:wrap;gap:4px}.chip{border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);border-radius:14px;padding:2px 10px;cursor:pointer;font-size:12px}
.chip[aria-pressed=true]{background:var(--chip);border-color:var(--s1);font-weight:600}
.rate{display:grid;grid-template-columns:210px minmax(0,1fr) 120px;gap:10px;align-items:center;font-size:13px;margin:4px 0}
.rate .b{height:10px;border-radius:0 4px 4px 0;background:var(--grid);position:relative}.rate .b i{position:absolute;left:0;top:0;bottom:0;border-radius:0 4px 4px 0}
.tl-row.off{opacity:.35}
.fnote{font-size:12px;color:var(--text-secondary)}
"""

# кнопка «история ↓» в таблицах основного отчёта — вне блока, поэтому без префикса
GLOBAL_CSS = ".hx-open{border:0;background:none;padding:0 0 0 4px;font:inherit;font-size:12px;color:var(--s1);cursor:pointer;white-space:nowrap}.hx-open:hover{text-decoration:underline}"

BLOCK = r"""<section id="hx" lang="ru"><style>__CSS__</style><style>__GCSS__</style>
<h1>__HEAD__</h1>
<div id="hx-sub"></div>
<div class="bar" id="hx-gbar"></div>
<div class="tabs" role="tablist"><button class="hxtab" role="tab" data-t="hist">История хука и тела</button><button class="hxtab" role="tab" data-t="feed">Лента изменений</button><button class="hxtab" role="tab" data-t="scale">Скейл и победители</button></div>
<div id="hx-view"></div>
<div class="tip" id="hx-tip"></div>
<script>(()=>{
const RT=document.getElementById("hx"),$=q=>RT.querySelector(q);
const D=__DATA__,WIN="__WIN__",MAIN="__MAIN__";
const V=D.videos,SNAP=D.snap;
const KINDS=["новое тело","новый хук на старом теле","перенос хука на другое тело","локализация","перезапуск"];
const KSHORT=["новое тело","новый хук","перенос хука","локализация","перезапуск"];
const KCOL=["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)"];
const MG=["янв","фев","мар","апр","мая","июн","июл","авг","сен","окт","ноя","дек"],MN=["янв","фев","мар","апр","май","июн","июл","авг","сен","окт","ноя","дек"];
const dn=s=>Math.round(Date.parse(s+"T00:00:00Z")/864e5),ds=n=>new Date(n*864e5).toISOString().slice(0,10);
const dd=n=>{const d=new Date(n*864e5);return d.getUTCDate()+" "+MG[d.getUTCMonth()]};
const monday=n=>n-((new Date(n*864e5).getUTCDay()+6)%7);
const S0=dn(SNAP),W0=dn(WIN),YOUNG=14,RECENT=D.recent_d||14;
const fmt=n=>Math.round(n).toLocaleString("ru-RU");
const fr=n=>n>=1e6?(n/1e6).toFixed(n>=1e7?0:1).replace(".",",")+" млн":n>=1e3?Math.round(n/1e3)+" тыс":String(Math.round(n));
const med=a=>{if(!a.length)return null;const s=a.slice().sort((x,y)=>x-y),h=s.length>>1;return s.length%2?s[h]:(s[h-1]+s[h])/2};
const mf=x=>x==null?"—":(Math.round(x*10)/10).toString().replace(".",",");
const pct=(a,b)=>b?Math.round(a/b*100)+"%":"—";
const pl=(n,a,b,c)=>{const m=n%10,h=n%100;return m===1&&h!==11?a:m>=2&&m<=4&&(h<12||h>14)?b:c};
const el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else if(k.startsWith("on"))e[k]=v;else e.setAttribute(k,v)}for(const x of c)if(x!=null&&x!==false)e.append(x);return e};
const NS="http://www.w3.org/2000/svg";const sv=(t,a,style)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(style)e.setAttribute("style",style);return e};
// простой http.server сбрасывает соединения при пачке запросов — повторяем загрузку кадра
const img=(src,cls)=>{const i=el("img",{src,loading:"lazy",alt:"",class:cls||""});let n=0;
 i.onerror=()=>{if(n++<4)setTimeout(()=>{i.src=src+(src.includes("?")?"&":"?")+"r="+n},300*n+Math.random()*400)};return i};
const adUrl=v=>"https://www.facebook.com/ads/library/?id="+v.ad;

// ---- ролики: интервалы показа (объединение по объявлениям), конец жизни, порядок запусков как в hooks_report
V.forEach(v=>{v.s=dn(v.start);v.alive=v.active>0;v.e=v.alive?S0:dn(v.stop||SNAP);v.life=v.e-v.s+1;v.k=KINDS.indexOf(v.kind);
 const iv=v.iv.map(([a,b])=>[dn(a),b?dn(b):S0]).sort((x,y)=>x[0]-y[0]);v.u=[];
 iv.forEach(([a,b])=>{const l=v.u[v.u.length-1];if(l&&a<=l[1]+1)l[1]=Math.max(l[1],b);else v.u.push([a,b])})});
const ORD=V.slice().sort((a,b)=>a.s-b.s||a.i-b.i);ORD.forEach((v,r)=>v.r=r);
// подписи Х1.. и Т1.. — те же, что в основном отчёте (по убыванию числа роликов)
function labels(key,p){const c={};V.forEach(v=>{if(v[key]!=null)c[v[key]]=(c[v[key]]||0)+1});const ids=Object.keys(c).sort((a,b)=>c[b]-c[a]||a-b);const m={};ids.forEach((id,k)=>m[id]=p+(k+1));return m}
const HL=labels("hook","Х"),BL=labels("body","Т");
function mk(key,list=ORD){const M=new Map();list.forEach(v=>{const id=v[key];if(id==null)return;if(!M.has(id))M.set(id,[]);M.get(id).push(v)});
 const L=key==="body"?BL:HL,C=key==="body"?D.body_centers:D.hook_centers;
 return new Map([...M].map(([id,m])=>{const g={key,id,m,label:L[id],n:m.length,first:m[0].s,last:m[m.length-1].s,
  end:Math.max(...m.map(v=>v.e)),alive:m.some(v=>v.alive),reach:m.reduce((a,v)=>a+v.reach,0),best:Math.max(...m.map(v=>v.reach)),
  ads:m.reduce((a,v)=>a+v.ads,0),active:m.reduce((a,v)=>a+v.active,0),kc:KINDS.map(k=>m.filter(v=>v.kind===k).length)};
  g.life=g.end-g.first+1;g.ext=g.last-g.first;g.newhooks=g.kc[1]+g.kc[2];
  g.other=new Set(m.map(v=>key==="body"?v.hook:v.body).filter(x=>x!=null)).size;
  const c=C[id];g.center=c!=null&&V[c]&&V[c][key]===id?V[c]:m[0];
  g.frame=key==="body"?g.center.th_body:g.center.th[0];
  return [id,g]}))}
const BG=mk("body"),HG=mk("hook");const GG={body:BG,hook:HG};
// ---- встроен в основной отчёт: его фильтры (язык, период, тип…) действуют и здесь, метки Х/Т в его таблицах ведут сюда
const EMB=typeof filtered==="function"&&typeof window.render==="function";
let SEL=null;const inSel=v=>!SEL||SEL.has(v.i);
function syncSel(){if(!EMB)return;const f=filtered();SEL=f.length===V.length?null:new Set(f.map(v=>v.i))}

// ---- общие настройки: порог скейла и как считать охват группы
const gs={thr:3e4,agg:"sum",tab:"hist"};
const R=g=>g.key?(gs.agg==="sum"?g.reach:g.best):g.reach;
const isWin=g=>R(g)>=gs.thr;
function seg(label,opts,get,set){const box=el("span",{class:"seg"});opts.forEach(([v,t])=>{const b=el("button",{"aria-pressed":String(get()===v),text:t});
 b.onclick=()=>{set(v);draw()};box.append(b)});return el("span",{class:"ctl"},label,box)}

$("#hx-sub").replaceChildren(
 el("p",{class:"lead"},`Срез на ${dd(S0)} ${SNAP.slice(0,4)} · ${V.length} роликов · ${BG.size} тел · ${HG.size} хуков · объявления с показами с ${dd(W0)} (DE, FR, GB)`,
  MAIN?el("span",{}," · основной отчёт: ",el("a",{href:MAIN,text:MAIN})):null),
 el("details",{class:"how"},el("summary",{text:"Как считается"}),el("ul",{},...[
  ["Хук и тело","те же группы и подписи (Х…, Т…), что в основном отчёте."],
  ["Охват","охват EU из Ad Library за всё время объявления (не показы); у ролика — сумма по его объявлениям."],
  ["Охват тела или хука","сумма по всем роликам группы или охват лучшего ролика — переключатель вверху. Сумма растёт с числом роликов, поэтому для вопроса «сколько итераций у победителя» честнее «лучший ролик»."],
  ["Победитель","тело, хук или ролик с охватом не ниже порога."],
  ["Жизнь","от первого показа первого ролика до последнего дня показа; у тех, что ещё в показе, — до даты среза (значит, не меньше указанного)."],
  ["Продлевали","от первого ролика до последнего нового файла в группе (новый хук, перенос, локализация, перезапуск)."],
  ["Ограничение",`в выборке только объявления, показанные с ${dd(W0)}. У запусков раньше видны только дожившие до этой даты — их доля победителей завышена.`]
 ].map(([t,d])=>el("li",{},el("b",{text:t+" — "}),d)))));

const tip=$("#hx-tip");
function showTip(e,title,rows){tip.replaceChildren(el("b",{text:title}),...rows.map(([l,v,c])=>el("div",{},el("span",{},c?el("i",{class:"kindtag",style:`background:${c}`}):"",l),el("span",{text:String(v)}))));
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-310)+"px";tip.style.top=(e.clientY+14)+"px"}
const hideTip=()=>tip.style.display="none";

// ---- переходы между вкладками: клик по Х…/Т… открывает историю
const hs={key:"body",id:null,q:"",sort:"reach"};
function go(key,id){gs.tab="hist";hs.key=key;hs.id=id;hs.q="";history.replaceState(null,"","#"+key+"-"+id);draw();RT.scrollIntoView({block:"start"})}
const lk=(key,id)=>id==null?el("span",{class:"muted",text:"без хука"}):el("button",{class:"lk",text:(key==="body"?BL:HL)[id],onclick:e=>{e.stopPropagation();go(key,id)}});
const kindTag=k=>el("span",{},el("span",{class:"kindtag",style:`background:${KCOL[k]}`}),KSHORT[k]);
const winBadge=g=>isWin(g)?el("span",{class:"badge win",title:`охват ≥ ${fr(gs.thr)}`},el("i",{style:"background:var(--s1)"}),"≥ "+fr(gs.thr)):null;
const liveBadge=g=>el("span",{class:"badge"},el("i",{style:`background:${g.alive?"var(--good)":"var(--other)"}`}),g.alive?"в показе":"остановлено");

// ================= История
function match(g,q){if(!q)return true;
 if(/^[хт]\d+$/.test(q))return g.label.toLowerCase()===q;
 return g.m.some(v=>v.ad.includes(q)||(v.title||"").toLowerCase().includes(q)||(v.lang||"")===q)}
function normQ(q){q=q.trim().toLowerCase();return q.replace(/^x(?=\d)/,"х").replace(/^t(?=\d)/,"т")}
function renderHist(root){
 const q=normQ(hs.q);if(/^х\d+$/.test(q))hs.key="hook";if(/^т\d+$/.test(q))hs.key="body";
 const S={reach:(a,b)=>R(b)-R(a),n:(a,b)=>b.n-a.n||R(b)-R(a),last:(a,b)=>b.last-a.last||R(b)-R(a),life:(a,b)=>b.life-a.life};
 const all=[...GG[hs.key].values()].filter(g=>match(g,q)&&(!SEL||g.m.some(inSel))).sort(S[hs.sort]);
 if(hs.id==null||!GG[hs.key].has(hs.id)||(q&&!all.some(g=>g.id===hs.id)))hs.id=all.length?all[0].id:null;
 const inp=el("input",{type:"search",placeholder:"Т5, Х12, id объявления, текст заголовка, язык",value:hs.q});
 inp.oninput=e=>{hs.q=e.target.value;hs.id=null;draw();const i=$(".side input");i.focus();i.setSelectionRange(i.value.length,i.value.length)};
 const sel=el("select");[["reach","по охвату"],["n","по числу роликов"],["last","по свежему запуску"],["life","по длине жизни"]].forEach(([v,t])=>sel.append(el("option",{value:v,text:t})));
 sel.value=hs.sort;sel.onchange=e=>{hs.sort=e.target.value;draw()};
 const list=el("div",{class:"list"});
 all.slice(0,300).forEach(g=>{const it=el("div",{class:"li","aria-current":String(g.id===hs.id)},img(g.frame),
  el("div",{},el("div",{},el("span",{class:"t",text:g.label})," ",winBadge(g)),
   el("div",{class:"d",text:`${g.n} ${pl(g.n,"ролик","ролика","роликов")} · ${g.other} ${hs.key==="body"?pl(g.other,"хук","хука","хуков"):pl(g.other,"тело","тела","тел")} · охват ${fr(R(g))}`}),
   el("div",{class:"d",text:`${dd(g.first)} → ${g.alive?"в показе":dd(g.end)} · ${g.life} дн`})));
  it.onclick=()=>{hs.id=g.id;history.replaceState(null,"","#"+g.key+"-"+g.id);draw()};list.append(it)});
 if(!all.length)list.append(el("p",{class:"muted",text:"Ничего не найдено."}));
 const side=el("div",{class:"side"},inp,el("div",{class:"bar"},
  seg("",[["body","Тела"],["hook","Хуки"]],()=>hs.key,v=>{hs.key=v;hs.id=null}),sel),
  el("div",{class:"muted",style:"font-size:12px;margin-bottom:4px",text:`${all.length} ${hs.key==="body"?pl(all.length,"тело","тела","тел"):pl(all.length,"хук","хука","хуков")}`+(all.length>300?", показаны первые 300":"")}),list);
 const g=hs.id!=null?GG[hs.key].get(hs.id):null;
 root.append(el("div",{class:"hist"},side,el("div",{},g?card(g):el("p",{class:"muted",text:"Выберите тело или хук слева."}))));
 const cur=$('.li[aria-current="true"]');if(cur)cur.scrollIntoView({block:"nearest"})}

function partners(g){const ok=g.key==="body"?"hook":"body";const P=new Map();
 g.m.forEach(v=>{const id=v[ok];const k=id==null?"none":id;if(!P.has(k))P.set(k,{id,m:[]});P.get(k).m.push(v)});
 return [...P.values()].map(p=>({...p,first:p.m[0].s,reach:p.m.reduce((a,v)=>a+v.reach,0),n:p.m.length,alive:p.m.some(v=>v.alive)})).sort((a,b)=>a.m[0].r-b.m[0].r)}
function pTag(g,p){
 if(g.key==="body"){if(p.id==null)return "ролики начинаются сразу с тела";const h=HG.get(p.id);
  const before=[...new Set(h.m.filter(v=>v.body!==g.id&&v.r<p.m[0].r).map(v=>v.body))],after=[...new Set(h.m.filter(v=>v.body!==g.id&&v.r>p.m[0].r).map(v=>v.body))].filter(b=>!before.includes(b));
  const parts=[before.length?el("span",{},"перенесён с ",...before.flatMap((b,i)=>[i?", ":"",lk("body",b)])):p.m[0].r===g.m[0].r?"первый хук тела":"новый хук на этом теле"];
  if(after.length)parts.push(el("span",{},"; потом на ",...after.slice(0,4).flatMap((b,i)=>[i?", ":"",lk("body",b)]),after.length>4?` +${after.length-4}`:""));return el("span",{},...parts)}
 const b=BG.get(p.id);return b.first<p.first?`тело с ${dd(b.first)}, хук приклеили · хуков на теле: ${b.other}`:`тело вышло с этим хуком · хуков на теле: ${b.other}`}

function card(g){const isB=g.key==="body";const P=partners(g);
 const frames=isB?[g.frame]:g.center.th;
 const head=el("div",{class:"head"},el("span",{class:"th"},...frames.map(s=>img(s))),
  el("div",{},el("h2",{style:"margin:0"},(isB?"Тело ":"Хук ")+g.label," ",liveBadge(g)," ",winBadge(g)),
   el("div",{class:"stats"},...[
    ["роликов",g.n],[isB?"хуков":"тел",g.other],["первый показ",dd(g.first)],["последний новый файл",dd(g.last)],
    ["живёт",`${g.life} дн`+(g.alive?" и дальше":"")],["продлевали",`${g.ext} дн`],
    ["объявлений",`${g.ads} (активных ${g.active})`],["охват EU",`${fr(g.reach)} · лучший ролик ${fr(g.best)}`]
   ].map(([l,v])=>el("span",{},l+": ",el("b",{text:String(v)})))),
   el("div",{class:"stats"},...KINDS.map((k,i)=>g.kc[i]?el("span",{},kindTag(i),": ",el("b",{text:String(g.kc[i])})):null)),
   !isB&&!g.center.hook_known?el("div",{class:"muted",style:"font-size:12px;margin-top:4px",text:"Хук не отделён: у роликов нет общего тела с другими, хуком считаются первые 3 с."}):null));
 const pl_=el("div",{class:"pl"},...P.map(p=>{const v=p.m[0];
  return el("div",{class:"pc"},img(p.id==null?v.th_body:(isB?v.th[0]:v.th_body)),el("div",{},
   el("div",{},isB?lk("hook",p.id):lk("body",p.id),` · с ${dd(p.first)}`),
   el("div",{class:"tag"},pTag(g,p)),
   el("div",{class:"tag",text:`${p.n} ${pl(p.n,"ролик","ролика","роликов")} · охват ${fr(p.reach)}`+(p.alive?" · в показе":"")})))}));
 return el("div",{class:"card"},head,
  el("h3",{text:isB?`Хуки на этом теле — по порядку появления (${P.length})`:`Тела с этим хуком — по порядку появления (${P.length})`}),pl_,
  el("h3",{text:"История запусков: каждая строка — ролик (видеофайл), полоса — дни показа его объявлений"}),
  el("div",{class:"legend"},...KINDS.map((k,i)=>el("span",{},el("i",{style:`background:${KCOL[i]}`}),KSHORT[i])),
   el("span",{},el("i",{style:"background:var(--pre);outline:1px solid var(--grid)"}),`до ${dd(W0)}: видны только дожившие объявления`)),
  timeline(g))}

function timeline(g){const isB=g.key==="body";const d0=Math.min(...g.m.map(v=>v.u[0][0]))-1,d1=S0+1,X=n=>(n-d0)/(d1-d0)*100;
 const ticks=[];{let d=new Date(d0*864e5);d=Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,1)/864e5;const span=d1-d0;
  const step=span>200?2:1;let k=0;while(d<d1){if(k++%step===0)ticks.push(d);const t=new Date(d*864e5);d=Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,1)/864e5}}
 const bg=()=>[...(d0<W0?[el("div",{class:"pre",style:`width:${X(W0)}%`})]:[]),...ticks.map(t=>el("div",{class:"tick",style:`left:${X(t)}%`}))];
 // подписи месяцев, слишком близкие к правому краю (дата среза), не выводим — иначе наезжают
 const ax=el("div",{class:"tl-row tl-axis"},el("div"),el("div",{class:"track"},...ticks.map(t=>{const d=new Date(t*864e5);
  return el("div",{class:"tick",style:`left:${X(t)}%`},X(t)<88?el("span",{text:`1 ${MG[d.getUTCMonth()]}`}):null)}),
  el("div",{class:"tick",style:`left:${X(S0+1)}%;border-color:var(--axis)`},el("span",{text:dd(S0),style:"left:auto;right:4px"}))),el("div",{class:"rc muted",text:"охват EU"}));
 const rows=g.m.map(v=>{const tr=el("div",{class:"track"},...bg(),...v.u.map(([a,b])=>el("div",{class:"seg-bar",style:`left:${X(a)}%;width:${X(b+1)-X(a)}%;background:${KCOL[v.k]}`})));
  tr.onmousemove=e=>showTip(e,`Ролик …${v.ad.slice(-5)} · ${KINDS[v.k]}`,[["первый показ",dd(v.s)],["последний день",v.alive?"в показе":dd(v.e)],["дней",v.life],
   ["объявлений",`${v.ads} (активных ${v.active})`],["язык видео",v.lang||"?"],["хук",v.hook==null?"нет":v.hook_known?`${v.hook_s} с`:"не отделён"],["охват EU",fmt(v.reach)]]);tr.onmouseleave=hideTip;
  return el("div",{class:"tl-row"+(inSel(v)?"":" off")},
   el("div",{class:"lab"},el("span",{class:"th"},img(v.th[0]),img(v.th_body)),el("div",{class:"tx"},
    el("div",{},isB?lk("hook",v.hook):lk("body",v.body)," · ",el("span",{class:"muted",text:v.lang||"?"})),el("div",{},kindTag(v.k)),
    el("div",{class:"muted",text:dd(v.s)}))),tr,
   el("div",{class:"rc"},el("div",{text:fr(v.reach)}),el("a",{href:adUrl(v),target:"_blank",text:"…"+v.ad.slice(-5)+" ↗"})))});
 return el("div",{class:"tl"},ax,...rows)}

// ================= Лента
const fs={k:new Set(KINDS.slice(0,3)),q:"",win:false};
function ctx(v){const b=BG.get(v.body),h=v.hook==null?null:HG.get(v.hook);const prevB=b.m.filter(x=>x.r<v.r),prevH=h?h.m.filter(x=>x.r<v.r):[];
 const list=(key,ids)=>{ids=[...new Set(ids)];const out=[];ids.slice(0,4).forEach((id,i)=>{if(i)out.push(", ");out.push(lk(key,id))});if(ids.length>4)out.push(` +${ids.length-4}`);return out};
 if(v.k===0)return el("span",{},"первый ролик тела",b.n>1?` · потом ещё ${b.n-1} ${pl(b.n-1,"ролик","ролика","роликов")}, хуков ${b.other}`:S0-v.s<RECENT?" · пока единственный ролик тела":" · больше не повторялось");
 if(v.k===1){const hk=prevB.map(x=>x.hook).filter(x=>x!=null),nh=prevB.some(x=>x.hook==null);
  return el("span",{},`тело с ${dd(b.first)} · раньше на нём: `,...list("hook",hk),nh?(hk.length?" + без хука":"ролики без хука"):"")}
 if(v.k===2){const bs=prevH.filter(x=>x.body!==v.body).map(x=>x.body);return el("span",{},`хук с ${dd(h.first)}, раньше на `,...list("body",bs),prevB.length?` · тело с ${dd(b.first)}`:" · тело новое")}
 const same=prevB.filter(x=>x.hook===v.hook);
 if(v.k===3)return el("span",{},`язык ${v.lang||"?"} · раньше эта пара на: ${[...new Set(same.map(x=>x.lang||"?"))].join(", ")}`);
 return el("span",{},`эта пара выходила ${dd(same.length?same[0].s:b.first)}`+(same.length?` (${same.length} ${pl(same.length,"файл","файла","файлов")})`:""))}
function renderFeed(root){const q=normQ(fs.q);
 const ev=ORD.slice().reverse().filter(v=>inSel(v)&&fs.k.has(v.kind)&&(!fs.win||isWin(v))&&(!q||(/^х\d+$/.test(q)?(HL[v.hook]||"").toLowerCase()===q:/^т\d+$/.test(q)?BL[v.body].toLowerCase()===q:
  v.ad.includes(q)||(v.title||"").toLowerCase().includes(q)||(v.lang||"")===q)));
 const kc=el("div",{class:"chips"},...KINDS.map((k,i)=>{const b=el("button",{class:"chip","aria-pressed":String(fs.k.has(k))},el("span",{class:"kindtag",style:`background:${KCOL[i]}`}),KSHORT[i]);
  b.onclick=()=>{fs.k.has(k)?fs.k.delete(k):fs.k.add(k);draw()};return b}));
 const inp=el("input",{type:"search",placeholder:"Т5, Х12, id объявления, заголовок, язык",value:fs.q,style:"width:280px"});
 inp.oninput=e=>{fs.q=e.target.value;draw();const i=$("#hx-view input[type=search]");i.focus();i.setSelectionRange(i.value.length,i.value.length)};
 const cb=el("input",{type:"checkbox"});cb.checked=fs.win;cb.onchange=e=>{fs.win=e.target.checked;draw()};
 root.append(el("div",{class:"bar"},kc,inp,el("label",{class:"ctl"},cb,`только ролики с охватом ≥ ${fr(gs.thr)}`),el("span",{class:"muted",style:"font-size:12px",text:`${ev.length} ${pl(ev.length,"ролик","ролика","роликов")}`})));
 const W=new Map();ev.forEach(v=>{const w=monday(v.s);if(!W.has(w))W.set(w,[]);W.get(w).push(v)});
 const box=el("div",{class:"card"});
 if(!ev.length)box.append(el("p",{class:"muted",text:"По этим условиям роликов нет."}));
 [...W].forEach(([w,vs])=>{const c=KINDS.map(k=>vs.filter(v=>v.kind===k).length);
  box.append(el("div",{class:"week"},el("h3",{},`${dd(w)} — ${dd(w+6)}`,el("span",{text:c.map((n,i)=>n?`${KSHORT[i]} ${n}`:null).filter(Boolean).join(" · ")})),
   ...vs.map(v=>el("div",{class:"ev"},el("div",{class:"muted",text:dd(v.s)}),kindTag(v.k),el("span",{class:"th"},img(v.th[0]),img(v.th_body)),
    el("div",{},el("div",{},lk("hook",v.hook)," + ",lk("body",v.body),el("span",{class:"muted",text:` · ${v.lang||"?"}`+(v.title?` · «${v.title.slice(0,50)}»`:"")})),el("div",{class:"muted"},ctx(v))),
    el("div",{class:"r"},el("div",{},fr(v.reach)," ",isWin(v)?el("span",{class:"badge win"},"≥ "+fr(gs.thr)):null),
     el("div",{class:"muted",style:"font-size:12px"},v.alive?`в показе, ${v.life} дн`:`${v.life} дн`," · ",el("a",{href:adUrl(v),target:"_blank",text:"↗"})))))))});
 root.append(box)}

// ================= Скейл
const sc={unit:"body",coh:"month"};
const UN={video:["Ролики","ролик","ролика","роликов"],body:["Тела","тело","тела","тел"],hook:["Хуки","хук","хука","хуков"]};
const F=u=>u.key?u.first:u.s;
function units(){const src=SEL?ORD.filter(inSel):ORD;return sc.unit==="video"?src:[...(SEL?mk(sc.unit,src):GG[sc.unit]).values()]}
function cohorts(U){const young=u=>!isWin(u)&&S0-F(u)<YOUNG;
 let key=u=>sc.coh==="month"?ds(F(u)).slice(0,7):ds(monday(F(u)));
 const lab=k=>k==="раньше"?"раньше*":sc.coh==="month"?MN[+k.slice(5,7)-1]+" "+k.slice(2,4)+(k<WIN.slice(0,7)?"*":""):dd(dn(k))+(dn(k)+6<W0?"*":"");
 // ранние запуски: месяцы с малым числом — в один столбец; недели до окна данных — в один столбец
 const cnt={};U.forEach(u=>{const k=key(u);cnt[k]=(cnt[k]||0)+1});const ks=Object.keys(cnt).sort();
 const fold=new Set();if(sc.coh==="week"){ks.forEach(k=>{if(dn(k)+6<W0)fold.add(k)})}else{for(const k of ks){if(cnt[k]<5&&k<WIN.slice(0,7))fold.add(k);else break}}
 const kk=u=>{const k=key(u);return fold.has(k)?"раньше":k};const C=new Map();if(fold.size)C.set("раньше",{key:"раньше",won:0,lost:0,young:0});
 ks.filter(k=>!fold.has(k)).forEach(k=>C.set(k,{key:k,won:0,lost:0,young:0}));
 U.forEach(u=>{const c=C.get(kk(u));if(isWin(u))c.won++;else if(young(u))c.young++;else c.lost++});
 return [...C.values()].map(c=>({...c,lab:lab(c.key)}))}

function niceStep(m){const raw=Math.max(1,m/4),p=10**Math.floor(Math.log10(raw));return [1,2,5,10].map(k=>k*p).find(k=>k>=raw)}
function cohortChart(cats){const svg=sv("svg",{width:"100%",height:250});const Wd=$("#hx-view").clientWidth-34||800,H=250,L=40,Rr=8,T=24,B=30;
 svg.append(sv("defs",{},null));svg.firstChild.innerHTML='<pattern id="hx-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" style="fill:var(--grid)"/><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--other);stroke-width:2"/></pattern>';
 const tot=cats.map(c=>c.won+c.lost+c.young),top=Math.max(1,...tot),st=niceStep(top),mx=Math.ceil(top/st)*st,y=v=>T+(H-T-B)*(1-v/mx);
 for(let v=0;v<=mx;v+=st){svg.append(sv("line",{x1:L,x2:Wd-Rr,y1:y(v),y2:y(v)},`stroke:${v?"var(--grid)":"var(--axis)"}`));const t=sv("text",{x:L-5,y:y(v)+4,"text-anchor":"end"});t.textContent=v;svg.append(t)}
 const bw=(Wd-L-Rr)/cats.length,w=Math.max(6,Math.min(56,bw-10));
 cats.forEach((c,i)=>{const x=L+bw*i+(bw-w)/2;let acc=0;
  [[c.won,"var(--s1)"],[c.lost,"var(--other)"],[c.young,"url(#hx-hatch)"]].forEach(([n,col])=>{if(!n)return;const h=y(acc)-y(acc+n);
   svg.append(sv("rect",{x,y:y(acc+n)+1,width:w,height:Math.max(1,h-2),rx:3},`fill:${col}`));acc+=n});
  const t=sv("text",{x:x+w/2,y:y(tot[i])-6,"text-anchor":"middle"},"fill:var(--text-primary);font-weight:600");t.textContent=pct(c.won,tot[i]);svg.append(t);
  const lx=sv("text",{x:L+bw*i+bw/2,y:H-B+15,"text-anchor":"middle"});lx.textContent=c.lab;svg.append(lx);
  const hit=sv("rect",{x:L+bw*i,y:T-20,width:bw,height:H-T-B+20},"fill:transparent");
  hit.onmousemove=e=>showTip(e,`Запуск: ${c.lab}`,[["дошли до порога",c.won,"var(--s1)"],["не дошли",c.lost,"var(--other)"],[`ещё рано (моложе ${YOUNG} дн)`,c.young,"var(--axis)"],["всего",tot[i]],["доля дошедших",pct(c.won,tot[i])],["без учёта молодых",pct(c.won,c.won+c.lost)]]);
  hit.onmouseleave=hideTip;svg.append(hit)});
 return svg}

function scatter(U){const svg=sv("svg",{width:"100%",height:300});const Wd=$("#hx-view").clientWidth-34||800,H=300,L=56,Rr=14,T=10,B=36;
 const xm=Math.max(2,...U.map(u=>u.n)),lx=n=>Math.log(n+0.5)/Math.log(xm+1),x=n=>L+14+(Wd-L-Rr-14)*(lx(n)-lx(1))/(lx(xm)-lx(1)||1);
 const ym=Math.max(1e4,...U.map(R)),y0=Math.log10(30),y1=Math.log10(ym)+0.1,y=r=>T+(H-T-B)*(1-(Math.log10(Math.max(r<100?30:r,30))-y0)/(y1-y0));
 [1e3,1e4,1e5,1e6,1e7].filter(v=>v<=ym*1.2).forEach(v=>{svg.append(sv("line",{x1:L,x2:Wd-Rr,y1:y(v),y2:y(v)},"stroke:var(--grid)"));const t=sv("text",{x:L-5,y:y(v)+4,"text-anchor":"end"});t.textContent=fr(v);svg.append(t)});
 const t0=sv("text",{x:L-5,y:y(30)+4,"text-anchor":"end"});t0.textContent="<100";svg.append(t0);
 [1,2,3,5,10,20,50,100].filter(n=>n<=xm).forEach(n=>{svg.append(sv("line",{x1:x(n),x2:x(n),y1:T,y2:H-B},"stroke:var(--grid)"));const t=sv("text",{x:x(n),y:H-B+15,"text-anchor":"middle"});t.textContent=n;svg.append(t)});
 const xl=sv("text",{x:(L+Wd)/2,y:H-4,"text-anchor":"middle"});xl.textContent=`роликов в ${sc.unit==="body"?"теле":"хуке"} (итераций)`;svg.append(xl);
 svg.append(sv("line",{x1:L,x2:Wd-Rr,y1:y(gs.thr),y2:y(gs.thr)},"stroke:var(--s1);stroke-dasharray:4 4"));
 const tl=sv("text",{x:Wd-Rr-4,y:y(gs.thr)-5,"text-anchor":"end"},"fill:var(--s1)");tl.textContent="порог "+fr(gs.thr);svg.append(tl);
 const jit=id=>(((id*9301+49297)%233280)/233280-0.5)*10;
 U.slice().sort((a,b)=>isWin(a)-isWin(b)).forEach(u=>{const c=sv("circle",{cx:x(u.n)+jit(u.id),cy:y(R(u))+jit(u.id+7)*0.4,r:4.5},`fill:${isWin(u)?"var(--s1)":"var(--other)"};stroke:var(--surface-1);stroke-width:1.5;cursor:pointer`);
  c.onmousemove=e=>showTip(e,(u.key==="body"?"Тело ":"Хук ")+u.label,[["роликов",u.n],[u.key==="body"?"хуков":"тел",u.other],["охват EU",fmt(R(u))],["живёт, дн",u.life+(u.alive?"+":"")]]);
  c.onmouseleave=hideTip;c.onclick=()=>{hideTip();go(u.key,u.id)};svg.append(c)});
 return svg}

function kpi(l,v,small,s){return el("div",{class:"kpi"},el("div",{class:"l",text:l}),el("div",{class:"v"},v,small?el("small",{text:small}):null),s?el("div",{class:"s",text:s}):null)}
function renderScale(root){const U=units(),isG=sc.unit!=="video",[UN0,u1,u2,u5]=UN[sc.unit];
 root.append(el("div",{class:"bar"},seg("Что считаем",[["body","Тела"],["hook","Хуки"],["video","Ролики"]],()=>sc.unit,v=>sc.unit=v),
  seg("Когорты запуска",[["month","месяц"],["week","неделя"]],()=>sc.coh,v=>sc.coh=v)));
 const young=u=>!isWin(u)&&S0-F(u)<YOUNG;const Wn=U.filter(isWin),Ls=U.filter(u=>!isWin(u)&&!young(u)),fresh=U.filter(u=>F(u)>=W0),fw=fresh.filter(isWin).length;
 const lifeW=med(Wn.map(u=>u.life)),lifeL=med(Ls.map(u=>u.life)),aliveW=Wn.filter(u=>u.alive).length;
 const K=[kpi(`Дошли до охвата ${fr(gs.thr)}`,pct(Wn.length,U.length),`${Wn.length} из ${U.length}`,`запущенные с ${dd(W0)}: ${pct(fw,fresh.length)} (${fw} из ${fresh.length}) · ещё рано судить: ${U.filter(young).length}`),
  kpi("Живёт победитель, медиана",lifeW==null?"—":mf(lifeW)+" дн",null,`${aliveW} из ${Wn.length} ещё в показе · у остальных ${lifeL==null?"—":mf(lifeL)+" дн"}`)];
 if(sc.unit==="body"){
  K.push(kpi("Роликов на победителя, медиана",mf(med(Wn.map(u=>u.n))),null,`у остальных ${mf(med(Ls.map(u=>u.n)))}`),
   kpi("Новых хуков на победителе, медиана",mf(med(Wn.map(u=>u.newhooks))),null,`хоть один новый хук: ${pct(Wn.filter(u=>u.newhooks).length,Wn.length)} победителей, ${pct(Ls.filter(u=>u.newhooks).length,Ls.length)} остальных`),
   kpi("Продлевали победителя, медиана",mf(med(Wn.map(u=>u.ext)))+" дн",null,`новый файл за ${RECENT} дн: ${Wn.filter(u=>S0-u.last<=RECENT).length} из ${Wn.length} победителей`))}
 else if(sc.unit==="hook"){
  K.push(kpi("Тел на хук-победителе, медиана",mf(med(Wn.map(u=>u.other))),null,`у остальных ${mf(med(Ls.map(u=>u.other)))} · перенесён хоть раз: ${pct(Wn.filter(u=>u.other>1).length,Wn.length)} победителей, ${pct(Ls.filter(u=>u.other>1).length,Ls.length)} остальных`),
   kpi("Роликов на хук-победителе, медиана",mf(med(Wn.map(u=>u.n))),null,`у остальных ${mf(med(Ls.map(u=>u.n)))}`),
   kpi("Продлевали победителя, медиана",mf(med(Wn.map(u=>u.ext)))+" дн",null,`новый файл за ${RECENT} дн: ${Wn.filter(u=>S0-u.last<=RECENT).length} из ${Wn.length} победителей`))}
 else K.push(kpi("Объявлений на ролик-победитель, медиана",mf(med(Wn.map(u=>u.ads))),null,`у остальных ${mf(med(Ls.map(u=>u.ads)))}`));
 root.append(el("div",{class:"kpis"},...K));
 const cats=cohorts(U);
 root.append(el("div",{class:"card"},el("h2",{text:`${UN0}: сколько дошло до охвата ${fr(gs.thr)}, по ${sc.coh==="month"?"месяцу":"неделе"} первого показа`}),
  el("div",{class:"legend"},el("span",{},el("i",{style:"background:var(--s1)"}),"дошли до порога"),el("span",{},el("i",{style:"background:var(--other)"}),"не дошли"),
   el("span",{},el("i",{style:"background:repeating-linear-gradient(45deg,var(--grid) 0 3px,var(--other) 3px 5px)"}),`ещё рано судить: моложе ${YOUNG} дн и порог пока не набран`)),
  cohortChart(cats),
  el("ul",{class:"notes"},el("li",{},el("b",{text:"Число над столбцом — "}),"доля дошедших среди всех запусков когорты; в подсказке — и без учёта молодых."),
   el("li",{},el("b",{text:"* — "}),`запуски до ${dd(W0)}: в выборке только те, что ещё показывались ${dd(W0)}, поэтому доля завышена.`),
   el("li",{},el("b",{text:"Охват — "}),"накопленный к дате срезу; у свежих запусков он ещё растёт."))));
 if(isG){root.append(el("div",{class:"card"},el("h2",{text:`Итерации и охват: каждая точка — ${u1}`}),
  el("div",{class:"legend"},el("span",{},el("i",{style:"background:var(--s1)"}),`охват ≥ ${fr(gs.thr)}`),el("span",{},el("i",{style:"background:var(--other)"}),"ниже порога")),
  scatter(U),el("ul",{class:"notes"},el("li",{},el("b",{text:"Клик по точке — "}),"история этого "+(sc.unit==="body"?"тела.":"хука.")),
   gs.agg==="sum"?el("li",{},el("b",{text:"Охват — сумма по роликам: "}),"больше роликов — больше охват само по себе. Переключите «лучший ролик», чтобы сравнить честнее."):null)))}
 else{const fv=U.filter(v=>v.s>=W0&&!young(v));const rows=KINDS.map((k,i)=>{const vs=fv.filter(v=>v.kind===k),w=vs.filter(isWin).length;return {i,n:vs.length,w}});
  root.append(el("div",{class:"card"},el("h2",{text:`Какой тип нового ролика чаще доходит до ${fr(gs.thr)}`}),
   el("p",{class:"muted",style:"margin:0 0 8px;font-size:12px",text:`Ролики, запущенные с ${dd(W0)} и старше ${YOUNG} дн.`}),
   ...rows.map(r=>el("div",{class:"rate"},kindTag(r.i),el("div",{class:"b"},el("i",{style:`width:${r.n?r.w/r.n*100:0}%;background:${KCOL[r.i]}`})),el("div",{class:"n",text:`${r.w} из ${r.n} · ${pct(r.w,r.n)}`})))))}
 // победители
 const top=Wn.slice().sort((a,b)=>R(b)-R(a)).slice(0,150);const tb=el("tbody");
 const H=isG?["кадр",sc.unit==="body"?"тело":"хук","первый показ","живёт, дн","роликов",sc.unit==="body"?"новых хуков":"тел","продлевали, дн","последний новый файл","охват EU","статус"]
  :["хук · тело","ролик","тип","первый показ","живёт, дн","объявлений","охват EU","статус"];
 top.forEach(u=>{let tr;if(isG){tr=el("tr",{class:"go"},el("td",{class:"th"},img(u.frame)),el("td",{},lk(u.key,u.id)),el("td",{text:dd(u.first)}),el("td",{class:"n",text:u.life+(u.alive?"+":"")}),
   el("td",{class:"n",text:u.n}),el("td",{class:"n",text:sc.unit==="body"?u.newhooks:u.other}),el("td",{class:"n",text:u.ext}),el("td",{text:dd(u.last)}),el("td",{class:"n",text:fr(R(u))}),el("td",{},liveBadge(u)));tr.onclick=()=>go(u.key,u.id)}
  else tr=el("tr",{},el("td",{class:"th"},img(u.th[0]),img(u.th_body)),el("td",{},el("a",{href:adUrl(u),target:"_blank",text:"…"+u.ad.slice(-5)+" ↗"})," ",lk("hook",u.hook)," + ",lk("body",u.body)),
   el("td",{},kindTag(u.k)),el("td",{text:dd(u.s)}),el("td",{class:"n",text:u.life+(u.alive?"+":"")}),el("td",{class:"n",text:u.ads}),el("td",{class:"n",text:fr(u.reach)}),el("td",{},liveBadge(u)));
  tb.append(tr)});
 root.append(el("div",{class:"card"},el("h2",{text:`Победители: ${Wn.length} ${pl(Wn.length,u1,u2,u5)}, по охвату`}),
  el("p",{class:"muted",style:"margin:0 0 8px;font-size:12px",text:"«+» у жизни — ещё в показе. Клик по строке или метке — история."}),
  el("table",{},el("thead",{},el("tr",{},...H.map((h,i)=>el("th",{class:i>=3&&!/статус|последний|тип|первый/.test(h)?"n":"",text:h})))),tb)))}

// ================= общий рендер
function draw(){hideTip();syncSel();
 RT.querySelectorAll(".hxtab").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.t===gs.tab)));
 $("#hx-gbar").replaceChildren(
  seg("Порог скейла (охват EU)",[[1e4,"10 тыс"],[3e4,"30 тыс"],[1e5,"100 тыс"],[3e5,"300 тыс"],[1e6,"1 млн"]],()=>gs.thr,v=>gs.thr=v),
  seg("Охват тела и хука",[["sum","сумма роликов"],["best","лучший ролик"]],()=>gs.agg,v=>gs.agg=v),
  ...(SEL?[el("span",{class:"fnote",text:`Фильтры отчёта сверху: ${SEL.size} из ${V.length} роликов. В истории неподходящие ролики бледнее.`})]:[]));
 const root=$("#hx-view");root.replaceChildren();
 ({hist:renderHist,feed:renderFeed,scale:renderScale})[gs.tab](root)}
RT.querySelectorAll(".hxtab").forEach(b=>b.onclick=()=>{gs.tab=b.dataset.t;draw()});
{const m=location.hash.match(/^#(body|hook)-(\d+)$/);if(m){hs.key=m[1];hs.id=+m[2]}}
let rz;addEventListener("resize",()=>{clearTimeout(rz);rz=setTimeout(()=>{if(gs.tab==="scale")draw()},150)});
if(EMB){const mainRender=window.render;window.render=function(){mainRender.apply(this,arguments);draw()};
 const inv={};Object.entries(HL).forEach(([id,l])=>inv[l]=["hook",+id]);Object.entries(BL).forEach(([id,l])=>inv[l]=["body",+id]);
 const tbl=document.getElementById("tbl");
 const link=()=>tbl.querySelectorAll("td").forEach(td=>{if(td.dataset.hx)return;const m=td.textContent.match(/^([ХТ]\d+)( \(не отделён\))?$/);if(!m||!inv[m[1]])return;td.dataset.hx="1";
  const [key,id]=inv[m[1]];td.append(" ",el("button",{class:"hx-open",title:"Открыть историю в блоке ниже",text:"история ↓",onclick:e=>{e.stopPropagation();go(key,id)}}))});
 if(tbl){new MutationObserver(link).observe(tbl,{childList:true,subtree:true});link()}
 const sub=document.getElementById("sub");if(sub)sub.append(el("p",{class:"lead",style:"margin-top:6px"},el("a",{href:"#hx",text:"↓ Ниже: история хука и тела, лента изменений, скейл и победители"})))}
draw();
})();</script></section>"""


def scope(css, pre="#hx"):
    """Префикс pre у каждого селектора; & и :root — сам блок; @media обрабатывается внутрь."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i = [], 0
    while True:
        j = css.find("{", i)
        if j < 0:
            break
        sel = css[i:j].strip()
        if sel.startswith("@"):
            depth, k = 1, j + 1
            while depth:
                depth += {"{": 1, "}": -1}.get(css[k], 0)
                k += 1
            out.append(sel + "{" + scope(css[j + 1:k - 1], pre) + "}")
        else:
            k = css.index("}", j) + 1
            sels = [x.strip() for x in sel.split(",")]
            out.append(",".join(pre if x in ("&", ":root") else f"{pre} {x}" for x in sels) + css[j:k])
        i = k
    return "\n".join(out)


def block(D, win, main, head):
    data = json.dumps(D, ensure_ascii=False, default=str).replace("</", "<\\/")
    b = (BLOCK.replace("__CSS__", scope(CSS)).replace("__GCSS__", GLOBAL_CSS).replace("__HEAD__", head)
         .replace("__WIN__", win).replace("__MAIN__", main))
    return b.replace("__DATA__", data)


def write_standalone(D, out, title, win, main):
    open(out, "w").write(SHELL.replace("__TITLE__", title).replace("__BLOCK__", block(D, win, main, f"История хуков и тел — {title}")))


def write_combined(src, D, out, win):
    """Основной отчёт без изменений + блок истории в конце страницы. Исходный файл не трогаем."""
    html = open(src).read()
    if html.count("</body>") != 1:
        raise SystemExit(f"в {src} не один </body>")
    html = re.sub(r"<title>(.*?)</title>", r"<title>\1 + история и скейл</title>", html, count=1)
    head = "Дополнительно: история хука и тела, лента изменений, скейл"
    open(out, "w").write(html.replace("</body>", block(D, win, "", head) + "</body>"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/reports/hooks_wos_ios.html", help="hooks_*.html или JSON из hooks_report.py --json")
    ap.add_argument("--out", default="data/reports/history_wos_ios.html")
    ap.add_argument("--title", default="Whiteout Survival, iOS")
    ap.add_argument("--combined", default="", help="куда записать основной отчёт + блок (по умолчанию hooks_plus_*.html рядом; - не писать)")
    ap.add_argument("--window-start", default="2026-11-01", help="с какой даты в выборке объявления (окно сбора)")
    a = ap.parse_args()
    D = load(a.src)
    main = os.path.relpath(a.src, os.path.dirname(a.out)) if a.src.endswith(".html") else ""
    write_standalone(D, a.out, a.title, a.window_start, main)
    print(f"{len(D['videos'])} роликов → {a.out}")
    if a.src.endswith(".html") and a.combined != "-":
        name = os.path.basename(a.src)
        comb = a.combined or os.path.join(os.path.dirname(a.src), name.replace("hooks_", "hooks_plus_", 1) if name.startswith("hooks_") else "plus_" + name)
        assert os.path.abspath(comb) != os.path.abspath(a.src), "объединённый отчёт не должен перезаписать исходный"
        write_combined(a.src, D, comb, a.window_start)
        print(f"основной отчёт + блок → {comb}")
