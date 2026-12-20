"""One cache for everything derived from an image (cut-outs, depth, upscales). Entries are named by the image's
hash, so stories, tests and the worker can all share it safely."""
from __future__ import annotations

import os
from pathlib import Path


def cache_dir() -> Path:
    """REELKIT_CACHE, else ~/.cache/reelkit."""
    return Path(os.environ.get("REELKIT_CACHE") or Path.home() / ".cache" / "reelkit")
