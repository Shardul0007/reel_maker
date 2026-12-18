"""Make a post image without changing the product. Owner: Shardul.

1. Cut the product out (rembg; BiRefNet by default). The product keeps its original pixels; it is only scaled.
2. Nano Banana 3 makes only the background (4:5), cover-fitted to 1080x1350.
3. Paste the original product back with a soft shadow.
4. Headline at the top (same fonts and markup as reels), owner-confirmed offer as a sticker, logo bottom-right.
"""
from __future__ import annotations

import io
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import Image, ImageFilter, ImageOps

from config import POST_HEIGHT, POST_WIDTH, env
from providers import ProviderResult, Providers

from .captions import ass_filter, build_ass, split_kicker
from .poster import poster_ass
from .ffmpeg import run
from .text_overlay import visual_len

PRODUCT_BOX = (0.74, 0.58)    # max product width, height as a share of the post
PRODUCT_BOTTOM = 0.865        # where the product's base sits
DEFAULT_REMBG_MODEL = "birefnet-general-lite"
# Poster look (render/poster.py): bigger product lower down, a rich styled set behind it, room at the top for text.
POSTER_BOX, POSTER_BOTTOM = (0.86, 0.54), 0.99
POSTER_SET = (" Premium Indian advertising photograph, rich warm colours, professional studio lighting, festive props "
              "only at the far left and right edges, an empty polished surface across the lower centre for a "
              "product, the top 40% simple, softly blurred and darker for a headline. No text, no logos, no people, "
              "nothing placed in the centre.")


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


def _draw_poster(post: Image.Image, text: str, offer: Optional[str], brand: Optional[str],
                 brand_local: Optional[str]) -> Image.Image:
    W, H = post.size
    docs = [poster_ass(text, W, H, 1.0, brand=brand, brand_local=brand_local, still=True)]
    offer = (offer or "").strip()
    if offer:   # owner-confirmed only (golden rule 3)
        docs.append(build_ass("", W, H, 1.0, "s", "top", "pop", sticker=offer, still=True, sticker_xy=(0.80, 0.70)))
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        post.convert("RGB").save(d / "in.png")
        filters = []
        for i, doc in enumerate(docs):
            (d / f"t{i}.ass").write_text(doc, encoding="utf-8")
            filters.append(ass_filter(d / f"t{i}.ass", d))
        run(["-y", "-i", "in.png", "-vf", ",".join(filters), "-frames:v", "1", "out.png"], cwd=d)
        return Image.open(d / "out.png").convert("RGBA")


def _draw_text(post: Image.Image, headline: str, offer: Optional[str], style: str) -> Image.Image:
    """Headline (with *highlight* and kicker | markup) and the owner-confirmed offer, drawn by libass.

    A short offer becomes a round sticker; a long one a boxed line at the bottom."""
    W, H = post.size
    text, offer = headline.strip(), (offer or "").strip()
    short_offer = offer if offer and visual_len(offer) <= 24 else None
    size_key = "l" if visual_len(split_kicker(text)[1].replace("*", "")) <= 16 else "m"
    docs = [build_ass(text, W, H, 1.0, size_key, "top", style, sticker=short_offer, still=True,
                      sticker_xy=(0.80, 0.80))]
    if offer and not short_offer:
        docs.append(build_ass(offer, W, H, 1.0, "s", "footer", "box", still=True))
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        post.convert("RGB").save(d / "in.png")
        filters = []
        for i, doc in enumerate(docs):
            (d / f"t{i}.ass").write_text(doc, encoding="utf-8")
            filters.append(ass_filter(d / f"t{i}.ass", d))
        run(["-y", "-i", "in.png", "-vf", ",".join(filters), "-frames:v", "1", "out.png"], cwd=d)
        return Image.open(d / "out.png").convert("RGBA")


def make_post(product_photo: bytes, background_prompt: str, headline: str, providers: Providers,
              offer: Optional[str] = None, logo: Optional[bytes] = None, style: str = "bold_center",
              reference: Optional[bytes] = None, brand: Optional[str] = None,
              brand_local: Optional[str] = None) -> dict:
    """Build a 1080x1350 post. `offer` must already be confirmed by the owner (golden rule 3).

    Returns {"post": PNG, "cutout": PNG, "background": PNG, "cutout_ok": bool, "costs": [ProviderResult]}."""
    W, H = POST_WIDTH, POST_HEIGHT
    costs: list[ProviderResult] = []

    product, cutout_ok = cut_out(product_photo)

    poster = style == "poster"
    prompt = background_prompt.rstrip(". ") + "." + (POSTER_SET if poster else "")
    r = providers.image.generate_background(prompt, reference=reference, aspect="4:5")
    costs.append(r)
    background = ImageOps.fit(Image.open(io.BytesIO(r.data)).convert("RGBA"), (W, H), Image.LANCZOS)

    # Fit the product into its box (scale only; never recolour or redraw).
    box = POSTER_BOX if poster else PRODUCT_BOX
    max_w, max_h = int(W * box[0]), int(H * box[1])
    scale = min(max_w / product.width, max_h / product.height)
    size = (max(1, int(product.width * scale)), max(1, int(product.height * scale)))
    placed = product.resize(size, Image.LANCZOS)
    x = (W - placed.width) // 2
    y = int(H * (POSTER_BOTTOM if poster else PRODUCT_BOTTOM)) - placed.height

    post = background.copy()
    shadow = _shadow(placed)
    post.alpha_composite(shadow, (x - 40 + 6, y - 40 + 16))
    post.alpha_composite(placed, (x, y))

    if poster:
        post = _draw_poster(post, headline, offer, brand, brand_local)
    # soft dark gradient at the top so the headline reads on any background
    fade = Image.new("L", (1, H)) if not poster else None
    if not poster:
        fade.putdata([int(150 * max(0.0, 1 - y_ / (H * 0.34)) ** 1.6) for y_ in range(H)])
        post.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (W, H), 0)] * 3, fade.resize((W, H)))))
    if not poster and (headline.strip() or (offer and offer.strip())):
        post = _draw_text(post, headline, offer, style)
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
