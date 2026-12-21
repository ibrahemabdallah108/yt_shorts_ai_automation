import json
import os
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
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
        print(f"[Upload] Missing video file: {video_path}. Skipping upload.")
        return None

    script = {}
    if os.path.exists(script_path):
        with open(script_path, "r", encoding="utf-8") as f:
            script = json.load(f)

    # محاولة إنشاء وتجديد بيانات الدخول قبل الرفع لطباعة سبب واضح عند الفشل
    try:
        creds = Credentials(
            token=None,
            refresh_token=cfg.youtube_refresh_token.strip(),
            token_uri="https://oauth2.googleapis.com/token",
            client_id=cfg.youtube_client_id.strip(),
            client_secret=cfg.youtube_client_secret.strip(),
        )
        creds.refresh(Request())
    except RefreshError as e:
        print("\n" + "=" * 60)
        print("[Upload] ❌ فشل تجديد التوكن (OAuth Refresh Error)!")
        print(f"[Upload] السبب: {e}")
        print(
            "[Upload] تأكد من تطابق YOUTUBE_CLIENT_ID و YOUTUBE_CLIENT_SECRET "
            "و YOUTUBE_REFRESH_TOKEN في GitHub Secrets بدون مسافات، وأنهم لنفس الحساب/القناة."
        )
        print("[Upload] تم تخطي الرفع مؤقتاً حتى تكتمل خطوة حفظ الفيديو في Artifacts.")
        print("=" * 60 + "\n")
        return None
    except Exception as e:
        print(f"[Upload] ❌ خطأ غير متوقع أثناء المصادقة: {e}")
        print("[Upload] تم تخطي الرفع مؤقتاً لحفظ الملفات في Artifacts.")
        return None

    try:
        yt = build("youtube", "v3", credentials=creds)

        body = {
            "snippet": {
                "title": script.get("youtube_title", "قصة مشوقة #shorts")[:95],
                "description": script.get("youtube_description", "#shorts #قصص #دماغ_تانية"),
                "tags": script.get("tags", ["shorts", "قصص", "دراما", "دماغ_تانية"]),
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
        print(f"[Upload] ✅ Uploaded successfully: https://youtube.com/shorts/{vid}")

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
                print("[Upload] ✅ Uploaded separate SRT caption track.")
            except Exception as e:
                print(f"[Upload] Caption upload skipped/failed: {e}")

        return vid

    except HttpError as e:
        print(f"[Upload] ❌ خطأ من YouTube API أثناء الرفع: {e}")
        print("[Upload] تم تخطي الرفع مؤقتاً لحفظ الملفات في Artifacts.")
        return None
    except Exception as e:
        print(f"[Upload] ❌ فشل رفع الفيديو: {e}")
        print("[Upload] تم تخطي الرفع مؤقتاً لحفظ الملفات في Artifacts.")
        return None


if __name__ == "__main__":
    upload_short()
