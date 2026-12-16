"""Reads the Damage Dealers ranking of Las Noches (https://www.las-noches-bbs.net), a community site that tests every unit in the same
Guild Quest context with the same gear, per Special Move level. One request a day to the JSON its own ranking page loads; saves data/lasnoches.json.
Fields per entry: name, version, attribute, released, sm, rotation (affiliation, range), SA1/SA2/SA3/SAX/SPE (damage), NAD, alternatives (other support profiles).
"""
import json, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://www.las-noches-bbs.net/db/character-damages/ranking"


def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "bbs-report personal project (1 request per day)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rows = json.loads(r.read())
    out = []
    for row in rows:
        prof = row["profile"]
        rota = prof["characterDamage"]["charRota"]
        ch = rota["character"]
        out.append({"name": ch["name"], "version": ch["version"], "label": ch["versionInfo"]["displayN"], "attribute": ch["attribute"],
                    "released": ch["releaseDate"], "role": rota["role"], "affiliation": rota["rotations"]["affiliation"], "range": rota["rotations"]["range"],
                    "sm": row["spe_level"], "SA1": row["SA1"], "SA2": row["SA2"], "SA3": row["SA3"], "SAX": row["SAX"], "SPE": row["SPE"], "NAD": row["NAD"],
                    "support": [prof.get("support"), prof.get("booster"), prof.get("ex_link")],
                    "alts": [{k: a[k] for k in ("SA1", "SA2", "SA3", "SAX", "SPE")} for a in row.get("alternatives", [])]})
    Path("data/lasnoches.json").write_text(json.dumps({"fetched_at_utc": datetime.now(timezone.utc).isoformat(), "source": URL, "rows": out}, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "rows")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # the site is a hobby project: never break the daily run over it
        print("lasnoches failed:", e)
        sys.exit(0)
