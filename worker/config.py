"""Settings loaded from the repo-root .env file."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")


def env(name: str, default: str | None = None) -> str | None:
    return os.getenv(name, default)


def has_key(name: str) -> bool:
    """True when the variable is set to something other than the PLACEHOLDER marker."""
    value = os.getenv(name, "")
    return bool(value) and value.strip().upper() != "PLACEHOLDER"


USD_TO_INR = float(env("USD_TO_INR", "92"))
LOCAL_MEDIA_DIR = Path(env("LOCAL_MEDIA_DIR", str(REPO_ROOT / "media")))
if not LOCAL_MEDIA_DIR.is_absolute():
    LOCAL_MEDIA_DIR = (REPO_ROOT / LOCAL_MEDIA_DIR).resolve()

WORKER_SHARED_SECRET = env("WORKER_SHARED_SECRET", "change-me")
MONTHLY_COST_LIMIT_INR = float(env("MONTHLY_COST_LIMIT_INR", "300"))
FREE_REDOS_PER_ITEM = int(env("FREE_REDOS_PER_ITEM", "3"))

GEMINI_TEXT_MODEL = env("GEMINI_TEXT_MODEL", "gemini-3.1-flash-lite")
GEMINI_IMAGE_MODEL = env("GEMINI_IMAGE_MODEL", "gemini-nano-banana-3")
FAL_VIDEO_MODEL = env("FAL_VIDEO_MODEL", "minimax/h3-max-turbo/image-to-video")
FAL_VIDEO_FALLBACK_MODEL = env("FAL_VIDEO_FALLBACK_MODEL", "minimax/h3/image-to-video")
FAL_VIDEO_RESOLUTION = env("FAL_VIDEO_RESOLUTION", "768P")
SARVAM_LANGUAGE = env("SARVAM_LANGUAGE", "hi-IN")

# Reel output format (see docs/contracts.md section 2)
REEL_WIDTH, REEL_HEIGHT, REEL_FPS = 1080, 1920, 30
POST_WIDTH, POST_HEIGHT = 1080, 1350
