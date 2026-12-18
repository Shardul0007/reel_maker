"""Sarvam speech-to-text (Saaras v4) and text-to-speech (Bulbul v4 Flash). Owner: partner.

Docs (checked 18 Dec 2026):
- STT: POST https://api.sarvam.ai/speech-to-text, multipart `file`, `model`, `language_code`, `mode`;
  header `api-subscription-key`. REST is for audio under about 30 s. Accepts WAV, MP3, OGG/OPUS, WebM, M4A...
- TTS: POST https://api.sarvam.ai/text-to-speech, JSON `text` (max 2,500 chars), `language_code`, `model`,
  `speaker`, `pace`, `speech_sample_rate`, `output_audio_codec`; response `audios`: list of base64 WAV.
Prices: Saaras ₹0.49 per minute; Bulbul v4 Flash ₹2 per 1,000 characters (v3 is ₹3).
Voice cloning needs the person's recorded consent; use stock voices for the demo.
"""
from __future__ import annotations

import base64
import io
import wave
from typing import Optional

import requests

from config import SARVAM_LANGUAGE, env

from .base import ProviderResult, SpeechToText, TextToSpeech

API = "https://api.sarvam.ai"
STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
TTS_DEFAULT_SPEAKER = "shubh_enhi_ads"    # Hinglish (code-mixed) stock voice; set SARVAM_TTS_SPEAKER to change
TTS_MAX_CHARS = 2500
TTS_RATE = 44100                          # matches the scene audio (AAC 44.1 kHz)

INR_PER_MINUTE_STT = 0.49
INR_PER_1000_CHARS_TTS = 2.0


def _headers() -> dict:
    return {"api-subscription-key": env("SARVAM_API_KEY") or ""}


def _check(resp: requests.Response, what: str) -> dict:
    if resp.status_code == 402:
        raise RuntimeError(f"Sarvam {what}: out of credit (402)")
    if resp.status_code >= 400:
        raise RuntimeError(f"Sarvam {what}: {resp.status_code} {resp.text[:300]}")
    return resp.json()


def _guess_audio(audio: bytes) -> tuple[str, str]:
    if audio[:4] == b"RIFF":
        return "audio.wav", "audio/wav"
    if audio[:4] == b"\x1a\x45\xdf\xa3":
        return "audio.webm", "audio/webm"
    if audio[:4] == b"OggS":
        return "audio.ogg", "audio/ogg"
    if audio[4:8] == b"ftyp":
        return "audio.m4a", "audio/mp4"
    if audio[:3] == b"ID3" or audio[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio.mp3", "audio/mpeg"
    return "audio.bin", "application/octet-stream"


def _audio_minutes(audio: bytes) -> float:
    """Length for the cost log. Exact for WAV; for other formats ask FFmpeg, else assume 30 s."""
    if audio[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(audio)) as w:
                return w.getnframes() / w.getframerate() / 60
        except (wave.Error, EOFError, ZeroDivisionError):
            pass   # odd WAV header: fall through to FFmpeg (the length is only for the cost log)
    try:
        import re
        import subprocess
        import tempfile

        from render.ffmpeg import ffmpeg_bin

        with tempfile.NamedTemporaryFile(suffix=_guess_audio(audio)[0]) as f:
            f.write(audio)
            f.flush()
            out = subprocess.run([ffmpeg_bin(), "-i", f.name], capture_output=True, text=True).stderr
        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
        if m:
            return (int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])) / 60
    except Exception:
        pass
    return 0.5


class SarvamSTT(SpeechToText):
    def __init__(self) -> None:
        self.key = env("SARVAM_API_KEY")

    def transcribe(self, audio, language=SARVAM_LANGUAGE) -> ProviderResult:
        name, mime = _guess_audio(audio)
        resp = requests.post(
            f"{API}/speech-to-text", headers=_headers(), timeout=90,
            files={"file": (name, audio, mime)},
            # codemix keeps English words in Roman script: Hinglish, as the owners speak
            data={"model": STT_MODEL, "language_code": language or "hi-IN", "mode": "codemix"},
        )
        body = _check(resp, "speech-to-text")
        minutes = _audio_minutes(audio)
        return ProviderResult(data=body.get("transcript", ""), cost_inr=minutes * INR_PER_MINUTE_STT,
                              model=STT_MODEL, units=round(minutes, 3), provider="sarvam")

    def word_times(self, audio, language=SARVAM_LANGUAGE) -> ProviderResult:
        """Word timings for spoken captions: Saaras v4 with timestamp_granularity=word.

        Sarvam returns `words: [{text, start, end}]` in seconds (start/end may be null for a word it could not
        time). Returns data=None if no words came back, so the engine spreads words over the speech instead.
        """
        name, mime = _guess_audio(audio)
        resp = requests.post(
            f"{API}/speech-to-text", headers=_headers(), timeout=90,
            files={"file": (name, audio, mime)},
            data={"model": STT_MODEL, "language_code": language or "hi-IN", "mode": "codemix",
                  "timestamp_granularity": "word"},
        )
        body = _check(resp, "speech-to-text (word timings)")
        words = []
        for w in body.get("words") or []:
            text = str(w.get("text") or "").strip()
            if not text:
                continue
            start, end = w.get("start"), w.get("end")
            words.append({"text": text, "start": float(start) if start is not None else None,
                          "end": float(end) if end is not None else None})
        minutes = _audio_minutes(audio)
        return ProviderResult(data=words or None, cost_inr=minutes * INR_PER_MINUTE_STT,
                              model=STT_MODEL, units=round(minutes, 3), provider="sarvam")


class SarvamTTS(TextToSpeech):
    def __init__(self) -> None:
        self.key = env("SARVAM_API_KEY")
        configured = env("SARVAM_TTS_SPEAKER")
        self.speaker = configured if configured and configured.upper() != "PLACEHOLDER" else TTS_DEFAULT_SPEAKER

    def synthesize(self, text, language=SARVAM_LANGUAGE, speaker: Optional[str] = None, pace=1.0) -> ProviderResult:
        text = (text or "").strip()
        if not text:
            raise ValueError("TTS: empty text")
        text = text[:TTS_MAX_CHARS]
        resp = requests.post(
            f"{API}/text-to-speech", headers=_headers(), timeout=90,
            json={"text": text, "language_code": language or "hi-IN", "model": TTS_MODEL,
                  "speaker": speaker or self.speaker, "pace": max(0.5, min(2.0, float(pace or 1.0))),
                  "speech_sample_rate": TTS_RATE, "output_audio_codec": "wav"},
        )
        body = _check(resp, "text-to-speech")
        audios = body.get("audios") or []
        if not audios:
            raise RuntimeError("Sarvam text-to-speech: no audio in the response")
        wav = base64.b64decode(audios[0])
        return ProviderResult(data=wav, cost_inr=len(text) / 1000 * INR_PER_1000_CHARS_TTS,
                              model=TTS_MODEL, units=len(text), provider="sarvam")
