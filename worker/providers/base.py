"""Provider interfaces (docs/contracts.md section 6). Change only together."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class ProviderResult:
    data: Any
    cost_inr: float
    model: str
    units: float = 1.0          # images, seconds, characters or minutes, for the costs table
    provider: str = "mock"      # google, fal, sarvam, mock


class TextAI(ABC):
    @abstractmethod
    def generate_json(
        self,
        task: str,
        prompt: str,
        schema: dict,
        images: Optional[list[bytes]] = None,
        videos: Optional[list[bytes]] = None,
    ) -> ProviderResult:
        """Return ProviderResult(data=dict matching schema)."""


class ImageAI(ABC):
    @abstractmethod
    def generate_background(
        self, prompt: str, reference: Optional[bytes] = None, aspect: str = "4:5"
    ) -> ProviderResult:
        """Return ProviderResult(data=PNG bytes at 1K). aspect: "4:5" posts, "9:16" reel stills."""


class VideoAI(ABC):
    @abstractmethod
    def image_to_video(self, image: bytes, prompt: str, duration_s: float = 5.0) -> ProviderResult:
        """Return ProviderResult(data=MP4 bytes). Input is a 9:16 still without the product.

        duration_s: the scene's own length in seconds (2 to 15, decimals allowed). The clip may run a
        little longer; the engine trims it and drops the clip's own audio.
        """


class SpeechToText(ABC):
    @abstractmethod
    def transcribe(self, audio: bytes, language: str = "hi-IN") -> ProviderResult:
        """Return ProviderResult(data=str transcript)."""

    def word_times(self, audio: bytes, language: str = "hi-IN") -> ProviderResult:
        """Word timings for spoken-word captions (added 18 Dec 2026; optional).

        Return ProviderResult(data=[{"text": str, "start": float|None, "end": float|None}, ...]) in speaking
        order, or data=None when not available. Sarvam: speech-to-text with model saaras:v4 and
        timestamp_granularity=word (docs.sarvam.ai, "Word-Level Timestamps"). The engine calls it once per voice
        line, on our own Bulbul audio, and caches the result.
        """
        raise NotImplementedError


class TextToSpeech(ABC):
    @abstractmethod
    def synthesize(
        self, text: str, language: str = "hi-IN", speaker: Optional[str] = None, pace: float = 1.0
    ) -> ProviderResult:
        """Return ProviderResult(data=WAV bytes)."""
