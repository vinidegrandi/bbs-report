"""BBS-Simulator's Perfect / Okay / Hard character lists for every Senkaimon tower stage.

Read once per tower and cached in data/senkaimon_rank.json; the pages are clicked through like a visitor
would, a few seconds apart. Also keeps the simulator's character index to translate its portrait numbers.
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "https://bbs-simulator.com"
OUT = Path("data/senkaimon_rank.json")
CHARS = Path("data/bbs_characters.json")
TOWERS = Path("data/senkaimon_towers.json")
LIMIT_SECONDS = 30 * 60
WEEK = 5 * 86400  # the job runs weekly; five days leaves room for an early start


def number(url):
    m = re.search(r"/character/(\d+)-", url or "")
    return m.group(1) if m else None


def reward(r):
    """First-clear reward of a stage: amount, kind (from the reward picture's name, e.g. orb) and item number (from its overlay)."""
    kind = re.search(r"/rewards/([A-Za-z_]+)", r.get("image") or "")
    item = re.search(r"/item/(\d+)-", r.get("overlay") or "")
    return {"a": r.get("amount"), "k": kind.group(1) if kind else None, "i": item.group(1) if item else None}


def main():
    store = json.loads(OUT.read_text()) if OUT.exists() else {"quests": {}}
    started = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})

        def menu(path, part):
            """Click a menu link and return the data the page then asks for."""
            with page.expect_response(lambda r: r.url.endswith(part) and r.request.method == "POST", timeout=90000) as info:
                page.eval_on_selector(f"a[href='{path}']", "a => a.click()")
            data = info.value.json()["data"]
            page.wait_for_timeout(2500)
            if path == "/senkaimon":  # the tables show 10 rows; ask for 50 so every tower has a link
                page.evaluate("() => [...document.querySelectorAll('button')].filter(b => b.innerText.trim() === '50').forEach(b => b.click())")
                page.wait_for_timeout(2000)
            return data

        page.goto(BASE + "/", wait_until="domcontentloaded", timeout=120000)
        page.wait_for_timeout(8000)
        known = json.loads(CHARS.read_text()) if CHARS.exists() else {}
        if time.time() - known.get("fetched", 0) > WEEK:  # new units need their portrait numbers here to get Senkaimon picks
            try:
                with page.expect_response(lambda r: "api.bbs-simulator.com/characters" in r.url and r.request.method == "POST", timeout=90000) as info:
                    page.eval_on_selector("a[href='/characters']", "a => a.click()")
                data = info.value.json()["data"]
                if len(data) >= len(known.get("data", [])):  # never swap a full list for a partial one
                    CHARS.write_text(json.dumps({"fetched": int(started), "url": info.value.url, "data": data}, ensure_ascii=False, separators=(",", ":")))
                page.wait_for_timeout(3000)
            except Exception as e:
                print("characters:", str(e)[:200])
        listed = menu("/senkaimon", "/senkaimon/list")
        wanted = [(kind, q) for kind in ("Quests", "Main", "Extra Floors") for q in listed.get(kind, [])]
        towers = json.loads(TOWERS.read_text()) if TOWERS.exists() else {}
        active = {t["id"] for t in towers.get("permanent", []) + towers.get("limited", [])}
        wanted.sort(key=lambda kq: str(kq[1]["id"]) not in active)  # open towers first, in case time runs out
        failures = 0
        for kind, q in wanted:
            key = str(q["id"])
            old = store["quests"].get(key, {})
            if time.time() - old.get("fetched", 0) < (WEEK if key in active else 35 * 86400) and all("rewards" in f for f in old.get("floors", [])):  # open towers gain stages weekly
                continue
            if time.time() - started > LIMIT_SECONDS or failures >= 6:
                break
            link = "/senkaimon/details?id=" + __import__("base64").b64encode(key.encode()).decode()
            try:
                d = menu(link, "/senkaimon/details")
                floors = []
                for f in d["floors"]:
                    if not isinstance(f, dict) or not f.get("list"):
                        continue
                    floors.append({"stage": f.get("title"), "rules": [r for r in f.get("rules", []) if isinstance(r, str)],
                                   "rewards": [reward(r) for r in f.get("rewards", []) if isinstance(r, dict)],
                                   **{g: [number(c.get("image")) for c in f["list"].get(g, []) if isinstance(c, dict)]
                                      for g in ("perfect", "okay", "hard")}})
                if len(floors) < len(old.get("floors", [])):
                    raise ValueError(f"only {len(floors)} of {len(old['floors'])} stages came back")
                store["quests"][key] = {"fetched": int(started), "name": d.get("name"), "kind": kind, "floors": floors}
                OUT.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")))
                failures = 0
                menu("/senkaimon", "/senkaimon/list")
            except Exception as e:
                failures += 1
                print(key, str(e)[:200])
                page.goto(BASE + "/", wait_until="domcontentloaded", timeout=120000)
                page.wait_for_timeout(15000)
                menu("/senkaimon", "/senkaimon/list")
        browser.close()
    OUT.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")))
    done = store["quests"]
    print(len(done), "of", len(wanted), "towers,", sum(len(q["floors"]) for q in done.values()), "ranked stages")


if __name__ == "__main__":
    main()
