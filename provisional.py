"""A new unit with no Guild Quest ranking yet gets a provisional rating from its kit, shown beside the closest ranked unit:
same attribute, attack type (normal or strong), killer and affiliation. Senkaimon is left out while the tower lists lag."""
from datetime import date, timedelta
from modes import WEIGHTS, skills

NEW_DAYS = 45


def profile(c):
    return {"element": c["element"], "attack": "strong" if c["stats"].get("SP", 0) > c["stats"].get("ATK", 0) else "normal",
            "killers": {k.replace("_plus", "") for k, *_ in c.get("killers", [])}, "affiliation": set(c["affiliation"])}


def closest(new, ranked):
    """Best ranked match, relaxing affiliation first and then killer; attribute and attack type always hold."""
    p = profile(new)
    names = {n for n, _ in skills(new)}
    base = [c for c in ranked if c["id"] != new["id"] and not c["resurrected"]
            and profile(c)["element"] == p["element"] and profile(c)["attack"] == p["attack"]]
    steps = ((("killer", "affiliation"), "attribute, attack type, killer and affiliation"),
             (("killer",), "attribute, attack type and killer"), (("affiliation",), "attribute, attack type and affiliation"),
             ((), "attribute and attack type only"))
    for need, label in steps:
        found = [c for c in base if ("killer" not in need or p["killers"] & profile(c)["killers"])
                 and ("affiliation" not in need or p["affiliation"] & profile(c)["affiliation"])]
        if found:
            def alike(c):
                other = {n for n, _ in skills(c)}
                return len(names & other) / len(names | other or {1})
            return max(found, key=lambda c: (alike(c), c["released"])), label
    return None, None


def estimate(unit, kit):
    """Mode scores for the new unit. Guild Quest comes from its own kit: tested on recent units, that predicts
    far better than borrowing the closest unit's score (only one unit tops each matchup)."""
    modes = dict(unit["modes"])
    modes["gq"] = round(.9 * kit)
    use = [k for k in WEIGHTS if not (k == "senkaimon" and not modes[k])]
    return modes, sum(WEIGHTS[k] * modes[k] for k in use) / sum(WEIGHTS[k] for k in use)


def apply(chars, out, scale, anchors):
    """Mutates the benchmark rows of new, never-ranked units."""
    by_id = {c["id"]: c for c in chars}
    rows = {u["id"]: u for u in out}
    ranked = [c for c in chars if rows[c["id"]]["lists"]]
    peers = [sum(WEIGHTS[k] * u["modes"][k] for k in WEIGHTS) for u in out if not u["resurrected"]]
    since = (date.today() - timedelta(days=NEW_DAYS)).isoformat()
    for u in out:
        if u["lists"] or u["resurrected"] or u["released"][:10] < since:
            continue
        match, label = closest(by_id[u["id"]], ranked)
        if not match:
            continue
        m = rows[match["id"]]
        u["modes"], value = estimate(u, u["kit"])
        u["rating"] = round(scale(100 * sum(v < value for v in peers) / len(peers), anchors))
        u["provisional"] = True
        u["closest"] = {"name": m["name"], "version": m["version"], "tier": m["tier"], "rating": m["rating"], "shares": label}
        u["basis"] = "PROVISIONAL: no Guild Quest ranking yet, estimated from " + m["name"] + " (" + m["version"] + ")"
