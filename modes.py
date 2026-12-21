"""How every unit fares in each game mode, combined into one overall rating.

Guild Quest   observed damage rankings (Urahara), kit estimate where a unit never ranked
Limit Breaker "stats and skills" on the site. No public ranking exists, so an estimate: damage predicted from the kit plus survival, against
              units of the same attribute. A unit's own Guild Quest result stays out: it already has its 50% (Vini, 2026-12-21)
Senkaimon     BBS-Simulator's Perfect / Okay / Hard lists for every stage of the ACTIVE towers (data/senkaimon_towers.json); rare picks count more
Conquest      monthly event, shown as a note only (not in the rating)
PvP           only for units with PvP-exclusive skills: those skills, their stats and how recent they are
"""
import json, math, re
import ln
from datetime import date
from pathlib import Path

OUT = Path("data")
# Conquest Challenge rotates every month, so it is reported as a note (conquest_now) and kept out of the rating.
WEIGHTS = {"gq": .50, "lb": .30, "senkaimon": .20}
PICK_VALUE = {"perfect": 1.0, "okay": .35, "hard": .12}  # Hard picks can clear a stage, so they count, just far less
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
    active = OUT / "senkaimon_towers.json"
    ids = None
    if active.exists():
        a = json.loads(active.read_text())
        ids = {t["id"] for t in a["permanent"] + a["limited"]}
    for qid, quest in json.loads(ranks.read_text())["quests"].items():
        if ids is not None and qid not in ids:
            continue  # the simulator keeps every tower ever released
        floors = quest["floors"]
        here = {}
        for f in floors:
            perfect, okay, hard = f.get("perfect", []), f.get("okay", []), f.get("hard", [])
            size = len(perfect) + len(okay) + len(hard) or 1
            for group, value in ((perfect, PICK_VALUE["perfect"] / math.sqrt(len(perfect) or 1)),
                                 (okay, PICK_VALUE["okay"] / math.sqrt(len(perfect) + len(okay) or 1)),
                                 (hard, PICK_VALUE["hard"] / math.sqrt(size))):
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
        lb.update(percentile({c["id"]: .65 * kit[c["id"]] + .35 * survive[c["id"]] for c in chars if c["element"] == element}))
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
    ln_info, ln_names = ln.analyse(chars) if ln.RATE else ({}, set())
    modes = {}
    for c in chars:
        i = c["id"]
        s = seen.get(i)
        gq = .7 * s["score"] + 30 * min(1, s["top10"] / 6) if s else .6 * kit[i]
        if s and s["top3"] >= 3:
            gq = max(gq, 90)
        if i in ln_info:  # real tested teams outweigh the weekly lists: share of the rotation leader plus the lead over the next unit
            gq = .7 * ln_info[i]["gq"] + .3 * gq
        elif ln.unseen(c, ln_names):  # never used by Las Noches as damage dealer or support: capped, but not written off
            gq = min(gq, ln.CAP)
        m = {"gq": round(gq), "lb": round(.7 * lb[i] + .3 * kit[i]),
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
