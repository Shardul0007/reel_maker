"""Worker HTTP API for quick calls (docs/contracts.md section 5). Endpoints: partner.

    cd worker && uvicorn main:app --reload --port 8000

Every request needs the header X-Worker-Secret. Only the Next.js server calls this; never the browser.
Paid calls go through the job runner's CostGuard (monthly limit check + one `costs` row per call).
A shop over its limit gets HTTP 402 with detail starting "budget:".
"""
from __future__ import annotations

import hmac
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import storage
from ai import tasks
from budget import BudgetExceeded
from config import LOCAL_MEDIA_DIR, SARVAM_LANGUAGE, WORKER_SHARED_SECRET
from jobs import CostGuard, get_store
from models import ReelSpec
from providers import get_providers
from render.ffmpeg import wav_duration_bytes

app = FastAPI(title="reel_maker worker")
providers = get_providers()
store = get_store()


def check_secret(x_worker_secret: str = Header(default="")) -> None:
    if not hmac.compare_digest(x_worker_secret.encode(), (WORKER_SHARED_SECRET or "").encode()):
        raise HTTPException(status_code=401, detail="bad worker secret")


def _guard(shop_id: str) -> CostGuard:
    return CostGuard(providers, store, shop_id, None)


def _shop(shop_id: str) -> dict:
    rows = store.select("shops", id=shop_id)
    if not rows:
        raise HTTPException(status_code=404, detail="shop not found")
    return rows[0]


def _asset_key(shop_id: str, asset_id: str) -> str:
    rows = store.select("assets", id=asset_id)
    if rows:
        if rows[0].get("shop_id") != shop_id:
            raise HTTPException(status_code=404, detail="asset not found")
        return rows[0]["storage_key"]
    try:
        return storage.find_key(shop_id, asset_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="asset not found") from None


def _save(shop_id: str, data: bytes, ext: str, kind: str, **extra) -> str:
    asset_id = storage.save_generated(shop_id, data, ext)
    key = storage.generated_key(shop_id, asset_id, ext)
    store.insert("assets", {"id": asset_id, "shop_id": shop_id, "kind": kind, "storage_key": key,
                            "mime": storage.mime_for(key), **extra})
    return asset_id


@app.exception_handler(BudgetExceeded)
def _budget(_, exc: BudgetExceeded):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=402, content={"detail": f"budget: {exc}"})


@app.get("/health")
def health() -> dict:
    return {"ok": True, "providers": providers.status(), "store": type(store).__name__,
            "storage": "supabase" if storage.USE_SUPABASE else "local"}


class VoiceNoteIn(BaseModel):
    shop_id: str
    audio_asset_id: str
    context: str = "setup"


class SmartEditIn(BaseModel):
    reel_id: str
    scene_id: str
    instruction: str


class CaptionIn(BaseModel):
    shop_id: str
    post_id: str


class TTSPreviewIn(BaseModel):
    shop_id: str
    text: str
    speaker: Optional[str] = None


@app.post("/ai/voice-note", dependencies=[Depends(check_secret)])
def voice_note(body: VoiceNoteIn) -> dict:
    """Owner's voice note -> transcript -> 'Maine samjha: ...' summary -> summary read aloud."""
    shop = _shop(body.shop_id)
    g = _guard(body.shop_id)
    audio = storage.fetch_to_local(_asset_key(body.shop_id, body.audio_asset_id)).read_bytes()
    transcript = g.stt.transcribe(audio, language=SARVAM_LANGUAGE).data
    if not transcript.strip():
        raise HTTPException(status_code=422, detail="Kuch sunai nahi diya. Phir se bolein.")
    summary, _ = tasks.voice_summary(g, shop, transcript, body.context)
    wav = g.tts.synthesize(summary["spoken_summary"], language=SARVAM_LANGUAGE).data
    audio_id = _save(body.shop_id, wav, "wav", "summary_audio", duration_s=round(wav_duration_bytes(wav), 2))
    row = store.insert("voice_notes", {"shop_id": body.shop_id, "audio_asset_id": body.audio_asset_id,
                                       "transcript": transcript, "summary": summary["spoken_summary"],
                                       "summary_audio_asset_id": audio_id, "confirmed": False})
    return {"transcript": transcript, "summary": summary["spoken_summary"], "summary_audio_asset_id": audio_id,
            "voice_note_id": row["id"], "facts": summary["facts"], "questions": summary["questions"]}


@app.post("/ai/smart-edit", dependencies=[Depends(check_secret)])
def smart_edit(body: SmartEditIn) -> dict:
    rows = store.select("reels", id=body.reel_id)
    if not rows:
        raise HTTPException(status_code=404, detail="reel not found")
    reel = rows[0]
    spec = ReelSpec.model_validate({**reel["spec"], "id": body.reel_id, "shop_id": reel["shop_id"]})
    try:
        spec.scene(body.scene_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="scene not found") from None
    patch, _ = tasks.smart_edit(_guard(reel["shop_id"]), spec, body.scene_id, body.instruction)
    return patch.model_dump(mode="json")


@app.post("/ai/caption", dependencies=[Depends(check_secret)])
def caption(body: CaptionIn) -> dict:
    shop = _shop(body.shop_id)
    rows = store.select("posts", id=body.post_id)
    if not rows or rows[0]["shop_id"] != body.shop_id:
        raise HTTPException(status_code=404, detail="post not found")
    post = rows[0]
    text = post.get("text") or {}
    offer = text.get("offer") if text.get("owner_confirmed_offer") else None
    item = {"headline": text.get("headline"),
            "product": ((shop.get("memory") or {}).get("products") or [{}])[0].get("type")}
    data, _ = tasks.caption(_guard(body.shop_id), shop, item, confirmed_offer=offer)
    store.update("posts", {"id": body.post_id}, {"caption": data["caption"], "hashtags": data["hashtags"]})
    return data


@app.post("/tts/preview", dependencies=[Depends(check_secret)])
def tts_preview(body: TTSPreviewIn) -> dict:
    _shop(body.shop_id)
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="empty text")
    wav = _guard(body.shop_id).tts.synthesize(body.text, language=SARVAM_LANGUAGE, speaker=body.speaker).data
    duration = round(wav_duration_bytes(wav), 2)
    audio_id = _save(body.shop_id, wav, "wav", "voice", duration_s=duration)
    return {"audio_asset_id": audio_id, "duration_s": duration}


@app.get("/media/{key:path}", dependencies=[Depends(check_secret)])
def media(key: str):
    """Local storage mode only: the app's server streams files from here (Supabase mode uses signed URLs)."""
    if not key.startswith("shops/") or ".." in key.split("/"):
        raise HTTPException(status_code=404, detail="not found")
    try:
        path = storage.fetch_to_local(key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    if not path.exists() or LOCAL_MEDIA_DIR.resolve() not in path.resolve().parents:
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(path, media_type=storage.mime_for(key))
