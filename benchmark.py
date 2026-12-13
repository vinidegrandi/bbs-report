"""Guild Quest Nightmare benchmark from Urahara Shop's own damage rankings.

Each quest page ranks the best 32 characters per boss set, with skills, traits and killers
already counted. A unit's score is its best share of the top damage in any list.
Re-runs only when a new week or new character appears.
"""
import datetime as dt, json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path("data")
API = "https://api.urahara-shop.red/DataLoad/"
WEEKS = 20

JS = """() => [...document.querySelectorAll('img[alt="BaseIcon"]')].map(img => {
  const k = Object.keys(img).find(k => k.startsWith('__reactFiber'));
  let f = img[k]; for (let d = 0; d < 4; d++) f = f.return;
  let el = img, num = null;
  for (let d = 0; d < 9 && el; d++, el = el.parentElement) {
    const m = (el.innerText || '').match(/\\d{1,3}(?:[.,]\\d{3})+/g);
    if (m) { num = m.length === 1 ? Number(m[0].replace(/[.,]/g, '')) : null; break; }
  }
  return {id: f.key, dps: num};
})"""


def main():
    chars = json.loads((OUT / "characters.json").read_text())
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US", viewport={"width": 1280, "height": 900})
        weeks = page.request.get(API + "CollectAllGuildQuests", timeout=60000).json()
        weeks = list(weeks.values()) if isinstance(weeks, dict) else weeks
        horizon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=9)).isoformat()
        weeks = sorted((w for w in weeks if w["start_date"] < horizon), key=lambda w: w["start_date"], reverse=True)[:WEEKS]
        signature = [weeks[0]["id"], len(chars)]
        target = OUT / "gq_rank.json"
        if target.exists() and json.loads(target.read_text()).get("signature") == signature and "--force" not in sys.argv:
            print("benchmark up to date")
            return
        lists, errors = [], []
        for w in weeks:
            try:
                page.goto(f"https://urahara-shop.red/guildquest/{w['id']}/en", timeout=60000)
                page.wait_for_function("""() => document.querySelectorAll('img[alt="BaseIcon"]').length >= 128""", timeout=60000)
                page.wait_for_timeout(1500)
                rows = page.evaluate(JS)
                for i, stage in enumerate(w["stages"][:2]):
                    rules = {r.get("description"): r.get("description_params_1") for r in stage.get("additional_rules", [])}
                    colour = rules.get("lb_twr_attack_types_rate_up")
                    types = sorted({e.get("belong_type_1") for e in stage.get("enemies", []) if e.get("belong_type_1")})
                    for j, boss in enumerate(("regular", "extra")):
                        part = rows[(i * 2 + j) * 32:(i * 2 + j + 1) * 32]
                        lists.append({"week": w["start_date"][:10], "stage": i + 1, "bosses": boss, "enemy_types": types,
                                      "boosted": {"red": "melee", "blue": "ranged"}.get(colour, colour), "rows": part})
            except Exception as e:
                errors.append(f"{w['id']}: {str(e)[:150]}")
            page.wait_for_timeout(3000)
        browser.close()
    target.write_text(json.dumps({"signature": signature, "errors": errors, "lists": lists}, separators=(",", ":")))
    write_scores(chars, lists)
    print(len(lists), "lists,", len(errors), "errors")


def write_scores(chars, lists):
    seen = {}
    for l in lists:
        top = max((r["dps"] or 0 for r in l["rows"]), default=0)
        for pos, r in enumerate(l["rows"], 1):
            if not r["dps"] or not top:
                continue
            s = seen.setdefault(r["id"], {"score": 0, "best_rank": 99, "lists": 0, "top3": 0, "top10": 0, "types": set(), "where": ""})
            share = round(100 * r["dps"] / top)
            s["lists"] += 1
            s["top3"] += pos <= 3
            s["top10"] += pos <= 10
            s["types"].update(l["enemy_types"])
            s["best_rank"] = min(s["best_rank"], pos)
            if share > s["score"]:
                s["score"] = share
                s["where"] = f"{l['week']} {'/'.join(l['enemy_types'])} {l['boosted']} {l['bosses']}"
    out = []
    for c in chars:
        s = seen.get(c["id"], {"score": 0, "best_rank": None, "lists": 0, "top3": 0, "top10": 0, "types": set(), "where": ""})
        out.append({"id": c["id"], "name": c["name"], "version": c["version"], "element": c["element"],
                    "killers": [k[0] for k in c["killers"]], "score": s["score"], "best_rank": s["best_rank"],
                    "lists": s["lists"], "top3": s["top3"], "top10": s["top10"],
                    "tier": "S" if s["top3"] >= 3 else "A" if s["top3"] else "B" if s["top10"] else "C" if s["lists"] else "-",
                    "enemy_types": sorted(s["types"]), "best_in": s["where"],
                    "released": c["released"]})
    out.sort(key=lambda x: (-x["score"], x["best_rank"] or 99, -x["lists"]))
    (OUT / "benchmark.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
