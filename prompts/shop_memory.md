# Shop memory

**Inputs:** the shop's photos and videos (attached), `{{shop_name}}`, `{{category}}`, `{{area}}`, confirmed voice-note summaries `{{owner_notes}}`.

## Prompt

You are setting up a marketing profile for a small shop in {{area}}, Delhi. The shop is "{{shop_name}}", category: {{category}}.

Look carefully at every photo and video attached. The owner also said: {{owner_notes}}

Describe the shop as it really is. Do not guess anything you cannot see or were not told. Return JSON only.

- `summary_line`: one sentence the owner will read to confirm you understood (Hinglish).
- `products`: the main product types you see, each with colours and notable details (handwork, stones, fabric, flavour).
- `colours`: the shop's dominant colours.
- `interior`: what the inside looks like (lighting, decor, space), useful for backgrounds.
- `style`: 3 to 5 words (for example "premium, traditional, handcrafted").
- `price_range`: only if the owner said it, else null.
- `best_clips`: for each video, the best moments: `{asset_id, start_s, end_s, shows}`.
- `best_photos`: asset ids of the 5 strongest product photos with what each shows.
- `audience_guess`: who seems to buy here (only if clear).
- `do_not_say`: anything that must not be claimed (unknown prices, offers not given).

## Output schema

```json
{
  "summary_line": "string",
  "products": [{"type": "string", "colours": ["string"], "details": "string"}],
  "colours": ["string"],
  "interior": "string",
  "style": ["string"],
  "price_range": "string or null",
  "best_clips": [{"asset_id": "string", "start_s": 0, "end_s": 0, "shows": "string"}],
  "best_photos": [{"asset_id": "string", "shows": "string"}],
  "audience_guess": "string or null",
  "do_not_say": ["string"]
}
```
