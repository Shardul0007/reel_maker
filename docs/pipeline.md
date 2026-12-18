# Pipeline: what the owner sees, and what runs behind it

Decided 17 Dec 2026. Based on the partner's first draft, with changes listed at the end.

## Step 1: Upload (once per shop)

- Owner uploads 4 short shop videos (12 to 15 s each) and 15 product photos.
- She can **speak instead of typing** ("Main handwork blouses banati hoon, 1,200 se 4,000 tak…").
  - Sarvam Saaras turns the voice note into text.
  - Gemini summarises it together with the photos and videos.
  - Sarvam Bulbul **reads the summary back**; she taps **Sahi hai** (correct) or **Badlo** (change).
- Gemini Flash-Lite builds the **shop memory**: products, colours, interior, best clips and frames, price range, style.
- She sees a short summary: "Handwork blouses; turquoise, emerald and red; premium feel…"

## Step 2: Ideas board (weekly)

- The **ideas mediator** (Gemini) combines:
  - the shop memory,
  - festivals and events in the next two weeks (`data/festivals.json`, by region),
  - this week's trend templates (`data/trend_templates.json`, picked by our team).
- Output: 5 post ideas and 2 reel plans, each naming its festival and template. Reel plans are already split into scenes.
- Discount ideas are only suggestions. The owner sets the real offer; nothing with a price goes out without her approval.

## Step 3: Posts (about ₹3 each)

1. BiRefNet cuts the product out of her photo (free).
2. Nano Banana 3 makes **only the background** (1K, 4:5).
3. The **original product is pasted back** on top, so the design never changes.
4. Text, price and logo come from a design template (rendered with FFmpeg, clean Hindi).
5. Gemini writes the Hinglish caption and hashtags.
6. She can edit text, regenerate the background, or approve.

## Step 4: Reels (about ₹1 to ₹45 each)

- **Plan card**, e.g. "Christmas Blouse Showcase · 4 scenes · 15 s". Each scene shows its voice line, on-screen text, and whether it is a real clip, a photo with zoom, or an AI shot.
- **Script editing**: change voice lines or text; add, remove or reorder scenes; change tone or language.
- **Preview**: real-clip scenes show a frame from her video (free); AI scenes show one Nano Banana 3 still (about ₹3) before any video is paid for.
- **Render**:
  - real clips from her videos, photos with slow zoom and pan (free);
  - at most 2 AI mood shots without the product: Nano Banana 3 still, then H3 Max Turbo (about ₹19 per 5 s, about 25 s to make); or the still with a slow zoom (free);
  - voice per scene from Sarvam Bulbul v4 (under ₹1 per reel);
  - music and text; FFmpeg joins everything.
- **Scene editing after render**: open a scene and edit its fields, or use **smart edit**: type or say "text bada karo", "background red karo", "bolo flat 20% off". Gemini turns it into a change to that scene only. Only that scene re-renders.

## Step 5: Delivery and tracking

- Every post and reel comes with caption and hashtags.
- Demo: owner downloads and shares to Instagram and WhatsApp, then ticks "posted".
- Pilot: connect Instagram, post directly, see views, reach, likes, comments, shares and saves.

## Changes from the first draft

| First draft | Now | Why |
| --- | --- | --- |
| Nano Banana 2 or Seedream | Nano Banana 3 | Half the price of Nano Banana 2, newer |
| AI redraws the product in a new setting | Product pasted back on top | AI changes embroidery and colours; owners notice |
| Veo, Kling, Seedance or Hailuo | H3 Max Turbo | About ₹19 per 5 s and fast; same picture as MiniMax H3 in our test; Seedance about ₹212 |
| AI presenter reel (₹100 to ₹265) | Not in the demo | Expensive; Hindi lip-sync unreliable |
| Preview still for every scene | Stills only for AI scenes | Real clips already give a free frame |
| Keys in hosting settings | Keys only on the server | Keys in app code can be stolen |
