import json
import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from config import cfg


def upload_short():
    video_path = os.path.join(cfg.output_dir, "final_short.mp4")
    srt_path = os.path.join(cfg.output_dir, "subtitles.srt")
    script_path = os.path.join(cfg.output_dir, "script.json")

    if not cfg.youtube_refresh_token:
        print("[Upload] YOUTUBE_REFRESH_TOKEN not set; skipping upload (dry run).")
        return None

    if not os.path.exists(video_path):
        raise FileNotFoundError(f"[Upload] Missing video file: {video_path}")

    script = {}
    if os.path.exists(script_path):
        with open(script_path, "r", encoding="utf-8") as f:
            script = json.load(f)

    creds = Credentials(
        token=None,
        refresh_token=cfg.youtube_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=cfg.youtube_client_id,
        client_secret=cfg.youtube_client_secret,
    )
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": script.get("youtube_title", "قصة مشوقة #shorts")[:95],
            "description": script.get("youtube_description", "#shorts #قصص"),
            "tags": script.get("tags", ["shorts", "قصص", "دراما"]),
            "categoryId": "24",
            "defaultLanguage": "ar",
            "defaultAudioLanguage": "ar",
        },
        "status": {
            "privacyStatus": cfg.youtube_privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = req.execute()
    vid = resp["id"]
    print(f"[Upload] Uploaded successfully: https://youtube.com/shorts/{vid}")

    if os.path.exists(srt_path):
        try:
            yt.captions().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": vid,
                        "language": "ar",
                        "name": "Arabic (EG)",
                        "isDraft": False,
                    }
                },
                media_body=MediaFileUpload(srt_path, mimetype="application/octet-stream"),
            ).execute()
            print("[Upload] Uploaded separate SRT caption track.")
        except Exception as e:
            print(f"[Upload] Caption upload skipped/failed: {e}")

    return vid


if __name__ == "__main__":
    upload_short()
