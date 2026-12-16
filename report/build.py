"""Turn the day's judgement (verdicts, reminders, team) into the Soul Report page data.

usage (from the repo root): python3 report/build.py judgement.json [edits.json] OUTDIR
judgement.json follows report/judgement.example.json. edits.json is a list of the roster page's "edits"
documents ({n, v, a, own, sm, ls, tr}). Writes OUTDIR/data.json and OUTDIR/img/*, and prints the file list.
"""
import datetime as dt, json, re, shutil, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
A = ["", "Technique", "Heart", "Power", "Speed", "Mind"]


def norm(s):
    return re.sub(r"\W+", "", (s or "").lower().replace(" version", "")).replace("base", "")


sys.path.insert(0, str(Path(__file__).resolve().parent))
import overlap  # noqa: E402


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main(judgement, edits, out):
    j, out = load(judgement), Path(out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "img").mkdir(parents=True)
    banners, bench = load(ROOT / "data/banners.json"), load(ROOT / "data/benchmark.json")
    notices = load(ROOT / "data/notices.json")["notices"]
    roster = load(ROOT / "report/units.json")
    sheet = Image.open(ROOT / "report/icons.jpg")
    cell = sheet.width // 30
    icon = {}
    for i, u in enumerate(roster):
        icon.setdefault((norm(u["n"]), norm(u["v"]), u["a"], bool(u.get("res"))), (i, u))
    rated = {}
    for b in bench:
        rated.setdefault((norm(b["name"]), norm(b["version"]), A[b["element"]], bool(b["resurrected"])), b)
    changed = {(norm(e["n"]), norm(e["v"]), e["a"]): e for e in edits}
    missing = []

    def unit(name, ver, att, res=None):
        key = (norm(name), norm(ver), att)
        tries = [bool(res)] if res is not None else [False, True]
        b = next((rated[key + (r,)] for r in tries if key + (r,) in rated), None)
        if not b:
            missing.append(f"{name} ({ver}, {att})")
        r = bool(b["resurrected"]) if b else bool(res)
        hit = icon.get(key + (r,)) or icon.get(key + (not r,))
        d = {"img": None, "name": name, "ver": ver or "Base", "att": att, "tier": b["tier"] if b else "-",
             "res": r, "sm": 0, "stars": ""}
        own = None
        if hit:
            i, u = hit
            d["img"] = f"img/u{i}.jpg"
            x, y = (i % 30) * cell, (i // 30) * cell
            sheet.crop((x, y, x + cell, y + cell)).resize((96, 96), Image.LANCZOS).save(out / d["img"], quality=84)
            own = u.get("own")
        e = changed.get(key)
        if e:
            own = {"sm": e.get("sm") or 1, "st": (own or {}).get("st", "")} if e.get("own") else None
        if own:
            d["sm"], d["stars"] = own.get("sm") or 1, own.get("st", "")
        return d

    def named(u, **extra):
        d = unit(u["name"], u.get("ver", ""), u["att"], u.get("res"))
        d.update(extra)
        return d

    art_index = load(ROOT / "data/art/index.json") if (ROOT / "data/art/index.json").exists() else {}

    def art(*needles, notice=None):
        if notice:
            ids = [notice]
        else:  # exact notice title first; notices drop off the news list while their banner runs, so titles are saved
            want = [norm(s) for s in needles if s]
            ids = [i for i, t in art_index.items() if norm(t) in want]
            ids += [n["id"] for n in notices if any(s in n["text"] for s in needles)]
            ids += [i for i, t in art_index.items() if any(w and (w in norm(t) or norm(t) in w) for w in want)]
        for i in ids:
            src = ROOT / f"data/art/banner_{i}.jpg"
            if src.exists():
                shutil.copy(src, out / f"img/{src.name}")
                return f"img/{src.name}"
        return None

    box = overlap.Box(edits)
    cards = []
    for c in j.get("banners", []):
        g = next((g for g in banners if g.get("name") == c["name"]), None)
        if not g:
            missing.append("banner " + c["name"])
            continue
        found = re.findall(r"\s*,?\s*([^,\[\]]+?)(?: \(([^)]*)\))? \[(\d)\]", g["featured"][len(g["name"]):].strip())
        units = sorted((unit(n, v, A[int(a)]) for n, v, a in found), key=lambda u: "SABCDE-".index(u["tier"]))
        compare = []
        for n, v, a in found:
            r = box.compare(n, v, A[int(a)])
            if not r or r["status"] == "owned":
                continue
            h = r["have"]
            yours = f"your {h['name']} ({h['tier']}, SM{h['sm']})" if h else ""
            what = {"upgrade": f"beats {yours}", "covered": f"covered by {yours}", "better kit": f"rated like {yours}, stronger skills", "new role": "nothing like it in your box"}[r["status"]]
            compare.append({"status": r["status"], "fav": r["fav"], "text": f"{n.strip()} ({A[int(a)]}, {r['tier']}{'?' if r['provisional'] else ''}): {what}"})
        compare.sort(key=lambda x: (x["status"] == "covered", x["fav"] is None))
        cards.append({**c, "title": c.get("title") or c["name"], "end": g["end"], "art": art(c["name"]), "units": units, "compare": compare})

    data = {k: j.get(k) for k in ("asOf", "orbs", "headline", "sub", "plan", "today", "orbsLeft", "unverified")}
    data["banners"] = cards
    for key in ("expiring", "news", "events"):
        rows = []
        for r in j.get(key, []):
            r = dict(r)
            if not r.get("notice") and r.get("title"):  # no notice id given: match the title against the notice headings
                t = re.sub(r"[^a-z0-9 ]", "", r["title"].lower()).strip()
                r["notice"] = next((n["id"] for n in notices if t and t in re.sub(r"[^a-z0-9 ]", "", n["text"][:200].lower())), None)
            if r.get("notice"):
                r["art"] = art(notice=str(r["notice"]))
            if r.get("units"):
                r["units"] = [named(u) for u in r["units"]]
            rows.append(r)
        data[key] = rows
    gq = j.get("gq")
    if gq:
        team = lambda g: {**g, "team": [named(u, role=u.get("role", ""), note=u.get("note", "")) for u in g.get("team", [])]}
        data["gq"] = team(gq)
        if gq.get("next"):
            data["gq"]["next"] = team(gq["next"])
    now = dt.datetime.now(dt.timezone.utc)
    data["builtAt"] = now.isoformat(timespec="seconds")  # machine-readable build time, read by pipeline.py status
    data["reportDate"] = (now - dt.timedelta(hours=3)).date().isoformat()  # São Paulo date (UTC-3, no DST)
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    files = [{"as": str(p.relative_to(out)), "path": str(p.resolve())} for p in sorted(out.rglob("*")) if p.is_file()]
    print(json.dumps({"files": files, "not_found": missing}))


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2 or len(args) > 3:
        sys.exit("usage: build.py judgement.json [edits.json] out_folder (exactly these arguments, nothing after them)")
    target = Path(args[-1]).resolve()
    # the output folder is deleted first: never let it be the repository, a folder holding it, or the current folder
    if target == ROOT or target in ROOT.parents or target == Path.cwd().resolve() or ROOT in target.parents and target.name in ("site", "data", "report"):
        sys.exit(f"refusing to delete {target}: use a new, empty output folder outside the repository")
    main(args[0], load(args[1]) if len(args) == 3 else [], args[-1])
