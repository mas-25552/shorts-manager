from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

PROJECTS_DIR = BASE_DIR / "projects"
EXPORTS_DIR = BASE_DIR / "exports"
DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
MUSIC_DIR = ASSETS_DIR / "music"
CHECKPOINT_DB = DATA_DIR / "checkpoints.db"

for _d in (PROJECTS_DIR, EXPORTS_DIR, DATA_DIR, ASSETS_DIR, FONTS_DIR, MUSIC_DIR):
    _d.mkdir(parents=True, exist_ok=True)

VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()
DEFAULT_VOICE = os.getenv("DEFAULT_VOICE", "ar-SY-LaithNeural").strip()
BGM_VOLUME = float(os.getenv("BGM_VOLUME", "0.12"))

VOICE_OPTIONS: dict[str, str] = {
    "Syrian Male (Laith — Levantine)": "ar-SY-LaithNeural",
    "Syrian Female (Amany — Levantine)": "ar-SY-AmanyNeural",
    "Lebanese Male (Rami — Levantine)": "ar-LB-RamiNeural",
    "Lebanese Female (Layla — Levantine)": "ar-LB-LaylaNeural",
    "Jordanian Male (Taim — Levantine)": "ar-JO-TaimNeural",
    "Jordanian Female (Sana — Levantine)": "ar-JO-SanaNeural",
    "English Male (Guy)": "en-US-GuyNeural",
    "English Female (Aria)": "en-US-AriaNeural",
}

CAPTION_STYLES: dict[str, dict] = {
    "Classic Bold (Reference)": {
        "hook_primary": "&H00299BFF",   # warm orange-yellow in ASS BGR
        "hook_outline": "&H00000000",   # thick black outline
        "hook_fontsize": 84,
        "sub_primary": "&H00FFFFFF",    # crisp white
        "sub_outline": "&H00000000",    # thick black outline
        "sub_fontsize": 78,
        "outline_width": 8,
    },
    "Viral Yellow": {
        "hook_primary": "&H0000E5FF",
        "hook_outline": "&H00000000",
        "hook_fontsize": 86,
        "sub_primary": "&H0000FFFF",
        "sub_outline": "&H00000000",
        "sub_fontsize": 80,
        "outline_width": 9,
    },
    "Mint Pop": {
        "hook_primary": "&H007BFFB3",
        "hook_outline": "&H00000000",
        "hook_fontsize": 84,
        "sub_primary": "&H00FFFFFF",
        "sub_outline": "&H00121212",
        "sub_fontsize": 78,
        "outline_width": 8,
    },
}


def get_runtime_api_key() -> str:
    """Return GEMINI_API_KEY from environment (re-reading .env if updated)."""
    load_dotenv(BASE_DIR / ".env", override=False)
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_runtime_model() -> str:
    """Return GEMINI_MODEL from environment / .env (always fresh)."""
    load_dotenv(BASE_DIR / ".env", override=True)
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
