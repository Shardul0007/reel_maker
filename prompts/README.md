# Prompts

Drafts for every Gemini task. Owner: partner. Each file has the prompt, its inputs (in `{{double_braces}}`) and the JSON it must return. Call Gemini with `response_mime_type="application/json"` and the schema, then validate with the Pydantic models in `worker/models.py`.

| File | Task | Model | Called from |
| --- | --- | --- | --- |
| `shop_memory.md` | Build the shop memory from photos, videos and notes | Gemini 3.1 Flash-Lite (Flash if videos are misread) | job `shop_memory` |
| `voice_summary.md` | Summarise a voice note to read back | Flash-Lite | `POST /ai/voice-note` |
| `ideas_mediator.md` | Weekly ideas from memory + festivals + trends | Flash-Lite | job `ideas_generate` |
| `caption.md` | Caption and hashtags for a post or reel | Flash-Lite | `POST /ai/caption`, job `post_generate` |
| `reel_script.md` | Turn an approved reel idea into a full scene list | Flash-Lite | job `reel_plan` |
| `smart_edit.md` | Turn "text bada karo" into a scene patch | Flash-Lite | `POST /ai/smart-edit` |
| `background.md` | Prompt pattern for Nano Banana 3 backgrounds | Nano Banana 3 | job `post_generate`, `scene_ai_still` |

Rules for every prompt:

- Never invent prices, discounts, phone numbers or addresses. Use only what the shop memory or owner gave; otherwise leave the field empty.
- Language: Hinglish in Roman script by default (`shops.language`); Hindi in Devanagari only if the shop chose it.
- Keep on-screen text short (under 6 words per line).
- AI scenes and backgrounds never depict the product itself.
