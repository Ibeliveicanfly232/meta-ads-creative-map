"""Поиск объявлений по названию игры (точная фраза) в отдельную таблицу ads_search.

Нужен, чтобы найти все страницы, которые рекламируют приложение, а не только официальную.

    python discover.py --terms "Royal Match,Royal Kingdom,Whiteout Survival,Whiteout" \
        --countries DE,FR,GB --date-min 2026-11-01
"""
import argparse

import collector
import db


def discover(terms, countries, status="ALL", date_min=None, max_ads=None, con=None):
    con = con or db.connect()
    total = 0
    for term in terms:
        for country in countries:
            params = {
                "ad_reached_countries": f'["{country}"]',
                "ad_active_status": status,
                "search_terms": term,
                "search_type": "KEYWORD_EXACT_PHRASE",
            }
            if date_min:
                params["ad_delivery_date_min"] = date_min
            buf, n = [], 0
            for ad in collector.fetch(params, max_ads):
                buf.append(ad)
                n += 1
                if len(buf) >= 500:
                    db.upsert_ads(con, buf, country, query=term)
                    buf = []
            db.upsert_ads(con, buf, country, query=term)
            total += n
            capped = " (достигнут лимит --max)" if max_ads and n >= max_ads else ""
            print(f"{term!r} {country}: {n}{capped}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", required=True, help="через запятую")
    ap.add_argument("--countries", required=True)
    ap.add_argument("--status", default="ALL", choices=["ALL", "ACTIVE", "INACTIVE"])
    ap.add_argument("--date-min")
    ap.add_argument("--max", type=int)
    a = ap.parse_args()
    discover([t.strip() for t in a.terms.split(",") if t.strip()], a.countries.split(","),
             a.status, a.date_min, a.max)
