"""Настройки проекта из projects.toml: какие приложения изучаем, страны, период."""
import os
import tomllib

PATH = os.getenv("PROJECTS_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects.toml"))


def load(path=None):
    cfg = tomllib.load(open(path or PATH, "rb"))
    d = cfg.get("defaults", {})
    apps = {}
    for slug, a in cfg.get("apps", {}).items():
        for k in ("name", "page_id"):
            if not a.get(k):
                raise SystemExit(f"projects.toml: у приложения {slug} не задано {k}")
        apps[slug] = {
            "slug": slug, "name": a["name"], "page_id": str(a["page_id"]),
            "ios_id": str(a.get("ios_id", "")), "android_package": a.get("android_package", ""),
            "names": [n.lower() for n in a.get("names") or [a["name"]]],
            "payers": a.get("payers", ""), "brand": [b.upper() for b in a.get("brand", [])],
            "countries": a.get("countries") or d.get("countries") or ["DE", "FR", "GB"],
            "feed_countries": a.get("feed_countries") or d.get("feed_countries")
                              or (a.get("countries") or d.get("countries") or ["DE", "FR", "GB"])[:3],
            "date_min": a.get("date_min") or d.get("date_min"),
            "platforms": a.get("platforms") or d.get("platforms") or ["ios"],
        }
    return apps


def app(slug):
    apps = load()
    if slug not in apps:
        raise SystemExit(f"в projects.toml нет приложения «{slug}». Есть: {', '.join(apps)}")
    return apps[slug]
