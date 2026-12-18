# Video model test (18 Dec 2026)

**Decision: H3 Max Turbo on fal (`minimax/h3-max-turbo/image-to-video`), 768p.** MiniMax H3 (`minimax/h3/image-to-video`) is the fallback. Hailuo 2.3 Fast is dropped.

## What we tested

- Two Nano Banana 3 stills at 9:16:
  - **festive:** a Diwali boutique counter with diyas, fairy lights and silk stacks (lots of detail);
  - **product:** an embroidered maroon blouse with gold zari on a dress form, the hardest case for melting.
- Each still went to each model as a 5-second clip at 768p, with gentle-motion prompts like the app will send:
  - festive: slow push-in, flickering diyas;
  - product: slow orbit, fabric unchanged.
- Prompt rewriting was turned off, so the model got our prompt as written.
- Script: `worker/scripts/video_bakeoff.py`, on branch `shardul/video-engine`. Run it again for any new model; it costs only what you choose.
- Spent: about **$1.00 on fal** and about ₹6 on Nano Banana 3.
- **Pika H3 Flex was not tested.** It is only on Pika's own API (not on fal), and we have no Pika key.

## Results

| | H3 Max Turbo (fal) | MiniMax H3 (fal) |
| --- | --- | --- |
| Output | 768x1344 (9:16), H.264, 24 fps | 768x1344 (9:16), H.264, 24 fps |
| Frames in a 5 s clip | 124, **all 124 different** (no repeated frames) | 124, all 124 different |
| Actual length for 5 s asked | 5.17 s | 5.17 s |
| Time per clip | **20 s and 26 s** | 185 s and 137 s |
| Price per 5 s at 768p | **$0.20 (about ₹19)** | $0.30 (about ₹28) |
| Price per 5 s at 480p | $0.125 | $0.25 |
| First frame matches the still (SSIM, product / festive) | 0.907 / 0.653 | 0.904 / 0.648 |
| Blouse embroidery over 5 s | Holds its shape; small motifs redrawn slightly | Same; orbit moves a little more |
| Festive scene | Gentle push-in, flames flicker, nothing melts | Same, slightly stronger push-in |
| Clip has its own audio | Yes (we drop it; Sarvam voice and music are used) | Yes (dropped) |
| Length control | Any length in seconds (decimal), 2 s and up | Any whole or decimal seconds |
| Last-frame image (for transitions) | Yes (`end_image_url`) | Yes |

How to read the numbers:
- The festive SSIM is lower only because the scene has so much small detail; looking at the frames, both first frames match the still.
- Picture quality looked the same on both models when compared side by side (contact sheets and close-ups of the embroidery).

## Ranking for our app

| Need in the app | Winner | Why |
| --- | --- | --- |
| Smart edit re-renders one scene quickly | **Turbo** | About 25 s against 2 to 3 minutes. The owner waits for this. |
| Trimming and editing scenes (enough frames) | Tie | Both give 24 fps with every frame different. |
| Exact scene lengths (cost) | Tie | Both take any length, so we pay only for the seconds the scene needs. Hailuo allowed only 6 or 10 s. |
| Picture quality and not melting | Tie | Same base model; no visible difference in our test. |
| Cost per clip | **Turbo** | $0.20 against $0.30 per 5 s. |
| One account | Both on fal | Same `FAL_KEY` we already have. |

1. **H3 Max Turbo**: same picture as H3, 5 to 7 times faster, a third cheaper. Use it for everything.
2. **MiniMax H3**: the fallback if Turbo is down or a clip keeps failing.
3. **Pika H3 Flex**: not tested (no key). On paper it is cheaper ($0.02 per second, launch price) and also runs at 24 fps. The "only 5 or 6 frames" seen earlier was not checked; re-run the script with `--models pika` once a Pika key is in `.env`.

## Rules that come out of the test

- **AI video still redraws fine detail.** The embroidery mostly holds, but small motifs change between frames. That confirms golden rule 1: AI clips are mood shots only; the product is never in an AI clip.
- Ask for the scene's exact length. Turbo's output runs about 0.2 s longer than asked; the engine trims it.
- Use 480p only for test runs; use 768p for real reels (the engine scales clips up to 1080x1920).
- Send `prompt_expansion_mode: "disabled"` so our gentle-motion prompt is used as written.
