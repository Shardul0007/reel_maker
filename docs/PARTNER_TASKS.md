# Partner: start here

Hi! This file is your task list. Shardul builds the video engine; you own **APIs, AI and the app**. Your Claude Code should read `CLAUDE.md` first, then this file, then `docs/contracts.md`.

## Where things stand (18 Dec 2026)

- `main`: docs, contracts, database schema, festival and trend data, prompt drafts, worker skeleton with **mock providers** (everything runs without keys).
- Branch `shardul/video-engine` (not merged yet): Shardul's finished video engine: Hindi text overlays, scene rendering, reel joining with music, single-scene re-render, posts with the original product pasted back. It will be merged into `main` later. **Do not edit `worker/render/` or `worker/jobs.py`**: those are Shardul's.
- Your parts are stubs marked `TODO(partner)` in the code (list below).

## Current work split (18 Dec 2026)

**Read this section first.** It replaces the day-by-day plan below wherever they differ.

### Key status (18 Dec 2026)

| Service | In Shardul's `.env` | Notes |
| --- | --- | --- |
| Gemini text + Nano Banana 3 | working | `gemini-nano-banana-3` is on the key (checked) |
| fal (video) | **balance empty (19 Dec 2026)** | Top up at fal.ai/dashboard/billing. Set `FAL_VIDEO_MODEL=minimax/h3-max-turbo/image-to-video` |
| Sarvam | key set | `SARVAM_TTS_SPEAKER` is still `PLACEHOLDER`: pick a stock Hindi voice |
| Supabase | working | Tables created from `db/schema.sql`; the job runner passed a live check (`scripts/supabase_check.py`) |
| Cloudflare R2 | coming | Until it is set, files stay in `LOCAL_MEDIA_DIR`; nothing breaks |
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

**P4c. App: scene Customize panel, AI edit and copy style** (new, 18 Dec 2026; the engine side is done on
`shardul/video-engine`). The owner sees the reel scene by scene; each scene gets two buttons:

1. **"Customize" (manual).** A panel with the choices in `data/customize.json`:
   - text box for the words (with the `*key word*`, `label | headline`, `[[offer]]` markup hidden behind simple
     buttons: "highlight word", "add small label", "add offer sticker" (offer only after the owner confirms the price));
   - font (3), size (s/m/l plus a slider for `text.scale`), colours (12 swatches for text, key word, outline, box),
     position (top/center/bottom) or **drag the text on the frame** (writes `text.x`, `text.y` as 0..1), tilt,
     animation, voice line and voice language;
   - "Reset to reel style" sets a field back to `null`.
   - While dragging, draw a quick preview in the browser on a still of the scene (the same fonts are on Google
     Fonts: Baloo 2, Rozha One, Mukta), then on "Done" save `reels.spec` and queue `scene_render` + `reel_render`.
     A text-only change renders in about 2 s per scene and costs nothing.
2. **"AI se badlo" (AI edit).** The owner types or speaks any change ("make it pink and bigger", "Tamil mein
   karo", "move the text to the bottom", "festive look"). Your `smart_edit` already reads `DEMO_EDIT_FIELDS`, which
   now includes every look field and `voice.language`. Please:
   - put `EDIT_FIELD_HELP` (in `worker/models.py`) into the prompt so Gemini knows each field's values, and drop
     the old `_ENUMS` limits for the new fields (the model validates ranges itself: `apply_patch` raises on a bad
     colour, x/y or scale);
   - for a language change, have Gemini rewrite `text.content` and `voice.line` in that language (native script)
     and set `voice.language`;
   - show the owner what will change and the cost (a voice change is about ₹0.1; an `ai_prompt` change about ₹22).
3. **"Copy style to..."** Pick other scenes (or "all"), then queue `reel_render` with
   `payload: {reel_id, copy_style: {from: "<scene id>", to: ["s2", "s3"]}}`. Copies the look, not the words.
4. **Background music** (reel level): pick a track from `data/music.json` (or "upload your own": save it as an
   asset and set `spec.music.track` to its asset id), a volume slider (`music.volume`), "lower music when talking"
   (`music.duck`) and the start point (`music.start_s`). Changing music only remixes the final reel (scenes are
   reused), about 1 s. "No music" is also an option for owners who add trending audio inside Instagram.

**P0b. Shop character and expressive voice** (18 Dec 2026, Shardul; engine done, tested live: Rs 98 a reel)
- **Shop character** (your idea): `render/character.py` `make_character(providers, shop_id, shop)` designs the
  shop's recurring person with Gemini (name, look, personality, catchphrase) and draws a reference portrait with
  Nano Banana (about Rs 3.6, once per shop). Store the returned dict with the shop (e.g. `shops.character` jsonb:
  `{name, description, personality, catchphrase, image_asset_id}`; schema change needs both of us) and pass it to
  `plan_story(..., character=char)` and `story_to_spec(..., character=char)`. Shots with `"character": true` send
  the portrait plus the product photo to Nano Banana for the first frame, so she looks the same in every reel;
  the video model animates that frame. App: a "Your character" card in setup (portrait, name, "Naya banao",
  or the owner describes one in her own words: `make_character(..., description="...")`).
- **Expressive voice**: `render/voice.py`. The story planner writes emotion tags inside lines
  (`[sighs] Diwali kal hai... [frustrated] kuch nahi hai!`) and a `voice_style` per shot. `VOICE_ENGINE` in
  `.env`: `gemini` (default with a fal key, decided 18 Dec 2026 as the cheaper of the two good voices: Gemini 3.8
  Flash TTS, voice `GEMINI_TTS_VOICE`, default Kore, $0.045 per 1,000 characters, about Rs 1 a reel),
  `elevenlabs` (Eleven v4, reads the tags in place, $0.08 per 1,000; voice `ELEVENLABS_VOICE`, default Aria) or
  `sarvam` (Bulbul, flat; also the fallback). Captions never show the tags.
  All three read Hinglish word for word in our test; Gemini's Leda voice added words, so don't use it. Samples:
  `output/voices/compare_*.mp3` on Shardul's laptop. App: a voice picker in settings and a "kaise bole" box
  (`voice.style`) in each scene editor.

**P0g. Trend, festival and event reels; better voice; more cuts** (19 Dec 2026, Shardul; engine done, tested
live at preview quality: "Aura Loss Meter" trend on India vs Sri Lanka match day, 19 s, Rs 36)
- **Trends** (`worker/render/trends.py`): `fetch_trends(area, city, category=)` searches Google (Gemini 3.8 Flash
  with Search grounding) for what is spreading right now: named viral formats, memes and edit styles, brand
  moment-marketing, and festivals, seasons and local events in the next 3 weeks. Each trend comes back with a
  recipe (hook, shot pattern, on-screen text, voice, pacing, sound, look), `fits`, `caution` and `sources`.
  Cached per area per day in `media/trends/` (one search serves every shop in the area; about Rs 1 to 6 a day).
  `rank_trends(trends, shop)` orders them for a shop. Our first live run (19 Dec 2026, Paschim Vihar) found "Just a
  Chill Guy", "Aura Loss Meter", "67", "Nihilist Penguin", Christmas, a New Year sale and the India vs SL T20Is.
- **Reels in a trend**: `plan_story(..., trend=t, moment=m)`: the reel follows the trend's recipe, set in a
  festival or event if one is given. We copy the mechanic, never a character, artwork, song or trademark.
  `story["trend_sound"]` is a trending audio the owner can add inside Instagram (we never mix it in).
- **App (your part)**: the "Reel banao" screen shows idea cards built from `rank_trends`: the trend's name,
  `what_it_is`, `example_hook`, when, and a "+ festival/event" chip to combine one trend with one moment. A
  "Naye trends" button calls `fetch_trends(..., refresh=True)`. Run `fetch_trends` once a day per area from the
  job runner (a cron job) so the cards open instantly.
- **Voice**: Gemini 3.8 Flash TTS now runs on Google directly with the Gemini key (no fal needed, about Rs 0.4 a
  reel). Gotcha found in testing: a plain "Say it like this: ..." prompt gets read out loud; `render/voice.py`
  uses a profile / director's notes / transcript layout that speaks only the line.
- **More cuts, almost free**: the still check also marks 1 or 2 detail boxes per still (`source.ai_cuts`), and
  the shot cuts wide, then to those close-ups. Story reels are now 7 shots of about 2.5 s by default, about half
  with no voice line. App: nothing needed; a "close-up cuts" toggle in the scene editor is optional (empty
  `ai_cuts` turns them off).

**P0f. Cast, voices per person, critic, still check, game reels** (19 Dec 2026, Shardul; engine done, tested live
at preview quality: 5 shots, 18 s, Rs 37. Background and the gap check against your V1 plan:
`docs/game-style-research.md` on `shardul/video-engine`)
- **Top up fal first.** The balance ran out on 19 Dec 2026 ("Exhausted balance"), so video, Lyria music, Gemini
  TTS and HeyGen all stop until it is topped up. Voice falls back to Sarvam and music is skipped, so reels still
  render (preview quality needs no fal).
- **Cast** (your plan's five customer characters): `render/cast.py`, `make_cast(providers, shop_id, shop, n)`
  designs n recurring customers (name, role, look, personality, catchphrase, gender), draws one portrait each
  (about Rs 3.6) and gives each their own Gemini TTS voice. Store them with the shop and pass `cast=` to
  `plan_story` and `story_to_spec`. App: a "Cast" card in setup next to the brand character (swap, rename,
  "Naya banao").
- **A voice per speaker**: `scene.voice.speaker` is `narrator` (Kore), `brand` (the brand character's `voice`,
  e.g. Aoede) or a cast id (`c1`...). The planner fills it. App: a speaker picker in the scene editor.
- **Critic pass**: `plan_story(..., critic=True)` scores the script 1 to 10 (`prompts/story_critic.md`); below 7
  the story writer writes a second draft from the critic's notes. The result is in `story["review"]`
  {score, problems, rewritten}. Costs about Rs 0.3. App: nothing needed; optionally show "AI director: 8/10".
- **Still check**: every first frame is checked by Gemini (hands, faces, text in the image) and re-made once
  with the problems named; if it still fails, `scene.render.error` says why (show it on the storyboard card).
  `STILL_QA=0` turns it off.
- **Shop interior and logo**: `story_to_spec(..., interior_asset_id=, logo_asset_id=)`. In-shop shots
  (`source.in_shop`, set by the planner) use the shop's real interior photo, so locals recognise the place; the
  real logo is pasted on the last shot (never drawn by AI). App: ask for one interior photo and the logo in setup.
- **Game reels** (`plan_story(..., fmt="game")`): everyday problems as a video-game mission, the format behind the
  "GTA-style" and "Roblox-style" trend. `scene.game` holds any of `mission` (NEW MISSION card on the hook),
  `intro` (freeze frame plus name card "MEERA DIDI · LVL 99 Fitting Boss"), `xp` ("+100 DRIP" popup) and
  `complete` (MISSION COMPLETE, objectives ticked), all drawn by us with our own sounds (`render/game.py`).
  Generic game words only: never a game's name, logo, font, screens or phrases. App: a format choice on the
  idea card ("Story" or "Game mission"), and in the scene editor the mission title, objectives, name tag and
  XP text are editable fields.

**P0e. Transitions, camera angles, better lip sync** (18 Dec 2026, Shardul; engine done, tested live)
- **Transitions**: `scene.transition` now also takes `whip_left`, `whip_right`, `zoom`, `slide_up`, `dissolve`,
  `flash`; the scene blends the previous scene's last frame into its first 0.35 s (`render/transitions.py`), so
  scenes still render on their own. The story planner returns `transition_in` per shot, matched to the camera
  move. App: a transition picker per scene (icons), default the planner's choice.
- **Angles**: a story shot with `angle_of_previous: true` and `angle` ("close-up on her hands") becomes
  `source.angle_of` + `source.angle`: its first frame is the previous shot's frame re-shot from that angle by
  Nano Banana (same people, light, place), and it cuts straight in. App: "Naya angle" button on a scene adds
  such a shot after it (owner picks close-up / wide / low angle / over the shoulder, or types one).
- **Lip sync**: talking shots default to HeyGen Avatar 6 Turbo on fal (`LIPSYNC_ENGINE=heygen`, decided
  19 Dec 2026): the whole talking clip is made from the first frame and the voice, face and head move with the
  words, 1080p, $0.05 per second of voice (about Rs 17 a line). `h3` (H3 Max Lip Sync, similar look, Rs 38, 5 s
  minimum) and `latentsync` (mouth only, Rs 2) remain options.

**P0d. Cheaper reels: preview first, video only where it matters** (18 Dec 2026, Shardul; engine done)
- `story_to_spec(..., animate="key")` (default): paid video only on the hook, the reveal and talking shots; the
  other shots show their still with a slow zoom (`source.ai_use_still`). `animate="all"` animates every shot.
- Reel `quality`: `preview` (no video, stills with zoom: about Rs 23 for a 5-shot reel), `draft` (video at 480P,
  $0.025/s) or `final` (768P, $0.04/s). Final re-makes 480P draft clips unless `source.keep_draft` is true.
- App flow: show the **preview** first (owner fixes the story, text and stills cheaply: Rs 3.6 a still), then
  "Video banao" renders **final**. Offer **draft** only when the owner wants to check the motion first; after a
  draft, each shot gets "Ye theek hai" (keep_draft, no extra cost) or "HD mein banao" (re-make at 768P, the new
  take can differ a little). Per shot, "Video banao" / "Photo hi theek hai" toggles `ai_use_still`.

**P0c. Lip sync for the character's lines** (18 Dec 2026, Shardul; engine done, tested live: about Rs 21 a talking
shot including its new first frame and clip; the lip sync itself about Rs 2)
- The story planner returns `speaker` per shot (`character`, `narrator`, `other`). When the character speaks on
  screen, `story_to_spec` sets `source.lip_sync`, asks for chest-up framing with her face clear, and the text goes
  to the lower third. After the clip is made, `render/lipsync.py` (LatentSync on fal) syncs her mouth to the voice.
  If it fails, the shot keeps the plain clip.
- App: a "Bolti hui" (speaking) toggle per scene in the scene editor (`source.lip_sync`).
- Ideas from the repo research (not built yet, decide together): `docs/reel-repos-research.md`.

**P0a. Story reels: the new main reel flow** (18 Dec 2026, Shardul; engine done, tested live: 5 shots, 17 s, Rs 81)
Shardul decided: reels are made fresh by the AI from a story, not cut from uploaded clips, and the product may be
AI-enhanced as long as its design stays recognisable (golden rule 1 is changed in `CLAUDE.md`).
- `render/story.py`: `plan_story(providers, shop, topic, festival, product_photo=...)` (Gemini, prompt
  `prompts/story_mediator.md`: concept, hook / build / reveal / proof / cta, each shot with first frame, camera,
  action, text, voice) and `story_to_spec(story, shop_id, product_asset_ids, brand=..., brand_local=...)`.
- Each shot is an `ai_shot` with `product_mode: "staged"` (Nano Banana stages the product photo in the scene,
  `providers/stage.py`) and `ai_motion` (camera and action for H3 Max Turbo, real motion at 24 fps).
- In `reel_plan`: use `plan_story` + `story_to_spec` instead of the clip-based script (keep the old path for
  owners who want only their own footage). Weekly ideas should be story concepts (problem and answer, POV,
  before/after, making of, comparison, countdown).
- App: show the story (concept + shots) before spending; each shot card has the first frame, "Shot badlo"
  (edit first frame / camera / action, re-makes only that shot, about Rs 15) and the text and voice editors.
- Cost: about Rs 16 a shot (Rs 3.4 image + Rs 11 to 14 video). Count it against the shop's monthly limit.
- Music: `render/ai_music.py` `add_ai_music(spec, story["concept"], costs)` makes a fresh instrumental for the
  reel with Lyria 3 on fal (about ₹3.7, commercial use, no vocals), levelled and lowered under the voice. Call it
  after `story_to_spec`; log its cost. The owner can still pick a library track or upload one instead.
- Tuned 18 Dec 2026 after the first live reel: every shot uses the poster layers (shop tab on the first and last),
  shots open with a zoom-punch and a soft flash and keep a slow push-in, the hook asks for big motion, voice lines
  are 5 to 9 words, and every first frame is set in Delhi with Indian people (the model drifted to a Western shop).
- Try it: `python scripts/story_reel.py PRODUCT.png "Diwali blouse collection" --shop "..." --festival diwali`.

**P0. Fix now: why reels came out flat and AI video was never used** (found 18 Dec 2026, Shardul)
1. **`.env`: `FAL_VIDEO_MODEL` pointed to Hailuo 2.3 Fast.** Hailuo only takes 6 or 10 s, so every scene video
   failed and fell back to MiniMax H3 (minimum 5 s, about ₹28 a clip). Set
   `FAL_VIDEO_MODEL=minimax/h3-max-turbo/image-to-video` in your `.env` (about ₹12 for a 3 s clip).
2. **Install the worker requirements** (`pip install -r worker/requirements.txt`): without `google-genai` every
   Nano Banana image fails before the call, so no AI scene can start.
3. **The prompts told Gemini to avoid AI scenes** ("prefer real clips", "use one only where real clips cannot set
   the mood", the ₹21 warning), and an AI scene could never show the product, so reels were mostly the same
   uploaded clip. New engine features fix the product part:
   - **AI scene with the real product on top:** `source.product_asset_id` (a product photo). The AI makes only the
     moving background (Nano Banana still, then H3 Max Turbo); the photo is cut out and laid over it with its
     original pixels (`product_motion`: rise, float, still; `product_scale` 0.3 to 0.9). Golden rule 1 holds.
   - **`render/plan.py` `finish_plan()` now adds AI video to every reel:** photo scenes (hook first, then the
     last) become AI scenes with the product on top, with background prompts from `data/ai_scenes.json`
     (festival, then shop type). `AI_SCENES_PER_REEL` (default 2). Call `finish_plan` in `reel_plan`.
   - In `prompts/reel_script.md`: drop the "prefer real clips / avoid AI" lines; ask for 2 AI scenes per reel
     with `product_asset_id` set to the best product photo, `ai_prompt` describing only the setting.
4. **The design was plain** compared with good shop creatives (Scalio's posts): one line of text on a photo.
   New **poster** style (`text_style: "poster"`, also for posts: `make_post(..., style="poster", brand=...,
   brand_local=...)`): brand tab, kicker with burst marks, huge two-colour headline, sub-line on a yellow ribbon,
   a rich AI-made set behind the product. Markup: `kicker | headline with *key word* | sub-line`.
   - Prompts: write all three parts; headlines as questions, comparisons or guides ("Mithai ya Cake? Kaise
     Chunein"), Roman Hinglish unless the shop chose a script.
   - Fill `spec.brand_name` and `spec.brand_local` from the shop in `reel_plan`; pass `brand`/`brand_local`
     to `make_post` in `post_generate`. Make `poster` the default style for posts and reel covers.
   - App: allow up to 3 AI scenes (`MAX_AI_SHOTS` in `ai/tasks.py` and `app/src/lib/reel.ts`), and show the
     product picker and motion on AI scenes (fields are in `EDIT_FIELD_HELP`).

**P4d. Music and quick tips** (new, 18 Dec 2026; engine side done on `shardul/video-engine`).
- In `reel_plan`, replace the style-only fallback with one call that also sets the music:
  `from render.plan import finish_plan` then
  `spec = finish_plan(spec, shop["category"], template, ai_style=..., ai_mood=..., instagram_audio=...)`.
- Ask Gemini in `prompts/reel_script.md` for `music_mood` (one of the moods in `data/music.json`) and
  `instagram_audio`: up to 3 popular songs that fit the reel, each `{song, why, search}`. These are suggestions
  for the owner to add inside Instagram's music picker; they are never mixed into our video.
- App, reel screen, "Music" sheet:
  - "In the reel": the suggested library tracks (`music_suggestions` in the `reel_render` result) with a play
    button, "upload your own", "no music"; sliders for music volume (`music.volume`) and voice volume
    (`voice.volume`); "lower music when talking" (`music.duck`); start point (`music.start_s`).
  - "Add in Instagram": the `instagram_audio` list with a copy button for the search phrase, and a note that
    if they add a song in Instagram, they should pick "no music" here (so the two don't clash).
  - Changing music queues `reel_render`; only the final mix is redone (about 1 s).
- App, reel screen: show `tips` from the `reel_render` result ("Sujhav"), each with a button that opens that
  scene's Customize panel at `field`.
- New reel formats in `data/trend_templates.json`: `one-piece-three-looks` and `owner-says` (both `active: false`;
  turn on when you like).

**P5. Uploads to R2** (when the Cloudflare key arrives). `worker/storage.py`: `put`, `fetch_to_local` and `public_url` in R2 mode, and app uploads with presigned URLs. Keep the local mode working.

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

- [ ] `worker/providers/fal_video.py`: `FalVideo.image_to_video` (see "Video work split" above).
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
| `worker/providers/fal_video.py` | `FalVideo.image_to_video` (H3 Max Turbo, fallback MiniMax H3) |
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
4. Day 4: real H3 Max Turbo clips work and `reel_script` output fits the scene format.
5. Day 5: the smart edit patch matches what the renderer expects.
