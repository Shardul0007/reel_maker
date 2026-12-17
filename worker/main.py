"""Worker HTTP API for quick calls (docs/contracts.md section 5). Endpoints: partner."""
from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from config import WORKER_SHARED_SECRET
from providers import get_providers

app = FastAPI(title="reel_maker worker")
providers = get_providers()


def check_secret(x_worker_secret: str = Header(default="")) -> None:
    if x_worker_secret != WORKER_SHARED_SECRET:
        raise HTTPException(status_code=401, detail="bad worker secret")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "providers": providers.status()}


class VoiceNoteIn(BaseModel):
    shop_id: str
    audio_asset_id: str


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


@app.post("/ai/voice-note", dependencies=[Depends(check_secret)])
def voice_note(body: VoiceNoteIn) -> dict:
    # TODO(partner): load audio from storage -> providers.stt.transcribe -> ai.tasks.voice_summary
    #   -> providers.tts.synthesize(spoken_summary) -> save audio -> return contract shape.
    raise HTTPException(status_code=501, detail="not implemented yet")


@app.post("/ai/smart-edit", dependencies=[Depends(check_secret)])
def smart_edit(body: SmartEditIn) -> dict:
    # TODO(partner): load reel spec from Supabase -> ai.tasks.smart_edit -> return patch.model_dump()
    raise HTTPException(status_code=501, detail="not implemented yet")


@app.post("/ai/caption", dependencies=[Depends(check_secret)])
def caption(body: CaptionIn) -> dict:
    raise HTTPException(status_code=501, detail="not implemented yet")


@app.post("/tts/preview", dependencies=[Depends(check_secret)])
def tts_preview(body: TTSPreviewIn) -> dict:
    raise HTTPException(status_code=501, detail="not implemented yet")
