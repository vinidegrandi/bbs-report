"""In-game notices (events, deadlines, orb rewards), from Urahara Shop's public mirror. Plain GETs, no token."""
import datetime as dt, html, json, re, time, urllib.parse, urllib.request
from pathlib import Path

BASE = "https://urahara-shop.red/DataLoad/game/news?lang=en&path="
OUT = Path("data/notices.json")


def get(path):
    req = urllib.request.Request(BASE + urllib.parse.quote(path, safe=""), headers={"User-Agent": "bbs-report personal bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def text(page):
    page = re.sub(r"(?is)<(script|style).*?</\1>", " ", page)
    page = re.sub(r"(?i)</(tr|p|li|div|h\d)>|<br\s*/?>", "\n", page)
    page = re.sub(r"(?i)</t[dh]>", " | ", page)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    page = re.sub(r"[ \t]+", " ", page)
    page = re.sub(r"\n[\s|]*\n+", "\n", page).strip()
    return page.split("\nRewards\nStrategy")[0]


def confirm_prices(notices, path=Path("data/banners.json")):
    """x1 price of each banner as its own in-game notice states it; the notice wins over the simulator."""
    if not path.exists():
        return
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    banners = json.loads(path.read_text())
    for b in banners:
        for n in notices:
            m = re.search(r"Spirit Orb cost: (\d+) for a x1 Summons", n["text"])
            if m and b.get("name") and norm(b["name"]) in norm(n["text"][:300]):
                b["price"] = {**(b.get("price") or {}), "single": {"Step 1": int(m.group(1))}, "single_note": "from the in-game notice"}
                break
    path.write_text(json.dumps(banners, ensure_ascii=False, indent=1))


def main():
    pat = r"news(?:%2F|/)view(?:%3F|\?)id(?:%3D|=)(\d+)"
    ids = re.findall(pat, get(""))
    try:  # "Older Notices": summons still running whose notice has dropped off the front page
        ids += re.findall(pat, get("news/history"))
    except Exception as e:
        print("history", e)
    ids = list(dict.fromkeys(ids))
    old = {n["id"]: n for n in json.loads(OUT.read_text())["notices"]} if OUT.exists() else {}
    notices = []
    for i in ids[:70]:
        try:
            t = text(get(f"news/view?id={i}"))
            first = old.get(i, {}).get("first_seen") or dt.date.today().isoformat()
            notices.append({"id": i, "first_seen": first, "text": t[:24000]})
        except Exception as e:
            print(i, e)
        time.sleep(1)
    if not notices:
        raise SystemExit("no notices read")
    OUT.write_text(json.dumps({"fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "notices": notices}, ensure_ascii=False, separators=(",", ":")))
    confirm_prices(notices)
    print(len(notices), "notices")


if __name__ == "__main__":
    main()
