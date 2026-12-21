import json
import os
import time
from google import genai
from config import cfg

def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def generate_script():
    os.makedirs(cfg.output_dir, exist_ok=True)
    os.makedirs(cfg.data_dir, exist_ok=True)

    rules = load_json(os.path.join(cfg.data_dir, "optimization_rules.json"), {})
    used_ideas = load_json(os.path.join(cfg.data_dir, "used_ideas.json"), [])

    client = genai.Client(api_key=cfg.gemini_api_key)
    prompt = f"""أنت كاتب سيناريو محترف لفيديوهات YouTube Shorts (مقاس عمودي 1080x1920) باللهجة المصرية العامية.
الأسلوب المطلوب: دراما سريعة، رهانات أو اختبارات، شخصيات 3D كرتونية بتعبيرات مبالغ فيها وملصقات قيمة واضحة (مثل $50 أو $900K أو $5M عند اللزوم)، مع انقلاب (Twist) مشوّق في النصف وانقلاب صادم في النهاية.

المجال: {cfg.niche_topic}
المدة المستهدفة: {cfg.target_duration_sec} ثانية تقريبًا.
قواعد التحسين المستمر من تحليل القناة والمنافسين:
{json.dumps(rules, ensure_ascii=False)}

الأفكار المستخدمة سابقًا (ممنوع تكرارها):
{json.dumps(used_ideas[-20:], ensure_ascii=False)}

أخرج JSON فقط بهذا الشكل الدقيق:
{{
  "idea_title": "عنوان الفكرة",
  "youtube_title": "عنوان جذاب لليوتيوب أقل من 70 حرف بدون حرق النهاية #shorts",
  "youtube_description": "وصف مختصر مشوق مع هاشتاقات",
  "tags": ["قصص", "دراما", "مصر", "shorts"],
  "scenes": [
    {{
      "scene_id": 1,
      "duration_sec": 7,
      "narration": "الجملة بالعامية المصرية الجاهزة للتعليق الصوتي",
      "visual_prompt": "3D Pixar-style dramatic cartoon scene, vertical 9:16, expressive characters, vibrant lighting, ...",
      "badge_text": "$50,000",
      "bg_color": "#1a1a2e"
    }}
  ]
}}
"""
    last_err = None
    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model=cfg.gemini_model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            script_data = json.loads(resp.text)
            break
        except Exception as e:
            last_err = e
            print(f"[ScriptGen] Attempt {attempt+1} failed: {e}")
            time.sleep(3 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed to generate script after 3 attempts: {last_err}")

    out_path = os.path.join(cfg.output_dir, "script.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)

    used_ideas.append(script_data.get("idea_title", ""))
    with open(os.path.join(cfg.data_dir, "used_ideas.json"), "w", encoding="utf-8") as f:
        json.dump(used_ideas, f, ensure_ascii=False, indent=2)

    print(f"[ScriptGen] Saved script: {script_data.get('idea_title')}")
    return script_data

if __name__ == "__main__":
    generate_script()
