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


LN_ATT = {"tech": 1, "heart": 2, "power": 3, "speed": 4, "mind": 5}
LN_ROTA = {"squad_zero": "Squad Zero", "no_affiliation": "No Affiliation", "stern_ritter": "Stern Ritter", "quincy": "Quincy", "espada": "Espada", "arrancar": "Arrancar",
           "hollow": "Hollow", "human": "Human", "captain": "Captain", "shinigami": "Shinigami"}


def las_noches():
    """Las Noches damage ranking (real tested teams, same gear for everyone) -> per-unit evidence text, keyed by benchmark id."""
    path = OUT / "lasnoches.json"
    if not path.exists():
        return {}, set(), 0, set()
    rows = json.loads(path.read_text())["rows"]
    bench = [u for u in json.loads((OUT / "benchmark.json").read_text()) if u.get("released")]
    days = lambda a, b: abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    score = lambda x: (x["SA1"] + x["SA2"] + x["SA3"]) / 3
    top = {}
    for x in rows:
        if x["sm"] == 5:
            top.setdefault((x["affiliation"], x["range"]), []).append(x)
    for v in top.values():
        v.sort(key=score, reverse=True)
    evidence, listed = {}, set()
    for x in rows:
        cands = [u for u in bench if u["name"].split()[0].lower() == x["name"].split()[0].lower() and u["element"] == LN_ATT[x["attribute"]] and days(u["released"], x["released"]) <= 4]
        if not cands:
            continue
        u = min(cands, key=lambda u: days(u["released"], x["released"]))
        listed.add(u["id"])
        if x["sm"] != 5:
            continue
        group = top[(x["affiliation"], x["range"])]
        pos = next(i for i, g in enumerate(group) if g is x) + 1
        place = f"#{pos} of {len(group)} in {LN_ROTA.get(x['affiliation'], x['affiliation'])} {x['range']} (5/5)"
        if pos == 1 and len(group) > 1:
            place += f", {score(x) / score(group[1]):.2f}x the next unit"
        elif pos > 1:
            place += f", {100 * score(x) / score(group[0]):.0f}% of the leader's damage"
        evidence.setdefault(u["id"], []).append(place)
    names = {s["name"].split()[0].lower() for x in rows for s in x["support"] if s} | {x["name"].split()[0].lower() for x in rows}
    return evidence, listed, len(rows), names


def las_noches_safe():
    got = las_noches()
    return got if len(got) == 4 else ({}, set(), 0, set())


def main(path):
    chars = json.loads((OUT / "characters.json").read_text())
    bench = {u["id"]: u for u in json.loads((OUT / "benchmark.json").read_text())}
    calls = json.loads((OUT / "my_calls.json").read_text())
    scores = kit.score(chars)
    ln_evidence, ln_listed, ln_rows, ln_names = las_noches_safe()
    hits = defaultdict(lambda: defaultdict(list))
    for l in json.loads((OUT / "gq_rank.json").read_text())["lists"]:
        top = max((r["dps"] or 0 for r in l["rows"]), default=0)
        for r in l["rows"]:
            if r["dps"] and top:
                what = f"{' / '.join(t.replace("neutral", "no affiliation").replace('_', ' ') for t in l['enemy_types'])}, {l['boosted']}, {l['bosses']} boss"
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
        i, b, k = c["id"], bench[c["id"]], scores[c["id"]]
        u["t"], u["r"], u["e"], u["res"] = b["tier"], b["rating"], not b["lists"], bool(b["resurrected"])  # icon tier and rating always follow the latest benchmark
        if b.get("link_grade"):
            u["lk"] = b["link_grade"]
        m = b["modes"]
        parts = [f"Guild Quest {m.get('gq', 0)}", f"Stats and skills {m.get('lb', 0)}", f"Senkaimon {m.get('senkaimon', 0)}"]
        kind = "resurrected" if b["resurrected"] else "non-resurrected"
        why = [["Why", f"Tier {b['tier']} ({b['rating']}/100): " + " · ".join(parts) + " (weights 50/30/20)"
                + (", plus link value" if b["resurrected"] else "") + f". Beats {beats[i]}% of {kind} units"
                + (f", PvP rank {b['pvp_rank']}" if b["pvp_rank"] else "") + "."]]
        if i in calls.get("pvp_best", []) or i in calls.get("min_rating", {}):
            why.append(["Your call", "rating adjusted from your own experience"])
        best = sorted(hits.get(i, {}).items(), key=lambda kv: (-max(kv[1]), -len(kv[1])))[:3]
        why.append(["Guild Quest", "; ".join(f"vs {w}: best {max(v)}% of top damage, ranked {len(v)} wk" for w, v in best) or "never ranked, so this is an estimate"])
        if b["towers"]:
            why.append(["Senkaimon", ", ".join(re.sub(r"\((\w+) \((\d+) stages?\)?", lambda m: f"({m[1]}): {m[2]} stage{'s' if m[2] != '1' else ''}", t) for t in b["towers"])])
        if ln_rows:
            if i in ln_evidence:
                why.append(["Las Noches", "; ".join(ln_evidence[i][:3]) + " (real tested teams, same gear for all)"])
            elif i in ln_listed:
                why.append(["Las Noches", "Listed as a damage dealer, only at lower Special Move levels"])
            elif not b["resurrected"] and (b["tier"] in "SA"):
                first = b["name"].split()[0].lower()
                why.append(["Las Noches", "Not in its damage ranking" + (" and never used as a support in its tested teams" if first not in ln_names else " (the character appears in other versions)") + "; it lists only about 43 top damage dealers"])
        why.append(["Kit (not in rating)", f"damage {round(k['damage'])} · survival {round(k['survival'])} · utility {round(k['utility'])}"])
        why.append(["Skills", " · ".join(skill_lines(c))])
        u["why"] = why
    Path(path).write_text(json.dumps(units, ensure_ascii=False, separators=(",", ":")))
    print(len(units), "units,", missing, "unmatched")


if __name__ == "__main__":
    main(sys.argv[1])
