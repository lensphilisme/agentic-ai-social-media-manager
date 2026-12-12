"""Playwright screenshots for the P4 video-template UI (proof only).

Signs in as demo@local, screenshots the Templates page (video-template
section) and the Studio video-template picker. Writes into
p4-proof/video-templates/.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
OUT = Path(__file__).resolve().parents[1] / "p4-proof" / "video-templates" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(f"{BASE}/login", wait_until="networkidle")
    page.get_by_label("Email", exact=False).fill("demo@local")
    page.get_by_label("Password", exact=True).fill("Demo1234!Local")
    with page.expect_response("**/api/backend/auth/login", timeout=30000):
        page.get_by_role("button", name="Sign in").click()
    page.wait_for_timeout(2000)
    print("after login url:", page.url)

    page.goto(f"{BASE}/templates", wait_until="networkidle")
    page.wait_for_timeout(4000)
    page.screenshot(path=str(OUT / "templates-page.png"), full_page=True)
    print("templates screenshot saved")

    page.goto(f"{BASE}/studio", wait_until="networkidle")
    page.wait_for_timeout(3000)
    # Switch to the video mode.
    video_btn = page.get_by_role("button", name="Prompt / link → AI video")
    if video_btn.count():
        video_btn.first.click()
        page.wait_for_timeout(3000)
    page.screenshot(path=str(OUT / "studio-video-picker.png"), full_page=True)
    print("studio screenshot saved, url:", page.url)
    browser.close()
print("done")
