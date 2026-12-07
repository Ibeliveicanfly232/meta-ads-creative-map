"""Древо креативов: исходный ролик -> вариации (новый хук, локализация, наложения).

Связь «то же тело» и граница хука — по выравниванию кадров (align.py): цепочка почти одинаковых кадров
с постоянным сдвигом по времени. Хук ролика — всё до начала общего тела.
Корень группы — ролик с самым ранним запуском; остальные висят под тем роликом, с которым у них найдено общее тело.

    python tree.py --manifest data/reports/subset.json --emb-dir data/embeddings/subset16 \
        --out data/reports/tree_subset16.html
"""
import argparse
import html
import json
import os

import duckdb

import align


def clear(d, min_share=0.6):
    """Язык окна, если он явно преобладает (≥60%), иначе None: смесь языков в коротком хуке — не вывод."""
    k = next(iter(d), None) if d else None
    return k if k and d[k] >= min_share else None


def load_rel(V, emb_dir, pairs_path):
    """Связи «общее тело»: из готового pairs.json (bodies.py) или считаем выравниванием здесь."""
    rel = {}
    if pairs_path:
        for p in json.load(open(pairs_path))["pairs"]:
            if p["kind"] == "body":
                rel[(p["x"], p["y"])] = (p["model"], p)
    else:
        for (x, y), res in align.pairs(V, emb_dir).items():
            k, r = align.same_body(res)
            if r:
                rel[(x, y)] = (k, r)
    for (x, y), (k, r) in list(rel.items()):
        rel[(y, x)] = (k, dict(r, start_a=r["start_b"], start_b=r["start_a"], shift=-r["shift"]))
    return rel


def main(manifest, emb_dir, dbp, out, pairs_path=None, singles=True, lang_path=None):
    V = json.load(open(manifest))
    con = duckdb.connect(dbp, read_only=True)
    meta = {}
    for v in V:
        for ad in v["ads"]:
            meta[ad] = con.execute("""SELECT ad_delivery_start_time::date, ad_delivery_stop_time::date,
                   trim(json_extract_string(link_titles,'$[0]')), trim(json_extract_string(bodies,'$[0]')),
                   json_extract_string(languages,'$[0]'), eu_total_reach FROM ads WHERE id = ?""", [ad]).fetchone()
    md5s = [v["md5"] for v in V]
    n = len(V)
    # язык по видеоряду (lang.py) — основной; languages объявления — запасной
    vl = {r["md5"]: r for r in json.load(open(lang_path))} if lang_path and os.path.exists(lang_path) else {}
    src_ru = {"speech": "озвучка", "text": "текст в кадре", "endcard_speech": "эндкард, озвучка",
              "endcard_text": "эндкард, текст"}

    def vlang(i):
        s_ = vl.get(md5s[i], {})
        return (s_["lang"], src_ru[s_["lang_src"]]) if s_.get("lang") else (meta[V[i]["ads"][0]][4], "объявление")
    rel = load_rel(V, emb_dir, pairs_path)  # (i, j) -> (модель, результат, ориентированный так, что a = i)
    bodies = json.load(open(pairs_path)).get("bodies") if pairs_path else None
    centers = {}
    if bodies:
        # тела из bodies.py (звёзды): оставляем только связи центр–участник, корень — центр
        keep = {(m, b["center"]) for b in bodies for m in b["members"]}
        keep |= {(c, m) for m, c in keep}
        rel = {k: v for k, v in rel.items() if k in keep}
        centers = {b["center"] for b in bodies}
    hook = {}
    for (i, j), (k, r) in rel.items():
        hook[i] = min(hook.get(i, 99.0), r["start_a"])

    parent = list(range(n))

    def f(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i, j in rel:
        parent[f(i)] = f(j)
    groups = {}
    for i in range(n):
        groups.setdefault(f(i), []).append(i)

    def start(i):
        return min(meta[a][0] for a in V[i]["ads"] if meta.get(a))

    def root_of(g):
        c = [i for i in g if i in centers]
        return c[0] if c else min(g, key=start)

    def thumb(i, k):
        return f"../frames/{md5s[i]}/h_{k:03d}.jpg"

    def card(i, par=None):
        ad = V[i]["ads"][0]
        st, sp, title, body, lang, reach = meta[ad]
        lv, lsrc = vlang(i)
        s_ = vl.get(md5s[i], {})
        tags = []
        hl = clear(s_.get("hook_speech") or s_.get("hook_text"))
        bl = clear(s_.get("body_speech") or s_.get("body_text"))
        if hl and bl and hl != bl:
            tags.append(f"хук {hl}, тело {bl}")
        if s_ and s_.get("speech_s", 0) < 3:
            tags.append("без озвучки")
        if i in hook:
            tags.append("без хука" if hook[i] <= align.NO_HOOK_S else f"хук 0–{hook[i]:.1f} с")
        if par is not None:
            k, r = rel[(i, par)]
            tags.append(align.kind(r))
            if r.get("mirror"):
                tags.append("зеркально (отражён по горизонтали)")
            tags.append(f"тело с {r['start_a']:.1f} с, у …{V[par]['ads'][0][-5:]} с {r['start_b']:.1f} с")
            lp, tp = vlang(par)[0], meta[V[par]["ads"][0]][2]
            if vlang(i)[0] != lp:
                tags.append(f"язык {lp}→{vlang(i)[0]}")
            if title != tp:
                tags.append("другой заголовок")
            tags.append(f"{k}: {r['n']} общих кадров")
        imgs = "".join(f'<img src="{thumb(i, k)}">' for k in (1, 5, 9, 17, 33) if os.path.exists(
            os.path.join(os.path.dirname(out), thumb(i, k))))
        link = f"https://www.facebook.com/ads/library/?id={ad}"
        return (f'<div class="card"><div class="imgs">{imgs}</div><div class="meta">'
                f'<a href="{link}" target="_blank">…{ad[-5:]}</a> · {st}{" — " + str(sp) if sp else " · активно"} · '
                f'видео: {lv or "?"} ({lsrc}) · объявл.: {lang or "?"} · охват {reach or 0:,}'.replace(",", " ") +
                f'<br><b>{html.escape(title or "")}</b><br><span class="b">{html.escape((body or "")[:90])}</span><br>'
                + "".join(f'<span class="tag">{html.escape(t)}</span>' for t in tags) + "</div></div>")

    def subtree(i, par, seen):
        kids = sorted((j for (a, j) in rel if a == i and j not in seen), key=start)
        seen.update(kids)
        inner = "".join(f"<li>{subtree(j, i, seen)}</li>" for j in kids)
        return card(i, par) + (f"<ul>{inner}</ul>" if inner else "")

    trees = sorted(groups.values(), key=lambda g: (-len(g), min(start(i) for i in g)))
    parts = []
    for g in trees:
        if len(g) == 1 and not singles:
            continue
        root = root_of(g)
        parts.append(f'<div class="tree">{subtree(root, None, {root})}</div>')
    multi = sum(1 for g in trees if len(g) > 1)
    page = f"""<!doctype html><meta charset="utf-8"><title>Древо креативов</title>
<style>body{{font:14px -apple-system,sans-serif;margin:20px;background:#f6f6f6}}
.tree{{background:#fff;border-radius:8px;padding:10px;margin:0 0 14px;box-shadow:0 1px 3px #0002}}
ul{{list-style:none;margin:6px 0 0 28px;padding-left:16px;border-left:2px solid #999}}
li{{margin:8px 0;position:relative}} li:before{{content:"";position:absolute;left:-16px;top:40px;width:14px;border-top:2px solid #999}}
.card{{display:flex;gap:10px;align-items:flex-start}} .imgs img{{height:96px;margin-right:2px;border-radius:3px}}
.meta{{max-width:560px}} .b{{color:#666;font-size:12px}}
.tag{{display:inline-block;background:#e8f0fe;color:#1a4fb3;border-radius:10px;padding:1px 8px;margin:4px 4px 0 0;font-size:12px}}
.note{{color:#555;max-width:900px}}</style>
<h1>Древо креативов WOS iOS ({n} роликов)</h1>
<p class="note">Корень — {'центр тела (с ним напрямую совпадают все ветки)' if centers else 'самый ранний запуск ролика с этим телом'}. Ветки — ролики с тем же телом: найдена цепочка почти одинаковых
кадров с постоянным сдвигом по времени (SSCD/DINOv3). Хук — всё до начала общего тела. Превью: 0 / 2 / 4 / 8 / 16 с.
Деревьев с вариациями: {multi}, одиночных роликов: {len(trees) - multi}.</p>
{"".join(parts)}"""
    open(out, "w").write(page)
    print(f"деревьев с вариациями {multi}, одиночных {len(trees) - multi}; {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--emb-dir", required=True)
    ap.add_argument("--db", default="data/adlib.duckdb")
    ap.add_argument("--out", default="data/reports/tree.html")
    ap.add_argument("--pairs", help="готовые связи из bodies.py (иначе выравнивание всех пар здесь)")
    ap.add_argument("--no-singles", action="store_true", help="не выводить ролики без общего тела")
    ap.add_argument("--lang", help="сводка lang.py — язык по видеоряду")
    a = ap.parse_args()
    main(a.manifest, a.emb_dir, a.db, a.out, a.pairs, not a.no_singles, a.lang)
