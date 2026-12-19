# Contracts (shared interfaces)

Both people build against these. Change them only together, in the same PR as the code change, and say so in the PR. The Python source of truth is `worker/models.py` and `worker/providers/base.py`; keep this file in step with them.

## 1. Reel spec (`reels.spec`)

```json
{
  "id": "reel uuid",
  "shop_id": "shop uuid",
  "title": "Christmas Blouse Showcase",
  "idea_id": "idea uuid or null",
  "festival_id": "christmas-2026 or null",
  "template_id": "japanese-text or null",
  "language": "hinglish",
  "format": { "width": 1080, "height": 1920, "fps": 30 },
  "voice": { "speaker": null, "pace": 1.0, "volume": 1.0 },
  "music": { "track": "library track id (data/music.json), an uploaded asset id, or null", "volume": 0.18, "duck": true, "start_s": 0, "mood": "festive | upbeat | calm | romantic | devotional | lofi", "instagram_audio": [{"song": "...", "why": "...", "search": "..."}] },
  "text_style": "bold_center",
  "version": 3,
  "scenes": [ "Scene objects, in play order" ]
}
```

## 2. Scene

```json
{
  "id": "s1",
  "type": "real_clip | photo_zoom | ai_shot",
  "source": {
    "asset_id": "uploaded video or photo (real_clip, photo_zoom)",
    "start_s": 2.0,
    "end_s": 6.5,
    "zoom": "in | out | pan_left | pan_right",
    "ai_prompt": "ai_shot only: what the scene shows, never the product",
    "ai_still_asset_id": "ai_shot: Nano Banana 3 still, 9:16",
    "ai_clip_asset_id": "ai_shot: H3 Max Turbo clip made from the still",
    "ai_use_still": "ai_shot: false = video clip; true = the still with a slow zoom (free). Set by the owner ('Photo hi theek hai') or by the engine after 2 failed video calls"
  },
  "text": {
    "content": "Christmas special handwork blouses", "position": "top | center | bottom", "size": "s | m | l",
    "style": null, "font": null, "scale": null, "color": null, "highlight_color": null, "outline_color": null,
    "box_color": null, "x": null, "y": null, "angle": null, "animation": null
  },
  "voice": { "line": "Is Christmas, apne look mein thoda sparkle laaiye", "language": null, "audio_asset_id": null, "audio_duration_s": null },
  "duration_s": 3.5,
  "transition": "cut | fade",
  "render": { "asset_id": null, "hash": null, "status": "pending | rendering | ready | failed", "error": null }
}
```

Rules:

- A scene's final length = `max(duration_s, audio_duration_s + 0.4)`.
- `real_clip` uses `start_s`..`end_s` of the source video; if shorter than the final length, it slows down slightly or holds the last frame.
- `ai_shot` never shows the product. At most 2 per reel.
- **Per-scene look** (added 18 Dec 2026; all optional, `null` = follow the reel's `text_style`). Written by the
  owner's Customize panel and by the AI edit. Values: `worker/models.py` `EDIT_FIELD_HELP`; choices for the app:
  `data/customize.json`.
  - `style` (a style id for this scene only), `font` (`baloo`, `rozha`, `mukta`), `scale` (0.5 to 2.0, on top of `size`)
  - `color`, `highlight_color`, `outline_color`, `box_color` (`#RRGGBB`; `box_color` set = solid box behind the text)
  - `x`, `y` (0 to 1: the dragged centre of the text block; overrides `position`), `angle` (-30 to 30 degrees)
  - `animation` (`pop`, `fade`, `words`, `none`)
  - `voice.language`: Sarvam code (`hi-IN`, `en-IN`, `ta-IN`, ...); `null` = the reel's `language`. Changing it or
    `voice.line` regenerates that scene's voice.
- **Copy style** ("format painter"): copies every look field above (not `content`) from one scene to others:
  `models.copy_text_style()`, or a `reel_render` job with `copy_style` (section 4).
- **Render hash** = SHA-256 of the JSON (sorted keys) of: `type`, `source`, `text`, `voice.line`, `voice.language`, `voice.audio_asset_id`, `duration_s`, `transition`, plus the reel's `format` and `text_style`, the caption look version, and whether the scene is first (the hook).
- **Text styles** (`text_style`, added 18 Dec 2026; no field changes, only new values; partner to confirm):
  `pop` (default look), `karaoke` (spoken-word captions, 3 words at a time), `festive`, `box`, `clean`.
  The old names still work: `bold_center` = `pop`, `label_boxed` = `box`, `thin_minimal` = `clean`.
- **Text markup** inside `text.content` (plain text still works, so nothing breaks):
  - `*word*` highlights the key word in the accent colour: `इस *दिवाली* चमकिए`
  - `kicker | headline` puts a small label above the big line: `नया | दिवाली कलेक्शन`
  - `[[20% OFF]]` adds a round offer sticker. Only text the owner confirmed (golden rule 3).
- The first scene is the hook: photo scenes get a quick punch-in on frame one and a short whoosh. If the hash equals `render.hash` and `render.asset_id` exists, skip rendering.
- Scene files: 1080x1920, 30 fps, H.264 `yuv420p`, AAC 44.1 kHz stereo, `+faststart`. Identical settings so the reel joins with the concat demuxer without re-encoding. Music is mixed in at join time.

## 3. Smart edit patch

Returned by the smart edit task; applied by the app (or worker) to one scene.

```json
{
  "scene_id": "s2",
  "changes": [
    { "field": "text.size", "value": "l" },
    { "field": "voice.line", "value": "Flat 20% off, sirf 31 December tak" }
  ],
  "needs_owner_confirmation": true,
  "cost_estimate_inr": 0,
  "explanation": "Text bada kiya aur voice line mein offer joda. Offer confirm karein."
}
```

Allowed `field` values. Demo: `text.content`, `text.size`, `text.position`, `voice.line`, `duration_s`, `source.ai_prompt`. Later: `source.start_s`, `source.end_s`, `source.zoom`, `transition`, `delete`, `move_to`.

- Any change that mentions a price, discount or offer sets `needs_owner_confirmation: true`.
- A change to `source.ai_prompt` costs about ₹21 (new still + new clip): `cost_estimate_inr: 21`.
- If the instruction cannot be expressed with allowed fields, return `changes: []` and an `explanation` suggesting buttons.

## 4. Jobs (`jobs` table)

| `type` | `payload` | Writes |
| --- | --- | --- |
| `shop_memory` | `{shop_id}` | `shops.memory` |
| `ideas_generate` | `{shop_id, week_start}` | rows in `ideas` |
| `post_generate` | `{post_id}` | `posts.cutout_asset_id`, `background_asset_id`, `final_asset_id`, `caption`, `hashtags` |
| `reel_plan` | `{reel_id}` (idea already linked) | `reels.spec` (scenes filled, and `text_style` with the AI's pick; if missing or unknown the worker picks one by rules: `render/styles.py`) |
| `scene_ai_still` | `{reel_id, scene_id}` | scene `source.ai_still_asset_id` |
| `scene_render` | `{reel_id, scene_id}` | scene `render` (creates voice, AI clip if missing) |
| `reel_render` | `{reel_id, text_style?, copy_style?: {from, to[]}}` | renders scenes whose hash changed, joins, `reels.final_asset_id`. With `text_style` (owner picked another style): sets it, bumps `version`, redraws only the text (voice and AI clips reused, nothing paid, about 5 s) |

`reel_render` result also carries `tips` (quick fixes: `render/checks.py`, each with `scene_id`, `level`, `en`, `hi`, `field`) and `music_suggestions` (up to 3 library tracks for the reel's mood).

**Music** (`spec.music`, added 18 Dec 2026): library tracks are mixed in, loudness-matched, under the voice (ducked); `voice.volume` and `music.volume` are separate sliders. `instagram_audio` are song suggestions the owner adds inside Instagram; copyrighted songs are never mixed into the video.

**AI scene with the product on top** (added 18 Dec 2026): `source.product_asset_id`, `product_motion` (rise | float | still), `product_scale` (0.3 to 0.9), `product_cutout_asset_id` (engine cache). **Trends and cuts** (19 Dec 2026): `source.ai_cuts` [[ymin, xmin, ymax, xmax] 0..1, up to 2]; story `trend`, `trend_id`, `trend_sound`, `moment`; trend objects from `worker/render/trends.py` {id, name, kind (format | meme | edit_style | audio | festival | season | event), where, when, what_it_is, why_it_spreads, recipe {hook, structure, on_screen_text, voice, shot_seconds, sound, look}, fits, example_hook, caution, sources, fetched}. **Cast, game layer, interior and logo** (19 Dec 2026): reel `cast` [{id, name, role, description, personality, catchphrase, gender, voice, image_asset_id}], `narrator_voice`, `interior_asset_id`, `logo_asset_id`; `source.cast_ids`, `source.in_shop`; `voice.speaker` (narrator | brand | a cast id); `scene.game` {mission {title, objectives}, intro {name, tag}, xp, complete {title, objectives}}; story `format` (story | game) and `review` {score, problems, rewritten}; story shot `cast`, `in_shop`, `game`; `speaker` may be a cast member's name. **Shop character and voice** (18 Dec 2026): reel `character` {name, description, personality, catchphrase, image_asset_id}; `source.with_character`; `source.lip_sync` (+ `ai_synced_clip_asset_id`, `ai_synced_from`); story shot `speaker`; reel `quality` (preview | draft | final); `scene.transition` adds whip_left, whip_right, zoom, slide_up, dissolve, flash; `source.angle_of`, `source.angle`, `source.angle_from`; story shot `transition_in`, `angle_of_previous`, `angle`; `source.ai_clip_resolution`, `source.keep_draft`; `voice.style`; voice lines may hold `[emotion]` tags. **Story shots** (18 Dec 2026): `source.product_mode` (overlay | staged), `source.ai_motion` (camera and action). **Poster look**: `text_style: "poster"`, text `kicker | headline | sub`; reel `brand_name`, `brand_local`.

Status flow: `queued → running → done | failed`. The worker sets `started_at`, `finished_at`, `error`, increments `attempts` (max 2), and writes one `costs` row per paid model call.

## 5. Worker HTTP API (quick calls)

All requests send header `X-Worker-Secret: <WORKER_SHARED_SECRET>`. JSON in, JSON out.

| Method and path | Body | Returns |
| --- | --- | --- |
| `GET /health` | | `{ok, providers: {text: "live/mock", image, video, stt, tts}}` |
| `POST /ai/voice-note` | `{shop_id, audio_asset_id}` | `{transcript, summary, summary_audio_asset_id}` |
| `POST /ai/smart-edit` | `{reel_id, scene_id, instruction}` | Smart edit patch (section 3) |
| `POST /ai/caption` | `{shop_id, post_id}` | `{caption, hashtags}` |
| `POST /tts/preview` | `{shop_id, text}` | `{audio_asset_id, duration_s}` |

## 6. Provider interfaces (`worker/providers/base.py`)

Every call returns a `ProviderResult(data, cost_inr, model)`.

| Interface | Method | Input | `data` |
| --- | --- | --- | --- |
| `TextAI` | `generate_json(task, prompt, schema, images=None, videos=None)` | prompt text, JSON schema, optional image/video bytes | `dict` matching schema |
| `ImageAI` | `generate_background(prompt, reference=None, aspect="4:5")` | prompt, optional reference image bytes | PNG bytes (1K) |
| `VideoAI` | `image_to_video(image, prompt, duration_s=5.0)`: scene length in seconds, 2 to 15, decimals allowed | 9:16 still PNG bytes | MP4 bytes (may run a little long; the engine trims it) |
| `SpeechToText` | `transcribe(audio, language="hi-IN")` | audio bytes | `str` |
| `SpeechToText` | `word_times(audio, language="hi-IN")` (optional, added 18 Dec 2026) | our own TTS audio | `[{text, start, end}]` or `None`. Sarvam: `saaras:v4`, `timestamp_granularity=word`. Used for spoken captions; the engine falls back to spreading words over the speech |
| `TextToSpeech` | `synthesize(text, language="hi-IN", speaker=None, pace=1.0)` | text | WAV bytes |

`worker/providers/__init__.py: get_providers()` returns live providers when the key is set, mocks otherwise.

## 7. Storage paths

Same layout in R2 and in `LOCAL_MEDIA_DIR` (local/mock mode):

```
shops/{shop_id}/uploads/{asset_id}.{ext}      owner's photos, videos, voice notes
shops/{shop_id}/generated/{asset_id}.{ext}    cut-outs, backgrounds, AI stills/clips, voice, scene and reel renders, posts
```

Every file has a row in `assets` with its `kind`.
