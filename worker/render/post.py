"""Make a post image without changing the product. Owner: Shardul.

1. Cut the product out (rembg; BiRefNet by default). The product keeps its original pixels; it is only scaled.
2. Nano Banana 3 makes only the background (4:5), cover-fitted to 1080x1350.
3. Paste the original product back with a soft shadow.
4. Headline at the top, owner-confirmed offer at the bottom, logo bottom-right.
"""
from __future__ import annotations

import io
from functools import lru_cache
from typing import Optional

from PIL import Image, ImageFilter, ImageOps

from config import POST_HEIGHT, POST_WIDTH, env
from providers import ProviderResult, Providers

from .text_overlay import render_text_png

PRODUCT_BOX = (0.74, 0.58)    # max product width, height as a share of the post
PRODUCT_BOTTOM = 0.865        # where the product's base sits
DEFAULT_REMBG_MODEL = "birefnet-general-lite"


@lru_cache(maxsize=1)
def _rembg_session():
    from rembg import new_session  # optional dependency; heavy first-time model download

    return new_session(env("REMBG_MODEL", DEFAULT_REMBG_MODEL))


def cut_out(photo: bytes) -> tuple[Image.Image, bool]:
    """Return (RGBA product trimmed to its edges, True) or, if rembg is unavailable, (the photo as a rounded card, False)."""
    original = ImageOps.exif_transpose(Image.open(io.BytesIO(photo))).convert("RGBA")
    try:
        from rembg import remove

        mask_img = remove(original, session=_rembg_session(), only_mask=True)
        mask = mask_img.convert("L") if isinstance(mask_img, Image.Image) else Image.open(io.BytesIO(mask_img)).convert("L")
        product = original.copy()
        product.putalpha(mask)            # original pixels, new alpha only
        bbox = mask.point(lambda v: 255 if v > 20 else 0).getbbox()
        return (product.crop(bbox) if bbox else product), True
    except ImportError:
        card = original.copy()
        radius = max(12, min(card.size) // 20)
        mask = Image.new("L", card.size, 0)
        from PIL import ImageDraw

        ImageDraw.Draw(mask).rounded_rectangle([0, 0, card.size[0] - 1, card.size[1] - 1], radius, fill=255)
        card.putalpha(mask)
        return card, False


def _shadow(product: Image.Image) -> Image.Image:
    alpha = product.getchannel("A").point(lambda v: int(v * 0.45))
    shadow = Image.new("RGBA", product.size, (0, 0, 0, 0))
    shadow.putalpha(alpha)
    pad = 40
    canvas = Image.new("RGBA", (product.width + pad * 2, product.height + pad * 2), (0, 0, 0, 0))
    canvas.alpha_composite(shadow, (pad, pad))
    return canvas.filter(ImageFilter.GaussianBlur(18))


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_post(product_photo: bytes, background_prompt: str, headline: str, providers: Providers,
              offer: Optional[str] = None, logo: Optional[bytes] = None, style: str = "bold_center",
              reference: Optional[bytes] = None) -> dict:
    """Build a 1080x1350 post. `offer` must already be confirmed by the owner (golden rule 3).

    Returns {"post": PNG, "cutout": PNG, "background": PNG, "cutout_ok": bool, "costs": [ProviderResult]}."""
    W, H = POST_WIDTH, POST_HEIGHT
    costs: list[ProviderResult] = []

    product, cutout_ok = cut_out(product_photo)

    r = providers.image.generate_background(background_prompt, reference=reference, aspect="4:5")
    costs.append(r)
    background = ImageOps.fit(Image.open(io.BytesIO(r.data)).convert("RGBA"), (W, H), Image.LANCZOS)

    # Fit the product into its box (scale only; never recolour or redraw).
    max_w, max_h = int(W * PRODUCT_BOX[0]), int(H * PRODUCT_BOX[1])
    scale = min(max_w / product.width, max_h / product.height)
    size = (max(1, int(product.width * scale)), max(1, int(product.height * scale)))
    placed = product.resize(size, Image.LANCZOS)
    x = (W - placed.width) // 2
    y = int(H * PRODUCT_BOTTOM) - placed.height

    post = background.copy()
    shadow = _shadow(placed)
    post.alpha_composite(shadow, (x - 40 + 6, y - 40 + 16))
    post.alpha_composite(placed, (x, y))

    if headline.strip():
        size_key = "l" if len(headline) <= 18 else "m"
        post.alpha_composite(Image.open(io.BytesIO(render_text_png(headline, "top", size_key, style, W, H))))
    if offer and offer.strip():
        post.alpha_composite(Image.open(io.BytesIO(render_text_png(offer, "footer", "s", "label_boxed", W, H))))
    if logo:
        mark = Image.open(io.BytesIO(logo)).convert("RGBA")
        mark.thumbnail((int(W * 0.14), int(W * 0.14)), Image.LANCZOS)
        post.alpha_composite(mark, (W - mark.width - 28, H - mark.height - 28))

    return {
        "post": _png(post.convert("RGB")),
        "cutout": _png(product),
        "background": _png(background.convert("RGB")),
        "cutout_ok": cutout_ok,
        "costs": costs,
    }
