"""Quick tips before the owner posts a reel. Free, instant, no AI. Owner: Shardul.

Based on docs/reel-recipe.md: a short hook in the first seconds, text people can read in time, text clear of
Instagram's buttons and caption, music that never drowns the voice, at most 2 AI shots.
Each tip: {"scene_id": str | None, "level": "fix" | "tip", "en": str, "hi": str, "field": str | None}.
The app can show them on the reel screen with a button that opens that scene's Customize panel.
"""
from __future__ import annotations

import re

from models import ReelSpec

from .captions import split_kicker, split_sticker
from .text_overlay import visual_len

WORDS_PER_SECOND = 3.0       # comfortable reading speed for short Hindi/English lines on a phone
SAFE_Y = (0.08, 0.78)        # below Instagram's top bar, above its caption and buttons
SAFE_X_MAX = 0.86            # left of the like / comment / share buttons


def _words(text: str) -> int:
    rest, _ = split_sticker(text)
    kicker, body = split_kicker(rest)
    return len(re.sub(r"[*|]", " ", f"{kicker or ''} {body}").split())


def reel_tips(spec: ReelSpec, shop_name: str = "") -> list[dict]:
    tips: list[dict] = []

    def add(scene_id, level, en, hi, field=None):
        tips.append({"scene_id": scene_id, "level": level, "en": en, "hi": hi, "field": field})

    if not spec.scenes:
        return tips
    first = spec.scenes[0]
    hook_words = _words(first.text.content)
    if hook_words == 0:
        add(first.id, "fix", "Add a hook on the first scene: a question or a bold line, 6 words or fewer.",
            "पहले सीन पर एक सवाल या दमदार लाइन लिखिए (6 शब्द तक).", "text.content")
    elif hook_words > 7:
        add(first.id, "tip", f"The opening line has {hook_words} words; 6 or fewer stops more people scrolling.",
            "पहली लाइन छोटी कीजिए, 6 शब्द तक.", "text.content")
    if shop_name and first.text.content.strip().lower().startswith(shop_name.strip().lower()):
        add(first.id, "tip", "Start with the product or a question, not the shop name; put the name at the end.",
            "शुरुआत दुकान के नाम से नहीं, सामान या सवाल से कीजिए.", "text.content")
    if first.final_duration() > 3.5:
        add(first.id, "tip", "Keep the first scene under 3.5 seconds; people decide in the first 1 to 3.",
            "पहला सीन 3.5 सेकंड से छोटा रखिए.", "duration_s")

    ai = [s for s in spec.scenes if s.type == "ai_shot" and not s.source.ai_use_still]
    if len(ai) > 2:
        add(ai[2].id, "fix", "More than 2 AI video shots: keep real shop footage as the star.",
            "2 से ज़्यादा AI वीडियो नहीं; असली दुकान दिखाइए.", "source.ai_use_still")

    for s in spec.scenes:
        n = _words(s.text.content)
        if s.voice.line and (s.text.style or spec.text_style) in ("karaoke",):
            pass                                      # spoken captions are paced by the voice
        elif n and n / max(s.final_duration(), 0.1) > WORDS_PER_SECOND:
            add(s.id, "tip", f"{n} words in {s.final_duration():.1f} s is hard to read; shorten the text or "
                             "lengthen the scene.", "इतने कम समय में पढ़ना मुश्किल है; लाइन छोटी कीजिए या सीन लंबा.",
                "text.content")
        if s.text.y is not None and not (SAFE_Y[0] <= s.text.y <= SAFE_Y[1]):
            add(s.id, "tip", "The text is where Instagram's caption or top bar will cover it; move it up or down a bit.",
                "यहाँ Instagram का कैप्शन/बटन टेक्स्ट ढक देगा; थोड़ा खिसकाइए.", "text.y")
        if s.text.x is not None and s.text.x > SAFE_X_MAX:
            add(s.id, "tip", "The text is under Instagram's like and share buttons; move it left.",
                "टेक्स्ट Instagram के बटन के नीचे है; बाईं ओर कीजिए.", "text.x")
        if visual_len(s.text.content) > 0 and s.text.color and s.text.outline_color == s.text.color \
                and not s.text.box_color:
            add(s.id, "tip", "Text and outline are the same colour, so the text may be hard to read.",
                "अक्षर और किनारे का रंग एक है; पढ़ना मुश्किल होगा.", "text.outline_color")

    voiced = any(s.voice.line for s in spec.scenes)
    if voiced and spec.music.track and (spec.music.volume > 0.4 or not spec.music.duck):
        add(None, "tip", "Music may cover the voice-over: lower its volume or turn on 'lower music when talking'.",
            "संगीत आवाज़ को दबा सकता है; आवाज़ कम कीजिए.", "music.volume")
    total = sum(s.final_duration() for s in spec.scenes)
    if total > 45:
        add(None, "tip", f"The reel is {total:.0f} s; most shop reels work best between 10 and 30 s.",
            "रील छोटी रखिए, 10 से 30 सेकंड.", None)
    return tips
