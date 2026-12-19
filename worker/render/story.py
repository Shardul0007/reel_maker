"""Story reels: an idea becomes a short film made fresh by the AI, not a cut-up of uploaded clips. Owner: Shardul.

    story, r = plan_story(providers, shop, topic="Diwali blouse collection", festival="diwali")
    spec = story_to_spec(story, shop_id, product_asset_ids, brand=..., brand_local=...)
    spec, final_id, report = render_reel(spec, providers)

1. Mediator (Gemini, prompts/story_mediator.md): a concept with a story arc (hook, build, reveal, proof, call to
   action) and 4 to 6 shots. Each shot: the first frame (what we see, with the product in it), the camera move and
   the action for the video model, on-screen text (poster markup) and a voice line.
2. First frame: Nano Banana 3 stages the shop's real product photo in the scene (providers/stage.py), design faithful.
3. Video: H3 Max Turbo animates each first frame with the shot's own camera and action (24 fps, fresh motion).
4. The engine adds text, Sarvam voice and music, and joins the shots. Each shot is a scene, so the owner can still
   change any one of them (text, voice, the shot itself) and only that shot is made again.
Without keys (mock mode) the mediator returns a built-in story, so the whole flow runs for free.
"""
from __future__ import annotations

import copy
import json
from typing import Optional

from config import REPO_ROOT
from models import ReelSpec

_CARD = {"type": "object", "properties": {"title": {"type": "string"},
                                          "objectives": {"type": "array", "items": {"type": "string"}}}}
GAME_SCHEMA = {"type": "object", "properties": {
    "mission": _CARD, "complete": _CARD, "xp": {"type": "string"},
    "intro": {"type": "object", "properties": {"name": {"type": "string"}, "tag": {"type": "string"}}}}}

SHOT_SCHEMA = {
    "type": "object",
    "properties": {
        "role": {"type": "string", "enum": ["hook", "build", "reveal", "proof", "cta"]},
        "first_frame": {"type": "string"},
        "camera": {"type": "string"},
        "action": {"type": "string"},
        "text": {"type": "string"},
        "voice": {"type": "string"},
        "voice_style": {"type": "string"},
        "seconds": {"type": "number"},
        "product": {"type": "boolean"},
        "character": {"type": "boolean"},
        "speaker": {"type": "string", "enum": ["character", "narrator", "other"]},
        "angle_of_previous": {"type": "boolean"},
        "angle": {"type": "string"},
        "transition_in": {"type": "string",
                          "enum": ["cut", "whip_left", "whip_right", "zoom", "slide_up", "dissolve", "flash"]},
        "cast": {"type": "array", "items": {"type": "string"}},   # names of the shop's cast in the frame
        "in_shop": {"type": "boolean"},
        "game": GAME_SCHEMA,
    },
    "required": ["role", "first_frame", "camera", "action", "text", "voice", "voice_style", "seconds", "product",
                 "character"],
}
STORY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "concept": {"type": "string"},
        "why_it_works": {"type": "string"},
        "music_mood": {"type": "string"},
        "format": {"type": "string"},
        "trend": {"type": "string"},
        "shots": {"type": "array", "minItems": 4, "maxItems": 8, "items": SHOT_SCHEMA},
    },
    "required": ["title", "concept", "shots"],
}

# The image model drifts to Western shops and people unless told; the shops are in Delhi.
VIDEO_ROLES = ("hook", "reveal")
# Fallback transition into each shot when the planner gives none (it should pick one that matches the camera move).
ROLE_TRANSITION = {"build": "whip_left", "reveal": "zoom", "proof": "whip_right", "cta": "dissolve"}
MAX_TALKING = 2
SPEAKING = (". Chest-up medium close-up of her facing the camera and talking, face fully visible in the upper half "
            "of the frame, nothing covering her mouth; keep the lower third of the frame simple")
INDIA = ". Set in Delhi, India: an Indian shop or home, any people are Indian."

FALLBACK = {   # mock mode and a safety net if the mediator returns nothing usable
    "title": "Is Diwali, sabse alag",
    "concept": "A bride-to-be can't decide what to wear for Diwali; one blouse from the boutique makes her the star.",
    "why_it_works": "A relatable problem in the first second, the product as the answer, a clear place to go.",
    "music_mood": "festive",
    "shots": [
        {"role": "hook", "product": False, "seconds": 3,
         "first_frame": "a young Indian woman in front of an open wardrobe full of clothes, holding two outfits, confused, warm evening light, diyas on the shelf",
         "camera": "slow push-in on her face", "action": "she throws the outfits on the bed and sighs",
         "text": "Diwali Party | Kya *Pehnu*? | Har saal wahi confusion", "voice": "[sighs] Har Diwali wahi sawaal... kya pehnu?", "voice_style": "frustrated, dramatic", "character": False},
        {"role": "build", "product": True, "seconds": 3.5,
         "first_frame": "the blouse on a dress form in a softly lit boutique, silk sarees stacked behind, marigold garlands",
         "camera": "slow orbit around the dress form", "action": "fairy lights twinkle and a silk dupatta drifts past",
         "text": "Phir mila | *Ye* Blouse", "voice": "[gasps] Arre! Ye dekho!", "voice_style": "surprised and delighted", "character": True, "speaker": "character"},
        {"role": "reveal", "product": True, "seconds": 3.5,
         "first_frame": "extreme close-up of the blouse's gold zari embroidery, shallow depth of field, warm light",
         "camera": "macro slide across the embroidery", "action": "light glints across the gold threads",
         "text": "Haath ki *zari* | Har motif haath se", "voice": "[whispers] Har motif... haath se bana.", "voice_style": "intimate, proud", "character": False},
        {"role": "proof", "product": True, "seconds": 3.5,
         "first_frame": "the same young woman wearing the blouse with a silk saree, on a terrace with diyas and fairy lights at dusk",
         "camera": "slow dolly back revealing her", "action": "she turns with a smile as sparklers glow behind her",
         "text": "Sabki *nazar* | Sirf aap par", "voice": "[excited] Is Diwali, sabki nazar sirf aap par!", "voice_style": "excited, confident", "character": False},
        {"role": "cta", "product": True, "seconds": 3,
         "first_frame": "the blouse displayed at the boutique counter with diyas and marigolds, the shop's warm interior behind",
         "camera": "gentle push-in", "action": "diya flames flicker, petals fall softly",
         "text": "Paschim Vihar | Aaj Hi *Aaiye* | Naap dijiye, 7 din mein ready", "voice": "[warmly] Paschim Vihar aaiye... aaj hi!", "voice_style": "warm, smiling, inviting", "character": True, "speaker": "character"},
    ],
}

GAME_FALLBACK = {
    "title": "Mission: Farewell Look", "format": "game", "music_mood": "upbeat",
    "concept": "A college girl's last-minute farewell outfit as a video-game mission; the boutique is where she levels up.",
    "why_it_works": "Everyday panic framed as a game: a mission card in the first second, a hero intro, a win.",
    "shots": [
        {"role": "hook", "product": False, "seconds": 3, "character": False, "speaker": "other", "cast": ["Riya"],
         "first_frame": "a young Indian college girl on her bed surrounded by thrown clothes, phone showing a farewell invite, evening light",
         "camera": "fast push-in on her face", "action": "she throws a plain kurti in the air and grabs her head",
         "text": "", "voice": "[frustrated] Farewell kal hai... aur kuch ready nahi!", "voice_style": "panicked, funny",
         "game": {"mission": {"title": "Farewell Look", "objectives": ["Blouse dhoondo", "Fitting karao", "Sabko impress karo"]}}},
        {"role": "build", "product": True, "seconds": 3, "character": True, "speaker": "character", "in_shop": True,
         "first_frame": "the boutique's helper at the counter holding up the blouse, warm shop light, fabrics behind",
         "camera": "slow push-in", "action": "she holds the blouse up and smiles at the camera",
         "text": "Boutique | Ek *Din* Mein", "voice": "[warmly] Tension mat lo... ye dekho!", "voice_style": "warm, confident",
         "game": {"intro": {"name": "Meera Didi", "tag": "LVL 99 · Fitting Boss"}}},
        {"role": "reveal", "product": True, "seconds": 3, "character": False, "speaker": "narrator",
         "first_frame": "extreme close-up of the blouse's embroidery under warm light",
         "camera": "macro slide across the embroidery", "action": "light glints across the threads",
         "text": "Haath ka *Kaam* | Har motif haath se", "voice": "[whispers] Haath ka kaam... har motif.", "voice_style": "intimate",
         "game": {"xp": "+100 DRIP"}},
        {"role": "cta", "product": True, "seconds": 3, "character": False, "speaker": "other", "cast": ["Riya"],
         "first_frame": "the college girl wearing the blouse at her farewell, friends turning to look, fairy lights",
         "camera": "slow dolly back", "action": "she turns and her friends cheer",
         "text": "", "voice": "[excited] Mission complete! Paschim Vihar aao.", "voice_style": "excited, proud",
         "game": {"complete": {"title": "Farewell Look", "objectives": ["Blouse dhoondo", "Fitting karao", "Sabko impress karo"]}}},
    ],
}


def _people(character: Optional[dict], cast: Optional[list]) -> tuple[str, str]:
    brand = (json.dumps({k: character.get(k) for k in ("name", "personality", "catchphrase", "role")},
                        ensure_ascii=False) if character else "none")
    others = (json.dumps([{k: m.get(k) for k in ("name", "role", "personality", "catchphrase")} for m in cast],
                         ensure_ascii=False) if cast else "none")
    return brand, others


TREND_KEYS = ("name", "kind", "when", "what_it_is", "why_it_spreads", "recipe", "example_hook", "caution")


def _section(body: str, tag: str, keep: bool) -> str:
    if keep:
        return body.replace(f"<!-- {tag} -->", "").replace(f"<!-- /{tag} -->", "")
    return body.split(f"<!-- {tag} -->", 1)[0] + body.split(f"<!-- /{tag} -->", 1)[-1]


def _prompt(shop: dict, topic: str, festival: Optional[str], n: int, seconds: int,
            character: Optional[dict] = None, cast: Optional[list] = None, fmt: str = "story",
            trend: Optional[dict] = None, moment: Optional[dict] = None) -> str:
    base = (REPO_ROOT / "prompts" / "story_mediator.md").read_text(encoding="utf-8")
    body = base.split("## Prompt", 1)[-1].split("## Output", 1)[0]
    body = _section(body, "game", fmt == "game")         # game cards only for game-format reels
    body = _section(body, "trend", bool(trend or moment))
    body = (body.replace("{{trend}}", json.dumps({k: trend.get(k) for k in TREND_KEYS}, ensure_ascii=False)
                         if trend else "none")
                .replace("{{moment}}", json.dumps({k: moment.get(k) for k in TREND_KEYS}, ensure_ascii=False)
                         if moment else "none"))
    brand, others = _people(character, cast)
    return (body.replace("{{shop}}", json.dumps({k: shop.get(k) for k in ("name", "category", "area", "memory",
                                                                          "language")}, ensure_ascii=False))
            .replace("{{topic}}", topic).replace("{{festival}}", festival or "none")
            .replace("{{character}}", brand).replace("{{cast}}", others)
            .replace("{{shop.language}}", shop.get("language") or "Hinglish").replace("{{shots}}", str(n)).replace("{{seconds}}", str(seconds)))


CRITIC_SCHEMA = {"type": "object", "properties": {
    "score": {"type": "number"}, "problems": {"type": "array", "items": {"type": "string"}}},
    "required": ["score", "problems"]}
PASS_SCORE = 7


def critique_story(providers, story: dict, shop: dict, topic: str) -> tuple[Optional[object], dict]:
    """A tough creative director (partner's plan) scores the script 1 to 10 and lists its problems.
    Returns (ProviderResult or None, {"score", "problems"}). Never raises."""
    base = (REPO_ROOT / "prompts" / "story_critic.md").read_text(encoding="utf-8")
    prompt = (base.split("## Prompt", 1)[-1].split("## Output", 1)[0]
              .replace("{{shop}}", json.dumps({k: shop.get(k) for k in ("name", "category", "area")}, ensure_ascii=False))
              .replace("{{topic}}", topic).replace("{{story}}", json.dumps(story, ensure_ascii=False)))
    try:
        r = providers.text.generate_json("story_critic", prompt, CRITIC_SCHEMA)
    except Exception as exc:
        print(f"[critic] skipped: {str(exc)[:200]}")
        return None, {"score": None, "problems": []}
    d = r.data if isinstance(r.data, dict) else {}
    return r, {"score": d.get("score"), "problems": [str(x) for x in d.get("problems") or []][:5]}


def _usable(data) -> bool:
    return isinstance(data, dict) and len(data.get("shots") or []) >= 3


def plan_story(providers, shop: dict, topic: str, festival: Optional[str] = None, n_shots: int = 7,
               seconds: int = 17, product_photo: Optional[bytes] = None, character: Optional[dict] = None,
               cast: Optional[list] = None, fmt: str = "story", critic: bool = True,
               trend: Optional[dict] = None, moment: Optional[dict] = None):
    """(story dict, [ProviderResult]). The product photo, if given, lets Gemini see what it is writing about.
    trend: a current trend from render/trends.py whose recipe the reel follows; moment: a festival, season or
    event (also from trends.py) the reel is set in. fmt="game": game cards (render/game.py). critic: one
    creative-director pass."""
    if trend and "game" in json.dumps(trend.get("recipe") or {}).lower():
        fmt = "game"
    prompt = _prompt(shop, topic, festival, n_shots, seconds, character, cast, fmt, trend, moment)
    images = [product_photo] if product_photo else None
    r = providers.text.generate_json("story_mediator", prompt, STORY_SCHEMA, images=images)
    ok = _usable(r.data)
    story = copy.deepcopy(r.data if ok else (GAME_FALLBACK if fmt == "game" else FALLBACK))
    results = [r]
    if critic and ok:
        # The critic only judges; the mediator, which knows every rule (cast, game cards, speakers), writes the
        # second draft from its notes. One rewrite at most.
        cr, review = critique_story(providers, story, shop, topic)
        results += [cr] if cr is not None else []
        review["rewritten"] = False
        if isinstance(review["score"], (int, float)) and review["score"] < PASS_SCORE and review["problems"]:
            notes = (f"\n\nA tough creative director scored your first draft {review['score']}/10.\nFirst draft: "
                     f"{json.dumps(story, ensure_ascii=False)}\nProblems: {'; '.join(review['problems'])}\n"
                     "Write a clearly better reel that fixes these problems while following every rule above.")
            r2 = providers.text.generate_json("story_mediator", prompt + notes, STORY_SCHEMA, images=images)
            results.append(r2)
            if _usable(r2.data):
                story, review["rewritten"] = copy.deepcopy(r2.data), True
        story["review"] = review
    story.setdefault("format", fmt)
    if trend:
        story.setdefault("trend", trend.get("name"))
        story["trend_id"], story["trend_sound"] = trend.get("id"), (trend.get("recipe") or {}).get("sound")
    if moment:
        story["moment"] = moment.get("name")
    return story, results


def _speaker(shot: dict, cast_ids: dict) -> str:
    sp = (shot.get("speaker") or "narrator").strip()
    if sp == "character":
        return "brand"
    if sp == "other":   # the first cast member in the frame speaks in their own voice
        for name in shot.get("cast") or []:
            if name.lower() in cast_ids:
                return cast_ids[name.lower()]
        return "narrator"
    return cast_ids.get(sp.lower(), "narrator")


def story_to_spec(story: dict, shop_id: str, product_asset_ids: list[str], reel_id: str = "story",
                  brand: Optional[str] = None, brand_local: Optional[str] = None,
                  festival: Optional[str] = None, voice: bool = True,
                  character: Optional[dict] = None, animate: str = "key", cast: Optional[list] = None,
                  interior_asset_id: Optional[str] = None, logo_asset_id: Optional[str] = None,
                  narrator_voice: Optional[str] = None) -> ReelSpec:
    """One AI scene per shot. Product shots are staged with the owner's photos (rotating through them)."""
    cast = cast or []
    cast_ids = {m["name"].lower(): m["id"] for m in cast if m.get("name") and m.get("id")}
    scenes = []
    k = 0
    talking = 0   # at most MAX_TALKING lip-synced shots, the cta always allowed (each needs paid video)
    for i, shot in enumerate(story["shots"][:8]):
        product = bool(shot.get("product")) and product_asset_ids
        src = {"ai_prompt": shot["first_frame"].rstrip(". ") + INDIA,
               "ai_motion": f"{shot.get('camera', '').strip()}; {shot.get('action', '').strip()}".strip("; ")}
        if i > 0 and shot.get("angle_of_previous"):   # same moment as the shot before, from another camera angle
            src["angle_of"], src["angle"] = f"s{i}", (shot.get("angle") or "close-up").strip()
        if character and shot.get("character"):
            src["with_character"] = True
            src["lip_sync"] = (shot.get("speaker") == "character" and bool(shot.get("voice")) and voice
                               and (talking < MAX_TALKING - 1 or shot.get("role") == "cta"))
            talking += bool(src["lip_sync"])
            if src["lip_sync"]:   # framing that lip sync needs (and the text sits in the lower third)
                src["ai_prompt"] = src["ai_prompt"].rstrip(". ") + SPEAKING
        # Paid video only where motion matters most (animate="key"): the hook, the reveal and talking shots.
        # The rest show their still with a slow zoom (free); the owner can tap "Video banao" on any of them.
        if animate == "key" and shot.get("role") not in VIDEO_ROLES and not src.get("lip_sync"):
            src["ai_use_still"] = True
        ids = [cast_ids[n.lower()] for n in shot.get("cast") or [] if n.lower() in cast_ids]
        if ids:
            src["cast_ids"] = ids[:2]
        if shot.get("in_shop") and interior_asset_id:
            src["in_shop"] = True
        if product:
            src.update(product_asset_id=product_asset_ids[k % len(product_asset_ids)], product_mode="staged")
            k += 1
        g = {key: val for key, val in (shot.get("game") or {}).items() if val}
        if g.get("intro") and not g["intro"].get("name"):
            g.pop("intro")
        scenes.append({
            "id": f"s{i + 1}", "type": "ai_shot",
            "duration_s": max(1.5, min(6.0, float(shot.get("seconds") or 2.5))),
            "transition": "cut" if i == 0 or shot.get("angle_of_previous") else
                          (shot.get("transition_in") or ROLE_TRANSITION.get(shot.get("role"), "whip_left")),
            # every shot uses the poster layers (kicker | headline | ribbon); the shop's tab only on the first and last
            "text": {"content": shot.get("text") or "", "position": "top", "style": "poster",
                     "scale": 1.25 if shot.get("role") in ("hook", "cta") else 1.1},
            "voice": {"line": (shot.get("voice") or None) if voice else None,
                      "style": shot.get("voice_style") or None, "speaker": _speaker(shot, cast_ids)},
            "source": src,
            "game": g or None,
        })
    return ReelSpec.model_validate({
        "id": reel_id, "shop_id": shop_id, "title": story.get("title", ""), "festival_id": festival,
        "text_style": "pop", "brand_name": brand, "brand_local": brand_local, "scenes": scenes,
        "music": {"mood": story.get("music_mood")}, "character": character, "cast": cast,
        "interior_asset_id": interior_asset_id, "logo_asset_id": logo_asset_id, "narrator_voice": narrator_voice,
    })
