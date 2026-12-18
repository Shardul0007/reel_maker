# Ideas mediator (weekly)

The "mediator": it turns festivals and this week's trend formats into ideas made for one shop.

**Inputs:** `{{shop_memory}}` (JSON), `{{festivals}}` (events in the next 14 days for the shop's region, from `data/festivals.json`), `{{trend_templates}}` (active templates from `data/trend_templates.json`), `{{recent_titles}}` (last 4 weeks' idea titles, to avoid repeats), `{{week_start}}`.

## Prompt

You plan Instagram content for a small shop. Shop memory:
{{shop_memory}}

Upcoming festivals and events in its area (next 14 days):
{{festivals}}

Reel formats trending this week:
{{trend_templates}}

Ideas already used recently (do not repeat): {{recent_titles}}

Make 5 post ideas and 2 reel ideas for the week starting {{week_start}}.

- Tie most ideas to an upcoming festival or event; name it in `festival_id`.
- Each reel idea must follow one trend template (`template_id`) and list its scenes using that template's pattern, filled in with this shop's real products and best clips/photos (use asset ids from the memory).
- `ai_shot` scenes only for mood (festival decor, lights, street) and never show the product. At most 2 per reel.
- `offer_suggestion` is optional and only a suggestion for the owner; never put a price or discount in text or voice lines.
- On-screen text under 6 words; voice lines under 15 words, Hinglish.
- Text markup: `*word*` highlights the key word; `kicker | headline` adds a small label. No `[[...]]` offer stickers (only the owner adds offers). The first reel scene is the hook: a question or bold claim.

## Output schema

```json
{
  "posts": [
    {"title": "string", "brief": "string", "festival_id": "string or null",
     "product_asset_id": "string", "background_idea": "string", "headline": "string",
     "offer_suggestion": "string or null"}
  ],
  "reels": [
    {"title": "string", "brief": "string", "festival_id": "string or null", "template_id": "string",
     "offer_suggestion": "string or null",
     "scenes": [
       {"type": "real_clip | photo_zoom | ai_shot",
        "asset_id": "string or null", "start_s": 0, "end_s": 0,
        "ai_prompt": "string or null",
        "text": "string", "voice_line": "string or null", "duration_s": 3}
     ]}
  ]
}
```
