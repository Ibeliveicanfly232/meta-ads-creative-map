"""Тела и хуки по всем роликам приложения: какие ролики делят тело, какие хуки к нему клеят и на каких языках.

1. Отбор кандидатов: пары роликов, где хотя бы MIN_FRAMES кадров одного имеют почти одинаковый кадр в другом
   (по самому мягкому строгому порогу модели). Считается одной матрицей на MPS, без перебора всех пар в Python.
2. Выравнивание кандидатов (align.py): цепочка кадров с постоянным сдвигом, начало тела, длина хука.
3. Тип связи:
   - «общий хук»: цепочка начинается с 0 с в обоих роликах и кончается до середины — совпадает только начало;
   - «тело»: цепочка покрывает ≥ BODY_OV части каждого ролика после его хука — почти весь ролик после хука тот же;
   - «общий кусок»: совпадает только часть геймплея (ролики смонтированы из одного материала по-разному).
4. Тела собираются звездой, а не цепочкой: центр — ролик с наибольшим числом связей «тело», в его тело входят
   ролики, напрямую связанные с центром. Цепочка A~B~C через частичные совпадения склеивала разные ролики в одну
   группу. Семейство — всё, что связано любыми совпадениями тела или куска (общий материал).

    python bodies.py --manifest data/reports/wos_ios_all.json --emb-dir data/embeddings/wos_ios \
        --out data/reports/bodies_wos_ios.md --pairs data/reports/pairs_wos_ios.json [--reuse]
"""
import argparse
import collections
import json
import os
import statistics
import time

import duckdb
import numpy as np
import torch
from PIL import Image

import align

DEV = "mps" if torch.backends.mps.is_available() else "cpu"
BODY_OV = 0.6     # доля ролика после хука, которую должна покрыть цепочка, чтобы считать тело тем же
ENDCARD_S = 5     # последние секунды, которые не нарезаются (см. analyze.py)


def _gray(md5, t):
    """Кадр в оттенках серого 36×64 (для проверки зеркала по пикселям; SSCD и DINOv3 к отражению почти нечувствительны)."""
    p = f"data/frames/{md5}/h_{int(round(t / 0.5)) + 1:03d}.jpg" if t < 30 else \
        f"data/frames/{md5}/t_{int(round((t - 30) / 5)) + 1:03d}.jpg"
    try:
        a = np.asarray(Image.open(p).convert("L").resize((36, 64)), np.float32)
    except FileNotFoundError:
        return None
    return a - a.mean()


def mirrored(p, V):
    """Зеркало: на выровненных кадрах общего тела отражённый по горизонтали кадр B похож на кадр A сильнее прямого.
    На проверенном теле зеркальные ролики дают это в 95% кадров, обычные — в 0–11%."""
    ma, mb = V[p["x"]]["md5"], V[p["y"]]["md5"]
    ts = list(np.arange(p["start_a"], min(p["end_a"], 29.5) + 0.01, 2.0)) + list(range(30, int(p["end_a"]) + 1, 5))
    wins = []
    for t in ts:
        tb = t + p["shift"]
        if tb < 0:
            continue
        if tb >= 30:
            tb = 30 + 5 * round((tb - 30) / 5)
        A, B = _gray(ma, t), _gray(mb, tb)
        if A is None or B is None:
            continue
        nd = np.linalg.norm(A) * np.linalg.norm(B) + 1e-6
        wins.append(float((A * B[:, ::-1]).sum() / nd) > float((A * B).sum() / nd) + 0.05)
    return len(wins) >= 5 and float(np.mean(wins)) >= 0.7


def candidates(E, md, order, thr, min_frames=align.MIN_FRAMES):
    """Пары (x, y), x < y: у обоих роликов ≥ min_frames кадров с двойником ≥ thr в другом."""
    pos = {m: i for i, m in enumerate(order)}
    vid = np.array([pos.get(m, -1) for m in md])
    keep = vid >= 0
    Et = torch.from_numpy(E[keep]).to(DEV)
    vid = vid[keep]
    vt = torch.from_numpy(vid).to(DEV)
    n = len(order)
    cnt = torch.zeros(n, n, device=DEV)
    for a in np.unique(vid):
        fa = Et[vt == a]
        best = torch.full((fa.shape[0], n), -1.0, device=DEV)
        best.scatter_reduce_(1, vt.expand(fa.shape[0], -1), fa @ Et.T, reduce="amax")
        cnt[a] = (best >= thr).sum(0).float()
    cnt.fill_diagonal_(0)
    c = cnt.cpu().numpy()
    ok = np.minimum(c, c.T) >= min_frames
    return {(int(x), int(y)) for x, y in zip(*np.where(np.triu(ok, 1)))}


def body_overlap(p, dur_a, dur_b):
    """Какую долю ролика после хука покрывает цепочка (минимум по двум роликам)."""
    ra = max(dur_a - ENDCARD_S - p["start_a"], 1)
    rb = max(dur_b - ENDCARD_S - p["start_b"], 1)
    return min(min((p["end_a"] - p["start_a"]) / ra, 1), min((p["end_b"] - p["start_b"]) / rb, 1))


def relation(p, dur_a, dur_b):
    if p["start_a"] <= align.NO_HOOK_S and p["start_b"] <= align.NO_HOOK_S and \
            p["end_a"] < 0.5 * dur_a and p["end_b"] < 0.5 * dur_b:
        return "hook"
    return "body" if body_overlap(p, dur_a, dur_b) >= BODY_OV else "part"


def compute_pairs(V, emb_dir):
    t0 = time.time()
    order = [v["md5"] for v in V]
    data = {k: align.load(emb_dir, k) for k in ("sscd", "dinov3_s16")}
    cand = set()
    for k, (E, md, t) in data.items():
        c = candidates(E, md, order, min(align.THR[k]))
        print(f"{k}: кандидатов {len(c)}", flush=True)
        cand |= c
    print(f"кандидатов всего {len(cand)} из {len(V) * (len(V) - 1) // 2}, {time.time() - t0:.0f} с", flush=True)
    idx = {k: {m: np.where(md == m)[0] for m in order} for k, (E, md, t) in data.items()}
    rel = []
    for x, y in sorted(cand):
        res = {}
        for k, (E, md, t) in data.items():
            a, b = idx[k][order[x]], idx[k][order[y]]
            res[k] = align.align_ladder(E[a], t[a], E[b], t[b], k)
        k, r = align.same_body(res)
        if r:
            # конец общего тела уточняем по SSCD вперёд по диагонали (хвост редкий, наложения мешают строгому порогу)
            Es, mds, ts = data["sscd"]
            a, b = idx["sscd"][order[x]], idx["sscd"][order[y]]
            end_a = align.extend_forward(Es[a] @ Es[b].T, ts[a], ts[b], r["shift"], r["end_a"])
            r = dict(r, end_a=max(r["end_a"], end_a), end_b=max(r["end_b"], end_a + r["shift"]))
            rel.append(dict(x=x, y=y, model=k, how=align.kind(r),
                            **{f: r[f] for f in ("shift", "start_a", "start_b", "end_a", "end_b", "n", "consist", "thr")}))
    print(f"связей: {len(rel)}, {time.time() - t0:.0f} с", flush=True)
    return rel, len(cand)


def star_clusters(n, edges, start):
    """Звёзды: центр — ролик с наибольшим числом ещё не разобранных соседей (при равенстве — ранний запуск)."""
    nb = collections.defaultdict(set)
    for x, y in edges:
        nb[x].add(y)
        nb[y].add(x)
    left = set(nb)
    out = []
    while left:
        c = max(left, key=lambda i: (len(nb[i] & left), -start(i).toordinal()))
        members = sorted(nb[c] & left)
        if not members:
            break
        out.append(dict(center=c, members=members))
        left -= {c, *members}
    return out


def components(n, edges):
    par = list(range(n))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for x, y in edges:
        par[f(x)] = f(y)
    g = collections.defaultdict(list)
    for i in range(n):
        g[f(i)].append(i)
    return [v for v in g.values() if len(v) > 1]


SRC = {"speech": "озвучка", "text": "текст в кадре", "endcard_speech": "озвучка эндкарда",
       "endcard_text": "текст эндкарда", "ad": "languages объявления"}


def load_lang(path):
    """Язык по видеоряду из lang.py: {md5: сводка}. Нет файла — пусто (тогда язык берётся из объявлений)."""
    if not path or not os.path.exists(path):
        return {}
    return {r["md5"]: r for r in json.load(open(path))}


def top(d, min_share=0.6):
    """Язык окна, если он явно преобладает (≥60%), иначе None: смесь языков в коротком хуке — не вывод."""
    k = next(iter(d), None) if d else None
    return k if k and d[k] >= min_share else None


def report(V, rel, ncand, dbp, manifest, out, pairs_out, lang_path=None):
    n = len(V)
    for p in rel:
        p["kind"] = relation(p, V[p["x"]]["dur"] or 0, V[p["y"]]["dur"] or 0)
        p["overlap"] = round(body_overlap(p, V[p["x"]]["dur"] or 0, V[p["y"]]["dur"] or 0), 3)

    con = duckdb.connect(dbp, read_only=True)
    vinfo = []
    for v in V:
        m = [con.execute("""SELECT ad_delivery_start_time::date, ad_delivery_stop_time IS NULL,
                coalesce(json_extract_string(languages,'$[0]'), '?'), coalesce(eu_total_reach, 0)
                FROM ads WHERE id = ?""", [ad]).fetchone() for ad in v["ads"]]
        m = [r for r in m if r]
        langs = collections.Counter(r[2] for r in m)
        vinfo.append(dict(start=min(r[0] for r in m), active=sum(r[1] for r in m), ad_lang=langs.most_common(1)[0][0],
                          reach=sum(r[3] for r in m), ads=len(v["ads"])))
    # язык ролика: основной сигнал — сам видеоряд (озвучка, текст в кадре), languages объявления — запасной
    vl = load_lang(lang_path)
    for v, vi in zip(V, vinfo):
        s_ = vl.get(v["md5"], {})
        vi["lang"], vi["src"] = (s_["lang"], s_["lang_src"]) if s_.get("lang") else (vi["ad_lang"], "ad")
        vi["hook_lang"] = top(s_.get("hook_speech")) or top(s_.get("hook_text"))
        vi["body_lang"] = top(s_.get("body_speech")) or top(s_.get("body_text"))
        vi["voice"] = s_.get("speech_s", 0) >= 3

    def lang(i):
        return vinfo[i]["lang"]

    def start(i):
        return vinfo[i]["start"]

    E = {}
    for p in rel:
        E[(p["x"], p["y"])] = p
        E[(p["y"], p["x"])] = dict(p, x=p["y"], y=p["x"], start_a=p["start_b"], start_b=p["start_a"],
                                   end_a=p["end_b"], end_b=p["end_a"], shift=-p["shift"])
    body_e = [(p["x"], p["y"]) for p in rel if p["kind"] == "body"]
    bodies = sorted(star_clusters(n, body_e, start), key=lambda b: -len(b["members"]))
    fams = sorted(components(n, [(p["x"], p["y"]) for p in rel if p["kind"] in ("body", "part")]), key=len, reverse=True)
    fam_of = {i: k for k, g in enumerate(fams) for i in g}

    # хук каждого ролика — относительно центра его тела; у центра — самое раннее начало тела по его участникам
    hook = {}
    for b in bodies:
        c = b["center"]
        for m in b["members"]:
            e = E[(m, c)]
            hook[m] = e["start_a"]
            hook[c] = min(hook.get(c, 99.0), e["start_b"])
    in_bodies = {i for b in bodies for i in (b["center"], *b["members"])}
    for b in bodies:
        for m in b["members"]:
            x, y = min(m, b["center"]), max(m, b["center"])
            p = E[(x, y)]
            p["mirror"] = mirrored(p, V)
            E[(y, x)]["mirror"] = p["mirror"]
    mirror_of = {m for b in bodies for m in b["members"] if E[(m, b["center"])].get("mirror")}
    edges_cm = [E[(m, b["center"])] for b in bodies for m in b["members"]]

    def has_hook(i):
        return hook.get(i, 0) > align.NO_HOOK_S

    def short_how(h):
        return "разные хуки, тело сдвинуто" if h.startswith("разные хуки") else h

    L = [f"# Тела и хуки: {manifest}\n",
         f"Роликов: {n}, объявлений: {sum(v['ads'] for v in vinfo)}. Кандидатов на выравнивание: {ncand}. "
         f"Связей: тело — {len(body_e)}, общий кусок геймплея — {sum(p['kind'] == 'part' for p in rel)}, "
         f"общий хук на разных телах — {sum(p['kind'] == 'hook' for p in rel)}.\n",
         f"Тело = центральный ролик и ролики, у которых после хука ≥{BODY_OV:.0%} совпадает с ним кадр в кадр. "
         "Семейство = ролики, смонтированные из общего геймплейного материала (совпадает хотя бы кусок).\n",
         "## Итого\n",
         f"- Роликов, чьё тело повторяется в другом ролике: {len(in_bodies)} из {n} ({len(in_bodies) / n:.0%}).",
         f"- Тел с ≥2 роликами: {len(bodies)}. Размер: "
         + ", ".join(f"{k} — {v}" for k, v in sorted(collections.Counter(len(b['members']) + 1 for b in bodies).items(),
                                                     reverse=True)) + " (роликов — тел).",
         f"- Семейств общего материала: {len(fams)}, крупнейшие: {', '.join(str(len(g)) for g in fams[:6])} роликов.",
         f"- Роликов без повторов: {n - len(set(fam_of) | in_bodies)}.",
         f"- Зеркальных (отражённых по горизонтали) вариантов: {len(mirror_of)} "
         f"в {sum(1 for b in bodies if any(m in mirror_of for m in b['members']))} телах.",
         "- Как отличается ролик от центра своего тела: " + ", ".join(
             f"{k} — {v}" for k, v in collections.Counter(short_how(e["how"]) for e in edges_cm).most_common()) + ".\n"]

    # языки
    L += ["## Языки\n",
          ("Язык ролика — по самому видеоряду (lang.py): озвучка, если речи вне эндкарда ≥3 с; иначе текст в кадре; "
           "иначе озвучка или текст эндкарда; если в ролике нет ни речи, ни текста — languages объявления. "
           if vl else "Язык ролика — самый частый languages его объявлений (lang.py не запускался). ")
          + f"«Свой хук» — тело начинается позже {align.NO_HOOK_S:g} с (относительно центра тела).\n",
          "| язык | роликов | по озвучке | по тексту в кадре | только по эндкарду | по объявлению | в телах | "
          "со своим хуком | медиана хука, с |", "|---|---|---|---|---|---|---|---|---|"]
    by_lang = collections.defaultdict(list)
    for i in range(n):
        by_lang[lang(i)].append(i)
    for lg, items in sorted(by_lang.items(), key=lambda kv: -len(kv[1])):
        gi = [i for i in items if i in in_bodies]
        hk = [hook[i] for i in gi if has_hook(i)]
        src = collections.Counter(vinfo[i]["src"] for i in items)
        L.append(f"| {lg} | {len(items)} | {src['speech']} | {src['text']} | "
                 f"{src['endcard_speech'] + src['endcard_text']} | {src['ad']} | {len(gi)} | {len(hk)} | "
                 + (f"{statistics.median(hk):.1f} |" if hk else "— |"))
    if vl:
        mism = [i for i in range(n) if vinfo[i]["src"] != "ad" and vinfo[i]["lang"] != vinfo[i]["ad_lang"]]
        L += [f"\nРоликов с озвучкой вне эндкарда: {sum(vinfo[i]['voice'] for i in range(n))} из {n}. "
              f"Язык видео не совпадает с languages объявления: {len(mism)} роликов — "
              + ", ".join(f"{k} — {v}" for k, v in collections.Counter(
                  f"объявл. {vinfo[i]['ad_lang']} → видео {vinfo[i]['lang']}" for i in mism).most_common(12)) + "."]
        hb = [i for i in range(n) if vinfo[i]["hook_lang"] and vinfo[i]["body_lang"]]
        hb_diff = [i for i in hb if vinfo[i]["hook_lang"] != vinfo[i]["body_lang"]]
        L += [f"\nХук и тело на разных языках (среди {len(hb)} роликов, где язык есть и в хуке, и в теле): "
              f"{len(hb_diff)}" + (" — " + ", ".join(f"{k} — {v}" for k, v in collections.Counter(
                  f"хук {vinfo[i]['hook_lang']} / тело {vinfo[i]['body_lang']}" for i in hb_diff).most_common(10))
                  if hb_diff else "") + ".\n"]
    loc = collections.Counter()
    for b in bodies:
        c = b["center"]
        for m in b["members"]:
            e = E[(m, c)]
            same = lang(m) == lang(c)
            if same:
                loc["тот же язык, " + ("другой хук" if has_hook(m) or e["start_b"] > align.NO_HOOK_S
                                       else "тот же ролик (перезапуск, другой текст/заголовок)")] += 1
            else:
                loc["другой язык, " + ("свой хук" if e["start_a"] > align.NO_HOOK_S or e["start_b"] > align.NO_HOOK_S
                                       else "тот же ролик (перевод субтитров/озвучки)")] += 1
    L += ["\nЧем ролик отличается от центра тела:\n", "| случай | роликов |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in loc.most_common()]
    pair_l = collections.Counter(f"{lang(b['center'])} → {lang(m)}" for b in bodies for m in b["members"]
                                 if lang(m) != lang(b["center"]))
    L += ["\nЯзык центра → язык варианта: " + ", ".join(f"{k} — {v}" for k, v in pair_l.most_common(15)) + ".\n"]

    # тела
    L += ["## Тела с наибольшим числом роликов\n",
          "Центр — ролик, с которым напрямую совпадают остальные. Охват — сумма EU-охвата объявлений.\n",
          "| # | центр | первый запуск | роликов | объявлений | активных | языки | со своим хуком | зеркальных | хуки, с | охват |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, b in enumerate(bodies[:40], 1):
        g = [b["center"], *b["members"]]
        hooks = sorted(hook[i] for i in g if has_hook(i))
        L.append(f"| {k} | [{V[b['center']]['ads'][0][-6:]}](https://www.facebook.com/ads/library/?id={V[b['center']]['ads'][0]}) | "
                 f"{min(start(i) for i in g)} | {len(g)} | {sum(vinfo[i]['ads'] for i in g)} | "
                 f"{sum(vinfo[i]['active'] for i in g)} | "
                 + ", ".join(f"{a} {c}" for a, c in collections.Counter(lang(i) for i in g).most_common()) + " | "
                 f"{len(hooks)} | {sum(m in mirror_of for m in b['members'])} | "
                 f"{', '.join(f'{h:g}' for h in hooks) or '—'} | "
                 f"{sum(vinfo[i]['reach'] for i in g):,} |".replace(",", " ").replace("|  ", "| "))

    # общие хуки
    hook_e = [(p["x"], p["y"]) for p in rel if p["kind"] == "hook"]
    hg = sorted(components(n, hook_e), key=len, reverse=True)
    body_of = {i: k for k, b in enumerate(bodies) for i in (b["center"], *b["members"])}
    L += ["\n## Общий хук на разных телах\n",
          f"Групп роликов с одинаковым началом и разным продолжением: {len(hg)}.\n",
          "| роликов | разных тел/одиночек | языки | пример |", "|---|---|---|---|"]
    for g in hg[:20]:
        L.append(f"| {len(g)} | {len({body_of.get(i, -1 - i) for i in g})} | "
                 + ", ".join(f"{a} {c}" for a, c in collections.Counter(lang(i) for i in g).most_common())
                 + f" | https://www.facebook.com/ads/library/?id={V[g[0]]['ads'][0]} |")
    open(out, "w").write("\n".join(L) + "\n")
    json.dump(dict(manifest=manifest, candidates=ncand, pairs=rel, bodies=bodies), open(pairs_out, "w"),
              ensure_ascii=False, indent=0, default=str)


def main(manifest, emb_dir, dbp, out, pairs_out, reuse, lang_path=None):
    t0 = time.time()
    V = json.load(open(manifest))
    if reuse and os.path.exists(pairs_out):
        d = json.load(open(pairs_out))
        rel, ncand = d["pairs"], d.get("candidates", 0)
    else:
        rel, ncand = compute_pairs(V, emb_dir)
    report(V, rel, ncand, dbp, manifest, out, pairs_out, lang_path)
    print(f"готово за {time.time() - t0:.0f} с: {out}, {pairs_out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--emb-dir", required=True)
    ap.add_argument("--db", default="data/adlib.duckdb")
    ap.add_argument("--out", default="data/reports/bodies.md")
    ap.add_argument("--pairs", default="data/reports/pairs.json")
    ap.add_argument("--reuse", action="store_true", help="взять пары из --pairs, не выравнивать заново")
    ap.add_argument("--lang", help="сводка lang.py (--out) — язык по видеоряду")
    a = ap.parse_args()
    main(a.manifest, a.emb_dir, a.db, a.out, a.pairs, a.reuse, a.lang)
