# reelkit (reel_maker version 2)

Story reels from 2 to 4 still images, with all motion made in code. No video model is called. The plan is
[docs/build-plan.md](docs/build-plan.md).

## Run

Python 3.10+. FFmpeg comes with `imageio-ffmpeg`; set `REELKIT_FFMPEG` to use another one.

```
pip install -r requirements.txt
python -m reelkit render --story stories/blouse_story.json --preview   # 540x960, about 13 s to render
python -m reelkit render --story stories/blouse_story.json             # 1080x1920
python -m reelkit frame  --story stories/blouse_story.json --at 6.6    # one frame as a PNG
python -m reelkit effects                                               # every effect and its parameters
python -m pytest
```

Product cut-outs use BiRefNet general lite (MIT) as an ONNX file: put `birefnet-general-lite.onnx` in
`reelkit/models/`, in `~/.u2net/`, or point `REELKIT_BIREFNET` at it. Cut-outs are cached by image hash.

## story.json

What the Gemini writer will produce (milestone 5) and the renderer reads. It is checked by
`reelkit/director/schema.py` before anything renders: unknown effects, linear camera motion, text a font cannot draw
and timings that do not add up are refused. Image paths are relative to the story file. Sizes are fractions of the
frame: positions 0 to 1, text size as a share of frame height.

A scene has an image (or `"kind": "brand"` for a brand-colour backdrop, or `"kind": "end_card"`), a duration, a
camera move (`push_in`, `pull_out`, `pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `static`, plus `rotate`,
`handheld`, depth `parallax` and `focus_pull`), effects by name, captions, an optional product cut-out floating over
a blurred background, an optional chat thread, up to two badges, and the transition into it.

- Captions: `word_pop`, `fade`, `typewriter` (Hindi syllables appear whole) or `slide_up` (accent words get a yellow
  highlight bar).
- Light: `shimmer`, `glints`, `gold_dust`, `gobo` (leaf shadows), `light_leak`, `bokeh`. Grades: `warm_luxury`,
  `festive`, `clean_white`, `emerald`.
- Transitions: `cut`, `zoom_crossfade_flash`, `whip_pan`, `zoom_blur`, `luma_wipe`, `dip_to_color` (the shop's brand
  colour), `match_cut`.
- Chat: messages that type themselves out (`"in"` with typing dots, `"out"` straight in), the opening of template T1.
- Badges: `price` (a tag) and `offer` (a rosette). **Prices and offers come only from the owner**: any amount in a
  caption, badge, chat, hook or post caption must appear in `facts.prices` or `facts.offers`, or the story is refused.
- End card: logo (revealed by a circle, then one shine), shop name, Hindi name, area, WhatsApp, "AI-generated images".

`stories/m3_showcase.json` uses every one of these.

## Layout

```
reelkit/
  engine/     easing (Penner curves, no linear), camera (affine moves, never shows an edge), compose,
              timeline (scenes, transitions, frame loop), encode (raw frames piped into libx264)
  engine/depthcam  2.5D parallax and depth focus pull from a depth map
  effects/    registry, light, product, transitions, chat, badges, endcard
  text/       Skia text with HarfBuzz shaping (correct Hindi matras and conjuncts), shipped OFL fonts
  prep/       source fitting, BiRefNet cut-out, Depth Anything V2 Small depth, Real-ESRGAN x4plus upscale
  director/   story schema (writer and critic come in milestone 5)
stories/      hand-written example stories
samples/      old Nano Banana images used for testing (no paid calls)
tests/        unit tests and golden frames (refresh with REELKIT_UPDATE_GOLDEN=1 after an intended change)
```

Safe zone for text and the end card: x 6% to 86%, y 12% to 76% of the frame, clear of Instagram's buttons and
caption.
