"""Весь путь одной командой: от сбора объявлений до дашборда. Приложения — в projects.toml.

    python run.py --app wos --platform ios              # всё по порядку
    python run.py --app wos --platform ios --from lang  # продолжить с шага
    python run.py --app wos --platform ios --steps hooks,board
    python run.py --app wos --platform ios --dry-run    # только показать команды
    python run.py --list                                # приложения из projects.toml
    python run.py --app wos --platform ios --drop-videos  # сервер: после расчёта ролики удаляются

Шаги:
  collect    объявления официальной страницы через Ad Library API (нужен META_ACCESS_TOKEN в .env)
  attribute  к какому приложению и платформе относится объявление
  download   ролики из публичной Ad Library (браузер, без токена) — долго, гигабайты
  manifest   список уникальных роликов
  frames     кадры (ffmpeg)
  embed      эмбеддинги кадров: SSCD и DINOv3 — долго
  bodies     общие тела и границы хуков
  lang       язык ролика по озвучке и тексту в кадре — долго
  hooks      отчёт по хукам и телам
  board      дашборд: обзор, карта креативов, скейл, что растёт, география и аудитория
  prune      удалить файлы роликов, оставить кадры и аналитику — только с флагом --drop-videos

Имена файлов строятся из «<приложение>_<платформа>», например wos_ios.
"""
import argparse
import json
import os
import subprocess
import sys
import time

import config

STEPS = ["collect", "attribute", "download", "manifest", "frames", "embed", "bodies", "lang", "hooks", "board"]
PLATFORM = {"ios": "iOS", "android": "Android"}


def commands(app, platform):
    tag = f"{app['slug']}_{platform}"
    R = "data/reports"
    man, emb = f"{R}/{tag}_all.json", f"data/embeddings/{tag}"
    pairs, lang = f"{R}/pairs_{tag}.json", f"{R}/lang_{tag}.json"
    hooks, title = f"{R}/hooks_{tag}.html", f"{app['name']}, {PLATFORM.get(platform, platform)}"
    countries, feed = ",".join(app["countries"]), ",".join(app["feed_countries"])
    date = ["--date-min", app["date_min"]] if app["date_min"] else []
    brand = ["--brand", ",".join(app["brand"])] if app["brand"] else []
    return tag, {
        "collect": ["collector.py", "--pages", app["page_id"], "--countries", countries, *date],
        "attribute": ["attribute.py"],
        "download": ["download_media.py", "--app", app["name"], "--platform", platform, "--page", app["page_id"],
                     "--out", tag, "--countries", feed, *date],
        "manifest": None,
        "frames": ["analyze.py", "frames", "--manifest", man, "--emb-dir", emb],
        "embed": ["analyze.py", "embed", "--manifest", man, "--emb-dir", emb, "--models", "sscd,dinov3_s16"],
        "bodies": ["bodies.py", "--manifest", man, "--emb-dir", emb, "--out", f"{R}/bodies_{tag}.md", "--pairs", pairs],
        "lang": ["lang.py", "--manifest", man, "--pairs", pairs, "--out", lang, *brand],
        "hooks": ["hooks_report.py", "--manifest", man, "--emb-dir", emb, "--pairs", pairs, "--lang", lang,
                  "--out", hooks, "--title", title, "--countries", countries,
                  *(["--window-start", app["date_min"]] if app["date_min"] else [])],
        "board": ["board_report.py", "--src", hooks, "--out", f"{R}/board_{tag}.html", "--title", title,
                  *(["--window-start", app["date_min"]] if app["date_min"] else [])],
        "prune": ["prune_media.py", "--manifest", man],
    }, man


def write_manifest(app, platform, path):
    import analyze
    import db
    con = db.connect()
    vids = analyze.videos(con, app["name"], platform)
    con.close()
    if not vids:
        raise SystemExit("в базе нет скачанных роликов этого приложения и платформы — сначала шаг download")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(vids, open(path, "w"), ensure_ascii=False)
    print(f"{path}: {len(vids)} уникальных роликов")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", help="короткое имя из projects.toml")
    ap.add_argument("--platform", help="ios или android (по умолчанию — первая из projects.toml)")
    ap.add_argument("--steps", help="только эти шаги, через запятую")
    ap.add_argument("--from", dest="start", choices=STEPS, help="начать с этого шага")
    ap.add_argument("--dry-run", action="store_true", help="показать команды и ничего не запускать")
    ap.add_argument("--drop-videos", action="store_true",
                    help="после расчёта удалить файлы роликов (кадры и аналитика остаются)")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.app:
        for slug, x in config.load().items():
            print(f"{slug:16} {x['name']} · {', '.join(x['platforms'])} · {', '.join(x['countries'])} · с {x['date_min']}")
        return
    app = config.app(a.app)
    platform = a.platform or app["platforms"][0]
    tag, cmds, man = commands(app, platform)
    steps = a.steps.split(",") if a.steps else STEPS[STEPS.index(a.start):] if a.start else STEPS
    if a.drop_videos and "prune" not in steps:
        steps = steps + ["prune"]
    bad = [s for s in steps if s not in STEPS + ["prune"]]
    if bad:
        raise SystemExit(f"нет такого шага: {', '.join(bad)}. Есть: {', '.join(STEPS)}")
    print(f"{app['name']} · {platform} · файлы «{tag}» · шаги: {', '.join(steps)}", flush=True)
    for s in steps:
        cmd = cmds[s]
        shown = f"(список роликов из базы -> {man})" if cmd is None else " ".join(cmd)
        print(f"\n=== {s}: {shown}", flush=True)
        if a.dry_run:
            continue
        t0 = time.time()
        if cmd is None:
            write_manifest(app, platform, man)
        elif subprocess.run([sys.executable, *cmd]).returncode:
            raise SystemExit(f"шаг {s} завершился с ошибкой — остальные не запускались. Продолжить: --from {s}")
        print(f"=== {s}: {time.time() - t0:.0f} с", flush=True)


if __name__ == "__main__":
    main()
