"""Once-a-day read of BBS-Simulator news for a personal report. No bot-check workarounds."""
import base64
import datetime
import json, os, sys, datetime as dt
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BBS_BASE", "https://bbs-simulator.com").rstrip("/")
OUT = Path("data"); OUT.mkdir(exist_ok=True)
MAX_ITEMS = 8

def load(page, url):
    try:
        r = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception:  # one plain retry for a slow page
        page.wait_for_timeout(30000)
        r = page.goto(url, wait_until="domcontentloaded", timeout=90000)
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    return r.status if r else None

def checked_price(price):
    """The simulator gives Selection Summons a made-up x1 price list (first pull free, then 15, 20, 25); the game charges 25 from
    the first pull (player, 2026-12-21). So its cheap singles are dropped, and notices.py fills in the price from the game's own notice."""
    if price and any(v < 25 for v in (price.get("single") or {}).values()):
        return {**price, "single": None, "single_note": "unknown: the simulator's price list is not reliable here"}
    return price


def banners(page, base="https://bbs-simulator.com"):
    """Running character banners with step costs, taken from the data the simulator pages load."""
    out = []
    def grab(url, part):
        with page.expect_response(lambda r: r.url.endswith(part) and r.request.method == "POST", timeout=60000) as info:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
        return info.value.json()["data"]
    try:
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        listed = grab(base + "/simulator", "/gacha/list")["Character Gachas"]
        live = [g for g in listed if g["start"] <= now or g["start"][:4] >= now[:4]][:12]
        for g in live:
            gid = base64.b64encode(str(g["id"]).encode()).decode()
            d = grab(f"{base}/simulator/details?id={gid}", "/gacha/details")
            if d.get("end", "") < now:
                continue
            multi = (d.get("ratesDetails") or {}).get("multi", [])
            out.append({"name": d["name"], "start": d["start"], "end": d["end"], "price": checked_price(d.get("price")),
                        "guaranteed_steps": [i + 1 for i, st in enumerate(multi) if any(r.get("guaranteed") for r in st)],
                        "featured": g.get("string")})
            page.wait_for_timeout(2000)
    except Exception as e:
        out.append({"error": str(e)[:300]})
    (OUT / "banners.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return {"count": len(out)}


def urahara(page):
    """Urahara Shop: Guild Quest weeks (published in advance) and all 6-star skill data."""
    api = "https://api.urahara-shop.red/DataLoad/"
    out = {}
    def get(path):
        r = page.request.get(api + path, timeout=60000)
        if not r.ok:
            raise RuntimeError(f"{path}: HTTP {r.status}")
        return r.json()
    try:
        weeks = get("CollectAllGuildQuests")
        items = weeks if isinstance(weeks, list) else list(weeks.values())
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        ahead = sorted((w for w in items if w.get("end_date", "") > now), key=lambda w: w["end_date"])[:2]
        quests = [get("GetGuildQuest?questId=" + w["id"]) for w in ahead]
        for q in quests:
            for st in q.get("stages", []):
                for key in ("enemies", "extra_enemies"):
                    foes = st.get(key, [])
                    st[key] = {"count": len(foes), "max_hp": sorted({e.get("max_hp") for e in foes}),
                               "types": sorted({e.get("belong_type_1", "") for e in foes})}
        (OUT / "guildquest.json").write_text(json.dumps(quests, ensure_ascii=False, indent=1))
        out["weeks"] = [{k: q.get(k) for k in ("id", "start_date", "end_date")} for q in quests]
        chars = get("CollectAllCharacters")
        (OUT / "characters.json").write_text(json.dumps([slim(c) for c in chars], ensure_ascii=False, separators=(",", ":")))
        out["characters"] = len(chars)
    except Exception as e:
        out["error"] = str(e)[:300]
    return out


def slim(c):
    """Keep what a benchmark needs; drop art ids and collision geometry details."""
    def skills(v):
        if isinstance(v, dict):
            v = [v]
        return [[x.get("EffectType") or x.get("AttackType") or x.get("Description"), x.get("Parameter")]
                for x in (v or []) if isinstance(x, dict) and x]
    attacks = {}
    for kind, hits in (c.get("CharacterAttacks") or {}).items():
        hs = list(hits.values())
        if not hs:
            continue
        col = hs[0].get("m_attack_collision") or {}
        attacks[kind] = {"cooldown": hs[0].get("cooltime", 0) / 1000, "hits": len(hs),
                         "power": sum(h.get("magnification_sum", 0) for h in hs),
                         "inflicts": hs[0].get("status_effect_type"), "range": col.get("range_type"),
                         "shape": col.get("shape_type")}
    return {"id": c.get("id"), "name": c["full_name"]["content_en"], "version": c["char_ver"]["content_en"],
            "element": c.get("character_element"), "resurrected": c.get("is_resurrect"),
            "category": c.get("character_category"), "released": c.get("start_date"),
            "stats": {k: c.get(k) for k in ("HP", "ATK", "DEF", "SP", "FCS")},
            "affiliation": [x for x in (c.get("belong_type_1"), c.get("belong_type_2")) if x],
            "killers": skills([c.get("killer_type1"), c.get("killer_type2")]),
            "traits": skills(c.get("SoulTraits")), "innate": skills(c.get("InnateSkills")),
            "skills": skills(c.get("Skills")), "extra": skills(c.get("ExTraits")),
            "attacks": attacks}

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
        result["banners"] = banners(page)
        for url in links[:MAX_ITEMS]:
            try:
                status = load(page, url)
                result["items"].append({"url": url, "status": status, "text": page.inner_text("body")[:15000],
                    "images": page.eval_on_selector_all("img", "i => i.map(x => [x.alt, x.getAttribute('src')]).slice(0, 30)")})
            except Exception as e:
                result["items"].append({"url": url, "error": str(e)[:300]})
        browser.close()
    result["ok"] = any(pg.get("status") == 200 and len(pg.get("text", "")) > 200 for pg in result["pages"])
    target = OUT / "latest.json"
    old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    for key in ("items", "resurrections"):  # keep the last good copy, and say how old it is
        if not result.get(key) and old.get(key):
            result[key] = old[key]
            result[key + "_from"] = old.get(key + "_from") or old.get("fetched_at_utc")
    (OUT / "latest.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok:", result["ok"], "| pages:", [(pg.get("status"), len(pg.get("text", ""))) for pg in result["pages"]],
          "| news items:", len(result["items"]))
    return 0 if result["ok"] else 1

if __name__ == "__main__":
    sys.exit(main())
