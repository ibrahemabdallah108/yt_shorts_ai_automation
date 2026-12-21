import asyncio
import json
import os
import subprocess
import edge_tts
from config import cfg

def fmt_srt_time(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    total_sec = int(seconds)
    s = total_sec % 60
    m = (total_sec // 60) % 60
    h = total_sec // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def get_audio_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())

async def synth_scene(text: str, out_mp3: str, voice: str):
    comm = edge_tts.Communicate(text=text, voice=voice, rate="+5%")
    await comm.save(out_mp3)

async def build_audio_and_srt():
    script_path = os.path.join(cfg.output_dir, "script.json")
    with open(script_path, "r", encoding="utf-8") as f:
        script = json.load(f)

    audio_dir = os.path.join(cfg.output_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    srt_lines = []
    concat_list = []
    cursor = 0.0

    for idx, sc in enumerate(script["scenes"], start=1):
        mp3_path = os.path.join(audio_dir, f"scene_{idx:02d}.mp3")
        text = sc["narration"].strip()
        await synth_scene(text, mp3_path, cfg.voice_ar_eg)
        dur = get_audio_duration(mp3_path)
        sc["actual_duration_sec"] = dur

        start_t = fmt_srt_time(cursor)
        end_t = fmt_srt_time(cursor + dur)
        srt_lines.append(f"{idx}\n{start_t} --> {end_t}\n{text}\n")
        cursor += dur
        concat_list.append(f"file '{os.path.abspath(mp3_path)}'")

    # Save updated script with actual durations
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(script, f, ensure_ascii=False, indent=2)

    # Save separate SRT file
    srt_path = os.path.join(cfg.output_dir, "subtitles.srt")
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_lines))

    # Concatenate scene audios into voiceover.mp3
    list_path = os.path.join(audio_dir, "concat.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        f.write("\n".join(concat_list))

    full_audio = os.path.join(cfg.output_dir, "voiceover.mp3")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", list_path, "-c", "copy", full_audio
    ], check=True)
    print(f"[TTS] Built voiceover ({cursor:.2f}s) and separate subtitles.srt")

if __name__ == "__main__":
    asyncio.run(build_audio_and_srt())
