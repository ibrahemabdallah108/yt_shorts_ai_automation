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
    captured_video = {"saved": False}

    with sync_playwright() as p:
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

        # صائد الشبكة: أي استجابة فيديو MP4 يرجعها السيرفر تتحفظ فورًا
        def handle_response(response):
            if captured_video["saved"]:
                return
            ct = response.headers.get("content-type", "")
            if "video/mp4" in ct or response.url.endswith(".mp4"):
                try:
                    body = response.body()
                    if len(body) > 50_000:  # نتأكد إنه فيديو حقيقي مش ملف صغير
                        with open(OUTPUT_VIDEO, "wb") as f:
                            f.write(body)
                        captured_video["saved"] = True
                        print(f"Video intercepted & saved to {OUTPUT_VIDEO} ({len(body)} bytes)")
                except Exception as e:
                    print("Intercept warning:", e)

        page.on("response", handle_response)

        try:
            print("Opening Google Flow...")
            page.goto("https://flow.google.com", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)

            if "accounts.google.com" in page.url:
                raise RuntimeError("Session expired! Please update FLOW_STORAGE_STATE secret.")

            new_project = page.locator("button:has-text('New project'), button:has-text('مشروع جديد')").first
            if new_project.is_visible(timeout=5000):
                new_project.click()
                page.wait_for_timeout(5000)

            prompt_box = page.locator("textarea, [contenteditable='true']").first
            prompt_box.wait_for(state="visible", timeout=20000)
            prompt_box.fill(prompt)
            page.wait_for_timeout(1500)

            gen_btn = page.locator(
                "button[aria-label*='بدء الإنشاء'], button[aria-label*='Generate' i], button:has-text('arrow_forward')"
            ).first
            gen_btn.click()
            print("Generation started, monitoring status...")

            approve_btn = page.get_by_text("الموافقة دائمًا في المشروع").or_(
                page.get_by_text("موافقة", exact=True)
            ).or_(
                page.get_by_text("Always approve")
            ).or_(
                page.get_by_text("Approve", exact=True)
            ).first

            videos_tab = page.locator("button[aria-label='الفيديوهات'], button:has-text('videocam')").first
            approved = False
            deadline = time.time() + 480

            while time.time() < deadline:
                if captured_video["saved"]:
                    return

                # 1. الضغط على موافقة مرة واحدة فقط
                if not approved and approve_btn.is_visible():
                    print("Approval dialog detected! Clicking approve ONCE...")
                    try:
                        approve_btn.click(force=True, timeout=5000)
                    except Exception:
                        approve_btn.evaluate("el => el.click()")
                    approved = True
                    page.wait_for_timeout(10000)
                    if videos_tab.is_visible():
                        videos_tab.click()
                    continue

                # 2. بعد الموافقة: نحاول الضغط على بطاقة الفيديو المصغّرة عشان يفتح المشغّل ويتحمل
                if approved:
                    play_card = page.locator("img").first
                    if play_card.is_visible():
                        try:
                            play_card.click(force=True)
                            page.wait_for_timeout(4000)
                        except Exception:
                            pass

                    # لو ظهر زر تحميل جوه المشغّل
                    dl = page.locator(
                        "button[aria-label*='تحميل' i], button[aria-label*='Download' i], "
                        "button:has-text('تحميل'), button:has-text('Download')"
                    ).first
                    if dl.is_visible():
                        print("Download button found inside preview! Downloading...")
                        with page.expect_download() as download_info:
                            dl.click()
                        download_info.value.save_as(OUTPUT_VIDEO)
                        print(f"Video saved to {OUTPUT_VIDEO}")
                        return

                    # لو ظهر عنصر <video>
                    if page.locator("video").count() > 0:
                        src = page.locator("video").first.get_attribute("src")
                        if src and src.startswith("http"):
                            resp = page.request.get(src)
                            if resp.ok and len(resp.body()) > 50_000:
                                with open(OUTPUT_VIDEO, "wb") as f:
                                    f.write(resp.body())
                                print(f"Video saved from <video> src to {OUTPUT_VIDEO}")
                                return

                page.wait_for_timeout(5000)

            raise TimeoutError("Video was generated but could not be downloaded.")

        except Exception as e:
            page.screenshot(path="debug_screenshot.png", full_page=True)
            raise e
        finally:
            browser.close()

if __name__ == "__main__":
    test_prompt = sys.argv[1] if len(sys.argv) > 1 else "Generate a 9:16 vertical video: 3D Pixar style cute coffee cup talking happily in a warm cafe"
    generate_video(test_prompt)
