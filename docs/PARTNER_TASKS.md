# Partner: start here

Hi! This file is your task list. Shardul builds the video engine; you own **APIs, AI and the app**. Your Claude Code should read `CLAUDE.md` first, then this file, then `docs/contracts.md`.

## Where things stand (18 Dec 2026)

- `main`: docs, contracts, database schema, festival and trend data, prompt drafts, worker skeleton with **mock providers** (everything runs without keys).
- Branch `shardul/video-engine` (not merged yet): Shardul's finished video engine: Hindi text overlays, scene rendering, reel joining with music, single-scene re-render, posts with the original product pasted back. It will be merged into `main` later. **Do not edit `worker/render/` or `worker/jobs.py`**: those are Shardul's.
- Your parts are stubs marked `TODO(partner)` in the code (list below).

## Partner status (18 Dec 2026, branch `partner/build`)

- **Done and tested in mock mode + live Supabase:** all providers, all AI tasks, `worker/ai_jobs.py` (shop_memory, ideas_generate, post_generate, reel_plan), worker endpoints, Supabase Storage (replaces R2), and the whole app (`app/README.md`). An end-to-end run through the app's API (upload → voice note → memory → ideas → post → reel plan → AI still → render → smart edit → re-render of one scene → undo) passed against the live Supabase project with mock AI.
- **Checked live (18 Dec 2026, about ₹10.6 in all):** Gemini text (voice summary, ideas, smart edit), Supabase tables and Storage, Sarvam Bulbul v4 Flash TTS (`shubh_enhi_ads`, 4.4 s line in 1.1 s, ₹0.15) and Saaras v4 STT (exact transcript, ₹0.04), Nano Banana 3 9:16 still (7.8 s, ₹3.37), H3 Max Turbo 480P 3 s clip from that still (13 s, ₹6.90).
- **Your .env:** `FAL_VIDEO_MODEL` must be `minimax/h3-max-turbo/image-to-video` (an old Hailuo value makes every AI clip fail). MiniMax H3 (fallback) needs at least 5 s; the provider asks for that and the engine trims.
- **Merged Shardul's styles and talking captions (18 Dec 2026):** `SarvamSTT.word_times` done (Saaras v4, `timestamp_granularity=word`, returns `[{text, start, end}]`; not yet called live); `reel_plan` now asks Gemini for `text_style` + `style_reason` and falls back to `render/styles.choose_style`; prompts use the `*word*` / `kicker | headline` markup and the hook rule; AI-written `[[...]]` stickers are stripped at plan time and any sticker in a smart edit needs owner confirmation; **P4b style picker done** (reel screen, AI pick first as "AI ka sujhav", `reel_render` with `text_style`).
- **For Shardul:** (1) On Linux the default font has no Latin letters, so English text renders as boxes; `FONT_FILE=/usr/share/fonts/truetype/freefont/FreeSansBold.ttf` fixes it on Ubuntu, but a bundled font in `fonts/` (both scripts) would fix it everywhere. With FreeSans the space between two Hindi words is dropped ("नया लुक" → "नयालुक"). (2) `scene_ai_still` sends the scene's `ai_prompt` as is; the still template in `prompts/background.md` ("Vertical 9:16 photo: …, no faces, no text") is not applied yet. (3) `jobs.run_job` takes `shop_id` from the job row or payload; the app always sets `jobs.shop_id`.

## Current work split (18 Dec 2026)

**Read this section first.** It replaces the day-by-day plan below wherever they differ.

### Key status (18 Dec 2026)

| Service | In Shardul's `.env` | Notes |
| --- | --- | --- |
| Gemini text + Nano Banana 3 | working | `gemini-nano-banana-3` is on the key (checked) |
| fal (video) | working | About $9 left after the $1 model test. Set `FAL_VIDEO_MODEL=minimax/h3-max-turbo/image-to-video` |
| Sarvam | key set | `SARVAM_TTS_SPEAKER` is still `PLACEHOLDER`: pick a stock Hindi voice |
| Supabase | working | Tables created from `db/schema.sql`; the job runner passed a live check (`scripts/supabase_check.py`) |
| File storage | Supabase Storage | Replaced Cloudflare R2 on 18 Dec 2026 (R2 would not take an Indian card). `STORAGE_BACKEND=supabase`, bucket `reel-maker-media` (private) |
| Pika | none | Optional (P5) |

### Video model: decided

**H3 Max Turbo on fal** (`minimax/h3-max-turbo/image-to-video`, 768p, $0.04 per second, about 25 s per clip). **MiniMax H3** (`minimax/h3/image-to-video`) is the fallback; Hailuo is dropped. The test and the numbers are in `docs/video-model-test.md`.

### Contract changes: done (18 Dec 2026, agreed by Shardul)

1. `VideoAI.image_to_video(image, prompt, duration_s: float = 5.0)`. It asks for the scene's own length (2 to 15 s, decimals allowed), not 6 or 10.
2. `SceneSource.ai_use_still: bool = False`. When true, the AI scene is the still with a slow zoom, which costs nothing. Smart edit may change it (`source.ai_use_still` is in `DEMO_EDIT_FIELDS`).

`docs/contracts.md` is updated. Build against these.

### Partner: do these, in this order

**P1. Video provider (`worker/providers/fal_video.py`, `FalVideo.image_to_video`).**
- Copy the working request from `fal_submit` and `fal_wait` in `worker/scripts/video_bakeoff.py` (branch `shardul/video-engine`; standard library only):
  - POST `https://queue.fal.run/{model}` with header `Authorization: Key {FAL_KEY}`;
  - body: `prompt`, `image_url` (a `data:image/png;base64,...` URI), `duration` (float), `resolution` (`FAL_VIDEO_RESOLUTION`, default `768P`), `prompt_expansion_mode: "disabled"`;
  - poll `status_url` every 5 s until `COMPLETED`, then GET `response_url` and download `video.url`.
- Retry once on `FAL_VIDEO_FALLBACK_MODEL` if Turbo errors or takes more than 4 minutes.
- Return `ProviderResult(data=mp4_bytes, cost_inr=USD_PER_SECOND[model][res] * duration_s * USD_TO_INR, model=<model used>, units=duration_s, provider="fal")`.
- Remove the temporary mock fallback at the bottom of the method once it works.
- Done when: a 3-second test clip comes back from a still at `480P` (costs $0.075), and `GET /health` shows video as `live`.

**P2. Sarvam and Gemini providers** (`sarvam.py`, `gemini.py`), if not done yet. The checklist is in "Day 2" and "Day 3" below. Set `SARVAM_TTS_SPEAKER`. The video engine needs real TTS to time scenes.
- Also `SarvamSTT.word_times(audio)` (new optional method in `providers/base.py`, 18 Dec 2026): POST `https://api.sarvam.ai/speech-to-text` with `model=saaras:v4`, `mode=transcribe`, `language_code`, `timestamp_granularity=word`, the WAV as `file`. Return `ProviderResult(data=response["words"], cost_inr=minutes * INR_PER_MINUTE_STT)`. Docs: docs.sarvam.ai, "Word-Level Timestamps". This makes the "Talking captions" style land exactly on each spoken word (Bulbul itself gives no timings). Until then the engine spreads words over the speech, so nothing breaks.

**P3. Prompts for AI scenes.**
- `prompts/reel_script.md`: at most 2 `ai_shot` scenes per reel, 3 to 6 s each. `ai_prompt` describes a mood scene: never the product, no people, no text.
- `prompts/background.md`, motion section: one gentle line per clip, for example "Slow camera push-in. Diya flames flicker softly. Everything else stays still and unchanged. No people appear."

**P4. App: AI scene card** (reel plan screen).
- Show the Nano Banana 3 still first (about ₹3; job `scene_ai_still`).
- Two buttons:
  - "Video banao (about ₹19, about 30 s)": queues `scene_render`;
  - "Photo hi theek hai (free)": sets `source.ai_use_still = true`, then queues `scene_render`.
- Show the job status while it runs. One redo, then it counts against `FREE_REDOS_PER_ITEM`.

**P4b. App: style picker** (reel preview screen).
- Read `data/styles.json`: show each style's `name_hi` / `name`, `looks_like`, `best_for` and the preview image `data/styles/<id>.jpg` (copy them into `app/public/styles/`).
- Put the reel's current `text_style` (the AI's suggestion) first, marked "AI ka sujhav".
- On tap: insert a `reel_render` job with `payload: {reel_id, text_style: "<id>"}`. It takes about 5 s and costs nothing (only text is redrawn). Show the new reel when the job is done.
- Owner can still edit each scene's text as before (smart edit); the style applies to the whole reel.

**P5. Uploads to Supabase Storage** (replaces R2). `worker/storage.py`: `put`, `fetch_to_local` and `public_url` in Supabase mode, and app uploads with signed upload URLs. Keep the local mode working.

**P6 (optional). Pika test.** Add `PIKA_API_KEY` and run `python scripts/video_bakeoff.py run --models pika` from `worker/` ($0.20). Switch only if it clearly beats Turbo.

### Shardul (branch `shardul/video-engine`; S1 to S3 done 18 Dec 2026)

- [x] **S1.** Ask for the scene's exact clip length; trim the extra, drop the clip audio, scale to 1080x1920.
- [x] **S2.** Render `ai_use_still` scenes as the still with a slow zoom. Fall back to it automatically after 2 failed video calls.
- [x] **S3.** Job runner for `scene_ai_still`, `scene_render` and `reel_render`:
  - reads and writes Supabase (`jobs`, `reels`, `assets`, `costs`) when `SUPABASE_URL` is set;
  - uses a local file queue otherwise;
  - checks the shop's monthly limit before every paid call.
- [ ] **S4.** A real reel with the real Turbo clips: renders (`scripts/demo_real_clips.py`). Live Supabase run passed. Still to do: a run with real Sarvam voice (after P2). Then a pull request to merge the engine into `main` (partner reviews).

Notes for the partner from S3:
- **How to run:** `python jobs.py --once` empties the queue and stops; `python jobs.py` keeps polling.
- **Unwritten providers:** a live provider that still raises `NotImplementedError` falls back to its mock. So your providers can land one at a time.
- **Budget errors:** a job that fails with `error` starting `budget:` means the shop hit its monthly limit. Show the owner a message; don't retry.

### How the two halves meet

- **The app:**
  - inserts a `jobs` row (`type`, `payload: {reel_id, scene_id}`, `status: queued`);
  - watches `jobs.status` and `result`, then reads `reels.spec` and `reels.final_asset_id`.
- **The worker:** writes the scene `render`, the asset rows, `reels.final_asset_id`, `reel_versions`, and one `costs` row per paid call.
- **Shapes:** `docs/contracts.md` sections 1, 2 and 4. If you need a field that isn't there, ask first.

### Text markup for prompts (new, 18 Dec 2026, from Shardul)

The reel engine now has proper display fonts (Baloo 2, Rozha One, Mukta), animated text and an offer sticker.
For P3 (prompts), please have Gemini write scene text with this markup. Details: `docs/contracts.md` section 2.

- `*word*` = the one key word to highlight, for example `इस *दिवाली* चमकिए`
- `kicker | headline` = small label above the big line, for example `नया | *दिवाली* कलेक्शन`
- `[[20% OFF]]` = offer sticker; only owner-confirmed offers (set `needs_owner_confirmation`)
- Scene 1 is the hook: a question or a bold claim, at most 6 words, no shop name or logo first
- `text_style`: the AI picks one per reel in `reel_plan` (and a one-line reason for the app). Ids and what each
  looks like: `data/styles.json`. In short: `pop` = bold headline that pops in (default); `karaoke` = "talking
  captions", the voice-over shown word by word as it is spoken, with the headline on top (pick it when most scenes
  have a voice line); `festive` = gold festival look; `box` = text on white labels; `clean` = small and calm
  (jewellers, cafes, salons). The owner can switch it later (P4b).

## How to work

- Branches: `partner/<topic>` (for example `partner/providers`), pull requests into `main`.
- Never commit `.env`. Send keys to Shardul privately, never through git.
- Don't change `worker/models.py`, `worker/providers/base.py`, `docs/contracts.md` or `db/schema.sql` without agreeing with Shardul first.
- Keep mock mode working: if a key is missing or `PLACEHOLDER`, the provider must fall back to its mock (already handled in `worker/providers/__init__.py`).

## Your checklist

### Day 1: accounts and setup

- [ ] Google AI Studio: create an API key; add billing to the project (about ₹500) so Nano Banana 3 works. Indian cards: turn on international and online transactions. Set a ₹500 budget alert.
- [ ] fal.ai: sign up, add $10 credit, create a key. Model: H3 Max Turbo, https://fal.ai/models/minimax/h3-max-turbo/image-to-video ($0.04 per second at 768p).
- [ ] Sarvam: sign up, add about ₹200, create a key; pick a stock Hindi voice for `SARVAM_TTS_SPEAKER`.
- [x] Supabase: create a project; run `db/schema.sql` in the SQL editor.
- [x] ~~Cloudflare R2~~ Supabase Storage: private bucket `reel-maker-media` (the worker creates it: `storage.ensure_bucket()`).
- [ ] Copy `.env.example` to `.env` and fill in everything.
- [x] Next.js app shell in `app/` (command and screen list in `app/README.md`) with upload to Supabase Storage via signed upload URLs.

Done when: `GET http://localhost:8000/health` shows your providers as `live`, and a photo uploaded from the app lands in the storage bucket.

### Day 2: voice in and out

- [x] `worker/providers/sarvam.py`: `SarvamSTT.transcribe` and `SarvamTTS.synthesize` (returns WAV bytes and cost in rupees). Saaras v4, Bulbul v4 Flash; checked live 18 Dec 2026.
- [x] `worker/ai/tasks.py`: `voice_summary` using `prompts/voice_summary.md`.
- [x] `worker/main.py`: `POST /ai/voice-note` (transcribe → summarise → read back with TTS).
- [x] App: voice note recorder, summary screen with play button, Sahi hai / Badlo buttons.
- [x] `ai/tasks.py`: `shop_memory` using `prompts/shop_memory.md` (Gemini reads photos and videos). Photos shrunk to 1024 px, videos to 360p/10 fps/30 s before upload; **live check with real photos pending**.

Done when: the owner speaks, hears "Maine samjha: …" back, and taps Sahi hai.

### Day 3: images and ideas

- [x] `worker/providers/gemini.py`: `GeminiText.generate_json` (JSON output with schema) and `NanoBanana3.generate_background` (1K, aspect 4:5 or 9:16, thinking minimal). Both checked live 18 Dec 2026.
- [x] `ai/tasks.py`: `weekly_ideas` (the mediator: festivals in the next 14 days for the shop's region from `data/festivals.json`, active templates from `data/trend_templates.json`, `prompts/ideas_mediator.md`) and `caption`.
- [x] App: ideas board and post screen.

Done when: the ideas board shows 5 post ideas and 2 reel ideas tied to festivals, and a post can be generated.

### Day 4: video

- [x] `worker/providers/fal_video.py`: `FalVideo.image_to_video` (see "Video work split" above). Checked live 18 Dec 2026: 480P 3 s clip in 13 s ($0.075).
- [x] `ai/tasks.py`: `reel_script` using `prompts/reel_script.md` (output must parse as `models.Scene`).
- [x] App: reel plan screen with scene cards (type, text, voice line, preview frame or AI still), reorder, add, delete, Render.

Done when: a 4-scene reel renders end to end from the app.

### Day 5: smart edit

- [x] `ai/tasks.py`: `smart_edit` using `prompts/smart_edit.md` (returns a patch with only the allowed fields).
- [x] `worker/main.py`: `POST /ai/smart-edit`.
- [x] App: scene editor plus smart edit box (type or hold to speak); show the change and its cost before applying.

Done when: typing "text bada karo" re-renders only that scene.

### Day 6 and 7

- [x] App: "My content" list with posted tick, download and share.
- [ ] Run everything on the test shop; make demo posts; fix bugs.
- [ ] Verify the festival dates marked `"verify": true` in `data/festivals.json`; add next week's trend templates.

## Every `TODO(partner)` in the code

| File | What to build |
| --- | --- |
| `worker/providers/gemini.py` | `GeminiText.generate_json`, `NanoBanana3.generate_background` |
| `worker/providers/fal_video.py` | `FalVideo.image_to_video` (H3 Max Turbo, fallback MiniMax H3) |
| `worker/providers/sarvam.py` | `SarvamSTT.transcribe`, `SarvamTTS.synthesize` |
| `worker/ai/tasks.py` | `shop_memory`, `voice_summary`, `weekly_ideas`, `caption`, `reel_script`, `smart_edit` |
| `worker/main.py` | `/ai/voice-note`, `/ai/smart-edit`, `/ai/caption`, `/tts/preview` |
| `worker/storage.py` | Supabase Storage upload, download and lookup of `assets.storage_key` |
| `app/` | The whole Next.js app (`app/README.md`) |

Each provider returns `ProviderResult(data, cost_inr, model, units, provider)`; prices are in the file headers and `docs/models-and-costs.md`.

## Talk to Shardul when

1. Day 1: you both agree the reel/scene shapes in `worker/models.py`.
2. Day 2: real Sarvam voice works (he checks timing with real audio).
3. Day 3: real Nano Banana 3 backgrounds work (he checks posts).
4. Day 4: real H3 Max Turbo clips work and `reel_script` output fits the scene format.
5. Day 5: the smart edit patch matches what the renderer expects.
