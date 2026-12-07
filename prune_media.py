"""Удаляет файлы роликов, из которых уже взято всё нужное: кадры (data/frames/<md5>/done)
и язык (data/lang/<md5>.json). Кадры, эмбеддинги, язык и строки таблицы media остаются,
так что отчёты пересобираются без роликов. Для сервера, где хранить видео незачем.

    python prune_media.py --manifest data/reports/wos_ios_all.json            # удалить
    python prune_media.py --manifest data/reports/wos_ios_all.json --dry-run  # только посчитать
"""
import argparse
import json
import os

FRAMES, LANG = "data/frames", "data/lang"

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n = mb = wait = gone = 0
    for v in json.load(open(a.manifest)):
        f = v["file"]
        if not f or not os.path.exists(f):
            gone += 1
            continue
        if not (os.path.exists(f"{FRAMES}/{v['md5']}/done") and os.path.exists(f"{LANG}/{v['md5']}.json")):
            wait += 1
            continue
        n, mb = n + 1, mb + os.path.getsize(f) / 1e6
        if not a.dry_run:
            os.remove(f)
    print(f"{'можно удалить' if a.dry_run else 'удалено'}: {n} роликов, {mb:.0f} МБ; "
          f"ждут кадров или языка: {wait}; уже без файла: {gone}")
