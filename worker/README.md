# Worker

Python service that does all AI calls and all image and video work. Runs on a laptop for the demo.

## Setup

1. Install FFmpeg and make sure `ffmpeg -version` works in a new terminal (Windows: `winget install Gyan.FFmpeg`).
2. From the repo root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -r worker/requirements.txt
playwright install chromium
cp .env.example .env
```

3. Run:

```bash
cd worker
uvicorn main:app --reload --port 8000     # HTTP API for quick calls
python jobs.py                             # job runner (separate terminal)
```

`GET http://localhost:8000/health` shows which providers are live and which are mocks.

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
| `render/hashing.py` | Shardul | done |
| `render/scene.py`, `reel.py`, `post.py`, `text_overlay.py` | Shardul | stubs |
| `jobs.py` | Shardul | skeleton |
| `main.py` | partner (endpoints), shared | skeleton |
