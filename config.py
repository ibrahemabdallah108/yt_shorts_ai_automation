import os
from dataclasses import dataclass, field


@dataclass
class Config:
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    )
    youtube_client_id: str = field(default_factory=lambda: os.getenv("YOUTUBE_CLIENT_ID", ""))
    youtube_client_secret: str = field(default_factory=lambda: os.getenv("YOUTUBE_CLIENT_SECRET", ""))
    youtube_refresh_token: str = field(default_factory=lambda: os.getenv("YOUTUBE_REFRESH_TOKEN", ""))
    youtube_privacy_status: str = field(
        default_factory=lambda: os.getenv("YOUTUBE_PRIVACY_STATUS", "public")
    )
    competitor_channel_ids: list[str] = field(
        default_factory=lambda: [
            cid.strip()
            for cid in os.getenv("COMPETITOR_CHANNEL_IDS", "").split(",")
            if cid.strip()
        ]
    )
    niche_topic: str = field(
        default_factory=lambda: os.getenv(
            "NICHE_TOPIC",
            "قصص درامية وتشويق بالعامية المصرية",
        )
    )
    target_duration_sec: int = field(
        default_factory=lambda: int(os.getenv("TARGET_DURATION_SEC", "40"))
    )
    data_dir: str = "data"
    output_dir: str = "output"
    shorts_width: int = 1080
    shorts_height: int = 1920
    voice_ar_eg: str = "ar-EG-SalmaNeural"
    tts_voice: str = "ar-EG-SalmaNeural"


cfg = Config()
