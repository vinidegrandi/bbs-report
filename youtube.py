"""Aaroniero's recent videos from the public channel feed: titles, dates, descriptions.
YouTube refuses captions to cloud servers (tested 2026-12-14), so what he says is not collected."""
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UCWwVuG8d5p8HY2itfSFLzWw"
OUT = Path(__file__).parent / "data/youtube.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
OTHER = ("mirrors high", "soul resonance", "rebirth of souls")


def main():
    xml = urllib.request.urlopen(FEED, timeout=30).read()
    videos = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        v = {"id": e.findtext("yt:videoId", namespaces=NS), "title": e.findtext("a:title", namespaces=NS),
             "published": e.findtext("a:published", namespaces=NS)[:10], "published_utc": e.findtext("a:published", namespaces=NS),
             "description": (e.findtext("m:group/m:description", "", NS) or "")[:1500]}
        head = (v["title"] + " " + v["description"][:200]).lower()
        v["game"] = "other" if any(o in head for o in OTHER) else "brave souls" if ("brave souls" in head or "bbs" in head) else "unsure"
        videos.append(v)
        print(v["published"], v["game"], "|", v["title"])
    OUT.write_text(json.dumps({"videos": videos}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
