"""Las Noches (https://www.las-noches-bbs.net) damage ranking: real tested Guild Quest teams, same gear for every unit.
Reads data/lasnoches.json (lasnoches.py) and links its rows to benchmark characters by first name + attribute + release date (+-4 days).
"""
import json, re
from datetime import date
from pathlib import Path

ATT = {"tech": 1, "heart": 2, "power": 3, "speed": 4, "mind": 5}
ROTA = {"squad_zero": "Squad Zero", "no_affiliation": "No Affiliation", "stern_ritter": "Stern Ritter", "quincy": "Quincy", "espada": "Espada", "arrancar": "Arrancar",
        "hollow": "Hollow", "human": "Human", "captain": "Captain", "shinigami": "Shinigami"}
ALIAS = {"nnoitra": "Nnoitora", "ichibei": "Ichibe"}  # Las Noches spelling -> spelling in data/characters.json
CAP = 60          # Guild Quest score of a unit that Las Noches never uses (neither as damage dealer nor support)
FRESH_DAYS = 21   # a unit this new may simply not be tested yet
RATE = Path("data/ln_rating_on").exists()  # Las Noches shapes the Guild Quest score only while this flag file exists (the user decides)


def days(a, b):
    return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)


def tokens(name):
    return set(re.split(r"[\s\-]+", name.lower())) - {"and", "de", "tu"}


def damage(x):
    return (x["SA1"] + x["SA2"] + x["SA3"]) / 3


def load(path="data/lasnoches.json"):
    p = Path(path)
    rows = json.loads(p.read_text())["rows"] if p.exists() else []
    for x in rows:
        for unit in (x, *(s for s in x["support"] if s)):
            unit["name"] = ALIAS.get(unit["name"].lower(), unit["name"])
    return rows


def analyse(chars, rows=None):
    """-> (info, names): info[char id] = {'gq': 0-100, 'places': [text]}, names = first names Las Noches uses at all."""
    rows = load() if rows is None else rows
    if not rows:
        return {}, set()
    dated = [c for c in chars if c.get("released")]
    link = {}
    for x in rows:
        cand = [c for c in dated if x["name"].lower() in tokens(c["name"]) and c["element"] == ATT[x["attribute"]] and days(c["released"], x["released"]) <= 4]
        if cand:
            link[id(x)] = min(cand, key=lambda c: days(c["released"], x["released"]))["id"]
    groups = {}
    for x in rows:
        groups.setdefault((x["affiliation"], x["range"], x["sm"]), []).append(x)
    for g in groups.values():
        g.sort(key=damage, reverse=True)
    info = {}
    for (aff, rng, sm), g in groups.items():
        for pos, x in enumerate(g, 1):
            cid = link.get(id(x))
            if not cid:
                continue
            share = damage(x) / damage(g[0])
            lead = 0.0
            if pos == 1 and len(g) > 1:
                lead = max(0.0, min(1.0, (damage(x) / damage(g[1]) - 1) / .5))
            score = 100 * (.8 * share + .2 * lead)
            where = f"{ROTA.get(aff, aff)} {rng}"
            if pos == 1 and len(g) > 1:
                text = f"first in {where} at {sm}/5, about {damage(x) / damage(g[1]):.2f} times the next unit"
            else:
                text = f"{'first' if pos == 1 else 'number ' + str(pos)} in {where} at {sm}/5" + ("" if pos == 1 else f", with {100 * share:.0f}% of the leader's damage")
            rec = info.setdefault(cid, {"gq": 0, "sm": 0, "places": []})
            # the strongest 5/5 result decides; lower Special Move levels only count when there is no 5/5 row
            if sm == 5:
                better = rec["sm"] < 5 or score > rec["gq"]
            else:
                better = rec["sm"] < 5 and (sm, score) > (rec["sm"], rec["gq"])
            if better:
                rec["gq"], rec["sm"] = score, sm
            rec["places"].append((-sm, -score, text, where))
    for rec in info.values():
        seen, texts = set(), []
        for _, _, t, w in sorted(rec["places"]):  # best Special Move level first, one line per rotation
            if w not in seen:
                seen.add(w)
                texts.append(t)
        rec["places"] = texts
    names = {x["name"].lower() for x in rows} | {s["name"].lower() for x in rows for s in x["support"] if s}
    return info, names


def unseen(c, names):
    """True when Las Noches never uses this character (any version) and the unit is old enough to have been tested."""
    released = c.get("released")
    fresh = released and (date.today() - date.fromisoformat(released[:10])).days < FRESH_DAYS
    return bool(names) and not (tokens(c["name"]) & names) and not fresh
