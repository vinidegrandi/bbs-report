"""Steam news for Bleach Brave Souls (app 1201240): public feed, no login. Fallback source for news."""
import datetime as dt, json, urllib.request
from pathlib import Path

URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=1201240&count=25&maxlength=2500&format=json"
OUT = Path("data/steam_news.json")


def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "bbs-report personal bot"})
    items = json.load(urllib.request.urlopen(req, timeout=30))["appnews"]["newsitems"]
    news = [{"gid": i["gid"], "title": i["title"], "url": i["url"], "feedlabel": i.get("feedlabel"),
             "date_utc": dt.datetime.fromtimestamp(i["date"], dt.timezone.utc).isoformat(), "text": i["contents"]} for i in items]
    OUT.write_text(json.dumps({"fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "items": news}, ensure_ascii=False, separators=(",", ":")))
    for n in news[:5]:
        print(n["date_utc"][:16], n["title"])


if __name__ == "__main__":
    main()
