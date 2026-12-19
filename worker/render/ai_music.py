"""A fresh instrumental for each reel: Google Lyria 3 on fal ($0.04 per 30 s track, commercial use). Owner: Shardul.

The track is made from the reel's mood and story, without vocals (the Sarvam voice-over is the voice), saved as an
asset and set as spec.music.track; the engine levels it and lowers it under the voice. No fal key: nothing happens
(mock mode keeps working, the reel just has no music). Lyria 3 adds Google's SynthID watermark (inaudible).
"""
from __future__ import annotations

from typing import Optional

import requests

from config import env, has_key
from models import ReelSpec
from providers import ProviderResult
from storage import save_generated

MODEL = "fal-ai/lyria3"
USD_PER_TRACK = 0.04
MOODS = {
    "festive": "joyful Indian festive instrumental, dhol and tabla groove, shehnai and sitar melody, bright and celebratory",
    "upbeat": "upbeat modern Indian pop instrumental, punchy drums, catchy synth and flute hook, energetic",
    "calm": "elegant calm instrumental, soft piano and strings, gentle santoor, premium and warm",
    "romantic": "romantic Bollywood-style instrumental, soft strings, sitar and gentle percussion, warm",
    "devotional": "peaceful devotional instrumental, temple bells, bansuri flute and tanpura drone, serene",
    "lofi": "chill lo-fi hip hop instrumental with Indian flute and soft vinyl texture, relaxed",
}


def music_prompt(spec: ReelSpec, concept: str = "") -> str:
    mood = spec.music.mood if spec.music.mood in MOODS else "upbeat"
    about = f" for a short Instagram reel: {concept[:160]}" if concept else " for a short Instagram reel"
    return (f"{MOODS[mood]}{about}. Instrumental only, no vocals, no singing, no lyrics. Strong start in the first "
            "second, steady beat around 100 to 120 BPM, builds slightly and ends cleanly.")


def add_ai_music(spec: ReelSpec, concept: str = "", costs: Optional[list] = None) -> ReelSpec:
    """Generate and attach a track if the owner hasn't chosen music. Returns the (copied) spec.
    If Lyria fails (no fal balance, a timeout), the reel goes ahead without fresh music instead of failing."""
    out = spec.model_copy(deep=True)
    if out.music.track or not has_key("FAL_KEY"):
        return out
    try:
        return _generate(out, concept, costs)
    except Exception as exc:
        print(f"[music] no fresh track, continuing without: {str(exc)[:200]}")
        return out


def _generate(out: ReelSpec, concept: str, costs: Optional[list]) -> ReelSpec:
    resp = requests.post(f"https://fal.run/{MODEL}", timeout=180,
                         headers={"Authorization": f"Key {env('FAL_KEY')}"},
                         json={"prompt": music_prompt(out, concept)})
    if resp.status_code >= 400:
        raise RuntimeError(f"Lyria 3: {resp.status_code} {resp.text[:300]}")
    url = (resp.json().get("audio") or {}).get("url")
    if not url:
        raise RuntimeError("Lyria 3: no audio in the response")
    audio = requests.get(url, timeout=60)
    audio.raise_for_status()
    out.music.track = save_generated(out.shop_id, audio.content, "mp3")
    out.music.volume, out.music.duck = 0.22, True
    if costs is not None:
        from config import USD_TO_INR
        costs.append(ProviderResult(data=None, cost_inr=USD_PER_TRACK * USD_TO_INR, model=MODEL, units=1,
                                    provider="fal"))
    return out
