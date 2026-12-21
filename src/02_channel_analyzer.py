import json
import os
from datetime import datetime, timezone
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google import genai
from config import cfg

def get_youtube_client():
    creds = Credentials(
        token=None,
        refresh_token=cfg.youtube_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=cfg.youtube_client_id,
        client_secret=cfg.youtube_client_secret,
    )
    return build("youtube", "v3", credentials=creds)

def fetch_my_channel_stats():
    if not cfg.youtube_refresh_token:
        return []
    yt = get_youtube_client()
    try:
        ch = yt.channels().list(part="contentDetails", mine=True).execute()
        if not ch.get("items"):
            return []
        uploads_id = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads_id, maxResults=15).execute()
        vids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        if not vids:
            return []
        stats = yt.videos().list(part="snippet,statistics", id=",".join(vids)).execute()
        rows = []
        for v in stats.get("items", []):
            s = v.get("statistics", {})
            rows.append({
                "video_id": v["id"],
                "title": v["snippet"].get("title", ""),
                "published_at": v["snippet"].get("publishedAt", ""),
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
            })
        return rows
    except Exception as e:
        print(f"[Analyzer] Error fetching channel stats: {e}")
        return []

def generate_optimization_rules():
    os.makedirs(cfg.data_dir, exist_ok=True)
    comp_path = os.path.join(cfg.data_dir, "competitors_feed.json")
    comp_videos = []
    if os.path.exists(comp_path):
        with open(comp_path, "r", encoding="utf-8") as f:
            comp_videos = json.load(f).get("videos", [])

    my_videos = fetch_my_channel_stats()
    rules = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "best_hook_style": "بدء فوري بصدام أو رهان أو اختبار بمبلغ ضخم في أول 3 ثوانٍ",
        "target_scene_count": 6,
        "pacing_tip": "تغيير المشهد كل 6 إلى 8 ثوانٍ مع انقلاب في النصف والنهاية",
        "avoid_topics": [],
    }

    if cfg.gemini_api_key and (comp_videos or my_videos):
        client = genai.Client(api_key=cfg.gemini_api_key)
        prompt = f"""أنت محلل نمو قنوات YouTube Shorts متخصص في القصص الدرامية السريعة (3D كرتون بالعامية المصرية).
حلل بيانات المنافسين وبيانات قناتي، وأخرج JSON فقط يحتوي على قواعد تحسين عملية للحلقة القادمة:
المنافسون: {json.dumps(comp_videos[:8], ensure_ascii=False)}
قناتي: {json.dumps(my_videos[:8], ensure_ascii=False)}

أعد JSON فقط بهذا الشكل:
{{
  "best_hook_style": "وصف قصير لأفضل افتتاحية",
  "target_scene_count": 6,
  "pacing_tip": "نصيحة إيقاع واضحة",
  "winning_patterns": ["نمط 1", "نمط 2"],
  "avoid_topics": ["موضوع يجب تجنبه"]
}}
"""
        try:
            resp = client.models.generate_content(
                model=cfg.gemini_model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            parsed = json.loads(resp.text)
            rules.update(parsed)
            rules["updated_at"] = datetime.now(timezone.utc).isoformat()
        except Exception as e:
            print(f"[Analyzer] Gemini analysis failed, keeping defaults: {e}")

    out_path = os.path.join(cfg.data_dir, "optimization_rules.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)
    print(f"[Analyzer] Updated optimization rules -> {out_path}")
    return rules

if __name__ == "__main__":
    generate_optimization_rules()
