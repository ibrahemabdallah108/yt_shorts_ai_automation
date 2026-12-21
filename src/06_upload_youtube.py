import json
import os
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from config import cfg

def upload_short():
    video_path = os.path.join(cfg.output_dir, "final_short.mp4")
    srt_path = os.path.join(cfg.output_dir, "subtitles.srt")
    script_path = os.path.join(cfg.output_dir, "script.json")

    if not cfg.youtube_refresh_token:
        print("[Upload] YOUTUBE_REFRESH_TOKEN not set; skipping upload (dry run).")
        return None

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

    # Upload separate SRT caption file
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
```[span_0](start_span)[span_0](end_span)

---

### 2. ملف الأتمتة اليومية `.github/workflows/daily_shorts_pipeline.yml`

```yaml
name: Autonomous YouTube Shorts Pipeline

on:
  schedule:
    - cron: "0 15 * * *"  # Runs daily at 15:00 UTC (17:00 EET)
  workflow_dispatch:

permissions:
  contents: write

jobs:
  produce-and-upload:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Setup Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install FFmpeg & dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y ffmpeg fonts-dejavu-core
          pip install -r requirements.txt

      - name: Run Competitor Scout
        env:
          YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
          YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
          YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
          COMPETITOR_CHANNEL_IDS: ${{ secrets.COMPETITOR_CHANNEL_IDS }}
        run: python src/01_competitor_scout.py

      - name: Run Channel Analyzer & Self-Optimizer
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GEMINI_MODEL: ${{ vars.GEMINI_MODEL || 'gemini-2.5-flash' }}
          YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
          YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
          YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
        run: python src/02_channel_analyzer.py

      - name: Generate Script (Egyptian Arabic 3D Drama Style)
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GEMINI_MODEL: ${{ vars.GEMINI_MODEL || 'gemini-2.5-flash' }}
        run: python src/03_script_gen.py

      - name: Generate Voiceover & Separate SRT
        run: python src/04_tts_and_srt.py

      - name: Generate Visuals & Render 1080x1920 MP4
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
        run: python src/05_visuals_and_render.py

      - name: Upload to YouTube Shorts + SRT Captions
        env:
          YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
          YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
          YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
          YOUTUBE_PRIVACY_STATUS: ${{ vars.YOUTUBE_PRIVACY_STATUS || 'public' }}
        run: python src/06_upload_youtube.py

      - name: Commit updated memory & analytics JSON
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add data/
          git diff --staged --quiet || (git commit -m "chore: update analytics & used ideas" && git push)

      - name: Upload output artifacts
        uses: actions/upload-artifact@v4
        with:
          name: daily-short-output
          path: |
            output/final_short.mp4
            output/subtitles.srt
            output/script.json
```[span_1](start_span)[span_1](end_span)

---

### 3. قالب n8n الجاهز `n8n/n8n_workflow_template.json`

```json
{
  "name": "Autonomous YT Shorts Trigger",
  "nodes": [
    {
      "parameters": {
        "rule": {
          "interval": [{ "field": "days", "triggerAtHour": 17 }]
        }
      },
      "name": "Daily Schedule",
      "type": "n8n-nodes-base.scheduleTrigger",
      "typeVersion": 1.2,
      "position": [240, 300]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://api.github.com/repos/YOUR_USER/YOUR_REPO/actions/workflows/daily_shorts_pipeline.yml/dispatches",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "Bearer YOUR_GITHUB_PAT" },
            { "name": "Accept", "value": "application/vnd.github+json" }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "{ \"ref\": \"main\" }"
      },
      "name": "Trigger GitHub Actions",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4.2,
      "position": [520, 300]
    }
  ],
  "connections": {
    "Daily Schedule": {
      "main": [[{ "node": "Trigger GitHub Actions", "type": "main", "index": 0 }]]
    }
  }
}
```[span_2](start_span)[span_2](end_span)

---

### ما الذي تبقى لبدء التشغيل الفعلي؟

* إضافة الـ **Secrets** (`GEMINI_API_KEY`، `YOUTUBE_CLIENT_ID`، `YOUTUBE_CLIENT_SECRET`، `YOUTUBE_REFRESH_TOKEN`، `COMPETITOR_CHANNEL_IDS`) من **Settings → Secrets and variables → Actions** على GitHub[span_3](start_span)[span_3](end_span).
* تفعيل **Read and write permissions** من **Settings → Actions → General → Workflow permissions** ثم تشغيل **Run workflow** يدويًا مرة واحدة من تبويب **Actions**[span_4](start_span)[span_4](end_span).

---

http://googleusercontent.com/lmdx_content/xqsKAhNJLiQvKjddaacnAjDqWxqjoXDTCgwzzRmBmQrujQHuZQkmrCccmKbakCgIELNPYYxarKivlPUHMsoLFunFSgbqySFmrqijctvGTPPgQCmjrpnVypLFudTcpsmFOLpHknAkUKRMOPgHjrGnBAplMWvpwapmKSGmwTkXhbMibXUtoEhtQyxpjGooJtISmwmnRtLPtrZgOQUGVgpwwwbJpIHBcWGszTNdoNukkbydAJeBERUviixNCxZuLqfXgaRwfPOIntyYxjYAhaEACSQBnMBMByrNLoAuyVsnMsoTwaGEmtaqWKVeaeTRYbGwZYLqfqPhVljrxiIDhAdqGblyzUXGehJshJZLbiPoRbniJGYlyKaebjeIXmGiTWLQGBCqdvxROUmuSWoLsIJRuwvWzymusBBpBwhKvBWuhyHwHLeNHgZfLMeNwMNyPuQfnEMtTRgQZYSAOcIPZUDDGDRPWPbw1799704
