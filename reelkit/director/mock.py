"""The mock writer: a plausible, valid script from the brief alone, with no model and no network.

It follows the same rules the real writer is given (only eligible templates, captions within their slot, no claims or
amounts the owner did not give, no other brands), so the whole pipeline can run and be tested without keys. The seed
picks the template and the phrasing, so ten seeds give ten different reels.
"""
from __future__ import annotations

import re

from ..templates import TEMPLATES
from .brief import Brief
from .schema import amounts

ROLE_WORDS = {
    "worn": ("wearing", "wears", "worn", "pehne", "model", "woman", "man", "bride"),
    "after": ("wearing", "happy", "smiling", "wedding", "party", "wears"),
    "before": ("plain", "unhappy", "old", "worried", "problem", "before", "confused", "upset"),
    "surface": ("close-up", "closeup", "detail", "laid", "flat", "display", "dress form", "table", "counter"),
    "product": ("mannequin", "on its own", "plain background", "product", "display", "packshot", "close-up"),
    "look1": ("wearing", "saree", "look", "outfit", "dress", "woman"),
    "look2": ("wearing", "saree", "look", "outfit", "dress", "woman"),
    "look3": ("wearing", "saree", "look", "outfit", "dress", "woman"),
}

HOOKS = (
    "{theme} pe kya pehnu?", "Yeh dekha kya?", "Ruko, pehle yeh dekho", "Didi, yeh kahan se liya?",
    "Is {theme} kuch alag try karo", "Aapke liye kuch khaas aaya hai", "Pehli nazar ka pyaar",
    "Bas ek baar pehen ke dekho", "Sab poochenge, kahan se liya?", "Plain se perfect tak",
    "Yeh wala miss mat karna", "Kya aapne yeh notice kiya?",
)
HOOKS_PLAIN = tuple(h for h in HOOKS if "{theme}" not in h)

BANK = {
    "worn": ("Pehna toh sab ne poocha", "Sabki nazar wahin ruki", "Tareef hi tareef", "Look ekdum set"),
    "surface": ("Haath ka kaam", "Kaam dekhiye", "Ek ek dhaaga dekhiye", "Rang bhi, kaam bhi"),
    "detail": ("Har dhaaga khaas", "Bareek kaam, pyaara look", "Yeh detail dekhi?", "हर टांका खास"),
    "turn": ("Phir aayi {shop}", "Tab yaad aaya {shop}", "Phir mile hum", "Aur phir yahan aaye"),
    "product": ("Bilkul aapke liye", "Yeh dekho", "Naya, aapke size mein", "Ekdum fresh design"),
    "payoff": ("Ab sab poochte hain", "Star of the party", "Khushi dikh rahi hai na?", "Bas, ho gaya kaam"),
    "detail1": ("Haath ka kaam", "Bareek se bareek kaam", "Yeh detail dekhi?", "Har motif alag"),
    "detail2": ("Har motif alag", "Rang dekhiye", "Kinare tak kaam", "Aur yeh dekhiye"),
    "hero": ("Aapke liye bana", "Ek baar aake dekhiye", "Pasand aaya?", "Bas yahi chahiye tha"),
    "offer": ("Sirf {theme} tak", "Offer sirf abhi", "Jaldi aaiye", "Yeh mauka mat chhodo"),
}
LOOKS = ("Office", "Shaadi", "Party", "Pooja", "Kitty party", "Date night", "College", "Festive", "Mehendi", "Sangeet")
CHATS = (
    [("Kuch naya chahiye yaar", "in"), ("{shop} chal, wahan mil jayega", "out")],
    [("Mere paas kuch nahi hai pehnne ko", "in"), ("Chal {shop} chalte hain", "out")],
    [("Plain blouse hai bas...", "in"), ("{shop} chal, banwa lete hain", "out")],
)
ENDS = ("Aaj hi aaiye", "Milte hain {area} mein", "WhatsApp pe poochiye", "Aapka intezaar hai")


def _pick(options, seed: int, k: int = 0):
    return options[(seed * 7 + k * 3) % len(options)]


def _fit(text: str, limit: int, fallback: str) -> str:
    return text if len(text) <= limit else fallback


def _cast(roles, brief: Brief) -> dict[str, int]:
    """Each role gets the unused photo whose description matches its words best (ties: the earlier photo)."""
    used, cast = set(), {}
    for role in roles:
        words = ROLE_WORDS.get(role, ())
        best = max((i for i in range(len(brief.images)) if i not in used),
                   key=lambda i: (sum(w in brief.images[i].about.lower() for w in words), -i))
        cast[role] = best
        used.add(best)
    return cast


def _badge(offer: str) -> str:
    """The offer, short, in the owner's own amount: '15% OFF', '₹500 OFF'."""
    m = re.search(r"(\d+)\s*%", offer)
    if m:
        return f"{m.group(1)}% OFF"
    nums = sorted(amounts(offer))
    return f"₹{nums[0]} OFF" if nums else "OFFER"


def write(brief: Brief, seed: int, schema):
    from .writer import eligible
    ids = eligible(brief)
    tid = ids[seed % len(ids)]
    t = TEMPLATES[tid]
    fill = dict(shop=brief.shop.name, area=(brief.shop.area or "").split(",")[0] or brief.shop.name,
                theme=brief.theme or "")
    hooks = HOOKS if brief.theme else HOOKS_PLAIN
    hook = _pick(hooks, seed).format(**fill)
    recent = {h.lower() for h in brief.recent_hooks}
    k = 1
    while hook.lower() in recent and k < len(hooks):
        hook = _pick(hooks, seed, k).format(**fill)
        k += 1
    scenes = []
    looks = [LOOKS[(seed + i * 3) % len(LOOKS)] for i in range(3)]
    for i, slot in enumerate(t.slots):
        if slot.id.startswith("look"):
            cap = looks[int(slot.id[-1]) - 1]
        else:
            bank = BANK[slot.id] if brief.theme or slot.id != "offer" else BANK["offer"][1:]
            cap = _fit(_pick(bank, seed, i).format(**fill), slot.max_chars, bank[-1].format(**fill))
            if not brief.theme and "{theme}" in _pick(bank, seed, i):
                cap = bank[-1]
        words = cap.split()
        accents = [words[-1].strip("?!.,")] if len(words) > 2 and slot.id in ("worn", "turn", "detail2", "offer") else []
        scenes.append({"slot": slot.id, "caption": cap, "accents": [a for a in accents if a]})
        if slot.badge and brief.facts.offers:
            scenes[-1]["badge"] = _badge(brief.facts.offers[0])
    chat = [{"text": m.format(**fill), "side": side} for m, side in _pick(CHATS, seed)] if t.chat else []
    end = _fit(_pick(ENDS, seed).format(**fill), 40, ENDS[0])
    post = f"{brief.product[:1].upper()}{brief.product[1:]}, at {brief.shop.name}"
    post += f", {brief.shop.area}." if brief.shop.area else "."
    if tid == "T5" and brief.facts.offers:
        post += f" {brief.facts.offers[0]}."
    post += " Message us on WhatsApp."
    cast = _cast(t.roles, brief)
    return schema.model_validate({
        "template": tid, "images": [{"role": r, "image": i} for r, i in cast.items()], "hook": hook, "chat": chat,
        "scenes": scenes, "end_title": end, "post_caption": post, "why": f"mock writer, seed {seed}"})


# ------------------------------------------------------------------ free-form storyboards ("F")

DETAIL_WORDS = ("close-up", "closeup", "detail", "zari", "embroidery", "stone", "texture", "macro")
FREE_TRANSITIONS = (("whip_pan", "zoom_blur", "crossfade"), ("cut", "flash", "slide_up"),
                    ("zoom_blur", "crossfade", "whip_pan_right"), ("luma_wipe", "cut", "zoom_crossfade_flash"))


def freeform(brief: Brief, seed: int, schema):
    """A valid free-form storyboard from the brief alone: the product wide, the product worn (a new picture when no
    photo shows a person), the work up close with two cuts, and the hero again if there is time."""
    from .freeform import CHAT_S, END_S, _is_person
    fill = dict(shop=brief.shop.name, area=(brief.shop.area or "").split(",")[0] or brief.shop.name,
                theme=brief.theme or "")
    hooks = HOOKS if brief.theme else HOOKS_PLAIN
    hook = _pick(hooks, seed).format(**fill)
    recent = {h.lower() for h in brief.recent_hooks}
    k = 1
    while hook.lower() in recent and k < len(hooks):
        hook = _pick(hooks, seed, k).format(**fill)
        k += 1
    abouts = [im.about.lower() for im in brief.images]
    person = next((i for i, a in enumerate(abouts) if _is_person(a)), None)
    detail = next((i for i, a in enumerate(abouts) if any(w in a for w in DETAIL_WORDS) and i != person), None)
    product = next((i for i in range(len(abouts)) if i not in (person, detail)), detail if detail is not None else 0)
    tr = _pick(FREE_TRANSITIONS, seed)
    shots = [{"id": "wide", "purpose": "the piece itself, first look", "photo": product, "move": "pull_out",
              "focus": [0.5, 0.45], "caption": None if seed % 2 else _pick(BANK["product"], seed).format(**fill),
              "transition": "cut", "effect": "light_leak"}]
    if person is not None:
        shots.append({"id": "worn", "purpose": "the answer: worn, admired", "photo": person, "move": "push_in",
                      "focus": [0.5, 0.38], "caption": _pick(BANK["worn"], seed), "position": "top",
                      "transition": tr[0], "effect": "bokeh"})
    elif brief.category == "clothing":
        where = f"a {brief.theme} celebration" if brief.theme else "a festive family gathering"
        shots.append({"id": "worn", "purpose": "the answer: worn, admired",
                      "make": f"A young Indian woman wearing the {brief.product}, a three-quarter portrait at {where}, "
                              f"smiling, the product fully visible, warm evening light.",
                      "move": "push_in", "focus": [0.5, 0.38], "caption": _pick(BANK["worn"], seed),
                      "position": "top", "transition": tr[0], "effect": "bokeh"})
    close = detail if detail is not None else product
    shots.append({"id": "work", "purpose": "why it is worth it: the work up close", "photo": close, "move": "push_in",
                  "focus": [0.5, 0.5], "cuts": [{"at": 1.0}, {"at": 2.0, "zoom": 2.2}],
                  "caption": _pick(BANK["detail"], seed, 1).format(**fill), "transition": tr[1], "effect": "glints"})
    chat = [{"text": m.format(**fill), "side": side} for m, side in _pick(CHATS, seed)] if seed % 2 == 0 else []
    fixed = (CHAT_S if chat else 0.0) + END_S
    if len(shots) < 4 and fixed + 2.6 * (len(shots) + 1) <= 14.5:
        shots.append({"id": "hero", "purpose": "the invitation: the piece once more", "photo": product,
                      "move": "push_in", "focus": [0.5, 0.5], "caption": _pick(BANK["hero"], seed),
                      "transition": tr[2], "effect": "shimmer"})
    each = round(min(3.0, max(2.0, (13.0 - fixed) / len(shots))), 1)
    for s in shots:
        s["duration"] = 3.0 if s.get("cuts") else each
        if s.get("caption") is None:
            s.pop("caption", None)
    if not chat:
        shots[0].pop("caption", None)                 # the hook is the first shot's caption
    end = _fit(_pick(ENDS, seed).format(**fill), 40, ENDS[0])
    post = f"{brief.product[:1].upper()}{brief.product[1:]}, at {brief.shop.name}"
    post += f", {brief.shop.area}." if brief.shop.area else "."
    post += " Message us on WhatsApp."
    return schema.model_validate({"hook": hook, "chat": chat, "shots": shots, "end_title": end,
                                  "post_caption": post, "why": f"mock director, seed {seed}"})
