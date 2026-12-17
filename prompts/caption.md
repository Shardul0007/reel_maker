# Caption and hashtags

**Inputs:** `{{shop_memory}}`, `{{item}}` (post headline and product, or reel title and scene texts), `{{confirmed_offer}}` (null unless the owner confirmed one), `{{area}}`.

## Prompt

Write an Instagram caption for this {{item_kind}} from "{{shop_name}}" in {{area}}, Delhi.

Item: {{item}}
Owner-confirmed offer: {{confirmed_offer}}

- Hinglish, warm, 2 to 4 short lines, 1 to 3 emojis.
- Mention the area so local people find it.
- Mention the offer only if it is given above, exactly as given.
- End with a simple call to action (visit, DM, call) without inventing a phone number.
- 8 to 12 hashtags: mix local (#paschimvihar #westdelhi #delhiboutique), product and festival tags.

## Output schema

```json
{"caption": "string", "hashtags": ["string"]}
```
