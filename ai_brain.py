import os
import json
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone

YOUTUBE_CLIENT_ID = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
YOUTUBE_CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

STATE_FILE = "brain_state.json"
OUTPUT_FILE = "next_video.json"


def get_youtube_access_token():
    data = urllib.parse.urlencode({
        "client_id": YOUTUBE_CLIENT_ID,
        "client_secret": YOUTUBE_CLIENT_SECRET,
        "refresh_token": YOUTUBE_REFRESH_TOKEN,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["access_token"]


def yt_get(url, access_token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_channel_and_analytics(access_token):
    ch = yt_get(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true",
        access_token
    )
    items = ch.get("items", [])
    channel_info = {}
    if items:
        channel_info = {
            "title": items[0]["snippet"]["title"],
            "subscribers": items[0]["statistics"].get("subscriberCount", "0"),
            "views": items[0]["statistics"].get("viewCount", "0"),
            "video_count": items[0]["statistics"].get("videoCount", "0"),
        }

    # سحب آخر 10 فيديوهات من القناة
    search_mine = yt_get(
        "https://www.googleapis.com/youtube/v3/search?part=snippet&forMine=true&type=video&maxResults=10&order=date",
        access_token
    )
    recent_videos = [
        {"title": it["snippet"]["title"], "videoId": it["id"].get("videoId")}
        for it in search_mine.get("items", [])
    ]
    return {"channel": channel_info, "recent_videos": recent_videos}


def fetch_competitors(access_token, query="قصص 3D انيميشن shorts"):
    encoded = urllib.parse.quote(query)
    url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&videoDuration=short&maxResults=8&order=viewCount&q={encoded}"
    res = yt_get(url, access_token)
    return [it["snippet"]["title"] for it in res.get("items", [])]


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "current_series": None,
        "episode_number": 0,
        "total_episodes": 0,
        "characters": [],
        "history": []
    }


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def call_gemini(prompt):
    # الموديلات الجديدة المتاحة بترتيب الأولوية
    models = [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.0-flash",
    ]
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    body = json.dumps(payload).encode("utf-8")

    last_error = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                print(f"✅ Used Gemini model: {model}")
                return json.loads(text)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"⚠️ Model {model} failed ({e.code}): {err_body}")
            last_error = e
            continue

    raise SystemExit(f"❌ All Gemini models failed. Last error: {last_error}")


def main():
    if not (YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN and GEMINI_API_KEY):
        raise SystemExit("❌ Missing required environment secrets.")

    state = load_state()
    access_token = get_youtube_access_token()
    analytics = fetch_channel_and_analytics(access_token)
    competitors = fetch_competitors(access_token)

    prompt = f"""
أنت المخرج والكاتب الذكي لقناة يوتيوب شورتس مصرية اسمها "دماغ تانية".
أنتج خطة الفيديو القادم بصيغة JSON فقط بدون أي نص خارج JSON.

بيانات القناة الحالية:
{json.dumps(analytics, ensure_ascii=False)}

عناوين رائجة لدى المنافسين:
{json.dumps(competitors, ensure_ascii=False)}

حالة الذاكرة والسلسلة الحالية:
{json.dumps(state, ensure_ascii=False)}

القواعد:
- إذا لم توجد سلسلة حالية أو اكتملت أجزاء السلسلة السابقة (episode_number >= total_episodes)، ابتكر سلسلة جديدة تمامًا بنيتش وفكرة وشخصيات جديدة أصلية.
- إذا كانت هناك سلسلة جارية، أكمل الجزء التالي مع **ثبات تام في وصف الشخصيات الـ 3D** وشكلها وملابسها.
- الأسلوب: حوار مصري عامي سريع وجذاب يناسب Reels/Shorts مدته 45-60 ثانية.
- قسّم الفيديو إلى 5 مشاهد قصيرة متتالية، لكل مشهد وصف بصري إنجليزي دقيق (لـ Google Flow) مع نص الحوار العربي المصري.
- أضف برومبت للصورة المصغّرة (9:16) ونص قصير عليها (2-3 كلمات صادمة).
- أضف عنوانًا جذابًا ووصفًا وهاشتاجات وTags للـ SEO.

أعد JSON بالهيكل التالي بالضبط:
{{
  "series_title": "اسم السلسلة",
  "episode_number": 1,
  "total_episodes": 3,
  "characters": [
    {{"name": "اسم الشخصية", "visual_description_en": "fixed 3D Pixar-style character sheet in English"}}
  ],
  "youtube_title": "عنوان جذاب أقل من 70 حرف #shorts",
  "youtube_description": "وصف قصير مشوق",
  "hashtags": ["#shorts", "#قصص", "#دماغ_تانية"],
  "tags": ["قصص مصرية", "انيميشن", "shorts"],
  "thumbnail_prompt_en": "vertical 9:16 high contrast 3D Pixar style thumbnail prompt",
  "thumbnail_text_ar": "كلمتين صادمتين",
  "scenes": [
    {{
      "scene_number": 1,
      "duration_sec": 8,
      "narration_ar": "النص بالعامية المصرية",
      "video_prompt_en": "vertical 9:16 3D Pixar-style animated scene prompt with exact character consistency"
    }}
  ]
}}
"""
    plan = call_gemini(prompt)
    plan["generated_at"] = datetime.now(timezone.utc).isoformat()

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    state["current_series"] = plan["series_title"]
    state["episode_number"] = plan["episode_number"]
    state["total_episodes"] = plan["total_episodes"]
    state["characters"] = plan["characters"]
    state["history"].append({
        "date": plan["generated_at"],
        "series": plan["series_title"],
        "episode": plan["episode_number"],
        "title": plan["youtube_title"]
    })
    save_state(state)
    print(f"✅ Generated {OUTPUT_FILE} for: {plan['youtube_title']}")


if __name__ == "__main__":
    main()
