"""What is trending right now where the shop is: reel formats, memes, editing styles, festivals and local events.
Owner: Shardul (feeds the story planner; the partner's ideas screen lists them).

    trends, costs = fetch_trends(area="Paschim Vihar, West Delhi", city="Delhi")      # once a day per area
    picks = rank_trends(trends, shop)                                                 # best fits for this shop
    story, r = plan_story(providers, shop, topic, trend=picks[0])                     # a reel in that trend

Step 1, search: Gemini with Google Search grounding finds what is spreading on Instagram Reels and YouTube Shorts
in the city and in India over the last 2 to 3 weeks, plus festivals, seasons and local events in the next 3 weeks.
Step 2, recipe: a second call turns the findings into a recipe per trend (hook, shot pattern, on-screen text,
voice, pacing, sound, look) in terms our engine can make, so the reel follows the trend's real mechanics, not
just its name. Sources (URLs) are kept with each trend.
Cached per area per day (media/trends/), so a whole area shares one search. Grounding is free for the first 5,000
searches a month, then $14 per 1,000; the two calls cost well under Rs 1.
Mock mode (no Gemini key): a small built-in list, so the flow still runs.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Optional

from config import LOCAL_MEDIA_DIR, USD_TO_INR, env, has_key
from providers import ProviderResult

MODEL = "gemini-3.1-flash-lite"            # turns the notes into recipes
SEARCH_MODEL = "gemini-3.8-flash"          # searches (flash-lite often answered from memory without searching)
USD_PER_M_IN, USD_PER_M_OUT = 0.25, 1.50
SEARCH_USD_PER_M_IN, SEARCH_USD_PER_M_OUT = 0.75, 3.75   # through 31 Dec 2026 (1.50 and 7.50 from 1 Jan 2027)
# Google Search grounding: the first 5,000 searches a month are free (shared across Gemini 3+), then $14 per 1,000.
# One area a day is about 15 searches, so set TRENDS_USD_PER_SEARCH=0.014 only once past the free 5,000.
USD_PER_SEARCH = float(env("TRENDS_USD_PER_SEARCH") or 0)
CACHE_DAYS = 2

RECIPE = {"type": "object", "properties": {
    "hook": {"type": "string"}, "structure": {"type": "string"}, "on_screen_text": {"type": "string"},
    "voice": {"type": "string"}, "shot_seconds": {"type": "number"}, "sound": {"type": "string"},
    "look": {"type": "string"}}}
TREND = {"type": "object", "properties": {
    "name": {"type": "string"},
    "kind": {"type": "string", "enum": ["format", "meme", "edit_style", "audio", "festival", "season", "event"]},
    "where": {"type": "string"}, "when": {"type": "string"},
    "what_it_is": {"type": "string"}, "why_it_spreads": {"type": "string"},
    "recipe": RECIPE,
    "fits": {"type": "array", "items": {"type": "string"}},
    "example_hook": {"type": "string"}, "caution": {"type": "string"},
    "sources": {"type": "array", "items": {"type": "string"}}},
    "required": ["name", "kind", "what_it_is", "why_it_spreads", "recipe", "fits", "example_hook"]}
SCHEMA = {"type": "object", "properties": {"trends": {"type": "array", "maxItems": 14, "items": TREND}},
          "required": ["trends"]}

SEARCHES = [
    # 1. named viral formats and memes (news sites cover them: "viral trend", "internet is obsessed with")
    """Today is {date}. Use Google Search to find the NAMED viral trends on Instagram Reels and YouTube Shorts in
India in the last 3 weeks: specific meme formats, edit styles, text styles, audio trends and challenges that
millions are copying right now (the kind news sites cover as "viral trend", "internet is obsessed with",
"Gen Z trend"). Prefer ones that started or peaked in {city} or North India, but include any India-wide one.
For EACH trend give: its name as people call it, when it started, what the viewer sees second by second, the exact
on-screen text style (fonts, playful respellings, captions), the audio or voice, the cut speed, a famous example
(creator or brand) and why people share it. Do NOT give generic marketing advice ("post consistently", "use
storytelling", "year-end recap"): only concrete, named, current trends. Aim for 6 to 10.""",
    # 2. brand moment marketing: how brands rode the trends
    """Today is {date}. Use Google Search to find how Indian brands and small businesses jumped on viral moments
in the last 3 weeks (moment marketing): which trend, meme, film, match, launch or news moment each rode, and what
their reel or post looked like (format, text, voice, joke). Name the brand, the moment and the date. Then list the
moments still fresh enough to use this week. Concrete and current only.""",
    # 3. festivals, seasons and events where the shop is
    """Today is {date}. Use Google Search to list, with dates, for {city} and especially near {area}: festivals and
cultural days, wedding-season dates, sales and shopping moments, school and college events, big cricket or sports
matches, film releases, and local events (melas, fairs, concerts, markets) in the next 3 weeks. One line each with
the date and why people care.""",
]

STRUCTURE_PROMPT = """Turn these research notes into a list of the most useful NAMED, CURRENT trends, moments and events (skip generic
marketing advice), for a small {category}-type shop in {area} to make a reel from this week. Keep only what is real and current in the notes. For each trend write a RECIPE in terms of
what our video engine can make: AI-generated shots (first frame plus camera move), on-screen text (we draw it, any
style: big poster text, word-by-word captions, label boxes, game-style mission cards and popups, playful
respellings), a voice-over or character lines (Hinglish, with emotion), shot length in seconds, sound (we make our
own music and effects; name a trending audio only as a suggestion the owner can add on Instagram), and the visual look.
`fits`: shop types it suits (boutique, jeweller, sweet shop, cafe, salon, any). `sources`: URLs from the notes.
Rules:
- Give 8 to 14 entries: at least 5 named viral formats, memes or edit styles, at least 2 brand moment-marketing
  moments, and at least 3 festivals, seasons or local events (kind festival, season or event) with their dates.
- We copy a trend's MECHANIC (structure, timing, text style, joke), never someone else's character, artwork, song,
  brand or trademark. If a meme is built on a character or image someone owns (a cartoon, a mascot, a film still),
  the recipe recreates the joke with the shop's own people, and `caution` says so.
- Prices and discounts come only from the shop owner: a recipe never invents an offer; it says "the owner's offer,
  if any".
- `caution`: anything else to avoid (a sensitive topic, a trend that is already fading).

Answer with JSON only, in this shape (one object per trend, up to 14):
{{"trends": [{{"name": "...", "kind": "format | meme | edit_style | audio | festival | season | event",
  "where": "Delhi | India | ...", "when": "dates or 'now'", "what_it_is": "what the viewer sees, second by second",
  "why_it_spreads": "...", "recipe": {{"hook": "...", "structure": "shot by shot pattern", "on_screen_text": "...",
  "voice": "...", "shot_seconds": 2.0, "sound": "...", "look": "..."}}, "fits": ["boutique", "any"],
  "example_hook": "a Hinglish hook line", "caution": "...", "sources": ["https://..."]}}]}}

Research notes:
{notes}

Source list:
{sources}"""

FALLBACK = [
    {"name": "Everyday life as a game mission", "kind": "format", "where": "India", "when": "ongoing",
     "what_it_is": "A small daily problem shown as a video-game mission: a mission card, a hero intro, +XP popups, "
                   "mission complete.", "why_it_spreads": "People see their own street and friends as game heroes.",
     "recipe": {"hook": "the problem as a NEW MISSION card in the first second",
                "structure": "mission card, hero intro freeze, the shop as the power-up, +XP on the product, mission complete",
                "on_screen_text": "game cards (render/game.py)", "voice": "dramatic narrator, funny",
                "shot_seconds": 2.2, "sound": "whoosh, coin and fanfare effects over an upbeat track",
                "look": "real, premium, warm"},
     "fits": ["any"], "example_hook": "Mission: farewell look, 24 ghante mein",
     "caution": "generic game words only; never a real game's name, logo or font", "sources": []},
    {"name": "Wedding season", "kind": "season", "where": "Delhi", "when": "November to February",
     "what_it_is": "Shaadi season: sangeet, haldi, mehendi and reception outfits and gifts.",
     "why_it_spreads": "Every family has a wedding to dress for; guests send outfit ideas to each other.",
     "recipe": {"hook": "a relatable shaadi panic line in the first second",
                "structure": "panic, the shop as the answer, detail close-ups, the look at the function, where to come",
                "on_screen_text": "big poster text with one yellow key word", "voice": "warm, excited narrator",
                "shot_seconds": 2.5, "sound": "dhol-led festive track", "look": "rich, warm, fairy lights"},
     "fits": ["boutique", "jeweller", "salon", "sweet shop"], "example_hook": "Shaadi 10 din mein... aur outfit?",
     "caution": "", "sources": []},
]


def _cache_path(area: str, date: str):
    slug = re.sub(r"[^a-z0-9]+", "-", area.lower()).strip("-")[:60] or "area"
    return LOCAL_MEDIA_DIR / "trends" / slug / f"{date}.json"


def _cached(area: str, today: dt.date) -> Optional[list]:
    for back in range(CACHE_DAYS):
        p = _cache_path(area, (today - dt.timedelta(days=back)).isoformat())
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def _cost(resp, searches: int, rates: tuple = (USD_PER_M_IN, USD_PER_M_OUT)) -> float:
    u = getattr(resp, "usage_metadata", None)
    tin = (getattr(u, "prompt_token_count", 0) or 0) if u else 0
    tout = ((getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0)) if u else 0
    return (tin * rates[0] / 1e6 + tout * rates[1] / 1e6 + searches * USD_PER_SEARCH) * USD_TO_INR


def fetch_trends(area: str, city: str = "Delhi", country: str = "India", category: str = "local shop",
                 today: Optional[dt.date] = None, refresh: bool = False) -> tuple[list[dict], list[ProviderResult]]:
    """(trends, costs). Cached per area per day; refresh=True searches again."""
    today = today or dt.date.today()
    if not refresh:
        hit = _cached(area, today)
        if hit is not None:
            return hit, []
    if not has_key("GEMINI_API_KEY"):
        return [dict(t) for t in FALLBACK], []
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    model = env("TRENDS_MODEL") or MODEL
    search_model = env("TRENDS_SEARCH_MODEL") or SEARCH_MODEL

    from concurrent.futures import ThreadPoolExecutor

    def run(prompt: str):
        for attempt in (1, 2):   # one retry; a search that still fails is skipped, the others still count
            try:
                return client.models.generate_content(
                    model=search_model, contents=prompt.format(date=today.strftime("%d %B %Y"), area=area, city=city),
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)))
            except Exception as exc:
                print(f"[trends] search attempt {attempt} failed: {str(exc)[:160]}")
        return None

    with ThreadPoolExecutor(len(SEARCHES)) as pool:
        found = list(pool.map(run, SEARCHES))
    if not any(found):
        raise RuntimeError("trend search failed (no connection to Google?)")
    notes, sources, costs = [], [], []
    for title, search in zip(("Viral formats and memes", "Brand moment marketing", "Festivals and events"), found):
        if search is None:
            continue
        notes.append(f"## {title}\n{search.text or ''}")
        gm = search.candidates[0].grounding_metadata if search.candidates else None
        chunks = (getattr(gm, "grounding_chunks", None) or []) if gm else []
        sources += [f"{c.web.title}: {c.web.uri}" for c in chunks if getattr(c, "web", None)]
        queries = len((getattr(gm, "web_search_queries", None) or [])) if gm else 0
        costs.append(ProviderResult(data=None, cost_inr=_cost(search, queries, (SEARCH_USD_PER_M_IN, SEARCH_USD_PER_M_OUT)),
                                    model=f"{search_model}+search",
                                    units=queries, provider="google"))
    notes, sources = "\n\n".join(notes), sources[:60]

    trends, shape_cost = shape_trends(client, model, notes, sources, category, area)
    costs.append(shape_cost)
    for i, t in enumerate(trends):
        t["id"] = f"t{i + 1}"
        t["fetched"] = today.isoformat()
    p = _cache_path(area, today.isoformat())
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(trends, ensure_ascii=False, indent=2), encoding="utf-8")
    (p.parent / f"{today.isoformat()}_notes.md").write_text(notes + "\n\n## Sources\n" + "\n".join(sources),
                                                             encoding="utf-8")
    return trends, costs


def shape_trends(client, model: str, notes: str, sources: list[str], category: str, area: str):
    """(trends, ProviderResult): the research notes as recipes our engine can make."""
    from google.genai import types
    shaped = client.models.generate_content(
        model=model, contents=STRUCTURE_PROMPT.format(category=category, area=area, notes=notes[:20000],
                                                      sources="\n".join(sources)),
        # JSON mode without a schema: the full trend schema is too complex for Gemini's constrained decoding
        config=types.GenerateContentConfig(response_mime_type="application/json"))
    cost = ProviderResult(data=None, cost_inr=_cost(shaped, 0), model=model, units=1, provider="google")
    try:
        data = json.loads(shaped.text or "{}")
        trends = [x for x in (data.get("trends") if isinstance(data, dict) else data) or []
                  if isinstance(x, dict) and x.get("name") and isinstance(x.get("recipe"), dict)]
    except (json.JSONDecodeError, AttributeError):
        trends = []
    return (trends or [dict(t) for t in FALLBACK]), cost


KIND_ORDER = {"festival": 0, "event": 1, "season": 2, "format": 3, "meme": 3, "edit_style": 4, "audio": 5}


def rank_trends(trends: list[dict], shop: dict, n: int = 6) -> list[dict]:
    """Trends that fit this shop first (its category named in `fits`, then "any"), a mix of kinds."""
    cat = (shop.get("category") or "").lower()

    def fit(t: dict) -> int:
        fits = " ".join(t.get("fits") or []).lower()
        named = bool(cat) and any(w in fits for w in re.findall(r"[a-z]+", cat) if len(w) > 3)
        return 0 if named else (1 if "any" in fits or not fits else 2)

    ordered = sorted(trends, key=lambda t: (fit(t), KIND_ORDER.get(t.get("kind"), 6)))
    picked, kinds = [], {}
    for t in ordered:   # at most 2 of a kind, so the owner sees a festival, an event and formats
        k = t.get("kind")
        if fit(t) < 2 and kinds.get(k, 0) < 2:
            picked.append(t)
            kinds[k] = kinds.get(k, 0) + 1
    return picked[:n]
