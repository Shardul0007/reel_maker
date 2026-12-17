"""Sarvam speech-to-text (Saaras) and text-to-speech (Bulbul v4). Owner: partner.

Docs and pricing: https://docs.sarvam.ai/api/getting-started/pricing
Prices (15 Dec 2026): Saaras ₹0.49 per minute; Bulbul v4 ₹2 per 1,000 characters.
Voice cloning needs the person's recorded consent; use stock voices for the demo.
"""
from __future__ import annotations

from typing import Optional

from config import SARVAM_LANGUAGE, env

from .base import ProviderResult, SpeechToText, TextToSpeech

INR_PER_MINUTE_STT = 0.49
INR_PER_1000_CHARS_TTS = 2.0


class SarvamSTT(SpeechToText):
    def __init__(self) -> None:
        self.key = env("SARVAM_API_KEY")

    def transcribe(self, audio, language=SARVAM_LANGUAGE) -> ProviderResult:
        # TODO(partner): call Sarvam speech-to-text (Saaras) with the audio file; return transcript text.
        #   cost_inr = minutes * INR_PER_MINUTE_STT
        raise NotImplementedError("SarvamSTT: partner to implement")


class SarvamTTS(TextToSpeech):
    def __init__(self) -> None:
        self.key = env("SARVAM_API_KEY")
        self.speaker = env("SARVAM_TTS_SPEAKER")

    def synthesize(self, text, language=SARVAM_LANGUAGE, speaker: Optional[str] = None, pace=1.0) -> ProviderResult:
        # TODO(partner): call Sarvam text-to-speech (Bulbul v4); return WAV bytes (decode base64 if needed).
        #   cost_inr = len(text) / 1000 * INR_PER_1000_CHARS_TTS
        raise NotImplementedError("SarvamTTS: partner to implement")
