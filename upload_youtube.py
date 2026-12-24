import os
import sys
import json
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

YOUTUBE_CLIENT_ID = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
YOUTUBE_CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

PLAN_FILE = "next_video.json"
DEFAULT_VIDEO_FILE = sys.argv[1] if len(sys.argv) > 1 else "final_video.mp4"
THUMBNAIL_FILES = ["thumbnail.jpg", "thumbnail.png"]


def get_youtube_service():
    if not (YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN):
        raise SystemExit("❌ Missing YouTube OAuth secrets.")

    creds = Credentials(
        token=None,
        refresh_token=YOUTUBE_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YOUTUBE_CLIENT_ID,
        client_secret=YOUTUBE_CLIENT_SECRET,
        scopes=[
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube",
        ],
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def load_video_metadata():
    if not os.path.exists(PLAN_FILE):
        raise SystemExit(f"❌ Plan file not found: {PLAN_FILE}")

    with open(PLAN_FILE, "r", encoding="utf-8") as f:
        plan = json.load(f)

    ep = plan.get("episode_number")
    series = plan.get("series_title", "").strip()
    raw_title = plan.get("youtube_title", "قصة جديدة").strip()

    # إضافة رقم الحلقة لو مش موجود في العنوان
    if ep and f"الحلقة {ep}" not in raw_title and f"الجزء {ep}" not in raw_title:
        title = f"الحلقة {ep} | {raw_title}"
    else:
        title = raw_title

    if "#shorts" not in title.lower():
        title = f"{title} #shorts"
    title = title[:100]  # حد يوتيوب الأقصى للعنوان

    # هاشتاجات قوية للظهور (ثابتة + متغيرة من القصة)
    base_hashtags = ["#shorts", "#دماغ_تانية", "#قصص_مصرية", "#انيميشن", "#اختبار_الوفاء"]
    ai_hashtags = plan.get("hashtags", [])
    merged_hashtags = []
    for h in base_hashtags + ai_hashtags:
        h = h.strip()
        if h and h not in merged_hashtags:
            merged_hashtags.append(h)
    hashtags = " ".join(merged_hashtags[:8])

    desc = plan.get("youtube_description", "").strip()
    header_line = f"📌 {series} - الحلقة {ep}" if series and ep else ""
    full_description = f"{header_line}\n{desc}\n\n{hashtags}".strip()

    tags = plan.get("tags", ["قصص مصرية", "انيميشن", "shorts"])
    clean_tags = [t.strip()[:30] for t in tags if t and t.strip()][:15]

    return {
        "title": title,
        "description": full_description,
        "tags": clean_tags,
    }


def upload_video(youtube, video_path, meta, privacy_status="public"):
    if not os.path.exists(video_path):
        raise SystemExit(f"❌ Video file not found: {video_path}")

    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": "24",  # Entertainment
            "defaultLanguage": "ar",
            "defaultAudioLanguage": "ar",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True, chunksize=1024 * 1024 * 5)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"📤 Uploading '{video_path}' as: {meta['title']}")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"   Progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    print(f"✅ Uploaded successfully! Video ID: {video_id}")
    print(f"🔗 URL: https://youtube.com/shorts/{video_id}")
    return video_id


def upload_thumbnail_if_exists(youtube, video_id):
    for thumb in THUMBNAIL_FILES:
        if os.path.exists(thumb):
            print(f"🖼️ Uploading thumbnail: {thumb}")
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb)
            ).execute()
            print("✅ Thumbnail uploaded!")
            return
    print("ℹ️ No thumbnail file found (thumbnail.jpg/png) — skipping.")


def main():
    privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "public").strip()
    meta = load_video_metadata()
    youtube = get_youtube_service()
    video_id = upload_video(youtube, DEFAULT_VIDEO_FILE, meta, privacy_status=privacy)
    upload_thumbnail_if_exists(youtube, video_id)


if __name__ == "__main__":
    main()
