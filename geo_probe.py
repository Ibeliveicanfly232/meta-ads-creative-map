"""Замер: сколько объявлений страницы видно в каждой стране (только id, в базу не пишет).

    python geo_probe.py --page 101709235817625 --date-min 2026-08-01 --countries US,JP,KR
    python geo_probe.py --page ... --date-min ... --countries ... --save   # записать страны в таблицу ad_country
    python geo_probe.py --load data/reports/geo_probe_wos.json             # записать страны из готового замера
"""
import argparse
import json
import os
import time

import requests
from dotenv import load_dotenv

import db


def save(per):
    """Страны объявлений из замера -> таблица ad_country (только для объявлений, которые есть в базе)."""
    con = db.connect()
    have = {r[0] for r in con.execute("SELECT id FROM ads").fetchall()}
    n = 0
    for c, ids in per.items():
        ids = [i for i in ids if i in have]
        db.add_countries(con, c, ids)
        n += len(ids)
    con.close()
    print(f"в ad_country записано пар «объявление — страна»: {n} ({len(per)} стран)")


def main(page, date_min, countries, out=None, write=False):
    load_dotenv(".env")
    token = os.environ["META_ACCESS_TOKEN"]
    version = os.getenv("META_API_VERSION", "v26.0")
    con = db.connect()
    have = {r[0] for r in con.execute("SELECT id FROM ads").fetchall()}
    con.close()
    seen, calls, t0, per = set(), 0, time.time(), {}
    for c in countries:
        url = f"https://graph.facebook.com/{version}/ads_archive"
        params = {"access_token": token, "search_page_ids": page, "ad_reached_countries": f'["{c}"]',
                  "ad_active_status": "ALL", "ad_delivery_date_min": date_min, "fields": "id", "limit": 1000}
        ids, usage, err, tries = set(), "", "", 0
        while url:
            calls += 1
            try:
                r = requests.get(url, params=params, timeout=120)
                usage = r.headers.get("x-app-usage", "")
                j = r.json()
            except requests.RequestException as e:
                # текст ошибки requests содержит адрес запроса вместе с токеном — в лог идёт только тип ошибки
                j = {"error": {"code": "сеть", "message": type(e).__name__}}
            except ValueError:
                j = {"error": {"code": r.status_code, "message": "ответ не JSON"}}
            if "error" in j:
                # слишком большой ответ или сбой: уменьшаем страницу и повторяем этот же запрос
                tries += 1
                if tries <= 4:
                    time.sleep(5 * tries)
                    if params:
                        params["limit"] = max(100, params["limit"] // 2)
                    continue
                err = f" ОШИБКА {j['error'].get('code')}: {j['error'].get('message', '')[:120]}"
                break
            tries = 0
            ids |= {a["id"] for a in j.get("data", [])}
            url, params = j.get("paging", {}).get("next"), None
        new = ids - have - seen
        seen |= ids
        per[c] = sorted(ids)
        if out:
            json.dump(per, open(out, "w"))
        print(f"{c}: {len(ids)} объявлений, новых {len(new)}, лимит {usage}{err}", flush=True)
    if out:
        json.dump(per, open(out, "w"))
    print(f"всего уникальных {len(seen)}, новых к базе {len(seen - have)}, запросов {calls}, {time.time() - t0:.0f} с")
    if write:
        save(per)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--page")
    ap.add_argument("--date-min")
    ap.add_argument("--countries")
    ap.add_argument("--out", help="json: страна -> id объявлений")
    ap.add_argument("--save", action="store_true", help="записать страны объявлений в таблицу ad_country")
    ap.add_argument("--load", help="готовый замер (json из --out): записать его в ad_country без запросов к API")
    a = ap.parse_args()
    if a.load:
        save(json.load(open(a.load)))
    else:
        if not (a.page and a.date_min and a.countries):
            ap.error("нужны --page, --date-min и --countries (или --load)")
        main(a.page, a.date_min, a.countries.split(","), a.out, a.save)
