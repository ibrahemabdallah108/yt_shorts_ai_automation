import os
import json
import subprocess

PLAN_FILE = "next_video.json"
VIDEO_FILE = "final_video.mp4"
THUMB_RAW = "thumb_raw.jpg"
THUMB_FINAL = "thumbnail.jpg"


def shape_arabic(text: str) -> str:
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def main():
    if not os.path.exists(VIDEO_FILE):
        print("ℹ️ No final_video.mp4 found for thumbnail.")
        return

    text = ""
    if os.path.exists(PLAN_FILE):
        with open(PLAN_FILE, "r", encoding="utf-8") as f:
            text = json.load(f).get("thumbnail_text_ar", "").strip()

    if not os.path.exists(THUMB_RAW):
        subprocess.run([
            "ffmpeg", "-y", "-i", VIDEO_FILE,
            "-ss", "00:00:01", "-vframes", "1", "-q:v", "2",
            THUMB_RAW
        ], check=True)

    if not text:
        os.replace(THUMB_RAW, THUMB_FINAL)
        print(f"✅ Saved {THUMB_FINAL}")
        return

    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.open(THUMB_RAW).convert("RGB")
        draw = ImageDraw.Draw(img)
        w, h = img.size

        font_paths = [
            "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        font = None
        for fp in font_paths:
            if os.path.exists(fp):
                font = ImageFont.truetype(fp, int(w * 0.11))
                break
        if font is None:
            font = ImageFont.load_default()

        display_text = shape_arabic(text)
        bbox = draw.textbbox((0, 0), display_text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x, y = (w - tw) / 2, int(h * 0.12)

        # ظل أسود قوي + نص أصفر فاقع لشد الانتباه
        draw.text((x + 4, y + 4), display_text, font=font, fill="black")
        draw.text((x, y), display_text, font=font, fill="#FFE600")
        img.save(THUMB_FINAL, quality=95)
        print(f"✅ Created viral thumbnail with text: {text}")
    except Exception as e:
        print(f"⚠️ Pillow overlay skipped ({e}), using raw frame.")
        os.replace(THUMB_RAW, THUMB_FINAL)


if __name__ == "__main__":
    main()
