"""Checks the interface dictionaries: every text the reports ask for must be in i18n/<name>.<lang>.json.

    python i18n_check.py            # both reports, both languages
    python i18n_check.py hooks      # one report

Keys are collected from the script source: __("…"), __('…'), __(`…`), _n(n,"one","many"), data-t="…",
data-t-title="…", data-t-placeholder="…". Exit code 1 when something is missing or a plural entry has the wrong shape.
"""
import json
import os
import re
import sys

import i18n

SRC = {"hooks": "hooks_report.py", "board": "board_report.py"}
STR = r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`'
RU_FORMS, ES_FORMS = 3, 2


def unesc(s):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), s)


def keys(path):
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), path), encoding="utf-8").read()
    plain, plural, bad = set(), set(), []
    for m in re.finditer(r"(?<![\w.$])__\(\s*(?:" + STR + ")", src):
        s = next(g for g in m.groups() if g is not None)
        if "${" in s:
            bad.append(s[:70])
        plain.add(unesc(s))
    for m in re.finditer(r"(?<![\w.$])_n\(\s*[^,]+,\s*(?:" + STR + ")", src):
        plural.add(unesc(next(g for g in m.groups() if g is not None)))
    for m in re.finditer(r'data-t(?:-title|-placeholder)?="([^"]*)"', src):
        plain.add(m.group(1).replace("&amp;", "&").replace("&quot;", '"'))
    return plain, plural, bad


def main():
    names = sys.argv[1:] or list(SRC)
    fail = False
    for n in names:
        plain, plural, bad = keys(SRC[n])
        print(f"{n}: {len(plain)} texts, {len(plural)} plural words")
        for b in bad:
            fail = True
            print(f"  __() with ${{…}} inside, use {{name}} and pass values: {b}")
        for lang, forms in (("ru", RU_FORMS), ("es", ES_FORMS)):
            p = os.path.join(i18n.DIR, f"{n}.{lang}.json")
            d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
            miss = sorted(k for k in plain if k not in d)
            missp = sorted(k for k in plural if not (isinstance(d.get(k), list) and len(d[k]) == forms))
            extra = sorted(k for k in d if k not in plain and k not in plural)
            empty = sorted(k for k, v in d.items() if v in ("", [], None))
            print(f"  {lang}: {len(d)} entries · missing {len(miss)} · plural missing or wrong shape {len(missp)} · "
                  f"unused {len(extra)} · empty {len(empty)}")
            for k in miss[:40]:
                print(f"    missing: {k[:110]!r}")
            for k in missp[:20]:
                print(f"    plural needs {forms} forms: {k!r}")
            for k in extra[:15]:
                print(f"    unused: {k[:90]!r}")
            fail = fail or bool(miss or missp or empty)
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
