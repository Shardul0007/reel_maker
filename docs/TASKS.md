# Tasks: who does what (demo week)

Two people, each with Claude Code, one week. The demo has every feature in a simple form. Plan written 17 Dec 2026.

## The split

### Shardul: video and media engine (the hard part)

Everything that turns assets and a reel spec into finished files.

- `worker/render/`: render one scene to its own MP4 (real clip trim, photo with slow zoom and pan, AI clip), with on-screen text and the scene's voice line.
- Text overlays: transparent PNGs from FFmpeg drawtext with HarfBuzz shaping, so Hindi and Hinglish render correctly (Pillow on Windows cannot shape Hindi).
- Join scenes into the reel, run one music track under all scenes, duck music under voice.
- Per-scene cache: a scene re-renders only when its render hash changes (see `docs/contracts.md`).
- Posts: cut-out with BiRefNet (`rembg`), composite the original product onto the Nano Banana 3 background, add template text and logo.
- `worker/jobs.py`: the job runner that reads `jobs`, runs them, writes results and costs.
- Works entirely in mock mode until keys arrive.

### Partner: APIs, AI and the app

Step-by-step checklist: [`docs/PARTNER_TASKS.md`](PARTNER_TASKS.md).

Everything that talks to outside services, plus the screens.

- **Accounts and keys** (day 1): Google AI Studio (add billing for Nano Banana 3, about ₹500), fal.ai ($10 credit), Sarvam (about ₹200), Supabase project, Cloudflare R2 bucket. Put keys only in `.env`; share them with Shardul privately (never in git, never in chat logs).
- `worker/providers/`: real clients behind the interfaces in `docs/contracts.md` (Gemini text, Nano Banana 3, H3 Max Turbo on fal, Sarvam speech-to-text and text-to-speech). Each returns its cost in rupees.
- `worker/ai/` and `prompts/`: shop memory, voice-note summary, ideas mediator, caption, reel script, smart edit. All return JSON validated against the schemas in `docs/contracts.md`.
- `app/`: Next.js app (screens listed in `app/README.md`), Supabase tables from `db/schema.sql`, upload to R2.
- `data/`: keep the festival calendar and weekly trend templates up to date.

## Progress

- 17 Dec 2026 (Shardul): video engine works in mock mode on branch `shardul/video-engine`: text overlays with Hindi, scene render (photo zoom/pan, real clip, AI shot), voice-fit timing, join with music ducking, single-scene re-render with cache, posts with the original product pasted back. Demo: `worker/scripts/demo_render.py`. Left for Shardul: job runner on Supabase, cost rows, testing with real Sarvam/Nano Banana 3/Hailuo output and real shop footage.
- 18 Dec 2026 (Shardul):
  - video model test done: H3 Max Turbo picked (`docs/video-model-test.md`);
  - AI clips are asked for at the scene's exact length and trimmed; the clip's own audio is never used;
  - `ai_use_still` renders the still with a slow zoom, and the engine falls back to it after 2 failed video calls;
  - the job runner (`worker/jobs.py`) runs `scene_ai_still`, `scene_render` and `reel_render` on Supabase or a local store, with a monthly-limit check and a `costs` row per paid call;
  - a reel with the real Turbo clip renders through the runner (`scripts/demo_real_clips.py`);
  - 13 tests pass.
  Live Supabase run passed the same day (`scripts/supabase_check.py`: job, reel, assets, version, costs and the monthly limit, then cleanup).
- 18 Dec 2026 (Shardul), phone media hardening (`scripts/phone_media_check.py`, `tests/test_phone_media.py`):
  - photos with an EXIF rotation and videos with a rotation flag come out upright;
  - landscape, odd-sized, variable-frame-rate and too-short clips all work;
  - a start time past the end of the clip uses its last part instead of failing;
  - iPhone/Android HDR (HLG, PQ) is tone-mapped to normal colours, and falls back to no tone-map instead of failing;
  - every scene is tagged BT.709, so colours are right on phones and scenes join cleanly.
- 18 Dec 2026 (Shardul), new reel look (`render/captions.py`, `render/sfx.py`, `docs/reel-recipe.md`):
  display fonts, five text styles, pop-in and word-by-word captions, offer sticker, hook punch-in, pop and whoosh
  sounds. Compare with `scripts/demo_new_look.py`.
- 18 Dec 2026 (Shardul), styles the owner can choose: `data/styles.json` catalogue and previews, AI pick with
  rule-based fallback (`render/styles.py`), restyle through `reel_render` (about 5 s, free), talking captions timed
  from Sarvam word timings (`render/words.py`) with a free fallback.
- 18 Dec 2026 (Shardul), per-scene customization: every look field per scene (font, size, colours, box, drag
  position, tilt, animation, voice language), copy style between scenes, music library/volume/duck/start point,
  `data/customize.json` for the app's panel. App side is the partner's P4c.
- 18 Dec 2026 (Shardul), music and tips: mood-based track suggestions, loudness-matched mix with separate
  voice and music volume, Instagram song suggestions (never mixed in), `scripts/add_music.py`, `render/plan.py`
  `finish_plan()`, reel tips in every `reel_render` result, two new reel formats (off by default).
  Real Sarvam reel through the job runner (merged with the partner's branch in a scratch copy): ₹0.26, 8.5 s.
  Left: music tracks for the library, then the pull request to `main`.

## Seven days

Before day 1: Partner has created the accounts (or at least Supabase and AI Studio); your test shop's 15 photos and 4 videos (12 to 15 s each) are collected. FFmpeg is installed on both laptops.

| Day | Shardul | Partner | Done when |
| --- | --- | --- | --- |
| 1 | `worker/models.py` agreed; render one `photo_zoom` scene and one `real_clip` scene with text and a mock voice | Accounts, `.env`, Supabase tables, R2 bucket; Next.js app shell with upload to R2 | A scene MP4 plays; a photo uploaded from the app shows up in R2 |
| 2 | Text overlays (Hindi checked); voice-fit timing (scene stretches to fit voice) | Sarvam STT and TTS providers; voice note, summary and read-back screen; shop memory task | Owner speaks, hears the summary back, taps Correct |
| 3 | Post pipeline: cut-out, composite onto background, template text; join scenes with music | Nano Banana 3 provider; ideas mediator task with festivals and trends; ideas board and post screens | A real post comes out of the app with the original product untouched |
| 4 | Full reel render from a spec; AI-shot scenes (still to clip) wired to providers | fal video provider (H3 Max Turbo); reel script task; reel plan screen with scene cards | A 4-scene reel renders end to end from the app |
| 5 | Re-render a single scene and re-join; reel versions for undo | Smart edit task (returns a scene patch); scene editor and smart edit box | Owner types "text bada karo", only that scene re-renders |
| 6 | Cost log on every job; fix sync and Hindi bugs | "My content" list with posted tick, download and share; run everything on the test shop | The test shop gets a week of posts and 2 reels |
| 7 | Fixes; 5 demo reels | Fixes; demo posts; pitch practice | Demo ready to show shops |

## Hand-off points (talk when you reach these)

1. **Day 1 morning:** agree `worker/models.py` (reel and scene shapes) and the provider interfaces. Change them later only together.
2. **Day 2 evening:** Partner's real Sarvam TTS replaces the mock voice; Shardul checks timing with real audio.
3. **Day 3:** real Nano Banana 3 backgrounds replace mock backgrounds in the post pipeline.
4. **Day 4:** real H3 Max Turbo clips replace mock clips; reel script output matches the reel spec.
5. **Day 5:** smart edit patch format matches what the renderer expects.

## Cuts that make one week possible

- Worker runs on a laptop for the demo (Cloud Run later).
- No login screens: we create each shop's account by hand in Supabase.
- Supabase's own dashboard is the admin page.
- Festivals and trends are JSON files edited by hand.
- Smart edit changes text, voice line, duration and AI prompt only.
- Analytics is the "My content" list; Instagram numbers come in the pilot.
- Posting is download and share.

## After the demo (pilot)

Login, worker on Cloud Run, Instagram connection (pilot shops added as testers on our Meta app), analytics (views, reach, likes, comments, shares, saves), direct posting, trending audio from Instagram's Audio API, apply for Google for Startups credits once the website is live.

## Video work split (18 Dec 2026)

Video model picked by test: H3 Max Turbo on fal (`docs/video-model-test.md`). Remaining tasks for both of us (P1 to P6 for partner, S1 to S4 for Shardul) are in `docs/PARTNER_TASKS.md`, section "Current work split".
