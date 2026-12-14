"""Skill-by-skill kit breakdown (damage, survival, utility). Explains units on the roster page; it does NOT feed the ratings."""
from benchmark import percentile

def vals(c):
    v = {}
    for g in ("traits", "skills", "innate"):
        for n, *x in c.get(g, []):
            x = x[0] if x and isinstance(x[0], (int, float)) else 1
            v[(g == "traits", n)] = v.get((g == "traits", n), 0) + x
    return v

def parts(c):
    v = vals(c)
    s = lambda n: v.get((False, n), 0)
    t = lambda n: v.get((True, n), 0)
    a, st = c["attacks"], c["stats"]
    flurry = s("normal_atk_hit_up_num") or s("guild_battle_normal_atk_hit_up_num")
    frenzy = s("sp_atk_hit_up_num") or s("guild_battle_sp_atk_hit_up_num")
    sar = min(.5, (t("cool_time_reudction_rate") + s("cool_time_reudction_rate")) / 100)
    na = a.get("na", {})
    normal = st["ATK"] * (na.get("hits", 4) + flurry) / 4 * (1 + (s("last_atk_dmg_up_rate_normal") + t("last_atk_dmg_up_rate_normal")) / 100) \
             * (1 + s("normal_atk_speed_up_rate") / 100)
    strong = st["SP"] * sum(x["power"] * (x["hits"] + frenzy) / x["cooldown"] for k, x in a.items() if k.startswith("sa") and x.get("cooldown")) \
             / (1 - sar) * (1 + (s("last_atk_dmg_up_rate_heavy") + t("last_atk_dmg_up_rate_heavy")) / 100)
    special = st["SP"] * (1 + s("ex_atk_hit_up_num") / 3) * (1 + s("last_atk_dmg_up_rate_ex") / 100)
    # conditional bonuses, counted at half value
    bonus = max([x for _, x in c.get("killers", [])] or [0]) + s("killer_effect_rate") \
        + s("attribute_damage_up") + s("belong_attribute_damage_up") + max(t("full_hp_dmg_up_rate"), s("full_hp_dmg_up_rate")) \
        + max([x for (tr, n), x in v.items() if n.startswith("enemy_") and n.endswith("damage_rate") and not tr] or [0]) \
        + max(s("red_damage_rate"), s("blue_damage_rate")) + s("belong_enemy_bad_status_damage_rate")
    has = lambda *keys: sum(1 for (_, n) in v if any(k in n for k in keys))
    survive = 3 * has("auto_start_barrier", "dmg_invalid_probability", "dying_survival") + 2 * has("super_armor", "dmg_down", "healing_rate", "heal_up", "reflect_bad") \
        + has("regist_", "evade") + 3 * sum(1 for x in c.get("extra", []) if x[0] == "auto_start_barrier")
    utility = 3 * has("penetrate", "invalid_gu", "invalid_barrier") + 2 * has("invalid_super_armor", "debuff_", "buff_up", "barrier_increased") \
        + has("bad_status_probability", "bad_status_up_time", "buff_time", "heal_range", "hit_hidden", "evade_invalid") \
        + (s("sp_atk_range_up_rate") + s("normal_atk_range_up_rate") + s("ex_atk_range_up_rate")) / 20 + s("shunpo_up_num")
    return normal, strong, special, bonus, survive, st["HP"] * (1 + st["DEF"] / 1000), utility

def score(chars):
    p = {c["id"]: parts(c) for c in chars}
    col = lambda k: percentile({i: x[k] for i, x in p.items()})
    n, st, sp, b, sv, hp, ut = (col(k) for k in range(7))
    raw = {i: .65 * max(n[i], st[i]) + .1 * min(n[i], st[i]) + .1 * sp[i] + .15 * b[i] for i in p}
    dmg = percentile(raw)
    surv = percentile({i: .6 * sv[i] + .4 * hp[i] for i in p})
    return {i: {"damage": dmg[i], "survival": surv[i], "utility": ut[i], "normal": n[i], "strong": st[i], "special": sp[i],
                "kit": .6 * dmg[i] + .2 * surv[i] + .2 * ut[i]} for i in p}
