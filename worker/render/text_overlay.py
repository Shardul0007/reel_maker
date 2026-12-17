"""On-screen text as transparent PNG from HTML templates. Owner: Shardul.

Why HTML: FFmpeg's drawtext does not shape Hindi (Devanagari) correctly. A headless browser does.

Plan:
- templates/ with one HTML file per text_style (bold_center, thin_minimal, label_boxed...).
- render_text_png(text, position, size, style, width, height) -> PNG bytes with transparent background,
  using Playwright (page.set_content, screenshot(omit_background=True)).
- Fonts: bundle a Devanagari-capable font (for example Noto Sans Devanagari / Mukta, check licences).
- Cache by hash of (text, position, size, style, width, height).
"""
from __future__ import annotations


def render_text_png(text: str, position: str, size: str, style: str, width: int, height: int) -> bytes:
    # TODO(Shardul)
    raise NotImplementedError
