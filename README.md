# reel_maker

AI posts and reels for small shops in Delhi. The owner uploads photos and videos (or just speaks), picks an idea, and gets posts and reels she can edit scene by scene and share to Instagram and WhatsApp.

**Start with [`CLAUDE.md`](CLAUDE.md)**, then [`docs/TASKS.md`](docs/TASKS.md).

**Partner: your task list is [`docs/PARTNER_TASKS.md`](docs/PARTNER_TASKS.md).**

## Status

- 17 Dec 2026: repo set up with docs, contracts, schema, data, prompt drafts and a worker skeleton with mock providers.
- 17 Dec 2026: video engine done in mock mode on branch `shardul/video-engine` (not merged yet).
- Next: partner's APIs, AI tasks and app (`docs/PARTNER_TASKS.md`).

## Quick start

```bash
git clone https://github.com/Shardul0007/reel_maker.git
cd reel_maker
cp .env.example .env          # fill in keys later; mock mode works without them
```

Worker: [`worker/README.md`](worker/README.md). App: [`app/README.md`](app/README.md).

## Who does what

| Person | Owns |
| --- | --- |
| Shardul | Video and media engine: scene rendering, joining, per-scene re-render, compositing, cut-out, text overlays, job runner |
| Partner | All API accounts and keys, provider clients (Gemini, Nano Banana 3, fal video, Sarvam), prompts and AI tasks, the Next.js app, Supabase setup (database and file storage) |

Details and the day-by-day plan: [`docs/TASKS.md`](docs/TASKS.md).
