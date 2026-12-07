"""Атрибуция объявлений к приложению и платформе -> таблица ad_app(id, app, method, platform).

Правила (по убыванию надёжности):
  store_id       — в ссылках есть package Google Play или id App Store нужного приложения;
  official_page  — объявление с официальной страницы игры;
  payer+name     — плательщик = издатель (Dream Games / DianDian, Century Games) или сама игра,
                   и название игры в тексте/странице;
  app_uncertain  — плательщик — известный издатель, но нет ни store id, ни названия (app = NULL);
  name_only      — только совпадение названия в тексте (фан-страницы, шум; в сводку не идёт).
Платформа: ios / android / mixed / unknown — по доменам и ссылкам, даже если в caption только домен.
"""
import json
import re

import config
import db

def _apps():
    """Приложения из projects.toml в виде, удобном для правил ниже."""
    out, pubs = {}, {}
    for a in config.load().values():
        out[a["name"]] = {"store": {x for x in (a["android_package"], a["ios_id"]) if x}, "names": a["names"],
                          "publisher": a["slug"], "official": a["page_id"]}
        pubs[a["slug"]] = re.compile(a["payers"], re.I) if a["payers"] else re.compile(r"(?!)")
    return out, pubs


APPS, PUBLISHERS = _apps()

RE_GP = re.compile(r"[?&]id=([a-zA-Z][\w]*(?:\.[\w]+)+)")
RE_IOS = re.compile(r"apple\.com/[^\"\s]*?/?id(\d{6,})")
RE_IOS_DOM = re.compile(r"(apps|itunes)\.apple\.com", re.I)
RE_GP_DOM = re.compile(r"play\.google\.com", re.I)


def features(raw: dict):
    links = " ".join((raw.get("ad_creative_link_captions") or []) + (raw.get("ad_creative_link_descriptions") or []))
    s = json.dumps(raw, ensure_ascii=False)
    store_ids = set(RE_GP.findall(s)) | set(RE_IOS.findall(s))
    ios = bool(RE_IOS_DOM.search(links)) or bool(RE_IOS.search(s))
    android = bool(RE_GP_DOM.search(links)) or bool(RE_GP.search(s) and "play.google" in s)
    platform = "mixed" if ios and android else "ios" if ios else "android" if android else "unknown"
    text = " ".join([raw.get("page_name") or ""] + (raw.get("ad_creative_link_titles") or [])
                    + (raw.get("ad_creative_bodies") or []) + (raw.get("ad_creative_link_descriptions") or [])).lower()
    payers = " ".join(f"{p.get('payer', '')} {p.get('beneficiary', '')}" for p in raw.get("beneficiary_payers") or [])
    return store_ids, platform, text, payers


def attribute(raw: dict):
    store_ids, platform, text, payers = features(raw)
    for app, a in APPS.items():
        if store_ids & a["store"]:
            return app, "store_id", platform
    for app, a in APPS.items():
        if raw.get("page_id") == a["official"]:
            return app, "official_page", platform
    named = [app for app, a in APPS.items() if any(n in text for n in a["names"])]
    for app in named:
        # плательщик — издатель игры или сама игра (локальные страницы платят от имени приложения)
        if PUBLISHERS[APPS[app]["publisher"]].search(payers) or APPS[app]["names"][0] in payers.lower():
            return app, "payer+name", platform
    if any(r.search(payers) for r in PUBLISHERS.values()):
        return None, "app_uncertain", platform
    if len(named) == 1:
        return named[0], "name_only", platform
    return None, "none", platform


def run(con=None):
    con = con or db.connect()
    con.execute("ALTER TABLE ad_app ADD COLUMN IF NOT EXISTS platform VARCHAR")
    rows = {}
    # сначала поиск, потом ads: основная таблица перезаписывает
    for table in ("ads_search", "ads"):
        for ad_id, raw in con.execute(f"SELECT id, raw FROM {table}").fetchall():
            rows[ad_id] = (ad_id, *attribute(json.loads(raw)))
    con.execute("DELETE FROM ad_app")
    con.executemany("INSERT INTO ad_app (id, app, method, platform) VALUES (?,?,?,?)", list(rows.values()))
    return len(rows)


if __name__ == "__main__":
    con = db.connect()
    print("размечено:", run(con))
    print(con.execute("SELECT method, coalesce(app,'—') app, platform, count(*) n FROM ad_app "
                      "GROUP BY ALL ORDER BY method, app, platform").df().to_string(index=False))
