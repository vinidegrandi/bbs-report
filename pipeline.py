"""Health checks for the daily Soul Report, run by the cloud scheduled tasks from the repo root.

  python3 pipeline.py fresh    make sure today's news collection exists: if data/notices.json was
                               fetched before today's 07:10 UTC news drop, start the "BBS news"
                               workflow (or join one already running), wait for it, then git pull.
                               GitHub's own 07:17/07:47 UTC schedule is often hours late or skipped.
  python3 pipeline.py status   is today's report on main and deployed? Exit 0 = yes, 1 = no.

Both print one JSON object. Needs git and an authenticated gh (gh api only).
"""
import datetime as dt, json, re, subprocess, sys, time
from pathlib import Path

REPO = "vinidegrandi/bbs-report"
NEWS_DROP = dt.time(7, 10)  # UTC; news drops ~07:00 UTC (04:00 São Paulo)
SP = dt.timezone(dt.timedelta(hours=-3))  # São Paulo, no DST since 2019


def sh(*cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(cmd)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def api(path, *extra):
    return json.loads(sh("gh", "api", path, *extra) or "null")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def runs(workflow, n=5):
    return api(f"repos/{REPO}/actions/workflows/{workflow}/runs?per_page={n}")["workflow_runs"]


def brief(r):
    return r and {k: r.get(k) for k in ("id", "event", "status", "conclusion", "created_at", "head_sha", "html_url")}


def fetched_at():
    try:
        return ts(json.loads(Path("data/notices.json").read_text(encoding="utf-8"))["fetched_at_utc"])
    except Exception:
        return None


def last_drop(now):
    drop = dt.datetime.combine(now.date(), NEWS_DROP, dt.timezone.utc)
    return drop if now >= drop else drop - dt.timedelta(days=1)


def fresh(wait_min=15):
    now = dt.datetime.now(dt.timezone.utc)
    drop, got = last_drop(now), fetched_at()
    out = {"news_drop_utc": drop.isoformat(), "fetched_at_utc": got and got.isoformat()}
    if got and got >= drop:
        return {**out, "result": "fresh"}, 0
    # a run already going (a late GitHub schedule, or another task) is joined instead of starting a second
    run = next((r for r in runs("scrape.yml") if r["status"] != "completed"), None)
    if run is None:
        started = now - dt.timedelta(seconds=5)
        sh("gh", "api", "-X", "POST", f"repos/{REPO}/actions/workflows/scrape.yml/dispatches", "-f", "ref=main")
        out["dispatched"] = True
        for _ in range(12):  # the run takes a few seconds to appear
            time.sleep(10)
            run = next((r for r in runs("scrape.yml") if r["event"] == "workflow_dispatch" and ts(r["created_at"]) >= started), None)
            if run:
                break
    if run is None:
        return {**out, "result": "stale", "error": "collection run did not appear"}, 2
    deadline = time.time() + wait_min * 60
    while run["status"] != "completed" and time.time() < deadline:
        time.sleep(30)
        run = api(f"repos/{REPO}/actions/runs/{run['id']}")
    out["run"] = brief(run)
    sh("git", "pull", "--rebase", "-q", check=False)
    got = fetched_at()
    out["fetched_at_utc"] = got and got.isoformat()
    if got and got >= drop:
        return {**out, "result": "refreshed"}, 0
    return {**out, "result": "stale", "error": "run unfinished" if run["status"] != "completed" else f"run {run['conclusion']}"}, 2


def status():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(SP).date()
    sh("git", "fetch", "-q", "origin", "main")
    data = json.loads(sh("git", "show", "origin/main:site/data.json"))
    rdate = data.get("reportDate")
    if not rdate:  # reports built before reportDate existed: asOf reads like "Wednesday, December 16 (...)"
        hit = re.search(rf"\b{today:%B} {today.day}\b", data.get("asOf") or "")
        rdate = today.isoformat() if hit else None
    log = sh("git", "log", "origin/main", "-1", "--format=%H %cI", "--grep=^report: ").split()
    report = {"sha": log[0], "at": log[1]} if log else None
    site = runs("pages.yml", 5)
    deployed = next((r for r in site if r["conclusion"] == "success"), None)
    ok_deploy = bool(report and deployed and ts(deployed["created_at"]) >= ts(report["at"]))
    news = runs("scrape.yml", 1)
    out = {
        "today_sao_paulo": today.isoformat(),
        "report_date_on_main": rdate,
        "asOf": data.get("asOf"),
        "last_report_commit": report,
        "report_on_main_today": rdate == today.isoformat(),
        "site_runs": [brief(r) for r in site[:3]],
        "deployed_after_report": ok_deploy,
        "news_fetched_at_utc": fetched_at() and fetched_at().isoformat(),
        "last_news_run": brief(news[0]) if news else None,
    }
    ok = out["report_on_main_today"] and ok_deploy
    return {**out, "result": "ok" if ok else "stale"}, 0 if ok else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in ("fresh", "status"):
        sys.exit(__doc__)
    try:
        res, code = fresh() if cmd == "fresh" else status()
    except Exception as e:  # report, never crash silently
        res, code = {"result": "error", "error": str(e)}, 3
    print(json.dumps(res, indent=1))
    sys.exit(code)
