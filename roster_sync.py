"""Appends every 6-star unit in data/benchmark.json that report/units.json lacks, so the site's roster page lists new releases.
New units get a blank icon cell (the sprite has room up to 900 cells) until an icon is added. Also keeps killer names as 'No Affiliation'."""
import hashlib, json, re
from pathlib import Path

A = {1: "Technique", 2: "Heart", 3: "Power", 4: "Speed", 5: "Mind"}
KILL = {"neutral": "No Affiliation", "soul_reaper": "Soul Reaper", "squad_zero": "Squad Zero", "stern_ritter": "Stern Ritter"}
# Display labels for units whose data-source version name hides what they are. Keyed by benchmark id.
# Shown and searchable on the site as "lb"; "v" stays the data-source name because every join uses it.
LABELS = {"nQ6a::Rukia": "Lost Agent/Christmas 2026, Alternate Attribute version"}
uid = lambda bid: "u" + hashlib.sha1(bid.encode()).hexdigest()[:8]
norm = lambda s: re.sub(r"\W", "", (s or "").lower())


def killer(k):
    plus = k.endswith("_plus")
    base = k[:-5] if plus else k
    return KILL.get(base, base.replace("_", " ").title()) + ("+" if plus else "")


def main():
    path = Path("report/units.json")
    units = json.loads(path.read_text())
    bench = json.loads(Path("data/benchmark.json").read_text())
    chars = {c["id"]: c for c in json.loads(Path("data/characters.json").read_text())}
    for u in units:
        if u.get("k"):
            u["k"] = re.sub(r"\bNeutral\b", "No Affiliation", u["k"])
    labels = {uid(b): l for b, l in LABELS.items()}
    for u in units:
        if u["id"] in labels:
            u["lb"] = labels[u["id"]]
    have = {(norm(u["n"]), norm(u["v"]), u["a"], bool(u.get("res"))) for u in units}
    added = []
    for b in sorted(bench, key=lambda x: x.get("released") or ""):
        key = (norm(b["name"]), norm(b["version"]), A[b["element"]], bool(b["resurrected"]))
        if key in have or len(units) >= 900:
            continue
        c = chars.get(b["id"], {})
        units.append({"n": b["name"], "v": b["version"], "a": A[b["element"]], "s": "Gold", "k": ", ".join(killer(k) for k in b.get("killers", [])),
                      "g": "", "d": b.get("released") or "", "t": b.get("tier") or "-", "id": uid(b["id"]),
                      "r": b.get("rating"), "e": False, "res": bool(b["resurrected"]), "lk": b.get("link_grade") or ""})
        if b["id"] in LABELS:
            units[-1]["lb"] = LABELS[b["id"]]
        added.append(f'{b["name"]} ({b["version"]})')
    path.write_text(json.dumps(units, ensure_ascii=False, separators=(",", ":")))
    print("units:", len(units), "added:", added)


main()
