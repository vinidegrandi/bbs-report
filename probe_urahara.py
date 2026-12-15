"""One-off: list what Urahara Shop's front end offers (routes, account/import features). Prints only."""
import re, urllib.parse, urllib.request
H = {"User-Agent": "bbs-report personal bot"}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40).read().decode("utf-8", "replace")
base = "https://urahara-shop.red/"
html = get(base)
print(html[:600])
srcs = re.findall(r'(?:src|href)="([^"]+\.(?:js|mjs)[^"]*)"', html)
print("scripts:", srcs)
seen = set()
for s in srcs:
    u = urllib.parse.urljoin(base, s)
    try: js = get(u)
    except Exception as e: print(u, e); continue
    print("==", u, len(js))
    for m in sorted(set(re.findall(r'["\'`](/?(?:[a-zA-Z0-9_-]+/){0,3}[a-zA-Z0-9_-]*(?:account|user|login|import|sync|token|mypage|profile|roster|box|collection|inventory|upload|link)[a-zA-Z0-9_/-]*)["\'`]', js, re.I)))[:80]:
        print("  ", m)
    for m in sorted(set(re.findall(r'DataLoad/[A-Za-z0-9_/.-]+', js)))[:80]:
        print("  API", m)
