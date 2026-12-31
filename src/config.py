from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
ASSETS_DIR = OUTPUT_DIR / "assets"
HISTORY_FILE = DATA_DIR / "posted_history.json"
SEED_TOPICS_FILE = DATA_DIR / "seed_topics.json"

load_dotenv(ROOT_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


DEFAULT_SEARCH_QUERIES = [
    "anti gravity past theory incident",
    "hutchison effect anti gravity",
    "thomas townsend brown biefeld brown",
    "nazi die glocke anti gravity mystery",
    "eugene podkletnov spinning superconductor",
    "otis t carr flying saucer",
    "project greenglow anti gravity bae systems",
    "john searl levitating disc generator",
    "nasa emdrive impossible engine physics",
    "nikola tesla dynamic theory of gravity",
    "heim theory anti gravity propulsion",
    "gravity shielding experiment physics",
    "electromagnetic levitation secret patent",
    "alcubierre warp drive nasa physics",
]


@dataclass
class Settings:
    video_language: str = field(default_factory=lambda: os.getenv("VIDEO_LANGUAGE", "hinglish").strip().lower())
    subtitle_style: str = field(default_factory=lambda: os.getenv("SUBTITLE_STYLE", "hinglish").strip().lower())
    tts_voice: str = field(default_factory=lambda: os.getenv("TTS_VOICE", "hi-IN-MadhurNeural").strip())
    tts_rate: str = field(default_factory=lambda: os.getenv("TTS_RATE", "+4%").strip())
    tts_pitch: str = field(default_factory=lambda: os.getenv("TTS_PITCH", "-3Hz").strip())
    enable_2d_character: bool = field(default_factory=lambda: _env_bool("ENABLE_2D_CHARACTER", False))
    visual_style: str = field(default_factory=lambda: os.getenv("VISUAL_STYLE", "cinematic_ai").strip().lower())
    target_duration_sec: int = field(default_factory=lambda: _env_int("TARGET_DURATION_SEC", 48))
    long_target_duration_sec: int = field(default_factory=lambda: _env_int("LONG_TARGET_DURATION_SEC", 180))

    search_queries: list[str] = field(
        default_factory=lambda: _env_list("SEARCH_QUERIES", DEFAULT_SEARCH_QUERIES)
    )
    max_viral_candidates: int = field(default_factory=lambda: _env_int("MAX_VIRAL_CANDIDATES", 12))
    min_video_duration_sec: int = field(default_factory=lambda: _env_int("MIN_VIDEO_DURATION_SEC", 25))
    max_video_duration_sec: int = field(default_factory=lambda: _env_int("MAX_VIDEO_DURATION_SEC", 900))

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip())
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip())

    # Optional ultra-human ElevenLabs voiceover (free tier ~10k chars/mo; falls back cleanly to edge-tts)
    elevenlabs_api_key: str = field(default_factory=lambda: os.getenv("ELEVENLABS_API_KEY", "").strip())
    elevenlabs_voice_id: str = field(default_factory=lambda: os.getenv("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB").strip())
    elevenlabs_model: str = field(default_factory=lambda: os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2").strip())

    # Optional Cloudflare Workers AI (FREE FLUX.1-schnell, NO watermark!)
    cloudflare_account_id: str = field(default_factory=lambda: os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip())
    cloudflare_api_token: str = field(default_factory=lambda: os.getenv("CLOUDFLARE_API_TOKEN", "").strip())

    pexels_api_key: str = field(default_factory=lambda: os.getenv("PEXELS_API_KEY", "").strip())
    pixabay_api_key: str = field(default_factory=lambda: os.getenv("PIXABAY_API_KEY", "").strip())

    youtube_api_key: str = field(default_factory=lambda: os.getenv("YOUTUBE_API_KEY", "").strip())
    youtube_client_id: str = field(default_factory=lambda: os.getenv("YOUTUBE_CLIENT_ID", "").strip())
    youtube_client_secret: str = field(default_factory=lambda: os.getenv("YOUTUBE_CLIENT_SECRET", "").strip())
    youtube_refresh_token: str = field(default_factory=lambda: os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip())
    youtube_privacy_status: str = field(default_factory=lambda: os.getenv("YOUTUBE_PRIVACY_STATUS", "public").strip())
    youtube_category_id: str = field(default_factory=lambda: os.getenv("YOUTUBE_CATEGORY_ID", "28").strip())

    ig_user_id: str = field(default_factory=lambda: os.getenv("IG_USER_ID", "").strip())
    ig_access_token: str = field(default_factory=lambda: os.getenv("IG_ACCESS_TOKEN", "").strip())
    ig_graph_version: str = field(default_factory=lambda: os.getenv("IG_GRAPH_VERSION", "v22.0").strip())
    ig_public_video_url_override: str = field(default_factory=lambda: os.getenv("IG_PUBLIC_VIDEO_URL_OVERRIDE", "").strip())

    github_token: str = field(default_factory=lambda: os.getenv("GITHUB_TOKEN", "").strip())
    github_repository: str = field(default_factory=lambda: os.getenv("GITHUB_REPOSITORY", "").strip())
    stage_media_on_github_releases: bool = field(
        default_factory=lambda: _env_bool("STAGE_MEDIA_ON_GITHUB_RELEASES", True)
    )
    delete_staged_release_after_post: bool = field(
        default_factory=lambda: _env_bool("DELETE_STAGED_RELEASE_AFTER_POST", True)
    )

    enable_youtube_upload: bool = field(default_factory=lambda: _env_bool("ENABLE_YOUTUBE_UPLOAD", True))
    enable_instagram_upload: bool = field(default_factory=lambda: _env_bool("ENABLE_INSTAGRAM_UPLOAD", True))

    width: int = 1080
    height: int = 1920
    fps: int = 30


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
