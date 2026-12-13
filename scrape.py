"""Once-a-day read of BBS-Simulator news for a personal report. No bot-check workarounds."""
import json, os, sys, datetime as dt
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BBS_BASE", "https://bbs-simulator.com").rstrip("/")
OUT = Path("data"); OUT.mkdir(exist_ok=True)
MAX_ITEMS = 8

def load(page, url):
    r = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    return r.status if r else None

def urahara(page):
    """Guild Quest rules and rankings from urahara-shop.red (unofficial fan site)."""
    base, out = "https://urahara-shop.red", {}
    try:
        out["status"] = load(page, base + "/guides/en")
        out["text"] = page.inner_text("body")[:4000]
        out["links"] = page.eval_on_selector_all("a[href]", "a => [...new Set(a.map(x => x.href))]")[:80]
        page.screenshot(path=str(OUT / "urahara.jpg"), type="jpeg", quality=55)
        quests = [u for u in out["links"] if "/guildquest" in u]
        url = quests[0] if quests else base + "/guildquest/nBF0u/en"
        load(page, url)
        page.wait_for_timeout(5000)
        out["quest"] = {"url": page.url, "text": page.inner_text("body")[:30000]}
        page.screenshot(path=str(OUT / "urahara_quest.jpg"), type="jpeg", quality=55)
    except Exception as e:
        out["error"] = str(e)[:300]
    return out

def main():
    result = {"fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "ok": False, "pages": [], "items": []}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})
        links = []
        for path in ("/", "/news"):
            try:
                status = load(page, BASE + path)
                text = page.inner_text("body")
                result["pages"].append({"url": BASE + path, "status": status, "text": text[:20000]})
                if path == "/":
                    result["routes"] = page.eval_on_selector_all("a[href^='/']", "a => [...new Set(a.map(x => x.getAttribute('href')))]")
                for href in page.eval_on_selector_all("a[href*='news/details']", "a => a.map(x => x.href)"):
                    if href not in links:
                        links.append(href)
                if path == "/news":
                    before = page.inner_text("body")
                    for tab in page.get_by_text("Resurrections", exact=True).all():
                        tab.click()
                        page.wait_for_timeout(5000)
                        if page.inner_text("body") != before:
                            break
                    result["resurrections"] = page.inner_text("body")[:8000]
                    result["resurrections_switched"] = page.inner_text("body") != before
                    page.screenshot(path=str(OUT / "resurrections.jpg"), type="jpeg", quality=55)
            except Exception as e:
                result["pages"].append({"url": BASE + path, "error": str(e)[:300]})
        result["quests"] = {}
        for name, route in (("guild_quest", "/guild_quest"), ("senkaimon", "/senkaimon"), ("simulator", "/simulator")):
            try:
                load(page, BASE + route)
                page.wait_for_timeout(5000)
                if "Something bad happened" in page.inner_text("body"):  # one plain retry
                    page.wait_for_timeout(20000)
                    load(page, BASE + route)
                result["quests"][name] = {"url": page.url, "text": page.inner_text("body")[:20000],
                    "images": page.eval_on_selector_all("main img, table img, .container img", "i => i.map(x => [x.alt, x.getAttribute('src')]).slice(0, 80)")}
                page.screenshot(path=str(OUT / f"{name}.jpg"), type="jpeg", quality=55)
            except Exception as e:
                result["quests"][name] = {"error": str(e)[:300]}
        result["urahara"] = urahara(page)
        for url in links[:MAX_ITEMS]:
            try:
                status = load(page, url)
                result["items"].append({"url": url, "status": status, "text": page.inner_text("body")[:15000],
                    "images": page.eval_on_selector_all("img", "i => i.map(x => [x.alt, x.getAttribute('src')]).slice(0, 30)")})
            except Exception as e:
                result["items"].append({"url": url, "error": str(e)[:300]})
        browser.close()
    result["ok"] = any(pg.get("status") == 200 and len(pg.get("text", "")) > 200 for pg in result["pages"])
    (OUT / "latest.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok:", result["ok"], "| pages:", [(pg.get("status"), len(pg.get("text", ""))) for pg in result["pages"]],
          "| news items:", len(result["items"]))
    return 0 if result["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
