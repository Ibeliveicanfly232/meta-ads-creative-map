"""Маленькая выборка роликов для проверки моделей: скачивает видео указанных объявлений (SD)
и пишет манифест для analyze.py --manifest (без записи в базу).

    python subset.py --ids 1,2,3 --out data/reports/subset.json
"""
import argparse
import hashlib
import json
import os
import random
import time

import requests
from playwright.sync_api import sync_playwright

import download_media as dm
import sample_media as sm


def main(ids, out, media_dir="data/media/wos_ios"):
    os.makedirs(media_dir, exist_ok=True)
    found, t0 = {}, time.time()
    need = [i for i in ids if not os.path.exists(f"{media_dir}/{i}.mp4")]
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=sm.UA, locale="en-US", viewport={"width": 1280, "height": 1000})
        for i, ad in enumerate(need):
            if ad in found:
                continue
            if i:
                time.sleep(random.uniform(3, 5))
            dm.harvest(ctx, f"https://www.facebook.com/ads/library/?id={ad}", set(need), found, max_scrolls=0)
        b.close()
    t_links = time.time() - t0
    vids, by_md5 = [], {}
    for ad in ids:
        path = f"{media_dir}/{ad}.mp4"
        if not os.path.exists(path):
            urls = dm.pick_url(found[ad], "sd") if ad in found else []
            if not urls:
                print(ad, "нет видео/не найдено")
                continue
            r = requests.get(urls[0][0], headers={"User-Agent": sm.UA}, timeout=120)
            r.raise_for_status()
            open(path, "wb").write(r.content)
            time.sleep(random.uniform(0.5, 1.5))
        data = open(path, "rb").read()
        h = hashlib.md5(data).hexdigest()
        if h in by_md5:
            by_md5[h]["ads"].append(ad)
            continue
        info = sm.probe(path)
        v = dict(md5=h, file=path, dur=info["duration_s"], ads=[ad], mb=round(len(data) / 1e6, 2), w=info["w"], h=info["h"])
        by_md5[h] = v
        vids.append(v)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(vids, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"роликов {len(vids)} (объявлений {len(ids)}), ссылки {t_links:.0f} с, всего {time.time() - t0:.0f} с")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--out", default="data/reports/subset.json")
    a = ap.parse_args()
    main([x.strip() for x in a.ids.split(",") if x.strip()], a.out)
