"""One-off probe: what does BBS-Simulator's Senkaimon data hold besides the character lists (rewards?). Writes data/probe_senkaimon.json."""
import base64, json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "https://bbs-simulator.com"


def shape(x, depth=0):
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in list(x.items())[:40]} if depth < 5 else "{...}"
    if isinstance(x, list):
        return [shape(x[0], depth + 1), f"... {len(x)} items"] if x else []
    return x if not isinstance(x, str) else x[:120]


def main():
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})
        page.goto(BASE + "/", wait_until="domcontentloaded", timeout=120000)
        page.wait_for_timeout(8000)
        with page.expect_response(lambda r: r.url.endswith("/senkaimon/list") and r.request.method == "POST", timeout=90000) as info:
            page.eval_on_selector("a[href='/senkaimon']", "a => a.click()")
        listed = info.value.json()["data"]
        out["list_shape"] = shape(listed)
        first = listed["Main"][0]
        out["list_first_item"] = first
        link = "/senkaimon/details?id=" + base64.b64encode(str(first["id"]).encode()).decode()
        page.wait_for_timeout(2500)
        with page.expect_response(lambda r: r.url.endswith("/senkaimon/details") and r.request.method == "POST", timeout=90000) as info:
            page.eval_on_selector(f"a[href='{link}']", "a => a.click()")
        d = info.value.json()["data"]
        out["details_shape"] = shape(d)
        f = next((x for x in d.get("floors", []) if isinstance(x, dict)), {})
        out["floor0_without_lists"] = {k: v for k, v in f.items() if k != "list"}
        out["floor0_list_keys"] = list((f.get("list") or {}).keys())
        out["details_top_level"] = {k: v for k, v in d.items() if k != "floors"}
        page.wait_for_timeout(2500)
        page.screenshot(path="data/probe_senkaimon.png")
        browser.close()
    Path("data/probe_senkaimon.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)[:60000])


main()
