"""Guild Quest Nightmare benchmark from Urahara Shop's own damage rankings.

Each quest page ranks the best 32 characters per boss set, with skills, traits and killers
already counted. A unit's score is its best share of the top damage in any list. Every unit also gets a
rating and tier: ranked units from rankings plus kit, the rest estimated from the kit alone.
Re-runs only when a new week or new character appears.
"""
import datetime as dt, json, re, sys
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path
import numpy as np
from modes import mode_scores, overall
import provisional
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
            write_scores(chars, json.loads(target.read_text())["lists"])
            print("rankings up to date, ratings recalculated")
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


def kit_scores(chars, gq):
    """Predict Guild Quest damage share from the kit (ridge regression), as a 0-100 percentile for EVERY unit.
    Release date is deliberately not a feature: a resurrection is a revamp of an old unit, not a new one."""
    def feats(c):
        f = {"stat": max(c["stats"].get("ATK", 0), c["stats"].get("SP", 0)) / 100, "res": 1 if c["resurrected"] else 0}
        for group in ("killers", "traits", "skills", "innate"):
            for name, val in c.get(group, []):
                key = group + ":" + name
                f[key] = f.get(key, 0) + (val if isinstance(val, (int, float)) and abs(val) <= 200 else 100) / 100
        return f
    rows = [feats(c) for c in chars]
    count = Counter(k for r in rows for k in r)
    names = sorted(k for k, n in count.items() if n >= 8)
    X = np.array([[1.0] + [r.get(k, 0) for k in names] for r in rows])
    y = np.array([gq.get(c["id"], 0) for c in chars], dtype=float)
    pen = np.eye(X.shape[1]) * 3.0
    pen[0, 0] = 0
    # a brand-new unit without rankings is unknown, not a zero: keep it out of the training rows
    known = np.array([c["id"] in gq or c["released"][:10] < (dt.date.today() - dt.timedelta(days=provisional.NEW_DAYS)).isoformat() for c in chars])
    pred = X @ np.linalg.solve(X[known].T @ X[known] + pen, X[known].T @ y[known])
    order = pred.argsort().argsort()
    return {c["id"]: round(100 * order[i] / (len(chars) - 1)) for i, c in enumerate(chars)}


TRAIT_WEIGHT = {"cool_time_reudction_rate": 1.0, "last_atk_dmg_up_rate_heavy": .9, "full_hp_dmg_up_rate_heavy": .85,
                "full_hp_dmg_up_rate": .85, "last_atk_dmg_up_rate_normal": .8, "last_atk_dmg_up_rate_ex": .8,
                "full_hp_dmg_up_rate_normal": .7, "last_dmg_down_rate_all": .6, "dmg_invalid_probability": .6, "atk": .6,
                "enemy_": .55, "dying_survival_probability": .55, "lower_hp_dmg_up_rate": .5, "drop_up": .5,
                "block_start_healing_rate": .45, "regist_": .35, "hp": .3}
UTILITY_WEIGHT = {"penetrate": 3, "invalid_guard": 2, "invalid_gurard": 3, "evade_invalid": 2, "belong_dmg_invalid": 2,
                  "regist_": 1, "super_armor": 1, "auto_start_barrier": 1, "sp_atk_hit_up": 1, "range_up": .5, "shunpo_up_num": .5,
                  "hit_hidden": 1, "killer_effect": 2, "attribute_damage_up": 1.5, "belong_attribute_damage": 1.5,
                  "red_damage_rate": 1, "debuff_def": 1, "bad_status_up_time": .5, "invincible_penetration": 1}


def weight(table, name):
    return table.get(name) or next((w for k, w in table.items() if k in name), 0)


def percentile(values):
    """id -> 0-100 rank of each value within the given group (ties share the same number)."""
    ordered = sorted(values.values())
    n = max(1, len(ordered) - 1)
    return {i: round(100 * (bisect_left(ordered, v) + bisect_right(ordered, v) - 1) / 2 / n) for i, v in values.items()}


def link_scores(chars):
    """Value of a unit placed in a link slot: it lends its Soul Trait(s) to the base unit, plus some stats."""
    top = {}
    for c in chars:
        for name, val in c["traits"]:
            top[name] = max(top.get(name, 0), abs(val))
    raw = {c["id"]: sum(weight(TRAIT_WEIGHT, n) * abs(v) / top[n] for n, v in c["traits"] if top[n])
           + 0.1 * max(c["stats"].get("ATK", 0), c["stats"].get("SP", 0)) / 1000 for c in chars}
    return percentile(raw)


def scale(p, anchors):
    (a, ra), (b, rb) = next((l, h) for l, h in zip(anchors, anchors[1:]) if p <= h[0])
    return ra + (rb - ra) * (p - a) / (b - a)


# percentile within the benchmark group -> rating on the shared scale
NORMAL = [(0, 3), (20, 22), (40, 38), (60, 55), (82, 75), (95, 90), (100, 99)]
# resurrected units are revamps: roughly the best 4% of them reach A, the next 16% B, the next 25% C
RESURRECTED = [(0, 0), (30, 25), (55, 40), (80, 55), (96, 75), (100, 86)]
PVP = [(0, 25), (50, 50), (80, 70), (100, 92)]


def ratings(chars, modes, link):
    """One overall rating per unit. Normal and resurrected units are each ranked against their own kind first;
    PvP units are also ranked among themselves, which can only lift them."""
    mode = {c["id"]: overall(modes[c["id"]]["modes"]) for c in chars}
    out, ranks = {}, {}
    for resurrected, anchors in ((0, NORMAL), (1, RESURRECTED)):
        group = [c for c in chars if bool(c["resurrected"]) == bool(resurrected)]
        composite = {c["id"]: mode[c["id"]] for c in group}
        if resurrected:  # their two soul traits make link value part of what they are worth
            m = percentile(composite)
            l = percentile({c["id"]: link[c["id"]] for c in group})
            composite = {i: .75 * m[i] + .25 * l[i] for i in m}
        order = sorted(composite, key=composite.get, reverse=True)
        for i, p in percentile(composite).items():
            out[i] = scale(p, anchors)
            ranks[i] = {"res_rank": order.index(i) + 1 if resurrected else None}
    fighters = [c for c in chars if "pvp" in modes[c["id"]]["modes"]]
    composite = {c["id"]: .75 * modes[c["id"]]["modes"]["pvp"] + .25 * mode[c["id"]] for c in fighters}
    calls = OUT / "my_calls.json"  # no public PvP ranking exists, so the player's own call outranks the estimate
    for i in json.loads(calls.read_text()).get("pvp_best", []) if calls.exists() else []:
        if i in composite:
            composite[i] = 101
    order = sorted(composite, key=composite.get, reverse=True)
    for i, p in percentile(composite).items():
        out[i] = max(out[i], .7 * scale(p, PVP) + .3 * out[i])
        ranks[i]["pvp_rank"] = 1 + sum(v > composite[i] for v in composite.values())
    for i, least in (json.loads(calls.read_text()).get("min_rating", {}) if calls.exists() else {}).items():
        if i in out:  # proven in the player's own games
            out[i] = max(out[i], least)
    return {i: (round(v), ranks[i]) for i, v in out.items()}


def tier_of(r):
    return "S" if r >= 90 else "A" if r >= 75 else "B" if r >= 55 else "C" if r >= 40 else "D" if r >= 25 else "E"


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
            s["top10"] += pos <= 10 and share >= 50  # a low-damage top-10 says nothing
            s["types"].update(l["enemy_types"])
            s["best_rank"] = min(s["best_rank"], pos)
            if share > s["score"]:
                s["score"] = share
                s["where"] = f"{l['week']} {'/'.join(l['enemy_types'])} {l['boosted']} {l['bosses']}"
    kit = kit_scores(chars, {i: s["score"] for i, s in seen.items()})
    link = link_scores(chars)
    modes = mode_scores(chars, seen, kit, percentile)
    rated = ratings(chars, modes, link)
    out = []
    for c in chars:
        s = seen.get(c["id"], {"score": 0, "best_rank": None, "lists": 0, "top3": 0, "top10": 0, "types": set(), "where": ""})
        k = kit[c["id"]]
        rating, rank = rated[c["id"]]
        res_rank = rank["res_rank"]
        basis = ("GQ rankings" if s["lists"] else "GQ estimate") + " + Senkaimon lists + stats and skills estimate" + (" + PvP kit" if "pvp_rank" in rank else "")
        out.append({"id": c["id"], "name": c["name"], "version": c["version"], "element": c["element"],
                    "resurrected": bool(c["resurrected"]), **modes[c["id"]], "pvp_rank": rank.get("pvp_rank"), "killers": [x[0] for x in c["killers"]],
                    "rating": rating, "tier": tier_of(rating), "basis": basis, "kit": k,
                    "res_rank": res_rank, "link": link[c["id"]], "link_grade": "great" if link[c["id"]] >= 80 else "good" if link[c["id"]] >= 50 else "niche",
                    "soul_traits": c["traits"],
                    "score": s["score"], "best_rank": s["best_rank"], "lists": s["lists"], "top3": s["top3"], "top10": s["top10"],
                    "support": sorted({n for n, _ in c.get("skills", []) + c.get("innate", []) if n in ("barrier_increased", "heal_range_up", "heal_up_rate", "buff_up_rate", "buff_time_up")}),
                    "enemy_types": sorted(s["types"]), "best_in": s["where"], "released": c["released"]})
    provisional.apply(chars, out, scale, NORMAL)
    for u in out:
        if u.get("provisional"):
            u["tier"] = tier_of(u["rating"])
    out.sort(key=lambda x: (-x["rating"], -x["score"], x["best_rank"] or 99))
    (OUT / "benchmark.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
