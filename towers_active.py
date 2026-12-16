"""Which Senkaimon towers are active right now, with stage counts and first-clear orbs. Writes data/senkaimon_towers.json.

Permanent: BBS-Simulator's "Quests" list (affiliation x attribute towers). New stages are added every Friday, so the stage count is the larger of the
simulator's floors and the highest stage number named in any "New Stages" notice.
Limited: towers named in an in-game "(SENKAIMON QUEST)" notice whose period has not ended. The simulator keeps every tower ever released; those are ignored.
"""
import json, re
from datetime import datetime, timezone
from pathlib import Path

AFF = {"Soul Reaper": "sr", "Captain/Squad Zero": "captain", "Hollow": "hollow", "Arrancar/Espada": "arrancar",
       "Quincy/Stern Ritter": "quincy", "Human": "human", "No Affiliation": "na"}
norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())


def orbs(floors):
    return [sum((r["a"] or 0) for r in f.get("rewards", []) if r.get("k") == "orb") for f in floors]


def stage_counts(notices):
    """Highest stage number per tower named in 'New Stages' notices, e.g. {('Soul Reaper', 'Mind'): 10}."""
    out = {}
    for n in notices:
        t = re.sub(r"\s+", " ", n.get("text", ""))
        if "New Stages" not in t:
            continue
        for m in re.finditer(r"((?:" + "|".join(map(re.escape, AFF)) + r")) Tower \((\w+)\) \|((?: Stage \d+ [^|]*\|)+)", t):
            top = max(int(x) for x in re.findall(r"Stage (\d+)", m.group(3)))
            k = (m.group(1), m.group(2))
            out[k] = max(out.get(k, 0), top)
    return out


def limited(notices, quests, now):
    found = []
    for n in notices:
        t = re.sub(r"\s+", " ", n.get("text", ""))
        m = re.search(r"\(SENKAIMON QUEST\) (.+?) Notices", t)
        a = re.search(r"Available: (\d+)/(\d+) \d+:\d+ - (\d+)/(\d+) (\d+):(\d+)", t)
        if not (m and a):
            continue
        sm, sd, em, ed, eh, emi = map(int, a.groups())
        year = now.year if sm <= now.month or sm - now.month < 6 else now.year - 1
        end = datetime(year + (1 if em < sm else 0), em, ed, eh, emi, tzinfo=timezone.utc)
        if end < now:
            continue
        want = norm(re.sub(r"^the ", "", m.group(1).strip(), flags=re.I))
        for qid, q in quests.items():
            if q["kind"] == "Main" and want and want in norm(q["name"]):
                found.append((qid, q, end, n["id"]))
    return found


def main():
    now = datetime.now(timezone.utc)
    quests = json.loads(Path("data/senkaimon_rank.json").read_text())["quests"]
    notices = json.loads(Path("data/notices.json").read_text())["notices"]
    named = stage_counts(notices)
    # The notices list only holds recent notices, so remember what an earlier run found: stage counts never go down,
    # and a limited tower stays until its own end date.
    try:
        before = json.loads(Path("data/senkaimon_towers.json").read_text())
    except Exception:
        before = {"permanent": [], "limited": []}
    for t in before.get("permanent", []):
        k = (next((a for a, v in AFF.items() if v == t["key"]), None), t["attr"])
        named[k] = max(named.get(k, 0), t["stages"])
    perm = []
    for qid, q in quests.items():
        m = re.match(r"(.+?) Tower \((\w+)\)$", q["name"].strip())
        if q["kind"] != "Quests" or not m or m.group(1) not in AFF:
            continue
        aff, attr = m.groups()
        have = len(q["floors"])
        perm.append({"id": qid, "key": AFF[aff], "aff": aff, "attr": attr, "name": q["name"], "stages": max(have, named.get((aff, attr), 0)),
                     "known": have, "orbs": orbs(q["floors"])})
    lim = [{"id": qid, "key": "lim-" + norm(q["name"].replace("Senkaimon", "")), "name": re.sub(r"^Senkaimon \((.*)\)$", r"\1", q["name"]),
            "end": end.isoformat(), "notice": nid, "stages": len(q["floors"]), "orbs": orbs(q["floors"])} for qid, q, end, nid in limited(notices, quests, now)]
    have = {x["id"] for x in lim}
    lim += [t for t in before.get("limited", []) if t["id"] not in have and datetime.fromisoformat(t["end"]) > now]
    Path("data/senkaimon_towers.json").write_text(json.dumps({"built": now.isoformat(), "permanent": perm, "limited": lim}, ensure_ascii=False, separators=(",", ":")))
    print(len(perm), "permanent towers;", len(lim), "limited:", [x["name"] for x in lim], "; longer than the simulator:", {f"{a} {b}": n for (a, b), n in named.items()})


if __name__ == "__main__":
    main()
