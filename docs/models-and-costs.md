# Models, prices, accounts and budget

Prices checked 15 to 17 Dec 2026. ₹92 per US dollar. Google bills in India may add 18% GST.

## Models we use

| Job | Model and ID | Price | Notes |
| --- | --- | --- | --- |
| Shop memory, ideas, captions, summaries, smart edit | Gemini 3.1 Flash-Lite, `gemini-3.1-flash-lite` | Free tier; paid $0.25 in / $1.50 out per million tokens | Use Gemini Flash if it misreads videos |
| Post backgrounds, AI-scene stills | Nano Banana 3, `gemini-nano-banana-3` | $0.034 per 1K image (about ₹3.1); $0.050 at 2K; batch half price | Paid only, no free tier. Released 8 Dec 2026 |
| AI video shots | H3 Max Turbo, 768p, image-to-video on fal: `minimax/h3-max-turbo/image-to-video` (fallback `minimax/h3/image-to-video`) | $0.04 per second at 768p (about ₹19 per 5 s), $0.025 at 480p; fallback $0.06 | Only scenes without the product. Picked by test on 18 Dec 2026 (`docs/video-model-test.md`); Hailuo 2.3 Fast dropped |
| Voice notes to text | Sarvam Saaras | ₹0.49 per minute | Hindi, Hinglish |
| Voiceover, read-back | Sarvam Bulbul v4 | ₹2 per 1,000 characters | Stock voice; cloning needs recorded consent |
| Product cut-out | BiRefNet via `rembg` | Free, runs on the worker | |
| Assembly | FFmpeg (PATH or the imageio-ffmpeg binary); text with drawtext + HarfBuzz | Free | |

### Nano Banana 3 details

- Ask for **1K at aspect ratio 4:5** for posts and **9:16** for reel stills. An exact custom size like 1080x1350 is over 1 megapixel and bills at the 2K price.
- Layer decomposition bills each layer as a separate image. Do not use it.
- Thinking level `minimal` is enough for backgrounds and keeps cost down.
- Batch API halves the price; use it for weekly post batches that do not need to be instant.
- Locked-mask editing exists, but we still paste the original product back.

### Not using (and why)

| Model | Why not |
| --- | --- |
| Nano Banana 2 | $0.067 per image, twice Nano Banana 3 |
| Seedance 2.5 | About ₹212 per 5 s |
| Veo 3.1 Lite | ₹28 per 6 s; switch to it once Google credits pay for it |
| Kling 4.0 Flash | About ₹43 per 5 s; backup only |
| CatVTON, IDM-VTON | Non-commercial licences |
| AI presenter / lip-sync | Expensive, Hindi unreliable; later |

## Accounts and money to add

| Account | Add | What it buys |
| --- | --- | --- |
| Google AI Studio (billing on the project) | ₹500 | About 130 to 150 Nano Banana 3 images |
| fal.ai | $10 (about ₹920) | About 45 H3 Max Turbo clips of 5 s at 768p ($1 already spent on the model test) |
| Sarvam | ₹200 | Hundreds of voiceovers and voice notes |
| Supabase (database + Storage), Cloud Run | ₹0 | Free tiers |
| **Total** | **About ₹1,600** | Building, testing and demo reels |

Per shop per month after that: roughly ₹100 to ₹150 (posts about ₹30 to ₹65, one reel with AI shots about ₹40 to ₹60, the rest near zero).

## Google billing in India

- An API key works without billing, but only on the free tier (text, TTS). Nano Banana 3 needs billing on the project.
- If card verification fails: turn on international and online transactions in the bank app, try a credit card or another bank, keep a little balance for the temporary hold, or use AI Studio's Prepay option if offered.
- Set a budget alert (₹500) in Google Cloud Billing.
- Backup: Nano Banana 3 is also listed on fal (`google/nano-banana-3`); check its per-image price there before using it.

## Free tiers and credits

- **Gemini API free tier**: text models (Flash, Flash-Lite, Gemma), Flash TTS and embeddings are free within daily limits that vary by account. Image and video models are paid only. Google may use free-tier inputs to improve its products and human reviewers may read them: use it only with our own test data.
- **Google Cloud free trial ($300, 90 days)**: since 16 Nov 2026 it cannot pay for Gemini in AI Studio or on Google Cloud. It still covers Cloud Run and storage.
- **Google for Startups Cloud, Start tier**: up to $2,000, valid one year, covers Gemini, Nano Banana and Veo on Google Cloud and Cloud Run; not third-party models, fal or Sarvam. Needs a working product, a live website written by us (Google rejects sites that read as AI-written), an email on that website's domain that also owns the billing account, and a plan to raise funding. Agencies are not accepted: describe us as a software platform. Apply after the demo works. Decision in 5 to 7 days.
- Cheap domain email: buy a domain (about ₹800 to ₹1,200 a year), use Google Cloud Identity Free for a Google account on it, Cloudflare Email Routing to forward mail to Gmail.

## Infrastructure free tiers

- Supabase Free: 500 MB database, 1 GB file storage, 50 MB max upload, pauses after a week without use. Keep media out of Supabase storage.
- Supabase Storage (replaced Cloudflare R2 on 18 Dec 2026; R2 would not take an Indian card): 1 GB free, 50 MB per file on the free plan. Backblaze B2 (10 GB free, S3-compatible) is the next step if the pilot outgrows it.
- Cloud Run: 2 million requests and 180,000 vCPU-seconds a month free.
- Vercel Hobby is for non-commercial use; host on Cloud Run or Cloudflare Pages once shops pay.
