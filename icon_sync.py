"""Fills blank icon cells of report/icons.jpg for units added by roster_sync.py.
Source 1: data/icon_map.json {unit id: portrait number}, portraits saved in data/art/<number>.png (art.py saves news portraits).
Source 2: BBS-Simulator's character list (data/bbs_characters.json), matched by name, version and attribute; downloaded on the spot."""
import io, json, re, urllib.request
from pathlib import Path
from PIL import Image

CELL, COLS = 96, 30
norm = lambda s: re.sub(r"\W", "", (s or "").lower())


def blank(sheet, i):
    x, y = (i % COLS) * CELL, (i // COLS) * CELL
    return max(sheet.crop((x, y, x + CELL, y + CELL)).convert("L").getextrema()) < 24


def put(sheet, i, png):
    im = png.convert("RGBA").resize((CELL, CELL), Image.LANCZOS)
    cell = Image.new("RGB", (CELL, CELL), (0, 0, 0))
    cell.paste(im, (0, 0), im)
    sheet.paste(cell, ((i % COLS) * CELL, (i // COLS) * CELL))


def main():
    units = json.loads(Path("report/units.json").read_text())
    sheet = Image.open("report/icons.jpg").convert("RGB")
    mapping = json.loads(Path("data/icon_map.json").read_text()) if Path("data/icon_map.json").exists() else {}
    sim = {}
    path = Path("data/bbs_characters.json")
    if path.exists():
        for c in json.loads(path.read_text()).get("data", []):
            try:
                sim[(norm(c["name"]), norm(c["variation"]), c["attribute"])] = c["image"]["image"]
            except (KeyError, TypeError):
                pass
    done = []
    for i, u in enumerate(units):
        if i >= COLS * COLS:
            break
        art = Path("data/art") / f"{mapping.get(u['id'], '')}.png"
        if u["id"] in mapping and art.exists():
            put(sheet, i, Image.open(art)); done.append(u["n"] + " (map)"); continue
        if not blank(sheet, i):
            continue
        url = sim.get((norm(u["n"]), norm(u["v"]), u["a"]))
        if url:
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bbs-report personal"}), timeout=60) as r:
                    put(sheet, i, Image.open(io.BytesIO(r.read()))); done.append(u["n"] + " (simulator)")
            except Exception as e:
                print("icon", u["n"], str(e)[:80])
    sheet.save("report/icons.jpg", quality=88)
    print("icons filled:", done)


main()
