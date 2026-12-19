"""Stage the shop's real product inside a new AI scene (Nano Banana 3 image editing). Owner: Shardul.

Golden rule 1 (changed 18 Dec 2026, owner's decision): the AI may re-draw the product so it looks its best, but its
design must stay recognisable: same item, cut, colours, pattern and embroidery. The prompt says so explicitly.

New file instead of a change to providers/gemini.py (the partner's), because its generate_background() tells the
model to use an attached photo only for "look and light". Without a Gemini key, the mock lays the product photo
over a plain background, so mock mode keeps working (golden rule 7).
"""
from __future__ import annotations

import io
from typing import Optional

from PIL import Image, ImageDraw

from .base import ProviderResult

FAITHFUL = ("The attached photo shows the shop's real product. Put THIS exact product in the scene below. Keep its "
            "design faithful: same garment or item, same cut and shape, same colours, same pattern, same embroidery "
            "and motifs, same proportions. You may improve the lighting, drape, sharpness and styling so it looks "
            "premium, but never change its design, colour or pattern, and never add a logo or text.")

SIZES = {"9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080)}


CHARACTER = ("The {n} attached photo shows the recurring character {name} ({role}): {desc}. Show THIS exact person: "
             "same face, skin tone, hair, build and signature outfit and accessory, so viewers recognise them across "
             "reels. Natural expression and pose for the scene.")
INTERIOR = ("The {n} attached photo is the shop's real interior. Wherever the scene is inside the shop, set it in THIS "
            "shop: the same layout, shelves, counter, colours and decor, so locals recognise the place.")


ANGLE = ("The {n} attached photo is the previous shot of this reel. Show the SAME moment in the same place: the same "
         "people, faces, clothes, products, props, colours and light, as if a second camera filmed it at the same "
         "instant from a new angle: {angle}.")


def stage_product(providers, product_photo: Optional[bytes], scene_prompt: str, aspect: str = "9:16",
                  character: Optional[dict] = None, character_photo: Optional[bytes] = None,
                  previous_shot: Optional[bytes] = None, angle: Optional[str] = None,
                  extra_characters: Optional[list] = None, interior_photo: Optional[bytes] = None) -> ProviderResult:
    """First frame with the product, the shop's characters (each from its reference photo) and the shop's real
    interior, or the previous shot re-framed from a new camera angle. extra_characters: [(dict, photo bytes)]."""
    people = ([(character, character_photo)] if character and character_photo else []) + list(extra_characters or [])
    live = getattr(providers.image, "_live", providers.image)
    if type(live).__name__ == "NanoBanana3":
        return _nano_banana(live, product_photo, scene_prompt, aspect, people, previous_shot, angle, interior_photo)
    return _mock(previous_shot or product_photo or (people[0][1] if people else None) or interior_photo,
                 scene_prompt, aspect)


def _nano_banana(nb, product_photo: Optional[bytes], scene_prompt: str, aspect: str, people: list,
                 previous_shot: Optional[bytes] = None, angle: Optional[str] = None,
                 interior_photo: Optional[bytes] = None) -> ProviderResult:
    from google.genai import types

    from . import gemini as g

    contents, rules = [], []
    ordinal = ["first", "second", "third", "fourth", "fifth"]
    if previous_shot:
        contents.append(types.Part.from_bytes(data=previous_shot, mime_type=g._sniff_mime(previous_shot, "image/png")))
        rules.append(ANGLE.format(n="first", angle=angle or "a closer, different angle"))
    if product_photo:
        contents.append(types.Part.from_bytes(data=product_photo, mime_type=g._sniff_mime(product_photo, "image/jpeg")))
        rules.append(FAITHFUL.replace("The attached photo", f"The {ordinal[len(contents) - 1]} attached photo"))
    for person, photo in people[:2]:
        contents.append(types.Part.from_bytes(data=photo, mime_type=g._sniff_mime(photo, "image/jpeg")))
        rules.append(CHARACTER.format(n=ordinal[len(contents) - 1], name=person.get("name", ""),
                                      role=person.get("role", "the shop's character"),
                                      desc=person.get("description", "")))
    if interior_photo:
        contents.append(types.Part.from_bytes(data=interior_photo, mime_type=g._sniff_mime(interior_photo, "image/jpeg")))
        rules.append(INTERIOR.format(n=ordinal[len(contents) - 1]))
    prompt = ("\n\n".join(rules) + f"\n\nScene (vertical {aspect} photograph, premium Indian advertising look, "
              f"natural realistic light, no text, no watermark): {scene_prompt}")
    contents.append(prompt)
    config = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(aspect_ratio=aspect, image_size="1K"),
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
    )
    resp = g._client().models.generate_content(model=nb.model, contents=contents, config=config)
    png = None
    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else None) or []:
            if part.inline_data and part.inline_data.data:
                png = part.inline_data.data
                break
        if png:
            break
    if not png:
        reason = (resp.candidates[0].finish_reason if resp.candidates else None) or resp.prompt_feedback
        raise RuntimeError(f"Nano Banana 3 returned no image ({reason})")
    tin, _, tthink = g._usage(resp)
    usd = g.NB3_USD_PER_1K_IMAGE + tin * g.NB3_USD_PER_M_INPUT / 1e6 + tthink * g.NB3_USD_PER_M_THINKING / 1e6
    return ProviderResult(data=g._to_png(png), cost_inr=usd * g.USD_TO_INR, model=nb.model, units=1,
                          provider="google")


def _mock(product_photo: Optional[bytes], scene_prompt: str, aspect: str) -> ProviderResult:
    w, h = SIZES.get(aspect, SIZES["9:16"])
    img = Image.new("RGB", (w, h), (120, 40, 50))
    if product_photo:
        prod = Image.open(io.BytesIO(product_photo)).convert("RGB")
        prod.thumbnail((int(w * 0.8), int(h * 0.6)))
        img.paste(prod, ((w - prod.width) // 2, int(h * 0.3)))
    ImageDraw.Draw(img).text((40, 40), f"MOCK STAGED {aspect}\n{scene_prompt[:90]}", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return ProviderResult(data=buf.getvalue(), cost_inr=0.0, model="mock-image")
