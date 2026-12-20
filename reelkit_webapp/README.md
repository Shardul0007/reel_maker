# reelkit

Story-directed Instagram reels from product photos, rendered in Python.

```
owner photos + shop brief
      │
      ▼
 Story director (Gemini)  ──► storyboard.json   (story, how many frames, what each shows,
      │                                           camera, text, effects, transitions)
      ▼
 Frames, made by hand     ──► one image per scene   (you paste each prompt into the Gemini app
      │                                               and upload the image; no image API is called)
      ▼
 Render engine (Python)   ──► 1080x1920 MP4 + report + contact sheet
```

The director decides the number of frames: 3 for a quick detail reel, 8 to 10 for a real
story. The engine only executes the storyboard; it makes no creative decisions and calls no
model. Audio is not included yet.

## Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# FFmpeg must be on PATH:  sudo apt install ffmpeg   (or brew install ffmpeg)
python -m reelkit setup   # once: 99 MB depth model for 3D camera moves (runs locally, free)
cp .env.example .env      # then add GEMINI_FREE_KEY (only needed for "Ask the director")
```

## Web app

```bash
uvicorn webapp.main:app --reload      # then open http://127.0.0.1:8000
```

1. **Brief and photos:** what the shop sells, the facts the director may claim, the owner's photos.
2. **Director:** ask Gemini for a storyboard, or load a storyboard JSON (no key needed). Regenerate,
   edit, accept.
3. **Shot list:** one card per scene, with the prompt to copy and the reference images to attach.
   Make the image in the Gemini app and drop it on the card. Each upload renders a new preview;
   frames you have not made yet are stand-ins. Text, timing, camera and transitions can be edited here.
4. **Final reel:** the 1080x1920 video, contact sheet, report and Instagram caption.

It is for one person on one computer: no login, no database, only for `127.0.0.1`. Everything is
in `projects/<project_id>/` (brief, photos, frames, every storyboard version, renders, `state.json`).
Replaced uploads stay as `frames/<scene_id>_prev.png`. When you accept a new story, uploads made for
other prompts move to `frames/old_v<n>/`.

## Command line (free: no API calls)

```bash
python -m reelkit validate examples/aaradhya/storyboard.json
python -m reelkit render --storyboard examples/aaradhya/storyboard.json \
    --photos examples/aaradhya/photos --out out/aaradhya.mp4 --preview      # 540x960, ~5 s
python -m reelkit render --storyboard examples/aaradhya/storyboard.json \
    --photos examples/aaradhya/photos --out out/aaradhya.mp4                # 1080x1920, ~22 s on 2 cores
```

Each render writes `out/aaradhya.mp4`, `out/aaradhya_sheet.jpg` (18 stills to check at a
glance) and `out/aaradhya_report.json` (timings, frames used, stand-ins).

## Use your own photos

1. Put the owner's photos in a folder, e.g. `shops/riya/photos/`. Each file becomes an id:
   `blouse_front.jpg` → `photo:blouse_front`. Add `logo.png` for the end card.
2. Write `shops/riya/brief.json` (see `examples/brief_example.json`).
3. Get a storyboard:
   - **Live director (free key):** set `GEMINI_FREE_KEY` and `GEMINI_TEXT_MODEL` in `.env`, then
     `python -m reelkit direct --brief shops/riya/brief.json --photos shops/riya/photos --out shops/riya/storyboard.json --live`
   - **By hand:** copy `examples/aaradhya/storyboard.json` and edit it.
4. Make the frames, in one of two modes:
   - `--mode mock` (default): each `nano_edit` / `nano_generate` frame becomes its first reference
     photo, so you can test the story and timing first.
   - `--mode manual --frames-dir my_frames/`: make the images yourself in the Gemini app, using
     each scene's `prompt`, and save them as `my_frames/<scene_id>.png`. Missing ones stay stand-ins.
5. Render: `python -m reelkit render --storyboard ... --photos ... --out reel.mp4 --mode manual --frames-dir my_frames/`

Or all at once: `python -m reelkit run --brief ... --photos ... --out reel.mp4 --live-director` (with stand-ins, to see the story)

## What the director can use

| Area | Options |
| --- | --- |
| Frame kinds | `nano_edit` (edit owner photo: product + background may change), `nano_generate` (new scene from references or earlier frames), `source` (photo as is, optional crop), `design` (drawn in code: `gobo_leaves`, `velvet`, `gradient`, `solid`) |
| Camera | `push_in`, `pull_out`, `pan_left/right/up/down`, `rotate_cw/ccw`, `push_rotate`, `orbit_left/right`, `static`; intensity, focus point, easing (`ramp` carries motion through cuts), handheld drift, `depth` (3D parallax) |
| Cuts | up to 4 jumps per scene to a closer view of the same image, so one image gives several shots |
| Text | `typewriter`, `chat` (speaker + typed reply), `word_pop`, `slide_up`, `fade`; `*accent*` and `**bold**` markup; Latin or Devanagari; auto scrim on busy backgrounds |
| Effects | `light_sweep`, `glints`, `particles`, `bokeh`, `light_leak`, `focus_pull`, `darken` |
| Transitions | `cut`, `crossfade`, `luma_wipe`, `zoom_blur`, `whip_left/right`, `flash`, `slide_up`, `dip` |
| Looks | `luxury`, `festive`, `minimal`, `editorial`, `playful` (grade + font pairing) |
| End card | Shop name, tagline, line, area, WhatsApp pill, CTA, logo |

Everything is validated by `reelkit/schema.py` before rendering: unknown fields, wrong
enums, out-of-range numbers, missing refs and bad durations are rejected.

## Library choices

| Job | Library | Why | Licence |
| --- | --- | --- | --- |
| Frame maths, camera, effects | NumPy, OpenCV | Fast uint8 ops, sub-pixel `warpAffine` (smooth Ken Burns, no zoompan shake) | BSD / Apache-2.0 |
| Text | skia-python (SkParagraph + HarfBuzz via ICU) | Sharp anti-aliased type and correct Hindi conjuncts and matras | BSD-3 |
| 3D motion from a still | Depth Anything V2 Small on onnxruntime | Measures depth locally, changes no pixels' content; optional | Apache-2.0 / MIT |
| Encoding | FFmpeg (libx264) via raw-frame pipe | One process, no temp files | LGPL/GPL build |
| Storyboard validation | Pydantic v2 | Strict schema, bounds, enums | MIT |
| Director | google-genai | Gemini text model only | Apache-2.0 |
| Web app | FastAPI, Uvicorn, Jinja2, python-multipart | Small local server, plain templates | MIT / BSD-3 / Apache-2.0 |
| Uploads | Pillow | Safe decoding, EXIF rotation | MIT-CMU |
| Fonts | Poppins, Playfair Display, Mukta, Baloo 2, Rozha One | Latin + Devanagari, luxury and festive looks | OFL |

Not used: MoviePy (slower than piping frames to FFmpeg), FFmpeg `zoompan` (jitter on slow zooms).
Later, if needed: Real-ESRGAN
x4plus (BSD-3) for upscaling small frames, ModernGL for GPU transitions.

## Costs and safety

- No image model is ever called; a test fails if that code comes back. You make the frames by hand.
- The only API calls are to the Gemini text model with `GEMINI_FREE_KEY`: the director, and one model
  listing when the web app starts, to check that `GEMINI_TEXT_MODEL` exists.
- Asking the director sends the brief and 512 px previews of the photos to Google.
- Keys live only in `.env` and stay on the server; never commit it.

## Layout

```
reelkit/
  schema.py            storyboard v1 (the contract between director and engine)
  depth.py             local depth map for 3D camera moves
  director/            prompt.md + Gemini client (mock / live) + review.py (anti-slideshow checks)
  frames.py            hand-made frames and stand-ins (mock / manual)
  shots.py             shot list: what to make by hand, in order
  pipeline.py          frames -> render -> report + contact sheet
  engine/
    timeline.py        scene clock, overlaps, encoder
    camera.py          eased push / pull / pan / roll / drift
    text.py            Skia word sprites, animations, scrim
    effects.py         grade presets, glints, sweep, particles, leak, bokeh, vignette, grain
    design.py          code-drawn backgrounds (leaf shadows, velvet, gradient)
    transitions.py     crossfade, luma wipe, zoom blur, whip, flash, slide, dip
    endcard.py         brand end card
  fonts/               OFL fonts + licence files
webapp/
  main.py              pages and JSON API
  store.py             project folders, uploads, storyboard versions
  jobs.py              render queue (render_worker.py runs one render)
  gemini.py            key and model checks, error messages
  templates/ static/   pages, plain JavaScript and CSS
examples/
  aaradhya/            Kkuber-style jewellery demo (stand-in photos, internal test only)
  hindi_test/          Devanagari text check
tests/
```

The demo photos are generated placeholders. Put your own product photos in the same files to see a real reel.
