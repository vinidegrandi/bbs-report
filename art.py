"""Save the unit artwork that the collected news already links to (plain image downloads)."""
import html, io, json, re, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image
from notices import get

OUT = Path("data/art")


INDEX = OUT / "index.json"  # notice id -> notice title, kept after the notice leaves the news list


def title(head):
    m = re.search(r"^\s*(?:Summons|Events)\s*[\n|]\s*(.+?)\s*(?:\n|\||$)", head, re.M)
    return m.group(1) if m else None


def banners():
    """First wide picture of each summon and event notice (the banner header)."""
    seen = []
    index = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    for n in json.loads(Path("data/notices.json").read_text())["notices"]:
        head = n["text"][:200]
        if "Summons" not in head and "Events" not in head:
            continue
        target = OUT / f"banner_{n['id']}.jpg"
        t = title(head)
        if t:
            index[n["id"]] = t
        if target.exists():
            continue
        page = get(f"news/view?id={n['id']}")
        srcs = [html.unescape(s) for s in re.findall(r"<img[^>]+src=[\"']([^\"']+)", page)]
        seen.append((n["id"], srcs[:4]))
        for src in srcs[:6]:
            url = urllib.parse.urljoin("https://urahara-shop.red/", src)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bbs-report personal"}), timeout=60) as r:
                    img = Image.open(io.BytesIO(r.read())).convert("RGB")
            except Exception as e:
                print(n["id"], url[:120], str(e)[:80])
                continue
            if img.width >= 500 and img.width > 1.4 * img.height:
                img.thumbnail((900, 600))
                img.save(target, quality=82)
                break
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=0, sort_keys=True))
    for i, s in seen:
        print(i, s)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    banners()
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
