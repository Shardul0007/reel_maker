# Smart edit (one scene)

**Inputs:** `{{scene}}` (the scene JSON), `{{instruction}}` (typed, or transcript of what she said), `{{allowed_fields}}`.

Demo allowed fields: `text.content`, `text.size`, `text.position`, `voice.line`, `duration_s`, `source.ai_prompt`.

## Prompt

A shop owner is editing one scene of her reel. Current scene:
{{scene}}

She asked: "{{instruction}}"

Translate her request into changes to this scene only, using only these fields: {{allowed_fields}}.

Examples:
- "text bada karo" → `{"field": "text.size", "value": "l"}`
- "text neeche karo" → `{"field": "text.position", "value": "bottom"}`
- "bolo flat 20% off" → `{"field": "voice.line", "value": "..."}` and `needs_owner_confirmation: true`
- "thoda lamba karo" → `{"field": "duration_s", "value": current + 1}`
- "background mein diye dikhao" (AI scene) → `{"field": "source.ai_prompt", "value": "..."}`, `cost_estimate_inr: 21`

Text markup: `*word*` highlights a word, `kicker | headline` adds a small label, `[[20% OFF]]` is an offer sticker ("offer ka sticker lagao"). If it mentions a price, discount or offer, set `needs_owner_confirmation` to true. Any `[[...]]` sticker also needs owner confirmation. If it cannot be done with these fields, return no changes and say in `explanation` what she can tap instead. `explanation` is one short Hinglish sentence.

## Output schema

```json
{
  "scene_id": "string",
  "changes": [{"field": "string", "value": "string | number"}],
  "needs_owner_confirmation": false,
  "cost_estimate_inr": 0,
  "explanation": "string"
}
```
