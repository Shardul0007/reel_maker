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
python -m reelkit templates                                             # T1 to T5: the images and slots each needs
python -m reelkit build --brief stories/t1_demo/brief.json --script stories/t1_demo/script.json   # -> story.json
python -m reelkit write --brief stories/director_demo/brief.json --seed 4   # writer + critic -> story.json
python -m reelkit qa --story stories/t1_demo/story.json [--fix]           # what a viewer would trip over
python -m reelkit batch --briefs a.json b.json --out-dir reels [--preview]  # director -> QA -> render, each brief
python -m reelkit reel --shop stories/shop_demo/shop.json --photos samples/blouse_mannequin.png \
    --product "maroon zari blouse" --template T1 --out-dir out/shop_demo     # photos -> posted-ready reel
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

## Templates

The writer only writes words; a template turns them and the shop's images into a finished story.json, so every
reel has the same finish whatever the words. `reelkit/templates/__init__.py` has the five:

| | Template | Images | Shape |
| --- | --- | --- | --- |
| T1 | Chat hook | worn, surface | chat on the brand colour (4 s), worn, surface, a detail found automatically, end card |
| T2 | Story with a character | before, product, after | problem, the shop's turn, product popping out in place, payoff, end card |
| T3 | Detail tour | product | wide, two details found automatically, hero (cut-out, or a pull back for a close-up), end card |
| T4 | Three ways to style | look1, look2, look3 | three fanned cards with labels, each look full screen, end card |
| T5 | Festive offer | product | hero cut-out with reflection, offer badge and price tag, detail, end card |

A **brief** is the shop's side (shop, owner facts, images by role); a **script** is the writer's side (hook, one
caption per slot, chat for T1, the offer badge for T5, end card line, post caption). `build` refuses a script with
missing images, the wrong slots, captions too long for their slot, a T5 without an owner offer, or any amount the owner
did not give. Details are found by local contrast (embroidery, zari, carving), kept on the product when it stands
apart from its background.

## Director (writer and critic)

`reelkit write` turns a brief (shop, owner facts, photos with a line about each, what to promote, an optional theme)
into a story: the writer picks a template the photos allow, casts the photos into its roles and writes the words;
free checks run on the built story; the critic looks at the photos and the words together. One rewrite at most, so
never more than three calls, normally two.

Free checks (no model call): the hook on screen by 3 s, no other brand named, no claim the owner did not make (best,
pure, 100%, handmade, free, delivery in N days...), captions that fit the safe zone, no hook reused from
`recent_hooks`. Amounts are checked by the story schema.

**Mock by default.** Live only with `PROVIDER_MODE=live` and a real `GEMINI_FREE_API_KEY`: the key of a Google AI
Studio project with no billing linked, so the director never costs money. A missing or placeholder key falls back to
the mock. Model: `REELKIT_GEMINI_MODEL`, default `gemini-3.1-flash-lite`. Settings come from the environment or a
`.env` file (`REELKIT_ENV` to point elsewhere); the key is never printed. Prompts are in `reelkit/director/prompts/`.

The mock writer follows the same rules as the real one, with a seed for variety: ten seeds give ten valid, different
reels across all five templates (tested).

## QA and batch

QA looks at what the reel actually shows: each caption is measured on the picture it is drawn over, at the moment it
has landed. Errors (the reel should not go out as it is):

| Check | What it catches |
| --- | --- |
| `covers_subject` | A caption on the product, or on a person's head (scenes the template marks as showing a person). The product's outline comes from the cut-out model. Only a warning when the subject fills the shot and no spot is plainer. |
| `low_contrast` | A caption hard to read on the picture behind it: contrast of the text colour against the brightest tenth of what is behind the words (words on a highlight bar carry their own background). |
| `outside_safe_zone` | A caption or badge under Instagram's buttons or header. |
| `duration` | Not 10 to 15 seconds. |
| `ai_label` | No end card, so no "AI-generated images" label. |

QA fixes what it can on its own, never the words: a caption on the product moves to the spot in that shot that
covers the least (the head counts three times), and a hard-to-read caption gets a soft dark backing. Then it checks
again. Anything left goes back to the writer or the owner. `qa.render_checked()` does check, fix, render and writes
`<reel>.qa.json`.

`reelkit batch` runs director, QA and render for each brief and writes `<name>.mp4`, `.story.json` (as rendered),
`.director.json`, `.qa.json` and a `summary.json`. A brief that cannot be made is reported, not rendered, and never
stops the batch.

Speed, 1080x1920, process pinned to 2 cores (`REELKIT_THREADS=2`), cached upscales: T1 35 s, T2 45 s, T3 40 s, T4
37 s, T5 39 s for 11 to 12.6 s reels (measured 20 Dec 2026 on a desktop CPU; a cloud vCPU may be slower). Preview
renders take 8 to 13 s.

## From photos to a reel: render_reel

`reelkit.api.render_reel(shop, images, template)` is the one call for the reel_maker worker. It runs four steps:
stage, then director, then QA, then render. Every model call comes back as a cost row for the `costs` table. See
`docs/integration.md` for the worker side.

**Staging (the only paid step)**

Nano Banana turns the product photo into the shots a template needs:

| Template | Staged shots |
| --- | --- |
| T1 | worn and on a surface |
| T2 | before and after |
| T4 | three looks |
| T3, T5 | none (they use the owner's photo, cut out) |

Paid images run only when both `PROVIDER_MODE=live` and `ALLOW_PAID_CALLS=true` are set, together with a real
`GEMINI_API_KEY`. There is a cap per run and a cap per day, and each cap is taken before the call. Images are cached
by photo + prompt + model. Mock and live never share a cache. Mock answers from `samples/mock_stage.json` for free.

**Design check**

A staged picture must keep the product's design, which a Gemini look on the free key checks. Colour statistics were
tried and could not tell the plain blouse from the zari one. If the design changed, the image is made once more
with the differences named, then flagged if it is still wrong.

**Free-form reels (template F)**

With `template="F"` (or `reelkit reel --template F`) the director plans every shot instead of filling a template:
3 to 8 shots, each one of the owner's photos or a new picture made from the product photo, with its camera move,
up to two cuts to closer views of the same picture, the transition into it, a caption and one effect. The reel
always opens on the hook (a chat, or the first shot's top caption) and ends on the end card; the schema keeps it
between 10 and 15 seconds. The same free checks, critic and QA apply. Ported from the partner's director.

**Hand-made pictures (free)**

`render_reel(..., frames_dir=...)` or `--frames-dir`: no image model is called. `shots.json` lists each picture
the reel needs, with the prompt to paste in the Gemini app and the photo to attach. Save each one as
`<frames_dir>/<role>.png`. A missing one gets a stand-in so the reel previews, and the result is not ok until all
are there.

**Plan first, render later**

`plan_only=True` stops after the director and writes `plan.json` and `shots.json`, paying for nothing. Pass a saved
plan back as `plan=` (the owner may have edited its words) and the director is skipped. The plan still goes
through the same free checks, so an edit that adds a price, claim or brand the owner did not give never renders.

## Web app

```powershell
python -m reelkit.webapp
```

Then open http://127.0.0.1:8000. It has four steps: brief and photos, the director's plan (edit the words, ask
again for another plan), the pictures to make by hand (copy the prompt, upload the result), and preview or final
renders, which run in the background. Projects live in `./projects` (or `REELKIT_PROJECTS`). It is local only: it
listens on 127.0.0.1, answers only to localhost, and refuses posts from other sites. The browser never calls a
model. Ported from the partner's `reelkit_webapp`; needs the web lines in `requirements.txt`.

## Layout

```
reelkit/
  engine/     easing (Penner curves, no linear), camera (affine moves, never shows an edge), compose,
              timeline (scenes, transitions, frame loop), encode (raw frames piped into libx264)
  engine/depthcam  2.5D parallax and depth focus pull from a depth map
  effects/    registry, light, product (cut-out, reflection), panels (split screen, cards), transitions, chat,
              badges, endcard
  templates/  T1 to T5, the script schema, build(), detail finding
  text/       Skia text with HarfBuzz shaping (correct Hindi matras and conjuncts), shipped OFL fonts
  prep/       source fitting, BiRefNet cut-out, Depth Anything V2 Small depth, Real-ESRGAN x4plus upscale
  director/   story schema, brief, writer, critic, free checks, mock writer, the run loop, prompts
  qa.py       QA checks and safe fixes;  batch.py  many briefs to checked reels
  stage.py    Nano Banana staging, caps, cache, design check;  api.py  render_reel
stories/      hand-written example stories
samples/      old Nano Banana images used for testing (no paid calls)
tests/        unit tests and golden frames (refresh with REELKIT_UPDATE_GOLDEN=1 after an intended change)
```

Safe zone for text and the end card: x 6% to 86%, y 12% to 76% of the frame, clear of Instagram's buttons and
caption.
