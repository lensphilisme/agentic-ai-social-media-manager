# Instagram — Feed, Carousels, Stories: Deep Analysis

**Research date:** 2026-11-29
**Scope:** Instagram feed posts, carousels, quote posts, Stories, Reels-vs-carousel performance, captions, cadence, grid/aesthetic.
**Method:** Public web search + direct page reads. Instagram post pages themselves are login-walled — no post was opened inside instagram.com. Every named post in this doc was verified through a public search-result summary (creator, slide-by-slide content, like/comment counts, post date) that quotes the post, or through a published breakdown article. Where a claim rests on a secondary source (a study cited by a blog, not the study itself), that is flagged.
**Bank:** `data/viral-bank/instagram-entries.json` — 154 entries, every one a real instagram.com post URL returned by search with a verified creator and title/summary. Deep dives: `data/viral-bank/deep-dives/instagram-*.md` (13 files).

---

## 0. The numbers that frame everything

| Finding | Figure | Source |
|---|---|---|
| Carousels = most engaging IG format, 2025 | 0.55% avg engagement rate (Reels 0.52%, images 0.37%, all-format avg 0.48%) | Socialinsider, 2026 benchmarks, 35M posts / 67.5M posts (2025 data) |
| Carousels lead at nearly every account size | Reels lead only under 5K followers (0.80% vs 0.75%); carousels lead 5K+ | Socialinsider, "What to post on social media" (62.7M posts, Jan–Sep 2026) |
| Carousels drive saves; Reels drive comments/shares | Median per post: carousels 37 saves / 25 comments / 3 shares; Reels 35 saves / 33 comments / 5 shares | Socialinsider engagement report, 21.3M posts, Oct 2025–Mar 2026 |
| Carousels vs single images (saves) | 9× more saves than single images | Metricool 2026 study, 24.3M posts (via Reloop) |
| Carousel save rate | 3.4% average, highest of any format; saves weighted ~3× a like, DM shares 3–5× | Neal Schaffer; MarketingAgent.blog via carousel-anatomy research |
| Engagement fell overall | IG avg engagement down ~24% YoY in 2025 (0.50% → 0.48%) | Socialinsider 2026 benchmarks |
| Dwell time is the #1 ranking factor | Confirmed by Adam Mosseri, Jan 2025 | ai-image-carousel-prompt-gen research notes |
| Stories volume scales with size | 12 stories/month at 1–5K followers; ~35 at 10–50K; ~80 at 100K–1M | Socialinsider, 161,180 Stories, Jan–May 2025 |
| Story exit rate falls frame by frame | 23.8% frame 1 → 18.5% frame 3 → 13.3% frame 9 → ~12.5% frame 15; reach per Story peaks at frame 13 (37.8%) | Socialinsider, Jan–May 2025 |
| Comment-to-DM automation lift | Micro creators: 46 comments/post with automation vs 18 without (+156%); engagement up to 30% higher for mid-sized creators | HypeAuditor × ManyChat study of 6,000 creators (via ManyChat) |
| Hashtag cap | 5 hashtags max per caption/Reel (down from 30), Dec 2025 | Social Media Today, 18 Dec 2025; confirmed by Neal Schaffer, Sue Vu, ig-caption skill |
| Carousel limit | Up to 20 slides (was 10) | Instagram help, via multiple 2026 guides |

**Honest caveat on the numbers:** Socialinsider's 0.55% figure and the older "3.11% carousel engagement" figure (Socialinsider 2025 analysis of 3.5M posts, cited by dev.to) measure different things (likes+comments/followers vs a broader engagement definition, different samples/years). Treat absolute percentages as order-of-magnitude, not gospel; the *ranking* (carousels ≥ Reels > images on engagement; carousels win saves, Reels win comments/shares) is consistent across every 2025–2026 dataset checked.

---

## 1. Carousel anatomy in depth

### 1.1 The canonical slide map (8–10 slides)

The structure that recurs across every practitioner source (Reloop, MeetEdgar, Social Media Examiner, the diegoclair carousel-anatomy research doc, HSM University, Scale4Presence):

| Slide | Job | Content |
|---|---|---|
| 1 — Cover | The hook. The only slide most people see; it decides the swipe | One specific promise, 5–10 words, large type, number when it's a list, swipe cue |
| 2 — Second hook | Re-hook / confirm relevance | Restate the value differently: the problem, the result, or the first useful point. Platforms may show slide 2 to people who scrolled past slide 1, so it must work as a second cover |
| 3 — Stake / problem | Inflection point | Why this matters, concretely. Users who reach slide 3 have an ~80% probability of completing the carousel (MarketingAgent.blog) |
| 4–7 — Value | One idea per slide | Short heading + 1–2 sentences (≤ ~140 chars). If a slide needs two headings, split it |
| 8–9 — Proof / payoff | Credibility | Data, result, checklist, or the strongest point ("value bomb" goes on slide 3 in the listicle model, or late — see §1.4) |
| N−1 — Summary | The takeaway | All steps on one slide. Often the most-saved slide — design it to be screenshotted on its own, with the handle/watermark on it |
| N — End / CTA | One clear ask | Save, share, follow, or comment — pick ONE. "A closing slide with four asks gets none of them" (Postpane) |

Alternative models that work: **numbered listicle** (Justin Welsh style — hook names the worst item, e.g. "7 mistakes killing your carousel (#4 is going to hurt)", value bomb on slide 3, the promised worst item mid-deck); **framework/step-by-step** (Nicolas Cole style — slide 2 is problem context, slides 3–8 are Step 1…N); **personal narrative/confession** (Dickie Bush / Dan Koe style — "I posted 100 carousels in 90 days. Here's what actually worked.", turning point on slide 3, measurable result on slide 9).

### 1.2 Cover-slide hook design — the 13 formulas

Slide 1 has 1–2 seconds. The 13 formulas below come from the carousel-anatomy research doc (May 2026, sources InstaCarousel, Resont, InfluencerNaPratica), cross-checked against the real posts in our bank:

1. **H-01 Specific number + result** — `[N] [things] that [measurable result]`. "7 design mistakes that cost you 10k followers". *Bank:* @herfirst100k "do these 7 things to become disgustingly good with money by the end of the year"; @moneyvsme "10 PERSONAL FINANCE HACKS EVERYONE SHOULD KNOW".
2. **H-02 Contrarian** — `[Accepted truth] actually [negates it]`. "Why posting daily HURTS your growth". *Bank:* @hormozi "How to stay poor" (inverts the wealth-advice genre entirely).
3. **H-03 Confessional / "I tested"** — `I [did X for N time]. Here's what I learned.` *Bank:* @calltoleap "I'm 38 now, but if I could go back to my 20s…"; @milansinghhh "10 Financial Habits that helped me build my first $1M in my 20s".
4. **H-04 Question / cognitive gap** — a question the ideal follower *can't* answer. "Why do some carousels get 10× more saves than others?"
5. **H-05 Specific promise ("Save This")** — `Save this post: [specific deliverable]`. *Bank:* @katespiers ends "Save This Post To Come Back To"; @gardenflavours "Bougainvillea Blooming Secret — Save These 5 Tips!"
6. **H-06 Cliffhanger** — dramatic situation, resolution later. "I got fired last week… here's what happened next →".
7. **H-07 Borrowed authority / data** — `[Surprising stat]. But only if you do [X].` "Carousels get 1.4× more reach than single images. But only if you do this."
8. **H-08 Expectation negation** — "What nobody tells you about [topic]". *Bank:* @homeandgardenparadise "10 Plant Care Tips Nobody Tells You (But Are Easy to Do)".
9. **H-09 Unexpected analogy** — "Your carousel should work like a Netflix trailer, not a Wikipedia article".
10. **H-10 "Stop doing this"** — negative command. *Bank:* @nourishedbynic "STOP MAKING BORING LUNCHES — HERE ARE 5 EASY IDEAS YOU CAN MEAL PREP INSTEAD".
11. **H-11 "Before I knew this" transformation** — before/after personal arc.
12. **H-12 Permission slip** — "You don't need to post every day to grow on Instagram".
13. **H-13 Numbered list with pain spoiler** — `[N] [things] ([one will hurt])`. "7 mistakes killing your carousel (#4 is going to hurt)".

**Cover craft rules (convergent across sources):**
- **5–10 words on slide 1 correlates with +41% engagement** (Later data, cited by PanoCollages — second-hand, underlying study not read).
- **Text density:** 10–30 words of body per slide, absolute max 50; headline max 6–8 words; subheads 3–5 words; minimum body type ~24px on a 1080 canvas, headline 36px+ (PostNitro/SocialRails via anatomy doc). Our own DESIGN-SPECS §3 is stricter (body 33–51px comfortable) — follow DESIGN-SPECS.
- **One visual system:** one background treatment, max 2 fonts, one palette, fixed positions for heading/body/page-number on every slide. The eye must not hunt.
- **Must read at grid-thumbnail size.** The profile grid (3:4 tiles since Jan 2025) shows the cover cropped — keep the key element inside the central 3:4 window.
- **Slide 1 must name the reader and the payoff**, not the topic: "Social media tips" is fog; "7 product-photo mistakes costing ecommerce brands clicks" is a destination (Reloop).
- **Photo covers vs text covers:** a recognisable face/product can carry a cover (Rhode's Pocket Brush: the brush itself creates the question "why two heads?"), but unknown brands should pay in clarity — state the benefit on the cover.

### 1.3 How slides build curiosity to the end

Six swipe triggers (anatomy doc):
- **ST-01 Explicit curiosity gap:** promise something specific delivered later ("But slide 5 is where most people stop getting it wrong →").
- **ST-02 Direct swipe instruction:** "swipe →" — carousels with an explicit swipe message average 2% engagement vs 1.83% without (SearchEngineJournal).
- **ST-03 List completion:** the hook announces "10 mistakes" — a psychological contract; numbering creates the need to finish.
- **ST-04 Mid-sentence cliffhanger:** slide ends mid-idea, next slide completes it.
- **ST-05 Value bomb on slide 3:** the most surprising/practical insight on slide 3, because reaching slide 3 predicts completion.
- **ST-06 Visual progression:** slide numbers ("3/10") or a progress bar create a completion drive.
- **Bridge lines** at the end of body slides ("But the order matters — here's why") pull the reader forward (DESIGN-SPECS §7c).
- **Partial-element bleed:** an image/shape/line running off the right edge so the eye swipes to complete it — the highest-craft cue, and the basis of seamless panorama carousels (one wide image sliced across slides).
- **Rhythm variation:** alternate text-heavy and image-heavy slides within one system; a mid-carousel video card (demonstration) changes the rhythm — Reloop's Rhode example puts a short video on card 2 to demonstrate the product in use. Every video card must make sense without sound.

**Slide-count sweet spots:** 5–7 slides is the general sweet spot (Carouselli: 5–15% save rates for top performers; MeetEdgar expert Sheraz Ali: 5–7 best, engagement drops after slide 8). **8–10 is the engagement peak** for educational content (SearchEngineJournal: 10-slide carousels >2% engagement; engagement dips after slide 3 then rises again at 8+). Rule of thumb from the anatomy doc: *if you're going past 3 slides, go straight to 8–10* — the 4–7 drop-off curve is worse than 8–10 because the hook's promise hasn't been fully delivered yet. Tutorials/frameworks: 9–12. Case studies/narratives: 13–20. Before/after or photo stories: 2–4. Product demos: 5–8. An Eden study of 655,385 carousels found higher breakout rates for longer posts, including among smaller accounts — but that is correlation, not proof that extra slides caused it (Reloop). **Target benchmarks:** slide 2+ reach 65%+ of slide-1 viewers; completion (70%+ of slides) 55%+ of those who reached slide 2; save rate 5–10% (MarketingAgent.blog, PostNitro 2025).

### 1.4 Save / share triggers — what makes people save or share

From Reloop's action table + the bank evidence:

| Desired action | Give the reader |
|---|---|
| **Save** | A checklist, process, template, or reference they will need later |
| **Share / DM** | A relatable problem, useful warning, or surprising finding — something that says something about the sender |
| **Comment** | One specific question or an informed choice (this-or-that) |
| **Visit profile** | Original expertise, proof, or relevant product value |
| **Follow** | A repeatable type of help within one clear niche |

Concrete save triggers seen in the bank:
- **Checklists and reference lists** dominate: @moneyvsme's 10 finance rules, @healthlab's 8 nutrition tips, @css_stuco's exam-study methods, @the_rhs's monthly gardening jobs. The summary slide (all steps on one slide) is the most-saved slide — it must carry the handle/watermark so it survives screenshots.
- **"Save this" as the hook itself** (H-05): @katespiers' book list ends "Save This Post To Come Back To"; @gardenflavours puts "Save These 5 Tips!" in the title.
- **Specific, verifiable numbers** earn saves: @_aussiefitness lists exact calories + protein per recipe (470 cal / 47g protein); @success.recipes puts full recipe cards with macros on the slides.
- **Share triggers** are emotional or identity-laden: @wealth's "PICTURES WITH DEEP MEANING" (trust/deception metaphors — people send it to someone who needs the warning); @thesabrinazoharshow's breakup lines ("You can miss someone and also know they're not good for you" — 21K likes, sent to friends going through breakups); @thinkingmindspage's "Souls are rare, pretty faces are everywhere" (25K likes on a quote carousel).
- **The strongest share mechanic is the DM share**: DM shares are weighted 3–5× a like by the algorithm. Content designed to be *sent to a specific person* ("Send this to someone who needs to see it") outperforms content designed to be liked.

### 1.5 End-slide CTA patterns

One ask only. The CTA taxonomy (anatomy doc §6), with bank evidence:

| CTA | Objective | Example copy | Algorithm effect |
|---|---|---|---|
| Save | Authority + long-term reach | "Save it so you don't forget" | High — signals evergreen content |
| Share / DM | Immediate reach | "Send this to someone who needs to see it" | Very high — 3–5× a like |
| Comment a keyword | Engagement + lead capture | "Comment 'GUIDE' and I'll DM it to you" | Medium-high — starts a private conversation |
| Comment a question | Debate / thread | "Which of these mistakes have you already made?" | Medium |
| Follow | Growth | "Follow for more frameworks" | Low direct algorithmic impact |
| Link in bio | Conversion | "Link in bio for the free template" | Neutral (leaves the platform) |

**Dual strategy (maximum efficiency):** combine save + share — "Save it to keep handy. Send it to someone who's getting this wrong."
**Observed end-slide patterns in the bank:** follow-only closers (@mjo.sg "FOLLOW FOR MORE"; @darkom.interiors "FOLLOW US FOR MORE TIPS"; @marensreads "LIKE THIS CONTENT? FOLLOW FOR MORE!"); question closers (@entrepreneur "DID WE MISS ANYTHING? … SHARE YOUR GO-TO PRODUCTIVITY TIPS IN THE COMMENTS BELOW"); keyword closers (dominant — see §1.6); summary + save closers (@katespiers "Save This Post To Come Back To").

### 1.6 Comment-keyword automation ("comment X and I'll send it") — mechanics

This is the single most important conversion mechanic on Instagram in 2025–2026, and it appears in roughly a third of the bank entries. How it works:

1. **The post promises a specific free asset** (guide, checklist, template, recipe pack, class invite, playlist) and names one short keyword, usually in ALL CAPS on the end slide and in the caption: PLAN, WEALTH, HYSA, 100K, PREPARE, LIST, POTS, LUNCH, PREP, SAVE, EAT, RECIPE, BUILD, COMMIT, REPLAY, MIMS, ME, YES, CLASS, MAKEOVER, INVEST, FREE CLASS, SIGN ME UP, GUIDE.
2. **The viewer comments the keyword.** That comment is itself a strong engagement signal; the comment count drives distribution. ManyChat's data: creators using DM automation average dramatically more comments per post (micro creators 46 vs 18, +156%).
3. **An automation tool (ManyChat is the category leader; also LinkDM, Instagram's native autoresponder) replies publicly** ("Sent! Check your DMs 👀") — the public reply is visible social proof that teaches other viewers to copy the behaviour — **and sends a DM** with the link/asset.
4. **The DM converts far better than a link in bio**: the person who commented is warm, self-selected, and now in a 1:1 thread the creator owns. ManyChat's framing: comment = engagement signal, DM started = very strong signal, and the algorithm pushes the post further, which brings more commenters — a compounding loop.
5. **Setup requirements:** Business or Creator account (not Personal) connected to a Facebook Page; in Instagram settings, Messages → "Allow access to messages" ON; keyword 1 word, 4–8 letters, relevant to the content, shown in ALL CAPS in the video/post CTA. Add 2–3 typo variations. Rotate 2–3 public reply texts so it doesn't look botted. ("Sent! Make sure you follow so it goes through" — because Instagram may block DMs to non-followers.)
6. **What the bank shows:** @herfirst100k's "comment PLAN" post drew 1.7K comments on 4.4K likes — a 39% comment-to-like ratio, vs a normal ~5–10%. @calltoleap's "SIGN ME UP" post: 390 comments, dominated by the keyword. @pinchofyum's "comment save": 11K comments on 7.2K likes — comments *exceed* likes. @thebibliofilles' "LIST": 1.6K comments. @organic.neutral.home's "POTS": 1.9K comments. @nourishedbynic's "LUNCH": 430 comments. @readyjetroam's "PREPARE": 2.2K comments. The mechanic is format-agnostic — it works on carousels, Reels, and single images — but it pairs best with carousels because the asset (checklist/guide) is the natural payoff of the swipe.
7. **Risks / limits:** Instagram has not confirmed a penalty for comment-to-DM automation itself, but the pattern is engagement-bait-adjacent: if the DM asset is thin or the keyword is used on every post with no real value, followers learn to ignore it and comment quality collapses into keyword spam (visible in several bank comment sections, e.g. @master.sanker where comments degenerated into "Build"/"Help Mee" cash pleas). Facebook explicitly penalises engagement bait ("comment YES if…"); Instagram has not published an equivalent rule, but the same logic applies — the asset must be genuinely valuable. Also: the automation must not promise what it doesn't deliver (several bank posts show creators replying "sent!" individually, suggesting manual fulfilment at smaller scale).

**For our system:** this mechanic is the highest-leverage pattern in the whole document. The orchestrator should be able to attach a keyword CTA + DM fulfilment asset to a carousel/Reel draft, and the caption generator must place the keyword in the end slide, the caption's final line, and (for Reels) the spoken hook. See §9.

---

## 2. Quote-post design

### 2.1 What the bank shows

Quote posts on Instagram fall into four visual families:

**A. Minimalist black-background typography (dominant in 2025–2026).**
- @successortool / @mindsetraptors: black background, one negative word repeated 12–15 times in white/grey, one bold positive affirmation at the bottom ("FAIL ×15 → WIN."), small "MR" logo. Four slides, one idea each, caption "Share With Someone". 17K likes. The repetition *is* the design — the eye reads the wall of FAIL, then the payoff word lands.
- @thinkingmindspage: black background, white italic serif text, one reflection per slide ("Souls are rare, pretty faces are everywhere"). 25K likes, 7.2M followers.
- @thematthewhussey: simple text on coloured backgrounds, one sentence per slide, no imagery at all — 6.6K likes, 380 comments. Proof that plain text with a strong line outperforms decorated mediocrity.
- @sarahpendrick: handwritten-style purple text on plain off-white, 8 slides of aphorisms, handle on every slide. 35K likes.
- @romelloduke: minimalist black-background listicle, 33 tips across 11 slides, white sans-serif.
- Design rules that emerge: **one typeface, one or two colours, huge contrast, lots of air.** The quote is the largest element — larger than logo, brand, or decoration (DESIGN-SPECS §3a: quote text 70–90px at 1080 wide, ≤20 words / 4 lines).

**B. Photo-background quote / metaphor image.**
- @wealth (24M followers): each slide is a striking metaphor photograph (handshake with a snake, ants swarming candy, cheetah among retrievers) with a bold yellow-boxed statement. The image *is* the argument; the text labels it. Caption expands the philosophy and uses niche hashtags (#Mindset #Boundaries #Discipline). 200K likes.
- @staciapierce (Women & Wealth Club): photorealistic portraits of women + bold headline ("3 THINGS TO QUIT TO GO FROM BROKE TO MILLIONAIRE"), pink logo anchored on every slide. The photo supplies aspiration; the text supplies the lesson.
- Rule: text over a busy photo needs a scrim/darkening first (DESIGN-SPECS §5 rule 2), and the yellow-box / solid-chip treatment is how big accounts keep text legible over photography.

**C. Bold-type / colour-block quote.**
- @prestonsmiles: dark background, faded cash image, "10 Tiny Habits That Made Me RICH" — each slide "Habit" + "Why It Works".
- @master.sanker: bold black + purple typography, chess-piece cover, "SAME WORLD. SAME MONEY. DIFFERENCE IS ONLY MINDSET."
- Palette discipline: one accent colour per account (yellow for @wealth, pink for Women & Wealth Club, purple for @master.sanker, teal for @lisajohnsonstrategist). The accent is the brand signature — same position, same colour on every post.

**D. X-screenshot / tweet-card (the most-reposted image format on IG).**
- @hormozi's carousels pair his photo with tweet-style text overlays; @beardybrandon reposts X threads as white-text-on-black slides (12 slides, 4.2K likes). The card works because it *doesn't look designed* — it looks like a screenshot, a native-format pattern interrupt. DESIGN-SPECS §9 gives the full anatomy (1200×675 or 1080×1080, avatar 72–96px, name 30–34px, body 28–36px, X blue #1D9BF0 for @/#, engagement row with compact counts). Ethics guardrail: only render the influencer's *own* posts or clearly cleared content — never fabricate a post attributed to a real person.

### 2.2 Typography, background, attribution, colour per niche

| Element | Working rule (from DESIGN-SPECS + bank) |
|---|---|
| Typefaces | Max 2 per image (one display, one body). Serif (Playfair Display) for literary/reflective; heavy grotesque (Archivo Black) for punchy; mono for "receipts"/data |
| Quote size | 70–90px at 1080 wide; ≤20 words, max 4 lines; highlight ONE phrase in accent (weight or colour, never colour alone) |
| Background | Solid near-black or off-white beats gradients; photo backgrounds need a 40–70% dark scrim; never put text directly over a busy photo |
| Attribution | Below the quote after a short rule or em-dash, 32–40px bold, never larger than the quote. **Attribution integrity:** if the source can't be verified against two reputable sources, drop the name — never invent attribution |
| Colour per niche | Finance/money: black + gold/yellow accent (@wealth yellow boxes, @pawantalksfinance black + neon); wellness/mental health: soft pastels, cream + dark blue, pink + dark purple (@mentalhealthfoundation pink/purple, @kevinlovefund cream/navy); beauty: white bathroom flat-lay, soft diffused light; business: black/white + one hot accent (teal, orange); books: pastel, floral, cosy |
| Watermark / handle | Bottom-right, 3–5% of image width, 40–60% opacity, 2–3% margin from edge; bottom-centre for quotes (credit reads better there); same corner on EVERY slide of a carousel; on the summary slide it must survive screenshots. Our system already does this (TEMPLATE-BANK.md) — keep it |
| Grid behaviour | Quote cards must read at thumbnail size: the cover's headline inside the central 3:4 window, nothing essential in the outer 5% |

### 2.3 Why quote posts still work (and when they don't)

They work when the line is *specific, quotable, and slightly uncomfortable* ("Don't be too impressed too quickly", "Souls are rare, pretty faces are everywhere", "You can miss someone and also know they're not good for you"). They fail when the line is generic ("Believe in yourself", "Hustle") — followers flag generic lines as AI-generated or repost-farm content (see §7). The repost accounts (@wealth, @successortool, @thinkingmindspage) succeed by *curating* with a consistent visual system and crediting the original creator; the failure mode is uncredited aggregation, which the community now calls out.

---

## 3. Story sequences

### 3.1 What Stories are for

Stories are the **retention / DM / conversion layer** for people who already follow; Reels and carousels are the **reach layer** (Medium/post.buzz, Socialinsider). Instagram ranks Stories on three signals: viewing history, engagement history, and closeness (Instagram Ranking Explained). **Replies are the strongest action** — a reply is both an engagement signal and a ranking prediction. Poll taps, quiz answers, slider votes, and "reply YES" prompts all feed the exact predictions Stories are scored on (Meta transparency page, updated Sep 2025: predictions include clicking a Story, replying, liking, tapping into the profile, swiping to next Story, tapping exit, voting in polls/sliders).

### 3.2 Sequence structure

- **The 5-slide rule (Mosseri):** "The moment your Story slide count goes over five, you'll start to notice a dip in views and engagement." Best practice: **3–7 frames per sequence**, structured Hook → Value (2–4 frames) → CTA. If content needs more frames, split into multiple sequences posted hours apart.
- **But the data is more nuanced:** Socialinsider (161,180 Stories) found exit rate *falls* frame by frame (23.8% frame 1 → 12.5% frame 15) and reach per Story *climbs* to a 37.8% peak at Story 13 — suggesting sets of **6–13 frames** can work, with the hook in frame 1 and the payoff late. Reconcile: short sequences (3–7) maximise completion; longer sequences (up to ~13) maximise total reach per Story because the survivors are the most engaged. For our system: default to 3–7; allow up to 13 for launch/event sequences where the audience is warm.
- **Frame 1 filters hardest** (23.8% exit). Frame 1 must be a hook, not a greeting — same rule as a carousel cover.
- **One response moment per sequence, minimum:** a poll, question, slider, or reply prompt. A sequence without one is a missed ranking signal.
- **The 3-frame conversion sequence** (SOL Social Media): Hook → Solution → single low-friction CTA. Warm up with 1–2 context frames before any link sticker; never post a link-only Story.
- **Content mix:** 50% value / 30% engagement / 20% connection (SOL). Daily minimum 1–3 Stories to maintain presence; growth mode = multiple sequences spread through the day, not dumped at once.

### 3.3 Stickers — what each one is for

| Sticker | Best for | Engagement |
|---|---|---|
| Poll | Quick binary choices, opinions ("Which colour should we restock: A or B?") | Very high — one tap, zero typing |
| Quiz | Testing knowledge, fun facts | Very high |
| Question | AMAs, feedback, conversation starters; collect DM questions to answer on camera | High — and the answers become content |
| Emoji slider | Gauging sentiment/reactions ("How excited are you for…?") | High |
| Add Yours | Starting trends, UGC collection | High, viral potential |
| Countdown | Launches, restocks, sales — followers can tap for a reminder | Utility + anticipation |
| Link | Drive traffic (no follower minimum since Oct 2021). Use clear CTA text on the sticker itself | Conversion — but only after warm-up frames |
| Mention / Location | Tag collaborators, feature followers, local relevance | Network effects |

Polls remain the strongest response driver; practitioners report polls/quizzes lifting engagement 15–25% (SOL Social Media — vendor claim, treat as directional).

### 3.4 Story chains that sell / funnel

The selling sequence that recurs across practitioner guides:
1. **Problem frame** (relatable pain, face-to-camera or text).
2. **Proof frame** (result, testimonial screenshot, before/after — with permission).
3. **Objection frame** (answer the #1 question: price, fit, "does it work for me?").
4. **Offer frame** with **link sticker** (clear sticker text, e.g. "Get the guide") or **"Reply YES"** prompt that starts a DM (which the creator can then fulfil manually or via automation).
5. **Urgency frame** with **countdown sticker** for launches/restocks (followers tap for a reminder = another engagement signal).

Key rules: never link every day (save links for important content); track clicks in Story analytics; a Story that is just a reshared feed post with no added text underperforms — add context in the top third. Stories support up to 60 seconds of continuous video (no more 15-second splits).

### 3.5 Highlights structure

Highlights are the profile's evergreen storefront — the closest thing to a landing page. Rules (624agency, socialk.it, influencerdb, OnlySocial):
- **A Highlight is not an archive, it is an answer.** Every category resolves a specific question a stranger has before they trust/buy.
- **4–7 categories max** (5–7 focused beats 15 scattered); keep each Highlight to **8–20 frames** so it loads fast and feels curated; a Highlight can hold up to 100 Stories.
- **Order left → right by visitor intent** (leftmost gets the most taps): Start Here → Shop/Best Sellers → Reviews/Results → How It Works → FAQ/Shipping → About. Put purchase-decision Highlights first; story-driven ones later.
- **Three-layer funnel:** Clarity (Start Here: who you help, what you offer) → Proof (Results/Reviews/Press) → Action (Shop / Work With Me / Book — low-friction next step: link, DM keyword, product page).
- **Names:** 1–2 words, plain and benefit-first ("Reviews", "Shop", "How to"); titles truncate at ~15 characters (~10 cleanly on small screens). No inside jokes; personality goes in the cover art, not the label.
- **Covers:** design at 1080×1920, icon centred in the middle 60% (circle crop); one background treatment + one icon style + one palette across the whole set; avoid thin fonts and low contrast (must read at thumbnail size).
- **Maintenance:** Instagram puts the most recently updated Highlight first — to move one to the front, add a new Story to it. Build Highlights as you go (save Stories into them in the moment) rather than in a quarterly clean-up.

### 3.6 Daily story cadence of big accounts

- **Volume scales with size:** 12/month (1–5K) → ~35/month, about daily (10–50K) → ~80/month, ~2–3/day (100K–1M) (Socialinsider Jan–May 2025). Buffer's 2026 format analysis puts Stories at 5.1% median engagement — behind carousels (6.9%), ahead of single images (4.4%) and Reels (3.3%) — but from a small sample (n=520) that Buffer itself flags for caution.
- **Reach is a small share of followers:** average Story reach 3.3% of followers at 1–5K, 0.6% at 10–50K (Socialinsider). Stories are not a reach play; they are a depth play.
- **Cadence guidance:** 3–7 frames/day in short sequences is the practitioner consensus (postprism, solsocialmedia). Spread across the day; Stories live 24h so timing is flexible — post when the audience is active per Insights, not on a universal clock.
- **Safe zones (DESIGN-SPECS §8):** keep all essential text/faces/logos/CTAs inside the central 1080×1330 block (250px top, 340px bottom reserve). Headline in the top third; watermark bottom-centre *above* the reply bar.

---

## 4. Reels vs carousel performance patterns

### 4.1 The data

| Metric (2025, Socialinsider) | Carousels | Reels | Images |
|---|---|---|---|
| Engagement rate | **0.55%** | 0.52% | 0.37% |
| Median comments/post | 25 | **33** | 20 |
| Median saves/post | **37** | 35 | 10 |
| Median shares/post | 3 | **5** | 1 |
| Views/post (10–50K followers) | **4,275** | 2,460 | 2,340 |
| Posts/month per brand | 5 | 8 | 7 |

Socialinsider's own summary: *"Reels, Carousels, and images aren't really competing with each other — they just don't do the same thing."* Reels drive comments and shares; carousels drive saves. Carousels generate the most views at every brand size, and the lead grows with account size (nearly 2× Reels above 100K followers). Reels lead engagement only for the smallest accounts (<5K: 0.80% vs 0.75%).

### 4.2 When a carousel outperforms a Reel

- **Reference / checklist / tutorial content** — anything the viewer will want to re-read later (finance rules, recipes with macros, study methods, plant care, packing lists). The save is the point; Reels can't be skimmed back through.
- **Dense information** — 5+ distinct points. A Reel would have to rush; a carousel lets each point breathe.
- **Low-production contexts** — Katelyn Rhoades built 217K followers and six-figure revenue on educational carousels *without Reels* (Social Media Examiner): "When someone watches a Reel, they keep scrolling. Carousels demand a different kind of interaction: people stop, read, swipe through slides, go back to earlier slides, save the post, and send it to friends."
- **Small-to-mid accounts that can't win the Reel lottery** — carousels have a second distribution window (the slide-2 re-serve), which Reels lack.
- **Controversial / discussion content** where the comments matter more than the watch — the carousel's static slides invite re-reading and quoting specific slides in comments (seen in @hormozi's "How to stay poor" thread, where commenters cite specific slides).

### 4.3 When a Reel outperforms a carousel

- **Discovery / cold audience** — Reels are the primary surface Instagram uses to show accounts to non-followers; they get more reach per post for small accounts and dominate the Explore/Reels tab.
- **Demonstration** — movement proves it: workouts (@alexia_clark's cable-arm Reel), transformations (@vedanshu__07's "WILL I EVER HAVE BIG ARMS?" before/after, @anushkavyas4's diet-transformation Reel), cooking process, dance, comedy. If the value is in seeing it happen, video wins.
- **Personality / parasocial content** — face-to-camera, humour, trending audio. Carousels can't carry a joke's timing or a creator's voice.
- **Trending-audio moments** — a Reel riding a viral sound gets distribution a carousel structurally cannot.
- **Comments and shares as the goal** — Reels earn more comments (median 33 vs 25) and more shares (5 vs 3); if the objective is discussion or virality-through-shares, Reel first.

### 4.4 Carousel-native vs Reel-native niches

| Carousel-native (saves dominate) | Reel-native (watch/share dominate) |
|---|---|
| Personal finance / money (@herfirst100k, @moneyvsme, @calltoleap, @inspiredbudget) | Fitness demos & transformations (@alexia_clark, @vedanshu__07) |
| Education / study / language (@studyw.gram, @cambridgeint, @english.grammar.tips, @thatsenglish) | Food process / cooking (@thefoodie.alvia's video slides, recipe Reels) |
| Health & nutrition reference (@healthlab, @derm.talk, @mentalhealthfoundation) | Fashion try-ons / OOTD video, dance, comedy |
| Business / marketing frameworks (@foundr, @lisajohnsonstrategist, @hormozi's listicles) | Travel vlog / cinematic (though travel *tips* are carousel-native: @readyjetroam, @escape2explore) |
| Real estate / investing rules (@beardybrandon, @sharontseung) | Beauty transformations, hair, makeup demos |
| Books / reading lists (@katespiers, @thebibliofilles, @marensreads) | Pets (cute video), music |
| Home / garden / wedding planning checklists (@the_rhs, @hitcheduk, @pearlbydavids) | |
| Parenting systems (@chaoswithcara, @sisi_yemmie) | |

**The hybrid that wins:** carousels with a video card in the middle (demonstration) and Reels that end with a "comment X for the checklist" carousel-style payoff. The formats are complements: Reel recruits, carousel retains and converts. Posting mix in the data: brands average 8 Reels, 5 carousels, 7 images per month — carousels are fewer but punch above their count.

---

## 5. Caption writing on IG

### 5.1 The 125-character rule

Only the first ~125 characters (first 1–2 lines) show in the feed before "…more". Everything after is bonus content for people who already decided to tap. Consequences:
- **Line 1 is the hook** (Job B: caption is the content — photo/carousel cover opens a loop) **or the ask** (Job A: the Reel already hooked them — the caption's job is the ask, the context, and the search terms; don't compete with the video). (ig-caption skill.)
- **Never open with** a greeting, a hashtag, an emoji-only line, "New post!", or "Happy Monday!" — dead openers the brain skips on sight (Sydium).
- **Four dead openers and fixes** (Sydium): buried hook → open a loop ("The one mistake that cost me 2,000 followers in a week…"); vague promise → get specific with real numbers ("I grew from 300 to 11,400 followers in 90 days. Here is what changed."); safe statement nobody can disagree with → take a position; corporate front → say the quiet thing.
- **Cut off at a cliff, not mid-clause.** The Zeigarnik effect: people remember incomplete tasks ~2× better than completed ones — an unfinished thought earns the tap.
- **The hook must survive the fold even for long captions.** Socialinsider (35M posts): carousels with captions over 100 words had save rates 2.5× higher than those under 20 words — but none of that value reaches the reader if line 1 fails.

### 5.2 Structure

- **Short paragraphs, 2–3 sentences max, with a blank line between.** Walls of text kill engagement even when the content is good (Facebook research applies equally on IG; the same principle is in every IG caption guide).
- **One clear ask.** If there's no CTA planned, ask a question — a question is the cheapest way to start the comment thread engagement depends on. Two asks = none.
- **CTA placement:** the ask goes at the *end* of the caption for carousels (after the value), but for Reels the ask can lead line 1 (Job A). The keyword ask needs a keyword people can type: one word, no spaces, no emoji, said out loud in the video too ("Comment CONTRACT").
- **Search terms > hashtags now.** Instagram search reads caption text; the phrase the account wants to be found for goes in the caption as a phrase a human would type, in a normal sentence.
- **No link in the caption.** Captions aren't clickable — a URL is dead text. Put the link in bio / first comment / DM flow.
- **Emoji as punctuation, not decoration.** Linter rule from ig-caption: flag >4 emoji per 100 characters.
- **Alt text is worth 20 seconds** — accessibility + search.
- **Length:** 2,200 characters max; almost nothing needs 2,200. A caption that earns the tap and delivers 600 characters beats one that delivers 1,800. (But long *can* work: storytelling/educational captions run 300–1,200 characters when the story earns the scroll.)
- **Line breaks:** use real line breaks between paragraphs; the "dot separator" trick (lines of ".") is a legacy workaround — clean spacing reads better and is not penalised.

### 5.3 Hashtags

- **Hard cap: 5 per caption/Reel** (Instagram, Dec 2025; reported by Social Media Today 18 Dec 2025; confirmed by Neal Schaffer, Sue Vu). Down from 30. A saved block of 20 tags is now dead weight.
- **Use them as topic labels, not a reach lever.** Specific tags that describe the post; cut #viral #fyp #explorepage #foryou — they describe nothing.
- **Placement:** on their own line at the bottom of the caption, or none. Keywords/hashtags belong in the caption, not the comments, for Search to find the post (Instagram Creators site via Sue Vu).
- **What the bank shows:** niche tags still appear on quote/motivation posts (@wealth: #Mindset #Boundaries #Discipline #EmotionalIntelligence #LongGame), but most high-performing carousels in the bank use few or no visible hashtags — the hook and the keyword CTA do the work.

---

## 6. Posting cadence, timing, grid/aesthetic

### 6.1 Cadence and timing

- **Feed:** 3–5 posts/week is the consensus recommendation (Hootsuite, Later, Sprout). Hootsuite's frequency analysis found businesses *actually* post ~9.3×/week on average, but engagement peaks at ~2 posts/week and 6–7 strong posts outperform a higher volume of weaker ones. Mosseri's line: "There's no universal best time to post."
- **Best time — the studies disagree, and the disagreement is the finding:**
  - Sprout Social (Nov 2025–Feb 2026, ~2B engagements, 307K profiles): Tue 1–7pm, Wed 12–9pm (plus 11pm spike); Mon 2–4pm; weekends weakest.
  - Buffer (Jan 2024–Dec 2025, 9.6M posts): Thu 9am best, then Wed 12pm and 6pm; Wednesday best day overall.
  - Later (Jan–Oct 2024, 6M+ feed posts): 5am overall, 3–6am window wins every day; Reels peak midnight Monday.
  - Hootsuite (2026, 1M+ posts, 118 countries): varies by day — Mon 3–9pm, Tue 5–8am & 3–7pm, Wed 5pm, Thu 4–5pm, Fri ~4pm, Sat 11am & 5pm, Sun 12–3pm.
  - **The one shared window: Wednesday midday to early evening.** Start there for the first 30 days, then replace with the account's own Insights data (four-week test). First 30–60 minutes after publishing carry disproportionate weight (engagement velocity).
- **Stories:** 2/day (Hootsuite recommendation); 3–7 frames/day in short sequences (practitioner consensus); volume scales with account size (§3.6).
- **What matters more than the hour:** consistency of posting (Instagram's own Creators FAQ: "consistently sharing feed posts or carousels can boost distribution") and quality. No study supports a universal magic hour.

### 6.2 Grid / aesthetic — consistency vs variety

- **The grid is a conversion surface, not a decoration.** A profile visitor sees 9–12 tiles at once; the first nine tiles should say what the account is about without a caption being read. Plan in rows of three: 3–4 content pillars, each with a recognisable look (template, colour, type style), laid out as four rows before anything goes live (Virallized).
- **Consistency helps memory, not reach.** There is *no platform evidence* that a matching palette or grid pattern gets more reach (postnext.io, checked against Instagram's Creators FAQ Nov 2026). What research does show: the most consistent brands earned +27% more very-large brand effects (System1/IPA, 4,000+ ads) — but that is ads research, not feed proof. Instagram's advice names posting consistency and high visual quality, not colour schemes.
- **The 2025 counter-argument (Lumen Creative Media):** "The algorithm doesn't reward pretty grids. It rewards relevance, retention, and relationship." Chasing grid perfection at the expense of engagement strategy is polishing the storefront while the sales team sleeps. Performance > aesthetics in 2025.
- **The synthesis for our system:** consistency of *system* (same templates, same fonts, same watermark corner, same cover treatment) + variety of *substance* (different pillars, different hooks, photo vs text vs video cards). The five-part aesthetic (subject, light, colour, type, frame — postnext.io): fix all five in writing; a palette alone is the weakest of them (Ipsos/JKR: only 4% of colour assets were "truly distinctive" vs 31% for the product itself).
- **Practical grid rules for 2026:** grid tiles are 3:4 (since Jan 2025) — keep faces/words in the middle of every post; you can reorder posts by holding them on the profile and pin 3 posts to the top; preview where a new post will sit before sharing; Reels covers must be designed, never default; don't rebrand the feed every few months (stick to one system ≥12 months, rotate an accent seasonally if needed); plan the grid, not post-by-post.
- **Pattern library** (graphicdesigneye): consistent grade, alternating post styles, row-of-three, column theme, dominant-colour rotation, white-space spots, same crop style, matching Reels covers, repeating text cards, seasonal shift.
- **For carousels specifically:** the cover is the grid tile — it must work cropped to 3:4 and at ~130px wide. Test every cover at thumbnail size.

---

## 7. What NOT to do

### 7.1 Dead patterns

- **"Welcome to my carousel" / throat-clearing slide 2.** Skip it; slide 2 is a second cover (Reloop).
- **Four asks on the end slide.** Save + share + comment + follow + tag a friend = none of them happen.
- **Link in the caption.** Dead text; use bio / first comment / DM keyword instead.
- **30-hashtag blocks.** Dead since the Dec 2025 cap of 5; a wall of tags reads as spam before any algorithm weighs in.
- **Posting a link-only Story.** No context = no tap; warm up with 1–2 frames first.
- **Default Reel covers.** The grid's most common self-inflicted wound.
- **"Comment YES if…" style engagement bait on Facebook** is explicitly penalised; on Instagram the same pattern degrades trust even without a published penalty — the keyword mechanic only works when the asset is real.
- **Stretching 3 useful sentences into 12 slides.** "More slides are not a personality" (Reloop). Every card must earn its place.
- **Starting with visuals and forcing a story around them.** Plan the narrative first (Social Media Examiner / Katelyn Rhoades).
- **Selling on slide 1.** Proof before the CTA; "selling first is proposing marriage in the supermarket queue" (Reloop).
- **Rebranding the feed every few months.** Burns the recognition built up over months.

### 7.2 AI-tell signs followers flag

- **Generic, templated output with no original insight, specific detail, or lived experience.** Platforms' detection systems flag predictable sentence structure, repetitive phrasing, high-volume publishing with little variation, and generic templates reused at scale (SocialPilot, summarising platform behaviour). LinkedIn confirmed in May 2026 it demotes formulaic AI-generated posts and engagement bait; Meta's approach is labelling ("AI info" tag, renamed from "Made with AI" in Sep 2024) plus behaviour policies — **no confirmed AI-origin reach penalty on Instagram**, but labelled/generic content underperforms with audiences regardless.
- **The "AI slop" backlash (2025):** influencers revolted against low-effort machine-generated content flooding feeds — repetitive AI images, generic inspirational Reels, auto-captioned clips mimicking popular aesthetics but lacking any personal voice (AMOverview). Creators reported engagement drops up to 40% as AI content farms crowded out human work (vendor-reported figures, treat as directional). Campaign hashtag: #ProtectCreatorsNow.
- **Fake-influencer tells** (AI or Not / AI Blocker report, 2026): hyper-perfect faces, username churn (one account changed names 18× since Mar 2025), follower-graph anomalies, content with no verifiable real-world anchor. Industrial-scale: Higgsfield AI raised $130M (early 2026, $1.3B valuation) powering face-swap/persona farms.
- **Visual AI tells followers now recognise:** too-perfect skin/symmetry, hands and text artefacts (improving fast), identical "cinematic" colour grades across unrelated accounts, stock-style AI footage in travel/fashion, and — most reliably — **captions that sound like a template**: "Let's dive in", "In today's fast-paced world", "It's not just X, it's Y", em-dash-heavy corporate cadence, and lists with no numbers, names, or dates.
- **What protects our system:** the human-voice prompt pack (docs/HUMAN-VOICE.md, banned_patterns.md with 54 entries) + the self-judge gate + per-influencer voice examples are exactly the right defences. The rule from SocialPilot that matters most: **the line is drawn at value, not at tooling.** AI-assisted content (tool drafts, human adds a specific point of view, real experience, or original analysis) is fine; AI slop skips the second step and publishes the raw generic draft. Our templates must never be the *content* — they are the frame; the content must carry a specific claim, number, name, or story that only that influencer could write.
- **Disclosure:** Meta labels detected AI content; don't try to evade labelling, and never present AI-generated imagery as a real photo of a real place/person.

---

## 8. Evidence index — posts cited

Full catalogue: `data/viral-bank/instagram-entries.json` (154 entries). Deep dives: `data/viral-bank/deep-dives/instagram-*.md` (13 files). The posts most load-bearing for the claims above:

| Claim | Post (creator — title) |
|---|---|
| Keyword CTA drives comment floods | @herfirst100k — "do these 7 things…" comment PLAN (1.7K comments); @pinchofyum — comment "save" (11K comments > 7.2K likes); @calltoleap — comment SIGN ME UP (390 comments) |
| Listicle carousel, finance | @moneyvsme — "10 PERSONAL FINANCE HACKS EVERYONE SHOULD KNOW"; @milansinghhh — "$1M in my 20s" |
| X-screenshot carousel | @hormozi — "How to stay poor" (12 slides, 35K likes); @beardybrandon — X-thread reposts |
| Minimalist quote carousel | @successortool/@mindsetraptors — FAIL→WIN (17K likes); @thinkingmindspage — "Souls are rare…" (25K likes) |
| Metaphor-image quote carousel | @wealth — "PICTURES WITH DEEP MEANING THAT WILL MAKE YOU THINK" (200K likes, 24M followers) |
| Recipe carousel + keyword | @skinnytaste — "6 COZY OAT RECIPES" comment RECIPE; @chelseasmessyapron — comment EAT (2.3K comments) |
| Travel checklist + keyword | @readyjetroam — "10 things Americans forget abroad" comment PREPARE (2.2K comments) |
| Book list + keyword | @thebibliofilles — "books 125,000 readers couldn't put down" comment LIST (1.6K comments) |
| Reel transformation | @alexia_clark — "Sick of FLABBY under arms?" comment ME (2.1K comments); @vedanshu__07 — "WILL I EVER HAVE BIG ARMS?" |
| Carousel-first growth without Reels | Katelyn Rhoades — 217K followers, six-figure revenue, carousel-first (Social Media Examiner) |
| Product carousel structure | Rhode Pocket Brush 4-card carousel (Reloop breakdown) |

---

## 9. Mapping to our system (notes only — no code)

Our system: 22-template bank (`backend/media_engine/providers/phase2_templates.py`, Satori + Pillow), Templates page, LangGraph orchestrator with per-channel adaptation (`backend/orchestrator/adapt.py`), human-voice prompt pack, self-judge gate, watermark defaults ON.

### 9.1 New templates the research justifies

1. **Carousel summary slide** — the most-saved slide is currently missing as a first-class template: all-steps-on-one-slide, checklist layout, handle/watermark prominent (it must survive screenshots). Our `carousel_end` is a CTA slide; a `carousel_summary` (numbered recap, 1080×1350, same system as cover/body) is the gap.
2. **Carousel second-hook slide** — slide 2 as a second cover needs its own variant: problem-restatement layout (reader named, pain stated, "here's what you get"), distinct from `carousel_body`.
3. **Keyword-CTA end slide** — `carousel_end` variant with a large keyword chip ("Comment PLAN") + the asset promise. The keyword must be a render parameter, not baked into copy, so the orchestrator can set it per campaign.
4. **"This / That" poll card for Stories** — we have `question_binary` (feed); a 1080×1920 story variant with two tappable-looking halves in the middle safe zone would serve the Story poll pattern natively.
5. **Stat-card story variant** — `stat_card` exists for feed; Stories need the same big-number treatment inside the 1080×1330 safe block with the headline in the top third.
6. **Checklist / recipe-card slide** — the food/finance bank shows recipe cards with macros (calories/protein) and checklist cards with checkboxes are among the most-saved formats. A `checklist_card` (rows with check squares, one idea per row, ≤7 rows) would serve finance, food, study, and health niches directly.
7. **Minimalist black-type quote** — our `quote`/`minimal_dark` cover this, but the bank shows the *repeated-word wall* (FAIL×15 → WIN) as a distinct pattern: a `repeat_word` template (one word stacked N times + payoff line) is a small, high-value addition.
8. **Seamless panorama carousel** — DESIGN-SPECS §11 pattern 6 already specifies it; the research confirms the bleed is the highest-craft swipe cue. Worth a renderer mode (design N×1080, slice with no gap) rather than a new template id.

### 9.2 Caption rules to encode

- **125-character first-line rule:** the caption generator must print the caption the way the feed prints it (first 125 chars boxed, rest behind "…more") and lint it — the ig-caption skill's `caption.py` approach is the model. Line 1 = hook (Job B) or ask (Job A); never a greeting/hashtag/emoji first.
- **One ask, always.** Count asks; two asks fail the lint. Keyword ask = one word, no spaces, no emoji, and it must match the keyword rendered on the end slide.
- **Hashtag cap: 5, specific topic labels only.** Reject #viral/#fyp/#explorepage/#foryou. Hashtags on their own line at the bottom or none.
- **Search phrases in the body as normal sentences.** The caption generator should take the target search phrase as an input and place it in a sentence, not a tag block.
- **No URL in the caption body.** Link goes to bio / first comment / DM flow — the generator should emit the first comment separately when a link is needed.
- **Emoji budget: ≤4 per 100 characters**, punctuation not decoration.
- **Caption length guidance:** default 400–700 characters; long-form (storytelling/educational) only when the draft earns it; never pad to 2,200.
- **Carousel captions should name the save/share trigger explicitly** ("Save this for your next grocery run" / "Send this to someone planning a wedding") matching the end-slide CTA — caption and end slide must agree on the ONE ask.

### 9.3 Orchestrator adaptation (Instagram-specific)

- **Format choice rule:** if the draft is a reference/checklist/tutorial (finance, education, health, recipes, how-to) → carousel (8–10 slides default; 5–7 for short lists); if it's a demonstration/transformation/personality moment → short-video (Reel) with a carousel-style keyword payoff; if it's one quotable line → quote PNG. The adapt step should pick the format from the *content's job*, not from a fixed rotation.
- **Carousel build rule:** cover (hook ≤10 words + number + swipe cue + 1/N) → slide 2 second hook → slide 3 stake/value bomb → body one-idea-per-slide → summary slide → end slide with ONE CTA (keyword chip when a DM asset exists). Slide count: 8–10 default for educational, 5–7 for short lists, never stretch.
- **Keyword-CTA plumbing:** the orchestrator needs a keyword + asset pair as first-class draft metadata (keyword, asset title, fulfilment: DM automation or manual). The adapt step renders the keyword on the end slide and in the caption's final line, and (for Reels) in the spoken hook. This is the highest-leverage addition in this document — it is also the one that needs the approval-gate decision (admin-toggleable autonomous vs approval-required) respected: a keyword CTA that promises a DM asset must not publish unless the asset exists and the fulfilment path is wired.
- **Story adaptation:** a feed draft should adapt to a 3–7 frame Story sequence (hook frame → value frames → one response moment (poll/question) → CTA frame with link sticker or "reply YES"), not a single static Story image. Highlights: the orchestrator should tag evergreen Story sequences for highlight buckets (Start Here / Shop / Reviews / FAQ / How To) rather than letting them expire.
- **Grid awareness:** the adapt step should check the cover at thumbnail size (central 3:4 window, no essential text in the outer 5%) and vary the pillar look across the last 9 posts (avoid three identical covers in a row).
- **Anti-slop guard in the judge:** add a check that the draft contains at least one *specific* (a number, a name, a date, a concrete claim) — generic drafts fail. This operationalises §7.2 and the banned-patterns list.

---

## 10. Sources

**Benchmarks / platform data**
- Socialinsider — 2026 Instagram Organic Engagement Benchmarks (35M posts, 2025 data): https://www.socialinsider.io/social-media-benchmarks/instagram
- Socialinsider — Instagram Engagement Report: Hidden Engagement Indicators (21.3M posts, Oct 2025–Mar 2026): https://www.socialinsider.io/social-media-benchmarks/instagram-engagement-report
- Socialinsider — What to Post on Social Media in 2026 (62.7M posts, Jan–Sep 2026): https://www.socialinsider.io/blog/what-to-post-on-social-media/
- Metricool 2026 Instagram study (24.3M posts) — via Reloop: https://reloop.so/blog/article/how-to-make-instagram-carousel/
- Colorlib — 75+ Instagram Engagement Rate Statistics & Benchmarks (2026), summarising Socialinsider: https://colorlib.com/wp/instagram-engagement-rate/
- SearchLab — Instagram Statistics 2026: https://searchlab.nl/en/statistics/instagram-statistics-2026
- Socialinsider — Instagram Stories data (161,180 Stories, Jan–May 2025) — via Medium/post.buzz: https://medium.com/postbuzz/instagram-stories-strategy-in-2026-ideas-timing-and-what-the-data-says-c242f816a637 and postprism: https://postprism.app/blog/instagram-story-ideas

**Carousel craft**
- Reloop — How to Make an Instagram Carousel People Save (fetched directly 2026-11-29): https://reloop.so/blog/article/how-to-make-instagram-carousel/
- diegoclair/skills — Anatomy of the Viral Carousel, technical research (May 2026, fetched directly): https://github.com/diegoclair/skills/blob/HEAD/social-carousel/research/A-anatomia-viral.md
- Social Media Examiner — How to Grow on Instagram Without Reels (Katelyn Rhoades): https://www.socialmediaexaminer.com/how-to-grow-on-instagram-without-reels/
- MeetEdgar — How to Create a High-Performing Instagram Carousel (According to Experts): https://MeetEdgar.com/blog/instagram-carousel-tips
- Neal Schaffer — How To Use an Instagram Carousel to Create Max Marketing Effect: https://nealschaffer.com/instagram-carousel/
- alisadikinma/ai-image-carousel-prompt-gen — Carousel Best Practices (GitHub): https://github.com/alisadikinma/ai-image-carousel-prompt-gen/blob/HEAD/references/carousel-best-practices.md

**Comment-keyword automation**
- ManyChat — How to Set Up a Comment-to-DM Automation on Instagram (incl. HypeAuditor × ManyChat study, 6,000 creators): https://manychat.com/blog/instagram-quick-automation-comment-to-dm-guide/
- Orcalynx — ManyChat and Instagram DMs: The Growth Strategy Most Creators Are Sleeping On: https://www.orcalynx.com/blog/manychat-instagram-dms-growth
- Android Infotech — The Ultimate Guide to Free Instagram Comment-to-DM Automation: https://www.androidinfotech.com/instagram-comment-to-dm-automation-free/

**Captions**
- Neal Schaffer — Instagram Captions: How to Optimize Them for Engagement [14 Tips]: https://nealschaffer.com/instagram-captions/
- Sue Vu — How to Write an Instagram Caption: 7 Steps + Examples: https://suevu.com/instagram-captions/
- Sydium — How to Write Instagram Captions That Get Engagement: https://sydium.com/blog/instagram-caption-writing
- ig-caption skill (Jakeschincariol/instagram-agent-skill): https://www.awesomeskills.dev/en/skill/instagram-agent-arihant-ig-caption

**Stories & Highlights**
- Medium/post.buzz — Instagram Stories Strategy in 2026: https://medium.com/postbuzz/instagram-stories-strategy-in-2026-ideas-timing-and-what-the-data-says-c242f816a637
- SOL Social Media — 30+ Instagram Stories Ideas to Post, Schedule, and Convert: https://www.solsocialmedia.com/post/instagram-stories-ideas
- 624agency — 8 Instagram Story Highlights That Drive Sales: https://624agency.com/blog/instagram-story-highlights-that-drive-sales
- socialk.it — Instagram Highlights Strategy: Your Evergreen Storefront: https://socialk.it/en/blog/instagram-highlights-strategy
- OnlySocial — Instagram Story Highlights: How-To + 40 Ideas (2026): https://onlysocial.io/ways-to-use-instagram-story-highlights/
- InfluencerDB — Instagram Story Highlights: 2025 Setup That Converts: https://influencerdb.net/social-media-platform-playbooks/instagram-story-highlights/

**Timing / cadence**
- Hootsuite — How to create a social media calendar in 2026: https://blog.hootsuite.com/social-media-calendar/
- Content-OS — Best Time to Post on Instagram (4 studies compared): https://content-os.io/best-time/instagram
- Postmonk — Best Time to Post on Instagram in 2026: https://postmonk.co/blog/best-time-to-post-instagram
- Mubert — Best Time to Post on Instagram: 2026 Studies Compared: https://mubert.com/blog/best-time-to-post-on-instagram

**Grid / aesthetic**
- Postnext — Social Media Aesthetic: Build a Feed People Recognize: https://postnext.io/blog/social-media-aesthetic/
- Virallized — How to Plan Your Instagram Feed: Layouts and Tools (2026): https://www.virallized.com/how-to-plan-your-instagram-feed
- GraphicDesignEye — How to Create an Aesthetic Instagram Feed | 10 Patterns: https://graphicdesigneye.com/how-to-create-an-aesthetic-instagram-feed/
- Lumen Creative Media — Why Your Instagram Grid Isn't Growing Your Business: https://lumencreativemedia.com/your-insta-grid-isnt-growing-your-business/

**AI slop / dead patterns**
- AMOverview — Instagram Chief Faces Influencer Revolt Over Failure to Curb "AI Slop" in 2025: https://www.amoverview.com/instagram-chief-faces-influencer-revolt-over-failure-to-curb-ai-slop-in-2025/
- AI or Not — The Rise of Fake Influencers and How AI Blocker Detected the Secret Networks: https://www.aiornot.com/blog/the-rise-of-fake-influencers-and-how-ai-blocker-detected-the-secret-networks
- SocialPilot — How Social Media Platforms Handle AI Slops (Facts vs Myths): https://socialpilot.co/blog/how-social-media-platforms-handle-ai-slops

**Repo context (read-only):** `docs/DESIGN-SPECS.md` (§1 sizes, §3 type, §5 contrast, §6 handles/watermarks, §7 carousel anatomy, §8 story safe zones, §9 X-card, §11 patterns), `docs/TEMPLATE-BANK.md` (22 templates, carousel family, watermark rules), `backend/media_engine/providers/phase2_templates.py`.

---

## 11. What could NOT be verified (honest limits)

- **No instagram.com post page was opened directly.** Instagram post pages are login-walled and the VM browser cannot reach them; every bank entry rests on a public search-result summary (which quotes slide content, like/comment counts, and dates) rather than a direct view. A small number of summaries may paraphrase rather than quote slide text verbatim — deep dives flag where wording is paraphrased vs verified verbatim.
- **Stories could not be observed at all.** Stories expire after 24h and are login-walled; the Story section rests on Socialinsider's 161,180-Story dataset, Meta's published ranking explainer, Mosseri's public statements, and practitioner guides — not on observed Story sequences. The story-sequence deep dive is labelled as a composite pattern, not a single observed post.
- **Engagement numbers conflict across sources** (e.g. 0.55% vs 3.11% carousel engagement from different Socialinsider cuts). Rankings are consistent; absolutes are not. Treat percentages as order-of-magnitude.
- **Second-hand statistics** not traced to the underlying study: Later's +41% (5–10 word covers) and +30% (swipe cues) via PanoCollages; MarketingAgent.blog's slide-3 80% completion claim; "saves weighted 3×, DM shares 3–5×" via MarketingAgent.blog; poll engagement +15–25% via SOL Social Media; AI-slop engagement drops "up to 40%" via AMOverview. All flagged in-text where used.
- **Hashtag cap of 5** is reported by Social Media Today (Dec 2025) and corroborated by three independent guides, but Instagram's own announcement was not read directly.
- **HypeAuditor × ManyChat study** (6,000 creators) is reported by ManyChat itself — vendor-reported, treat as directional.
- **Individual post like/comment counts** in the bank come from search-result summaries dated at crawl time and will have moved since.
- **No Reels watch-time, completion, or audio data** was available — Reel deep dives describe visuals, text overlays, and captions only; durations are marked null unless stated in the source.
