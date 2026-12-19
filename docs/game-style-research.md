# Game-style reels and the friend's V1 plan (19 Dec 2026)

Two things in one place: why "GTA-style" and "Roblox-style" reels spread and what we built from that, and which ideas in the partner's plan "Version 1: a Scalio-level app" were still missing.

## 1. Why game-style reels spread

Research by a subagent with Exa on 19 Dec 2026. View counts are as the sources report them and were not checked by us.

1. **People see their own place.** The creator of a Belgian "Vice City" remake aims for locals to "immediately identify the places" (lavenir.net, 17 Nov 2026). An AI "GTA Bangalore" video used Silk Board traffic and dosa stops (Hindustan Times, 22 Aug 2026).
2. **Borrowed hype.** The GTA 6 launch on 19 Nov 2026 set off brand posts in India: Blinkit, KitKat, DHL (exchange4media, adgully).
3. **Viewers become the main character.** Freeze-frame intros with a name card turn an ordinary person into a hero.
4. **The game screen as a comedy language.** Mission cards, objectives, "+50" popups and "mission complete" frame small wins. An AI "India Simulator" with game graphics on top of AI video reached 9.35M plays in 4 days (scalr.sg). Builders agree the AI should make only the footage and the edit adds the graphics, because AI-drawn text warps (marbuilds.dev).
5. **Trailer pacing.** Calm mood shots first, then faster cuts into a big hit and a title card.
6. **Roblox "In this town..." shorts.** A rule sentence is finished by about 3 s, the twist lands at about 65% of the runtime, and many end on a callback to the opening. Hits show one big, readable recurring hero within 1.5 s, and their shots last 1.4 to 2.6 s (ytpuller.com, github laSenu/roblox-in-this-town).
7. **Sound.** Every visible event has a sound, and catchphrases become sounds people reuse.
8. **Series and comment bait.** Numbered episodes, "Part 2", "comment your wedding date".
9. **Everyday errands as missions.** The "side quest" trend (Dazed, 24 Nov 2026).

### What we built from it (render/game.py)

| Piece | What the viewer sees | Sound (made by FFmpeg, our own) |
| --- | --- | --- |
| `mission` (on the hook) | NEW MISSION card with the title and 2 or 3 objectives in boxes | whoosh and a low hit |
| `intro` (first time a character appears) | the first second freezes and loses its colour, then the name and a "LVL 99 · Fitting Boss" tag slide in; talking shots keep moving and get only the card | camera click and whoosh |
| `xp` (reveal or proof) | a gold "+100 DRIP" popup | coin ding |
| `complete` (cta) | MISSION COMPLETE, the same objectives ticked green | four-note fanfare |

The story planner has a `game` format (`--format game`). It writes the mission, intros, XP and ending, and the hook states the problem like a rule, with the ending calling back to it. Everything else (story, cast, voices, video) is the same as a normal story reel.

### IP rules we follow

Genre words only: mission, side quest, level, XP, boss, loot, NPC. Never a game's name, logo, font, screen layout, minimap, wanted stars, characters, places, jingle or famous phrases ("Wasted", "Mission Passed"). Take-Two has had AI-made GTA 6 videos taken down, and Roblox's name and avatars need a licence. Our cards use our fonts (Baloo 2) and our colours, and our sounds are synthesised by FFmpeg. A test checks that the banned words never appear.

**Saturation:** "In this town" was flooded with one-click AI videos by early December 2026. Rotate formats every few weeks.

### Next ideas from the research (not built yet)

- **Trailer mode:** ask Lyria for a track with a clear drop, make the cuts faster towards it, and land a title card ("SHAADI SEASON · 25 JAN") on the hit.
- **Character select:** for a sweet shop, three sweets as characters with playful stat cards ("Mithaas 95, Pyaar 100"), ending on "Comment your pick". The stats must stay playful: no health or price claims (golden rule 3).
- **Series:** "Ep 1, Ep 2" with the same cast, plus a comment-bait last line.
- **NPC tags** over side characters ("NPC: Padosan · LVL 12").

## 2. The partner's V1 plan against what is built

| Partner's plan | Status |
| --- | --- |
| Story reels: hook, problem, turn, proof, payoff, cta | Built (story mediator) |
| A tough critic pass that scores and rewrites once | **Built today** (`prompts/story_critic.md`, rewrites below 7 out of 10) |
| Brand character with a reference picture | Built (render/character.py) |
| Five customer characters per area, each with a look, catchphrase, voice and picture | **Built today** (render/cast.py, `--new-cast N`); each one gets their own Gemini TTS voice |
| A female narrator plus character voices | **Built today** (`voice.speaker`: narrator Kore, Meera Aoede, customers their own voices) |
| Up to 2 lip-sync shots | Built (HeyGen Avatar 6 Turbo) |
| Storyboard approval before video money | Built (preview, then draft, then final quality) |
| Three-part text, SFX, music | Built (poster style, Lyria 3, our own sounds) |
| Logo end card, never AI-drawn | **Built today** (`spec.logo_asset_id`, pasted on the last shot) |
| The shop's interior photo as a reference for shop shots | **Built today** (`spec.interior_asset_id`, `source.in_shop`) |
| An AI check of every picture (broken hands or faces, text in the image) | **Built today** (render/qa.py; re-made once, otherwise flagged on the scene) |
| Scene editing with undo | Built (edits, reel versions) |
| 3 idea cards with the cost, "Isko promote karo", avoid the last 20 pieces | Partner's app and ideas tasks (not in the engine) |
| Posters, carousels, a spelling check on posts, exact-piece posts | Posters built; carousels and the spelling check not yet |
| 10 story formats | Partly: story and game; the format library (POV, skit, before/after, this-or-that...) is a prompt task |
| Mixing in the owner's real clips | The engine supports real_clip scenes; the planner doesn't mix them in yet |
| Weekly benchmark against Scalio and a blind test | A process, not code |

The plan's redesign files (`docs/REDESIGN_story_engine.md`, `prompts/v2/`, `data/story_formats.json`) are not in the repo on any branch.
