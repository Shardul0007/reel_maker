"""Mock providers: same interfaces, no keys, no cost. Keep them working."""
from __future__ import annotations

import io
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw

from .base import ImageAI, ProviderResult, SpeechToText, TextAI, TextToSpeech, VideoAI

_SIZES = {"4:5": (896, 1120), "9:16": (768, 1344), "1:1": (1024, 1024)}

# Canned outputs per text task, in the shapes from prompts/*.md
_CANNED = {
    "shop_memory": {
        "summary_line": "Maine samjha: aap handwork blouses banati hain, turquoise, emerald aur red mein, premium feel ke saath.",
        "products": [{"type": "handwork blouse", "colours": ["turquoise", "emerald", "red"], "details": "zari and mirror work"}],
        "colours": ["turquoise", "emerald", "red", "gold"],
        "interior": "small bright shop, wooden shelves, warm lights",
        "style": ["premium", "traditional", "handcrafted"],
        "price_range": None,
        "best_clips": [],
        "best_photos": [],
        "audience_guess": "women 25 to 50 buying for weddings and festivals",
        "do_not_say": ["prices", "offers"],
    },
    "voice_summary": {
        "facts": [{"kind": "product", "value": "handwork blouses"}],
        "spoken_summary": "Maine samjha: aap handwork blouses banati hain aur Christmas ke liye naya collection dikhana chahti hain. Kya ye sahi hai?",
        "questions": [],
    },
    "caption": {
        "caption": "Is festive season, apne look mein thoda sparkle laaiye ✨\nHandwork blouses, Paschim Vihar mein.\nAaj hi visit karein!",
        "hashtags": ["#paschimvihar", "#westdelhi", "#delhiboutique", "#handworkblouse", "#blousedesign", "#festivewear", "#delhifashion", "#christmaslook"],
    },
    "ideas": {
        "posts": [
            {"title": "Christmas party look", "brief": "Red handwork blouse for Christmas parties", "festival_id": "christmas-2026",
             "product_asset_id": None, "background_idea": "warm fairy lights and a small Christmas tree", "headline": "Christmas Party Ready",
             "offer_suggestion": None},
            {"title": "New year, new look", "brief": "Sequin blouse for New Year's Eve", "festival_id": "new-year-2027",
             "product_asset_id": None, "background_idea": "gold confetti on a dark velvet table", "headline": "New Year, New Look",
             "offer_suggestion": "New Year offer (aap price batayein)"},
            {"title": "Handwork close-up", "brief": "Show the zari and mirror work up close", "festival_id": None,
             "product_asset_id": None, "background_idea": "soft cream silk drape", "headline": "Haath Ki Kaarigari",
             "offer_suggestion": None},
            {"title": "Gift for her", "brief": "A blouse as a Christmas gift", "festival_id": "christmas-2026",
             "product_asset_id": None, "background_idea": "gift boxes with red ribbon", "headline": "Gift Kijiye Style",
             "offer_suggestion": None},
            {"title": "Winter wedding season", "brief": "Emerald blouse for winter weddings", "festival_id": None,
             "product_asset_id": None, "background_idea": "marigold garlands and brass diyas", "headline": "Shaadi Season Special",
             "offer_suggestion": None},
        ],
        "reels": [
            {"title": "Christmas blouse showcase", "brief": "Festive mood, then the new collection", "festival_id": "christmas-2026",
             "template_id": "japanese-text", "offer_suggestion": None,
             "scenes": [
                 {"type": "ai_shot", "asset_id": None, "ai_prompt": "warm fairy lights and red decor in a cosy boutique corner",
                  "text": "Christmas is here", "voice_line": "Christmas aa gaya hai!", "duration_s": 3},
                 {"type": "photo_zoom", "asset_id": None, "text": "Handwork blouses", "voice_line": "Naye handwork blouses dekhiye", "duration_s": 3},
                 {"type": "real_clip", "asset_id": None, "start_s": 0, "end_s": 3, "text": "Paschim Vihar", "voice_line": None, "duration_s": 3},
                 {"type": "photo_zoom", "asset_id": None, "text": "Aaj hi aaiye", "voice_line": "Aaj hi visit karein.", "duration_s": 3},
             ]},
            {"title": "Kaarigari ka kamaal", "brief": "Craft story: hands at work, then the finished blouse", "festival_id": None,
             "template_id": "japanese-text", "offer_suggestion": None,
             "scenes": [
                 {"type": "real_clip", "asset_id": None, "start_s": 0, "end_s": 3, "text": "Har dhaaga", "voice_line": None, "duration_s": 3},
                 {"type": "photo_zoom", "asset_id": None, "text": "Haath ka kaam", "voice_line": "Har blouse haath se banta hai.", "duration_s": 3},
                 {"type": "photo_zoom", "asset_id": None, "text": "Aapke liye", "voice_line": None, "duration_s": 3},
             ]},
        ],
    },
    "reel_script": {
        "title": "Christmas Blouse Showcase",
        "scenes": [
            {"id": "s1", "type": "ai_shot", "source": {"ai_prompt": "warm fairy lights and red decor in a cosy boutique corner"},
             "text": {"content": "Christmas is here", "position": "top", "size": "l"}, "voice": {"line": "Christmas aa gaya hai!"},
             "duration_s": 3, "transition": "cut"},
            {"id": "s2", "type": "photo_zoom", "source": {"zoom": "in"},
             "text": {"content": "Handwork blouses", "position": "bottom", "size": "m"}, "voice": {"line": "Naye handwork blouses dekhiye"},
             "duration_s": 4, "transition": "cut"},
        ],
    },
    "smart_edit": {"scene_id": "s1", "changes": [{"field": "text.size", "value": "l"}],
                   "needs_owner_confirmation": False, "cost_estimate_inr": 0, "explanation": "Text bada kar diya."},
}


class MockText(TextAI):
    def generate_json(self, task, prompt, schema, images=None, videos=None) -> ProviderResult:
        data = _CANNED.get(task, {})
        return ProviderResult(data=data, cost_inr=0.0, model="mock-text")


class MockImage(ImageAI):
    def generate_background(self, prompt, reference=None, aspect="4:5") -> ProviderResult:
        w, h = _SIZES.get(aspect, _SIZES["4:5"])
        img = Image.new("RGB", (w, h), (176, 120, 96))
        draw = ImageDraw.Draw(img)
        draw.rectangle([40, 40, w - 40, h - 40], outline=(240, 220, 200), width=6)
        draw.text((60, 60), f"MOCK BACKGROUND {aspect}\n{prompt[:80]}", fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return ProviderResult(data=buf.getvalue(), cost_inr=0.0, model="mock-image")


class MockVideo(VideoAI):
    def image_to_video(self, image, prompt, duration_s=5.0) -> ProviderResult:
        from render.ffmpeg import ffmpeg_bin  # FFmpeg on PATH or from imageio-ffmpeg

        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "in.png", Path(tmp) / "out.mp4"
            src.write_bytes(image)
            subprocess.run(
                [ffmpeg_bin(), "-y", "-loop", "1", "-framerate", "30", "-i", str(src), "-t", str(duration_s),
                 "-vf", "scale=1536:2688:force_original_aspect_ratio=increase,crop=1536:2688,"
                        "zoompan=z='1+0.15*on/180':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=768x1344:fps=30",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
                check=True, capture_output=True,
            )
            return ProviderResult(data=out.read_bytes(), cost_inr=0.0, model="mock-video", units=duration_s)


class MockSTT(SpeechToText):
    def transcribe(self, audio, language="hi-IN") -> ProviderResult:
        text = "Main handwork blouses banati hoon, Christmas ke liye naya collection aaya hai."
        return ProviderResult(data=text, cost_inr=0.0, model="mock-stt")

    def word_times(self, audio, language="hi-IN") -> ProviderResult:
        return ProviderResult(data=None, cost_inr=0.0, model="mock-stt")   # engine spreads words over the speech


class MockTTS(TextToSpeech):
    def synthesize(self, text, language="hi-IN", speaker: Optional[str] = None, pace=1.0) -> ProviderResult:
        seconds = max(1.0, len(text) / (14.0 * pace))
        rate = 22050
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"\x00\x00" * int(rate * seconds))
        return ProviderResult(data=buf.getvalue(), cost_inr=0.0, model="mock-tts", units=len(text))
