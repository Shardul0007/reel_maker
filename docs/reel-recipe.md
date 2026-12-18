# What makes a reel worth watching (research, 18 Dec 2026)

Best-effort research (Exa agent, about 40 sources: GitHub repos, YouTube creator breakdowns, Reddit threads,
Instagram and YouTube guidance). Most "viral recipes" online are folk wisdom; we only build in what several
sources agree on, and we label the rest as things to test.

## What the evidence actually says

| Finding | Strength | Source |
| --- | --- | --- |
| Instagram ranks reels mainly on watch time, likes and sends (shares) | platform | Adam Mosseri, reported by Social Media Today, 2025 |
| The first 1–3 seconds decide whether people keep watching: open on the question, the result or the problem, never a logo or intro | platform + many creators | YouTube Shorts creator interviews; r/InstagramMarketing breakdown of 50 reels over 1M views (motion on frame one, a specific person or pain in the first sentence) |
| Word-by-word captions in short groups, current word highlighted | many tools | MoneyPrinterTurbo (150k stars), Remotion TikTok template, CapCut; whisper-word-captions uses 3 words and 115% scale |
| One accent colour, thick outline, 1–2 lines, kept clear of Instagram's buttons (about 250 px bottom, 150 px right on 1080x1920) | creators (folk) | whisper-word-captions, caption tool threads |
| Sound effects only on a motivated moment (a reveal, a price), never constantly | creators (folk) | YouTube tutorials (AI Madame, Sabrina Ramonov) |
| Voice must stay clear; music lower under speech | many creators | same |
| Length: as short as the idea allows; no evidence for a magic length | study (with caveats) | Buffer, 1.1M TikToks |
| Ending that loops back to the opening frame helps rewatches | single case | r/InstagramMarketing local business case |

## Formats that work for local shops (to offer as templates)

1. **Festival "shop with me"**: "Diwali shopping in Paschim Vihar?" then try-ons, the shop front, a real cutoff date.
2. **Before and after fitting**: before fit, hands pinning or altering, final look. "Same blouse, better fit."
3. **Hands-only packing an order**: fabric close-up, quality check, tissue, parcel. No customer details.
4. **One outfit, three plans**: "Ek blouse, teen Diwali plans": office, puja, evening.
5. **POV / deadline**: "POV: Diwali ke liye blouse last minute yaad aaya" then ready pieces and a real cutoff.
6. **Owner-led new arrivals**: the owner shows fabric, fit and sizes, then the shop's location.

## What we built from this (reel engine, 18 Dec 2026)

- **Fonts:** Baloo 2 ExtraBold, Rozha One, Mukta ExtraBold (all OFL, in `fonts/`), drawn by libass with HarfBuzz.
- **Styles:** `pop`, `karaoke`, `festive`, `box`, `clean` (see `docs/contracts.md` section 2).
- **Hook:** the first scene gets a 10% punch-in in its first 6 frames and a short whoosh.
- **Text animation:** pop-in with a small overshoot, lines one after another; karaoke shows 3-word pages with
  the current word yellow and 115% bigger.
- **Offer sticker:** `[[20% OFF]]` makes a tilted round badge that pops in with a sound.
- **Sound effects:** made by FFmpeg itself (nothing to license), at most two per scene.

## Styles: AI suggests, owner decides (18 Dec 2026)

- The catalogue is `data/styles.json` (names in English and Hindi, what it looks like, what it suits) with preview
  images in `data/styles/` (`worker/scripts/style_previews.py`).
- `reel_plan` (Gemini) picks a style; if it gives none or an unknown id, `render/styles.py` picks by simple rules:
  festival words -> festive; most scenes voiced -> talking captions; jeweller/cafe/salon -> minimal; else bold.
- The owner can switch any time: a `reel_render` job with `text_style` redraws only the text, about 5 s, free.
- Talking captions use Sarvam word timings (Saaras v4 on our own Bulbul audio, about ₹0.03 a line, cached);
  without them the words are spread over where the voice actually speaks (FFmpeg silencedetect, free).

## Every scene is customizable (18 Dec 2026)

- Each scene's text can override the reel style: font, size and fine scale, four colours, box, dragged position,
  tilt, animation, and the voice language (Sarvam's 11). Manual panel or AI edit write the same fields.
- "Copy style to..." copies one scene's look to others, like Excel's format painter.
- Background music: library tracks (`data/music.json`), the owner's own track, volume, duck under voice, start point.
- Every Indian script Sarvam speaks uses Baloo 2's matching font, so the look stays the same in any language:
  Baloo Da 2 (Bengali), Paaji 2 (Punjabi), Bhai 2 (Gujarati), Bhaina 2 (Odia), Thambi 2 (Tamil), Tammudu 2
  (Telugu), Tamma 2 (Kannada), Chettan 2 (Malayalam). All SIL OFL, in `fonts/`.

## Still to do / test

- **Real word timings:** wired; waits for the partner's `SarvamSTT.word_times` (P2).
- **Loop ending:** end the last scene on the same framing as the first.
- **Trending audio:** cannot be automated or licensed for business accounts; let the owner add it in Instagram.
- **A/B test on the pilot shops:** one change at a time (hook text, style, length), measured by watch time and
  sends, plus real enquiries.

## Avoid

- A logo or shop name as the first frame; hooks that never pay off; music louder than the voice.
- Warped garments in AI shots (golden rule 1 already keeps the product out of AI video).
- Copying another creator's script or audio.
