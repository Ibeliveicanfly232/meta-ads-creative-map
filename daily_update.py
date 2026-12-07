"""Daily update: run the whole pipeline for every project that already has a dashboard, record what happened,
publish the result.

    python daily_update.py                    # all projects with a dashboard, then publish
    python daily_update.py --only wos_ios     # one project (tags as in data/reports/board_<tag>.html)
    python daily_update.py --no-publish       # build locally, do not publish
    python daily_update.py --status           # print the last recorded status and exit
    python daily_update.py --dry-run          # show what would run

For each project it runs the steps of run.py one by one (collect -> ... -> board), so a failure is pinned to a step.
A failed project does not stop the others, except a failed `collect` (usually an expired token): then the rest is skipped.

The status goes to data/reports/update_status.js (the dashboards show it in small print under the header) and the
full output to data/logs/daily_<date>.log. Publishing is done by deploy/publish_from_mac.sh when deploy/site.env exists.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import time

import config
import run as R

REPORTS = "data/reports"
STATUS = f"{REPORTS}/update_status.js"
LOCK = "data/daily_update.lock"
PY = sys.executable


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def targets(only):
    """(app slug, platform, tag) for every board_<tag>.html that matches an app and platform from projects.toml."""
    have = {os.path.basename(p)[6:-5] for p in glob.glob(f"{REPORTS}/board_*.html")}
    out = []
    for slug, app in config.load().items():
        for pf in app["platforms"]:
            tag = f"{slug}_{pf}"
            if tag in have and (not only or tag in only):
                out.append((slug, pf, tag))
    return out


def db_free():
    """True when the database can be opened for writing (no other process holds it)."""
    import duckdb
    try:
        duckdb.connect(os.getenv("DB_PATH", "data/adlib.duckdb")).close()
        return True
    except Exception as e:  # noqa: BLE001
        return "lock" not in str(e).lower() and "conflicting" not in str(e).lower()


def counts(slug, pf, tag):
    """Ads of the project in the database and videos in its manifest; None when not readable."""
    ads = vids = None
    try:
        import duckdb
        con = duckdb.connect(os.getenv("DB_PATH", "data/adlib.duckdb"), read_only=True)
        ads = con.execute("SELECT count(*) FROM ads a JOIN ad_app p USING (id) WHERE p.app = ? AND p.platform = ?",
                          [config.app(slug)["name"], pf]).fetchone()[0]
        con.close()
    except Exception:  # noqa: BLE001
        pass
    try:
        vids = len(json.load(open(f"{REPORTS}/{tag}_all.json")))
    except Exception:  # noqa: BLE001
        pass
    return ads, vids


def write_status(st):
    os.makedirs(REPORTS, exist_ok=True)
    tmp = STATUS + ".tmp"
    open(tmp, "w").write("window.UPDATE_STATUS=" + json.dumps(st, ensure_ascii=False) + ";\n")
    os.replace(tmp, STATUS)


def read_status():
    try:
        return json.loads(re.search(r"=(\{.*\});", open(STATUS).read(), re.S).group(1))
    except Exception:  # noqa: BLE001
        return None


def run_project(slug, pf, tag, log, wait_min):
    """Runs the steps one by one. Returns the project's status record."""
    rec = dict(ok=False, step=None, secs=0, ads_new=None, videos_new=None, note="")
    t0 = time.time()
    a0, v0 = counts(slug, pf, tag)
    for step in R.STEPS:
        waited = 0
        while not db_free():  # another session is writing: wait, do not fail at once
            if waited >= wait_min:
                rec.update(step=step, note=f"database busy for {wait_min} min", secs=int(time.time() - t0))
                return rec
            log.write(f"{now()} {tag} {step}: database busy, waiting\n"); log.flush()
            time.sleep(300); waited += 5
        log.write(f"\n{now()} ===== {tag} · {step}\n"); log.flush()
        rc = subprocess.run([PY, "run.py", "--app", slug, "--platform", pf, "--steps", step],
                            stdout=log, stderr=subprocess.STDOUT).returncode
        if rc:
            rec.update(step=step, note=f"step {step} failed", secs=int(time.time() - t0))
            return rec
    a1, v1 = counts(slug, pf, tag)
    rec.update(ok=True, secs=int(time.time() - t0),
               ads_new=None if None in (a0, a1) else a1 - a0, videos_new=None if None in (v0, v1) else v1 - v0)
    return rec


def publish(log):
    if not os.path.exists("deploy/site.env"):
        return "not configured (no deploy/site.env)"
    rc = subprocess.run(["bash", "deploy/publish_from_mac.sh"], stdout=log, stderr=subprocess.STDOUT).returncode
    return "ok" if rc == 0 else "failed"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="project tags, comma separated (wos_ios,royal_kingdom_android)")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait-min", type=int, default=60, help="how long to wait for a busy database before giving up")
    a = ap.parse_args()
    if a.status:
        st = read_status()
        if not st:
            print("no update has been recorded yet")
            return
        print(f"{st['day']} · started {st['started']} · finished {st.get('finished') or '—'} · {st['state']}"
              f" · publish: {st.get('publish') or '—'}")
        for tag, r in st["projects"].items():
            what = (f"ok · +{r['ads_new']} ads · +{r['videos_new']} videos" if r["ok"] else r["note"] or "pending")
            print(f"  {tag:28} {what} · {r['secs'] // 60} min")
        return
    only = set(a.only.split(",")) if a.only else None
    tg = targets(only)
    if not tg:
        raise SystemExit("no projects to update: build a dashboard with run.py first")
    if a.dry_run:
        for slug, pf, tag in tg:
            print(f"{tag}: run.py --app {slug} --platform {pf} · steps {', '.join(R.STEPS)}")
        print("publish:", "deploy/publish_from_mac.sh" if os.path.exists("deploy/site.env") and not a.no_publish else "no")
        return
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 12 * 3600:
        raise SystemExit(f"another daily update seems to be running ({LOCK}); remove the file if it is stale")
    os.makedirs("data/logs", exist_ok=True)
    open(LOCK, "w").write(str(os.getpid()))
    day = dt.date.today().isoformat()
    st = dict(day=day, started=now(), finished=None, state="running", publish=None,
              projects={tag: dict(ok=False, step=None, secs=0, ads_new=None, videos_new=None, note="") for _, _, tag in tg})
    write_status(st)
    try:
        with open(f"data/logs/daily_{day}.log", "a") as log:
            log.write(f"\n{now()} daily update: {', '.join(t for _, _, t in tg)}\n"); log.flush()
            stop = ""
            for slug, pf, tag in tg:
                if stop:
                    st["projects"][tag]["note"] = stop
                    continue
                rec = run_project(slug, pf, tag, log, a.wait_min)
                st["projects"][tag] = rec
                write_status(st)
                print(f"{now()} {tag}: {'ok' if rec['ok'] else rec['note']} · {rec['secs'] // 60} min", flush=True)
                if not rec["ok"] and rec["step"] == "collect":
                    stop = "skipped: collect failed earlier (check the Meta token)"
            bad = [t for t, r in st["projects"].items() if not r["ok"]]
            st.update(finished=now(), state="ok" if not bad else "failed" if len(bad) == len(tg) else "partial")
            write_status(st)
            if not a.no_publish:
                st["publish"] = publish(log)
                write_status(st)
                if st["publish"] == "ok":  # the published status file must say that publishing worked
                    publish(log)
    finally:
        os.remove(LOCK)
    print(f"{now()} daily update: {st['state']} · publish: {st['publish'] or 'off'}", flush=True)
    sys.exit(0 if st["state"] == "ok" else 1)


if __name__ == "__main__":
    main()
