"""One-off look at where Senkaimon and Limit Breaker rankings live."""
import base64, json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path("probe")


def short(o, depth=0):
    if isinstance(o, dict):
        return {k: short(v, depth + 1) for k, v in list(o.items())[:14]} if depth < 5 else "{…}"
    if isinstance(o, list):
        return [len(o)] + [short(v, depth + 1) for v in o[:2]] if depth < 5 else "[…]"
    return o[:120] if isinstance(o, str) else o


def main():
    out = {"calls": []}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})

        def seen(r):
            if r.request.resource_type in ("xhr", "fetch"):
                try:
                    out["calls"].append({"url": r.url, "method": r.request.method, "post": (r.request.post_data or "")[:200], "body": short(r.json())})
                except Exception:
                    out["calls"].append({"url": r.url, "method": r.request.method})

        page.on("response", seen)

        def visit(name, url):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(12000)
                out[name] = {"url": page.url, "text": page.inner_text("body")[:5000],
                             "links": page.eval_on_selector_all("a[href]", "a => [...new Set(a.map(x => x.getAttribute('href')))]")[:80]}
                page.screenshot(path=str(OUT / f"{name}.jpg"), type="jpeg", quality=50)
            except Exception as e:
                out[name] = {"error": str(e)[:200]}

        visit("urahara_home", "https://urahara-shop.red/")
        visit("senkaimon", "https://bbs-simulator.com/senkaimon")
        try:
            page.get_by_text("Human Tower (Mind)", exact=True).first.click(timeout=15000)
            page.wait_for_timeout(12000)
            out["tower"] = {"url": page.url, "text": page.inner_text("body")[:8000],
                            "imgs": page.eval_on_selector_all("img", "i => i.map(x => [x.alt, x.getAttribute('src')]).slice(0, 60)")}
            page.screenshot(path=str(OUT / "tower.jpg"), type="jpeg", quality=50, full_page=True)
        except Exception as e:
            out["tower"] = {"error": str(e)[:200]}
        b.close()
    (OUT / "probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
