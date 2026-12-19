"""Expressive voice-over: emotion at points inside a line, not one flat read. Owner: Shardul.

A voice line can carry inline emotion tags and a delivery style, written by the story planner:
    line  = "[sighs] Diwali aa gayi... aur abhi tak kuch ready nahi?"
    style = "tired and frustrated, a little dramatic"

Engines (VOICE_ENGINE in .env; tested 18 Dec 2026, every engine read the Hinglish word for word):
- gemini: Gemini 3.8 Flash TTS, voice Kore (each cast member has their own voice). Tags are folded into a style
  instruction. Called on Google directly with the Gemini key (19 Dec 2026): $9 per 1M audio tokens, about
  $0.00225 per 10 s of speech (about Rs 0.4 a reel; doubles on 1 Jan 2027), and it needs no fal balance.
  fal's copy of the same model ($0.045 per 1,000 characters) is the second try. Default whenever a Gemini key
  is set (chosen 18 Dec 2026 as the cheaper of the two good voices).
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


GOOGLE_TTS = "gemini-3.8-flash-tts"
GOOGLE_USD_PER_M_IN, GOOGLE_USD_PER_M_AUDIO = 0.50, 9.00   # through 31 Dec 2026 (1.00 and 18.00 from 1 Jan 2027)


def engine() -> str:
    choice = (env("VOICE_ENGINE") or "").strip().lower()
    if choice == "sarvam":
        return "sarvam"
    if choice == "elevenlabs" and has_key("FAL_KEY"):
        return "elevenlabs"
    if has_key("GEMINI_API_KEY") or has_key("FAL_KEY"):
        return "gemini"
    return "sarvam"


def director_prompt(text: str, person: str, direction: str) -> str:
    """Gemini TTS prompt. Tested 19 Dec 2026: a plain "Say it like this: ..." instruction gets read aloud; this
    profile / notes / transcript layout makes it speak only the transcript, in the asked style."""
    return (f"# AUDIO PROFILE: {person}, talking to a friend in casual Hinglish\n## DIRECTOR'S NOTES\n"
            f"Style: {direction or 'warm and lively'}; natural and real, not an announcer.\n## TRANSCRIPT:\n{text}")


def _google_tts(text: str, voice: str, prompt: str) -> tuple[bytes, float]:
    """(WAV bytes, cost in INR) from Gemini TTS on Google. The model returns 24 kHz 16-bit mono PCM."""
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    resp = client.models.generate_content(
        model=env("GEMINI_TTS_MODEL") or GOOGLE_TTS,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
    pcm = None
    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else None) or []:
            if part.inline_data and part.inline_data.data:
                pcm = part.inline_data.data
                break
        if pcm:
            break
    if not pcm:
        raise RuntimeError(f"{GOOGLE_TTS}: no audio ({resp.candidates[0].finish_reason if resp.candidates else resp.prompt_feedback})")
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.pcm", Path(tmp) / "out.wav"
        src.write_bytes(pcm)
        subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                        "-i", str(src), "-ar", "44100", "-ac", "2", str(out)], check=True)
        wav = out.read_bytes()
    seconds = len(pcm) / 48000
    if seconds > 2.0 + len(text.split()) * 0.75:   # far too long for the words: it read something else too
        raise RuntimeError(f"{GOOGLE_TTS}: {seconds:.1f} s of audio for {len(text.split())} words")
    u = resp.usage_metadata
    tin = (getattr(u, "prompt_token_count", None) or len(text) // 3) if u else len(text) // 3
    tout = (getattr(u, "candidates_token_count", None) or 0) if u else 0
    tout = tout or int(len(pcm) / 48000 * 25)   # 25 audio tokens per second
    usd = tin * GOOGLE_USD_PER_M_IN / 1e6 + tout * GOOGLE_USD_PER_M_AUDIO / 1e6
    return wav, usd * USD_TO_INR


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
    """WAV bytes of the line, read with its emotion. Falls back to Sarvam if the expressive engine fails.
    voice_name: the Gemini TTS voice for this speaker; who: a short description of the speaker for delivery."""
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
                voice = voice_name or env("GEMINI_TTS_VOICE") or "Kore"
                instruction = (f"{person} speaking natural, lively Hinglish like a real person talking to a friend"
                               f"{', ' + direction if direction else ''}")
                if has_key("GEMINI_API_KEY"):
                    try:
                        wav, inr = _google_tts(words, voice, director_prompt(words, person, direction))
                        return ProviderResult(data=wav, cost_inr=inr, model=GOOGLE_TTS, units=len(words),
                                              provider="google")
                    except Exception as exc:
                        if not has_key("FAL_KEY"):
                            raise
                        print(f"[voice] Google TTS failed, trying fal: {str(exc)[:200]}")
                audio = _fal(endpoint, {"prompt": words, "voice": voice,
                                        "style_instructions": instruction})
                chars = len(words)
            return ProviderResult(data=_to_wav(audio), cost_inr=chars / 1000 * usd_per_1k * USD_TO_INR,
                                  model=endpoint, units=chars, provider="fal")
        except Exception as exc:   # keep the reel going with the plain voice
            print(f"[voice] {eng} failed, using Sarvam: {str(exc)[:200]}")
    return providers.tts.synthesize(words, language=language, speaker=speaker, pace=pace)
