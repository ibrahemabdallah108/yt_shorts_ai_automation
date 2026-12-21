import json
import os
import subprocess
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from google import genai
from config import cfg

W, H = 1080, 1920

def make_fallback_card(path: str, badge_text: str, scene_id: int, bg_hex: str):
    img = Image.new("RGB", (W, H), bg_hex if bg_hex.startswith("#") else "#1a1a2e")
    draw = ImageDraw.Draw(img)
    # Draw subtle vertical gradient bands
    for y in range(0, H, 12):
        shade = int(20 + (y / H) * 45)
        draw.rectangle([0, y, W, y + 12], fill=(shade, shade + 10, shade + 35))
    if badge_text:
        draw.rounded_rectangle([260, 260, 820, 400], radius=30, fill=(255, 193, 7))
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
        except Exception:
            font = ImageFont.load_default()
        draw.text((540, 330), badge_text, fill=(15, 15, 25), anchor="mm", font=font)
    img.save(path, "PNG")

def generate_scene_image(client, visual_prompt: str, out_path: str, badge_text: str, scene_id: int, bg_hex: str):
    # Try Gemini / Imagen if available, otherwise fallback cleanly so daily pipeline never stops
    if client is not None:
        try:
            res = client.models.generate_images(
                model="imagen-3.0-generate-002",
                prompt=visual_prompt,
                config={"number_of_images": 1, "aspect_ratio": "9:16"},
            )
            img_bytes = res.generated_images[0].image.image_bytes
            img = Image.open(BytesIO(img_bytes)).convert("RGB").resize((W, H))
            if badge_text:
                draw = ImageDraw.Draw(img)
                draw.rounded_rectangle([260, 140, 820, 250], radius=24, fill=(255, 193, 7))
                try:
                    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 56)
                except Exception:
                    font = ImageFont.load_default()
                draw.text((540, 195), badge_text, fill=(15, 15, 25), anchor="mm", font=font)
            img.save(out_path, "PNG")
            return
        except Exception as e:
            print(f"[Visuals] Scene {scene_id} image API fallback ({e})")
    make_fallback_card(out_path, badge_text, scene_id, bg_hex)

def render_video():
    script_path = os.path.join(cfg.output_dir, "script.json")
    with open(script_path, "r", encoding="utf-8") as f:
        script = json.load(f)

    img_dir = os.path.join(cfg.output_dir, "images")
    clip_dir = os.path.join(cfg.output_dir, "clips")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(clip_dir, exist_ok=True)

    client = genai.Client(api_key=cfg.gemini_api_key) if cfg.gemini_api_key else None
    clip_list = []

    for sc in script["scenes"]:
        sid = sc["scene_id"]
        dur = float(sc.get("actual_duration_sec", sc.get("duration_sec", 6)))
        img_path = os.path.join(img_dir, f"scene_{sid:02d}.png")
        clip_path = os.path.join(clip_dir, f"scene_{sid:02d}.mp4")

        generate_scene_image(
            client,
            sc.get("visual_prompt", "3D colorful dramatic cartoon scene"),
            img_path,
            sc.get("badge_text", ""),
            sid,
            sc.get("bg_color", "#1a1a2e"),
        )

        # Smooth Ken Burns zoom-in effect for dynamic motion
        frames = max(1, int(dur * 30))
        vf = (
            f"zoompan=z='min(zoom+0.0012,1.15)':x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=30,format=yuv420p"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", img_path,
            "-vf", vf, "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            clip_path
        ], check=True)
        clip_list.append(f"file '{os.path.abspath(clip_path)}'")

    list_path = os.path.join(clip_dir, "concat.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        f.write("\n".join(clip_list))

    merged_video = os.path.join(cfg.output_dir, "merged_no_audio.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", list_path, "-c", "copy", merged_video
    ], check=True)

    final_video = os.path.join(cfg.output_dir, "final_short.mp4")
    voice_path = os.path.join(cfg.output_dir, "voiceover.mp3")
    subprocess.run([
        "ffmpeg", "-y", "-i", merged_video, "-i", voice_path,
        "-c:v", "copy", "-c:a", "aac", "-shortest", final_video
    ], check=True)
    print(f"[Render] Final vertical Short ready: {final_video}")

if __name__ == "__main__":
    render_video()
