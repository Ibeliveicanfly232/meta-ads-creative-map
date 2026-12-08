"""Interactive report on hooks and bodies: which hooks are being iterated now, which stopped, what is launched new.

A video's hook is the frames before its body starts (boundary from bodies.py, relative to the body center).
Videos with the same hook are found by the first seconds of the hook: near-identical frames (SSCD >= HOOK_THR)
with a near-zero shift, since a hook always sits at the start. Hook groups are built as a star, like bodies
(bodies.star_clusters).

A video that shares its body with no other video is a singleton: its start (first OPEN_S s) counts as the hook,
because there is nothing to separate the hook from the body with.

A new video (by the first-shown date of its ads) falls into one of these cases. The kind values are data keys
shared with other scripts and stay in Russian:
- "новое тело" (new body): this body did not exist before (singletons included);
- "новый хук на старом теле" (new hook on an old body);
- "перенос хука на другое тело" (hook move): the hook was already on another body (the body is new or old);
- "перезапуск" / "локализация" (relaunch / localization): this hook + body pair already existed
  (localization if the video language is new for it).

    python hooks_report.py --manifest data/reports/wos_ios_all.json --emb-dir data/embeddings/wos_ios \
        --pairs data/reports/pairs_wos_ios.json --lang data/reports/lang_wos_ios.json \
        --out data/reports/hooks_wos_ios.html
"""
import argparse
import collections
import datetime as dt
import json
import os
import statistics

import duckdb
import numpy as np

import align
import bodies
import i18n

HOOK_THR = 0.75      # SSCD "near-identical frame", same as the strict body threshold
HOOK_WIN = 4.0       # compare the first seconds of the hook (at most)
HOOK_SHIFT = 1.0     # allowed shift: the hook may be trimmed by 0.5-1 s
HOOK_SHARE = 0.6     # share of window frames with a match on the diagonal (both directions)
MIN_HOOK_FR = 3      # hooks shorter than 1.5 s are not compared
T1_EUROPE = set("GB DE FR IT ES NL SE NO DK FI CH AT BE IE".split())
OPEN_S = 3.0         # for singletons the "hook" is the first 3 s
RECENT_D = 14        # "iterating now": a new video with this hook in the last 14 days


def video_info(V, dbp):
    con = duckdb.connect(dbp, read_only=True)
    snap = con.execute("SELECT max(ad_delivery_stop_time)::date FROM ads").fetchone()[0]
    # ad countries (table ad_country). Meta gives no US reach, only whether the ad was shown there
    cc = collections.defaultdict(set)
    try:
        for i, c in con.execute("SELECT id, country FROM ad_country").fetchall():
            cc[i].add(c)
    except duckdb.Error:  # no table yet: collection ran before it was added
        pass
    out = []
    for v in V:
        sets = [cc[a] for a in v["ads"] if a in cc]
        us_ads = sum("US" in s for s in sets)
        geo = None if not sets else "us+eu" if us_ads and any(s & T1_EUROPE for s in sets) else "us" if us_ads else "eu"
        rows = [con.execute("""SELECT ad_delivery_start_time::date, ad_delivery_stop_time::date,
                coalesce(json_extract_string(languages,'$[0]'), '?'), coalesce(eu_total_reach, 0),
                trim(json_extract_string(link_titles,'$[0]'))
                FROM ads WHERE id = ?""", [a]).fetchone() for a in v["ads"]]
        rows = [r for r in rows if r]
        days = [((r[1] or snap) - r[0]).days + 1 for r in rows]
        out.append(dict(start=min(r[0] for r in rows), last_stop=None if any(r[1] is None for r in rows)
                        else max(r[1] for r in rows), active=sum(r[1] is None for r in rows), ads=len(rows),
                        reach=sum(r[3] for r in rows), ad_lang=collections.Counter(r[2] for r in rows).most_common(1)[0][0],
                        days=statistics.mean(days), title=rows[0][4] or "", geo=geo, us_ads=us_ads,
                        iv=[[str(r[0]), str(r[1]) if r[1] else None] for r in rows]))
    return out, snap


def body_and_hook_bounds(n, pj):
    """Body of each video (body index or None) and where the body starts in the video relative to the center."""
    E = {}
    for p in pj["pairs"]:
        E[(p["x"], p["y"])] = p["start_a"], p["start_b"]
        E[(p["y"], p["x"])] = p["start_b"], p["start_a"]
    body_of, hook_end = {}, {}
    for k, b in enumerate(pj["bodies"]):
        c = b["center"]
        body_of[c] = k
        for m in b["members"]:
            body_of[m] = k
            sa, sb = E[(m, c)]
            hook_end[m] = sa
            hook_end[c] = min(hook_end.get(c, 99.0), sb)
    return body_of, hook_end


def hook_groups(V, emb_dir, windows, start):
    """Groups of videos with the same hook. windows: {i: hook window length, s}."""
    E, md, t = align.load(emb_dir, "sscd")
    idx = {}
    rows, owner, tt = [], [], []
    for i, w in windows.items():
        sel = np.where((md == V[i]["md5"]) & (t < min(w, HOOK_WIN) + HOOK_SHIFT))[0]
        rows += list(sel)
        owner += [i] * len(sel)
        tt += list(t[sel])
    F = E[rows]
    owner, tt = np.array(owner), np.array(tt)
    S = F @ F.T
    for i in windows:
        idx[i] = np.where(owner == i)[0]

    def covered(a, b):
        ra, rb = idx[a], idx[b]
        wa = ra[tt[ra] < min(windows[a], HOOK_WIN)]
        if len(wa) < MIN_HOOK_FR:
            return 0.0
        ok = (S[np.ix_(wa, rb)] >= HOOK_THR) & (np.abs(tt[wa][:, None] - tt[rb][None, :]) <= HOOK_SHIFT)
        return ok.any(1).mean()

    ids = list(windows)
    # fast preselection: at least one near-identical frame at the start
    hit = S >= HOOK_THR
    edges = []
    for x_ in range(len(ids)):
        a = ids[x_]
        cand = set(owner[hit[idx[a]].any(0)]) - {a}
        for b in cand:
            if b <= a:
                continue
            if covered(a, b) >= HOOK_SHARE and covered(b, a) >= HOOK_SHARE:
                edges.append((a, b))
    return bodies.star_clusters(len(V), edges, start), edges


def build(V, emb_dir, pj, dbp, lang_path, win=None, countries=None):
    n = len(V)
    info, snap = video_info(V, dbp)
    vl = bodies.load_lang(lang_path)
    body_of, hook_end = body_and_hook_bounds(n, pj)
    start = lambda i: info[i]["start"]

    # hook window: for videos in a body, up to the body start (if there is a hook); for singletons, the first OPEN_S s
    windows = {}
    for i in range(n):
        if i in body_of:
            if hook_end.get(i, 0) > align.NO_HOOK_S:
                windows[i] = hook_end[i]
        else:
            windows[i] = OPEN_S
    hg, hedges = hook_groups(V, emb_dir, windows, start)
    hook_of = {}
    for k, g in enumerate(hg):
        for i in (g["center"], *g["members"]):
            hook_of[i] = k
    # singleton hooks get their own groups
    for i in windows:
        if i not in hook_of:
            hook_of[i] = len(hg)
            hg.append(dict(center=i, members=[]))
    nb = len(pj["bodies"])
    for i in range(n):           # body singletons get their own bodies
        if i not in body_of:
            body_of[i] = nb
            nb += 1

    def vlang(i):
        s = vl.get(V[i]["md5"], {})
        return s["lang"] if s.get("lang") else info[i]["ad_lang"]

    def hook_lang(i):
        s = vl.get(V[i]["md5"], {})
        return bodies.top(s.get("hook_speech")) or bodies.top(s.get("hook_text")) or None

    # kind of a new video by first launch date (ties broken by index); the values are data keys, keep them in Russian
    order = sorted(range(n), key=lambda i: (info[i]["start"], i))
    seen_body, seen_hook, seen_pair = set(), set(), collections.defaultdict(set)
    kind = {}
    for i in order:
        b, h = body_of[i], hook_of.get(i)
        in_body = i in hook_end or b < len(pj["bodies"])
        if h is not None and h in seen_hook and (b, h) not in seen_pair:
            kind[i] = "перенос хука на другое тело"
        elif b not in seen_body:
            kind[i] = "новое тело"
        elif h is not None and h not in seen_hook:
            kind[i] = "новый хук на старом теле"
        else:
            kind[i] = "локализация" if vlang(i) not in seen_pair[(b, h)] else "перезапуск"
        seen_body.add(b)
        if h is not None:
            seen_hook.add(h)
        seen_pair[(b, h)].add(vlang(i))

    def thumb(i, t):
        k = int(round(t / 0.5)) + 1
        return f"../frames/{V[i]['md5']}/h_{min(k, 60):03d}.jpg"

    videos = []
    for i in range(n):
        he = hook_end.get(i) if i in hook_end else (OPEN_S if i in windows else 0.0)
        has_hook = i in windows
        videos.append(dict(
            i=i, ad=V[i]["ads"][0], ads=info[i]["ads"], start=str(info[i]["start"]),
            stop=str(info[i]["last_stop"]) if info[i]["last_stop"] else None, active=info[i]["active"],
            reach=info[i]["reach"], days=round(info[i]["days"], 1), dur=V[i]["dur"], iv=info[i]["iv"],
            lang=vlang(i), ad_lang=info[i]["ad_lang"], hook_lang=hook_lang(i),
            voice=vl.get(V[i]["md5"], {}).get("speech_s", 0) >= 3 if vl else None,
            body=body_of[i], hook=hook_of.get(i), hook_s=round(he, 1) if has_hook else 0.0,
            hook_known=i in hook_end, kind=kind[i], title=info[i]["title"][:80],
            geo=info[i]["geo"], us_ads=info[i]["us_ads"],
            th=[thumb(i, 0), thumb(i, min(he, 30) / 2 if has_hook else 1), thumb(i, min(he, 29.5) if has_hook else 3)],
            th_body=thumb(i, min(he, 29.5) + 2 if has_hook else 6)))
    # the "in US" column is shown only if the US share tells bodies apart: among the 20 largest by reach it
    # differs by at least 30 points. Otherwise (80% everywhere or 0 everywhere) it says nothing and only the filter stays
    by = collections.defaultdict(lambda: [0, 0, 0])
    for v in videos:
        by[v["body"]][0] += v["ads"]
        by[v["body"]][1] += v["us_ads"]
        by[v["body"]][2] += v["reach"]
    share = [u / a for a, u, _ in sorted(by.values(), key=lambda x: -x[2])[:20] if a]
    us_col = bool(share) and max(share) - min(share) >= 0.3
    return dict(videos=videos, n_hooks=len(hg), n_bodies=nb, snap=str(snap), recent_d=RECENT_D, us_col=us_col,
                win=win, countries=countries or [],
                hook_edges=len(hedges), lang_from_video=bool(vl), geo_known=any(x["geo"] for x in info),
                body_centers=[b["center"] for b in pj["bodies"]], hook_centers=[g["center"] for g in hg])


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Hooks and bodies — __TITLE__</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f9;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;--other:#b4b4b4;--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--chip:#eef3fb}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--page:#0b0b0b;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#0aac23;--s7:#9887ef;--s8:#eb6263;--other:#5c5c5c;--chip:#22262d}}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.wrap{max-width:1400px;margin:0 auto;padding:20px}
h1{font-size:22px;margin:0 0 4px} .hdr{display:flex;gap:12px;align-items:flex-start;justify-content:space-between} h2{font-size:16px;margin:0 0 8px}
.sub{color:var(--text-secondary);max-width:1000px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin:12px 0}
.filters{display:flex;flex-wrap:wrap;gap:10px;align-items:stretch;margin:0 0 14px}
.fb{flex:1 1 auto;--c:#3b6fe0;border:1px solid color-mix(in srgb,var(--c) 32%,var(--surface-1));background:color-mix(in srgb,var(--c) 8%,var(--surface-1));border-radius:10px;padding:9px 12px 8px;min-width:0}
.fb1{flex-grow:4}.fb2{--c:#d99a1c}.fb3{--c:#2f9a5c}.fb4{--c:#8a8a80}
.fbt{font-size:11px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;margin:0 0 7px;color:color-mix(in srgb,var(--c) 72%,var(--text-primary))}
.fbin{display:flex;flex-wrap:wrap;gap:8px 22px;align-items:flex-start}
.dbtn{font:inherit;font-size:12.5px;border:1px solid var(--border);border-radius:6px;padding:2px 8px;background:var(--surface-1);color:var(--text-primary);cursor:pointer}.dbtn.empty{color:var(--text-secondary)}
.cal{position:absolute;z-index:50;background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:8px;box-shadow:0 6px 24px rgba(0,0,0,.18);font-size:12.5px;width:224px}
.cal button{font:inherit;border:0;background:none;color:var(--text-primary);cursor:pointer;border-radius:6px;padding:4px 0}.cal button:hover{background:var(--chip)}
.calh{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px}.calh button{width:28px;font-size:15px}.calh b{display:inline-block}.calh b::first-letter{text-transform:uppercase}
.calg{display:grid;grid-template-columns:repeat(7,1fr);gap:1px;text-align:center}.calg .wd{color:var(--text-secondary);font-size:11px;padding:2px 0}.calg button.on{background:var(--s1);color:#fff;font-weight:600}
.calc{width:100%;margin-top:4px;color:var(--text-secondary)!important}
.fgroup{display:flex;flex-direction:column;gap:4px}.fgroup>label{font-size:12px;color:var(--text-secondary)}
.chips{display:flex;flex-wrap:wrap;gap:4px}
.chip{border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);border-radius:14px;padding:2px 10px;cursor:pointer;font-size:13px}
.chip[aria-pressed=true]{background:var(--chip);border-color:var(--s1);font-weight:600}
input[type=date],input[type=number],select{font:inherit;padding:2px 6px;border:1px solid var(--border);border-radius:6px;background:var(--surface-1);color:var(--text-primary)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:10px 14px}
.kpi .v{font-size:26px;font-weight:600}.kpi .l{color:var(--text-secondary);font-size:12px}
.fun h2{margin-bottom:2px}.fun .fsub{color:var(--text-secondary);font-size:12px;margin-bottom:12px}
.ftop{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin-bottom:12px}
.ftop .big{font-size:30px;font-weight:650}.ftop .lab{color:var(--text-secondary);font-size:13px;margin-left:4px}.ftop .arr{color:var(--text-secondary);font-size:22px}
.fgrp{display:flex;gap:4px;margin-bottom:4px;font-size:12px;color:var(--text-secondary)}
.fgrp div{border-bottom:2px solid var(--axis);padding:0 2px 3px;white-space:nowrap;overflow:hidden;min-width:0}.fgrp b{color:var(--text-primary);font-size:14px}
.fbar{display:flex;gap:4px;height:32px;margin-bottom:14px}
.fbar div{border-radius:4px;min-width:3px;color:#fff;font-size:12px;font-weight:600;line-height:32px;padding:0 6px;white-space:nowrap;overflow:hidden;text-overflow:clip;text-shadow:0 0 3px rgba(0,0,0,.35)}
.fcols{display:grid;grid-template-columns:1fr 1fr;gap:28px}.fcols h3{font-size:13px;margin:0 0 6px}
.ftab{width:100%;border-collapse:collapse;font-size:13px}
.ftab td{padding:5px 4px;border-top:1px solid var(--grid)}.ftab td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.ftab th{font-weight:400;color:var(--text-secondary);font-size:11px;text-align:right;padding:0 4px 4px}.ftab th:first-child{text-align:left}
.ftab tr.tot td{font-weight:600}.ftab i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:7px;vertical-align:-1px}
.fk{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
@media(max-width:820px){.fcols{grid-template-columns:1fr}.fk{grid-template-columns:1fr 1fr}}
.row2{display:grid;grid-template-columns:1fr;gap:0}
.ctl{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 6px;font-size:12px;color:var(--text-secondary)}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden}.seg button{border:0;background:var(--surface-1);color:var(--text-primary);font:inherit;font-size:12px;padding:2px 9px;cursor:pointer}
.seg button[aria-pressed=true]{background:var(--chip);font-weight:600}@media(max-width:900px){.row2{grid-template-columns:1fr}}
.lead{margin:0;color:var(--text-secondary)}
.how{margin-top:4px;color:var(--text-secondary);font-size:13px}.how summary{cursor:pointer;color:var(--s1);width:max-content}
.how ul{margin:6px 0 0;padding-left:18px;max-width:900px}.how li{margin:2px 0}.how b{color:var(--text-primary);font-weight:600}
.lgd{display:grid;grid-template-columns:3fr 2fr;gap:4px 18px;margin:2px 0 10px}
.lgd-col{display:flex;flex-direction:column;gap:2px}
.lgd-col h3{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--text-secondary);margin:0 0 2px 6px;font-weight:600}
.lgd-item{display:flex;gap:8px;align-items:flex-start;text-align:left;border:0;background:none;font:inherit;color:inherit;padding:4px 6px;border-radius:6px;cursor:pointer}
.lgd-item:hover{background:var(--chip)}.lgd-item[aria-pressed=true]{background:var(--chip);box-shadow:inset 0 0 0 1px var(--s1)}
.lgd-item .sw{width:12px;height:12px;border-radius:3px;flex:none;margin-top:3px}
.lgd-item b{display:block;font-size:13px;font-weight:600;line-height:1.3}.lgd-item span{display:block;font-size:12px;color:var(--text-secondary);line-height:1.3}
@media(max-width:700px){.lgd{grid-template-columns:1fr}}
.notes{margin:8px 0 10px;padding-left:18px;font-size:13px;color:var(--text-secondary);max-width:1000px}.notes li{margin:3px 0}.notes b{color:var(--text-primary);font-weight:600}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--text-secondary);margin:4px 0 6px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
svg text{fill:var(--text-secondary);font-size:11px}
.tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;z-index:20;max-width:280px}
.tip b{display:block;margin-bottom:3px;color:var(--text-primary)} .tip div{display:flex;gap:8px;justify-content:space-between;color:var(--text-primary)}
.tabs{display:flex;gap:6px;margin-bottom:8px}.tab{border:0;background:none;color:var(--text-secondary);font:inherit;font-weight:600;padding:6px 10px;border-bottom:2px solid transparent;cursor:pointer}
.tab[aria-selected=true]{color:var(--text-primary);border-color:var(--s1)}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:middle}
th{font-size:12px;color:var(--text-secondary);font-weight:600;cursor:pointer;white-space:nowrap;position:sticky;top:0;background:var(--surface-1)}
th[data-sort]:after{content:" ↕";opacity:.35}th.asc:after{content:" ↑";opacity:1}th.desc:after{content:" ↓";opacity:1}
td.n{text-align:right;font-variant-numeric:tabular-nums}th.n{text-align:right}
.thumbs{white-space:nowrap;display:inline-block}.thumbs img{height:72px;border-radius:3px;margin-right:2px;vertical-align:middle}
tr.grp{cursor:pointer}tr.grp:hover{background:var(--chip)}tr.det td{background:var(--page);padding:4px 8px 10px 30px}
.badge{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}.badge i{width:9px;height:9px;border-radius:50%;display:inline-block}
.vlist{display:flex;flex-wrap:wrap;gap:8px}.vitem{background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:6px;width:290px;font-size:12px;display:flex;gap:6px}
.vitem img{height:56px;border-radius:3px}.muted{color:var(--text-secondary)} a{color:var(--s1)}
.kindtag{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px}
.note{font-size:12px;color:var(--text-secondary);margin-top:6px}
/* breakdown: legend on the left, chart on the right; stacked on a narrow screen */
.brow{display:flex;gap:10px 48px;align-items:flex-start;margin-bottom:8px}.bleg{flex:0 0 290px;min-width:0;padding-top:4px}.bmain{flex:1 1 0;min-width:0}.bmain svg{display:block}
.bleg .lgd{grid-template-columns:1fr;gap:10px;margin:0}.bleg .legend{flex-direction:column;gap:5px;margin:4px 0 0 6px;font-size:13px}
/* notes under the breakdown: smaller and quieter than the legend */
#bnote{font-size:11.5px;line-height:1.4;margin:2px 0 4px;max-width:none}#bnote li{margin:1px 0}#bnote b{color:var(--text-secondary)}
@media(max-width:820px){.brow{flex-direction:column-reverse}.bleg{flex:none;width:100%}.bmain{flex:none;width:100%}}
/* on a narrow screen the table scrolls inside the card instead of overflowing it */
#tbl{overflow-x:auto}#tbl th{white-space:normal;position:static}
@media(max-width:1250px){.thumbs img{height:56px}}
</style></head><body class="viz-root"><div class="wrap">
<div class="hdr"><h1><span data-t="Creative hooks and bodies">Creative hooks and bodies</span> — <span id="ttl">__TITLE__</span></h1><span id="langbox"></span></div>
<div class="sub" id="sub"></div>

<div class="filters" id="filters">
 <div class="fb fb1"><div class="fbt" data-t="What · content">What · content</div><div class="fbin">
  <div class="fgroup"><label data-t="Video language">Video language</label><div class="chips" id="f-lang"></div></div>
  <div class="fgroup"><label data-t="Creative type">Creative type</label><div class="chips" id="f-kind"></div></div>
  <div class="fgroup"><label class="muted"><input type="checkbox" id="f-new"> <span data-t="only new content (no localizations or relaunches)">only new content (no localizations or relaunches)</span></label>
   <label class="muted"><input type="checkbox" id="f-voice"> <span data-t="only with voice-over">only with voice-over</span></label></div></div></div>
 <div class="fb fb2"><div class="fbt" data-t="When · first shown">When · first shown</div><div class="fbin">
  <div class="fgroup"><div class="chips" id="f-preset"></div>
   <div class="dates"><button class="dbtn" id="f-from"></button> — <button class="dbtn" id="f-to"></button></div></div></div></div>
 <div class="fb fb3"><div class="fbt" data-t="Where · scale">Where · scale</div><div class="fbin">
  <div class="fgroup" id="fg-us"><label data-t="US (shown or not, no reach data)" data-t-title="Meta gives no reach for the US, only whether the ad was shown there" title="Meta gives no reach for the US, only whether the ad was shown there">US (shown or not, no reach data)</label><div class="chips" id="f-us"></div></div>
  <div class="fgroup"><label class="muted"><input type="checkbox" id="f-active"> <span data-t="only videos with active ads">only videos with active ads</span></label></div></div></div>
 <div class="fb fb4"><div class="fbt" data-t="Table|filters">Table</div><div class="fbin">
  <div class="fgroup"><label class="muted"><span data-t="groups of">groups of</span> <input type="number" id="f-min" value="1" min="1" style="width:50px"> <span data-t="videos or more">videos or more</span></label></div></div></div>
</div>

<div class="card fun" id="fun"></div>

<div class="card"><h2 data-t="Video breakdown">Video breakdown</h2>
  <div class="brow"><div class="bleg"><div class="lgd" id="lg-kind"></div><div class="legend" id="lg-b"></div></div>
   <div class="bmain">
   <div class="ctl"><label><span data-t="X axis">X axis</span> <select id="bx"></select></label><label><span data-t="Breakdown">Breakdown</span> <select id="bb"></select></label>
   <label><span data-t="Count">Count</span> <select id="bm"><option value="n" data-t="videos">videos</option><option value="ads" data-t="ads">ads</option><option value="reach" data-t="EU reach">EU reach</option></select></label>
   <span class="seg" id="bp"><button data-p="0" aria-pressed="true" data-t="count|pieces">count</button><button data-p="1" aria-pressed="false">100%</button></span></div>
   <svg id="ch-b" width="100%" height="260"></svg></div></div>
  <ul class="notes" id="bnote"></ul></div>

<div class="card">
 <div class="tabs" role="tablist"><button class="tab" role="tab" data-tab="hooks" aria-selected="true" data-t="Hooks">Hooks</button><button class="tab" role="tab" data-tab="bodies" aria-selected="false" data-t="Bodies">Bodies</button><button class="tab" role="tab" data-tab="videos" aria-selected="false" data-t="All videos">All videos</button></div>
 <ul class="notes" id="tabnote"></ul>
 <div id="tbl"></div>
</div>
<div class="tip" id="tip"></div>
</div>
<script>
__I18N__
i18nStatic();
document.title=__("Hooks and bodies")+" — "+document.getElementById("ttl").textContent;
// the page has its own language switch only when opened directly; inside the dashboard the language comes with ?lang=
if(window.top===window){const ls=langSelect();ls.title=__("Interface language");document.getElementById("langbox").append(ls)}
const D = __DATA__;
const KINDS = ["новое тело","новый хук на старом теле","перенос хука на другое тело","локализация","перезапуск"];
const KCOL = ["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)"];
// kinds are data keys shared with other scripts and stay in Russian; KIND_EN / KIND_SHORT are what the page shows
const KIND_EN = {"новое тело":__("New body"),"новый хук на старом теле":__("New hook on an old body"),"перенос хука на другое тело":__("Hook moved to another body"),
 "локализация":__("Localization"),"перезапуск":__("Relaunch")};
const KIND_SHORT = {"новое тело":__("New body"),"новый хук на старом теле":__("New hook"),"перенос хука на другое тело":__("Hook move"),
 "локализация":__("Localization"),"перезапуск":__("Relaunch")};
const kl=k=>KIND_EN[k]||k, ks=k=>KIND_SHORT[k]||k;
const KDESC = {"новое тело":__("Gameplay that was not there before"),"новый хук на старом теле":__("Familiar gameplay, new opening"),
 "перенос хука на другое тело":__("An opening used before, attached to different gameplay"),"локализация":__("The same video in a new language"),
 "перезапуск":__("The same video in a new file: re-upload, different title or length")};
const SNAP = new Date(D.snap), RECENT = D.recent_d;
// start of the collection window (the app's date_min): charts and captions start from it
const WIN = D.win||"", WIN_EN = WIN?new Date(WIN).toLocaleDateString(LANG==="en"?"en-GB":LOCALE,{day:"numeric",month:"long",year:"numeric",timeZone:"UTC"}).replace(" г.",""):__("the start of collection");
const GEO_EN = D.countries&&D.countries.length?(D.countries.length<=4?D.countries.join(", "):D.countries.length+" "+_n(D.countries.length,"country","countries")):"";
// numbers with a fixed number of decimals in the page language (no digit grouping: these are seconds and days)
const nf=(x,d)=>(+x).toLocaleString(LOCALE,{minimumFractionDigits:d||0,maximumFractionDigits:d==null?1:d,useGrouping:false});
// group labels come as "Hook 12" / "Body 3"; the word is translated when shown, lookups and sorting use the original
const glab=s=>s==null?s:String(s).replace(/^Hook /,__("Hook")+" ").replace(/^Body /,__("Body")+" ");
const V = D.videos;
const el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else e.setAttribute(k,v)}for(const x of c)if(x!=null)e.append(x);return e};
const fmt=n=>n.toLocaleString(LOCALE);
const days=(a,b)=>Math.round((a-b)/864e5);
// group labels: H1.. (hooks) and B1.. (bodies) by descending number of videos (over all data)
function labels(key,prefix){const c={};V.forEach(v=>{if(v[key]!=null)c[v[key]]=(c[v[key]]||0)+1});
 const ids=Object.keys(c).sort((a,b)=>c[b]-c[a]||a-b);const m={};ids.forEach((id,k)=>m[id]=prefix+(k+1));return m}
const HL=labels("hook","Hook "), BL=labels("body","Body ");

// header: one line + a collapsible "How it is calculated" list
document.getElementById("sub").replaceChildren(
 el("p",{class:"lead",text:`${__("Snapshot of {d}",{d:D.snap})} · ${V.length+" "+_n(V.length,"video","videos")} · ${__("ads shown since {d}",{d:WIN_EN})}${GEO_EN?" ("+GEO_EN+")":""}`}),
 el("details",{class:"how",open:""},el("summary",{text:__("How it is calculated")}),el("ul",{},...[
  [__("Hook"),__("the start of a video before the shared body. The boundary comes from aligning frames with another video that has the same body.")],
  [__("Same hook"),__("the first seconds of the hook match frame for frame.")],
  [__("Hook not separated"),__("a video with no repeats has nothing to compare its body with, so its first 3 s count as the hook.")],
  [__("First shown"),__("the earliest delivery start date among the ads with this video file. Not the date the creative was made.")],
  [__("Run time"),__("how many days the video's ads ran; for active ads, up to the snapshot date.")],
  [__("Video language"),D.lang_from_video?__("from the voice-over and on-screen text; if there is none, from the ad."):__("from the ad's languages field for now (language from the video itself is still being computed).")],
  [__("Limitation"),__("videos stopped before {d} are not in the sample. For early dates \"new\" may be overstated.",{d:WIN_EN})]
 ].map(([t,d])=>el("li",{},el("b",{text:t+" — "}),d)))));

// ---- filters
const NEWK=new Set(KINDS.slice(0,3));
const st={lang:new Set(),kind:new Set(),us:"",from:"",to:"",active:false,voice:false,onlynew:false,min:1,tab:"hooks",sort:{hooks:["videos",-1],bodies:["videos",-1],videos:["start",-1]},open:new Set()};
const langs=Object.entries(V.reduce((a,v)=>(a[v.lang||"?"]=(a[v.lang||"?"]||0)+1,a),{})).sort((a,b)=>b[1]-a[1]);
function chips(id,items,set){const box=document.getElementById(id);items.forEach(([val,lab])=>{const b=el("button",{class:"chip","aria-pressed":"false",text:lab});
 b.onclick=()=>{set.has(val)?set.delete(val):set.add(val);b.setAttribute("aria-pressed",set.has(val));render()};box.append(b)})}
chips("f-lang",langs.map(([l,n])=>[l,`${l} · ${n}`]),st.lang);
chips("f-kind",KINDS.map(k=>[k,kl(k)]),st.kind);
document.querySelectorAll("#f-kind .chip").forEach((b,i)=>b.prepend(el("span",{class:"kindtag",style:`background:${KCOL[i]}`})));
// US: "US only" means the video ran in the US and in no Tier-1 Europe country
const usOk=(v,g)=>!g||(g==="in"?v.us_ads>0:g==="out"?v.geo==="eu":v.geo==="us");
if(D.geo_known)[["",__("all|us")],["in",__("runs in US")],["out",__("not in US")],["only",__("US only")]].forEach(([val,lab],i)=>{
 const b=el("button",{class:"chip","aria-pressed":String(i===0),text:val?`${lab} · ${V.filter(v=>usOk(v,val)).length}`:lab});
 b.onclick=()=>{st.us=val;document.querySelectorAll("#f-us .chip").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));render()};document.getElementById("f-us").append(b)});
else document.getElementById("fg-us").style.display="none";
const iso=d=>d.toISOString().slice(0,10);
[[14+" "+_n(14,"day","days"),14],[30+" "+_n(30,"day","days"),30],[90+" "+_n(90,"day","days"),90],[__("all|period"),0]].forEach(([lab,n])=>{const b=el("button",{class:"chip","aria-pressed":"false",text:lab});
 b.onclick=()=>{document.querySelectorAll("#f-preset .chip").forEach(x=>x.setAttribute("aria-pressed","false"));b.setAttribute("aria-pressed","true");
 st.from=n?iso(new Date(SNAP-n*864e5)):"";st.to="";syncDates();render()};document.getElementById("f-preset").append(b)});
const dshow=x=>new Date(x+"T00:00:00Z").toLocaleDateString(LANG==="en"?"en-GB":LOCALE,{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"}).replace(" г.","");
function syncDates(){[["from",__("from|date")],["to",__("to|date")]].forEach(([k,ph])=>{const b=document.getElementById("f-"+k);b.textContent=st[k]?dshow(st[k]):ph;b.classList.toggle("empty",!st[k])})}
let calEl=null;
function closeCal(){if(calEl){calEl.remove();calEl=null}}
function setDate(k,x){st[k]=x;closeCal();document.querySelectorAll("#f-preset .chip").forEach(c=>c.setAttribute("aria-pressed","false"));syncDates();render()}
function openCal(btn,k){closeCal();const cur=st[k]||iso(new Date(SNAP));let y=+cur.slice(0,4),m=+cur.slice(5,7)-1;
 calEl=el("div",{class:"cal"});const r=btn.getBoundingClientRect();calEl.style.left=(r.left+scrollX)+"px";calEl.style.top=(r.bottom+scrollY+4)+"px";
 const draw=()=>{calEl.textContent="";const pv=el("button",{text:"‹"}),nx=el("button",{text:"›"});
  pv.onclick=e=>{e.stopPropagation();if(--m<0){m=11;y--}draw()};nx.onclick=e=>{e.stopPropagation();if(++m>11){m=0;y++}draw()};
  const g=el("div",{class:"calg"});
  for(let i=0;i<7;i++)g.append(el("span",{class:"wd",text:new Date(Date.UTC(2024,0,1+i)).toLocaleDateString(LOCALE,{weekday:"short",timeZone:"UTC"}).slice(0,2)}));
  const off=(new Date(Date.UTC(y,m,1)).getUTCDay()+6)%7,n=new Date(Date.UTC(y,m+1,0)).getUTCDate();
  for(let i=0;i<off;i++)g.append(el("span"));
  for(let d=1;d<=n;d++){const x=iso(new Date(Date.UTC(y,m,d))),b=el("button",{text:d,class:x===st[k]?"on":""});b.onclick=()=>setDate(k,x);g.append(b)}
  const clr=el("button",{class:"calc",text:__("clear")});clr.onclick=()=>setDate(k,"");
  calEl.append(el("div",{class:"calh"},pv,el("b",{text:new Date(Date.UTC(y,m,1)).toLocaleDateString(LOCALE,{month:"long",year:"numeric",timeZone:"UTC"}).replace(" г.","")}),nx),g,clr)};
 draw();document.body.append(calEl)}
["from","to"].forEach(k=>{document.getElementById("f-"+k).onclick=e=>{e.stopPropagation();openCal(e.currentTarget,k)}});
document.addEventListener("click",e=>{if(calEl&&!calEl.contains(e.target))closeCal()});
syncDates();
document.getElementById("f-active").onchange=e=>{st.active=e.target.checked;render()};
document.getElementById("f-new").onchange=e=>{st.onlynew=e.target.checked;render()};
document.getElementById("f-voice").onchange=e=>{st.voice=e.target.checked;render()};
if(!D.lang_from_video)document.getElementById("f-voice").parentElement.style.display="none";
document.getElementById("f-min").oninput=e=>{st.min=+e.target.value||1;render()};
document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{st.tab=b.dataset.tab;document.querySelectorAll(".tab").forEach(x=>x.setAttribute("aria-selected",x===b));render()});

function filtered(){return V.filter(v=>(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&(!st.from||v.start>=st.from)&&(!st.to||v.start<=st.to)&&(!st.active||v.active>0)&&(!st.voice||v.voice)&&(!st.onlynew||NEWK.has(v.kind))&&usOk(v,st.us))}

// ---- group aggregates
function groups(vs,key){const g=new Map();vs.forEach(v=>{const k=v[key];if(k==null&&key!=="hook")return;const id=k==null?"none":k;if(!g.has(id))g.set(id,[]);g.get(id).push(v)});
 return [...g.entries()].map(([id,m])=>{const ads=m.reduce((a,v)=>a+v.ads,0);
  // first shown (earliest and latest), activity and status use all videos of the group, not only the filtered ones
  const am=V.filter(v=>(v[key]==null?"none":String(v[key]))===String(id));const act=am.reduce((a,v)=>a+v.active,0);
  const known=m.filter(v=>v.hook_known&&v.hook_s>0);const last=am.map(v=>v.start).sort().pop(),first=am.map(v=>v.start).sort()[0];
  const recent=days(SNAP,new Date(last))<=RECENT;
  const status=act===0?"stopped":recent?"iterating now":"running, no new videos";
  const lc={};m.forEach(v=>lc[v.lang||"?"]=(lc[v.lang||"?"]||0)+1);
  const c=id==="none"?null:(key==="hook"?D.hook_centers[id]:(D.body_centers[id]!=null?D.body_centers[id]:m[0].i));
  const center=V[c]||m[0];
  return {id,m,videos:m.length,ads,us:m.reduce((a,v)=>a+(v.us_ads||0),0),active:act,first,last,status,
   bodies:new Set(m.map(v=>v.body)).size,hooks:new Set(m.filter(v=>v.hook!=null).map(v=>v.hook)).size,
   newhooks:new Set(m.filter(v=>v.kind==="новый хук на старом теле"&&days(SNAP,new Date(v.start))<=RECENT).map(v=>v.hook)).size,
   nohook:m.filter(v=>v.hook==null).length,
   hook_s:known.length?known.reduce((a,v)=>a+v.hook_s,0)/known.length:null,
   sep:m.some(v=>v.hook_known),
   days:m.reduce((a,v)=>a+v.days*v.ads,0)/ads,reach:m.reduce((a,v)=>a+v.reach,0),
   langs:(e=>e.slice(0,4).map(([l,n])=>`${l} ${n}`).join(", ")+(e.length>4?` +${e.length-4}`:""))(Object.entries(lc).sort((a,b)=>b[1]-a[1])),center}})}

const STATUS_T={"iterating now":__("iterating now"),"running, no new videos":__("running, no new videos"),"stopped":__("stopped")};
function badge(s){const col={"iterating now":"var(--good)","running, no new videos":"var(--warning)","stopped":"var(--critical)"}[s];
 const ic={"iterating now":"▲ ","running, no new videos":"■ ","stopped":"✕ "}[s];return el("span",{class:"badge"},el("i",{style:`background:${col}`}),ic+STATUS_T[s])}
function imgs(srcs){const d=el("span",{class:"thumbs"});srcs.forEach(s=>d.append(el("img",{src:s,loading:"lazy",alt:""})));return d}
function link(v){return el("a",{href:"https://www.facebook.com/ads/library/?id="+v.ad,target:"_blank",text:"…"+v.ad.slice(-5)})}

function videoCard(v){const k=KINDS.indexOf(v.kind);
 return el("div",{class:"vitem"},imgs([v.th[0],v.th_body]),el("div",{},link(v)," · "+__("first shown {d}",{d:v.start}),el("br"),
  __("video {a} · ad {b}",{a:v.lang||"?",b:v.ad_lang})+(v.voice===false?" · "+__("no voice-over"):""),el("br"),
  v.hook==null?__("no hook"):glab(HL[v.hook])+", "+(v.hook_known?__("{n} s",{n:nf(v.hook_s)}):__("not separated"))," · "+glab(BL[v.body]),el("br"),
  el("span",{class:"kindtag",style:`background:${KCOL[k]}`}),kl(v.kind),el("br"),
  el("span",{class:"muted",text:__("{ads}, {a} active, run time {d}",{ads:v.ads+" "+_n(v.ads,"ad","ads"),a:v.active,d:__("{n} d",{n:nf(v.days)})})})))}

const COLS={
 hooks:[["",__("hook frames"),g=>g.id==="none"?el("span",{class:"muted",text:__("body from the first frame")}):imgs(g.center.th)],
  ["label",__("hook"),g=>g.id==="none"?__("no hook"):glab(HL[g.id])+(g.sep?"":" ("+__("not separated")+")")],
  ["videos",__("videos"),g=>g.videos,1],["bodies",__("distinct bodies"),g=>g.bodies,1],["langs",__("languages"),g=>g.langs],
  ["first",__("first shown"),g=>g.first],["last",__("latest video first shown"),g=>g.last],["active",__("active ads"),g=>g.active,1],
  ["status",__("status"),g=>badge(g.status)],["hook_s",__("hook length, s"),g=>g.hook_s==null?"—":nf(g.hook_s,1),1],
  ["us",__("in US, ads"),g=>g.us?__("{a} of {b}",{a:g.us,b:g.ads}):"—",1],["days",__("run time, d"),g=>nf(g.days,0),1],["reach",__("EU reach"),g=>fmt(g.reach),1]],
 bodies:[["",__("body frame"),g=>imgs([g.center.th_body])],["label",__("body"),g=>glab(BL[g.id])],
  ["videos",__("videos"),g=>g.videos,1],["hooks",__("distinct hooks"),g=>g.hooks,1],["newhooks",__("new hooks in {n} d",{n:RECENT}),g=>g.newhooks,1],
  ["nohook",__("videos with no hook"),g=>g.nohook,1],["langs",__("languages"),g=>g.langs],["first",__("first shown"),g=>g.first],["last",__("latest video first shown"),g=>g.last],
  ["active",__("active ads"),g=>g.active,1],["status",__("status"),g=>badge(g.status)],["us",__("in US, ads"),g=>g.us?__("{a} of {b}",{a:g.us,b:g.ads}):"—",1],["days",__("run time, d"),g=>nf(g.days,0),1],["reach",__("EU reach"),g=>fmt(g.reach),1]],
 videos:[["",__("hook · body"),v=>imgs([v.th[0],v.th_body])],["ad",__("video"),v=>link(v)],["start",__("first shown"),v=>v.start],["lang",__("video language"),v=>v.lang||"?"],
  ["ad_lang",__("ad language"),v=>v.ad_lang],["hook",__("hook"),v=>v.hook==null?"—":glab(HL[v.hook])],["hook_s",__("hook length, s"),v=>v.hook==null?"—":v.hook_known?nf(v.hook_s):__("not separated"),1],
  ["body",__("body"),v=>glab(BL[v.body])],["kind",__("creative type"),v=>{const k=KINDS.indexOf(v.kind);return el("span",{},el("span",{class:"kindtag",style:`background:${KCOL[k]}`}),kl(v.kind))}],
  ["geo",__("US"),v=>v.geo==null?"?":v.geo==="eu"?__("no|us"):v.geo==="us"?__("US only"):__("yes · {a} of {b}",{a:v.us_ads,b:v.ads})],
  ["active",__("active ads"),v=>v.active,1],["days",__("run time, d"),v=>nf(v.days),1],["reach",__("EU reach"),v=>fmt(v.reach),1]]};
for(const k in COLS)COLS[k]=COLS[k].filter(c=>(c[0]!=="us"||D.us_col)&&(c[0]!=="geo"||D.geo_known));
const ALLROWS=__("first shown, latest video first shown, active ads and status use all videos of the group, even if some are hidden by the filters. The other columns use the filtered videos.");
const NOTES={
 hooks:[[__("Row"),__("one hook and all videos that start with it. Click a row to open the list of videos.")],
  [__("No hook"),__("videos that start straight with the body.")],
  [__("Distinct bodies"),__("how many different bodies this hook is attached to.")],
  [__("Status"),__("▲ iterating now: a new video with this hook came out in the last {n} days; ■ running, no new videos: ads are live, no new videos; ✕ stopped: all ads are stopped.",{n:RECENT})],
  [__("All videos of the group"),ALLROWS]],
 bodies:[[__("Row"),__("one body: gameplay that repeats in different videos after the hook (at least 60% matches frame for frame). A video with no repeats is a body of its own. Click a row to open the list of videos.")],
  [__("Distinct hooks"),__("how many different openings are attached to this body.")],
  [__("New hooks in {n} d",{n:RECENT}),__("how many of them first appeared in the last {n} days.",{n:RECENT})],
  [__("Videos with no hook"),__("videos with this body that start straight with it.")],
  [__("Status"),__("same as for hooks: iterating now / running, no new videos / stopped.")],
  [__("All videos of the group"),ALLROWS]],
 videos:[[__("Row"),__("one video (video file) that passes the filters. Click a column header to sort.")],
  [__("Hook · body"),__("the first frame of the hook and a frame of the body.")],
  [__("Creative type"),__("the type of the video when it was first shown, as in the breakdown legend.")],
  [__("US"),__("whether the video's ads ran in the US: \"yes · 3 of 5\" means three ads out of five; \"US only\" means it ran in the US and in no Tier-1 Europe country. Meta gives no reach for the US, so for these videos look at the number of ads and run time. Campaigns that run only in the US with no delivery in Europe are not visible in the library.")]]};
const notes=items=>items.map(([t,d])=>el("li",{},el("b",{text:t+" — "}),d));

function sortKey(row,k){const v=row[k];return k==="label"?(row.id==="none"?1e9:+String(HL[row.id]||BL[row.id]||"").replace(/\D/g,"")):k==="status"?["iterating now","running, no new videos","stopped"].indexOf(v):v}
function table(rows,cols,tab,expand){const [sk,sd]=st.sort[tab];
 rows.sort((a,b)=>{let x=sortKey(a,sk),y=sortKey(b,sk);if(x==null)x=-1e9;if(y==null)y=-1e9;return (x>y?1:x<y?-1:0)*sd});
 const t=el("table"),hr=el("tr");cols.forEach(([k,lab,,num])=>{const th=el("th",{class:num?"n":"",text:lab});if(k){th.dataset.sort=k;if(k===sk)th.classList.add(sd>0?"asc":"desc");
  th.onclick=()=>{st.sort[tab]=[k,k===sk?-sd:-1];render()}}hr.append(th)});t.append(el("thead",{},hr));
 const tb=el("tbody");rows.slice(0,400).forEach(r=>{const tr=el("tr",{class:expand?"grp":""});cols.forEach(([k,,f,num])=>{const v=f(r);tr.append(el("td",{class:num?"n":""},v instanceof Node?v:document.createTextNode(String(v))))});
  tb.append(tr);if(expand){const key=tab+r.id;tr.onclick=()=>{st.open.has(key)?st.open.delete(key):st.open.add(key);render()};
   if(st.open.has(key)){const box=el("div",{class:"vlist"});r.m.slice().sort((a,b)=>a.start<b.start?1:-1).forEach(v=>box.append(videoCard(v)));tb.append(el("tr",{class:"det"},el("td",{colspan:cols.length},box)))}}});
 t.append(tb);return t}

// ---- charts
const tip=document.getElementById("tip");
function showTip(e,title,rows){tip.replaceChildren(el("b",{text:title}),...rows.map(([c,l,v])=>el("div",{},el("span",{},c?el("i",{class:"kindtag",style:`background:${c}`}):"",l),el("span",{text:String(v)}))));
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-300)+"px";tip.style.top=(e.clientY+14)+"px"}
const hideTip=()=>tip.style.display="none";
const NS="http://www.w3.org/2000/svg";const s=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e};
function niceStep(m){const raw=Math.max(1,m/4),p=10**Math.floor(Math.log10(raw));return [1,2,5,10].map(k=>k*p).find(k=>k>=raw)}
function bars(svg,cats,series,colors,titleOf,o={}){svg.replaceChildren();const W=svg.clientWidth||600,H=o.h||240,L=o.pct?40:44,R=8,T=o.pct?20:8,B=34;
 const names=o.names||KINDS,raw=series;const tot=cats.map((_,i)=>raw.reduce((a,sr)=>a+sr[i],0));
 if(o.pct)series=raw.map(sr=>sr.map((v,i)=>tot[i]?v/tot[i]*100:0));
 const top=o.pct?100:Math.max(1,...tot);const step=o.pct?25:niceStep(top),mx=o.pct?100:Math.ceil(top/step)*step;const y=v=>T+(H-T-B)*(1-v/mx);
 const tick=v=>o.pct?v+"%":v>=1e6?__("{n}M",{n:nf(v/1e6,v%1e6?1:0)}):v>=1e4?__("{n}K",{n:Math.round(v/1e3)}):Math.round(v);
 for(let v=0;v<=mx;v+=step){const k=v;svg.append(s("line",{x1:L,x2:Math.min(W-R,L+Math.min((W-L-R)/cats.length,o.wide?96:60)*cats.length),y1:y(v),y2:y(v),stroke:k?"var(--grid)":"var(--axis)"}));const tx=s("text",{x:L-4,y:y(v)+4,"text-anchor":"end"});tx.textContent=tick(v);svg.append(tx)}
 const bw=Math.min((W-L-R)/cats.length,o.wide?96:60),w=Math.max(2,Math.min(o.wide?56:28,bw-4));
 cats.forEach((c,i)=>{const x=L+bw*i+(bw-w)/2;let acc=0;series.forEach((sr,j)=>{if(!sr[i])return;const h=y(acc)-y(acc+sr[i]);
   svg.append(s("rect",{x,y:y(acc+sr[i])+1,width:w,height:Math.max(0,h-2),rx:j===series.length-1||!series.slice(j+1).some(q=>q[i])?3:0,fill:colors[j]}));acc+=sr[i]});
  const hit=s("rect",{x:L+bw*i,y:T,width:bw,height:H-T-B,fill:"transparent"});hit.onmousemove=e=>showTip(e,titleOf(i),raw.map((sr,j)=>[colors[j],raw.length>1?names[j]:(o.unit||__("videos")),
   fmt(sr[i])+(raw.length>1&&tot[i]?` · ${Math.round(sr[i]/tot[i]*100)}%`:"")]).filter((r,j)=>raw.length===1||raw[j][i]).reverse().concat(raw.length>1?[[null,__("total"),fmt(tot[i])]]:[]));hit.onmouseleave=hideTip;svg.append(hit);
  if(o.pct&&tot[i]){const tn=s("text",{x:L+bw*i+bw/2,y:T-6,"text-anchor":"middle"});tn.textContent=fmt(tot[i]);svg.append(tn)}
  if(cats.length<=16||i%Math.ceil(cats.length/12)===0){const tx=s("text",{x:L+bw*i+bw/2,y:H-B+14,"text-anchor":"middle"});tx.textContent=c;svg.append(tx)}})}

// ---- breakdown: X axis and breakdown can be any dimension; color follows the value, not its position in the filter
const RAMP=["#b6d5f8","#84b9f3","#519ced","#257de0","#2370cd","#1b64be","#1757ac","#0e3d7e"];
const CAT=["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)","var(--s6)","var(--s7)","var(--s8)"];
const LANG_ORDER=Object.entries(V.reduce((a,v)=>(a[v.lang||"?"]=(a[v.lang||"?"]||0)+1,a),{})).sort((a,b)=>b[1]-a[1]).map(x=>x[0]);
const MONTHS=[...new Set(V.map(v=>v.start.slice(0,7)))].sort();

const MON_EN=__("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split(" ");
const monLab=m=>MON_EN[+m.slice(5)-1]+" "+m.slice(2,4);
// calendar month live: a video counts in every month in which at least one of its ads ran
// (from the first day shown to the stop; for active ads, up to the snapshot date)
function monthsOf(a,b){const out=[];let y=+a.slice(0,4),m=+a.slice(5,7);const ye=+b.slice(0,4),me=+b.slice(5,7);
 while(y<ye||(y===ye&&m<=me)){out.push(`${y}-${String(m).padStart(2,"0")}`);m++;if(m>12){m=1;y++}}return out}
const ivMonths=iv=>monthsOf(WIN&&iv[0]<WIN?WIN:iv[0],iv[1]||D.snap);
const CALM=[...new Set(V.flatMap(v=>v.iv.flatMap(ivMonths)))].sort();
const DIMS={
 cal:{name:__("calendar month (live)"),order:CALM,lab:monLab,xonly:true,
  multi:(v,m)=>{const c={};v.iv.forEach(iv=>ivMonths(iv).forEach(mo=>c[mo]=(c[mo]||0)+1));return Object.entries(c).map(([mo,n])=>[mo,m==="ads"?n:1])}},
 all:{name:__("all videos"),f:()=>"all videos",order:["all videos"],lab:()=>__("all videos"),xonly:true},
 month:{name:__("month first shown"),f:v=>v.start.slice(0,7),order:MONTHS,lab:monLab,ord:true,seriesonly:true},
 lang:{name:__("video language"),f:v=>v.lang||"?",order:LANG_ORDER,lab:c=>c==="?"?__("not detected"):c},
 kind:{name:__("creative type (5 types)"),f:v=>v.kind,order:KINDS,colors:KCOL,lab:ks},
 status:{name:__("ads now"),f:v=>v.active>0?"has active ads":"all stopped",order:["has active ads","all stopped"],lab:c=>c==="all stopped"?__("all stopped"):__("has active ads")},
 voice:{name:__("voice-over"),f:v=>v.voice?"with voice-over":"no voice-over",order:["with voice-over","no voice-over"],lab:c=>c==="no voice-over"?__("no voice-over"):__("with voice-over"),needLang:true}};
const bst={x:"cal",b:"kind",m:"n",pct:false};
function dimCats(d,asSeries){const D_=DIMS[d];let ord=D_.order.slice(),fold=null;
 if(asSeries&&ord.length>8){if(D_.ord){fold="earlier";const keep=ord.slice(-7);const old=new Set(ord.slice(0,-7));return {cats:[fold,...keep],map:v=>old.has(D_.f(v))?fold:D_.f(v),lab:c=>c===fold?__("earlier"):(D_.lab||String)(c),colors:["var(--other)",...CAT.slice(0,7)]}}
  fold="other";const keep=new Set(ord.slice(0,7));const lab=c=>c===fold?__("other"):(D_.lab||String)(c);
  return {cats:[...ord.slice(0,7),fold],map:v=>keep.has(D_.f(v))?D_.f(v):fold,lab,colors:[...ord.slice(0,7).map((c,i)=>c==="?"?"#dcdcdc":CAT[i]),"var(--other)"]}}
 // months also get distinct colors (like categories) so neighboring months are easy to tell apart
 const colors=D_.colors||ord.map((c,i)=>c==="?"?"#dcdcdc":CAT[i%8]);
 return {cats:ord,map:D_.f,lab:D_.lab||String,colors}}
function initBreakdown(){const opts=Object.entries(DIMS).filter(([k,d])=>!d.needLang||D.lang_from_video);
 const bx=document.getElementById("bx"),bb=document.getElementById("bb");
 opts.forEach(([k,d])=>{if(!d.seriesonly)bx.append(el("option",{value:k,text:d.name}));if(!d.xonly)bb.append(el("option",{value:k,text:d.name}))});
 bx.value=bst.x;bb.value=bst.b;bx.onchange=e=>{bst.x=e.target.value;render()};bb.onchange=e=>{bst.b=e.target.value;render()};
 document.getElementById("bm").onchange=e=>{bst.m=e.target.value;render()};
 document.querySelectorAll("#bp button").forEach(b=>b.onclick=()=>{bst.pct=b.dataset.p==="1";document.querySelectorAll("#bp button").forEach(x=>x.setAttribute("aria-pressed",x===b));render()})}
function breakdown(vs){const XD=DIMS[bst.x],B=dimCats(bst.b,true);
 // EU reach cannot be split by months live: for the calendar month only videos and ads are available
 const bm=document.getElementById("bm");bm.querySelector('option[value=reach]').disabled=!!XD.multi;
 if(XD.multi&&bst.m==="reach"){bst.m="n";bm.value="n"}
 const w=v=>bst.m==="n"?1:bst.m==="ads"?v.ads:v.reach;
 const pairs=v=>XD.multi?XD.multi(v,bst.m):[[XD.f(v),w(v)]];
 const acc={};vs.forEach(v=>{const b=B.map(v);pairs(v).forEach(([x,wt])=>{acc[x]=acc[x]||{};acc[x][b]=(acc[x][b]||0)+wt})});
 const X={lab:XD.lab||String};const xs=XD.order.filter(c=>acc[c]);
 const used=B.cats.map((c,j)=>[c,j]).filter(([c])=>xs.some(x=>acc[x][c]));
 const ser=used.map(([c])=>xs.map(x=>acc[x][c]||0));
 const cols=used.map(([,j])=>B.colors[j]),names=used.map(([c])=>B.lab(c));
 const isKind=bst.b==="kind";document.getElementById("lg-kind").style.display=isKind?"":"none";
 const lb=document.getElementById("lg-b");lb.style.display=isKind?"none":"";
 lb.replaceChildren(...used.map(([c,j])=>el("span",{},el("i",{style:`background:${B.colors[j]}`}),B.lab(c))));
 document.getElementById("bnote").replaceChildren(...notes([
  ...(XD.multi?[[__("Calendar month"),__("a video counts in every month in which at least one of its ads ran. The chart starts at {d}: the sample only has ads shown since that date. The last month runs to {snap}.",{d:WIN_EN,snap:D.snap})]]:[]),
  ...(bst.pct?[["100%",__("shares within a bar; the number above a bar is its total.")]]:[]),
  ...(bst.b==="lang"||bst.x==="lang"?[[__("Other|languages"),__("languages outside the top seven.")]]:[]),
  [__("Tip"),__("hover over a bar to see values and shares.")+(isKind?" "+__("Click a type in the legend to filter by it."):"")]]));
 // chart height follows the legend on the left so both columns end on one line; stacked layout keeps a fixed height
 const chb=document.getElementById("ch-b"),stacked=innerWidth<=820;
 const ch=stacked?280:Math.max(260,Math.min(440,document.querySelector(".bleg").offsetHeight-document.querySelector(".bmain .ctl").offsetHeight-6));
 chb.setAttribute("height",ch);
 bars(chb,xs.map(X.lab),ser,cols,i=>`${DIMS[bst.x].name}: ${X.lab(xs[i])}`,
  {names,pct:bst.pct,unit:{n:__("videos"),ads:__("ads"),reach:__("EU reach")}[bst.m],wide:true,h:ch-20})}

function syncKind(){document.querySelectorAll("#f-kind .chip").forEach((b,i)=>b.setAttribute("aria-pressed",st.kind.has(KINDS[i])));
 document.querySelectorAll("#lg-kind .lgd-item").forEach((b,i)=>b.setAttribute("aria-pressed",st.kind.has(KINDS[i])))}
// ---- what ran in the period: ads -> video files -> old videos / new content.
// The period is the date fields (whole sample when empty), but here it means "ads shown in the period", not "first shown":
// a video counts if at least one of its ads ran on one of these days. Old: launched before the period, re-uploads and
// translations. New content: the first video of a body (new body), a new hook on an old body, a hook moved to an old body.
const FB={},FH={};   // first video of every body and hook in the whole sample
[...V].sort((a,b)=>a.start<b.start?-1:a.start>b.start?1:a.i-b.i).forEach(v=>{if(!(v.body in FB))FB[v.body]=v.i;if(v.hook!=null&&!(v.hook in FH))FH[v.hook]=v.i});
const FROWS=[["before",__("launched before the period"),"var(--other)",0],["reupload",__("re-uploads"),KCOL[4],0],["translation",__("translations"),KCOL[3],0],
 ["newbody",__("new body|funnel"),KCOL[0],1],["newhook",__("new hook on an old body|funnel"),KCOL[1],1],["move",__("hook moved to another body|funnel"),KCOL[2],1]];
function funnel(){
 const p0=st.from||D.win||V.reduce((a,v)=>v.start<a?v.start:a,D.snap),p1=st.to||D.snap,ov=([a,b])=>a<=p1&&(b||D.snap)>=p0;
 const live=V.filter(v=>(!st.lang.size||st.lang.has(v.lang||"?"))&&(!st.kind.size||st.kind.has(v.kind))&&(!st.active||v.active>0)&&(!st.voice||v.voice)&&(!st.onlynew||NEWK.has(v.kind))&&usOk(v,st.us)&&v.iv.some(ov));
 const cat=v=>v.start<p0?"before":FB[v.body]===v.i?"newbody":v.kind==="перезапуск"?"reupload":v.kind==="локализация"?"translation":v.kind==="новый хук на старом теле"?"newhook":"move";
 const c={};FROWS.forEach(r=>c[r[0]]={n:0,ads:0});let ads=0;
 live.forEach(v=>{const n=v.iv.filter(ov).length,k=cat(v);ads+=n;c[k].n++;c[k].ads+=n});
 const F=live.length,pa=x=>ads?Math.round(100*x/ads)+"%":"—",pf=x=>F?Math.round(100*x/F)+"%":"—";
 const grp=g=>FROWS.filter(r=>r[3]===g).reduce((a,r)=>({n:a.n+c[r[0]].n,ads:a.ads+c[r[0]].ads}),{n:0,ads:0});
 const O=grp(0),N=grp(1);
 const nb=live.filter(v=>v.start>=p0&&FB[v.body]===v.i).length,nh=live.filter(v=>v.start>=p0&&v.hook!=null&&FH[v.hook]===v.i).length;
 const ra=live.reduce((a,v)=>a+v.ads,0),run=ra?live.reduce((a,v)=>a+v.days*v.ads,0)/ra:null;
 const dv=live.filter(v=>v.dur),dur=dv.length?dv.reduce((a,v)=>a+v.dur,0)/dv.length:null;
 const w=n=>`flex:${Math.max(n,1e-4)} 1 0`;
 const head=el("div",{class:"fgrp"},el("div",{style:w(O.n)},el("b",{text:fmt(O.n)})," "+__("Old videos")+` (${pf(O.n)}) · `+__("{a} of ads",{a:pa(O.ads)})),
  el("div",{style:w(N.n)},el("b",{text:fmt(N.n)})," "+__("New content")+` (${pf(N.n)}) · `+__("{a} of ads",{a:pa(N.ads)})));
 // segment width = share of video files; the label is the count and that share, shortened when the segment is narrow
 const bar=el("div",{class:"fbar"});FROWS.forEach(([k,l,col])=>{const n=c[k].n;if(!n)return;const sh=n/F;
  bar.append(el("div",{style:w(n)+`;background:${col}`,text:sh>=.06?`${fmt(n)} · ${pf(n)}`:sh>=.025?fmt(n):"",
   title:__("{l}: {n} files ({p}), {a} ads ({q})",{l,n:fmt(n),p:pf(n),a:fmt(c[k].ads),q:pa(c[k].ads)})}))});
 const tab=(g,title,T)=>{const t=el("table",{class:"ftab"},el("tr",{},el("th",{text:""}),el("th",{text:__("files")}),el("th",{text:__("ads|count")}),el("th",{text:__("share of ads")})));
  FROWS.filter(r=>r[3]===g).forEach(([k,l,col])=>t.append(el("tr",{},el("td",{},el("i",{style:`background:${col}`}),l),el("td",{class:"n",text:fmt(c[k].n)}),el("td",{class:"n",text:fmt(c[k].ads)}),el("td",{class:"n",text:pa(c[k].ads)}))));
  t.append(el("tr",{class:"tot"},el("td",{text:__("total|sum")}),el("td",{class:"n",text:fmt(T.n)}),el("td",{class:"n",text:fmt(T.ads)}),el("td",{class:"n",text:pa(T.ads)})));
  return el("div",{},el("h3",{text:title}),t)};
 const kp=(v,l)=>el("div",{class:"kpi"},el("div",{class:"v",text:v}),el("div",{class:"l",text:l}));
 document.getElementById("fun").replaceChildren(el("h2",{text:__("What ran in the period")}),
  el("div",{class:"fsub",text:__("Ads shown from {a} to {b}. Data as of {d}.",{a:dshow(p0),b:dshow(p1),d:dshow(D.snap)})}),
  el("div",{class:"ftop"},el("span",{},el("span",{class:"big",text:fmt(ads)}),el("span",{class:"lab",text:__("video ads")})),el("span",{class:"arr",text:"→"}),
   el("span",{},el("span",{class:"big",text:fmt(F)}),el("span",{class:"lab",text:__("video files")}))),
  head,bar,el("div",{class:"fcols"},tab(0,__("Old videos"),O),tab(1,__("New content"),N)),
  el("div",{class:"fk"},kp(fmt(nb),__("new bodies made")),kp(fmt(nh),__("new hooks made")),
   kp(run==null?"—":__("{n} d",{n:nf(run,0)}),__("average ad run time")),kp(dur==null?"—":__("{n} s",{n:nf(dur,0)}),__("average video length"))))}

function render(){syncKind();const vs=filtered();
 funnel();
 const bd=groups(vs,"body");
 breakdown(vs);
 // table
 document.getElementById("tabnote").replaceChildren(...notes(NOTES[st.tab]));
 let node;if(st.tab==="hooks")node=table(groups(vs,"hook").filter(g=>g.videos>=st.min||g.id==="none"),COLS.hooks,"hooks",true);
 else if(st.tab==="bodies")node=table(bd.filter(g=>g.videos>=st.min),COLS.bodies,"bodies",true);
 else node=table(vs.slice(),COLS.videos,"videos",false);
 document.getElementById("tbl").replaceChildren(node)}
// legend: two columns, items are clickable and work as the creative type filter
function legendItem(i){const kd=KINDS[i];const b=el("button",{class:"lgd-item","aria-pressed":"false",title:__("Show only this type")},
  el("i",{class:"sw",style:`background:${KCOL[i]}`}),el("div",{},el("b",{text:kl(kd)}),el("span",{text:KDESC[kd]})));
 b.onclick=()=>{st.kind.has(kd)?st.kind.delete(kd):st.kind.add(kd);render()};return b}
document.getElementById("lg-kind").append(
 el("div",{class:"lgd-col"},el("h3",{text:__("New content")}),...[0,1,2].map(legendItem)),
 el("div",{class:"lgd-col"},el("h3",{text:__("Same content, new file")}),...[3,4].map(legendItem)));
initBreakdown();addEventListener("resize",render);render();
</script></body></html>
"""


def write_html(D, out, title):
    data = json.dumps(D, ensure_ascii=False, default=str).replace("</", "<\\/")
    open(out, "w").write(PAGE.replace("__I18N__", i18n.snippet("hooks")).replace("__TITLE__", title).replace("__DATA__", data))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--emb-dir", required=True)
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--lang")
    ap.add_argument("--db", default="data/adlib.duckdb")
    ap.add_argument("--out", default="data/reports/hooks.html")
    ap.add_argument("--json", help="save the report data as JSON")
    ap.add_argument("--title", default="Whiteout Survival, iOS")
    ap.add_argument("--window-start", help="date from which ads are in the sample (the app's date_min): where charts start")
    ap.add_argument("--countries", help="collection countries, comma-separated (for the caption)")
    a = ap.parse_args()
    V = json.load(open(a.manifest))
    D = build(V, a.emb_dir, json.load(open(a.pairs)), a.db, a.lang, a.window_start,
              a.countries.split(",") if a.countries else None)
    if a.json:
        json.dump(D, open(a.json, "w"), ensure_ascii=False, default=str)
    write_html(D, a.out, a.title)
    vs = D["videos"]
    print(f"hook groups {D['n_hooks']}, hook-hook links {D['hook_edges']}, bodies {D['n_bodies']}")
    print(collections.Counter(v["kind"] for v in vs))
    hc = collections.Counter(v["hook"] for v in vs if v["hook"] is not None)
    print("largest hooks:", hc.most_common(10))
    print(a.out)
