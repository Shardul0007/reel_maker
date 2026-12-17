"""Make a post image without changing the product. Owner: Shardul.

make_post(product_photo, background_prompt, text, logo, providers):
1. Cut-out: rembg with a BiRefNet model -> RGBA product (keep it as the original pixels).
2. Background: providers.image.generate_background(prompt, reference=shop interior frame?, aspect="4:5"),
   upscale to 1080x1350.
3. Composite: place the original cut-out in the free area, add a soft drop shadow and a light colour match
   of the shadow only (never recolour the product).
4. Text and logo: render_text_png(...) for headline / owner-confirmed offer; logo from shops.brand.
5. Return PNG bytes plus the cut-out and background bytes (saved as assets by the caller).
"""
from __future__ import annotations

from typing import Optional

from providers import Providers


def make_post(product_photo: bytes, background_prompt: str, headline: str,
              offer: Optional[str], logo: Optional[bytes], providers: Providers) -> dict:
    # TODO(Shardul)
    raise NotImplementedError
