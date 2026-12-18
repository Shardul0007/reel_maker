# Reel script (idea to scene list)

**Inputs:** `{{idea}}` (approved reel idea with draft scenes), `{{shop_memory}}`, `{{template}}` (its trend template), `{{target_seconds}}` (default 15), `{{language}}`.

## Prompt

Turn this approved reel idea into a final scene list for a {{target_seconds}}-second vertical reel.

Idea: {{idea}}
Trend template: {{template}}
Shop memory: {{shop_memory}}

- 4 to 6 scenes. Durations add up to about {{target_seconds}} s.
- Prefer real clips and photos from the shop memory (use their asset ids and the best start/end seconds).
- `ai_shot` only for mood scenes without the product; at most 2 per reel, each 3 to 6 s. Write `ai_prompt` as a visual description for a 9:16 image of a mood scene: setting, light, decor, camera. Never the product, no people, no text, no logos. Each AI shot costs about ₹21, so use one only where real clips and photos cannot set the mood.
- Text: under 6 words. Position `top` if the subject fills the centre.
- Voice line: under 15 words, natural spoken {{language}}; leave null where silence is better.
- No prices or offers unless they are in the idea as owner-confirmed.

## Output schema

Matches the `scenes` array of the reel spec in `docs/contracts.md` (without `render`):

```json
{
  "title": "string",
  "scenes": [
    {"id": "s1", "type": "real_clip | photo_zoom | ai_shot",
     "source": {"asset_id": "string or null", "start_s": 0, "end_s": 0, "zoom": "in | out | pan_left | pan_right", "ai_prompt": "string or null"},
     "text": {"content": "string", "position": "top | center | bottom", "size": "s | m | l"},
     "voice": {"line": "string or null"},
     "duration_s": 3,
     "transition": "cut | fade"}
  ]
}
```
