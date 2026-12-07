"""Тестовая выборка видео из публичной Ad Library (без токена).

Открывает https://www.facebook.com/ads/library/?id=<id> в headless chromium, берёт из JSON страницы
узел объявления с этим ad_archive_id и его video_hd_url (или sd), скачивает их в data/media/sample/<ad_id>_<n>.mp4 и замеряет
время, размер, длительность, разрешение, fps, md5. Отчёт: data/media/sample/report.md.

    python sample_media.py --app "Whiteout Survival" --per-platform 5
"""
import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import time

import requests
from playwright.sync_api import sync_playwright

import db

OUT = "data/media/sample"
FFPROBE = os.getenv("FFPROBE") or shutil.which("ffprobe") or os.path.expanduser("~/.local/bin/ffprobe")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def pick(con, app, per_platform):
    rows = []
    for platform in ("ios", "android"):
        rows += con.execute("""
            WITH a AS (
              SELECT ads.id, ad_app.platform, trim(json_extract_string(link_titles, '$[0]')) AS title,
                     ad_delivery_stop_time IS NULL AS active,
                     date_diff('day', ad_delivery_start_time, coalesce(ad_delivery_stop_time, current_date::timestamp)) AS life_d
              FROM ads JOIN ad_app USING (id)
              WHERE ad_app.app = ? AND ad_app.platform = ? AND ad_app.method IN ('store_id','official_page','payer+name')
            ), one AS (  -- по одному объявлению на заголовок: самое долгое
              SELECT *, row_number() OVER (PARTITION BY title ORDER BY life_d DESC) rn FROM a
            )
            SELECT id, platform, title, active, life_d FROM one WHERE rn = 1
            ORDER BY active DESC, life_d DESC LIMIT ?""", [app, platform, per_platform]).fetchall()
    return rows


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True)
    info = json.loads(r.stdout or "{}")
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
    fps = round(float(num) / float(den or 1), 2) if float(den or 1) else 0
    return {"duration_s": round(float(info.get("format", {}).get("duration", 0)), 1),
            "w": v.get("width"), "h": v.get("height"), "fps": fps, "codec": v.get("codec_name"), "audio": a}


def _walk(o, out):
    """Собирает узлы объявлений (dict с ad_archive_id и snapshot) из JSON страницы."""
    if isinstance(o, dict):
        if "ad_archive_id" in o and isinstance(o.get("snapshot"), dict):
            out.append(o)
        for v in o.values():
            _walk(v, out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, out)


def _videos(snapshot):
    vids = []
    for v in (snapshot.get("videos") or []) + [c for c in (snapshot.get("cards") or []) if c.get("video_hd_url") or c.get("video_sd_url")]:
        hd, sd = v.get("video_hd_url"), v.get("video_sd_url")
        if hd or sd:
            vids.append({"url": hd or sd, "quality": "hd" if hd else "sd"})
    return vids


def collect_urls(page, ad_id):
    """Публичная страница Ad Library: в её JSON лежат ad_archive_id и video_hd_url/video_sd_url."""
    blobs = []

    def on_response(resp):
        if "graphql" in resp.url or "/ads/library" in resp.url:
            try:
                blobs.append(resp.text())
            except Exception:  # noqa: BLE001
                pass

    page.on("response", on_response)
    page.goto(f"https://www.facebook.com/ads/library/?id={ad_id}", wait_until="networkidle", timeout=60000)
    page.remove_listener("response", on_response)
    blobs += page.eval_on_selector_all("script[type='application/json']", "els => els.map(e => e.textContent)")
    nodes = []
    for b in blobs:
        for line in b.splitlines():  # graphql может отдавать несколько JSON подряд
            line = line.strip()
            if line.startswith("{") or line.startswith("["):
                try:
                    _walk(json.loads(line), nodes)
                except ValueError:
                    pass
    by_id = {}
    for n in nodes:
        by_id.setdefault(str(n["ad_archive_id"]), n)
    node = by_id.get(str(ad_id))
    vids = _videos(node["snapshot"]) if node else []
    # дубликаты по пути файла
    out, seen = [], set()
    for v in vids:
        k = v["url"].split("?")[0]
        if k not in seen:
            seen.add(k)
            out.append(v)
    other_with_video = sum(1 for k, n in by_id.items() if k != str(ad_id) and _videos(n["snapshot"]))
    meta = {"found_on_page": bool(node), "ads_in_page_json": len(by_id), "other_ads_with_video": other_with_video,
            "login_wall": "login" in page.url,
            "display_format": (node or {}).get("snapshot", {}).get("display_format")}
    return out, meta


def main(app, per_platform):
    os.makedirs(OUT, exist_ok=True)
    con = db.connect()
    ads = pick(con, app, per_platform)
    con.close()
    results, t_all = [], time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(user_agent=UA, locale="en-US", viewport={"width": 1280, "height": 900})
        for i, (ad_id, platform, title, active, life_d) in enumerate(ads):
            if i:
                time.sleep(random.uniform(3, 5))
            t0 = time.time()
            page = ctx.new_page()
            rec = {"id": ad_id, "platform": platform, "title": title, "active": active, "life_d": life_d,
                   "videos": [], "error": None}
            try:
                urls, meta = collect_urls(page, ad_id)
                rec.update(meta)
                rec["t_page_s"] = round(time.time() - t0, 1)
                for n, uv in enumerate(urls, 1):
                    u = uv["url"]
                    t1 = time.time()
                    path = f"{OUT}/{ad_id}_{n}.mp4"
                    r = requests.get(u, headers={"User-Agent": UA}, timeout=120)
                    r.raise_for_status()
                    open(path, "wb").write(r.content)
                    vid = {"file": os.path.basename(path), "quality": uv["quality"], "mb": round(len(r.content) / 1e6, 2),
                           "md5": hashlib.md5(r.content).hexdigest(), "t_dl_s": round(time.time() - t1, 1),
                           **probe(path)}
                    rec["videos"].append(vid)
            except Exception as e:  # noqa: BLE001
                rec["error"] = f"{type(e).__name__}: {str(e)[:150]}"
            finally:
                page.close()
            rec["t_total_s"] = round(time.time() - t0, 1)
            results.append(rec)
            print(json.dumps({k: rec[k] for k in ("id", "platform", "t_total_s", "error")} |
                             {"n_videos": len(rec["videos"])}, ensure_ascii=False))
        browser.close()
    json.dump(results, open(f"{OUT}/results.json", "w"), ensure_ascii=False, indent=1, default=str)
    print(f"всего {round(time.time() - t_all, 1)} с")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="Whiteout Survival")
    ap.add_argument("--per-platform", type=int, default=5)
    a = ap.parse_args()
    main(a.app, a.per_platform)
