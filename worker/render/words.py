"""When each caption word is spoken, for spoken-word captions. Owner: Shardul.

Sarvam's voice model (Bulbul) returns audio only, no timings. So for each voice line we:
1. ask speech-to-text for word timings on our own audio (Sarvam Saaras v4, timestamp_granularity=word,
   about ₹0.03 per 3 s line), once per audio file, cached next to the media;
2. map those timings onto the words we show (the transcript may spell words differently, so we map by
   position in the sentence rather than by exact text);
3. if timings aren't available (mock mode, an error), we find where speech starts and ends in the audio
   (FFmpeg silencedetect, free) and spread the words over that span by length.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from config import LOCAL_MEDIA_DIR
from providers import ProviderResult, Providers

from .ffmpeg import media_duration, run
from .text_overlay import visual_len

_SIL_START = re.compile(r"silence_start:\s*([\d.]+)")
_SIL_END = re.compile(r"silence_end:\s*([\d.]+)")


def speech_span(audio: Path) -> tuple[float, float]:
    """(first sound, last sound) in seconds, ignoring silence at the ends."""
    total = media_duration(audio)
    log = run(["-i", str(audio), "-af", "silencedetect=noise=-35dB:d=0.12", "-f", "null", "-"])
    starts = [float(x) for x in _SIL_START.findall(log)]
    ends = [float(x) for x in _SIL_END.findall(log)]
    begin = ends[0] if starts and starts[0] <= 0.02 and ends else 0.0
    finish = starts[-1] if starts and (not ends or starts[-1] > ends[-1]) else total
    if finish - begin < 0.3:  # all silence (mock voice) or a click: use the whole file
        return 0.0, total
    return begin, finish


def _weights(words: list[str]) -> list[float]:
    return [max(2, visual_len(w)) + 2 for w in words]


def spread(words: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Words spread over [start, end] by length."""
    w = _weights(words)
    total, t, out = sum(w) or 1, start, []
    for x in w:
        d = (end - start) * x / total
        out.append((t, t + d))
        t += d
    return out


def map_timings(words: list[str], timed: list[dict]) -> Optional[list[tuple[float, float]]]:
    """Put each shown word at the matching place in the speech-to-text timeline."""
    timed = [t for t in timed if t.get("start") is not None and t.get("end") is not None]
    if not words or not timed:
        return None
    if len(timed) == len(words):
        return [(float(t["start"]), float(t["end"])) for t in timed]
    # Different word counts: map by position. Our word i sits at fraction f of the sentence (by length);
    # find the same fraction in the transcript's timeline and interpolate.
    tw = _weights([t["text"] for t in timed])
    ttot, acc, marks = sum(tw), 0.0, []
    for x, t in zip(tw, timed):
        marks.append((acc / ttot, float(t["start"]), float(t["end"])))
        acc += x

    def time_at(f: float) -> float:
        for k, (frac, s, e) in enumerate(marks):
            nxt = marks[k + 1][0] if k + 1 < len(marks) else 1.0
            if f <= nxt or k == len(marks) - 1:
                span = max(1e-6, nxt - frac)
                return s + (e - s) * min(1.0, max(0.0, (f - frac) / span))
        return marks[-1][2]

    ow = _weights(words)
    otot, acc, out = sum(ow), 0.0, []
    for x in ow:
        a, b = time_at(acc / otot), time_at((acc + x) / otot)
        out.append((a, max(b, a + 0.08)))
        acc += x
    return out


def _cache(audio_id: str) -> Path:
    d = LOCAL_MEDIA_DIR / ".cache" / "words"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{audio_id}.json"


def word_timings(words: list[str], audio: Path, audio_id: str, providers: Providers,
                 costs: list[ProviderResult], language: str = "hi-IN") -> list[tuple[float, float]]:
    """Start and end of each shown word in the voice audio."""
    cache = _cache(audio_id)
    timed = None
    if cache.exists():
        timed = json.loads(cache.read_text(encoding="utf-8"))
    else:
        try:
            r = providers.stt.word_times(audio.read_bytes(), language)
            if r.cost_inr:
                costs.append(r)
            timed = r.data
        except Exception as exc:  # timings are nice to have; never fail a render over them
            print(f"word timings unavailable ({type(exc).__name__}): spreading words over the speech")
        if timed:  # only real timings are cached, so they are fetched once the Sarvam code exists
            cache.write_text(json.dumps(timed, ensure_ascii=False), encoding="utf-8")
    mapped = map_timings(words, timed or [])
    if mapped:
        return mapped
    start, end = speech_span(audio)
    return spread(words, start, end)
