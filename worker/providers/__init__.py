"""Pick live providers when keys are set, mocks otherwise."""
from __future__ import annotations

from dataclasses import dataclass

from config import has_key

from .base import ImageAI, ProviderResult, SpeechToText, TextAI, TextToSpeech, VideoAI
from .mock import MockImage, MockSTT, MockText, MockTTS, MockVideo


@dataclass
class Providers:
    text: TextAI
    image: ImageAI
    video: VideoAI
    stt: SpeechToText
    tts: TextToSpeech

    def status(self) -> dict:
        return {name: ("mock" if type(p).__name__.startswith("Mock") else "live")
                for name, p in vars(self).items()}


def get_providers() -> Providers:
    if has_key("GEMINI_API_KEY"):
        from .gemini import GeminiText, NanoBanana3
        text, image = GeminiText(), NanoBanana3()
    else:
        text, image = MockText(), MockImage()

    if has_key("FAL_KEY"):
        from .fal_video import HailuoVideo
        video = HailuoVideo()
    else:
        video = MockVideo()

    if has_key("SARVAM_API_KEY"):
        from .sarvam import SarvamSTT, SarvamTTS
        stt, tts = SarvamSTT(), SarvamTTS()
    else:
        stt, tts = MockSTT(), MockTTS()

    return Providers(text=text, image=image, video=video, stt=stt, tts=tts)


__all__ = ["Providers", "ProviderResult", "get_providers"]
