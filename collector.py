"""Сборщик Meta Ad Library (Graph API /ads_archive)."""
import argparse
import os
import re
import time

import requests
from dotenv import load_dotenv

import db

FIELDS = ",".join([
    "id", "page_id", "page_name", "ad_creation_time", "ad_delivery_start_time",
    "ad_delivery_stop_time", "ad_creative_bodies", "ad_creative_link_titles",
    "ad_creative_link_descriptions", "ad_creative_link_captions", "ad_snapshot_url",
    "publisher_platforms", "languages",
    "eu_total_reach", "target_ages", "target_gender", "target_locations",
    "age_country_gender_reach_breakdown", "beneficiary_payers",
])

RATE_LIMIT_CODES = {4, 17, 32, 613, 80004}


def fetch(params: dict, max_ads: int | None = None):
    load_dotenv()
    token = os.environ["META_ACCESS_TOKEN"]
    version = os.getenv("META_API_VERSION", "v26.0")
    url = f"https://graph.facebook.com/{version}/ads_archive"
    limit = 250
    query = {**params, "fields": FIELDS, "limit": limit, "access_token": token}
    got, backoff, net_tries = 0, 30, 0
    while url:
        try:
            r = requests.get(url, params=query, timeout=60)
            body = r.json()
        except (requests.RequestException, ValueError) as e:
            # текст ошибки requests содержит адрес запроса вместе с токеном — наружу только тип ошибки
            net_tries += 1
            if net_tries > 5:
                raise RuntimeError(f"сеть: {type(e).__name__}, 5 попыток подряд") from None
            print(f"сеть: {type(e).__name__}, повтор через {15 * net_tries}s")
            time.sleep(15 * net_tries)
            continue
        net_tries = 0
        err = body.get("error")
        if err:
            if err.get("code") in RATE_LIMIT_CODES:
                print(f"rate limit ({err.get('code')}), жду {backoff}s")
                time.sleep(backoff)
                backoff = min(backoff * 2, 900)
                continue
            if err.get("code") == 1 and limit > 10:
                # «Please reduce the amount of data»: уменьшаем размер страницы и повторяем
                limit = max(limit // 2, 10)
                print(f"слишком большой ответ, limit -> {limit}")
                if query is not None:
                    query["limit"] = limit
                else:
                    url = re.sub(r"([?&])limit=\d+", rf"\g<1>limit={limit}", url)
                continue
            raise RuntimeError(f"Graph API error: {err.get('code')} {err.get('message')}")
        backoff = 30
        for ad in body.get("data", []):
            yield ad
            got += 1
            if max_ads and got >= max_ads:
                return
        url = body.get("paging", {}).get("next")
        query = None


def collect(countries, pages=None, terms=None, status="ALL", date_min=None, max_ads=None, con=None):
    con = con or db.connect()
    total = 0
    for country in countries:
        params = {"ad_reached_countries": f'["{country}"]', "ad_active_status": status}
        if terms:
            params["search_terms"] = terms
        if date_min:
            params["ad_delivery_date_min"] = date_min
        page_batches = [pages[i:i + 10] for i in range(0, len(pages), 10)] if pages else [None]
        for batch in page_batches:
            p = dict(params)
            if batch:
                p["search_page_ids"] = ",".join(batch)
            buf = []
            for ad in fetch(p, max_ads):
                buf.append(ad)
                if len(buf) >= 500:
                    total += db.upsert_ads(con, buf, country)
                    buf = []
            total += db.upsert_ads(con, buf, country)
            print(f"{country} {batch or terms}: всего {total}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", required=True)
    ap.add_argument("--pages")
    ap.add_argument("--terms")
    ap.add_argument("--status", default="ALL", choices=["ALL", "ACTIVE", "INACTIVE"])
    ap.add_argument("--date-min")
    ap.add_argument("--max", type=int)
    a = ap.parse_args()
    if not (a.pages or a.terms):
        ap.error("нужен --pages или --terms")
    collect(a.countries.split(","), a.pages.split(",") if a.pages else None,
            a.terms, a.status, a.date_min, a.max)
