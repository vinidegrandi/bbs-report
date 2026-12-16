"""Writes a 'why' block onto every unit of the roster page data: python3 explain.py units.json"""
import json, re, sys
from datetime import date
from collections import defaultdict
from pathlib import Path
import kit
from benchmark import OUT, percentile
from modes import overall

NAMED = {"last_atk_dmg_up_rate_normal": "Bruiser +{}%", "last_atk_dmg_up_rate_heavy": "Berserker +{}%", "last_atk_dmg_up_rate_ex": "Devastation +{}%",
         "sp_atk_hit_up_num": "Frenzy +{}", "normal_atk_hit_up_num": "Flurry +{}", "ex_atk_hit_up_num": "Bombardment +{}",
         "sp_atk_range_up_rate": "Havoc +{}%", "normal_atk_range_up_rate": "Long Reach +{}%", "ex_atk_range_up_rate": "Blast Zone +{}%",
         "shunpo_up_num": "Sprinter +{}", "cool_time_reudction_rate": "Strong attack recharge -{}%", "normal_atk_speed_up_rate": "Attack speed +{}%",
         "killer_effect_rate": "Killer Effect +{}%", "red_damage_rate": "Melee damage +{}%", "blue_damage_rate": "Ranged damage +{}%",
         "attribute_damage_up": "Attribute damage +{}%", "buff_up_rate": "Stronger buffs +{}%", "full_hp_dmg_up_rate": "+{}% damage at full health",
         "full_hp_dmg_up_rate_normal": "+{}% normal damage at full health", "full_hp_dmg_up_rate_heavy": "+{}% strong damage at full health",
         "last_dmg_down_rate_all": "Damage taken -{}%", "dmg_invalid_probability": "{}% chance to ignore damage", "dying_survival_probability": "{}% to survive a lethal hit"}
FLAGS = {"debuff_def_with_ex": "Weakens defense", "debuff_atk_with_ex": "Weakens attack", "super_armor": "No flinching", "invalid_super_armor": "Breaks enemy super armor",
         "penetrate_red_guard_and_invalid": "Pierces melee guard", "penetrate_blue_guard_and_invalid": "Pierces ranged guard", "auto_start_barrier": "Starting barrier",
         "barrier_increased": "Extra barriers", "reflect_bad_state_and_heal": "Reflects ailments and heals", "heal_range_up": "Wider healing"}
AILMENT = {"inj": "lacerated", "par": "paralyzed", "frz": "frozen", "wek": "weakened", "brn": "burning"}
RESIST = {"wek": "Weaken", "par": "Paralysis", "frz": "Freeze", "brn": "Burn", "psn": "Poison", "slow": "Slow", "bad_state": "All ailment"}


def skill_lines(c):
    found, resist, out = {}, [], []
    for g in ("traits", "skills", "innate"):
        for n, *v in c.get(g, []):
            v = v[0] if v and isinstance(v[0], (int, float)) else 1
            found[n] = found.get(n, 0) + v
    for n, v in found.items():
        v = int(v) if float(v).is_integer() else v
        if n in NAMED:
            out.append(NAMED[n].format(v))
        elif n in FLAGS:
            out.append(FLAGS[n])
        elif n == "attack_bad_status_up_time":
            out.append(f"Debilitator +{v // 1000}s")
        elif n == "buff_time_up":
            out.append(f"Enhancer +{v // 1000}s")
        elif n.startswith("enemy_") and n.endswith("_damage_rate"):
            a = n[6:-12]
            out.append(f"+{v}% damage vs {AILMENT[a]} enemies" if a in AILMENT else f"+{v}% damage vs ailing enemies")
        elif n.startswith("regist_") and n.endswith("_time_rate"):
            r = n[7:-10]
            if r in RESIST:
                resist.append(RESIST[r])
        elif n.startswith("guild_battle_"):
            base = n[13:]
            if base in NAMED:
                out.append("Guild Quest only: " + NAMED[base].format(v))
    if resist:
        out.append("Resists " + ", ".join(sorted(set(resist))))
    pvp = sum(n.startswith("team_battle") for n in found)
    if pvp:
        out.append(f"{pvp} PvP-only skills")
    return out


import ln


def pick(values, n):
    return values[:n]


def towers_text(towers):
    names = []
    for t in towers:
        m = re.match(r"(.+?) Tower \((\w+)", t)
        names.append(m[1] if m else t)
    names = list(dict.fromkeys(names))
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def describe(c, b, k, beats, mode, info, ln_on, names, best_lists, calls):
    """A short written explanation of why this unit is rated the way it is."""
    i, m = c["id"], b["modes"]
    kind = "resurrected" if b["resurrected"] else "regular"
    out = []
    word = {"S": "top tier", "A": "a strong unit", "B": "a good unit", "C": "an average unit", "D": "a below-average unit", "E": "a weak unit"}[b["tier"]]
    out.append(f"Tier {b['tier']}, {word}: it beats about {beats[i]}% of {kind} 6-star units"
               + (f" and ranks {b['pvp_rank']} among PvP units" if b["pvp_rank"] else "") + ".")
    # Guild Quest: the biggest part of the rating
    place = info.get(i)
    if place:
        txt = "; ".join(place["places"][:2]).replace("; ", ", and ")
        out.append(f"In Guild Quest, Las Noches' tested teams (real players, same gear for everyone) put it {txt}.")
    elif names and ln.unseen(c, names):
        out.append("Las Noches, which tests teams for each Guild Quest rotation, never uses this character as a damage dealer or as a support, so its Guild Quest score is held back"
                   + (" (it is not written off: a niche pick can still be good in the right week)." if ln_on else "; the weekly damage lists below still count."))
    elif names:
        out.append("Las Noches lists no version of this unit as a damage dealer, so for Guild Quest I rely on the weekly damage lists.")
    if best_lists:
        what, share, weeks = best_lists
        out.append(f"In the weekly lists its best result is {share}% of the top damage against {what}, in {weeks} week{'s' if weeks != 1 else ''}"
                   + (", which is too short a record to be sure." if b["lists"] < 5 else "."))
    elif not place:
        out.append("It has not appeared in any weekly Guild Quest ranking, so its Guild Quest score is estimated from its kit.")
    # kit
    lines = skill_lines(c)
    if lines:
        out.append("Its kit: " + ", ".join(lines[:5]).replace(" ·", ",") + (", and more." if len(lines) > 5 else "."))
    else:
        out.append("Its kit has no standout damage skills.")
    # Senkaimon
    if b["towers"]:
        out.append(f"In Senkaimon it is a recommended pick for {towers_text(b['towers'])}.")
    elif m.get("senkaimon", 0) >= 50:
        out.append("In Senkaimon it is an alternative pick rather than a first choice.")
    else:
        out.append("It is rarely a pick in the Senkaimon towers that are open now.")
    # link / support / resurrection
    if b["resurrected"]:
        out.append(f"As a resurrected unit it is compared with other resurrected units, and its link value ({b['link_grade']}) counts for part of that.")
    elif b.get("link_grade") == "great":
        out.append("It also makes a great link for other units.")
    if i in calls.get("pvp_best", []) or i in calls.get("min_rating", {}):
        out.append("I raised this rating from what you have seen in your own play.")
    released = b.get("released")
    if released and (date.today() - date.fromisoformat(released[:10])).days < 30:
        out.append("It is very new, so expect this to move as more data arrives.")
    return " ".join(out)


def main(path):
    chars = json.loads((OUT / "characters.json").read_text())
    bench = {u["id"]: u for u in json.loads((OUT / "benchmark.json").read_text())}
    calls = json.loads((OUT / "my_calls.json").read_text())
    scores = kit.score(chars)
    info, names = ln.analyse(chars)
    hits = defaultdict(lambda: defaultdict(list))
    for l in json.loads((OUT / "gq_rank.json").read_text())["lists"]:
        top = max((r["dps"] or 0 for r in l["rows"]), default=0)
        for r in l["rows"]:
            if r["dps"] and top:
                what = " / ".join(t.replace("neutral", "no affiliation").replace("_", " ") for t in l["enemy_types"]) + f" enemies ({l['boosted']}, {l['bosses']} boss)"
                hits[r["id"]][what].append(round(100 * r["dps"] / top))
    mode = {i: overall(b["modes"]) for i, b in bench.items()}
    beats = {}
    for res in (False, True):
        group = [i for i, b in bench.items() if b["resurrected"] == res]
        comp = {i: mode[i] for i in group}
        if res:
            m, l = percentile(comp), percentile({i: bench[i]["link"] for i in group})
            comp = {i: .75 * m[i] + .25 * l[i] for i in group}
        beats.update(percentile(comp))
    ids = defaultdict(list)
    for c in chars:
        ids[(c["name"].strip(), c["version"] or "", c["element"], bool(c["resurrected"]))].append(c)
    element = {"Technique": 1, "Heart": 2, "Power": 3, "Speed": 4, "Mind": 5}
    units = json.loads(Path(path).read_text())
    missing = 0
    for u in units:
        found = ids.get((u["n"].strip(), u["v"] or "", element[u["a"]], bool(u.get("res"))))
        if not found:
            missing += 1
            continue
        c = found[0]
        i, b = c["id"], bench[c["id"]]
        u["t"], u["r"], u["e"], u["res"] = b["tier"], b["rating"], not b["lists"], bool(b["resurrected"])  # icon tier and rating always follow the latest benchmark
        if b.get("link_grade"):
            u["lk"] = b["link_grade"]
        best = sorted(hits.get(i, {}).items(), key=lambda kv: (-max(kv[1]), -len(kv[1])))[:1]
        best_lists = (best[0][0], max(best[0][1]), len(best[0][1])) if best else None
        b = {**b, "released": b.get("released")}
        u["why"] = [["Why", describe(c, b, scores[i], beats, mode, info, ln.RATE, names, best_lists, calls)]]
    Path(path).write_text(json.dumps(units, ensure_ascii=False, separators=(",", ":")))
    print(len(units), "units,", missing, "unmatched")


if __name__ == "__main__":
    main(sys.argv[1])
