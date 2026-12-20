"""Settings from the environment and an optional .env file. Values are never printed.

    PROVIDER_MODE        mock (default) or live
    ALLOW_PAID_CALLS     false (default); only "true" allows a paid call (Nano Banana staging)
    GEMINI_FREE_API_KEY  key of a Google AI Studio project with no billing linked (writer, critic, design check)
    REELKIT_GEMINI_MODEL default gemini-3.1-flash-lite
    GEMINI_API_KEY       the paid key, for Nano Banana only; GEMINI_IMAGE_MODEL default gemini-nano-banana-3
    NB_MAX_IMAGES_PER_RUN, NB_MAX_IMAGES_PER_DAY   caps on paid images (default 6 and 30); USD_TO_INR default 92
    See .env.example.
    REELKIT_ENV          path of the .env file to read (default: .env in the current folder)
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def read_env(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; # comments and blank lines skipped; one pair of surrounding quotes removed."""
    out: dict[str, str] = {}
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip().removeprefix("export ").strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        out[k] = v
    return out


def env(path: Optional[Path] = None) -> dict[str, str]:
    """The .env file's values, overridden by the real environment."""
    path = path or Path(os.environ.get("REELKIT_ENV", ".env"))
    merged = read_env(path)
    merged.update(os.environ)
    return merged


def flag(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")
