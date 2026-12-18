# App (Next.js)

Owner: partner. Not created yet. Create it here with:

```bash
npx create-next-app@latest app --typescript --tailwind --app --eslint --src-dir --use-npm
```

(Run from the repo root; if the folder already has this README, move it aside first or let the tool merge.)

Make it an installable web app (manifest + icons) so owners can add it to their home screen. Mobile-first: owners use phones. Big buttons, Hinglish labels, very little typing.

## Rules

- The browser never calls a model or holds an API key. Server routes (`src/app/api/...`) talk to Supabase with the service role key and to the worker with `X-Worker-Secret`.
- Uploads: a server route creates the `assets` row and returns a signed Supabase Storage upload URL; the browser uploads straight to the bucket (50 MB per file on the free plan).
- Slow work = insert a row in `jobs`, then poll it (or Supabase Realtime) and show progress.
- Any price or offer needs an explicit owner confirmation tap before it is used.

## Screens (demo)

| Screen | What it does | Backend |
| --- | --- | --- |
| Shop setup | Upload 15 photos and 4 videos; record a voice note | assets + Supabase Storage; `POST /ai/voice-note`; job `shop_memory` |
| Summary read-back | Shows and plays "Maine samjha: …"; buttons Sahi hai / Badlo | `voice_notes`, summary audio |
| Ideas board | This week's 5 post ideas and 2 reel ideas, tied to festivals; approve or skip | job `ideas_generate`; `ideas` |
| Post | Pick product photo, see generated post, edit headline, confirm offer, redo background (3 free redos) | job `post_generate`; `posts` |
| Reel plan | Scene cards: type, text, voice line, preview frame or AI still; reorder, add, delete; Render | job `reel_plan`, `scene_ai_still`, `reel_render` |
| Scene editor | Edit one scene's fields, or smart edit box (type or hold-to-speak); shows the change and cost first | `POST /ai/smart-edit`, job `scene_render` |
| My content | Everything made, download, share sheet, "posted" tick with date | `posts`, `reels` |

Admin: use the Supabase dashboard for the demo (shops are created by hand there).
