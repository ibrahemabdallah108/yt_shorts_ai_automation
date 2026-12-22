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

def dump_buttons(page):
    print("\n--- VISIBLE BUTTONS ON PAGE ---")
    for i, btn in enumerate(page.locator("button:visible").all()):
        try:
            text = btn.inner_text().strip().replace("\n", " ")[:40]
            aria = btn.get_attribute("aria-label") or ""
            print(f"[{i}] text='{text}' | aria='{aria}'")
        except Exception:
            pass
    print("-------------------------------\n")

def generate_video(prompt: str):
    setup_session()
    with sync_playwright() as p:
        # تشغيل المتصفح في وضع غير Headless مع xvfb-run لتقليل كشف الأتمتة
        browser = p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu-sandbox",
            ],
        )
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

            # الضغط على مشروع جديد إن وجد
            new_project = page.locator("button:has-text('New project'), button:has-text('مشروع جديد')").first
            if new_project.is_visible(timeout=5000):
                new_project.click()
                page.wait_for_timeout(5000)

            # كتابة البرومبت
            prompt_box = page.locator("textarea, [contenteditable='true']").first
            prompt_box.wait_for(state="visible", timeout=20000)
            prompt_box.fill(prompt)
            page.wait_for_timeout(1500)

            # الضغط على زر الإرسال الفعلي (بدء الإنشاء)
            gen_btn = page.locator(
                "button[aria-label*='بدء الإنشاء'], button[aria-label*='Generate' i], button:has-text('arrow_forward')"
            ).first
            gen_btn.click()
            print("Generation started, monitoring status...")

            # العناصر اللي هنراقبها
            approve_btn = page.get_by_text("الموافقة دائمًا في المشروع").or_(
                page.get_by_text("موافقة", exact=True)
            ).or_(
                page.get_by_text("Always approve")
            ).or_(
                page.get_by_text("Approve", exact=True)
            ).first

            retry_btn = page.locator("button:has-text('إعادة المحاولة'), button:has-text('Retry')").first

            download_btn = page.locator(
                "button:has-text('Download'):not(.header-get-app-button):not(.add-ingredient-button):not([disabled]), "
                "button:has-text('تحميل'):not(.add-ingredient-button):not([disabled]), "
                "button[aria-label*='Download' i]:not(.add-ingredient-button):not([disabled]), "
                "button[aria-label*='تحميل' i]:not(.add-ingredient-button):not([disabled])"
            ).first

            retries = 0
            max_retries = 3
            deadline = time.time() + 480  # 8 دقائق كحد أقصى

            while time.time() < deadline:
                # 1. لو ظهر طلب تأكيد الوحدات (موافقة)
                if approve_btn.is_visible():
                    print("Approval dialog detected! Clicking approve...")
                    try:
                        approve_btn.click(force=True, timeout=5000)
                    except Exception:
                        approve_btn.evaluate("el => el.click()")
                    page.wait_for_timeout(4000)
                    continue

                # 2. لو ظهر زر التحميل
                if download_btn.is_visible():
                    print("Download button found! Downloading video...")
                    with page.expect_download() as download_info:
                        download_btn.click()
                    download_info.value.save_as(OUTPUT_VIDEO)
                    print(f"Video saved to {OUTPUT_VIDEO}")
                    return

                # 3. لو ظهر خطأ وإعادة المحاولة
                if retry_btn.is_visible():
                    if retries < max_retries:
                        retries += 1
                        print(f"Google Flow returned an error. Clicking retry ({retries}/{max_retries})...")
                        retry_btn.click()
                        page.wait_for_timeout(6000)
                    else:
                        raise RuntimeError("Google Flow kept returning 'حدث خطأ' after 3 retries.")

                page.wait_for_timeout(3000)

            raise TimeoutError("Timed out waiting for video download button.")

        except Exception as e:
            dump_buttons(page)
            page.screenshot(path="debug_screenshot.png", full_page=True)
            print("Saved debug_screenshot.png")
            raise e
        finally:
            browser.close()

if __name__ == "__main__":
    test_prompt = sys.argv[1] if len(sys.argv) > 1 else "Generate a 9:16 vertical video: 3D Pixar style cute coffee cup talking happily in a warm cafe"
    generate_video(test_prompt)
