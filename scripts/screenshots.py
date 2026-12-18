from pathlib import Path

from playwright.sync_api import sync_playwright

folder = Path("output/playwright")
folder.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 990})
    page.goto("http://127.0.0.1:18501")
    try:
        page.locator(".js-plotly-plot").wait_for(timeout=20000)
        page.get_by_text("matching events", exact=False).first.wait_for()
        page.wait_for_timeout(1200)
        page.screenshot(path=folder / "overview.png", full_page=True)
        page.get_by_text("Investigation", exact=True).first.click()
        page.get_by_text("Save review", exact=True).wait_for()
        page.wait_for_timeout(600)
        page.screenshot(path=folder / "investigation.png", full_page=True)
    finally:
        print(page.locator("body").inner_text()[:1200])
        browser.close()
