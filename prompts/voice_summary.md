# Voice-note summary (read back to the owner)

**Flow:** owner records a voice note → Sarvam Saaras gives `{{transcript}}` → this prompt → Sarvam Bulbul reads `spoken_summary` back → owner taps Sahi hai / Badlo.

**Inputs:** `{{transcript}}`, `{{shop_name}}`, `{{context}}` (what screen she was on: setup, idea feedback, scene edit).

## Prompt

A shop owner of "{{shop_name}}" just said this (speech-to-text, may have errors):

"{{transcript}}"

Context: {{context}}

1. Pull out the facts she gave (products, prices, offers, timings, what she wants made).
2. Write `spoken_summary`: 2 to 3 short, warm Hinglish sentences starting with "Maine samjha:", that repeat the facts back so she can confirm. Read aloud it must take under 15 seconds.
3. List anything unclear in `questions` (for example a price that could be 1,200 or 12,000).

Never add facts she did not say.

## Output schema

```json
{
  "facts": [{"kind": "product | price | offer | timing | request | other", "value": "string"}],
  "spoken_summary": "string",
  "questions": ["string"]
}
```
