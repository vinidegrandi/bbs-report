"""Look at what art the simulator's banner pages load (probe for the report page)."""
import base64, datetime as dt, json, re
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "https://bbs-simulator.com"
OUT = Path("data")


def urls(o, path="", found=None):
    found = [] if found is None else found
    if isinstance(o, dict):
        for k, v in o.items():
            urls(v, f"{path}.{k}", found)
    elif isinstance(o, list):
        for v in o[:3]:
            urls(v, path + "[]", found)
    elif isinstance(o, str) and re.search(r"\.(png|jpe?g|webp)", o):
        found.append([path, o])
    return found


def main():
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})

        def grab(url, part):
            with page.expect_response(lambda r: r.url.endswith(part) and r.request.method == "POST", timeout=150000) as info:
                page.goto(url, wait_until="commit", timeout=120000)
            return info.value.json()["data"]

        def imgs():
            page.wait_for_timeout(6000)
            return page.eval_on_selector_all("img", "i => i.map(x => [x.alt, x.currentSrc || x.src, x.naturalWidth, x.naturalHeight])")

        try:
            listed = grab(BASE + "/simulator", "/gacha/list")["Character Gachas"]
        except Exception:  # one plain retry
            page.wait_for_timeout(60000)
            listed = grab(BASE + "/simulator", "/gacha/list")["Character Gachas"]
        out["list_item_urls"] = urls(listed[:2])
        out["list_keys"] = list(listed[0])
        out["list_imgs"] = imgs()[:60]
        g = listed[0]
        d = grab(f"{BASE}/simulator/details?id={base64.b64encode(str(g['id']).encode()).decode()}", "/gacha/details")
        out["detail_keys"] = list(d)
        out["detail_urls"] = urls(d)[:80]
        out["detail_imgs"] = imgs()[:80]
        browser.close()
    (OUT / "art_probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
