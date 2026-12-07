"""Уровень проекта: тела и хуки считаются один раз по роликам iOS и Android вместе, платформа — разбивка.

Зачем: один и тот же ролик крутят на обеих платформах, часто в разных файлах (другая концовка со значком стора).
При раздельных прогонах одно тело получает два номера и в проекте выглядит как два креатива. Здесь ролики обеих
платформ сводятся в один набор, тела и хуки ищутся по кадрам (bodies.py, hooks_report.py), а охват, объявления и
даты запуска раскладываются по платформам. Объявление относится ровно к одной платформе (ad_app), поэтому
iOS + Android = итог без двойного счёта.

    python project_report.py --app royal_kingdom              # всё по порядку
    python project_report.py --app royal_kingdom --steps platforms

Шаги:
  merge      общий список роликов и общие эмбеддинги из готовых прогонов по платформам (без пересчёта)
  bodies     общие тела и границы хуков по всему набору
  lang       язык ролика (из кэша data/lang; недостающие ролики считаются заново — долго)
  hooks      отчёт по хукам и телам на весь проект: hooks_<приложение>_both.html
  platforms  разбивка тел и хуков по платформам: platforms_<приложение>.html

Перед запуском по каждой платформе должны быть готовы шаги manifest, frames, embed из run.py.
Файлы прогона называются «<приложение>_both».
"""
import argparse
import collections
import datetime as dt
import json
import os
import subprocess
import sys

import duckdb
import numpy as np

import config

STEPS = ["merge", "bodies", "lang", "hooks", "platforms"]
MODELS = ("sscd", "dinov3_s16")
PLATFORM = {"ios": "iOS", "android": "Android"}
R = "data/reports"


def paths(app):
    tag = f"{app['slug']}_both"
    return dict(tag=tag, man=f"{R}/{tag}_all.json", emb=f"data/embeddings/{tag}", pairs=f"{R}/pairs_{tag}.json",
                lang=f"{R}/lang_{tag}.json", hooks=f"{R}/hooks_{tag}.html", data=f"{R}/hooks_{tag}.json",
                out=f"{R}/platforms_{app['slug']}.html")


def merge(app, P):
    """Общий манифест (ролик = md5, объявления обеих платформ) и общие эмбеддинги (кадры ролика берутся один раз)."""
    vids, seen = {}, set()
    parts = {k: [] for k in MODELS}
    for p in app["platforms"]:
        tag = f"{app['slug']}_{p}"
        man = f"{R}/{tag}_all.json"
        need = [man] + [f"data/embeddings/{tag}/{k}.npz" for k in MODELS]
        miss = [f for f in need if not os.path.exists(f)]
        if miss:
            raise SystemExit(f"нет файлов платформы {p}: {', '.join(miss)} — сначала run.py --app {app['slug']} "
                             f"--platform {p} --steps manifest,frames,embed")
        here = set()
        for v in json.load(open(man)):
            here.add(v["md5"])
            if v["md5"] in vids:
                o = vids[v["md5"]]
                o["ads"] = sorted(set(o["ads"]) | set(v["ads"]))
                o["dur"] = max(o["dur"] or 0, v["dur"] or 0)
            else:
                vids[v["md5"]] = dict(v)
        for k in MODELS:
            z = np.load(f"data/embeddings/{tag}/{k}.npz")
            keep = np.isin(z["md5"], list(here - seen))
            parts[k].append({f: z[f][keep] for f in ("emb", "md5", "seg", "idx")})
        seen |= here
    V = [vids[m] for m in sorted(vids)]
    os.makedirs(P["emb"], exist_ok=True)
    json.dump(V, open(P["man"], "w"), ensure_ascii=False)
    for k in MODELS:
        z = {f: np.concatenate([x[f] for x in parts[k]]) for f in ("emb", "md5", "seg", "idx")}
        lost = set(vids) - set(z["md5"])
        if lost:
            raise SystemExit(f"{k}: нет кадров у {len(lost)} роликов — шаг embed по платформам не закончен")
        np.savez(f"{P['emb']}/{k}.npz", **z)
    print(f"{P['man']}: {len(V)} уникальных роликов, объявлений {sum(len(v['ads']) for v in V)}")


def labels(videos, key, prefix):
    """Подписи групп как в hooks_report.py: Х1.., Т1.. по убыванию числа роликов."""
    c = collections.Counter(v[key] for v in videos if v[key] is not None)
    return {g: f"{prefix}{n + 1}" for n, g in enumerate(sorted(c, key=lambda g: (-c[g], g)))}


def ad_rows(con, app_name, ids):
    """Объявления роликов: платформа, даты, охват. Платформа — из ad_app, одна на объявление."""
    con.execute("CREATE TEMP TABLE want(id VARCHAR)")
    con.executemany("INSERT INTO want VALUES (?)", [(i,) for i in ids])
    rows = con.execute("""
        SELECT a.id, p.platform, a.ad_delivery_start_time::date, a.ad_delivery_stop_time::date,
               coalesce(a.eu_total_reach, 0)
        FROM want w JOIN ads a ON a.id = w.id JOIN ad_app p ON p.id = a.id AND p.app = ?""", [app_name]).fetchall()
    return {r[0]: dict(platform=r[1], start=r[2], stop=r[3], reach=r[4]) for r in rows}


def outside(con, app_name, ids):
    """Объявления приложения, которые в разбивку не попали: без платформы или без скачанного ролика."""
    # ads — объявления официальной страницы, ads_search — найденные по названию игры на других страницах
    rows = con.execute("""
        WITH u AS (SELECT id, eu_total_reach r FROM ads UNION ALL SELECT id, eu_total_reach FROM ads_search)
        SELECT p.id, p.platform, coalesce(max(u.r), 0) FROM ad_app p JOIN u ON u.id = p.id
        WHERE p.app = ? GROUP BY ALL""", [app_name]).fetchall()
    out = collections.defaultdict(lambda: [0, 0])
    for i, plat, reach in rows:
        if i not in ids:
            k = plat if plat in PLATFORM else "unknown"
            out[k][0] += 1
            out[k][1] += reach
    return {k: dict(ads=v[0], reach=v[1]) for k, v in out.items()}


def build(app, P, dbp):
    D = json.load(open(P["data"]))
    V = json.load(open(P["man"]))
    con = duckdb.connect(dbp, read_only=True)
    snap = dt.date.fromisoformat(D["snap"])
    ids = {a for v in V for a in v["ads"]}
    ads = ad_rows(con, app["name"], ids)
    plats = [p for p in app["platforms"] if p in PLATFORM]

    def stat(ad_ids):
        """Сводка по набору объявлений одной платформы."""
        rs = [ads[a] for a in ad_ids]
        if not rs:
            return None
        days = sum(((r["stop"] or snap) - r["start"]).days + 1 for r in rs)
        reach = sum(r["reach"] for r in rs)
        return dict(ads=len(rs), reach=reach, days=days, pace=round(reach / max(days, 1)),
                    active=sum(r["stop"] is None for r in rs), first=str(min(r["start"] for r in rs)))

    # ролик -> объявления по платформам
    per_video = []
    for v in D["videos"]:
        by = collections.defaultdict(list)
        for a in V[v["i"]]["ads"]:
            if a in ads and ads[a]["platform"] in PLATFORM:
                by[ads[a]["platform"]].append(a)
        per_video.append(by)

    def groups(key, prefix, thumb):
        lab = labels(D["videos"], key, prefix)
        other = "hook" if key == "body" else "body"
        out = []
        for g, name in lab.items():
            vs = [v for v in D["videos"] if v[key] == g]
            row = dict(id=name, n=len(vs), other=len({v[other] for v in vs if v[other] is not None}),
                       langs=sorted({v["lang"] for v in vs if v.get("lang")}),
                       same_file=sum(len(per_video[v["i"]]) > 1 for v in vs))
            for p in plats:
                s = stat([a for v in vs for a in per_video[v["i"]].get(p, [])])
                if s:
                    s["videos"] = sum(p in per_video[v["i"]] for v in vs)
                row[p] = s
            have = [p for p in plats if row[p]]
            if not have:
                continue
            row["cls"] = "both" if len(have) > 1 else have[0]
            top = max(vs, key=lambda v: v["reach"])
            row["th"] = thumb(top)
            row["ad"] = top["ad"]
            out.append(row)
        return out

    total = {p: stat([a for by in per_video for a in by.get(p, [])]) for p in plats}
    check = dict(manifest_ads=len(ids), counted=sum(t["ads"] for t in total.values() if t),
                 reach_all=sum(r["reach"] for r in ads.values()),
                 reach_counted=sum(t["reach"] for t in total.values() if t))
    return dict(snap=D["snap"], platforms=plats, names={p: PLATFORM[p] for p in plats}, videos=len(D["videos"]),
                total=total, check=check, outside=outside(con, app["name"], ids),
                bodies=groups("body", "Т", lambda v: v["th_body"]),
                hooks=groups("hook", "Х", lambda v: v["th"][0]))


PAGE = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Платформы — __TITLE__</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--grid:#e7e7e7;--border:rgba(11,11,11,.10);
--ios:#257de0;--android:#00b894;--both:#6a4ce2;--chip:#eef3fb;--critical:#dc3c3d;--good:#0aac23}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--border:rgba(255,255,255,.10);
--ios:#338ced;--android:#00a888;--both:#9887ef;--chip:#22262d}}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.wrap{max-width:1400px;margin:0 auto;padding:20px}
h1{font-size:22px;margin:0 0 4px}
.lead{margin:0;color:var(--text-secondary);max-width:1000px}
.how{margin-top:4px;color:var(--text-secondary);font-size:13px}.how summary{cursor:pointer;color:var(--ios);width:max-content}
.how ul{margin:6px 0 0;padding-left:18px;max-width:900px}.how li{margin:2px 0}.how b{color:var(--text-primary);font-weight:600}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin:12px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:12px 0}
.kpi{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:10px 14px}
.kpi .v{font-size:24px;font-weight:600}.kpi .l{color:var(--text-secondary);font-size:12px}
.check{font-size:13px}.check.ok b{color:var(--good)}.check.bad b{color:var(--critical)}
.bar{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.tabs{display:flex;gap:6px}.tab{border:0;background:none;color:var(--text-secondary);font:inherit;font-weight:600;padding:6px 10px;border-bottom:2px solid transparent;cursor:pointer}
.tab[aria-selected=true]{color:var(--text-primary);border-color:var(--ios)}
.chips{display:flex;flex-wrap:wrap;gap:4px}
.chip{border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);border-radius:14px;padding:2px 10px;cursor:pointer;font:inherit;font-size:13px}
.chip[aria-pressed=true]{background:var(--chip);border-color:var(--ios);font-weight:600}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:middle;white-space:nowrap}
th{font-size:12px;color:var(--text-secondary);font-weight:600;cursor:pointer}
th.asc:after{content:" ↑"}th.desc:after{content:" ↓"}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
td img{height:64px;border-radius:3px;display:block}
.badge{display:inline-flex;align-items:center;gap:5px}.badge i{width:9px;height:9px;border-radius:50%;display:inline-block}
.split{display:flex;width:120px;height:10px;border-radius:3px;overflow:hidden;background:var(--grid)}
.split i{display:block;height:100%}
.muted{color:var(--text-secondary)} a{color:var(--ios)}
.dot{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px}
</style></head><body class="viz-root"><div class="wrap">
<h1>Тела и хуки по платформам — __TITLE__</h1>
<div id="sub"></div>
<div class="kpis" id="kpis"></div>
<div class="card check" id="check"></div>
<div class="card">
 <div class="bar"><div class="tabs" role="tablist"><button class="tab" role="tab" data-t="bodies" aria-selected="true">Тела</button><button class="tab" role="tab" data-t="hooks" aria-selected="false">Хуки</button></div>
  <div class="chips" id="f-cls"></div></div>
 <div class="scroll" id="tbl"></div>
</div>
</div>
<script>
const D = __DATA__;
const P = D.platforms, NM = D.names;
const el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else e.setAttribute(k,v)}for(const x of c)if(x!=null)e.append(x);return e};
const fmt=n=>n==null?"—":Math.round(n).toLocaleString("ru-RU");
const mln=n=>n==null?"—":n>=1e6?(n/1e6).toFixed(2).replace(".",",")+" млн":n>=1e3?(n/1e3).toFixed(0)+" тыс":String(n);
const pct=(a,b)=>b?Math.round(100*a/b)+"%":"—";
const CLS={both:"обе платформы"};P.forEach(p=>CLS[p]="только "+NM[p]);
const CCOL={both:"var(--both)",ios:"var(--ios)",android:"var(--android)"};
const st={tab:"bodies",cls:"all",sort:"reach",dir:-1};
const val=(r,p,f)=>r[p]?r[p][f]:null;
const reach=r=>P.reduce((a,p)=>a+(val(r,p,"reach")||0),0);

document.getElementById("sub").replaceChildren(
 el("p",{class:"lead",text:`Срез на ${D.snap} · ${D.videos} роликов (файлов) обеих платформ в одном наборе · охват — EU, сумма по объявлениям`}),
 el("details",{class:"how"},el("summary",{text:"Как считается"}),el("ul",{},...[
  ["Тело и хук","ищутся один раз по роликам всех платформ вместе, по кадрам. Один ролик в разных файлах (например, с другой концовкой) попадает в одно тело."],
  ["Платформа","у объявления она одна — по ссылке на стор. Ролик относится к платформе, если на ней есть хотя бы одно его объявление."],
  ["Охват","сумма охвата EU по объявлениям платформы. Это не уникальные люди: аудитории объявлений пересекаются."],
  ["Темп","охват EU на день показа: охват объявлений платформы, делённый на сумму дней их показа. Годится для сравнения платформ, сырая сумма — нет."],
  ["Первый показ","самая ранняя дата начала показа среди объявлений платформы. Разница показывает, где креатив запустили раньше."],
  ["Тот же файл","сколько роликов группы крутится на обеих платформах одним и тем же файлом."]
 ].map(([t,d])=>el("li",{},el("b",{text:t+" — "}),d)))));

function kpis(){const rows=D.bodies,tot=rows.reduce((a,r)=>a+reach(r),0);const k=[];
 for(const c of ["both",...P]){const rs=rows.filter(r=>r.cls===c),rc=rs.reduce((a,r)=>a+reach(r),0);
  k.push([`${rs.length}`,`тел: ${CLS[c]} · ${pct(rc,tot)} охвата`,CCOL[c]])}
 for(const p of P){const t=D.total[p];if(t)k.push([mln(t.reach),`охват ${NM[p]} · ${fmt(t.ads)} объявлений · темп ${fmt(t.pace)}/день`,CCOL[p]])}
 document.getElementById("kpis").replaceChildren(...k.map(([v,l,c])=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l"},el("i",{class:"dot",style:`background:${c}`}),l))))}

function check(){const c=D.check,ok=c.manifest_ads===c.counted&&c.reach_all===c.reach_counted;const box=document.getElementById("check");
 box.className="card check "+(ok?"ok":"bad");
 const parts=[el("b",{text:ok?"Сумма сходится. ":"Сумма не сходится. "}),
  `Объявлений с роликом: ${fmt(c.manifest_ads)}, разложено по платформам: ${fmt(c.counted)}. Охват: ${mln(c.reach_all)} и ${mln(c.reach_counted)}.`];
 const o=D.outside,names={unknown:"без платформы",ios:"iOS без скачанного ролика",android:"Android без скачанного ролика"};
 const out=Object.keys(o).map(k=>`${names[k]} — ${fmt(o[k].ads)} объявлений, охват ${mln(o[k].reach)}`);
 if(out.length)parts.push(el("div",{class:"muted",text:"Не вошли в разбивку: "+out.join("; ")+"."}));
 box.replaceChildren(...parts)}

function cols(){const other=st.tab==="bodies"?"Хуков":"Тел";
 const c=[{k:"id",t:st.tab==="bodies"?"Тело":"Хук",f:r=>parseInt(r.id.slice(1)),cell:r=>el("td",{},el("b",{text:r.id}))},
  {k:"th",t:"Кадр",cell:r=>el("td",{},el("a",{href:"https://www.facebook.com/ads/library/?id="+encodeURIComponent(r.ad),target:"_blank",rel:"noopener"},el("img",{src:r.th,loading:"lazy",alt:""})))},
  {k:"cls",t:"Где крутится",f:r=>r.cls,cell:r=>el("td",{},el("span",{class:"badge"},el("i",{style:`background:${CCOL[r.cls]}`}),CLS[r.cls]))},
  {k:"n",t:"Роликов",n:1,f:r=>r.n,cell:r=>el("td",{class:"n",text:fmt(r.n)})},
  {k:"same",t:"Тот же файл",n:1,f:r=>r.same_file,cell:r=>el("td",{class:"n",text:r.same_file?fmt(r.same_file):"—"})},
  {k:"other",t:other,n:1,f:r=>r.other,cell:r=>el("td",{class:"n",text:fmt(r.other)})}];
 for(const p of P)c.push({k:"v_"+p,t:"Роликов "+NM[p],n:1,f:r=>val(r,p,"videos"),cell:r=>el("td",{class:"n",text:fmt(val(r,p,"videos"))})});
 for(const p of P)c.push({k:"a_"+p,t:"Объявл. "+NM[p],n:1,f:r=>val(r,p,"ads"),cell:r=>el("td",{class:"n",text:fmt(val(r,p,"ads"))})});
 for(const p of P)c.push({k:"r_"+p,t:"Охват "+NM[p],n:1,f:r=>val(r,p,"reach"),cell:r=>el("td",{class:"n",text:mln(val(r,p,"reach"))})});
 c.push({k:"reach",t:"Охват всего",n:1,f:reach,cell:r=>el("td",{class:"n",text:mln(reach(r))})});
 c.push({k:"split",t:"Доля платформ",f:r=>(val(r,P[0],"reach")||0)/Math.max(1,reach(r)),cell:r=>{const t=Math.max(1,reach(r));
  return el("td",{title:P.map(p=>`${NM[p]} ${pct(val(r,p,"reach")||0,t)}`).join(" · ")},el("div",{class:"split"},...P.map(p=>el("i",{style:`width:${100*(val(r,p,"reach")||0)/t}%;background:${CCOL[p]}`}))))}});
 for(const p of P)c.push({k:"p_"+p,t:"Темп "+NM[p],n:1,f:r=>val(r,p,"pace"),cell:r=>el("td",{class:"n",text:fmt(val(r,p,"pace"))})});
 for(const p of P)c.push({k:"f_"+p,t:"Первый показ "+NM[p],f:r=>val(r,p,"first"),cell:r=>el("td",{text:val(r,p,"first")||"—"})});
 if(P.length===2)c.push({k:"lag",t:"Кто раньше",f:r=>lag(r),cell:r=>{const d=lag(r);return el("td",{class:d==null?"muted":"",text:d==null?"—":d===0?"в один день":`${NM[d<0?P[0]:P[1]]} на ${Math.abs(d)} дн`})}});
 c.push({k:"langs",t:"Языки",f:r=>r.langs.length,cell:r=>el("td",{class:"muted",text:r.langs.join(", ")})});
 return c}
function lag(r){const a=val(r,P[0],"first"),b=val(r,P[1],"first");return a&&b?Math.round((new Date(a)-new Date(b))/864e5):null}

function render(){document.querySelectorAll(".tab").forEach(b=>b.setAttribute("aria-selected",b.dataset.t===st.tab));
 const all=D[st.tab];const opts=[["all","все"],["both",CLS.both],...P.map(p=>[p,CLS[p]])];
 document.getElementById("f-cls").replaceChildren(...opts.map(([k,t])=>{const n=k==="all"?all.length:all.filter(r=>r.cls===k).length;
  const b=el("button",{class:"chip","aria-pressed":String(st.cls===k),text:`${t} · ${n}`});b.onclick=()=>{st.cls=k;render()};return b}));
 const C=cols(),sc=C.find(c=>c.k===st.sort)||C.find(c=>c.k==="reach");
 const rows=all.filter(r=>st.cls==="all"||r.cls===st.cls).sort((a,b)=>{const x=sc.f(a),y=sc.f(b);
  if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;return (x<y?-1:x>y?1:0)*st.dir});
 const head=el("tr",{},...C.map(c=>{const th=el("th",{class:(c.n?"n ":"")+(c.k===sc.k?(st.dir>0?"asc":"desc"):""),text:c.t});
  if(c.f)th.onclick=()=>{st.dir=st.sort===c.k?-st.dir:-1;st.sort=c.k;render()};return th}));
 document.getElementById("tbl").replaceChildren(el("table",{},el("thead",{},head),el("tbody",{},...rows.map(r=>el("tr",{},...C.map(c=>c.cell(r)))))))}
document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{st.tab=b.dataset.t;render()});
kpis();check();render();
</script></body></html>
"""


def write_platforms(app, P, dbp):
    D = build(app, P, dbp)
    title = f"{app['name']}, " + " + ".join(D["names"][p] for p in D["platforms"])
    data = json.dumps(D, ensure_ascii=False, default=str).replace("</", "<\\/")
    open(P["out"], "w").write(PAGE.replace("__TITLE__", title).replace("__DATA__", data))
    c = D["check"]
    ok = c["manifest_ads"] == c["counted"] and c["reach_all"] == c["reach_counted"]
    print(f"роликов {D['videos']}, тел {len(D['bodies'])}, хуков {len(D['hooks'])}")
    for cls in ("both", *D["platforms"]):
        rs = [r for r in D["bodies"] if r["cls"] == cls]
        reach = sum(r[p]["reach"] for r in rs for p in D["platforms"] if r[p])
        print(f"  тела «{cls}»: {len(rs)}, охват {reach / 1e6:.2f} млн")
    print(f"проверка суммы: объявлений {c['manifest_ads']} = {c['counted']}, охват {c['reach_all']} = {c['reach_counted']}"
          f" — {'сходится' if ok else 'НЕ СХОДИТСЯ'}")
    print(P["out"])
    if not ok:
        raise SystemExit("сумма по платформам не равна итогу — у части объявлений роликов нет платформы в ad_app")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", required=True, help="короткое имя из projects.toml")
    ap.add_argument("--steps", help="только эти шаги, через запятую")
    ap.add_argument("--db", default=os.getenv("DB_PATH", "data/adlib.duckdb"))
    a = ap.parse_args()
    app = config.app(a.app)
    if len(app["platforms"]) < 2:
        raise SystemExit(f"у приложения {a.app} в projects.toml одна платформа — сводить нечего")
    P = paths(app)
    steps = a.steps.split(",") if a.steps else STEPS
    bad = [s for s in steps if s not in STEPS]
    if bad:
        raise SystemExit(f"нет такого шага: {', '.join(bad)}. Есть: {', '.join(STEPS)}")
    title = f"{app['name']}, " + " + ".join(PLATFORM[p] for p in app["platforms"])
    brand = ["--brand", ",".join(app["brand"])] if app["brand"] else []
    cmds = {
        "bodies": ["bodies.py", "--manifest", P["man"], "--emb-dir", P["emb"], "--db", a.db,
                   "--out", f"{R}/bodies_{P['tag']}.md", "--pairs", P["pairs"]],
        "lang": ["lang.py", "--manifest", P["man"], "--pairs", P["pairs"], "--out", P["lang"], *brand],
        "hooks": ["hooks_report.py", "--manifest", P["man"], "--emb-dir", P["emb"], "--pairs", P["pairs"],
                  "--lang", P["lang"], "--db", a.db, "--out", P["hooks"], "--json", P["data"], "--title", title,
                  "--countries", ",".join(app["countries"]),
                  *(["--window-start", app["date_min"]] if app["date_min"] else [])],
    }
    for s in steps:
        print(f"\n=== {s}", flush=True)
        if s == "merge":
            merge(app, P)
        elif s == "platforms":
            write_platforms(app, P, a.db)
        elif subprocess.run([sys.executable, *cmds[s]]).returncode:
            raise SystemExit(f"шаг {s} завершился с ошибкой — остальные не запускались")


if __name__ == "__main__":
    main()
