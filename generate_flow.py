import os
import sys
from playwright.sync_api import sync_playwright

STORAGE_PATH = "storage_state.json"
OUTPUT_VIDEO = "output.mp4"

def setup_session():
    state = os.environ.get("FLOW_STORAGE_STATE")
    if not state:
        raise ValueError("Missing FLOW_STORAGE_STATE secret")
    with open(STORAGE_PATH, "w", encoding="utf-8") as f:
        f.write(state)

def dump_buttons(page):
    print("\n--- VISIBLE BUTTONS ON PAGE ---")
    buttons = page.locator("button:visible").all()
    for i, btn in enumerate(buttons):
        try:
            text = btn.inner_text().strip().replace("\n", " ")[:40]
            aria = btn.get_attribute("aria-label") or ""
            cls = btn.get_attribute("class") or ""
            print(f"[{i}] text='{text}' | aria='{aria}' | class='{cls[:60]}'")
        except Exception:
            pass
    print("-------------------------------\n")

def generate_video(prompt: str):
    setup_session()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            storage_state=STORAGE_PATH,
            viewport={"width": 1280, "height": 800},
            accept_downloads=True,
        )
        page = context.new_page()

        try:
            print("Opening Google Flow...")
            page.goto("https://flow.google.com", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            print("Current URL:", page.url)

            if "accounts.google.com" in page.url:
                raise RuntimeError("Session expired! Please update FLOW_STORAGE_STATE secret.")

            # الضغط على مشروع جديد
            new_project = page.locator("button:has-text('New project'), button:has-text('مشروع جديد')").first
            if new_project.is_visible(timeout=5000):
                new_project.click()
                page.wait_for_timeout(5000)

            # كتابة البرومبت
            prompt_box = page.locator("textarea, [contenteditable='true']").first
            prompt_box.wait_for(state="visible", timeout=20000)
            prompt_box.fill(prompt)

            # الضغط على زر التوليد
            gen_btn = page.locator("button:has-text('Generate'), button:has-text('توليد'), button[type='submit']").first
            gen_btn.click()
            print("Generation started, waiting for video...")

            # البحث عن زر تحميل الفيديو الفعلي
            download_btn = page.locator(
                "button:has-text('Download'):not(.header-get-app-button):not(.add-ingredient-button):not([disabled]), "
                "button:has-text('تحميل'):not(.add-ingredient-button):not([disabled]), "
                "button[aria-label*='Download' i]:not(.add-ingredient-button):not([disabled]), "
                "button[aria-label*='تحميل' i]:not(.add-ingredient-button):not([disabled])"
            ).first

            download_btn.wait_for(state="visible", timeout=180000)

            with page.expect_download() as download_info:
                download_btn.click()
            download = download_info.value
            download.save_as(OUTPUT_VIDEO)
            print(f"Video saved to {OUTPUT_VIDEO}")

        except Exception as e:
            dump_buttons(page)
            page.screenshot(path="debug_screenshot.png", full_page=True)
            print("Saved debug_screenshot.png")
            raise e
        finally:
            browser.close()

if __name__ == "__main__":
    test_prompt = sys.argv[1] if len(sys.argv) > 1 else "Vertical 9:16 3D Pixar style cute coffee cup talking happily in a warm cafe"
    generate_video(test_prompt)
