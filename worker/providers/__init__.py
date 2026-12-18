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
        return {name: ("mock" if type(p).__name__.startswith("Mock") or getattr(p, "is_mock", False) else "live")
                for name, p in vars(self).items()}


class _UntilImplemented:
    """A live provider whose code isn't written yet falls back to its mock (golden rule 7).

    Once the live method stops raising NotImplementedError, it is used and this wrapper does nothing.
    """

    def __init__(self, live, mock) -> None:
        self._live, self._mock, self._warned = live, mock, False

    def __getattr__(self, name):
        live_attr, mock_attr = getattr(self._live, name), getattr(self._mock, name)
        if not callable(live_attr):
            return live_attr

        def call(*args, **kwargs):
            try:
                return live_attr(*args, **kwargs)
            except NotImplementedError:
                if not self._warned:
                    print(f"{type(self._live).__name__} not implemented yet: using its mock")
                    self._warned = True
                return mock_attr(*args, **kwargs)
        return call

    @property
    def is_mock(self) -> bool:
        return self._warned


def get_providers() -> Providers:
    if has_key("GEMINI_API_KEY"):
        from .gemini import GeminiText, NanoBanana3
        text, image = _UntilImplemented(GeminiText(), MockText()), _UntilImplemented(NanoBanana3(), MockImage())
    else:
        text, image = MockText(), MockImage()

    if has_key("FAL_KEY"):
        from .fal_video import FalVideo
        video = _UntilImplemented(FalVideo(), MockVideo())
    else:
        video = MockVideo()

    if has_key("SARVAM_API_KEY"):
        from .sarvam import SarvamSTT, SarvamTTS
        stt, tts = _UntilImplemented(SarvamSTT(), MockSTT()), _UntilImplemented(SarvamTTS(), MockTTS())
    else:
        stt, tts = MockSTT(), MockTTS()

    return Providers(text=text, image=image, video=video, stt=stt, tts=tts)


__all__ = ["Providers", "ProviderResult", "get_providers"]
