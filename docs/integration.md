# Hooking reelkit into the reel_maker worker

Written 20 Dec 2026 for milestone 7. Nothing on `main` or the worker has been changed: `version_2` is a separate
branch with its own history. This page says exactly what the worker has to do once you decide to bring reelkit in.

## The call

```python
from reelkit.api import render_reel

result = render_reel(
    shop={"name": ..., "name_local": ..., "area": ..., "whatsapp": ..., "logo": "/tmp/job/logo.png"},
    images=["/tmp/job/product.png"],          # the owner's photos, the product photo first
    template=None,                             # T1..T5; None = T5 if the owner gave an offer, else T1
    product="maroon zari blouse",              # what to promote, in the owner's words
    facts={"prices": [...], "offers": [...], "claims": [...]},   # only what the owner confirmed (golden rule 3)
    theme="Diwali",
    out_dir="/tmp/job/out",
    on_cost=insert_cost_row,                   # called once per model call, as it happens
)
# result.ok, result.mp4, result.duration, result.paid_calls, result.cost_inr, result.problems, result.notes
```

`out_dir` gets `reel.mp4`, `story.json` (the reel as rendered, editable), `qa.json` and `result.json`.

## A worker job, step by step

1. Download the shop's photos and logo from Supabase storage into a temp folder.
2. Call `render_reel` as above. Keep `preview=False` for the reel the owner posts; `preview=True` (540x960, about
   10 s) is for a quick look.
3. In `on_cost`, insert the row into `costs`. The row has the table's columns and a few more:

   | Row key | `costs` column | Notes |
   | --- | --- | --- |
   | `provider` | `provider` | always `google` here |
   | `model` | `model` | `gemini-nano-banana-3`, `gemini-3.1-flash-lite`, or `mock` |
   | `units` | `units` | images, or calls for the director |
   | `cost_inr` | `cost_inr` | 0 for mock, cached images and the free Gemini key |
   | `mode`, `what`, `cached`, `unit` | (none) | keep in a log, or add columns later by agreement |

   Insert only rows with `mode == "live"` if mock rows should stay out of the table. The shop's monthly limit
   (`MONTHLY_COST_LIMIT_INR`) should be checked before the call: a reel costs at most
   `NB_MAX_IMAGES_PER_RUN` images, about ₹3.1 each.
4. Upload `reel.mp4` and `story.json` to the reel's storage path. If `result.ok` is false, show
   `result.problems` to the owner instead of the reel; `result.notes` are warnings she can ignore.

## Settings

The worker's `.env` needs the names in `version_2/.env.example`:

- **Free key:** `GEMINI_FREE_API_KEY` must come from an AI Studio project with no billing linked.
- **Paid key:** `GEMINI_API_KEY` is the paid one, used only for Nano Banana.
- **Paid images:** these run only when both `PROVIDER_MODE=live` and `ALLOW_PAID_CALLS=true`. Each run is capped by
  `NB_MAX_IMAGES_PER_RUN` (default 6) and each day by `NB_MAX_IMAGES_PER_DAY` (default 30). The cap is taken before
  the call and kept if the call fails.
- **Cache:** set `REELKIT_CACHE` to a folder that lasts between jobs. Staged images are cached there by photo +
  prompt + model, so a re-render never pays twice. Real-ESRGAN and depth results are cached there too.
- **Threads:** `REELKIT_THREADS=2` on a 2-core server.

Install: `pip install -r version_2/requirements.txt`, then put `version_2` on the worker's `PYTHONPATH` (or
`pip install -e version_2`). The model files (BiRefNet lite, Depth Anything V2 Small, Real-ESRGAN x4plus) go in
`reelkit/models/` as its README says.

## Before the first paid run

- The image cost uses Google's list price ($0.0336 per 1K image plus input and thinking tokens, ₹92 to the dollar).
  Check it against the bill after the first real reel and correct `USD_TO_INR` or the prices in `reelkit/stage.py`.
- The design check (does the staged picture keep the blouse's design?) is a look by Gemini on the free key. It has
  not run live yet; read its first verdicts by eye.
- The character changes from shot to shot in T2 and T4: a reference picture of the shop's own character is not built
  yet (the plan makes it once per shop).

## Shared contracts

No shared file changed: not `docs/contracts.md`, `db/schema.sql` or `worker/models.py`. Using the extra row keys as
columns, or a new job type for reels made this way, is a contract change for both of you to agree on (golden
rule 8).
