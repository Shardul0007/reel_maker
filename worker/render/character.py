"""Every shop gets its own recurring character, the face of its reels. Owner: Shardul (idea: partner).

    char, costs = make_character(providers, shop_id, shop)            # once per shop; store it with the shop
    spec = story_to_spec(story, shop_id, products, character=char)    # shots with "character": true show her

1. Gemini designs the character from the shop (name, look, personality, catchphrase), or the owner describes one.
2. Nano Banana draws a reference portrait (full body, plain background): the character's "ID photo".
3. In every reel, shots with the character send this portrait to Nano Banana together with the product photo
   (providers/stage.py), so the same person appears in every first frame, and H3 Max Turbo animates her.
   (H3 Max Turbo also has reference-to-video, which takes the portrait directly; we use first frames so the owner
   sees and approves each shot before paying for video.)
Stored with the shop as {name, description, personality, catchphrase, image_asset_id}. Mock mode: a built-in
character and the mock image, so it runs without keys.
"""
from __future__ import annotations

from typing import Optional

from storage import save_generated

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "description": {"type": "string"},
        "personality": {"type": "string"},
        "catchphrase": {"type": "string"},
    },
    "required": ["name", "description", "personality", "catchphrase"],
}

FALLBACK = {
    "name": "Meera Didi",
    "description": ("Indian woman in her early 30s from Delhi, warm brown skin, long dark hair in a loose braid with a "
                    "few jasmine flowers, small red bindi, gold jhumkas, wearing a mustard cotton kurta with a measuring "
                    "tape around her neck, friendly expressive face"),
    "personality": "the boutique's cheerful stylist and every customer's elder sister; dramatic, funny, honest",
    "catchphrase": "Arre, ek baar pehen ke toh dekho!",
}


def design_character(providers, shop: dict):
    """(character dict, ProviderResult or None). Gemini invents one that fits the shop; fallback in mock mode."""
    prompt = (
        "Create the recurring on-screen character for this Indian shop's Instagram reels: the face customers will "
        "remember, like a mascot but a real-looking person (not a celebrity). Fit the shop's type and area.\n"
        f"Shop: {shop.get('name')}, {shop.get('category')}, {shop.get('area')}.\n"
        "Return name (what reels call them, e.g. 'Meera Didi', 'Sharma Uncle'), description (one sentence of fixed "
        "visual traits for an image model: age, skin, hair, face, signature outfit and one signature accessory), "
        "personality (one line), catchphrase (short Hinglish line).")
    r = providers.text.generate_json("shop_character", prompt, SCHEMA)
    data = r.data if isinstance(r.data, dict) and r.data.get("description") else dict(FALLBACK)
    return data, r


def portrait_prompt(char: dict) -> str:
    return (f"Character reference photo of {char['description']}. Full body, standing, facing the camera with a "
            "natural smile, plain light grey studio background, soft even light, sharp focus on the face, "
            "photorealistic, no text.")


def make_character(providers, shop_id: str, shop: dict, description: Optional[str] = None) -> tuple[dict, list]:
    """Design (or take the owner's description) and draw the reference portrait. Returns (character, costs)."""
    costs = []
    if description:
        char = {**FALLBACK, "name": shop.get("character_name") or "Didi", "description": description}
    else:
        char, r = design_character(providers, shop)
        if r is not None:
            costs.append(r)
    img = providers.image.generate_background(portrait_prompt(char), aspect="9:16")
    costs.append(img)
    char["image_asset_id"] = save_generated(shop_id, img.data, "png")
    return char, costs
