# Local shop marketing platform: research and decisions

Started 15 Dec 2026, last updated 17 Dec 2026. Exported from the team's Claude Doc; that doc is the source, this copy is for reference in the repo.

## Bottom line

Neither half of the plan is new on its own. AI posts for shops already sell for ₹999 to ₹1,999 (Conqer AI, SOLO, Brands.live), and at least six Indian apps match local shops with nearby creators, including Collabiyo, which works by Delhi pin code.

The open space is what none of them do together:

- check that a creator's audience actually lives near the shop;
- hold the shop's money and pay the creator within 48 hours of the post going live;
- turn one creator shoot into the creator's reel plus the shop's own versions, with AI;
- count walk-ins at the shop counter.

Recommended direction: start with an AI content plan for 8 to 12 shops in one market (Jwala Heri, Paschim Vihar). Add creator visits as fixed, prepaid packages run by hand, instead of letting shop and creator "chat and agree any deal". Use existing model APIs rather than building a model: one reel costs under ₹20 in API fees.

## What already exists

At least 7 Indian local creator marketplaces are live, and most leave payment between shop and creator. That is why they are easy to bypass and earn little. AI content apps compete on price and templates.

**AI content for small businesses**

| Product | What it does | Price | Weak spot |
| --- | --- | --- | --- |
| [Conqer AI](https://conqer-ai.in/) | AI posters and captions, auto-posting, run over WhatsApp | ₹999/month | Poster templates |
| [SOLO by Interakt](https://www.interakt.shop/solo/) (Jio Haptik) | AI "team": posts, reels, Meta ads, replies | ₹1,694 per 28 days | Broad and generic; no local reach |
| [Scalio](https://scalio.app/) | Posts, reels, posting, replies, ads | Not public; claims 10,000+ businesses | Menus and credits confuse owners (your own test) |
| [Brands.live](https://brands.live/) | Festival templates with shop branding | Free; premium from ₹1,999/year | Same template look as everyone |
| [Predis.ai](https://predis.ai/pricing/) | AI posts, video, scheduling | $19 to $212/month, credit based | Credit limits; reviewers report cancellation trouble |
| [Google Business Profile](https://support.google.com/business/answer/17142585?hl=en-IN) | Gemini drafts descriptions, posts, review replies | Free | Eligibility limited; Maps only |

**Local creator marketplaces**

| Product | What it does | Price | Weak spot |
| --- | --- | --- | --- |
| [Collabiyo](https://collabiyo.com/) (Delhi) | Search creators by pin code, rates in ₹, briefs, approvals | Free to browse; ₹99 for 30 days of messaging; no commission | Shop pays creator directly; on 15 Dec it listed 1 creator in Chandni Chowk and no campaigns |
| [Hypee](https://www.hypee.co.in/local-influencer-marketing) | In-store visit campaigns, fit ranking, walk-in codes | 3 campaigns free; ₹1,999/month Brand Pro; 0% commission | Shop pays creator directly; 5,381 creators list a city |
| [Cirql](https://cirql.in/) (Hyderabad) | Matches by followers' neighbourhood, tracked payments, ratings | 5% fee, only on payments made through Cirql | Not in Delhi yet |
| [Oye Creators](https://oyecreators.com/) | Pin-code campaigns, GST invoices, TDS, in-app payouts | Not public | Managed, aimed at brands |
| [CollabVue](https://collabvue.com/) | City and niche search, fake-follower checks | ₹997 per campaign; 0% commission | Hands off to WhatsApp |
| [Mela](https://ourmela.com/) | Barter and paid briefs, WhatsApp handoff | Creators pay ₹485/month | Holds no money |
| [HaveCreator](https://havecreator.com/influencer-rates) | Listed creator prices; holds payment until the post is live | Not checked | No local proof |

Swiggy also sells local influencer packages to its restaurants, and magicpin runs a local creator community.

**Overseas models worth copying**

- [Magpie](https://magpielocal.com/pricing.html) (US): $199/month for up to 5 creator visits; money held by the platform, refund or replacement if a creator doesn't show or post.
- [Storytime](https://storytime.io/pricing) (US): creator checks in by GPS, shop staff confirm a pass, and the Story is detected through Instagram's API; from $10 per collaboration.

## Gaps still open

Eight problems are documented and none of the products above solves them together. The first four are the strongest basis for being different.

1. **Proof the audience is local.** In one study only 188 of 506 Indian creators had their own city as their top audience city ([Qolab](https://qolab.in/blog/local-business-influencer-marketing-india)). Instagram's API shows follower cities (accounts with 100+ followers), never neighbourhoods. Build a local score from the API city share, a Story poll test ("which area do you live in?") and past code redemptions near the shop.
2. **Creators paid fast and for sure.** Payment cycles of 60 to 90 days often stretch past 120 ([exchange4media, 2025](https://www.exchange4media.com/influence-zone-news/payment-delays-cripple-creator-economy-will-the-industry-wake-up-141434.html)). Most Indian local apps make the shop pay the creator directly. Build: the shop prepays, and the creator is paid within 48 hours once the collab post is detected through the API. This answers "why would creators join".
3. **One shoot, many outputs.** The creator films once. The app makes the creator's reel published as an Instagram collab post (one post on both profiles), a different cut for the shop's page, a WhatsApp Status and a Google Maps post. This also avoids Instagram's penalty on reposted copies, which it extended to photos and carousels in April 2026. No product found combines creator booking with AI editing.
4. **Walk-ins counted at the counter.** 40% of brands cite unmeasurable return as a top problem ([BCG for MIB, 2025](https://www.mib.gov.in/sites/default/files/2025-06/gift-report-2_0.pdf)). Build: a code per creator, a one-tap "redeemed" button for the shop owner and tracked WhatsApp links, summed into one weekly line. Report counted and estimated customers separately.
5. **Free tools that bring creators in.** AI editing of their own footage plus a simple "why this reel worked" check gives creators a reason to install before any booking exists.
6. **Fake-follower checks small shops can't do.** 74% of brands name fake followers as their top worry (BCG for MIB). Flag follower spikes, uneven engagement and junk comments before a shop pays.
7. **Compliance done for both sides.** ASCI requires a visible label such as #Ad on the video for paid or barter content, and TDS applies above ₹20,000 of benefits a year. Templates add the label and the app keeps the records, which DM deals don't.
8. **Whole-market campaigns.** No local page sells a reel for a whole market (your 12 Dec check). The [Jawala Heri Market Welfare Association](https://www.justdial.com/Delhi/Jawala-Heri-Market-Welfare-Association-Paschim-Vihar/011PXX11-XX11-140702171954-K4I1_BZDET) is a ready channel to shops and a possible co-funder.

## Fixes to the current strategy

The weakest part of the plan is letting shop and creator talk one to one and agree any deal: that is the Urban Company leakage problem built in, and Collabiyo, Mela and CollabVue already offer it for free or nearly free.

- **Fixed, prepaid packages instead of open deals.** Each creator prices a few standard packages, such as "visit + 1 collab reel + 1 Story". The shop books and pays in the app; chat opens after booking, for directions and timing only.
- **Shops pay, creators join free.** Charging creators (Mela, ₹485/month) slows the supply you need most.
- **Money through a licensed payment provider.** Use Razorpay Route or Cashfree Easy Split to hold and split payments. Never hold the money in your own bank account.
- **Rebooking easier inside the app than outside.** Saved briefs, one-tap rebook, the AI edits, invoices and no-show refunds work only for bookings made in the app (the Airbnb and Fiverr rule). No punishing buyout fees.
- **Barter kept separate.** Allowed, with a fixed scope; no commission on the retail value of barter, and no Google reviews asked in return.
- **AI content first, creators second.** The AI plan needs no creators, so it can earn from week one. Recruit 15 to 25 creators before opening bookings, and match them by hand before building search.
- **Promise what you control.** Don't promise that unpaid posts reach nearby people. Promise an active-looking shop page, booked creator visits and counted walk-ins.

## Booking flow

*Diagram: The creator is paid only after the collab post is live (creator booking flow · 4 parties, 8 steps, 1 refund branch)*

The shop's money waits with the payment provider until Instagram shows the collab post. If the creator doesn't visit or post, the shop gets a refund or a replacement creator.

## Business model and pricing

A monthly plan should carry the business. A booking fee alone is thin: 12% of a ₹3,000 reel is ₹360, before about 2% in payment fees and the cost of support. All prices below are hypotheses to test in shop interviews.

| Revenue line | Price to test | Comparable |
| --- | --- | --- |
| AI content plan | ₹499 to ₹999/month (for example 12 posts and 4 reels) | Conqer ₹999/month; SOLO ₹1,694 per 28 days; Brands.live from ₹1,999/year |
| Creator booking fee, paid by the shop | 10 to 15% on cash bookings; lower on repeat bookings | Collabstr 10%; Cirql 5%; Magpie 3% + 3% |
| Bundle: AI plan + 1 creator visit/month | ₹2,999 to ₹4,999/month | Magpie $199/month for up to 5 visits |

**What creators ask for one reel (asking prices, Delhi NCR, late 2026)**

| Followers | Reel | Story |
| --- | --- | --- |
| 1k to 10k | ₹1,500 to ₹3,000 | ₹500 to ₹550 |
| 10k to 50k | ₹3,000 to ₹5,000 | ₹1,000 |
| 50k to 100k | ₹10,000 to ₹12,500 | ₹2,500 |

Ranges combine Hypee's listed medians and the [Out of Context Marketing 2026 rate report](https://outofcontextmarketing.com/reports/creator-rates-india-2026/). They are asking prices, not settled deals, and barter is still common for nano creators.

## Matching and launch in one locality

Start with a list of localities and hand matching. Add radius search only once there are enough creators to search.

**Matching rules**

- Version 1: a creator picks a base locality (never an exact home address); a shop sees creators in its own and neighbouring localities.
- Version 2: shortlist within 2 to 3 km, then rank by travel time at the visit hour (Google Routes API), since arterial roads and Metro lines make straight-line distance misleading. Postgres with PostGIS does the radius query.
- Rank by completed and on-time visits, local score, past redemptions, niche and price fit, not follower count. Keep some places for new creators.
- The reverse view for creators: open briefs nearby, sorted by distance and pay.

**Launch in Jwala Heri / Paschim Vihar**

- Targets before opening bookings: 8 to 12 paying shops and 15 to 25 vetted creators in one area. Start with cafes and sweet shops plus boutiques.
- Creators: your outreach sheet, college media and fashion societies (pay for completed bookings, not sign-ups) and local pages such as paschim\_\_vihar\_\_memes.
- Shops: a demo at the market welfare association, referrals between neighbouring shops, and your mother's boutique as the first case study.
- Batch shoots on one day around a season, such as the wedding season, to save creators travel.
- Open the next neighbouring market only after shops book a second time.

**What to measure**: time to fill a booking, posts delivered on time, share of shops that book again, days to creator payout, codes redeemed, and minutes an owner spends approving drafts.

## AI stack and costs

Don't train a model: model APIs cost less than a rupee for a reel made from the owner's own footage, about ₹18 with one generated 6-second clip, and about ₹4 for a post with a new background (at ₹92 per US dollar, before GST). The hard part is keeping the product exactly right, not the cost.

| Job | Use | Price (checked 15 Dec 2026) | Note |
| --- | --- | --- | --- |
| Captions, ideas, Hinglish text | [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/pricing) (reads photos) or [Sarvam 105B](https://docs.sarvam.ai/api/getting-started/pricing) | $0.25 in / $1.50 out per million tokens; Sarvam ₹10 / ₹25 | Under ₹0.05 a post; never invent prices |
| Owner's voice notes to text | [Sarvam Saaras](https://docs.sarvam.ai/api/getting-started/pricing) | ₹0.49 per minute | Owner confirms names and prices |
| Voiceover | [Sarvam Bulbul v4](https://docs.sarvam.ai/api/getting-started/pricing), stock voice or cloned with consent | ₹2 per 1,000 characters | [ElevenLabs](https://elevenlabs.io/pricing/api) as backup |
| Cut out the product | [BiRefNet on fal](https://fal.ai/models/fal-ai/birefnet) | About free | Keep the original product pixels |
| New background or light | [Nano Banana 3](https://aistudio.google.com/learn/nano-banana-3-developer-guide); [Seedream 5.5 Edit](https://fal.ai/models/bytedance/seedream/v5.5/edit) or [FLUX Kontext Pro](https://fal.ai/models/fal-ai/flux-pro/kontext) as backup | $0.034 per 1K image, $0.017 in batch; backups $0.03 / $0.04 | Paste the original product back on top. Nano Banana 3 came out on 8 Dec 2026 (price checked 16 Dec) and has no free tier |
| Garment on a model | [FASHN](https://help.fashn.ai/plans-and-pricing/api-pricing) for kurtis and blouses, [TryOnCloud](https://www.tryoncloud.com/blog/virtual-try-on-api-pricing) for sarees | $0.075 / ₹9 per image | CatVTON and IDM-VTON are non-commercial licences: don't ship them |
| Short clips without the product | [Hailuo 2.3 Fast on fal](https://fal.ai/models/fal-ai/minimax/hailuo-2.3-fast/standard/image-to-video), Veo 3.1 Lite | $0.19 per 6 s; $0.05 per s | Wan 2.2 on fal is retired on 4 Jan 2027 |
| Cutting, text overlays, subtitles | FFmpeg (free) or [Remotion](https://www.remotion.dev/pricing) (free for teams of up to 3); [Shotstack](https://shotstack.io/pricing/) as hosted backup | Free; Shotstack $0.20 per render minute | Rendering is the main server cost |
| One account for image and video models | [fal.ai](https://fal.ai/pricing) | Per model | Log the model and cost of every job |

**Rule for every output** (changed 18 Dec 2026, see CLAUDE.md golden rule 1: AI may now stage and enhance the product, design kept faithful). Original rule: the product is never regenerated. AI changes background, light and layout only, and the owner sees the original and the AI version side by side before posting.

**App stack (my recommendation, not part of the research)**: an Android-first app in Flutter or React Native; Supabase for database, PostGIS radius search, login and file storage; one small worker on Google Cloud Run running FFmpeg; WhatsApp for reminders.

**Free credits**

- [Google for Startups Cloud](https://cloud.google.com/startup/benefits): $2,000 at the Start tier, valid for a year, no funding needed. It pays for Gemini, Nano Banana and Veo on Google Cloud and for Cloud Run, but not for third-party models (Kling, Seedance) or for fal and Sarvam. You need a working product, a live website that describes the team and product in your own words (Google rejects sites that read as AI-written), and an email on that website's domain. Agencies aren't accepted, so present yourselves as a software platform. A decision takes 5 to 7 days.
- Gemini API free tier (Google AI Studio): text models (Gemini Flash, Flash-Lite, Gemma), the Flash TTS voices and embeddings cost nothing within daily limits that vary by account. Image and video models (every Nano Banana, Veo, Omni) are paid only. Google may use free-tier inputs to improve its products and human reviewers may read them, so use it only to build and test with your own data.
- Google Cloud free trial: $300 for 90 days, but since 16 Nov 2026 it can't pay for Gemini, either in AI Studio or on Google Cloud. It still covers Cloud Run and storage.
- [AWS Activate Founders](https://aws.amazon.com/startups/credits/): $1,000, up to $5,000 for some.
- [Microsoft for Startups](https://www.microsoft.com/en-in/startups): up to $5,000 after business verification.
- [ElevenLabs Startup Grants](https://elevenlabs.io/startup-grants): 33 million characters over 12 months.
- [GitHub Student Developer Pack](https://education.github.com/pack/): includes $100 of Azure for students.
- [Claude for Startups](https://claude.com/programs/startups) has been closed to direct applications since 13 Oct 2026.

## Platform rules

The Instagram API can do everything the core flow needs, including collab posts and licensed trending audio. But Meta's App Review and Google's Business Profile API approval both take time, so apply in week one.

**Instagram** ([publishing docs](https://developers.facebook.com/documentation/instagram-platform/content-publishing), [media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media))

- Needs a Business or Creator account. Unified Login works without a Facebook Page; personal accounts can't be connected.
- Publishes Reels, image and video carousels, single posts and Stories (Stories on Business accounts).
- The `collaborators` field invites up to 3 accounts to a Reel or feed post: that is how a creator's reel also appears on the shop's profile. The creator must accept.
- Location tags take a Facebook Page ID for the place, not map coordinates.
- Limit: the docs say 100 posts per 24 hours in one place and 50 in another; check `content_publishing_limit` per account.
- The [Audio API](https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api) (since 1 Jun 2026) attaches licensed trending sounds to API Reels. It needs Facebook or Unified Login, and its catalogue is smaller than the app's.
- Trial Reels can be published by API: they go to non-followers first, so a shop can test two openings. They need 200+ followers on a professional account.
- [Insights](https://developers.facebook.com/documentation/instagram-platform/api-reference/instagram-user/insights): follower cities (100+ followers), reach and saves. Profile visits are not reported for Reels.
- Real shops can connect only after App Review and Advanced Access.
- Instagram ranks the original above matching reposts, now for photos and carousels as well as Reels ([April 2026](https://www.threads.com/@creators/post/DXwidf3lPIS)).

**Google Business Profile** ([API prerequisites](https://developers.google.com/my-business/content/prereqs))

- Access needs an application. Google asks for a verified profile that has been active for at least 60 days and a live website.
- Once approved, the API can post, upload photos and reply to reviews. Until then, do it by hand with the owner.

**Ads**: Meta's custom pin radius runs from 1 to 80 km and Google Ads starts at 1 km. Neither has one fixed INR minimum; read it from the ad account.

**WhatsApp** ([pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing)): from 1 Oct 2026, ₹0.86 per marketing message and ₹0.12 per utility message in India. The first 1,000 service messages a month are free, and replies inside an open chat are free. Click-to-WhatsApp ads pass a click ID you can store for tracking.

## Legal, tax and payments

Nothing here blocks a pilot, but three things belong in the first build: an #Ad label on every creator reel, a record of the value of every barter deal, and payments through a licensed provider. Check the money flow with a chartered accountant before charging a commission.

- **Ad disclosure**: [ASCI's influencer guidelines](https://www.ascionline.in/social/wp-content/uploads/2025/04/ASCI-Influencer-Guidelines.pdf) require a clear label such as #Ad or Sponsored, shown upfront and on the video itself, for paid, gifted or barter content. Add it in the template.
- **Honest endorsements**: the consumer-protection [endorsement guidelines](https://consumeraffairs.gov.in/public/upload/admin/cmsfiles/whatsnews/The_Guidelines_for_Prevention_of_Misleading_Advertisements_and_Endorsements_for_Misleading_Advertisements,_2022_whatsnews.pdf) need genuine, current endorsements. No AI-made testimonials.
- **TDS on benefits**: from 1 Apr 2026, [section 393 of the Income-tax Act 2025](https://www.incometaxindia.gov.in/w/section-393-5) (which replaced 194R) requires 10% TDS when benefits to one creator exceed ₹20,000 in a year. Track barter values.
- **GST**: creator services carry 18% GST if the creator is registered (generally above ₹20 lakh turnover). Your commission is a separate supply, and marketplace TCS needs advice.
- **Data protection**: most duties under the DPDP Act start around May 2027 ([MeitY notification](https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf)). Build for it now: collect little, ask consent, allow deletion.
- **Voice cloning**: take a recorded consent, limit use to that shop, allow withdrawal, and label synthetic speech ([MeitY FAQ, 2026](https://www.meity.gov.in/static/uploads/2026/02/49d4c4b42fc2d3dce00e0fdcf7ed1389.pdf)).
- **Payments**: [Razorpay Route](https://razorpay.com/docs/payments/route) or Cashfree Easy Split collect from the shop and pay the creator after KYC. Don't call it escrow unless the provider approves that setup.

## Decisions for this week

Ten decisions settle the first version. Each comes with a recommendation; tick it once the team agrees.

- [ ] First market

  Jwala Heri and the rest of Paschim Vihar.
- [ ] First paid product

  AI content plan at ₹499 to ₹999 a month.
- [ ] Deal model

  Fixed, prepaid creator packages; chat only after booking.
- [ ] Who pays

  Shops pay; creators join and get paid free.
- [ ] Booking fee

  10 to 15%, paid by the shop; test lower for repeats.
- [ ] Matching, version 1

  Locality list plus matching by hand; radius search later.
- [ ] AI: build or buy

  Buy: fal.ai, Sarvam and Gemini APIs, with FFmpeg for editing.
- [ ] App form

  Android-first app with WhatsApp reminders.
- [ ] Reason creators join

  Payout within 48 hours, plus free AI editing of their own reels.
- [ ] How results are shown

  Code per creator, a counter tap for the owner and tracked WhatsApp links, in one weekly line.

**7-day plan**

1. Day 1: interview 10 shop owners in Jwala Heri (what they would pay, how they want to approve posts) and 10 creators from the outreach sheet (rates, payment problems, interest in free AI editing). Sign up on Collabiyo and Hypee as both a shop and a creator, and note what is missing.
2. Day 2: create the Meta developer app and start App Review. Apply for the Google Business Profile API and AWS Activate. Apply for Google for Startups Cloud once the website and a working version are live. Open a Razorpay test account with Route.
3. Day 3: run the AI pipeline by hand on 5 real shops: product cut-out with new background, one reel with FFmpeg or Remotion, Hinglish captions from Gemini and Sarvam, a Bulbul voiceover. Show owners the original and AI versions side by side.
4. Day 4: fix the packages and prices. Write the creator brief template, no-show and cancellation rules, and the #Ad overlay.
5. Day 5: sketch the screens: shop setup (from the Google Maps listing), draft → approve → post, creator profile with locality, booking and payout.
6. Day 6: test the sketches with 3 owners and 3 creators, and meet the market welfare association.
7. Day 7: tick the decisions above, split the work, and set a 4-week scope for the first version with the measures listed under matching.

## Prototype pipeline (reviewed 16 Dec)

The draft pipeline has the right flow: shop memory, a weekly ideas board, an editable reel script, re-rendering one scene at a time, and text added by templates. Four things change. Product pixels are never redrawn. The default reel uses real footage with no AI video. The AI presenter is dropped from version 1. Video renders on a separate worker. That puts the first month on one shop at about ₹750 to ₹1,050.

**What changes from the draft**

| In the draft | Problem | Change |
| --- | --- | --- |
| Posts made by Nano Banana 2 or Seedream from her product photo | These models redraw the whole image, so embroidery and colours drift. A price next to a redrawn blouse is a misleading ad | Posts about a named piece or with a price: cut out the original product, generate only the background, paste the original pixels back. Full generation only for mood posts with no price |
| AI shots from Veo, Kling or Seedance | Seedance 2.5 costs about ₹210 per 5 s, 5 to 10 times Veo 3.1 Lite or Hailuo. Any AI shot showing the product redraws it | Default reel: real clips and photos with pan and zoom, about ₹1. AI shots only for scenes without the product, at most 2 per reel |
| Presenter reel at ₹100 to ₹265 | 15 s with Hindi lip sync costs about ₹140 (Veo 3.1 Fast) to ₹550 (Veo standard) before retries. The blouse in her hands is redrawn. ASCI asks virtual influencers to say they are not human. Your product doc already parks AI presenters | Drop from version 1. Use a 10-second clip of the owner, or her recorded voice |
| Music added in FFmpeg | Copyrighted film songs baked into a video get muted or blocked | Royalty-free tracks, or the owner adds Instagram audio when posting; the Audio API after App Review |
| 4 clips of 12 to 15 s | 60 s of footage means the same scenes every week: the repetition problem from your research | One 2-minute walk-through plus close-ups of the handwork, cut into many short clips; a reminder for fresh footage every 2 weeks |
| Christmas and New Year plan | A small festival for a Delhi blouse boutique, and the build won't be ready before 25 Dec | Wedding season, Lohri (13 Jan), Republic Day sales (26 Jan), Valentine's Day, Holi |
| Paid preview still for every scene | Scenes made from real clips don't need one | Real scenes preview with their own frame, free; pay only for AI scenes |
| The web app calls the models directly | Rendering video inside a web request times out, and video model jobs take a minute or more | Web app + job queue + a worker container with FFmpeg; model jobs run in the background and report back by webhook |
| No spending limit | A regenerate button can be tapped endlessly | Cost log per job, a monthly cap per shop in ₹, 3 free regenerations per item |
| No posting step | Posting through the Instagram API needs Meta App Review | Version 1: download and share from the phone; API posting later |

**Models for version 1** (₹92 per US dollar, prices checked 15 Dec 2026)

| Job | Model | Cost |
| --- | --- | --- |
| Shop memory, ideas, captions | Gemini 3.1 Flash-Lite; Flash if it misreads the videos | Under ₹2 for setup; paise per caption |
| Product cut-out | BiRefNet through rembg on the worker, or on fal | Free |
| Background behind a real piece | Nano Banana 3 at 1K in 4:5; Seedream 5.5 Edit as backup | About ₹3 to ₹4 per image; about half in batch |
| Mood and festival images, no price | Nano Banana 3 | About ₹3 |
| Garment on a model (optional) | FASHN | About ₹7 |
| Voiceover | Sarvam Bulbul v4 | Under ₹1 per reel |
| AI scenes without the product | Veo 3.1 Lite or Hailuo 2.3 Fast; Kling 4.0 Flash only if both fail | ₹28 / ₹18 per 6 s; Kling ₹43 per 5 s |
| Text on images and video | HTML templates rendered by Remotion or headless Chrome, which shape Hindi correctly | Free |
| Putting the reel together | FFmpeg | Free |

Run Gemini, Nano Banana 3 and Veo on Google Cloud (the Gemini platform, formerly Vertex AI) so the Google for Startups credits can pay for them once approved. Until then they cost cash, because the $300 Google Cloud trial no longer covers Gemini. Build and test the text steps (shop memory, ideas, captions) on the free Gemini API tier with your own photos only: Google may use free-tier data to improve its products. Real shops' photos go through the paid tier.

**First month on one shop**

| Item | Count | Cost |
| --- | --- | --- |
| Setup and shop memory | 1 | ₹2 |
| Posts, one regeneration each | 20 | ₹125 to ₹160 |
| Reels from real footage | 8 | About ₹10 |
| Reels with 2 AI scenes, retries included | 4 | ₹150 to ₹450 |
| Video model test: 5 prompts on 3 models | 15 clips | About ₹450 |
| Total |  | About ₹750 to ₹1,050 |

Hosting fits in the Supabase and Cloud Run free tiers at this volume.

## Initial architecture for the demo (17 Dec)

The demo does one job well: a shop owner gives photos, videos and a few words (typed or spoken), and gets posts and reels she can edit scene by scene and share. Everything else waits for the pilot.

### What goes in the demo, and what waits

| Feature | Demo (build now) | Pilot (first 8 to 12 shops) | Later |
| --- | --- | --- | --- |
| Upload and shop memory | Photos, videos, typed or spoken notes |  |  |
| Voice input | Owner speaks; Sarvam Saaras turns it into text; Gemini summarises; Sarvam Bulbul reads the summary back; owner taps Correct or Change |  |  |
| Ideas | West Delhi festival calendar plus 3 to 5 trend templates your team picks each week | Trending audio from Instagram’s Audio API | Other areas’ calendars; automatic trend finding |
| Posts | Nano Banana 3 background, real product pasted back, template text |  | Garment on a model |
| Reels | 4 to 6 scenes: real clips, up to 2 Hailuo shots, Sarvam voice |  | AI presenter |
| Editing | Edit panel per scene, plus a smart edit box (typed or spoken) |  |  |
| Posting | Download and share | Direct posting for pilot shops added as testers on your Meta app | Everyone, after App Review |
| Analytics | Everything made, with a “posted” tick | Views, reach, likes, comments, shares, saves from Instagram | Walk-in codes; which reel types work best |
| Admin page for your team | See every shop and job, redo an output before the owner sees it, cost per shop |  |  |

### How a reel is stored: as scenes

A reel is a list of scenes in the database. Each scene holds:

- its type: real clip, photo with slow zoom, or AI shot
- its source: which uploaded video and the start and end second, which photo, or the AI prompt
- on-screen text and where it sits
- the voice line, and the Sarvam audio made from it
- duration and transition
- the rendered file for that scene alone
- a version number, so the owner can undo

Rendering rules:

- Each scene renders to its own short video file. The reel is those files joined, with one music track running under all of them.
- Voice is made per scene, and a scene stretches to fit its voice line, so changing one line never knocks the others out of sync.
- Changing a scene re-renders only that scene and re-joins the reel: a few seconds and ₹0. Only a new AI shot costs money (about ₹3 for the still and ₹18 for the clip), and the app shows that cost before doing it.

### Smart edit

The owner types or says a change for one scene, for example “text bada karo”, “background red karo” or “bolo flat 20% off”. Gemini Flash-Lite turns it into a change to that scene’s fields, from a fixed list: text, text size or position, voice line, voice tone, clip or trim, duration, AI prompt, delete or move the scene. The app shows the change before applying it. A request outside the list gets buttons to choose from instead. A new price or offer still needs the owner’s confirmation.

### Ideas: festivals, trends and the mediator

- **Festival calendar.** A table your team keeps: date, festival or event, region, and what sells (for example Karva Chauth: sarees, mehendi, sweets). Start with West Delhi; the region column is ready for other areas.
- **Trend templates.** Each week your team picks 3 to 5 reel formats doing well locally (Japanese-text reels, POV, before and after, “pack an order with me”) and writes each one as a template: scene pattern, text style, pace, music mood, an example link. Instagram has no API for trending reels, and scraping breaks its rules, so a person picks these.
- **Mediator.** Gemini combines the shop memory, the next two weeks of festivals and this week’s templates, and writes 5 post ideas and 2 reel plans, already split into scenes. Each idea names the festival and template it uses.
- **Pilot.** Instagram’s Audio API can list trending audio for connected accounts (Facebook Login or Unified Login), to suggest music.

### Analytics page

- **Demo:** a list of everything made, with a “posted” tick and date.
- **Pilot:** the owner connects an Instagram Business or Creator account. Add pilot shops as testers on your Meta app; that works before App Review. Show views, reach, likes, comments, shares and saves per reel, and followers and top follower cities per month (cities only for accounts with 100 or more followers).

### Building blocks

| Part | Tool | Cost |
| --- | --- | --- |
| Web app that installs on phones | Next.js | Free |
| Login | Supabase Auth; your team creates pilot shops’ accounts | Free (phone OTP later costs per SMS) |
| Database and job queue | Supabase Postgres, with a jobs table the worker reads | Free |
| Photos and videos | Cloudflare R2 | Free up to 10 GB |
| Worker: cut-out, FFmpeg, model calls | Python container on Google Cloud Run | Free tier |
| Ideas, captions, summaries, smart edit | Gemini 3.1 Flash-Lite | Free tier while building |
| Images | Nano Banana 3 | About ₹3 each |
| AI video | Hailuo 2.3 Fast on fal | About ₹18 per 6 s |
| Voice in | Sarvam Saaras | About ₹0.5 a minute |
| Voice out | Sarvam Bulbul v4 | Under ₹1 per reel |
| Product cut-out | BiRefNet (rembg) | Free |
| Reel assembly | FFmpeg; text from HTML templates so Hindi renders cleanly | Free |

### Rules that keep it cheap and safe

- All API keys live on the worker; the app never calls a model directly.
- Every model call is logged with its cost. Each shop has a monthly limit and 3 free redos per item.
- Product pixels are never regenerated.
- Prices and offers come only from the owner.
- Reels render in the background; the app shows progress and says when one is ready.
- The free Gemini tier is for your own test data only. Switch to paid when real shops join.

### Build order: one week, three people

Split the work into three tracks: **A** builds the app screens, **B** builds the worker (cut-out, FFmpeg, Hailuo, Sarvam), **C** writes the Gemini prompts, the festival calendar and trend templates, and makes the demo content. Before day 1, all API keys work and your mother’s photos and videos are collected.

| Day | A: app | B: worker | C: AI and content |
| --- | --- | --- | --- |
| 1 | Next.js app, Supabase tables (shops, assets, reels, scenes, jobs, costs), upload to R2 | Worker runs on a laptop: reads a job, renders one scene (clip + text + Sarvam voice) | Shop memory prompt; festival calendar and 5 trend templates as files |
| 2 | Upload screen, voice note recorder, summary screen with play button | Sarvam speech-to-text and read-back; BiRefNet cut-out | Summary prompt; ideas mediator prompt that returns posts and reel plans as scenes |
| 3 | Ideas board, post screen | Post pipeline: cut-out, Nano Banana 3 background, paste product back, template text | Caption prompt; check post quality on 10 products |
| 4 | Reel plan screen with scene cards | Render all scenes, join them, add music; Hailuo AI shots | Reel script prompt; pick music; test 3 full reels |
| 5 | Scene editor and smart edit box | Re-render one scene and re-join | Smart edit prompt that returns which field changes |
| 6 | “My content” list with posted tick; download and share | Cost log per job; fix sync and Hindi text bugs | Run everything on your mother’s shop |
| 7 | Fixes | Fixes | Make 5 demo reels and posts; rehearse the pitch |

Cuts that make one week possible:

- The worker runs on a laptop for the demo; move it to Cloud Run later.
- No login screens: your team creates each shop’s account by hand.
- Supabase’s own dashboard is the admin page.
- Festivals and trends are fixed files your team edits, not a screen.
- Smart edit handles text, voice line and AI prompt only.
- Analytics is the “My content” list. Instagram numbers come with the pilot.

Risks to watch: Hailuo takes a minute or two per clip, so render AI shots in the background; Hindi text and voice sync take longer to get right than expected, so start them on day 1.

After the demo: login, Cloud Run, the Instagram connection, analytics, and direct posting for tester shops.

## Sources and limits

Four automated research runs (Exa Agent) gathered most facts on 15 Dec 2026; the Collabiyo, Hypee and Cirql pages were also checked by hand. Each fact links to its source where it appears above. Confirm prices on the vendor's page before relying on them.

- Creator rates are asking prices, not settled deals. No Delhi data on actual deal prices, barter share or how often deals move off-platform was found.
- Competitor traction (bookings, retention, profit) is unknown; "active" means the site is live.
- Model prices change monthly and some vendor pages are undated. Product fidelity for embroidery, jewellery and saree drape is untested: day 3 of the plan tests it.
- Meta's documents conflict on the posting limit and on whether the Audio API needs a Facebook Page. Test both on a real account.
- Tax and payment points are a summary, not legal advice.
