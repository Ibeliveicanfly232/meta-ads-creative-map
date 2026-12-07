"""Выравнивание кадров двух роликов: где у каждого начинается общее тело и где кончается хук.

Для пары роликов берём все пары кадров с почти одинаковым содержанием (cosine >= порога модели),
у каждой пары считаем сдвиг по времени (t_b - t_a) и голосуем за самый частый сдвиг.
Настоящее общее тело даёт цепочку совпадений с постоянным сдвигом; разные записи одной сцены
дают совпадения вразброс. Всё, что в ролике стоит до начала цепочки, — его хук.

Времена кадров (как в analyze.py): 0–30 с — каждые 0,5 с (seg h), дальше — каждые 5 с (seg t),
последние 5 с (эндкард) не берутся.

    python align.py --manifest data/reports/subset.json --emb-dir data/embeddings/subset16 \
        --out data/reports/align_subset16.md
"""
import argparse
import json

import numpy as np

# порог «почти одинаковый кадр» для каждой модели: по нему ищем цепочку.
# У SSCD лесенка: наложения (вебка, субтитры) опускают сходство одинаковых кадров до ~0.7,
# а на 0.65 уже теряется согласованность у пар без наложений. Пробуем от строгого к мягкому.
THR = {"sscd": (0.75, 0.70, 0.65), "dinov3_s16": (0.95,)}
# мягкий порог: от найденной цепочки идём назад по тому же сдвигу, пока кадры совпадают хотя бы так.
# На проверенных парах на диагонали тело даёт SSCD 0.63–0.84 / DINOv3 0.91–0.97, хук — SSCD ≤0.10 / DINOv3 ≤0.81.
EXT_THR = {"sscd": 0.45, "dinov3_s16": 0.88}
# продление вперёд (хвост) — только по SSCD: на проверенных парах тело по диагонали 0.57–0.73, разные записи 0.41–0.62
FWD_THR = 0.56
TOL_HEAD, TOL_TAIL = 1.0, 3.5  # допуск сдвига: кадры хвоста идут через 5 с, поэтому допуск шире
MIN_FRAMES = 6        # минимум кадров в цепочке (в каждом ролике)
MIN_SPAN = 4.0        # цепочка должна тянуться хотя бы 4 с
MIN_CONSIST = 0.6     # доля совпавших кадров, чей лучший двойник лежит на цепочке
# тело начинается не позже 2,5 с — хука нет. Начало тела считается относительно другого ролика, и если у того
# первые 1–2 с геймплея закрыты его собственным хуком, у этого ролика появляется «хук» 1,5–2 с, которого нет:
# на проверке такие «хуки» оказались продолжением того же геймплея или той же записи стримера без склейки.
NO_HOOK_S = 2.5


def load(emb_dir, key):
    z = np.load(f"{emb_dir}/{key}.npz")
    t = np.where(z["seg"] == "h", z["idx"] * 0.5, 30 + z["idx"] * 5.0)
    return z["emb"].astype(np.float32), z["md5"], t


def run_start(ts):
    """Первая секунда, с которой совпадения идут подряд (а не одиночный случайный кадр)."""
    ts = np.sort(ts)
    for x in ts:
        need, win = (3, 3.0) if x < 30 else (2, 10.0)
        if ((ts >= x) & (ts <= x + win)).sum() >= need:
            return float(x)
    return float(ts[0])


def extend_back(S, ta, tb, shift, start, ext_thr):
    """От начала цепочки идём назад по диагонали (t_b = t_a + shift), пока сходство >= ext_thr.
    Один провал подряд прощаем (смазанный кадр на склейке). Возвращает новое начало тела в A."""
    head_b = tb < 30
    best, misses = start, 0
    for ii in np.where(ta < start)[0][::-1]:
        target = ta[ii] + shift
        if target < 0:
            break
        jj = np.where(head_b & (np.abs(tb - target) <= 0.5))[0]
        if not len(jj):
            break
        if S[ii, jj].max() >= ext_thr:
            best, misses = float(ta[ii]), 0
        else:
            misses += 1
            if misses > 1:
                break
    return best


def extend_forward(S, ta, tb, shift, end, thr=None):
    """От конца цепочки идём вперёд по диагонали, пока сходство SSCD >= FWD_THR (один провал прощаем).
    Нужно для хвоста: там кадры раз в 5 с, а наложения (вебка, субтитры) опускают сходство ниже строгого порога.
    Только SSCD: у DINOv3 разные записи одной сцены дают по диагонали те же 0.9, что и одинаковые кадры."""
    thr = FWD_THR if thr is None else thr
    best, misses = end, 0
    for ii in np.where(ta > end)[0]:
        target = ta[ii] + shift
        tol = 0.5 if (ta[ii] < 30 and target < 30) else 2.5
        jj = np.where(np.abs(tb - target) <= tol)[0]
        if not len(jj):
            break
        if S[ii, jj].max() >= thr:
            best, misses = float(ta[ii]), 0
        else:
            misses += 1
            if misses > 1:
                break
    return best


def align(Ea, ta, Eb, tb, thr, ext_thr=None):
    """Цепочка совпадающих кадров с постоянным сдвигом. Возвращает dict или None, если совпадений нет."""
    S = Ea @ Eb.T
    i, j = np.where(S >= thr)
    if not len(i):
        return None
    d = tb[j] - ta[i]
    tol = np.where((ta[i] >= 30) | (tb[j] >= 30), TOL_TAIL, TOL_HEAD)
    cands = np.unique(np.round(d[ta[i] < 30] * 2) / 2) if (ta[i] < 30).any() else np.unique(d)
    votes = [len(np.unique(i[np.abs(d - c) <= tol])) for c in cands]
    c = cands[int(np.argmax(votes))]
    inl = np.abs(d - c) <= tol
    head = inl & (ta[i] < 30) & (tb[j] < 30)
    shift = float(np.median(d[head])) if head.any() else float(np.median(d[inl]))
    fa, fb = np.unique(i[inl]), np.unique(j[inl])
    # согласованность: у скольких совпавших кадров A лучший двойник лежит на цепочке
    matched = np.unique(i)
    best_j = S[matched].argmax(1)
    db_ = tb[best_j] - ta[matched]
    tol_b = np.where((ta[matched] >= 30) | (tb[best_j] >= 30), TOL_TAIL, TOL_HEAD)
    consist = float((np.abs(db_ - shift) <= tol_b).mean())
    span = float(ta[fa].max() - ta[fa].min())
    n = int(min(len(fa), len(fb)))
    valid = n >= MIN_FRAMES and span >= MIN_SPAN and consist >= MIN_CONSIST
    start_a, start_b = run_start(ta[fa]), run_start(tb[fb])
    if ext_thr is not None and start_a < 30:
        # уточняем начало тела шагом назад по диагонали; начало в B следует из начала в A и сдвига
        start_a = extend_back(S, ta, tb, shift, start_a, ext_thr)
        start_b = max(start_a + shift, 0.0)
    return dict(valid=valid, thr=thr, shift=shift, n=n, span=span, consist=consist,
                start_a=start_a, start_b=start_b,
                end_a=float(ta[fa].max()), end_b=float(tb[fb].max()),
                share_a=len(fa) / len(ta), share_b=len(fb) / len(tb))


def align_ladder(Ea, ta, Eb, tb, key):
    """Пробуем пороги модели от строгого к мягкому: первая засчитанная цепочка, иначе самая длинная."""
    best = None
    for thr in THR[key]:
        r = align(Ea, ta, Eb, tb, thr, EXT_THR[key])
        if r and r["valid"]:
            return r
        if r and (best is None or r["n"] > best["n"]):
            best = r
    return best


def kind(r):
    """Как вставлен хук: по началу тела в обоих роликах и сдвигу."""
    ha, hb = r["start_a"] > NO_HOOK_S, r["start_b"] > NO_HOOK_S
    if not ha and not hb:
        return "одинаковое начало"
    if abs(r["shift"]) <= TOL_HEAD:
        return "хук заменил начало, тело синхронно"
    if ha != hb:
        return "хук приклеен спереди"
    return f"разные хуки, тело сдвинуто на {abs(r['shift']):.1f} с"


def pairs(V, emb_dir, models=("sscd", "dinov3_s16")):
    """Все пары роликов по всем моделям: {(x, y): {model: dict|None}}."""
    out = {}
    data = {k: load(emb_dir, k) for k in models}
    md5s = [v["md5"] for v in V]
    for x in range(len(V)):
        for y in range(x + 1, len(V)):
            out[(x, y)] = {}
            for k, (E, md, t) in data.items():
                a, b = md == md5s[x], md == md5s[y]
                out[(x, y)][k] = align_ladder(E[a], t[a], E[b], t[b], k)
    return out


def same_body(res):
    """Пара — то же тело, если цепочка нашлась хотя бы у одной модели. Берём SSCD, если она есть."""
    for k in ("sscd", "dinov3_s16"):
        r = res.get(k)
        if r and r["valid"]:
            return k, r
    return None, None


def report(V, P, out):
    lab = [v["ads"][0][-5:] for v in V]
    L = ["# Выравнивание кадров: граница хука и тела\n",
         f"Роликов: {len(V)}, пар: {len(P)}. Пороги кадра: SSCD {' → '.join(map(str, THR['sscd']))}, "
         f"DINOv3 {' → '.join(map(str, THR['dinov3_s16']))}; граница тела уточняется по мягкому порогу "
         f"(SSCD {EXT_THR['sscd']}, DINOv3 {EXT_THR['dinov3_s16']}). "
         f"Цепочка засчитана, если в ней ≥{MIN_FRAMES} кадров, она тянется ≥{MIN_SPAN:.0f} с и у ≥{MIN_CONSIST:.0%} "
         "совпавших кадров лучший двойник лежит на ней. Хук ролика = всё до начала тела; "
         f"тело с {NO_HOOK_S:.0f} с или раньше = хука нет.\n",
         "## Пары с общим телом\n",
         "| пара | модель, порог | сдвиг, с | тело A с, с | тело B с, с | кадров в цепочке | тянется, с | согласованность | как вставлен хук |",
         "|---|---|---|---|---|---|---|---|---|"]
    found = []
    for (x, y), res in P.items():
        k, r = same_body(res)
        if r:
            found.append((x, y, k, r))
            L.append(f"| {lab[x]}–{lab[y]} | {k} {r['thr']} | {r['shift']:+.1f} | {r['start_a']:.1f} | {r['start_b']:.1f} | "
                     f"{r['n']} | {r['span']:.0f} | {r['consist']:.0%} | {kind(r)} |")
    if not found:
        L.append("| — | | | | | | | | |")
    L += ["\n## Обе модели по каждой паре с хоть какой-то цепочкой\n",
          "| пара | SSCD: кадров / согл. / сдвиг / засчитана | DINOv3: кадров / согл. / сдвиг / засчитана |",
          "|---|---|---|"]

    def cell(r):
        return "—" if not r else f"{r['n']} / {r['consist']:.0%} / {r['shift']:+.1f} / {'да' if r['valid'] else 'нет'}"
    rows = sorted(P.items(), key=lambda kv: -max((r or {}).get("n", 0) for r in kv[1].values()))
    for (x, y), res in rows:
        if max((r or {}).get("n", 0) for r in res.values()) < 3:
            continue
        L.append(f"| {lab[x]}–{lab[y]} | {cell(res.get('sscd'))} | {cell(res.get('dinov3_s16'))} |")
    L += ["\n## Хук каждого ролика в группах\n",
          "Длина хука = самое раннее начало общего тела по всем парам ролика.\n",
          "| ролик | хук, с | в паре с |", "|---|---|---|"]
    hook = {}
    for x, y, k, r in found:
        for a, s, o in ((x, r["start_a"], y), (y, r["start_b"], x)):
            if a not in hook or s < hook[a][0]:
                hook[a] = (s, o)
    for a, (s, o) in sorted(hook.items(), key=lambda kv: lab[kv[0]]):
        L.append(f"| {lab[a]} | {'нет' if s <= NO_HOOK_S else f'0–{s:.1f}'} | {lab[o]} |")
    open(out, "w").write("\n".join(L) + "\n")
    return found


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--emb-dir", required=True)
    ap.add_argument("--out", default="data/reports/align.md")
    a = ap.parse_args()
    V = json.load(open(a.manifest))
    P = pairs(V, a.emb_dir)
    found = report(V, P, a.out)
    print(f"пар с общим телом: {len(found)}; отчёт {a.out}")
