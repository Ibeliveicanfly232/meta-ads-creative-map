"""Массовая загрузка видео объявлений из публичной Ad Library (без токена).

1. Ссылки: лента объявлений страницы по каждой стране (фильтр: видео, показ с date_min), с прокруткой;
   из JSON ленты берём ad_archive_id -> video_sd_url/video_hd_url. Оставшиеся открываем по одному
   (каждая такая страница приносит ещё соседние объявления).
2. Скачиваем SD (если нет — HD) в data/media/<out>/<ad_id>.mp4. Одинаковые по md5 файлы не дублируем:
   второй файл удаляется, в таблице указывается файл первого.
3. Таблица media в duckdb: ad_id, file, md5, mb, duration_s, w, h, fps, quality, status, error.

    python download_media.py --app "Whiteout Survival" --platform ios --page 101709235817625 --out wos_ios
"""
import argparse
import hashlib
import json
import os
import random
import time

import requests
from playwright.sync_api import sync_playwright

import db
import sample_media as sm

MEDIA_SCHEMA = """
CREATE TABLE IF NOT EXISTS media (
    ad_id VARCHAR PRIMARY KEY,
    file VARCHAR,
    md5 VARCHAR,
    mb DOUBLE,
    duration_s DOUBLE,
    w INTEGER,
    h INTEGER,
    fps DOUBLE,
    quality VARCHAR,
    status VARCHAR,
    error VARCHAR,
    downloaded_at TIMESTAMP DEFAULT current_timestamp
);
"""


def targets(con, app, platform):
    return [r[0] for r in con.execute(
        "SELECT id FROM ad_app WHERE app = ? AND platform = ? AND method IN ('store_id','official_page','payer+name') "
        "ORDER BY id", [app, platform]).fetchall()]


def parse_nodes(texts):
    out = []
    for b in texts:
        for line in b.splitlines():
            line = line.strip()
            if line[:1] in "{[":
                try:
                    sm._walk(json.loads(line), out)
                except ValueError:
                    pass
    return out


def pick_url(snapshot, prefer="sd"):
    vids = (snapshot.get("videos") or []) + [c for c in (snapshot.get("cards") or [])
                                             if c.get("video_sd_url") or c.get("video_hd_url")]
    res = []
    for v in vids:
        sd, hd = v.get("video_sd_url"), v.get("video_hd_url")
        if prefer == "sd":
            u, q = (sd, "sd") if sd else (hd, "hd")
        else:
            u, q = (hd, "hd") if hd else (sd, "sd")
        if u:
            res.append((u, q))
    return res


def harvest(ctx, url, want, found, max_scrolls=200, idle_limit=8):
    """Открывает url, прокручивает, пока появляются новые объявления. Пишет в found: id -> snapshot."""
    texts = []
    page = ctx.new_page()

    def on_response(resp):
        if "graphql" in resp.url or "/ads/library" in resp.url:
            try:
                texts.append(resp.text())
            except Exception:  # noqa: BLE001
                pass

    page.on("response", on_response)
    page.goto(url, wait_until="networkidle", timeout=90000)
    texts += page.eval_on_selector_all("script[type='application/json']", "els => els.map(e => e.textContent)")
    idle, seen_before = 0, len(found)
    for n in parse_nodes(texts):
        found.setdefault(str(n["ad_archive_id"]), n["snapshot"])
    texts.clear()
    for i in range(max_scrolls):
        if want <= set(found):
            break
        n_before = len(found)
        page.mouse.wheel(0, 30000)
        page.wait_for_timeout(random.randint(2000, 3500))
        for n in parse_nodes(texts):
            found.setdefault(str(n["ad_archive_id"]), n["snapshot"])
        texts.clear()
        idle = idle + 1 if len(found) == n_before else 0
        if idle >= idle_limit:
            break
        if i % 10 == 9:
            print(f"  прокрутка {i + 1}: найдено {len(found)}, из нужных {len(want & set(found))}/{len(want)}", flush=True)
    page.close()
    return len(found) - seen_before


def main(app, platform, page_id, out, prefer, limit, countries=("DE", "FR", "GB"), date_min="2026-11-01"):
    out_dir = f"data/media/{out}"
    os.makedirs(out_dir, exist_ok=True)
    con = db.connect()
    con.execute(MEDIA_SCHEMA)
    done = {r[0] for r in con.execute("SELECT ad_id FROM media WHERE status = 'ok'").fetchall()}
    want_all = targets(con, app, platform)
    want = set(want_all) - done
    if limit:
        want = set(sorted(want)[:limit])
    print(f"нужно объявлений: {len(want_all)}, уже скачано: {len(done & set(want_all))}, к загрузке: {len(want)}", flush=True)
    t0 = time.time()
    found = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(user_agent=sm.UA, locale="en-US", viewport={"width": 1280, "height": 1000})
        # лента страницы по каждой стране с фильтром «видео, показ с date_min»: на пробе DE за 20 прокруток
        # дала 193 из 662 нужных; общая лента (country=ALL) давала 0 из-за объявлений со всего мира
        for cc in countries:
            if want <= set(found):
                break
            feed = (f"https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country={cc}"
                    f"&view_all_page_id={page_id}&search_type=page&media_type=video&start_date[min]={date_min}")
            n0 = len(want & set(found))
            print(f"лента {cc}...", flush=True)
            harvest(ctx, feed, want, found, max_scrolls=150, idle_limit=6)
            print(f"  {cc}: +{len(want & set(found)) - n0}, из нужных {len(want & set(found))}/{len(want)}", flush=True)
        print(f"после ленты: найдено {len(found)}, из нужных {len(want & set(found))}/{len(want)} "
              f"за {time.time() - t0:.0f} с", flush=True)
        # оставшиеся по одному (каждая страница заодно приносит соседей)
        missing = sorted(want - set(found))
        for i, ad_id in enumerate(missing):
            if ad_id in found:
                continue
            time.sleep(random.uniform(3, 5))
            try:
                harvest(ctx, f"https://www.facebook.com/ads/library/?id={ad_id}", want, found, max_scrolls=3, idle_limit=2)
            except Exception as e:  # noqa: BLE001
                print(f"  {ad_id}: ошибка страницы {type(e).__name__}", flush=True)
            if i % 5 == 4:
                print(f"  по одному: {i + 1}/{len(missing)}, из нужных {len(want & set(found))}/{len(want)}", flush=True)
        browser.close()
    t_links = time.time() - t0
    print(f"ссылки: {len(want & set(found))}/{len(want)} за {t_links / 60:.1f} мин", flush=True)

    md5_file = dict(con.execute("SELECT md5, file FROM media WHERE status = 'ok' AND md5 IS NOT NULL "
                                "GROUP BY md5, file").fetchall())
    t1 = time.time()
    for i, ad_id in enumerate(sorted(want)):
        snap = found.get(ad_id)
        rec = dict(ad_id=ad_id, file=None, md5=None, mb=None, duration_s=None, w=None, h=None, fps=None,
                   quality=None, status="ok", error=None)
        urls = pick_url(snap, prefer) if snap else []
        if not snap:
            rec.update(status="not_found", error="объявления нет в публичной библиотеке/ленте")
        elif not urls:
            rec.update(status="no_video", error=f"display_format={snap.get('display_format')}")
        else:
            u, q = urls[0]
            try:
                r = requests.get(u, headers={"User-Agent": sm.UA}, timeout=120)
                r.raise_for_status()
                h = hashlib.md5(r.content).hexdigest()
                path = f"{out_dir}/{ad_id}.mp4"
                if h in md5_file:
                    path = md5_file[h]
                else:
                    open(path, "wb").write(r.content)
                    md5_file[h] = path
                if os.path.exists(path):
                    info = sm.probe(path)
                else:  # файл уже обработан и удалён, кадры и аналитика по этому md5 есть
                    info = dict(zip(("duration_s", "w", "h", "fps"), con.execute(
                        "SELECT duration_s, w, h, fps FROM media WHERE md5 = ? AND status = 'ok' LIMIT 1", [h]).fetchone()))
                rec.update(file=path, md5=h, mb=round(len(r.content) / 1e6, 2), quality=q,
                           duration_s=info["duration_s"], w=info["w"], h=info["h"], fps=info["fps"])
                if len(urls) > 1:
                    rec["error"] = f"видео в объявлении: {len(urls)}, взято первое"
            except Exception as e:  # noqa: BLE001
                rec.update(status="download_error", error=f"{type(e).__name__}: {str(e)[:120]}".split("?")[0])
            time.sleep(random.uniform(0.5, 1.5))
        con.execute("INSERT OR REPLACE INTO media (ad_id, file, md5, mb, duration_s, w, h, fps, quality, status, error) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)", [rec[k] for k in ("ad_id", "file", "md5", "mb", "duration_s",
                                                                        "w", "h", "fps", "quality", "status", "error")])
        if i % 50 == 49:
            print(f"  скачано {i + 1}/{len(want)} за {(time.time() - t1) / 60:.1f} мин", flush=True)
    print(f"загрузка: {(time.time() - t1) / 60:.1f} мин; всего {(time.time() - t0) / 60:.1f} мин", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="Whiteout Survival")
    ap.add_argument("--platform", default="ios")
    ap.add_argument("--page", default="101709235817625")
    ap.add_argument("--out", default="wos_ios")
    ap.add_argument("--prefer", default="sd", choices=["sd", "hd"])
    ap.add_argument("--limit", type=int, help="для пробного прогона")
    ap.add_argument("--countries", default="DE,FR,GB")
    ap.add_argument("--date-min", default="2026-11-01")
    a = ap.parse_args()
    main(a.app, a.platform, a.page, a.out, a.prefer, a.limit, a.countries.split(","), a.date_min)
