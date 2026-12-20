# Story reel stack: build plan

Dec 20, 2026 · @Rakshit Aggarwal

## Goal and hard rules

Build a Python renderer that turns 2 to 4 still images and a Gemini-written story into a 10 to 15 s, 1080x1920 Instagram reel for a Delhi shop, with no paid AI video. Rendering costs nothing; the only paid step is Nano Banana images, about ₹6 to ₹24 per reel.

**Reference reels the stack must match**

| Reference | What it is | Why it works | Can the stack make it |
| --- | --- | --- | --- |
| [\_kkuber star necklace reel](https://www.instagram.com/reel/DebrTPwzxmT/), 61.2K views | Chat hook on a leaf-shadow background (“Customer: I am looking…” then the shop’s answer), 2 product stills with slow camera moves, logo end card. About 12 s. | A relatable question in the first 3 s; the product only after the hook | Yes: stills, camera moves and typed text only |
| Scalio green blouse reel | Hands smoothing and lifting the blouse on a styled table, then a pull-back | Real hand motion feels handmade | Only the last 30%. Hand motion needs AI video, which is out of scope |
| Our “Har dulhan ka sapna” prototype | Character + necklace story, 5 scenes, 10 s | Emotion before product | Yes, already rendered |

**Hard rules**

1. No calls to any video model (MiniMax, Hailuo, Veo, Kling, fal video). Motion comes from code.
2. Nano Banana (paid) is called only with an explicit `ALLOW_PAID_CALLS=true` and a per-run image cap. Default is mock mode with cached images.
3. Story writing uses a free-tier Gemini key in a project with no billing linked, so it can never charge.
4. Product pixels are never regenerated in the final frame: the real product photo is cut out and composited, or Nano Banana edits it with the design kept identical and a check step compares it.
5. Only open-source parts that allow commercial use (licences in the stack table).

## Pipeline

Eight steps run in order for every reel; only the Nano Banana step costs money, and it is skipped for templates that reuse cached images.

*Diagram: Photos in, reel out: only Nano Banana costs money (reel pipeline · 8 steps, 1 paid)*

The critic sends fixes back to the writer once at most; after that the renderer runs, so one reel never loops on Gemini.

## Library stack

The core renderer stays NumPy + OpenCV + FFmpeg (already working in the prototype), with Skia added for sharp text, shapes and Hindi. Every model in this table allows commercial use; the larger variants named in the notes do not, and must not be downloaded.

| Layer | Library | Job in the reel | Licence | Notes |
| --- | --- | --- | --- | --- |
| Frame maths | NumPy, OpenCV (`opencv-python-headless`) | Camera moves (warpAffine, remap), blur, colour LUTs, masks, glints | BSD / Apache-2.0 | Already in `story_reel.py` |
| Text, shapes, gradients | [skia-python](https://pypi.org/p/skia-python) | Captions, chat bubbles, price tags, logo cards, glow, rounded shapes, shader effects | BSD-3 | Its paragraph module shapes text through HarfBuzz, so Hindi matras render correctly ([release note](https://lists.freedesktop.org/archives/cairo/2024-November/029584.html)) |
| Simple text fallback | Pillow with libraqm | Quick labels | MIT-CMU | Without libraqm, Devanagari renders wrong ([Pillow issue](https://github-redirect.dependabot.com/python-pillow/Pillow/issues/3191)) |
| Encoding | FFmpeg (raw-frame pipe, libx264) | Write the MP4, add music later | LGPL/GPL build | One process per reel; CRF 19 to 21 |
| Background removal | [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet) general / lite | Cut the product out of the owner’s photo | MIT | Do not use RMBG-2.0 (CC-BY-NC). Lite model if RAM is tight; rembg ISNet + GrabCut as fallback |
| Depth for 2.5D parallax | [Depth Anything V2 Small](https://github.com/DepthAnything/Depth-Anything-V2) | Depth map so foreground and background move at different speeds; depth-based focus pull | Apache-2.0 (Small only) | Base, Large and Giant are CC-BY-NC: never ship them |
| Upscaling | [Real-ESRGAN x4plus](https://openmodeldb.info/models/4x-realesrgan-x4plus) | Make 1K images sharp enough for 1.3x zooms | BSD-3 | Replaces EDSR, which took about 200 s per image here |
| Easing | Own `easing.py` (Penner curves) or `pytweening` | Natural acceleration on every move | MIT | Never linear motion |
| GPU effects (later) | ModernGL + gl-transitions shaders | Fancier transitions if CPU is slow | MIT | Optional, phase 2 |
| Assembly helper | MoviePy 2.x | Not in the core renderer | MIT | Its own docs say it is slower than calling FFmpeg directly ([PyPI](https://pypi.python.org/pypi/moviepy)); fine for quick tests only |
| Story writing | `google-genai` SDK + Pydantic | Structured JSON story, critic pass | Apache-2.0 / MIT | JSON schema enforced; see the Gemini section |
| Fonts | Google Fonts (OFL): Baloo 2, Mukta, Rozha One, Playfair Display, Cormorant Garamond | Hinglish captions, luxury titles | OFL | Ship the licence files with the fonts |

Not used: FFmpeg’s `zoompan` filter, because it has a long-standing shake problem on slow zooms ([ticket 4298](https://trac.ffmpeg.org/ticket/4298)); camera moves are done in OpenCV with sub-pixel interpolation instead.

## Effects library

Each effect is one Python function with named parameters, so Gemini can pick it by name in `story.json`. Status shows what the prototype already has.

| Group | Effect | What it does | Status |
| --- | --- | --- | --- |
| Camera | Push in, pull out, pan, tilt | Eased Ken Burns move on a still | Done |
| Camera | Rotate drift | 1 to 3 degree slow roll, as in the Kkuber velvet shot | New |
| Camera | 2.5D parallax | Depth map splits the image into 3 to 4 layers that move at different speeds | New |
| Camera | Depth focus pull | Blur follows depth, so focus slides from background to product | Partly (blur only) |
| Camera | Handheld micro-drift | Tiny smooth noise on position, so stills feel filmed | New |
| Light | Shimmer sweep | Light band across metal or embroidery | Done |
| Light | Star glints | Sparkles on the brightest points (diamonds, zari) | Done |
| Light | Gold dust particles | Floating specks with glow | Done |
| Light | Leaf-shadow (gobo) drift | Moving window-and-leaf shadows over a background, as in the Kkuber hook | New |
| Light | Light leak and bokeh | Warm flares at transitions | New |
| Light | Colour grade presets | Warm luxury, festive, clean white, emerald | Partly (one LUT) |
| Text | Word pop | Words pop in one by one, accent colour on key words | Done |
| Text | Typewriter | Letters type in with a cursor | New |
| Text | Chat hook | “Customer:” line, then the shop’s reply, with bold brand words | New |
| Text | Kinetic slide-up and highlight bar | Line slides up, marker bar sweeps under a word | New |
| Text | Price tag stamp, offer badge | Badge drops in with a bounce | New |
| Text | Hindi (Devanagari) captions | Correct shaping through Skia | New |
| Product | Cut-out float with shadow | Product lifts off the background | Done |
| Product | Reflection on surface | Soft mirror under the product on a table | New |
| Product | Split screen and “3 ways to wear” grid | 2 to 3 panels slide in | New |
| Transition | Zoom crossfade with flash | Current default | Done |
| Transition | Whip pan, zoom blur, luma wipe, dip to brand colour, match cut | Varied cuts, chosen per template | New |
| End card | Logo reveal, WhatsApp pill, area, AI label | Shop details from the shop profile | Done (logo reveal new) |

## Reel templates and image counts

Start with 5 fixed templates; Gemini chooses one and fills its slots, instead of inventing a free-form edit each time. Fixed templates are what make quality repeatable.

| Template | Shots (about 12 s) | Nano Banana images | With retries | Image cost |
| --- | --- | --- | --- | --- |
| T1 Chat hook (Kkuber style) | Hook text on brand background 4 s, product worn 2 s, product on surface 2 s, detail crop 2 s, end card 2 s | 2 | 3 to 4 | ₹6 to ₹12 |
| T2 Story with character | Character mood 2 s, mirror or moment 2 s, product reveal 3 s, detail 2 s, end card 2 s | 3 | 4 to 6 | ₹9 to ₹18 |
| T3 Detail tour | Hero 3 s, 3 macro crops of the same image 6 s, end card 2 s | 1 | 1 to 2 | ₹3 to ₹6 |
| T4 Three ways to style | Product alone, then 3 styled looks in a grid, end card | 3 | 4 to 5 | ₹9 to ₹15 |
| T5 Festive offer | Festive background, product drops in, offer badge, end card | 1 | 1 to 2 | ₹3 to ₹6 |

Reused per shop, made once: the brand background (for example the leaf-shadow green), the logo card and the shop’s AI character. Image cost uses about ₹3 per Nano Banana image; check it against the bill after the first test.

## Gemini creative director

Gemini writes the story in two free calls per reel: a writer that fills a template, then a critic that checks it against the images. Both return JSON that Pydantic validates before anything renders.

**Free tier facts to check before building** (as of 20 Dec 2026)

- There is no model called “Gemini 3.1 Flash”. The text models are Gemini 3.1 Flash-Lite and the newer 3.6, 3.7 and 3.8 Flash ([pricing page](https://ai.google.dev/gemini-api/docs/pricing)).
- The pricing page marks Flash-family input and output “Free of charge” on the free tier, but the rate-limits page lists no 3.x Flash model in its free-tier tables ([rate limits](https://aistudio.google.com/docs/rate-limits?hl=en)). Your real limits show in AI Studio for your project: check them there.
- Free-tier content is used to improve Google’s products ([pricing page](https://ai.google.dev/gemini-api/docs/pricing)). Send captions and small image previews, not shop owners’ private data.
- No image model is free: Nano Banana stays on the paid key.
- Your “startup” project is linked to billing, so a key from it is paid. Make a second AI Studio project with no billing for the free key, and keep the two keys in separate env variables.

**Writer input:** shop profile (name, area, category, tone, language mix), product facts the owner typed, the chosen template, and a short description plus a 512 px preview of each image.

**Writer output:** `story.json` with template id, scene list (image, effect names, duration, caption, accent words), hook line, end card text and a caption for the post.

**Critic checks:** every caption matches what the image shows; the hook lands in the first 3 s; no real brand names; no price or claim the owner did not give; caption length fits the safe zone. It returns pass or a list of fixes, and the writer runs once more at most.

## Code structure

One package, `reelkit/`, that the existing `reel_maker` worker calls as a single function: `render_reel(shop, images, template) -> mp4`.

| Path | Holds |
| --- | --- |
| `reelkit/engine/timeline.py` | Scenes, layers, timing, 30 fps frame loop, FFmpeg pipe |
| `reelkit/engine/camera.py` | Push, pan, rotate, micro-drift, 2.5D parallax |
| `reelkit/engine/easing.py` | Easing curves |
| `reelkit/effects/light.py` | Shimmer, glints, particles, gobo shadow, light leaks, grade presets |
| `reelkit/effects/transitions.py` | Zoom crossfade, whip pan, zoom blur, luma wipe, dip |
| `reelkit/text/skia_text.py` | Word pop, typewriter, chat hook, slide-up, badges, Hindi |
| `reelkit/prep/` | `cutout.py` (BiRefNet), `depth.py` (Depth Anything V2 Small), `upscale.py` (Real-ESRGAN) |
| `reelkit/templates/T1_chat_hook.json` … `T5_festive.json` | Shot slots, timings, allowed effects |
| `reelkit/director/` | `writer.py`, `critic.py`, `schema.py` (Pydantic), prompts |
| `reelkit/qa.py` | Automatic checks on the finished reel |
| `reelkit/cli.py` | `reelkit render --story story.json --preview` |
| `tests/` | Golden frames per template, schema tests, Hindi text test |

Preview mode renders at 540x960 in a few seconds so changes can be judged quickly; final mode renders 1080x1920.

## Build milestones

Seven milestones, each finished only when its test passes. Milestones 1 to 4 need no API key at all; they run on the images we already have (blouse, necklace, character).

1. **Engine refactor.** Split `story_reel.py` into the `reelkit` modules, add Skia text and preview mode.
   - Done when: the blouse and jewellery reels render the same as today, and a Hindi line ("हर दुल्हन का सपना") renders with correct matras.
2. **Camera and depth.** Rotate drift, micro-drift, Depth Anything V2 Small parallax, depth focus pull.
   - Done when: the necklace shot shows clear foreground and background separation with no torn edges.
3. **Light, text and transitions.** Gobo shadow, light leak, typewriter, chat hook, badges, 4 new transitions.
   - Done when: a frame-by-frame look shows no jumps at any cut.
4. **Templates T1 to T3.** Kkuber-style chat hook first, then story and detail tour, from hand-written `story.json` files.
   - Done when: a T1 reel made from our necklace image sits next to the Kkuber reel and looks as finished.
5. **Gemini director.** Writer and critic on the free key, mock mode by default, JSON validated.
   - Done when: 10 runs give 10 valid `story.json` files with no brand names and captions that match the images.
6. **QA and batch.** Automatic checks: caption not covering the product, text contrast, safe zones, duration, AI label present. Render 10 reels in a row.
   - Done when: each reel renders in under 60 s on a 2-core server and QA catches a planted bad caption.
7. **Hook into `reel_maker`.** Worker calls `render_reel`; costs go to the `costs` table; Nano Banana stays behind `ALLOW_PAID_CALLS`.
   - Done when: one shop goes from uploaded photos to a posted-ready reel with one paid call count logged.

## Cost, guardrails and what to upload

A reel costs about ₹3 to ₹18 in Nano Banana images and nothing else, against the ₹500 to ₹600 monthly price per shop.

| Item | Per reel | Notes |
| --- | --- | --- |
| Nano Banana images | ₹3 to ₹18 | 1 to 6 images by template, with retries |
| Gemini writer + critic | ₹0 | Free-tier key from a project with no billing |
| Rendering | ₹0 | Own server CPU, under 60 s |
| Video models | ₹0 | Not used |

**Guardrails in code**

- `PROVIDER_MODE=mock` and `ALLOW_PAID_CALLS=false` by default; a hard cap of images per run and per day.
- Every Nano Banana image is cached by a hash of photo + prompt, so a re-render never pays twice.
- Keys only in `.env` on the server; never printed or committed.

**What to upload once the stack is built**

- [ ] 2 to 3 real product photos per test product (plain background is fine), front and one close-up
- [ ] The shop’s logo (PNG) and details: name, area, WhatsApp number, tone (luxury, festive, everyday)
- [ ] One photo of the shop interior, for the end card or background
- [ ] Optional: a reference reel you like for that shop, so Gemini copies its pacing
