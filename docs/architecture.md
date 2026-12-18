# Architecture (demo)

Decided 17 Dec 2026. The demo does one job well: a shop owner gives photos, videos and a few words (typed or spoken) and gets posts and reels she can edit scene by scene and share.

## Pieces

```
 Phone / browser
   │  (Next.js app, installable web app; never sees an API key)
   ▼
 Next.js server routes ──────► Supabase (Postgres: shops, assets, ideas, posts, reels, jobs, costs)
   │   │                              ▲
   │   └─ signed upload URL ───► Supabase Storage (all photos, videos, audio, renders)
   │                                  ▲
   ▼  HTTP (quick AI calls)           │
 Worker (Python, FastAPI + job loop) ─┘   runs on a laptop for the demo, Cloud Run later
   ├─ providers/  Gemini text · Nano Banana 3 · H3 Max Turbo (fal) · Sarvam STT/TTS · mocks
   ├─ ai/         shop memory · voice summary · ideas mediator · caption · reel script · smart edit
   ├─ render/     cut-out · composite · text overlays · scene render · reel join
   └─ jobs.py     polls the jobs table, runs slow jobs, logs costs
```

- **Quick calls** (under ~10 s: voice-note summary, smart edit, caption) go from a Next.js server route to the worker over HTTP with a shared secret.
- **Slow work** (shop memory from videos, posts, AI stills, AI video clips, renders) is a row in `jobs`. The worker polls every 2 s, runs it, writes the result to the right table, and the app polls the row (or uses Supabase Realtime) to show progress.
- All model calls happen in the worker. That keeps every API key and every cost log in one place.

## Reels are lists of scenes

A reel is stored as one JSON spec (`reels.spec`, shape in `docs/contracts.md`). Each scene holds its type (real clip, photo with zoom, AI shot), source, on-screen text, voice line and voice audio, duration and transition, plus the file it rendered to.

Rendering rules:

- Each scene renders to its own MP4 with identical encoding (1080x1920, 30 fps, H.264, AAC) so scenes join without re-encoding.
- Voice is generated per scene; a scene's length is `max(duration_s, voice length + 0.4 s)`, so changing one voice line never knocks the others out of sync.
- One music track runs under the whole reel and dips under voice.
- Each scene has a **render hash** of everything that affects its pixels and sound. A scene re-renders only when its hash changes. Editing one scene costs a few seconds and ₹0, unless it needs a new AI shot (about ₹3 still + ₹18 clip); the app shows that cost first.
- Every saved edit writes the old spec to `reel_versions`, so the owner can undo.

## Smart edit

The owner types or says a change for one scene. Gemini Flash-Lite returns a **patch** limited to a fixed list of fields (demo: text, text size and position, voice line, duration, AI prompt). The app shows the change, the owner confirms, the patch is applied, and only that scene re-renders. A request outside the list gets buttons instead. A new price or offer is flagged `needs_owner_confirmation`.

## Ideas: festivals, trends and the mediator

- `data/festivals.json`: date, event, region, what sells. Starts with West Delhi; the region field is ready for other areas.
- `data/trend_templates.json`: 3 to 5 reel formats our team picks each week (Japanese-text reels, POV, before and after…), each with a scene pattern, text style, pace and music mood. Instagram has no API for trending reels and scraping breaks its rules, so a person picks these.
- The **mediator** prompt combines shop memory + next 14 days of festivals + this week's templates and returns 5 post ideas and 2 reel plans already split into scenes.

## Posts

Cut-out (BiRefNet) → Nano Banana 3 background (1K, 4:5, prompt from the idea) → composite the **original** product back with a soft shadow → text (FFmpeg drawtext, Hindi shaped by HarfBuzz) and logo → caption from Gemini.

## Analytics

- Demo: "My content" list with a posted tick and date.
- Pilot: Instagram Business or Creator login. Pilot shops are added as testers on our Meta app (works before App Review). Per reel: views, reach, likes, comments, shares, saves; per month: followers and top cities (accounts with 100+ followers).

## What waits for later

Login screens, Cloud Run, Instagram posting and insights, trending audio (Instagram Audio API), other regions, automatic trend finding, AI presenter, garment-on-model, creator marketplace, Google Business Profile posts, WhatsApp automation.
