import os
import sys
import time
from playwright.sync_api import sync_playwright

STORAGE_PATH = "storage_state.json"
OUTPUT_VIDEO = "output.mp4"

def setup_session():
    state = os.environ.get("FLOW_STORAGE_STATE")
    if not state:
        raise ValueError("Missing FLOW_STORAGE_STATE secret")
    with open(STORAGE_PATH, "w", encoding="utf-8") as f:
        f.write(state)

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

        print("Opening Google Flow...")
        page.goto("https://flow.google.com", wait_until="networkidle", timeout=60000)

        # تأكيد إن الجلسة شغالة ومش محوّلنا لصفحة تسجيل الدخول
        if "accounts.google.com" in page.url:
            raise RuntimeError("Session expired! Please update FLOW_STORAGE_STATE secret.")

        # TODO: لو واجهة Google Flow عندك مختلفة، هنظبط الـ selectors دي من أول test run
        # مثال: الضغط على زر مشروع جديد
        new_project = page.locator("button:has-text('New project'), button:has-text('مشروع جديد')").first
        if new_project.is_visible(timeout=5000):
            new_project.click()
            page.wait_for_load_state("networkidle")

        # كتابة البرومبت
        prompt_box = page.locator("textarea, [contenteditable='true']").first
        prompt_box.wait_for(state="visible", timeout=20000)
        prompt_box.fill(prompt)

        # الضغط على زر التوليد
        gen_btn = page.locator("button:has-text('Generate'), button:has-text('توليد'), button[type='submit']").first
        gen_btn.click()
        print("Generation started, waiting for video...")

        # انتظار ظهور زر التحميل (بحد أقصى 5 دقائق)
        download_btn = page.locator("button:has-text('Download'), a:has-text('Download'), button:has-text('تحميل')").first
        download_btn.wait_for(state="visible", timeout=300000)

        with page.expect_download() as download_info:
            download_btn.click()
        download = download_info.value
        download.save_as(OUTPUT_VIDEO)
        print(f"Video saved to {OUTPUT_VIDEO}")

        browser.close()

if __name__ == "__main__":
    test_prompt = sys.argv[1] if len(sys.argv) > 1 else "Vertical 9:16 3D Pixar style cute coffee cup talking happily in a warm cafe"
    generate_video(test_prompt)
