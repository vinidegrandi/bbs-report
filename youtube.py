"""Aaroniero's recent videos: public channel feed, plus captions when YouTube serves them.
No proxies, cookies or other ways around a refusal: if captions are blocked, keep title and description."""
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UCWwVuG8d5p8HY2itfSFLzWw"
OUT = Path(__file__).parent / "data/youtube.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
OTHER = ("mirrors high", "soul resonance", "rebirth of souls")


def captions(video):
    from youtube_transcript_api import YouTubeTranscriptApi
    parts = YouTubeTranscriptApi().fetch(video, languages=["en", "en-US", "en-GB", "pt"])
    return " ".join(p.text for p in parts)


def main():
    old = {v["id"]: v for v in json.loads(OUT.read_text(encoding="utf-8"))["videos"]} if OUT.exists() else {}
    xml = urllib.request.urlopen(FEED, timeout=30).read()
    videos, blocked = [], None
    for e in ET.fromstring(xml).findall("a:entry", NS):
        v = {"id": e.findtext("yt:videoId", namespaces=NS), "title": e.findtext("a:title", namespaces=NS),
             "published": e.findtext("a:published", namespaces=NS)[:10],
             "description": (e.findtext("m:group/m:description", "", NS) or "")[:1500]}
        head = (v["title"] + " " + v["description"][:200]).lower()
        v["game"] = "other" if any(o in head for o in OTHER) else "brave souls" if ("brave souls" in head or "bbs" in head) else "unsure"
        v["transcript"] = old.get(v["id"], {}).get("transcript")
        if not v["transcript"] and v["game"] != "other" and not blocked:
            try:
                v["transcript"] = captions(v["id"])[:20000]
            except Exception as err:
                name = type(err).__name__
                if "Blocked" in name:
                    blocked = name  # stop asking
                print("captions", v["id"], name)
        videos.append(v)
        print(v["published"], v["game"], "transcript" if v["transcript"] else "no transcript", "|", v["title"])
    OUT.write_text(json.dumps({"captions_blocked": blocked, "videos": videos}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
