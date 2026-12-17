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
python jobs.py                             # job runner (separate terminal)
```

`GET http://localhost:8000/health` shows which providers are live and which are mocks.

## Try the video engine

```bash
cd worker
python scripts/demo_render.py --frames                     # sample photo and video are generated
python scripts/demo_render.py --photos ../shop/photos --videos ../shop/videos --music ../data/music/track.mp3
python -m pytest -q                                        # 8 tests, about 5 s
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
| `storage.py` | local part done; R2 part: partner | partial |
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
| `jobs.py` | Shardul | skeleton |
| `main.py` | partner (endpoints), shared | skeleton |
