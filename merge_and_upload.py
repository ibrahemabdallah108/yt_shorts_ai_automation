import os
import re
import glob
import subprocess
import sys

CLIPS_DIR = "clips"
OUTPUT_VIDEO = "final_video.mp4"
CONCAT_LIST = "concat_list.txt"


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def find_scene_clips():
    patterns = [
        os.path.join(CLIPS_DIR, "*.mp4"),
        "scene_*.mp4",
    ]
    found = []
    for p in patterns:
        found.extend(glob.glob(p))
    unique = []
    seen = set()
    for f in found:
        abs_f = os.path.abspath(f)
        if os.path.basename(f) == OUTPUT_VIDEO or abs_f in seen:
            continue
        seen.add(abs_f)
        unique.append(f)
    return sorted(unique, key=natural_sort_key)


def normalize_clip(input_path, output_path):
    """توحيد المقاس والترميز لكل مشهد إلى 1080x1920 @ 30fps."""
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        output_path,
    ]
    subprocess.run(cmd, check=True)


def merge_clips(clips):
    if not clips:
        raise SystemExit("❌ No scene MP4 clips found in 'clips/' or as 'scene_*.mp4'.")

    print(f"🎬 Found {len(clips)} clips to merge:")
    os.makedirs("norm_clips", exist_ok=True)
    norm_paths = []

    for idx, clip in enumerate(clips, start=1):
        print(f"   [{idx}] {clip}")
        norm_p = os.path.join("norm_clips", f"norm_{idx:02d}.mp4")
        normalize_clip(clip, norm_p)
        norm_paths.append(os.path.abspath(norm_p))

    with open(CONCAT_LIST, "w", encoding="utf-8") as f:
        for p in norm_paths:
            f.write(f"file '{p}'\n")

    print(f"🔗 Merging into {OUTPUT_VIDEO} ...")
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", CONCAT_LIST,
        "-c", "copy",
        OUTPUT_VIDEO,
    ]
    subprocess.run(cmd, check=True)
    print(f"✅ Merged video ready: {OUTPUT_VIDEO}")


def build_thumbnail():
    if os.path.exists("make_thumbnail.py"):
        print("🖼️ Building thumbnail via make_thumbnail.py ...")
        subprocess.run([sys.executable, "make_thumbnail.py"], check=False)


def run_upload():
    print("🚀 Calling upload_youtube.py ...")
    res = subprocess.run([sys.executable, "upload_youtube.py", OUTPUT_VIDEO])
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def main():
    clips = find_scene_clips()
    merge_clips(clips)
    build_thumbnail()
    run_upload()


if __name__ == "__main__":
    main()
