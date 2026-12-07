"""Хранилище: DuckDB-файл.

ads        — объявления, собранные по page_id (основная таблица), upsert по id.
ads_search — объявления из поиска по ключевым словам, upsert по (id, query).
ad_app     — к какому приложению относится объявление (см. attribute.py).
ad_country — в каких странах объявление нашлось при сборе (id, country). Охвата по США и Азии Meta не отдаёт,
             поэтому «идёт в США» известно только как факт показа.
reach_history — охват объявления на каждый день сбора (id, day): динамика набора охвата.
"""
import json
import os

import duckdb

COLUMNS = """
    page_id VARCHAR,
    page_name VARCHAR,
    ad_creation_time TIMESTAMP,
    ad_delivery_start_time TIMESTAMP,
    ad_delivery_stop_time TIMESTAMP,
    bodies JSON,
    link_titles JSON,
    link_descriptions JSON,
    link_captions JSON,
    publisher_platforms JSON,
    languages JSON,
    eu_total_reach BIGINT,
    target_ages JSON,
    target_gender VARCHAR,
    target_locations JSON,
    reach_breakdown JSON,
    beneficiary_payers JSON,
    snapshot_url VARCHAR,
    query_country VARCHAR,
    first_seen TIMESTAMP DEFAULT current_timestamp,
    last_seen TIMESTAMP DEFAULT current_timestamp,
    raw JSON
"""

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS ads (
    id VARCHAR PRIMARY KEY,{COLUMNS}
);
CREATE TABLE IF NOT EXISTS ads_search (
    id VARCHAR,
    query VARCHAR,{COLUMNS},
    PRIMARY KEY (id, query)
);
CREATE TABLE IF NOT EXISTS reach_history (
    id VARCHAR,
    day DATE,
    eu_total_reach BIGINT,
    stop_time TIMESTAMP,
    PRIMARY KEY (id, day)
);
CREATE TABLE IF NOT EXISTS ad_app (
    id VARCHAR PRIMARY KEY,
    app VARCHAR,
    method VARCHAR
);
CREATE TABLE IF NOT EXISTS ad_country (
    id VARCHAR,
    country VARCHAR,
    PRIMARY KEY (id, country)
);
"""


def connect(path: str | None = None) -> duckdb.DuckDBPyConnection:
    path = path or os.getenv("DB_PATH", "data/adlib.duckdb")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = duckdb.connect(path)
    con.execute(SCHEMA)
    return con


def add_countries(con, country: str, ids) -> None:
    """Объявления с этими id показывались в стране (нашлись в её выдаче Ad Library)."""
    rows = [(i, country) for i in ids]
    if rows:
        con.executemany("INSERT INTO ad_country (id, country) VALUES (?, ?) ON CONFLICT DO NOTHING", rows)


def _j(v):
    return None if v is None else json.dumps(v, ensure_ascii=False)


def clean_snapshot_url(ad: dict) -> dict:
    """Meta вшивает access_token в ad_snapshot_url. Заменяем на публичную ссылку без токена."""
    if ad.get("ad_snapshot_url"):
        ad = {**ad, "ad_snapshot_url": f"https://www.facebook.com/ads/library/?id={ad['id']}"}
    return ad


_FIELDS = ("page_id, page_name, ad_creation_time, ad_delivery_start_time, ad_delivery_stop_time, "
           "bodies, link_titles, link_descriptions, link_captions, publisher_platforms, languages, "
           "eu_total_reach, target_ages, target_gender, target_locations, reach_breakdown, "
           "beneficiary_payers, snapshot_url, query_country, raw")


def upsert_ads(con, ads: list[dict], country: str, query: str | None = None) -> int:
    """query=None — в ads; иначе в ads_search с этим запросом."""
    if not ads:
        return 0
    ads = [clean_snapshot_url(a) for a in ads]
    rows = [
        (
            a["id"], *([query] if query is not None else []), a.get("page_id"), a.get("page_name"),
            a.get("ad_creation_time"), a.get("ad_delivery_start_time"), a.get("ad_delivery_stop_time"),
            _j(a.get("ad_creative_bodies")), _j(a.get("ad_creative_link_titles")),
            _j(a.get("ad_creative_link_descriptions")), _j(a.get("ad_creative_link_captions")),
            _j(a.get("publisher_platforms")), _j(a.get("languages")),
            a.get("eu_total_reach"), _j(a.get("target_ages")), a.get("target_gender"),
            _j(a.get("target_locations")), _j(a.get("age_country_gender_reach_breakdown")),
            _j(a.get("beneficiary_payers")), a.get("ad_snapshot_url"), country, _j(a),
        )
        for a in ads
    ]
    if query is None:
        table, key, n = "ads", "id", 21
    else:
        table, key, n = "ads_search", "id, query", 22
    cols = "id, " + ("query, " if query is not None else "") + _FIELDS
    con.executemany(
        f"""
        INSERT INTO {table} ({cols})
        VALUES ({",".join("?" * n)})
        ON CONFLICT ({key}) DO UPDATE SET
            ad_delivery_stop_time = excluded.ad_delivery_stop_time,
            eu_total_reach = excluded.eu_total_reach,
            reach_breakdown = excluded.reach_breakdown,
            last_seen = now(),
            raw = excluded.raw
        """,
        rows,
    )
    if query is None:
        add_countries(con, country, [a["id"] for a in ads])
        # история охвата: одна запись на объявление в день сбора — по ней видно, как ролик набирает охват
        con.executemany(
            """INSERT INTO reach_history (id, day, eu_total_reach, stop_time) VALUES (?, current_date, ?, ?)
               ON CONFLICT (id, day) DO UPDATE SET eu_total_reach = excluded.eu_total_reach, stop_time = excluded.stop_time""",
            [(a["id"], a.get("eu_total_reach"), a.get("ad_delivery_stop_time")) for a in ads])
    return len(rows)
