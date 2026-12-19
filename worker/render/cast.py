"""The shop's cast: recurring customers who appear in its reels next to the brand character (partner's plan).
Owner: Shardul.

    cast, costs = make_cast(providers, shop_id, shop, n=3)      # once per shop, about Rs 3.6 a portrait
    spec = story_to_spec(story, ..., character=brand, cast=cast)

Each member: {id, name, role, description, personality, catchphrase, gender, voice, image_asset_id}. Gemini
writes them to fit the shop's area and customers (a college girl with a farewell, a bride's sister, a working
mother...); Nano Banana draws one reference portrait each, so the same face comes back in every reel and viewers
start to recognise them. Each gets their own Gemini TTS voice (render/voice.py). Mock mode: a built-in cast.
"""
from __future__ import annotations

from storage import save_generated

from .character import portrait_prompt
from .voice import FEMALE_VOICES, MALE_VOICES

SCHEMA = {
    "type": "object",
    "properties": {"cast": {"type": "array", "minItems": 2, "maxItems": 5, "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "role": {"type": "string"}, "description": {"type": "string"},
                       "personality": {"type": "string"}, "catchphrase": {"type": "string"},
                       "gender": {"type": "string", "enum": ["female", "male"]}},
        "required": ["name", "role", "description", "personality", "catchphrase", "gender"]}}},
    "required": ["cast"],
}

FALLBACK = [
    {"name": "Riya", "role": "college girl, final year, always has a farewell or a fest", "gender": "female",
     "description": "Indian girl, about 21, slim, long wavy dark hair, small silver nose pin, oversized denim jacket "
                    "over a pastel kurti, tote bag, expressive eyes",
     "personality": "dramatic, last-minute, funny", "catchphrase": "Kal hai aur kuch ready nahi!"},
    {"name": "Neha Bhabhi", "role": "the bride's elder sister who runs every family function", "gender": "female",
     "description": "Indian woman, about 32, round face, hair in a neat bun, red bindi, gold bangles, a bright "
                    "pink chiffon saree, phone always in hand",
     "personality": "organised, bossy, loving", "catchphrase": "Sab kuch perfect chahiye!"},
    {"name": "Sunita Ji", "role": "the saas who notices every detail", "gender": "female",
     "description": "Indian woman, about 58, silver-streaked hair in a bun, reading glasses on a chain, cream "
                    "cotton saree with a maroon border, sharp but kind face",
     "personality": "strict, observant, secretly sweet", "catchphrase": "Kaam pakka hona chahiye."},
]


def design_cast(providers, shop: dict, n: int = 3):
    prompt = (
        f"Create {n} recurring customer characters for this Indian shop's Instagram story reels: the everyday "
        "people of its area who come with a problem the shop solves (a farewell tomorrow, a wedding in the family, "
        "a picky saas, a busy working mother...). Real-looking people, not celebrities; different ages; fitting the "
        f"area.\nShop: {shop.get('name')}, {shop.get('category')}, {shop.get('area')}.\n"
        "For each: name (how reels call them, e.g. 'Riya', 'Neha Bhabhi'), role (one line: who they are and their "
        "usual situation), description (one sentence of fixed visual traits for an image model: age, build, hair, "
        "face, signature outfit and one signature accessory), personality, catchphrase (short Hinglish), gender.")
    r = providers.text.generate_json("shop_cast", prompt, SCHEMA)
    data = r.data if isinstance(r.data, dict) else {}
    cast = [c for c in data.get("cast") or [] if c.get("description")]
    return (cast or [dict(c) for c in FALLBACK])[:n], r


def make_cast(providers, shop_id: str, shop: dict, n: int = 3) -> tuple[list[dict], list]:
    """Design the cast and draw each member's reference portrait. Returns (cast, costs)."""
    cast, r = design_cast(providers, shop, n)
    costs = [r] if r is not None else []
    females, males = iter(FEMALE_VOICES[1:]), iter(MALE_VOICES)   # Aoede (first) is kept for the brand character
    for i, member in enumerate(cast):
        member["id"] = f"c{i + 1}"
        member["voice"] = next(males if member.get("gender") == "male" else females, "Kore")
        img = providers.image.generate_background(portrait_prompt(member), aspect="9:16")
        costs.append(img)
        member["image_asset_id"] = save_generated(shop_id, img.data, "png")
    return cast, costs
