# App (Next.js)

Owner: partner. Mobile-first installable web app (manifest + icons; "Add to Home screen" on the phone). Big buttons, Hinglish labels, very little typing.

Next.js 16.5 (App Router, `src/`), Tailwind 4, `@supabase/supabase-js` on the server only. Read `AGENTS.md`: this Next.js version differs from older docs; the bundled guides are in `node_modules/next/dist/docs/`.

## Run it (demo, on the laptop that runs the worker)

Settings come from the **repo-root `.env`** (the same file as the worker). Nothing is `NEXT_PUBLIC_`; the browser gets no keys.

```bash
# terminal 1: worker HTTP API
cd worker && uvicorn main:app --port 8000
# terminal 2: job runner (slow work: memory, ideas, posts, reels)
cd worker && python jobs.py
# terminal 3: the app
cd app && npm install && npm run dev        # http://localhost:3000 ; phone on the same Wi-Fi: http://<laptop-ip>:3000
```

Needs in `.env`: `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `WORKER_URL`, `WORKER_SHARED_SECRET`, and `STORAGE_BACKEND` (`supabase` or `local`).
Optional: `APP_PASSCODE` (set it before the app is reachable from outside the laptop: every API route uses the Supabase secret key).

Microphone and the share sheet need HTTPS (or `localhost`). On a phone over plain `http://<laptop-ip>` they are blocked by the browser; use a tunnel with HTTPS for the demo (for example `cloudflared tunnel --url http://localhost:3000`) together with `APP_PASSCODE`.

## Rules

- The browser never calls a model or holds an API key. Route handlers (`src/app/api/...`) talk to Supabase with the secret key and to the worker with `X-Worker-Secret`.
- Uploads: `POST /api/uploads` returns a signed Supabase Storage upload URL; the browser PUTs the file straight to the bucket (50 MB per file on the free plan), then `POST /api/assets` records it. In `local` mode the file goes to `PUT /api/uploads/{id}` and lands in `LOCAL_MEDIA_DIR`.
- Files are shown through `GET /api/media/{asset_id}` (a redirect to a short-lived signed URL, or a local stream with Range support).
- Slow work = insert a row in `jobs` (`src/lib/jobs.ts`), then poll `GET /api/jobs/{id}` every 2 s. Only one active job per reel or post, and no edits to a reel while a job runs (the worker writes the spec).
- Any price or offer needs an explicit owner confirmation tap before it is used: post offers (`owner_confirmed_offer`, cleared whenever the offer text changes) and smart-edit patches with `needs_owner_confirmation`. AI offer suggestions are never copied into a post.
- Redos: `FREE_REDOS_PER_ITEM` free per post and per reel (AI stills); after that the API answers 402 and the app asks before spending.

## Screens

| Screen | Path | Backend |
| --- | --- | --- |
| Pick or add a shop (no login in the demo) | `/` | `shops`, cookie `rm_shop` |
| Home: steps, new post/reel, monthly AI spend | `/` | `GET /api/shop` |
| Shop setup: 15 photos, 4 videos, voice note with "Maine samjha" read-back (Sahi hai / Badlo), "Samjho" | `/setup` | uploads, `POST /ai/voice-note`, job `shop_memory` |
| Ideas board: 5 posts + 2 reels tied to festivals; approve or skip | `/ideas` | job `ideas_generate`, `ideas` |
| Post: product photo, headline, offer + confirm, make/redo, caption, share, posted tick | `/posts/[id]` | job `post_generate`, `POST /ai/caption` |
| Reel plan: scene cards, reorder/add/delete, AI scene card (still first, then "Video banao" or "Photo hi theek hai"), render, undo, share | `/reels/[id]` | jobs `reel_plan`, `scene_ai_still`, `scene_render`, `reel_render`; `reel_versions` |
| Scene editor: fields, voice preview, smart edit (type or hold-to-speak with the browser's speech recognition), change + cost shown first | `/reels/[id]/scene/[sceneId]` | `POST /ai/smart-edit`, `POST /tts/preview` |
| My content: posts and reels, posted tick and date | `/content` | `posts`, `reels` |

Admin: the Supabase dashboard.
