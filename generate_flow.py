import os
import sys
import json
import time
import shutil
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

STORAGE_PATH = "storage_state.json"
OUTPUT_VIDEO = "output.mp4"
CLIPS_DIR = "clips"
PENDING_FILE = "pending_scenes.json"
QUOTA_STATE_FILE = "quota_state.json"
COOLDOWN_HOURS = 24

CHARACTER_SHEET = {
    "tariq": (
        "Tariq: anthropomorphic rusty copper Egyptian coffee-pot head, "
        "wearing an oil-stained brown workshop apron, warm expressive eyes"
    ),
    "salma": (
        "Salma: anthropomorphic cute white ceramic coffee-cup head, "
        "wearing a dark green knitted sweater and casual skirt, expressive eyes"
    ),
    "fakhima": (
        "Madame Fakhima: wealthy strict woman in her 50s, maroon velvet blazer, "
        "gold-rimmed sunglasses, short dark bob hair"
    ),
}


def is_in_cooldown() -> bool:
    if not os.path.exists(QUOTA_STATE_FILE):
        return False
    try:
        with open(QUOTA_STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        retry_after_str = data.get("retry_after", "")
        if not retry_after_str:
            return False
        retry_after = datetime.fromisoformat(retry_after_str)
        now = datetime.now(timezone.utc)
        if now < retry_after:
            remaining = retry_after - now
            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            print(f"⏳ Quota cooldown active. Retry in {hours}h {minutes}m (at {retry_after_str}). Skipping run cleanly.")
            return True
    except Exception as e:
        print(f"⚠️ Warning reading {QUOTA_STATE_FILE}: {e}")
    return False


def set_cooldown(hours: int = COOLDOWN_HOURS):
    retry_after = datetime.now(timezone.utc) + timedelta(hours=hours)
    data = {
        "quota_exhausted_at": datetime.now(timezone.utc).isoformat(),
        "retry_after": retry_after.isoformat(),
        "cooldown_hours": hours,
    }
    with open(QUOTA_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"🛑 All accounts hit quota. Cooldown set until {retry_after.isoformat()} ({hours}h).")


def clear_cooldown():
    if os.path.exists(QUOTA_STATE_FILE):
        with open(QUOTA_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"retry_after": "", "last_success_at": datetime.now(timezone.utc).isoformat()}, f, indent=2)
        print("✅ Quota cooldown cleared.")


def build_final_prompt(raw_prompt: str, scene: dict = None) -> str:
    prompt_body = raw_prompt.strip()
    search_text = prompt_body.lower()
    dialogue_ar = ""

    if scene and isinstance(scene, dict):
        dialogue_ar = (
            scene.get("dialogue_ar")
            or scene.get("narration_ar")
            or scene.get("dialogue")
            or scene.get("arabic_dialogue")
            or scene.get("text_ar")
            or ""
        ).strip()
        search_text += " " + dialogue_ar.lower()

    matched_chars = []
    if any(k in search_text for k in ("tariq", "طارق")):
        matched_chars.append(CHARACTER_SHEET["tariq"])
    if any(k in search_text for k in ("salma", "سلمى")):
        matched_chars.append(CHARACTER_SHEET["salma"])
    if any(k in search_text for k in ("fakhima", "فخيمة", "madame")):
        matched_chars.append(CHARACTER_SHEET["fakhima"])

    parts = [
        "Generate a 9:16 vertical 3D Pixar-style animated video.",
    ]
    if matched_chars:
        parts.append("Fixed character designs (keep exact appearance): " + "; ".join(matched_chars) + ".")

    parts.append(prompt_body)

    if dialogue_ar:
        parts.append(
            f'Spoken dialogue in natural Egyptian Arabic dialect ONLY (no English speech, no English voiceover): "{dialogue_ar}"'
        )
    else:
        parts.append("Language rule: if anyone speaks, speak in natural Egyptian Arabic dialect only, no English speech.")

    return " ".join(parts)


def get_accounts():
    accounts = []
    secret_names = [
        ("account_1", "FLOW_STORAGE_STATE"),
        ("account_2", "FLOW_STORAGE_STATE_2"),
        ("account_3", "FLOW_STORAGE_STATE_3"),
        ("account_4", "FLOW_STORAGE_STATE_4"),
        ("account_5", "FLOW_STORAGE_STATE_5"),
    ]
    for label, env_name in secret_names:
        val = os.environ.get(env_name, "").strip()
        if val:
            accounts.append((label, val))
    if not accounts:
        raise ValueError("Missing FLOW_STORAGE_STATE secrets")
    return accounts


def is_valid_mp4(body: bytes) -> bool:
    return len(body) > 200_000 and b"ftyp" in body[:64] and b"moov" in body


def generate_with_account(prompt: str, account_label: str, state_json: str, output_path: str):
    with open(STORAGE_PATH, "w", encoding="utf-8") as f:
        f.write(state_json)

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

    raise RuntimeError(f"ALL_ACCOUNTS_FAILED: {last_error}")


def get_next_clip_index() -> int:
    existing = []
    if os.path.isdir(CLIPS_DIR):
        for fname in os.listdir(CLIPS_DIR):
            if fname.startswith("scene_") and fname.endswith(".mp4"):
                num_part = fname[len("scene_"):-len(".mp4")]
                if num_part.isdigit():
                    existing.append(int(num_part))
    return max(existing, default=0) + 1


if __name__ == "__main__":
    if is_in_cooldown():
        sys.exit(0)

    os.makedirs(CLIPS_DIR, exist_ok=True)
    scenes_to_generate = []

    pending_scenes = []
    if os.path.exists(PENDING_FILE):
        try:
            with open(PENDING_FILE, "r", encoding="utf-8") as f:
                pending_scenes = json.load(f)
            if not isinstance(pending_scenes, list):
                pending_scenes = []
        except Exception:
            pending_scenes = []

    if pending_scenes:
        print(f"📌 Resuming {len(pending_scenes)} pending scene(s) from {PENDING_FILE}!")
        scenes_to_generate = pending_scenes
    elif os.path.exists("next_video.json"):
        with open("next_video.json", "r", encoding="utf-8") as f:
            plan = json.load(f)
        scenes_to_generate = plan.get("scenes", [])
        if scenes_to_generate:
            print(f"🎬 Starting new episode: {len(scenes_to_generate)} scene(s) from next_video.json ({plan.get('youtube_title', '')})")

    new_pending = []
    success_count = 0
    quota_hit = False

    if scenes_to_generate:
        next_idx = get_next_clip_index()
        for i, scene in enumerate(scenes_to_generate, start=1):
            raw_prompt = scene.get("video_prompt_en", "").strip()
            if not raw_prompt:
                print(f"⚠️ Scene {i} has empty video_prompt_en, skipping...")
                continue

            if quota_hit:
                new_pending.append(scene)
                continue

            prompt_to_use = build_final_prompt(raw_prompt, scene)
            clip_path = os.path.join(CLIPS_DIR, f"scene_{next_idx:02d}.mp4")
            print(f"\n▶️ Generating scene {i}/{len(scenes_to_generate)} -> {clip_path}")
            print(f"📝 Final prompt: {prompt_to_use[:220]}...")
            try:
                generate_video(prompt_to_use, clip_path)
                success_count += 1
                next_idx += 1
            except RuntimeError as e:
                print(f"⚠️ Scene {i} hit quota on all accounts: {e}")
                new_pending.append(scene)
                quota_hit = True
                set_cooldown(COOLDOWN_HOURS)
                continue

        with open(PENDING_FILE, "w", encoding="utf-8") as f:
            json.dump(new_pending, f, ensure_ascii=False, indent=2)
        print(f"\n💾 Saved {len(new_pending)} pending scene(s) to {PENDING_FILE}.")

        if success_count > 0 and not quota_hit:
            clear_cooldown()

        if len(new_pending) == 0:
            print(f"\n🎉 ALL scenes completed! Episode is ready to merge and upload.")
            for fname in sorted(os.listdir(CLIPS_DIR)):
                if fname.endswith(".mp4"):
                    shutil.copyfile(os.path.join(CLIPS_DIR, fname), OUTPUT_VIDEO)
                    break
            if "GITHUB_OUTPUT" in os.environ:
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as gh_out:
                    gh_out.write("episode_ready=true\n")
        else:
            print(f"\n⏳ Episode incomplete ({len(new_pending)} scene(s) remaining). Waiting for next quota reset before uploading.")
            if "GITHUB_OUTPUT" in os.environ:
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as gh_out:
                    gh_out.write("episode_ready=false\n")
    else:
        raw_prompt = sys.argv[1] if len(sys.argv) > 1 else "3D Pixar style cute coffee cup talking happily in a warm cafe"
        prompt_to_use = build_final_prompt(raw_prompt)
        try:
            generate_video(prompt_to_use, OUTPUT_VIDEO)
            clear_cooldown()
        except RuntimeError as e:
            print(f"⚠️ Single prompt hit quota: {e}")
            set_cooldown(COOLDOWN_HOURS)
            sys.exit(0)
