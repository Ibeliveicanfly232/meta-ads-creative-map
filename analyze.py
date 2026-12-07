"""Сравнение визуальных моделей на скачанных роликах.

Этапы (каждый можно запустить отдельно):
  frames   кадры уникальных роликов (по md5): 0–30 с — 2 кадра/с («хук»), после 30 с — 1 кадр в 5 с («тело»),
           последние 5 с (эндкард) не берём
  embed    эмбеддинги кадров моделями (MPS), L2-нормированные -> data/embeddings/<model>.npz
  compare  сходство ролик×ролик отдельно для хука и тела, пороги, группы, согласие моделей -> отчёт

    python analyze.py frames embed compare --platform ios
"""
import argparse
import glob
import itertools
import json
import os
import shutil
import subprocess
import time

import numpy as np
import torch
from PIL import Image

import db

FFMPEG = os.getenv("FFMPEG") or shutil.which("ffmpeg") or os.path.expanduser("~/.local/bin/ffmpeg")
FRAMES = "data/frames"
EMB = "data/embeddings"
HEAD_S, HEAD_FPS, TAIL_STEP, ENDCARD_S = 30, 2, 5, 5
MODELS = {
    "dinov3_s16": "vit_small_patch16_dinov3.lvd1689m",
    "pe_core_b16": "vit_pe_core_base_patch16_224.fb",
    "sscd": "models/sscd_disc_mixup.torchscript.pt",
}
DEV = "mps" if torch.backends.mps.is_available() else "cpu"


def videos(con, app, platform):
    """Уникальные ролики (md5) и объявления, в которых они крутятся."""
    rows = con.execute("""
        SELECT m.md5, any_value(m.file) AS file, max(m.duration_s) AS dur, list(m.ad_id ORDER BY m.ad_id) AS ads
        FROM media m JOIN ad_app a ON a.id = m.ad_id
        WHERE m.status = 'ok' AND a.app = ? AND a.platform = ?
        GROUP BY m.md5 ORDER BY m.md5""", [app, platform]).fetchall()
    return [dict(md5=r[0], file=r[1], dur=r[2], ads=r[3]) for r in rows]


# ---------- кадры ----------
def extract_frames(vids):
    t0 = time.time()
    for i, v in enumerate(vids):
        d = f"{FRAMES}/{v['md5']}"
        if os.path.exists(f"{d}/done"):
            continue
        os.makedirs(d, exist_ok=True)
        scale = "scale=-2:256"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", v["file"], "-t", str(HEAD_S),
                        "-vf", f"fps={HEAD_FPS},{scale}", "-q:v", "3", f"{d}/h_%03d.jpg"], check=True)
        tail_len = (v["dur"] or 0) - HEAD_S - ENDCARD_S
        if tail_len >= TAIL_STEP:
            # последние ENDCARD_S секунд не берём: эндкард у всех роликов игры одинаковый и склеивает всё со всем.
            # Хвост короче шага (TAIL_STEP) пропускаем: ffmpeg не даёт из него ни одного кадра и падает.
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", str(HEAD_S), "-t", f"{tail_len:.2f}", "-i", v["file"],
                            "-vf", f"fps=1/{TAIL_STEP},{scale}", "-q:v", "3", f"{d}/t_%03d.jpg"], check=True)
        open(f"{d}/done", "w").close()
        if i % 100 == 99:
            print(f"  кадры: {i + 1}/{len(vids)}", flush=True)
    return time.time() - t0


def frame_list(md5):
    d = f"{FRAMES}/{md5}"
    return sorted(glob.glob(f"{d}/h_*.jpg")), sorted(glob.glob(f"{d}/t_*.jpg"))


# ---------- эмбеддинги ----------
def load_model(key):
    if key == "sscd":
        m = torch.jit.load(MODELS[key], map_location="cpu")
        size, mean, std = 288, (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
    else:
        import timm
        m = timm.create_model(MODELS[key], pretrained=True, num_classes=0)
        cfg = m.pretrained_cfg
        size = cfg["input_size"][-1]
        mean, std = cfg["mean"], cfg["std"]
    m = m.eval().to(DEV)
    mean = torch.tensor(mean).view(1, 3, 1, 1).to(DEV)
    std = torch.tensor(std).view(1, 3, 1, 1).to(DEV)
    return m, size, mean, std


def to_tensor(paths, size):
    # кадр целиком сжимаем в квадрат (без обрезки), одинаково для всех роликов и моделей
    arr = np.stack([np.asarray(Image.open(p).convert("RGB").resize((size, size), Image.BICUBIC)) for p in paths])
    return torch.from_numpy(arr).permute(0, 3, 1, 2).float() / 255


@torch.no_grad()
def embed(vids, key, bs=64):
    t0 = time.time()
    # уже посчитанные ролики берём из npz: на сервере без видеокарты пересчёт всего каждый день слишком долгий
    path, old, want = f"{EMB}/{key}.npz", None, {v["md5"] for v in vids}
    if os.path.exists(path):
        z = np.load(path)
        keep = np.isin(z["md5"], list(want))
        old = {k: z[k][keep] for k in ("emb", "md5", "seg", "idx")}
        want -= set(old["md5"])
    items = []
    for v in vids:
        if v["md5"] not in want:
            continue
        h, t = frame_list(v["md5"])
        items += [(v["md5"], "h", i, p) for i, p in enumerate(h)] + [(v["md5"], "t", i, p) for i, p in enumerate(t)]
    if not items and old is not None:
        np.savez(path, **old)
        return time.time() - t0, 0, old["emb"].shape[1]
    m, size, mean, std = load_model(key)
    out = []
    for s in range(0, len(items), bs):
        x = to_tensor([it[3] for it in items[s:s + bs]], size).to(DEV)
        e = m((x - mean) / std)
        out.append(torch.nn.functional.normalize(e.float(), dim=-1).cpu().numpy().astype(np.float16))
    new = dict(emb=np.concatenate(out), md5=np.array([i[0] for i in items]), seg=np.array([i[1] for i in items]),
               idx=np.array([i[2] for i in items]))
    if old is not None and len(old["md5"]):
        new = {k: np.concatenate([old[k], new[k]]) for k in new}
    os.makedirs(EMB, exist_ok=True)
    np.savez(path, **new)
    return time.time() - t0, len(items), new["emb"].shape[1]


# ---------- сравнение ----------
def segment_sim(npz, seg, order):
    """Матрица сходства ролик×ролик: симметричное среднее лучших совпадений кадров (chamfer)
    и номер лучшего кадра (для примеров)."""
    mask = npz["seg"] == seg
    E = torch.from_numpy(npz["emb"][mask].astype(np.float32)).to(DEV)
    md5 = npz["md5"][mask]
    idx = npz["idx"][mask]
    pos = {m: i for i, m in enumerate(order)}
    vid = np.array([pos.get(m, -1) for m in md5])
    keep = vid >= 0
    E, vid, idx = E[torch.from_numpy(keep).to(DEV)], vid[keep], idx[keep]
    n = len(order)
    present = np.zeros(n, bool)
    present[np.unique(vid)] = True
    vid_t = torch.from_numpy(vid).to(DEV)
    S = torch.zeros(n, n, device=DEV)  # S[a,b] = среднее по кадрам a лучшего совпадения в b
    for a in np.unique(vid):
        fa = E[vid_t == a]
        sims = fa @ E.T  # кадры a × все кадры
        best = torch.full((fa.shape[0], n), -1.0, device=DEV)
        best.scatter_reduce_(1, vid_t.expand(fa.shape[0], -1), sims, reduce="amax")
        S[a] = best.mean(0)
    S = ((S + S.T) / 2).cpu().numpy()
    S[~present, :] = np.nan
    S[:, ~present] = np.nan
    np.fill_diagonal(S, np.nan)
    return S


def otsu(x, bins=200):
    x = x[np.isfinite(x)]
    hist, edges = np.histogram(x, bins=bins)
    mids = (edges[:-1] + edges[1:]) / 2
    w = np.cumsum(hist)
    mu = np.cumsum(hist * mids)
    wt, mt = w[-1], mu[-1]
    w0, w1 = w[:-1], wt - w[:-1]
    m0 = mu[:-1] / np.maximum(w0, 1)
    m1 = (mt - mu[:-1]) / np.maximum(w1, 1)
    return float(mids[np.argmax(w0 * w1 * (m0 - m1) ** 2)])


def components(n, pairs):
    parent = list(range(n))

    def f(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[f(a)] = f(b)
    return np.array([f(i) for i in range(n)])


def compare(vids, keys, report_path, timings):
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score
    t0 = time.time()
    order = [v["md5"] for v in vids]
    n = len(order)
    by_md5 = {v["md5"]: v for v in vids}
    res = {}
    for key in keys:
        npz = np.load(f"{EMB}/{key}.npz")
        for seg in ("h", "t"):
            S = segment_sim(npz, seg, order)
            nn = np.nanmax(S, axis=1)
            thr = otsu(nn)
            iu = np.triu_indices(n, 1)
            vals = S[iu]
            ok = np.isfinite(vals) & (vals >= thr)
            pairs = set(zip(iu[0][ok], iu[1][ok]))
            labels = components(n, pairs)
            sizes = np.bincount(np.unique(labels, return_inverse=True)[1])
            res[(key, seg)] = dict(S=S, thr=thr, pairs=pairs, labels=labels, groups=int((sizes > 1).sum()),
                                   in_groups=int(sizes[sizes > 1].sum()), clusters=len(sizes),
                                   q=np.nanpercentile(vals, [50, 90, 99, 99.9]))
    t_cmp = time.time() - t0

    L = ["# WOS iOS: сравнение визуальных моделей", ""]
    n_ads = sum(len(v["ads"]) for v in vids)
    L.append(f"Роликов (уникальных по md5): {n}, объявлений с ними: {n_ads}. "
             f"Кадры: 0–{HEAD_S} с по {HEAD_FPS} к/с (хук), дальше 1 кадр в {TAIL_STEP} с (тело); "
             f"последние {ENDCARD_S} с (эндкард) исключены; "
             f"роликов без тела (короче {HEAD_S + ENDCARD_S + 1} с): {sum(1 for v in vids if (v['dur'] or 0) <= HEAD_S + ENDCARD_S + 1)}.")
    L.append("Сходство двух роликов = симметричное среднее лучших совпадений кадров (cosine). "
             "Порог для каждой модели и сегмента: Оцу по распределению «лучший сосед» каждого ролика. "
             "Группа = связная компонента пар выше порога.\n")
    L.append("## 1. MD5\n")
    dup = [v for v in vids if len(v["ads"]) > 1]
    L.append(f"Одинаковых файлов в разных объявлениях: {len(dup)} роликов крутятся в {sum(len(v['ads']) for v in dup)} "
             f"объявлениях. Всего объявлений {n_ads} → уникальных файлов {n}.\n")
    L.append("## 2. Модели: пороги и группы\n")
    L.append("| модель | сегмент | порог | медиана пар | p99 пар | пар выше порога | групп (≥2) | роликов в группах | кластеров всего |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for (key, seg), r in res.items():
        L.append(f"| {key} | {'хук 0–30 с' if seg == 'h' else 'тело 30+ с'} | {r['thr']:.3f} | {r['q'][0]:.3f} | "
                 f"{r['q'][2]:.3f} | {len(r['pairs'])} | {r['groups']} | {r['in_groups']} | {r['clusters']} |")

    L.append("\n## 3. Согласие моделей\n")
    L.append("| сегмент | модели | ARI | NMI | Jaccard пар |")
    L.append("|---|---|---|---|---|")
    for seg in ("h", "t"):
        for a, b in itertools.combinations(keys, 2):
            ra, rb = res[(a, seg)], res[(b, seg)]
            ari = adjusted_rand_score(ra["labels"], rb["labels"])
            nmi = normalized_mutual_info_score(ra["labels"], rb["labels"])
            u = ra["pairs"] | rb["pairs"]
            jac = len(ra["pairs"] & rb["pairs"]) / len(u) if u else float("nan")
            L.append(f"| {'хук' if seg == 'h' else 'тело'} | {a} vs {b} | {ari:.2f} | {nmi:.2f} | {jac:.2f} |")

    L.append("\n## 4. «Новый хук на старом теле»\n")
    L.append("Пары роликов, у которых тело похоже (выше порога), а хук нет.\n")
    L.append("| модель | пар «то же тело» | из них с другим хуком | групп по телу, где внутри ≥2 разных хуков |")
    L.append("|---|---|---|---|")
    for key in keys:
        rt, rh = res[(key, "t")], res[(key, "h")]
        new_hook = [(a, b) for a, b in rt["pairs"] if (a, b) not in rh["pairs"]]
        multi = 0
        for g in np.unique(rt["labels"]):
            members = np.where(rt["labels"] == g)[0]
            if len(members) > 1 and len(np.unique(rh["labels"][members])) > 1:
                multi += 1
        L.append(f"| {key} | {len(rt['pairs'])} | {len(new_hook)} | {multi} |")

    L.append("\n## 5. Где модели не согласны (примеры)\n")
    link = lambda m: f"https://www.facebook.com/ads/library/?id={by_md5[order[m]]['ads'][0]}"
    ex = []
    for seg in ("h", "t"):
        for a, b in itertools.permutations(keys, 2):
            ra, rb = res[(a, seg)], res[(b, seg)]
            only = [p for p in ra["pairs"] if p not in rb["pairs"]]
            only.sort(key=lambda p: (ra["S"][p] - ra["thr"]) - (rb["S"][p] - rb["thr"]), reverse=True)
            for p in only[:1]:
                ex.append((seg, a, b, p, ra["S"][p], ra["thr"], rb["S"][p], rb["thr"]))
    for seg, a, b, (i, j), sa, ta, sb, tb in ex[:10]:
        L.append(f"- {'хук' if seg == 'h' else 'тело'}: {a} считает похожими ({sa:.3f} ≥ {ta:.3f}), "
                 f"{b} нет ({sb:.3f} < {tb:.3f}): {link(i)} и {link(j)}")

    if n <= 25:
        L.append("\n## 6. Матрицы сходства (маленькая выборка)\n")
        lab = [by_md5[m]["ads"][0][-5:] for m in order]
        L.append("Подписи — последние 5 цифр ad_id. Жирным — выше порога модели.\n")
        for (key, seg), r in res.items():
            L.append(f"**{key}, {'хук 0–30 с' if seg == 'h' else 'тело 30+ с'}, порог {r['thr']:.3f}**\n")
            L.append("| | " + " | ".join(lab) + " |")
            L.append("|---|" + "---|" * n)
            for i in range(n):
                cells = []
                for j in range(n):
                    x = r["S"][i, j]
                    cells.append("—" if not np.isfinite(x) else (f"**{x:.2f}**" if x >= r["thr"] else f"{x:.2f}"))
                L.append(f"| {lab[i]} | " + " | ".join(cells) + " |")
            L.append("")
        L.append("Пары, которые модель считает одним роликом/итерацией:\n")
        for (key, seg), r in res.items():
            ps = sorted(r["pairs"], key=lambda p: -r["S"][p])
            L.append(f"- {key}, {'хук' if seg == 'h' else 'тело'}: " +
                     (", ".join(f"{lab[a]}–{lab[b]} ({r['S'][a, b]:.2f})" for a, b in ps) or "нет"))
    L.append("\n## 7. Время\n")
    for k, v in timings.items():
        L.append(f"- {k}: {v}")
    L.append(f"- сравнение (все модели, оба сегмента): {t_cmp:.0f} с")
    text = "\n".join(L) + "\n"
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    open(report_path, "w").write(text)
    # группы для дальнейшего разбора
    groups = {f"{k}_{s}": {order[i]: int(r["labels"][i]) for i in range(n)} for (k, s), r in res.items()}
    json.dump(groups, open(report_path.replace(".md", "_groups.json"), "w"))
    print(text)


def main(stages, app, platform, keys, report, manifest=None):
    if manifest:
        vids = json.load(open(manifest))
    else:
        con = db.connect()
        vids = videos(con, app, platform)
        con.close()
    print(f"роликов (уникальных md5): {len(vids)}", flush=True)
    timings = {}
    path_t = f"{EMB}/timings.json"
    if os.path.exists(path_t):
        timings = json.load(open(path_t))
    if "frames" in stages:
        t = extract_frames(vids)
        nf = sum(len(sum(frame_list(v["md5"]), [])) for v in vids)
        timings["кадры"] = f"{t:.0f} с, {nf} кадров ({nf / max(len(vids), 1):.0f} на ролик)"
        print(timings["кадры"], flush=True)
    if "embed" in stages:
        for key in keys:
            t, nitems, dim = embed(vids, key)
            timings[f"эмбеддинги {key}"] = f"{t:.0f} с на {nitems} новых кадров ({nitems / max(t, 1e-9):.0f} кадр/с, размерность {dim}, {DEV})"
            print(timings[f"эмбеддинги {key}"], flush=True)
    os.makedirs(EMB, exist_ok=True)
    json.dump(timings, open(path_t, "w"), ensure_ascii=False, indent=1)
    if "compare" in stages:
        compare(vids, keys, report, timings)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stages", nargs="+", choices=["frames", "embed", "compare"])
    ap.add_argument("--app", default="Whiteout Survival")
    ap.add_argument("--platform", default="ios")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--report", default="data/reports/wos_ios_models.md")
    ap.add_argument("--manifest", help="JSON-список роликов (subset.py) вместо базы")
    ap.add_argument("--emb-dir", default=EMB)
    a = ap.parse_args()
    EMB = a.emb_dir
    main(a.stages, a.app, a.platform, a.models.split(","), a.report, a.manifest)
