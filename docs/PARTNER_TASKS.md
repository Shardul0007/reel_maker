# Partner: start here

Hi! This file is your task list. Shardul builds the video engine; you own **APIs, AI and the app**. Your Claude Code should read `CLAUDE.md` first, then this file, then `docs/contracts.md`.

## Where things stand (17 Dec 2026)

- `main`: docs, contracts, database schema, festival and trend data, prompt drafts, worker skeleton with **mock providers** (everything runs without keys).
- Branch `shardul/video-engine` (not merged yet): Shardul's finished video engine: Hindi text overlays, scene rendering, reel joining with music, single-scene re-render, posts with the original product pasted back. It will be merged into `main` later. **Do not edit `worker/render/` or `worker/jobs.py`**: those are Shardul's.
- Your parts are stubs marked `TODO(partner)` in the code (list below).

## How to work

- Branches: `partner/<topic>` (for example `partner/providers`), pull requests into `main`.
- Never commit `.env`. Send keys to Shardul privately, never through git.
- Don't change `worker/models.py`, `worker/providers/base.py`, `docs/contracts.md` or `db/schema.sql` without agreeing with Shardul first.
- Keep mock mode working: if a key is missing or `PLACEHOLDER`, the provider must fall back to its mock (already handled in `worker/providers/__init__.py`).

## Your checklist

### Day 1: accounts and setup

- [ ] Google AI Studio: create an API key; add billing to the project (about ₹500) so Nano Banana 3 works. Indian cards: turn on international and online transactions. Set a ₹500 budget alert.
- [ ] fal.ai: sign up, add $10 credit, create a key. Model: https://fal.ai/models/fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video ($0.19 per 6 s).
- [ ] Sarvam: sign up, add about ₹200, create a key; pick a stock Hindi voice for `SARVAM_TTS_SPEAKER`.
- [ ] Supabase: create a project; run `db/schema.sql` in the SQL editor.
- [ ] Cloudflare R2: create bucket `reel-maker-media` and an API token.
- [ ] Copy `.env.example` to `.env` and fill in everything.
- [ ] Next.js app shell in `app/` (command and screen list in `app/README.md`) with upload to R2 via presigned URLs.

Done when: `GET http://localhost:8000/health` shows your providers as `live`, and a photo uploaded from the app lands in R2.

### Day 2: voice in and out

- [ ] `worker/providers/sarvam.py`: `SarvamSTT.transcribe` and `SarvamTTS.synthesize` (returns WAV bytes and cost in rupees).
- [ ] `worker/ai/tasks.py`: `voice_summary` using `prompts/voice_summary.md`.
- [ ] `worker/main.py`: `POST /ai/voice-note` (transcribe → summarise → read back with TTS).
- [ ] App: voice note recorder, summary screen with play button, Sahi hai / Badlo buttons.
- [ ] `ai/tasks.py`: `shop_memory` using `prompts/shop_memory.md` (Gemini reads photos and videos).

Done when: the owner speaks, hears "Maine samjha: …" back, and taps Sahi hai.

### Day 3: images and ideas

- [ ] `worker/providers/gemini.py`: `GeminiText.generate_json` (JSON output with schema) and `NanoBanana3.generate_background` (1K, aspect 4:5 or 9:16, thinking minimal).
- [ ] `ai/tasks.py`: `weekly_ideas` (the mediator: festivals in the next 14 days for the shop's region from `data/festivals.json`, active templates from `data/trend_templates.json`, `prompts/ideas_mediator.md`) and `caption`.
- [ ] App: ideas board and post screen.

Done when: the ideas board shows 5 post ideas and 2 reel ideas tied to festivals, and a post can be generated.

### Day 4: video

- [ ] `worker/providers/fal_video.py`: `HailuoVideo.image_to_video` (check argument names on the model page; clips take 1 to 2 minutes).
- [ ] `ai/tasks.py`: `reel_script` using `prompts/reel_script.md` (output must parse as `models.Scene`).
- [ ] App: reel plan screen with scene cards (type, text, voice line, preview frame or AI still), reorder, add, delete, Render.

Done when: a 4-scene reel renders end to end from the app.

### Day 5: smart edit

- [ ] `ai/tasks.py`: `smart_edit` using `prompts/smart_edit.md` (returns a patch with only the allowed fields).
- [ ] `worker/main.py`: `POST /ai/smart-edit`.
- [ ] App: scene editor plus smart edit box (type or hold to speak); show the change and its cost before applying.

Done when: typing "text bada karo" re-renders only that scene.

### Day 6 and 7

- [ ] App: "My content" list with posted tick, download and share.
- [ ] Run everything on the test shop; make demo posts; fix bugs.
- [ ] Verify the festival dates marked `"verify": true` in `data/festivals.json`; add next week's trend templates.

## Every `TODO(partner)` in the code

| File | What to build |
| --- | --- |
| `worker/providers/gemini.py` | `GeminiText.generate_json`, `NanoBanana3.generate_background` |
| `worker/providers/fal_video.py` | `HailuoVideo.image_to_video` |
| `worker/providers/sarvam.py` | `SarvamSTT.transcribe`, `SarvamTTS.synthesize` |
| `worker/ai/tasks.py` | `shop_memory`, `voice_summary`, `weekly_ideas`, `caption`, `reel_script`, `smart_edit` |
| `worker/main.py` | `/ai/voice-note`, `/ai/smart-edit`, `/ai/caption`, `/tts/preview` |
| `worker/storage.py` | R2 upload, download and lookup of `assets.storage_key` |
| `app/` | The whole Next.js app (`app/README.md`) |

Each provider returns `ProviderResult(data, cost_inr, model, units, provider)`; prices are in the file headers and `docs/models-and-costs.md`.

## Talk to Shardul when

1. Day 1: you both agree the reel/scene shapes in `worker/models.py`.
2. Day 2: real Sarvam voice works (he checks timing with real audio).
3. Day 3: real Nano Banana 3 backgrounds work (he checks posts).
4. Day 4: real Hailuo clips work and `reel_script` output fits the scene format.
5. Day 5: the smart edit patch matches what the renderer expects.
