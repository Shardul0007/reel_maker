# Nano Banana 3 background prompts

Used for post backgrounds (aspect 4:5) and AI-scene stills (aspect 9:16). Always 1K, thinking `minimal`. The product is pasted back afterwards, so the background must leave room for it.

## Post background

```
A {{style}} background for a product photo of a {{product_type}} from a {{category}} shop.
Setting: {{background_idea}}. Colours that suit {{product_colours}}.
Leave an empty, softly lit area in the {{product_position}} for the product, with a surface it can rest on.
Leave clear space at the top for a headline.
No people, no text, no logos, no products, no hands. Photorealistic, soft natural light, shallow depth of field.
```

Optional: pass a frame of the shop interior as a reference image so the background feels like the real shop.

## AI-scene still (reel)

```
Vertical 9:16 photo: {{ai_prompt}}.
Mood: {{festival_or_mood}}. Warm, cinematic light, gentle depth of field, room for text at the top.
No people's faces, no text, no logos, no clothing or jewellery products.
```

## Video motion prompt (H3 Max Turbo, image to video, scene length)

One gentle line per clip. Big camera moves make the model redraw fine detail, so keep it slow:

```
Slow camera push-in. {{motion_hint}}. Everything else stays still and unchanged. No people appear. No text.
```

Examples of `{{motion_hint}}`: "Diya flames flicker softly", "Fairy lights twinkle gently", "Incense smoke drifts slowly", "Marigold petals sway slightly".

The video engine adds this wording around the scene's `ai_prompt` (`MOTION_PROMPT` in `worker/render/scene.py`).
