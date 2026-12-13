"""How every unit fares in each game mode, combined into one overall rating.

Guild Quest   observed damage rankings (Urahara), kit estimate where a unit never ranked
Limit Breaker no public ranking exists, so an estimate: damage plus survival, against units of the same attribute
Senkaimon     BBS-Simulator's Perfect / Okay lists for every tower stage; rare picks count more
Conquest      entry is limited by affiliation + attribute, so strength inside that niche
PvP           only for units with PvP-exclusive skills: those skills, their stats and how recent they are
"""
import json, math, re
from datetime import date
from pathlib import Path

OUT = Path("data")
WEIGHTS = {"gq": .45, "lb": .25, "senkaimon": .18, "conquest": .12}
ELEMENT = {"Technique": 1, "Heart": 2, "Power": 3, "Speed": 4, "Mind": 5}
SURVIVAL = ("dmg_invalid", "super_armor", "barrier", "dying_survival", "evade", "dmg_down", "heal", "penetrate", "invalid_guard", "invalid_gurard", "regist_")
NAMES = {"neutral": "No Affiliation", "soul_reaper": "Soul Reaper", "arrancar": "Arrancar", "hollow": "Hollow", "quincy": "Quincy",
         "stern_ritter": "Stern Ritter", "human": "Human", "captain": "Captain", "espadas": "Espada", "squad_zero": "Squad Zero"}


def skills(c):
    return [(str(x[0]), x[1] if len(x) > 1 else 1) for g in ("skills", "innate", "traits", "extra") for x in c.get(g, []) if x]


def is_pvp(c):
    return any(n.startswith("team_battle") for n, _ in skills(c))


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def senkaimon(chars):
    """Per unit: breadth and best-stage value across towers, plus the towers where it is a Perfect pick."""
    ranks, sim = OUT / "senkaimon_rank.json", OUT / "bbs_characters.json"
    if not ranks.exists() or not sim.exists():
        return {}, {}, {}
    ours = {(norm(c["name"]), norm(c["version"]), c["element"], bool(c["resurrected"])): c["id"] for c in chars}
    portrait = {}
    for x in json.loads(sim.read_text())["data"]:
        m = re.search(r"/character/(\d+)-", x.get("image", {}).get("image", ""))
        uid = ours.get((norm(x["name"]), norm(x.get("variation")), ELEMENT.get(x.get("attribute")), "6r" in x.get("star", [])))
        if m and uid:
            portrait[m.group(1)] = uid
    total, best, towers = {}, {}, {}
    for quest in json.loads(ranks.read_text())["quests"].values():
        floors = quest["floors"]
        here = {}
        for f in floors:
            perfect, okay = f.get("perfect", []), f.get("okay", [])
            for group, value in ((perfect, 1 / math.sqrt(len(perfect) or 1)), (okay, .25 / math.sqrt(len(perfect) + len(okay) or 1))):
                for n in group:
                    uid = portrait.get(n)
                    if not uid:
                        continue
                    here[uid] = here.get(uid, 0) + value
                    best[uid] = max(best.get(uid, 0), value)
                    if group is perfect:
                        t = towers.setdefault(uid, {}).setdefault(quest["name"], [0, 1.0])
                        t[0] += 1
        for uid, v in here.items():
            total[uid] = total.get(uid, 0) + v / math.sqrt(len(floors) or 1)
    top = {u: [f"{name.replace('Senkaimon ', '').strip('()')} ({n[0]} stages)" for name, n in sorted(t.items(), key=lambda kv: -kv[1][0])[:3]]
           for u, t in towers.items()}
    return total, best, top


def conquest_quests():
    """Entry requirements of the current Conquest Challenge, read from the newest notice that lists them."""
    path = OUT / "notices.json"
    if not path.exists():
        return []
    found = [n for n in json.loads(path.read_text())["notices"] if "Requirements by Quest" in n.get("text", "")]
    if not found:
        return []
    text = re.sub(r"\s+", " ", max(found, key=lambda n: int(n["id"]))["text"].split("Requirements by Quest")[-1])
    quests = []
    for level in ("Hard", "Very Hard", "Nightmare"):
        m = re.search(r"\b" + level + r" ★+ \| ([^|]*)\|", text) if level != "Hard" else re.search(r"(?<!Very )\bHard ★+ \| ([^|]*)\|", text)
        if not m:
            continue
        aff = re.search(r"(No Affiliation|(?:Soul Reaper|Arrancar|Hollow|Quincy|Stern Ritter|Human|Captain|Espada|Squad Zero) Affiliation) only", m.group(1))
        el = re.search(r"(Technique|Heart|Power|Speed|Mind) Attribute only", m.group(1))
        quests.append({"level": level, "affiliation": aff and (aff.group(1) if aff.group(1) == "No Affiliation" else aff.group(1)[:-len(" Affiliation")]), "element": el and ELEMENT[el.group(1)]})
    return quests


def mode_scores(chars, seen, kit, percentile):
    """id -> {gq, lb, senkaimon, conquest, pvp?} each 0-100."""
    damage = {c["id"]: .5 * kit[c["id"]] + .5 * seen[c["id"]]["score"] if c["id"] in seen else .85 * kit[c["id"]] for c in chars}
    survive = percentile({c["id"]: len({n for n, _ in skills(c) if any(k in n for k in SURVIVAL)}) for c in chars})
    lb = {}
    for element in {c["element"] for c in chars}:
        lb.update(percentile({c["id"]: .65 * damage[c["id"]] + .35 * survive[c["id"]] for c in chars if c["element"] == element}))
    niche = {}
    for key in {(c["element"], a) for c in chars for a in c["affiliation"]}:
        group = percentile({c["id"]: damage[c["id"]] for c in chars if c["element"] == key[0] and key[1] in c["affiliation"]})
        for i, v in group.items():
            niche[i] = max(niche.get(i, 0), v)
    total, best, top = senkaimon(chars)
    breadth = percentile({c["id"]: total.get(c["id"], 0) for c in chars})
    peak = percentile({c["id"]: best.get(c["id"], 0) for c in chars})
    pvp_units = [c for c in chars if is_pvp(c)]
    kit_pvp = percentile({c["id"]: sum(1 for n, _ in skills(c) if n.startswith("team_battle")) for c in pvp_units})
    stats = percentile({c["id"]: sum(c["stats"].values()) for c in pvp_units})
    newer = percentile({c["id"]: date.fromisoformat(c["released"][:10]).toordinal() for c in pvp_units})
    pvp = {c["id"]: .35 * kit_pvp[c["id"]] + .2 * stats[c["id"]] + .45 * newer[c["id"]] for c in pvp_units}
    quests = conquest_quests()
    modes = {}
    for c in chars:
        i = c["id"]
        s = seen.get(i)
        gq = .7 * s["score"] + 30 * min(1, s["top10"] / 6) if s else .6 * kit[i]
        if s and s["top3"] >= 3:
            gq = max(gq, 90)
        m = {"gq": round(gq), "lb": round(.7 * lb[i] + .3 * damage[i]),
             "senkaimon": round(.5 * breadth[i] + .5 * peak[i]) if i in total else 0,
             "conquest": round(.6 * niche.get(i, 0) + .4 * damage[i])}
        if i in pvp:
            m["pvp"] = round(pvp[i])
        now = [q["level"] for q in quests
               if (not q["element"] or q["element"] == c["element"]) and (not q["affiliation"] or q["affiliation"] in [NAMES.get(a) for a in c["affiliation"]])]
        modes[i] = {"modes": m, "towers": top.get(i, []), "conquest_now": now}
    return modes


def overall(m):
    return sum(w * m[k] for k, w in WEIGHTS.items())
