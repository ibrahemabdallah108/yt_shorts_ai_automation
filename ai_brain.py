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

CORE_VIRAL_RULES = [
    "1. هيكل القصة والمدة (نظام المشهد المزدوج 2-Shot Beat — من 12 إلى 16 لقطة، كل لقطة 4-5 ثواني): قسّم كل موقف درامي إلى لقطتين مترابطتين في نفس المكان والإضاءة (لقطة A للمتكلم Close-up/Medium + لقطة B لرد الفعل Over-the-shoulder/Wide). التوزيع: خطاف (4 لقطات)، تصعيد وإغراء (6 لقطات)، مفاجأة وكشف (4 لقطات)، قفلة معلّقة (2 لقطة).",
    "2. قاعدة الصراع الثلاثي: (بطل مظلوم/مختلف/مخفي) + (شخصية وفية بتقف معاه بدون مصلحة) + (طرف متعالي غني أو متنمر).",
    "3. قاعدة التصعيد والإغراء المستحيل: إهانة علنية أو تهديد بخسارة شيء غالي، يتبعها اختبار صعب أو إغراء مالي ضخم (بالملايين) مقابل التخلي عن الوفاء.",
    "4. قاعدة القيمة/السر المخفي (Twist): رفض الفلوس وكشف أن البطل 'الأصلي/النادر' مع توضيح إيه هو السر بالضبط (سند ملكية، ختم أثري، وثيقة، إلخ).",
    "5. قاعدة الحوار العامي المصري الخاطف: كل الشخصيات (بما فيهم المدام فخيمة) تتكلم عامية مصرية طبيعية 100% وممنوع الفصحى نهائيًا. كل جملة في dialogue_ar قصيرة جدًا (3 إلى 5 كلمات بالكتير) عشان الصوت يخلص كامل جوه 4-5 ثواني وما يتقطعش. ممنوع الكلام العائم.",
    "6. ثبات الشخصيات والتنويع البصري: التزم بوصف visual_description_en الثابت لكل شخصية بالحرف في كل مشهد، ونوّع زوايا الكاميرا (Wide Shot / Close-up / Over-the-shoulder) وممنوع تكرار نفس الزاوية في مشهدين ورا بعض.",
]

STARTER_CHARACTERS = [
    {
        "name": "طارق",
        "role": "البطل الطيب المخلص صاحب السر المخفي",
        "visual_description_en": (
            "Tariq: anthropomorphic rusty copper Egyptian coffee-pot head, "
            "wearing an oil-stained brown workshop apron, warm expressive eyes"
        ),
    },
    {
        "name": "سلمى",
        "role": "الصديقة الوفية التي تضحي ولا تبيع من تحب",
        "visual_description_en": (
            "Salma: anthropomorphic cute white ceramic coffee-cup head, "
            "wearing a dark green knitted sweater and casual skirt, expressive eyes"
        ),
    },
    {
        "name": "المدام فخيمة",
        "role": "سيدة الأعمال المغرورة التي تختبر وتغري بالمال",
        "visual_description_en": (
            "Madame Fakhima: wealthy strict woman in her 50s, maroon velvet blazer, "
            "gold-rimmed sunglasses, short dark bob hair"
        ),
    },
]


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

    search_mine = yt_get(
        "https://www.googleapis.com/youtube/v3/search?part=snippet&forMine=true&type=video&maxResults=10&order=date",
        access_token
    )
    recent_videos = [
        {"title": it["snippet"]["title"], "videoId": it["id"].get("videoId")}
        for it in search_mine.get("items", [])
    ]
    return {"channel": channel_info, "recent_videos": recent_videos}


def fetch_competitors(access_token, query="قصص 3D انيميشن اختبار الوفاء الحب shorts"):
    encoded = urllib.parse.quote(query)
    url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&videoDuration=short&maxResults=10&order=viewCount&q={encoded}"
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
        "last_cliffhanger": "",
        "characters": [],
        "learned_insights": [],
        "history": []
    }


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def call_gemini(prompt):
    models = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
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
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                print(f"✅ Used Gemini model: {model}")
                return json.loads(text)
        except Exception as e:
            print(f"⚠️ Model {model} failed: {e}")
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

    is_continuing = (
        state.get("current_series")
        and state.get("episode_number", 0) < state.get("total_episodes", 0)
        and state.get("characters")
    )

    if is_continuing:
        mode_instruction = f"""
الحالة: استكمال سلسلة جارية!
- يجب استكمال السلسلة الحالية: "{state['current_series']}"
- رقم الحلقة القادمة: {state['episode_number'] + 1} من أصل {state['total_episodes']}
- **ابدأ الحلقة فورًا من القفلة السابقة:** "{state.get('last_cliffhanger', '')}"
- **ممنوع تغيير الشخصيات!** التزم بنفس هذه الشخصيات حرفيًا واستخدم visual_description_en الخاص بها في كل مشهد بدون أي كلمات عربية داخل video_prompt_en:
{json.dumps(state['characters'], ensure_ascii=False)}
"""
    elif not state.get("history"):
        mode_instruction = f"""
الحالة: أول سلسلة في القناة!
- ابدأ سلسلة جديدة مشوقة من 3 أو 4 حلقات (episode_number = 1) باستخدام هذه الشخصيات الرسمية للبداية:
{json.dumps(STARTER_CHARACTERS, ensure_ascii=False)}
"""
    else:
        mode_instruction = """
الحالة: سلسلة جديدة كليًا بشخصيات وعالم جديد تمامًا!
- انتهت السلسلة السابقة، لذلك يجب ابتكار:
  1. **شخصيات 3D Pixar جديدة تمامًا** (جمادات/أطعمة/أدوات بملامح بشرية، مثل: علبة نودلز، كيس سكويشي، شبشب، ساعة، إلخ) لم تُستخدم من قبل في history.
  2. لكل شخصية اكتب visual_description_en إنجليزي دقيق وثابت.
  3. **سلسلة جديدة من 3 أو 4 حلقات** (episode_number = 1) مستوحاة من أسباب زيادة المشاهدات لدى المنافسين مع الحفاظ على القواعد الست الثابتة.
"""

    prompt = f"""
أنت المخرج والكاتب الذكي ومحلل البيانات لقناة يوتيوب شورتس مصرية اسمها "دماغ تانية".
أنتج خطة الفيديو القادم بصيغة JSON فقط بدون أي نص خارج JSON.

{mode_instruction}

القواعد الذهبية الست الثابتة (ممنوع كسرها في أي حلقة أو سلسلة):
{json.dumps(CORE_VIRAL_RULES, ensure_ascii=False, indent=2)}

قاعدة التحليل والتطوير الذاتي:
- افحص عناوين المنافسين الأعلى مشاهدة وأداء قناة "دماغ تانية"، واستنتج **أسباب زيادة المشاهدات**.
- اكتب ما استنتجته في حقل "viral_insight".

بيانات القناة الحالية:
{json.dumps(analytics, ensure_ascii=False)}

عناوين رائجة لدى المنافسين:
{json.dumps(competitors, ensure_ascii=False)}

ملاحظات التعلم السابقة:
{json.dumps(state.get("learned_insights", [])[-5:], ensure_ascii=False)}

سجل الحلقات السابقة (لتجنب التكرار):
{json.dumps(state.get("history", [])[-10:], ensure_ascii=False)}

الأسلوب المطلوب للمشاهد (نظام المشهد المزدوج 2-Shot Beat — من 12 إلى 16 لقطة، كل لقطة 4-5 ثواني):
- قسّم كل موقف درامي رئيسي إلى لقطتين مترابطتين في نفس المكان وبنفس الإضاءة:
  * اللقطة A (المتكلم): Close-up أو Medium shot، وجملة قصيرة جدًا (3 إلى 5 كلمات بالعامية المصرية).
  * اللقطة B (رد الفعل / الاستكمال): Over-the-shoulder أو Wide shot للشخصية الأخرى وهي تتفاعل أو ترد بجملة قصيرة (3 إلى 5 كلمات).
- التوزيع: خطاف (4 لقطات) ← تصعيد وإغراء (6 لقطات) ← مفاجأة وكشف (4 لقطات) ← قفلة معلّقة (2 لقطة).

أعد JSON بالهيكل التالي بالضبط:
{{
  "series_title": "اسم السلسلة",
  "moral_goal": "الهدف أو الرسالة الأخلاقية للقصة",
  "viral_insight": "السبب المستنتج من تحليل المنافسين وكيف طُبّق في هذه الحلقة",
  "episode_number": 1,
  "total_episodes": 3,
  "characters": [
    {{
      "name": "اسم الشخصية بالعربي",
      "role": "دورها في القصة",
      "visual_description_en": "fixed 3D Pixar-style character description in English"
    }}
  ],
  "cliffhanger_summary": "ملخص القفلة التي ستبدأ منها الحلقة القادمة مباشرة",
  "youtube_title": "عنوان صادم ومشوق أقل من 70 حرف | الجزء 1 #shorts",
  "youtube_description": "وصف قصير مشوق يلمّح للسر ويدعو للمتابعة",
  "hashtags": ["#shorts", "#قصص", "#دماغ_تانية", "#اختبار_الوفاء"],
  "tags": ["قصص مصرية", "انيميشن", "shorts", "اختبار الوفاء"],
  "thumbnail_prompt_en": "vertical 9:16 high contrast 3D Pixar style dramatic thumbnail using exact fixed character descriptions, shocked expressions, glowing dramatic lighting",
  "thumbnail_text_ar": "كلمتين صادمتين",
  "scenes": [
    {{
      "scene_number": 1,
      "shot_pair": "1A",
      "beat": "hook",
      "duration_sec": 5,
      "dialogue_ar": "جملة بالعامية المصرية 3 إلى 5 كلمات",
      "narration_ar": "نفس الجملة للتوافق",
      "video_prompt_en": "vertical 9:16 3D Pixar-style animation, camera angle (Wide/Close-up/Over-the-shoulder), dramatic lighting, exact English description of appearing characters, action only, NO Arabic text"
    }}
  ]
}}
"""
    plan = call_gemini(prompt)
    plan["generated_at"] = datetime.now(timezone.utc).isoformat()

    for scene in plan.get("scenes", []):
        dlg = (scene.get("dialogue_ar") or scene.get("narration_ar") or "").strip()
        scene["dialogue_ar"] = dlg
        scene["narration_ar"] = dlg

    if is_continuing:
        plan["characters"] = state["characters"]
        plan["series_title"] = state["current_series"]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    state["current_series"] = plan["series_title"]
    state["episode_number"] = plan["episode_number"]
    state["total_episodes"] = plan["total_episodes"]
    state["last_cliffhanger"] = plan.get("cliffhanger_summary", "")
    state["characters"] = plan["characters"]
    if plan.get("viral_insight"):
        state.setdefault("learned_insights", []).append({
            "date": plan["generated_at"],
            "insight": plan["viral_insight"]
        })
    state["history"].append({
        "date": plan["generated_at"],
        "series": plan["series_title"],
        "moral_goal": plan.get("moral_goal", ""),
        "episode": plan["episode_number"],
        "title": plan["youtube_title"]
    })
    save_state(state)
    print(f"✅ Generated {OUTPUT_FILE} for: {plan['youtube_title']} (Ep {plan['episode_number']}/{plan['total_episodes']}, {len(plan.get('scenes', []))} shots)")


if __name__ == "__main__":
    main()
