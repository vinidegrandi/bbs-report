"""Save the unit artwork that the collected news already links to (plain image downloads)."""
import json, urllib.request
from pathlib import Path

OUT = Path("data/art")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    latest = json.loads(Path("data/latest.json").read_text())
    wanted = {src for item in latest.get("items", []) for alt, src in item.get("images", []) if alt == "Character Portrait"}
    failed = []
    for src in sorted(wanted):
        target = OUT / (src.rsplit("/", 1)[1].split("-")[0] + ".png")
        if target.exists():
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "bbs-report personal"}), timeout=60) as r:
                target.write_bytes(r.read())
        except Exception as e:
            failed.append(f"{src}: {str(e)[:100]}")
    print(len(wanted), "wanted,", len(failed), "failed", failed[:3])


if __name__ == "__main__":
    main()
