# Worker

Python service that does all AI calls and all image and video work. Runs on a laptop for the demo.

## Setup

1. FFmpeg: nothing to install. The worker uses `ffmpeg` on PATH if present, otherwise the binary that comes with the `imageio-ffmpeg` package (it includes HarfBuzz, needed for Hindi text).
2. From the repo root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -r worker/requirements.txt
cp .env.example .env
```

3. Run:

```bash
cd worker
uvicorn main:app --reload --port 8000     # HTTP API for quick calls
python jobs.py                             # job runner (separate terminal); --once to empty the queue and stop
```

`GET http://localhost:8000/health` shows which providers are live and which are mocks.

## Job runner

`python jobs.py` takes queued rows from the `jobs` table and runs them (docs/contracts.md section 4).
- **Where jobs live:** Supabase when `SUPABASE_URL` and `SUPABASE_SECRET_KEY` are set; otherwise a local JSON store in `LOCAL_MEDIA_DIR/.localdb`.
- **Job types handled here:** `scene_ai_still`, `scene_render` and `reel_render`.
- **Money:** every paid call is checked against the shop's monthly limit first and logged in `costs` right after. Running out of budget fails the job without a retry. Other errors retry once.
- **Unwritten providers:** a live provider whose code isn't written yet (it raises `NotImplementedError`) falls back to its mock, so real keys in `.env` never break the pipeline.

## Try the video engine

```bash
cd worker
python scripts/demo_render.py --frames                     # sample photo and video are generated
python scripts/demo_render.py --photos ../shop/photos --videos ../shop/videos --music ../data/music/track.mp3
python scripts/demo_real_clips.py                          # reel through the job runner with real H3 Max Turbo clips (no spend)
python scripts/supabase_check.py                           # job runner against real Supabase, then cleans up (no spend)
python scripts/video_bakeoff.py estimate                   # video model test; `run` spends fal credit
python scripts/phone_media_check.py                        # awkward phone photos and videos (rotation, HDR, VFR...)
python -m pytest -q                                        # 17 tests, about 11 s, never call a paid API
```

It renders a 4-scene reel (AI shot, photo zoom, real clip, photo pan) with Hindi and Hinglish text and voice,
applies a smart-edit patch to one scene and re-renders only that scene, then makes a post with the product
cut out and pasted back. Output goes to `output/` (git-ignored). On a laptop: full reel about 13 s,
single-scene edit about 4 s.

## Mock mode

Any key left as `PLACEHOLDER` in `.env` makes that provider use `providers/mock.py`:

- text tasks return canned JSON in the right shape,
- images are solid-colour PNGs with a label,
- videos are made from the image with FFmpeg,
- speech-to-text returns a fixed Hinglish sentence,
- text-to-speech returns silence of a realistic length (about 14 characters a second).

So the whole pipeline runs without keys. Files go to `LOCAL_MEDIA_DIR` (default `./media`).

## Layout and owners

| Path | Owner | State |
| --- | --- | --- |
| `config.py` | shared | done |
| `models.py` | shared (change together) | done |
| `storage.py` | local + Supabase Storage (`STORAGE_BACKEND`) | done |
| `providers/base.py` | shared (change together) | done |
| `providers/mock.py` | shared | done |
| `providers/gemini.py`, `fal_video.py`, `sarvam.py` | partner | stubs |
| `ai/tasks.py` | partner | stubs that use mocks |
| `render/hashing.py`, `ffmpeg.py` | Shardul | done |
| `render/text_overlay.py` (Hindi via FFmpeg drawtext + HarfBuzz) | Shardul | done |
| `render/scene.py` (photo zoom/pan, real clip, AI shot, text, voice) | Shardul | done |
| `render/reel.py` (join, music ducking, single-scene re-render) | Shardul | done |
| `render/post.py` (cut-out, original product pasted back, text, logo) | Shardul | done |
| `scripts/demo_render.py`, `tests/` | Shardul | done |
| `jobs.py` | Shardul | done: scene_ai_still, scene_render, reel_render; Supabase or local store; cost guard |
| `main.py` | partner (endpoints), shared | skeleton |
