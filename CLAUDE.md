# CLAUDE.md

Read this first. It is the context for anyone (or any Claude) working in this repo.

> **Partner (APIs, AI and the app)? Your task list is [`docs/PARTNER_TASKS.md`](docs/PARTNER_TASKS.md). Start there.**
> **Video model decided 18 Dec 2026: H3 Max Turbo on fal.** Remaining video work and who does what: "Current work split" in `docs/PARTNER_TASKS.md`.
> Shardul's video engine is on branch `shardul/video-engine` (not merged yet); don't edit `worker/render/` or `worker/jobs.py`.

## What we are building

**reel_maker** is an app for small and mid-size physical shops in Delhi (blouse and clothing boutiques, jewellers, sweet shops, cafes, salons). A shop owner uploads photos and short videos of her shop, can speak instead of type, and gets ready-to-share Instagram posts and reels. She can edit every reel **scene by scene**.

We start with one area (Jwala Heri / Paschim Vihar, West Delhi). The first test shop is a family member's blouse boutique. A creator marketplace (shops booking local creators) comes later; it is **not** part of the demo.

Current goal: **a working demo in one week** (two people, each with Claude Code), then a pilot with 8 to 12 shops.

## Read these docs

| File | What it holds |
| --- | --- |
| `docs/PARTNER_TASKS.md` | **Partner's step-by-step checklist and every `TODO(partner)` in the code** |
| `docs/TASKS.md` | Who owns what, the 7-day plan, what "done" means each day |
| `docs/architecture.md` | How the system fits together, scene-based reels, smart edit, ideas mediator |
| `docs/contracts.md` | **The shared interfaces**: reel/scene JSON, job types, provider interfaces, worker HTTP API, storage paths |
| `docs/pipeline.md` | What the shop owner sees at every step |
| `docs/models-and-costs.md` | Every model, its price, accounts, budget, free-tier rules, credits |
| `docs/research-and-decisions.md` | Full market research, competitors, platform and legal rules (background) |
| `db/schema.sql` | Supabase tables |
| `data/` | Festival calendar and trend templates (edited by hand) |
| `prompts/` | Draft prompts for every Gemini task |
| `docs/reel-recipe.md` | What makes reels watchable (research), text styles and markup |

## Repo map

```
app/        Next.js web app (installable on phones). Owner: partner.
worker/     Python service: AI calls, image and video work, rendering. Shared, see below.
  worker/providers/   API clients (Gemini, Nano Banana 3, H3 Max Turbo on fal, Sarvam). Owner: partner.
  worker/ai/          Gemini tasks that use prompts/. Owner: partner.
  worker/render/      Scene and reel rendering, compositing, cut-out. Owner: Shardul.
  worker/jobs.py      Job runner. Owner: Shardul.
db/         Supabase schema.
data/       Festivals and trend templates.
prompts/    Prompt drafts.
docs/       Everything we decided.
```

## Golden rules (do not break these)

1. **The product must look its best and stay recognisable.** (Changed 18 Dec 2026, Shardul's decision; was "never regenerate product pixels".) The AI may stage and re-draw the product inside fresh scenes (Nano Banana 3 with the product photo, then the video model), but its design stays faithful: same item, cut, colours, pattern and embroidery (`worker/providers/stage.py`). The cut-out overlay (original pixels) stays available as `product_mode: "overlay"`.
2. **API keys live only on the server** (the worker's `.env`). The browser never calls a model. Never commit `.env`.
3. **Prices and discounts come only from the owner.** AI may suggest an offer; nothing with a price is published until she confirms it.
4. **Log the cost of every model call** in the `costs` table. Each shop has a monthly limit (`MONTHLY_COST_LIMIT_INR`) and 3 free redos per item.
5. **A reel is a list of scenes.** Each scene renders to its own file. Editing a scene re-renders only that scene, then re-joins. See `docs/contracts.md`.
6. **Free Gemini tier only with our own test data.** Google may use free-tier data. Real shops' photos go through the paid tier.
7. **Mock mode must keep working.** If an API key is missing or still a placeholder, the provider falls back to its mock, so anyone can run the whole pipeline without keys.
8. **Change a contract only with both people agreeing.** Edit `docs/contracts.md` in the same PR and say so in the PR description.

## Models (decided 17 Dec 2026)

| Job | Model | Cost |
| --- | --- | --- |
| Shop memory, ideas, captions, summaries, smart edit | Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`) | Free tier while building |
| Post backgrounds, AI-scene stills | Nano Banana 3 (`gemini-nano-banana-3`), 1K | About ₹3 per image |
| AI video shots (no product) | H3 Max Turbo, 768p, image-to-video, on fal (`minimax/h3-max-turbo/image-to-video`); fallback MiniMax H3. Tested 18 Dec 2026: `docs/video-model-test.md` | $0.04 per second (about ₹19 per 5 s); about 25 s per clip |
| Owner's voice notes to text | Sarvam Saaras | About ₹0.5 a minute |
| Voiceover (expressive, emotion tags) | Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts`) on Google directly with the Gemini key (19 Dec 2026; fal's copy is the second try), narrator Kore, each character their own voice; ElevenLabs Eleven v4 or Sarvam Bulbul v4 as options | About $0.002 per 10 s of speech (about ₹0.4 a reel; doubles on 1 Jan 2027) |
| Trends, festivals, events per area | Gemini 3.8 Flash with Google Search grounding, shaped by Gemini 3.1 Flash-Lite (`worker/render/trends.py`), once a day per area; added 19 Dec 2026 | About ₹1 to ₹6 a day per area; first 5,000 searches a month free |
| Talking shots (lip sync) | HeyGen Avatar 6 Turbo on fal (`LIPSYNC_ENGINE=heygen`); H3 Max Lip Sync or LatentSync as options; chosen 19 Dec 2026 | $0.05 per second of voice (about ₹17 a talking shot) |
| Read-back, Hindi fallback voice | Sarvam Bulbul v4 | ₹2 per 1,000 characters |
| Reel background music (fresh per reel, instrumental) | Lyria 3 on fal (`fal-ai/lyria3`), 30 s, commercial use; added 18 Dec 2026 | $0.04 per track (about ₹3.7) |
| Product cut-out | BiRefNet via `rembg` | Free |
| Assembly | FFmpeg; text overlays with FFmpeg drawtext + HarfBuzz (clean Hindi) | Free |

## How to run (once code exists)

- Worker: see `worker/README.md` (Python 3.10+, FFmpeg on PATH, `pip install -r worker/requirements.txt`, copy `.env.example` to `.env`).
- App: see `app/README.md`.

## Working together

- Branches: `shardul/<topic>` and `partner/<topic>`; merge to `main` through pull requests.
- Each person touches only the folders they own. Shared files (`docs/contracts.md`, `db/schema.sql`, `worker/models.py`) change only by agreement.
- Write dates as absolute dates (for example 20 Dec 2026), never "next week".
