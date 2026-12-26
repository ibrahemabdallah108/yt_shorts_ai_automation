import os
import sys
import json
import time
import shutil
from playwright.sync_api import sync_playwright

STORAGE_PATH = "storage_state.json"
OUTPUT_VIDEO = "output.mp4"
CLIPS_DIR = "clips"


def get_accounts():
    accounts = []
    primary = os.environ.get("FLOW_STORAGE_STATE", "").strip()
    backup = os.environ.get("FLOW_STORAGE_STATE_2", "").strip()
    if primary:
        accounts.append(("primary", primary))
    if backup:
        accounts.append(("backup", backup))
    if not accounts:
        raise ValueError("Missing FLOW_STORAGE_STATE and FLOW_STORAGE_STATE_2 secrets")
    return accounts


def is_valid_mp4(body: bytes) -> bool:
    return len(body) > 200_000 and b"ftyp" in body[:64] and b"moov" in body


def generate_with_account(prompt: str, account_label: str, state_json: str, output_path: str):
    with open(STORAGE_PATH, "w", encoding="utf-8") as f:
        f.write(state_json)

    # إجبار Google Flow على توليد فيديو وليس صور
    if "generate a" not in prompt.lower() or "video" not in prompt.lower():
        prompt = f"Generate a 9:16 vertical video: {prompt}"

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

        def handle_response(response):
            if captured_video["saved"]:
                return
            ct = response.headers.get("content-type", "")
            if "video/mp4" in ct or response.url.endswith(".mp4"):
                try:
                    body = response.body()
                    # التحقق إن الملف فيديو MP4 كامل وصالح لـ FFmpeg وليس مقطعًا ناقصًا
                    if is_valid_mp4(body):
                        with open(output_path, "wb") as f:
                            f.write(body)
                        captured_video["saved"] = True
                        print(f"[{account_label}] Valid MP4 intercepted & saved to {output_path} ({len(body)} bytes)")
                except Exception as e:
                    print(f"[{account_label}] Intercept warning:", e)

        page.on("response", handle_response)

        try:
            print(f"[{account_label}] Opening Google Flow...")
            page.goto("https://flow.google.com", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)

            if "accounts.google.com" in page.url:
                raise RuntimeError(f"[{account_label}] Session expired! Please update its secret.")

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
            print(f"[{account_label}] Generation started, monitoring status...")

            approve_btn = page.get_by_text("الموافقة دائمًا في المشروع").or_(
                page.get_by_text("موافقة", exact=True)
            ).or_(
                page.get_by_text("Always approve")
            ).or_(
                page.get_by_text("Approve", exact=True)
            ).first

            retry_btn = page.get_by_text("إعادة المحاولة").or_(
                page.get_by_text("Retry", exact=True)
            ).first

            videos_tab = page.locator("button[aria-label='الفيديوهات'], button:has-text('videocam')").first
            approved = False
            retry_count = 0
            deadline = time.time() + 480

            while time.time() < deadline:
                if captured_video["saved"]:
                    print(f"[{account_label}] Done! Video already captured.")
                    return

                # 0. حد أقصى 3 محاولات فقط لزر "إعادة المحاولة"
                if retry_btn.is_visible():
                    retry_count += 1
                    if retry_count > 3:
                        raise RuntimeError(f"[{account_label}] Retry failed 3 times, switching account...")
                    print(f"[{account_label}] Temporary error detected! Clicking Retry ({retry_count}/3)...")
                    try:
                        retry_btn.click(force=True, timeout=5000)
                        page.wait_for_timeout(6000)
                    except Exception:
                        pass
                    continue

                # 1. الضغط على موافقة مرة واحدة فقط
                if not approved and approve_btn.is_visible():
                    print(f"[{account_label}] Approval dialog detected! Clicking approve ONCE...")
                    try:
                        approve_btn.click(force=True, timeout=5000)
                    except Exception:
                        approve_btn.evaluate("el => el.click()")
                    approved = True
                    page.wait_for_timeout(10000)
                    if videos_tab.is_visible():
                        videos_tab.click()
                    continue

                # 2. بعد الموافقة: نقفل القائمة الجانبية ونضغط على بطاقة الفيديو الكبيرة
                if approved:
                    try:
                        close_btn = page.locator(
                            "button[aria-label*='إغلاق' i], button[aria-label*='Close' i], button:has-text('close')"
                        ).first
                        if close_btn.is_visible():
                            close_btn.click(force=True, timeout=2000)
                        else:
                            page.keyboard.press("Escape")
                    except Exception:
                        pass

                    clicked_card = page.evaluate("""() => {
                        const imgs = Array.from(document.querySelectorAll('img'));
                        const cards = imgs.filter(img => {
                            const r = img.getBoundingClientRect();
                            return r.width > 90 && r.height > 120;
                        });
                        if (cards.length > 0) {
                            cards[0].click();
                            return true;
                        }
                        return false;
                    }""")
                    if clicked_card:
                        print(f"[{account_label}] Clicked generated video card!")
                        page.wait_for_timeout(4000)

                    if captured_video["saved"]:
                        print(f"[{account_label}] Done! Video captured right after opening card.")
                        return

                    if page.locator("video").count() > 0:
                        src = page.locator("video").first.get_attribute("src")
                        if src and src.startswith("http"):
                            resp = page.request.get(src)
                            if resp.ok and is_valid_mp4(resp.body()):
                                with open(output_path, "wb") as f:
                                    f.write(resp.body())
                                captured_video["saved"] = True
                                print(f"[{account_label}] Valid MP4 saved from <video> src to {output_path}")
                                return

                    dl = page.locator(
                        "button[aria-label*='تحميل' i], button[aria-label*='Download' i], "
                        "button:has-text('تحميل'), button:has-text('Download')"
                    ).first
                    if dl.is_visible() and not captured_video["saved"]:
                        print(f"[{account_label}] Download button found! Opening quality menu...")
                        try:
                            dl.click(force=True, timeout=5000)
                            page.wait_for_timeout(1500)
                            q720 = page.get_by_text("720p").first
                            if q720.is_visible():
                                with page.expect_download(timeout=30000) as download_info:
                                    q720.click(force=True)
                                download_info.value.save_as(output_path)
                                captured_video["saved"] = True
                                print(f"[{account_label}] Video downloaded (720p) to {output_path}")
                                return
                        except Exception as dl_err:
                            print(f"[{account_label}] Download menu warning: {dl_err}")
                            if captured_video["saved"]:
                                return

                page.wait_for_timeout(5000)

            raise TimeoutError(f"[{account_label}] Video was generated but could not be downloaded.")

        except Exception as e:
            if captured_video["saved"]:
                print(f"[{account_label}] Ignoring error because video was already saved: {e}")
                return
            page.screenshot(path="debug_screenshot.png", full_page=True)
            raise e
        finally:
            browser.close()


def generate_video(prompt: str, output_path: str = OUTPUT_VIDEO):
    accounts = get_accounts()
    last_error = None

    for label, state_json in accounts:
        try:
            print(f"🔄 Trying Google Flow with '{label}' account -> {output_path} ...")
            generate_with_account(prompt, label, state_json, output_path)
            print(f"✅ Success using '{label}' account! Saved to {output_path}")
            return
        except Exception as e:
            print(f"⚠️ '{label}' account failed: {e}")
            last_error = e
            continue

    raise SystemExit(f"❌ All Google Flow accounts failed for {output_path}. Last error: {last_error}")


if __name__ == "__main__":
    os.makedirs(CLIPS_DIR, exist_ok=True)
    scenes = []

    if os.path.exists("next_video.json"):
        with open("next_video.json", "r", encoding="utf-8") as f:
            plan = json.load(f)
        scenes = plan.get("scenes", [])
        if scenes:
            print(f"🎬 Loaded {len(scenes)} scenes from next_video.json: {plan.get('youtube_title', '')}")

    if scenes:
        for i, scene in enumerate(scenes, start=1):
            prompt_to_use = scene.get("video_prompt_en", "").strip()
            if not prompt_to_use:
                print(f"⚠️ Scene {i} has empty video_prompt_en, skipping...")
                continue
            clip_path = os.path.join(CLIPS_DIR, f"scene_{i}.mp4")
            print(f"\n▶️ Generating scene {i}/{len(scenes)} -> {clip_path}")
            generate_video(prompt_to_use, clip_path)

        # نسخ أول مشهد لـ output.mp4 لضمان التوافق مع أي خطوة أخرى
        first_clip = os.path.join(CLIPS_DIR, "scene_1.mp4")
        if os.path.exists(first_clip):
            shutil.copyfile(first_clip, OUTPUT_VIDEO)
        print(f"\n🎉 All {len(scenes)} scenes generated inside '{CLIPS_DIR}/'!")
    else:
        prompt_to_use = sys.argv[1] if len(sys.argv) > 1 else "Generate a 9:16 vertical video: 3D Pixar style cute coffee cup talking happily in a warm cafe"
        generate_video(prompt_to_use, OUTPUT_VIDEO)
