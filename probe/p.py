import json
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page(locale="en-US", viewport={"width": 1280, "height": 2000})
    page.goto("https://bbs-simulator.com/", wait_until="domcontentloaded", timeout=120000); page.wait_for_timeout(8000)
    page.eval_on_selector("a[href='/senkaimon']", "a => a.click()"); page.wait_for_timeout(15000)
    out = page.evaluate("""() => ({text: document.body.innerText.slice(0, 6000),
      links: [...document.querySelectorAll('a[href*=senkaimon]')].map(a => a.getAttribute('href')),
      buttons: [...document.querySelectorAll('button,[role=tab],li')].map(e => (e.tagName + ' ' + e.className + ' | ' + e.innerText.slice(0,40)).replace(/\\n/g,' ')).slice(0,80)})""")
    json.dump(out, open("probe/senk.json", "w"), indent=1); b.close()
