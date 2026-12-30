"""Render the standalone demo using only synthetic sample data."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
output = root / "artifacts" / "dashboard.png"
output.parent.mkdir(exist_ok=True)
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 1000}, color_scheme="dark")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto((root / "preview.html").as_uri())
    page.wait_for_function("document.querySelector('#modeBadge').textContent.trim() === 'DEMO DATA'")
    assert "PiBoundHQ" in page.title()
    assert "PiBoundHQ" in page.locator(".brand").inner_text()
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), "Horizontal overflow"
    assert not errors, errors
    page.screenshot(path=str(output))
    browser.close()
