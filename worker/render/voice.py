"""Expressive voice-over: emotion at points inside a line, not one flat read. Owner: Shardul.

A voice line can carry inline emotion tags and a delivery style, written by the story planner:
    line  = "[sighs] Diwali aa gayi... aur abhi tak kuch ready nahi?"
    style = "tired and frustrated, a little dramatic"

Engines (VOICE_ENGINE in .env; tested 18 Dec 2026, every engine read the Hinglish word for word):
- gemini: Gemini 3.8 Flash TTS on fal, voice Kore. Tags are folded into a style instruction. $0.045 per 1,000
  characters (about Rs 1 a reel). Default when a fal key is set (chosen 18 Dec 2026: as good, and cheaper).
- elevenlabs: ElevenLabs Eleven v4 on fal. Reads the [tags] where they are (sighs, excited, whispers, laughs).
  $0.08 per 1,000 characters (about Rs 2 a reel).
  (Voice Leda added words that weren't in the script, which breaks captions, so it isn't used.)
- sarvam: Bulbul v4 (the partner's provider). Tags are removed; flatter delivery. Also the fallback.
Tags never reach the captions: spoken_text() strips them.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import requests

from config import USD_TO_INR, env, has_key
from providers import ProviderResult

from .ffmpeg import ffmpeg_bin

TAG = re.compile(r"\[[^\]]{1,30}\]")
ENGINES = {
    "elevenlabs": ("elevenlabs/tts/eleven-v4", 0.08),
    "gemini": ("google/gemini-3.8-flash-tts", 0.045),
}


def spoken_text(line: str) -> str:
    """The words actually spoken: tags removed, spaces tidied (for captions and word timings)."""
    return re.sub(r"\s{2,}", " ", TAG.sub(" ", line or "")).strip()


def engine() -> str:
    choice = (env("VOICE_ENGINE") or "").strip().lower()
    if choice in ENGINES and has_key("FAL_KEY"):
        return choice
    if choice == "sarvam" or not has_key("FAL_KEY"):
        return "sarvam"
    return "gemini"


def _to_wav(audio: bytes) -> bytes:
    """44.1 kHz stereo WAV, whatever the engine returned (MP3 or WAV)."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.bin", Path(tmp) / "out.wav"
        src.write_bytes(audio)
        subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(src), "-ar", "44100", "-ac", "2",
                        str(out)], check=True)
        return out.read_bytes()


def _fal(endpoint: str, body: dict) -> bytes:
    r = requests.post(f"https://fal.run/{endpoint}", headers={"Authorization": f"Key {env('FAL_KEY')}"},
                      json=body, timeout=180)
    if r.status_code >= 400:
        raise RuntimeError(f"{endpoint}: {r.status_code} {r.text[:300]}")
    url = (r.json().get("audio") or {}).get("url")
    if not url:
        raise RuntimeError(f"{endpoint}: no audio in the response")
    a = requests.get(url, timeout=60)
    a.raise_for_status()
    return a.content


# Gemini TTS voices for the cast (the narrator is Kore). Leda is left out: it added words in our test.
FEMALE_VOICES = ["Aoede", "Despina", "Callirrhoe", "Sulafat", "Autonoe", "Erinome"]
MALE_VOICES = ["Puck", "Charon", "Orus", "Fenrir"]


def synthesize(providers, line: str, style: Optional[str], language: str = "hi-IN", speaker: Optional[str] = None,
               pace: float = 1.0, voice_name: Optional[str] = None, who: Optional[str] = None) -> ProviderResult:
    """voice_name: the Gemini TTS voice for this speaker; who: a short description of the speaker for delivery."""
    """WAV bytes of the line, read with its emotion. Falls back to Sarvam if the expressive engine fails."""
    live_tts = getattr(providers.tts, "_live", providers.tts)
    eng = "sarvam" if type(live_tts).__name__.startswith("Mock") else engine()   # mock mode (and tests): never paid
    words = spoken_text(line)
    if eng != "sarvam":
        endpoint, usd_per_1k = ENGINES[eng]
        try:
            if eng == "elevenlabs":
                text = line if not style or TAG.search(line) else f"[{style.split(',')[0].strip()}] {line}"
                audio = _fal(endpoint, {"text": text, "voice": env("ELEVENLABS_VOICE") or "Aria",
                                        "language_code": language.split("-")[0], "stability": 0.35})
                chars = len(text)
            else:
                tags = ", ".join(t.strip("[]") for t in TAG.findall(line))
                direction = "; ".join(x for x in (style, tags) if x)
                person = who or "Young woman from Delhi"
                audio = _fal(endpoint, {"prompt": words, "voice": voice_name or env("GEMINI_TTS_VOICE") or "Kore",
                                        "style_instructions": f"{person} speaking natural, lively "
                                                              f"Hinglish{', ' + direction if direction else ''}"})
                chars = len(words)
            return ProviderResult(data=_to_wav(audio), cost_inr=chars / 1000 * usd_per_1k * USD_TO_INR,
                                  model=endpoint, units=chars, provider="fal")
        except Exception as exc:   # keep the reel going with the plain voice
            print(f"[voice] {eng} failed, using Sarvam: {str(exc)[:200]}")
    return providers.tts.synthesize(words, language=language, speaker=speaker, pace=pace)
