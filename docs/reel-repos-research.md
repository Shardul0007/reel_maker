# What open-source AI reel makers do (research, 18 Dec 2026)

A research run (Exa, about $0.10) over GitHub repos that turn text, images or video into short vertical videos.
Best-effort, not exhaustive. Repos with very few stars are one-person projects: ideas, not proof.

## Repos worth knowing

| Repo | Most useful idea for us |
| --- | --- |
| [ohmyugc](https://github.com/T3-Venture-Labs-Limited/ohmyugc) | Cheap draft first, full quality only for approved shots; hook variants re-render one shot; cache every call by content |
| [open-ads-studio](https://github.com/jhoard/open-ads-studio) | Pastes original product pixels back on close-ups and checks the match (SSIM 49% to 99.8%) |
| [ViMax](https://github.com/HKUDS/ViMax) (13.5k stars) | Two first-frame candidates per shot; a vision model picks the better one before video is paid for |
| [OpenReels](https://github.com/tsensei/OpenReels) | AI critic scores the finished reel and redoes weak ones; shows the cost and asks before spending |
| [ai-creator-lab](https://github.com/DigitalSpiritTech/ai-creator-lab) | Locked character reference sheet; lines sized at about 2.5 words a second; approve each first frame |
| [mir-learn/ai-video-creator](https://github.com/mir-learn/ai-video-creator) | Compared 7 lip-sync models: talking shots work best chest-up, static camera, clean reference |
| [youtube-shorts-pipeline](https://github.com/rushindrasinha/youtube-shorts-pipeline) (2.5k stars) | About $0.11 a video with pan-and-zoom on stills only; resumable stages |
| [PurffleShorts](https://github.com/Chamanrajragu/purffle-shorts) | A second "script doctor" pass that grades and rewrites the script; re-voices only changed lines |
| [LatentSync](https://github.com/bytedance/LatentSync), [InfiniteTalk](https://github.com/MeiGen-AI/InfiniteTalk), [MuseTalk](https://github.com/TMElyralab/MuseTalk), [LivePortrait](https://github.com/KlingTeam/LivePortrait) | Lip-sync and talking-head models (LatentSync is what we use, on fal) |

## Already in our pipeline

Story planner, character reference, per-scene caching (only changed scenes re-render), still-with-zoom fallback
when video fails, music under the voice, lip sync on character lines (chest-up framing, text in the lower third).

## Ideas, best first (2 and 3 built on 18 Dec 2026: reel `quality` and `animate="key"`)

1. **Two first-frame candidates per shot, Gemini picks** (about Rs 3.6 more per shot, saves paid video retakes).
2. **480p draft, 768p final**: Turbo is $0.025/s at 480p against $0.04/s at 768p. Owner approves the draft, only
   approved shots are re-made at 768p. Note: a re-make is a new generation, so it can differ from the draft.
3. **Fewer paid video seconds**: animate only hook, reveal and talking shots; the rest as pan-and-zoom on the
   Nano Banana still. Estimate: Rs 98 a reel down to about Rs 50.
4. **Hook variants**: two or three different first shots for the same reel (one extra shot each), owner picks.
5. **Product check**: a vision model compares each clip's last frame with the product photo; re-take if it drifted.
6. **Script doctor and reel critic**: one extra Gemini pass on the story, and one on the finished reel.
7. `prompt_expansion_mode: "disabled"` on Turbo (partner's provider) when our motion prompt is already detailed.

## Lip sync options checked (fal, 18 Dec 2026)

| Model | Price | Notes |
| --- | --- | --- |
| `heygen/avatar-6/turbo/image-to-video` (default since 19 Dec 2026: as natural as H3 in our test, half the price) | $0.05 per second of voice, no minimum, 1080p | Photo plus voice to the whole talking clip, about 45 s |
| `fal-ai/kling-video/ai-avatar/v2/standard` | $0.056/s | Similar look; very slow in our test |
| `minimax/h3-max/lip-sync/image-to-video` | $0.05/s at 480P, $0.08/s at 768P | Image plus voice to the whole talking clip |
| `fal-ai/latentsync` (cheap option) | $0.005 per second on fal's pricing API; one source says $0.20 flat, check the fal dashboard | Redraws only the mouth on our Turbo clip |
| `minimax/h3-max/lip-sync/image-to-video` | $0.05/s | Image plus audio to a talking clip; needs at least 5 s of audio |
| `fal-ai/kling-video/lipsync/audio-to-video` | $0.014/s, in 5 s steps | Slow (about 12 minutes), needs 720p or more |
| `fal-ai/sync-lipsync/v2` | $3 a minute | High quality, pricier |

Not verified: quality on Hindi audio for any of them (our Hinglish test with LatentSync looked right by eye).
