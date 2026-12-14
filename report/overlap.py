"""Every banner unit against what the player already owns: same attribute, killer, affiliation,
melee/ranged and strong/normal attack focus.

    python3 report/overlap.py edits.json      prints it for all banners (run before writing the verdicts)
build.py adds the same result to the report page."""
import json, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from modes import skills  # noqa: E402

A = {1: "Technique", 2: "Heart", 3: "Power", 4: "Speed", 5: "Mind"}
BTW = ("noel niihashi", "ninny spangcole", "balgo", "bruno bangnyfe", "macy baljure")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class Box:
    def __init__(self, edits):
        chars = load(ROOT / "data/characters.json")
        rated = {b["id"]: b for b in load(ROOT / "data/benchmark.json")}
        self.calls = load(ROOT / "data/my_calls.json")
        self.units = {}
        for c in chars:
            self.units.setdefault((norm(c["name"]), norm(c["version"]), A[c["element"]], bool(c["resurrected"])), (c, rated[c["id"]]))
        self.reach = {(norm(u["n"]), norm(u["v"]), u["a"]): u["g"] for u in load(ROOT / "report/units.json")}
        changed = {(norm(e["n"]), norm(e["v"]), e["a"]): e for e in edits}
        self.owned = []
        for u in load(ROOT / "report/units.json"):
            key = (norm(u["n"]), norm(u["v"]), u["a"])
            own, e = u.get("own"), changed.get(key)
            if e:
                own = {"sm": e.get("sm") or 1} if e.get("own") else None
            hit = self.units.get(key + (bool(u.get("res")),))
            if own and hit:
                self.owned.append((*hit, own.get("sm") or 1))

    def favorite(self, name, version=""):
        text = f"{name} {version}".lower()
        for level in ("favorites", "liked"):
            for f in self.calls.get(level, []):
                if (f == "Burn the Witch characters" and ("burn the witch" in text or any(n in text for n in BTW))) or f.lower() in text:
                    return "favorite" if level == "favorites" else "liked"
        return None

    def compare(self, name, version, att):
        hit = self.units.get((norm(name), norm(version), att, False)) or self.units.get((norm(name), norm(version), att, True))
        if not hit:
            return None
        c, b = hit
        out = {"fav": self.favorite(name, version), "rating": b["rating"], "tier": b["tier"], "provisional": bool(b.get("provisional"))}
        if any(o["id"] == c["id"] for o, _, _ in self.owned):
            return {**out, "status": "owned", "have": None}
        # A resurrected unit's rating is ranked among resurrected units only, so across the two
        # groups compare the raw mode scores. A much better stats-and-skills score only matters
        # when the ratings are close.
        def verdict(new, mine):
            if new["resurrected"] != mine["resurrected"]:
                raw = lambda u: sum(w * u["modes"].get(m, 0) for m, w in (("gq", .45), ("lb", .25), ("senkaimon", .18), ("conquest", .12)))
                gap = raw(new) - raw(mine)
            else:
                gap = new["rating"] - mine["rating"]
            if gap > 3:
                return "upgrade"
            return "better kit" if gap >= -3 and new["kit"] - mine["kit"] > 10 else "covered"

        attack = lambda x: x["stats"].get("SP", 0) > x["stats"].get("ATK", 0)
        killers = lambda x: {k.replace("_plus", "") for k, *_ in x.get("killers", [])}
        # units too new for the roster list: read the range off the normal attack (1 melee, 2 ranged)
        reach = lambda x: self.reach.get((norm(x["name"]), norm(x["version"]), A[x["element"]])) or ("Ranged" if x["attacks"]["na"].get("range") == 2 else "Melee")
        same = [(o, r, sm) for o, r, sm in self.owned if o["element"] == c["element"] and attack(o) == attack(c)
                and reach(o) == reach(c) and killers(o) & killers(c) and set(o["affiliation"]) & set(c["affiliation"])]
        if not same:
            return {**out, "status": "new role", "have": None}
        o, r, sm = max(same, key=lambda x: (verdict(b, x[1]) == "covered", x[1]["rating"], x[2]))
        mine, theirs = {n for n, _ in skills(o)}, {n for n, _ in skills(c)}
        alike = round(100 * len(mine & theirs) / len(mine | theirs or {1}))
        status = verdict(b, r)
        return {**out, "status": status,
                "have": {"name": o["name"], "ver": o["version"] or "Base", "tier": r["tier"], "rating": r["rating"], "sm": sm, "skills_alike": alike,
                         "atk": o["stats"].get("ATK"), "sp": o["stats"].get("SP")},
                "new_atk": c["stats"].get("ATK"), "new_sp": c["stats"].get("SP")}


def featured(banner):
    return re.findall(r"\s*,?\s*([^,\[\]]+?)(?: \(([^)]*)\))? \[(\d)\]", banner["featured"][len(banner["name"]):].strip())


def main(edits):
    box, now = Box(load(edits) if edits else []), datetime.now(timezone.utc).isoformat()
    for g in load(ROOT / "data/banners.json"):
        if str(g.get("end", "9")) < now[:len(str(g.get("end", "9")))]:
            continue
        print(f"\n== {g['name']}")
        for name, ver, a in featured(g):
            r = box.compare(name, ver, A[int(a)])
            if not r:
                print(f"  {name} ({ver}): not in the unit data")
                continue
            line = f"  {name} ({ver}, {A[int(a)]}) {r['tier']} {r['rating']}{' PROVISIONAL' if r['provisional'] else ''}{' [' + r['fav'] + ']' if r['fav'] else ''}: {r['status']}"
            if r["have"]:
                h = r["have"]
                line += f" by {h['name']} ({h['ver']}) {h['tier']} {h['rating']} SM{h['sm']}, skills {h['skills_alike']}% alike, ATK/SP {h['atk']}/{h['sp']} vs {r['new_atk']}/{r['new_sp']}"
            print(line)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
