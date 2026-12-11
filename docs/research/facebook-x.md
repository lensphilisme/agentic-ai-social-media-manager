# Facebook + X (Twitter) — Deep Analysis: How Viral Text and Image Posts Work

**Date researched:** 2026-11-29 · **Scope:** Facebook and X only · **Method:** public web search and public-page reads only. No logins, no private accounts, no bypassing protections. Facebook and X themselves largely block direct text fetching (login walls / JS feeds), so most post-level evidence below comes from verified public breakdowns, news coverage, and ranking-code analyses that quote the post verbatim — each file says so where that is the case. Direct-post URLs in the bank are the ones search returned verbatim; never invent a post URL.
**Companion files:** `data/viral-bank/deep-dives/fbx-*.md` (12 line-by-line breakdowns) and `data/viral-bank/facebook-x-entries.json` (150+ catalogued entries).

> How to read the numbers in this doc: where a figure comes from a named study or a platform's own published code, the source is named inline. Where figures disagree across studies (they often do — e.g. best posting times), the disagreement is shown, not averaged away. Anything marked "reported" is community-measured, not officially confirmed.

---

## 0. The one idea that explains both platforms

Both platforms now rank **predicted conversation, not predicted applause**.

- **Facebook** (Meta Transparency Center, via Webtonic/SocialPilot/SocialBee 2026 guides): four steps — inventory → signals → predictions → relevance score, per post per user. The prediction that matters most is *meaningful social interaction*: will this spark a comment, a reply thread, a share with commentary, time spent reading comments? A post with 50 long thoughtful comments can outrank a post with 5,000 passive likes (SocialPilot 2026 breakdown, cited in the Groups-vs-Pages analysis).
- **X** (open-source code, `xai-org/x-algorithm`, analysed Nov 2026 by Medium/@farid_plus, ClickStrike, Doomers, Tereza Tizkova): a model called Phoenix predicts the probability of ~20–25 actions per viewer per post and scores `sum(weight × probability)`. In the Nov 2026 weights, a reply is worth ~7× a like (5.0 vs 0.708); a reply on an original post from a mutual follow is worth ~28× (boost to 20.0); copy-link share is the single heaviest action at 20.0; quote 5.0; DM share 5.0; follow author 4.0; repost 1.0; like 0.708. Bookmarks carry **no weight** in the 2026 file; profile clicks went from heavy (2023) to zero. Posts older than 48 hours are filtered out of For You. The 2023 weights were different (reply 13.5, author-engaged reply 75, like 0.5) — treat any pre-2026 weight table as stale.

**Consequence for our system:** optimise every draft for *one specific reply or share-with-comment*, not for likes. A draft that earns "same" or a tag is worth more than a draft that earns 100 likes. This is the through-line of everything below.

---

## 1. Facebook viral text posts

### 1.1 Structure: the See More wall

- Facebook truncates at roughly **125 characters / ~150–200 characters on mobile** before "See more" (our own prompt pack `backend/prompts/facebook.md` says ~125; LetterCounter/Technogoober say ~150–200 on mobile). The first line must be a complete, self-contained hook. Anything that only makes sense after the cut is dead.
- The working skeleton, confirmed across the Friender swipe file (252 templates), Neal Schaffer (2026), Paperbell (2026) and our prompt pack: **Hook line → blank line → 2–4 short paragraphs, one idea each, 1–3 sentences → blank line → one ending** (one specific question OR one next step, never both, never two questions).
- **Length sweet spots — two different games:**
  - *Most engagement per post (likes/reactions):* **under 50 characters, ideally 40–80.** BuzzSumo's analysis of 800M–1B+ Facebook posts found posts under 50 characters most engaging; Jeff Bullas / Buddy Media data: ≤80 characters gets ~66% higher engagement than longer posts. Sprout Social, Social Media Today and LetterCounter all repeat the 40–80 figure. Caveat: the BuzzSumo data is from 2016 and is still the most-cited dataset — no newer study of that size exists publicly. Treat it as a strong directional rule, not a law.
  - *Most shares:* **longer posts win shares.** Dan Zarrella's analysis (via MakeUseOf): posts over 450 characters, especially ~450 and ~700 characters, get shared much more; short posts get more likes. So: short for reactions, long-and-story-driven for shares. A 300–600-character story post (our prompt pack's story target) is the share play; a 40–80-character line is the reaction play. Do not use one length for both jobs.
  - *The exception that proves the rule:* Humans of New York posts are long (multi-paragraph stories) and routinely get 100k+ likes and 1M+ likes on the biggest ones — because the story earns the length. Length is a tax; a real story pays it.
- **Paragraph rhythm:** one-sentence paragraphs, blank lines between them, no walls of text. The "See more" click is itself an engagement signal — a hook that creates an open loop ("We almost turned this one down. Then we saw the numbers.") converts the cut into a feature.
- **Hashtags:** BuzzSumo found posts **without** hashtags get more engagement on Facebook. Our prompt pack: 2–3 max, at the end, never mid-sentence. 5+ reads as spam (facebook-skills algorithm heuristics).
- **Links:** severe penalty now. Meta's Q1 2025 transparency report: **97.3% of the most-viewed US posts contained no external link** (cited in sociilabs facebook-conventions). Link posts suppress organic reach because Facebook wants users in-feed. Put links in the first comment, or don't post a link at all.

### 1.2 First-line hooks — exact patterns that recur

From the Viral Text Hook Bank, Friender's 252 templates, Paperbell, and the Ship 30 / SupaBird X work (the patterns cross platforms):

| Pattern | Shape (verbatim template) | Why it works |
|---|---|---|
| Bold claim + contradiction | "I hit $100K/month… and sometimes wish I was back at $30K." | Specific number + expectation violation |
| Myth-bust | "I used to think launches were the only way to scale. I was wrong — here's what actually changed everything." | Reader held the same belief; correction feels personal |
| Result + framework | "This 3-step storytelling method got me 53 warm leads in 7 days — here's exactly how I did it." | Tangible result + promise of a replicable method |
| Cultural POV | "Everyone talks about going viral. No one talks about what happens after." | Names the conversation everyone is already having |
| Near-quit story | "I almost quit my business last year. Here's the night everything changed." | Vulnerability + open loop |
| Specific scene | "You spend 45 minutes writing a post, hit publish, and get six likes." (prompt pack) | Reader recognises their own Tuesday |
| Counterintuitive claim | "The reason more effort is keeping you stuck" (Paperbell) | Pattern interrupt; argues against effort |
| Numbered pain | "3 things I stopped doing that doubled my income" | Number + result + subtraction (stopping, not adding) |
| Direct address | "To the [specific person], this is for you" / "POV: You [struggle] and then you find my page" | Identity call-out; the reader self-selects in |
| Question the reader already asks | "Are you still doing this by hand?" | No thinking required to answer |

**What the hooks have in common:** a number, a named person/type, a time, or a contradiction — in the first 5–10 words. Generic hooks ("Some thoughts on growth…", "Here's why consistency matters") fail because they contain no specific fact to disagree with, recognise, or want.

### 1.3 Storytelling formats

1. **Personal story (highest trust).** HONY is the canonical case: photo + first-person quote/story in the caption. Brandon Stanton's formula — one portrait, one quoted line or short interview, no moral stapled on — took the page from 75k to 900k+ likes in about a year (Inc., 2013) and to 17M+ Facebook likes by 2024 (Wikipedia). The Vidal Chastanet post (Jan 2015): a 13-year-old naming his principal ("she told each one of us that we matter") — 1M+ likes, 145,000 shares, 20,000 comments, and it ended with the boy and his principal meeting President Obama and a $100k+ fundraiser. Mechanism: a specific child, a specific adult, one quoted line, no ask. The fundraiser came *after* the emotion, in a follow-up post, not in the viral post itself.
2. **Lesson / framework.** "I did X, here's the 3-part system." Works when the system is named ("The two-question meeting filter" beats "better meetings" — SupaBird on Sahil Bloom). Unnamed advice is forgettable; named frameworks travel.
3. **List.** "7 habits…", "3 things I stopped doing…". BuzzSumo: list posts with the number 10 perform best of all numbers. Lists work on Facebook because each item is a separate shareable, quotable unit — and because the number in the hook promises a bounded read.
4. **Hot take / contrarian.** Works best when the audience already half-believes it and rarely hears it said out loud ("silent controversial opinion" — Ship 30 for 30). On Facebook this skews to values and lived experience rather than industry takes; the repost is the reader saying "this is me".
5. **Relatable scenario.** Jay Shetty on purpose/passion; Mel Robbins' "You're one decision away from a completely different life" (6,100+ likes, 1,500 shares — Paperbell). The test: can a reader tag a friend with no extra words? If yes, it will travel.
6. **Question post.** Easy questions = comment magnets (Friender: 28 question templates). But see §1.6 — the question must want a *real answer*, not a keyword.

### 1.4 Emoji use

- **Echobox study (5M posts, 1,000 businesses, 8 languages, 6 months):** posts with at least one emoji got **29% more pageviews** than those without — but **one emoji was the optimum**; benefits tail off after that. Best emoji by result: the downward blue arrow ⬇️ (directs an action), red heart ❤️, warning sign ⚠️; the right-pointing arrow ➡️ performed poorly. **Best placement: at the end of the message**, by far.
- **Counter-evidence:** a German nature-conservation study (600 posts, MDPI 2021) found emojis *reduced* overall engagement on Facebook for that niche — emojis reduced reactions with no compensating lift. And our prompt pack caps at 0–3, never a row, never at the start of every line, never replacing a word.
- **Synthesis:** one emoji, at the end, as punctuation of feeling or direction (⬇️ for "link in comments", ❤️ for a love post) — that is the evidence-backed rule. Emoji rows, emoji bullets, and emoji-as-words are the tell of a template, not a person. On Facebook, reactions themselves are emoji (Love/Haha/Wow/Sad/Angry); the post's own emoji should not compete with them.

### 1.5 Call-to-action placement

- **End, alone, one ask.** The prompt pack rule (one question OR one next step, on its own line) matches Paperbell and Laurel Portié's trick: **keep the post body short and deliver the deeper content in the comment section** — reply to your own post with the link/resource in the first comment. This does three things: keeps the post link-free (reach), creates a reason to open comments (ranking signal: time spent viewing comments), and gives the author a reason to reply (author replies are a strong signal).
- **Keyword comments ("comment YES for the guide") are engagement bait** — see §1.6. The safe version: ask a question whose answer you genuinely want, or offer the resource and let people ask for it in their own words.
- **"Tag someone who needs this"** is tag bait (demoted). The working version is a post so specific that people tag unprompted — the CTA is the content, not the instruction.

### 1.6 Comment-bait done right vs spammy engagement bait

**What Meta actually demotes** (Meta Newsroom, "Fighting Engagement Bait", Dec 2017, expanded to comments 2018 and video audio 2019; restated in Coruzant/Neal Schaffer 2026):

- **React bait:** "LIKE this if you're an Aries!" / using a reaction as a vote.
- **Share bait:** share to receive something.
- **Comment bait:** "comment YES", "comment a keyword", demanding a comment purely to generate one.
- **Tag bait:** "tag 3 friends".
- **Vote bait:** soliciting reactions as poll votes.
- Meta trained a classifier on hundreds of thousands of reviewed posts; detection is automated. **Repeat offenders get Page-level demotion** — reach drops on *everything* the Page publishes afterwards, not just the bait post. Comments containing engagement bait are also demoted.
- **Explicitly protected (not demoted):** posts asking for **help, advice, or recommendations** — missing-child reports, fundraising for a cause, travel tips. "The distinction is not whether you asked. It is whether you wanted the answer." (Coruzant.)

**Done right (comment-bait that is not bait):**

- A genuine question with a non-obvious answer: "What would you have done in that spot?" — the author wants the stories.
- A debatable stance that splits the room honestly (Jay Shetty's "hard conversations should make you closer" post: 24k likes, 200 comments, split between affirmation and pushback — the disagreement *is* the engagement, and it is real).
- A specific, answerable prompt: "What's the one tool you still do by hand?" — one-word answers are fine if the question is real; the problem is only when the answer is demanded as a toll.
- Replying fast in the first 60–90 minutes: Pages that replied to comments saw ~9.5% more reactions (Neal Schaffer, citing measured data). The first hour sets the trajectory; a handful of substantive comments earns a second distribution test.

**Spammy tells to avoid:** "Comment YES", "Type AMEN", "Share if you agree", "Tag someone", "Like = X, Love = Y", "99% will fail this", "Only geniuses can…". All are named demoted categories, and readers now recognise them as such — they cost trust as well as reach.

### 1.7 What gets shared vs liked vs commented (Facebook)

- **Likes:** short, warm, agreeable, low-effort. Short posts (<50 chars) maximise likes. A like is the cheapest signal and the weakest ranking input.
- **Shares:** identity + usefulness. People share what says something about *them* (values, humour, tribe) or what helps *their* friends (a useful list, a warning, a fundraiser). Long posts (450–700 chars) get shared more. Shares — especially shares *with commentary* and shares to Messenger/DMs — are the top reach signal; a share re-injects the post into a whole new network. Private-message shares are specifically called out as a top reach indicator (Social Media Examiner via Webtonic).
- **Comments:** questions, stakes, disagreement, personal stories. Long comments and reply threads outweigh like counts. The ranking model predicts "how likely you are to spend time viewing the comments" as its own signal.
- **Saves:** bookmarking for later; a quiet but real signal of usefulness (how-to, list, resource).
- **Angry/Sad reactions:** a study of 21,000 news posts / 57M reactions (Pritchard) found posts that drew "Angry" were *most* likely to be shared, "just likes" least likely. Strong emotion — including negative — travels further than mild approval. This is not a licence for outrage-bait; it explains why LADbible-style shock posts spread and why they also attract hides/reports, which collapse distribution.

---

## 2. Facebook quote / image posts

- **The image carries the idea; the caption extends it.** DigitalMarketer's rule, still sound: keep the quote on the image to **one sentence**, bold/italicise at most one or two words, flat colour or simple background (the message, not the image, is the point), and use a face when you can — quote boxes with a public figure outperform anonymous text. Our template bank agrees: quote-with-text posts are always made by putting text into a PNG (Satori/Pillow), never AI-generated imagery for quotes.
- **Text length split:** image = the line (under ~12 words, readable in a 1-second scroll); caption = the *second* thought — the story behind the line, the contradiction, the "here's when this is wrong" — not a repeat of the image text. A caption that repeats the image wastes the second surface. Mel Robbins' "You're one decision away from a completely different life" works as an image because it is one sentence; the caption's job is to say *which* decision, or *whose*.
- **Design that works (from DESIGN-SPECS.md + this research):** high contrast, one typeface family with weight contrast (not three fonts), generous margins, text never smaller than ~1/12 of canvas height, no stock-photo background fighting the words. Minimal dark/white, serif quote, and mono-type families in our bank all follow this. The 2026 failure mode is the opposite: gradient blobs, glow, and busy AI backgrounds behind thin white text — unreadable at feed size, and now recognisable as AI.
- **What flops:** generic motivational filler ("Believe you can and you're halfway there", "Dream it. Wish it. Do it.") — these are the most-copied quotes on Facebook (Alibaba/AIGift lists 100+ of them) and therefore the most invisible. A quote post needs either a *specific* author with a *specific* story, or a line sharp enough to be quoted back. Unattributed aphorisms are wallpaper.
- **Attribution matters:** misattributed quotes (Einstein never said most of what Facebook attributes to him) get called out in comments and the call-out becomes the post. Verify the attribution or drop the name.

## 3. Screenshot-comment reposts

### 3.1 The pattern

A screenshot of a tweet, a comment, a DM, a review, or another post — cropped, sometimes highlighted — reposted as an image with the reposter's own short caption on top. Kontentino's dictionary definition: "Someone else's tweet, now your post." It is one of the most common cross-platform moves because it solves three problems at once: it moves content where no share button exists, it preserves content that might be deleted, and it carries **proof** (the handle, timestamp, and like count are visible in the frame).

### 3.2 How the best ones frame it

- **Keep the handle and timestamp in the crop.** The taourl community consensus is blunt: cropping the handle out "is what turns a share into a misattribution". The handle *is* the credibility. Our screenshot feature (screenshots.py) must never crop identity out.
- **Crop tight, kill browser chrome.** One post, one comment, nothing else. The screenshot should read in under 2 seconds. If the comment needs context, the caption supplies it — the image does not get a second screenshot stapled on.
- **Highlight sparingly, if at all.** A single underline/highlight on the killer line helps on a long comment; highlighting everything highlights nothing. The best repost pages (see §3.3) mostly don't highlight — the caption does the pointing ("the third reply is the one").
- **Caption voice: short, human, additive.** The three working caption moves: (a) **the reaction** — "I have read this four times." (b) **the reframing** — one line that tells the reader what the screenshot *means* ("This is what happens when you don't recycle your pizza boxes" — Greta Thunberg's follow-up to the Tate exchange). (c) **the question** — "Has anyone else had this exact conversation?" The caption must add something the screenshot doesn't already say; a caption that repeats the screenshot is dead weight.
- **Credit visibly.** Name the author and platform in the caption as well as in the image. Screenshot posts "can boost your own engagement… however, they can be problematic for attribution" (Kontentino). Credit is both ethics and mechanics: credited authors sometimes engage, and their engagement brings their audience.

### 3.3 Who does it well — and what the pattern borrows

- **Pubity / LADbible-style curation pages:** screenshot + sensational headline + one-line caption. LADbible (50M followers) posts are a masterclass in the *mechanics* (bold white headline over the image, one-line caption, comment section as the product) and a warning in the *ethics*: the same mechanics with a fabricated or misleading headline produce outrage threads, hides, and reports. The 2025–26 LADbible posts surfaced in search (e.g. "MAN TAUNTED POLICE BY COMMENTING ON HIS OWN WANTED POSTER", "CYCLIST WHO KNEED GIRL, 5…") show the format at full power — and the comment sections show the cost: profanity, threats, and misinformation when the headline outruns the facts. Borrow the framing; do not borrow the fabrication.
- **Quote-tweet / screenshot cross-posters on X:** the same pattern in reverse — a Facebook comment screenshotted onto X, or a tweet screenshotted onto Instagram/Facebook. The cross-platform move works because each platform's audience hasn't seen the other platform's content. Our system should treat "found on X, posted to Facebook as a screenshot" as a first-class format, not a fallback.
- **News/commentary accounts:** screenshot of a public figure's post + one line of commentary. The screenshot is the evidence; the commentary is the product. This is the format our screenshot feature is built for.
- **HONY-style:** not a screenshot, but the same logic — someone else's words, presented with minimal mediation, the curator's taste doing the work.

### 3.4 Why it works — and where it flops

**Why it works:** (1) **Social proof in the frame** — like counts and a real handle are harder to fake than a typed claim. (2) **Drama without authorship** — the reposter gets the engagement of a fight they didn't start. (3) **Relatability at zero production cost** — a comment that says what everyone thinks, presented raw, beats a designed graphic. (4) **Cross-platform arbitrage** — content your audience hasn't seen, in a format native to where they are.

**Where it flops:** (1) **No credit / cropped handle** — readers call it theft, and the call-out outranks the post. (2) **Screenshot of a screenshot** — degraded, unreadable, obviously stolen twice. (3) **No added caption** — a bare screenshot with no voice is just re-uploading; the algorithm and the audience both treat it as low-effort. (4) **Private content** — screenshots from private accounts, locked groups, or DMs posted without consent. The taourl consensus: "re-uploading that content is a genuinely bad idea" when sharing was disabled or the account is private. (5) **Fake screenshots** — fabricated tweets (tools like TweetPik/makeitaquote make this trivial) are now assumed fake by default when the claim is convenient; one exposed fake poisons the page. Our feature must only capture *real, public* URLs (which screenshots.py already enforces via URL validation) and must never generate a fake post image. (6) **Outrage without a point** — the LADbible failure mode: engagement that is mostly anger produces hides/reports, which collapse future reach.

---

## 4. Facebook video / photo + text combos

- **All Facebook video is now Reels** (Meta, June 2025): "All videos posted to Facebook are now shared as Reels" with no length/format restriction. The old feed-video vs Reel distinction is gone for distribution.
- **Length:** Meta's own guidance — **10–30 seconds drives reach; 30 seconds–3 minutes+ drives engagement/community** (Meta for Creators, June 2025). Hootsuite: Reels 15–30s best, in-feed 30–60s. One 2026 benchmarking piece puts the Reels engagement sweet spot at 90–120s — notably longer than TikTok/Instagram — suggesting Facebook's audience sits longer. Practical rule: 15–30s for cold reach, 60–120s when the audience already follows you and the content earns it. Boosting only works on Reels ≤90s.
- **Reels get ~8.3× more reach than static posts** on Facebook in 2026 benchmarking (Vincent Goh, citing platform data) — treat as directional, single-source. Video time spent grew 20% YoY across Meta (2025).
- **Caption's job on video:** the first line is the title the sound-off scroller reads; on-screen text must carry the point for sound-off viewing (captions burned in — our video pipeline already does this). The written caption should *not* transcribe the video; it should add the takeaway, the link-in-comments, or the question.
- **Photo + text:** a single strong photo with a 40–80-character caption is still the highest-engagement static format; the photo stops the scroll, the short caption earns the like, and the comments do the rest. Photo posts with a long caption behave like text posts with an illustration — the length rules of §1.1 apply to the caption.
- **The 5-Minute Crafts pattern (NewsBomb leaderboard, Nov 2026):** a Reel with a **five-word caption** ("the build is the content") — 167k interactions, 1.8M views, 97% likes. When the visual does the work, the caption gets out of the way. Conversely, the Cute New World image post ("why we suddenly need so many data centers" as large type over an image, no link): 224k interactions, 5M views, 40,723 shares (18% of interactions) and 20,693 comments — the question *in the image* did the work, and the caption stayed minimal. Lesson: put the hook where the eye lands first — in the image for image posts, in the first line for text posts — and don't duplicate it.

## 5. Groups vs Pages dynamics

| | Page | Group |
|---|---|---|
| Organic reach (2025–26 reports) | **~1.25–1.65% of followers** per post (pilotposter 2026 study of 870k+ posts: 1.25%; sociilabs: 1.37–1.65%). A 10k-follower Page reaches ~100–600 people per post. | **~20–40% of members** per post in active groups (multiple 2026 guides; same 10k audience → 2,000–4,000 people). 10–30× the Page. |
| Engagement rate | ~2.1% (Meta Q3 2025 Creator Report via Henify) | ~6.8% — ~3× Pages |
| What it's for | SEO/indexed discovery, ads (ads require a Page), formal brand presence, reviews/hours | Retention, niche loyalty, conversation, conversion (members 4–7× more likely to join a paid program / refer) |
| Feed priority | Competes with Reels, Stories, ads, and recommended content | Same priority tier as friends/family; members can get notifications |
| Caveat (2026) | Reach has fallen steadily since 2018 (15–20% → ~1.5%) | **Passive groups lost reach too** — one consultant tracked groups losing 60–70% reach vs 2021; group posts no longer surface in the main feed unless they already have strong engagement. Active, conversation-driven groups gain; dead groups don't. |

**Strategy (hybrid, unanimous across sources):** Page for discoverability + ads + official presence; Group for the actual organic conversation. Post the same idea in both only if the Group version is rewritten as a discussion prompt, not copy-pasted — repeated near-duplicates trip a similarity penalty. For our system: the influencer's Page is the broadcast surface; a Group (when the user has one) is where questions, polls, and member stories live. Never promise Page reach the Group numbers imply.

---

## 6. X: text cards, threads, and the reply economy

### 6.1 The single post

- **Length:** 280 characters for standard accounts; Premium posts are longer but get cut behind "Show more". Best engagement at **71–100 characters** (ContentDrifter, citing Hootsuite 2025) and **100–200 characters** as the optimal range (social-posts-plugin). Our prompt pack targets 70–180. The first 2–3 words decide the scroll.
- **One idea per post.** Two ideas = two posts. Every word must earn the stop or the click; Ship 30's rule: "Every single word in your lead-in tweet should help with one of these two goals — stop the scroll, click to read more — otherwise cut it."
- **Hashtags:** 0–2 max, at the end, never as punchline. **Emoji:** 0–1; most strong X posts use none.
- **Links:** a link in the body costs reach (Postel's study of ~290k X posts: a link cost more than any hour of the day did). Put links in a reply or the final thread tweet, never the hook tweet.
- **Media lifts:** threads +70% vs plain post, video +50%, poll +30%, single image +20% (ContentDrifter profile). But media must deliver on the hook's promise — "Actual footage of me:" with a weak clip reads as a trick.

### 6.2 Hook tweets — exact patterns (verified examples)

From SupaBird (5 real posts with counts as of 2026-11-21) and Ship 30 for 30 (6 thread hooks):

1. **Lead with the event.** "I resigned from Anthropic today. I spent the last three years doing pretraining research at both OpenAI and Anthropic. Neither company is acting responsibly." — @hilbertspaess (Jacob Coxon), 2026-09-09: 798,988 likes, 166,516 reposts, 175.8M views. Event in 5 words → credential → verdict. *Backfires when the event is small or borrowed.*
2. **Specific effort meets unfair outcome.** "I hate Ai so much. I spent five hours on a lab report. No outside help, didn't even use google. It wasn't even graded because turnitin software said it was '80% Ai'." — @kvetchbian, 2,464 followers: 434,840 likes, 12.7M views. Small account, huge breakout — concrete numbers + a fear everyone shares + a real closing question. *The clearest proof that follower count is not the ceiling.*
3. **Expectation vs reality.** "'I don't know how I failed this exam. I studied.' Actual footage of me studying:" — @itsmetihboi, 1,811 followers: 270,408 likes, 48,489 reposts in 4 days. The quoted line is something everyone has said; the video is the punchline. Repost:like ratio ~1:5 — people share it to tag a friend.
4. **Label the take.** "unpopular opinion but your political views are more than opinions, they're a reflection of your values, your empathy, and the way you see humanity." — @TWOTIMESABITCH, 2025-12-31: 164,034 likes, 37,965 reposts, only 629 replies. Works best when your audience *agrees* — they repost it as a values statement. Replies low, reposts high.
5. **Milestone + honest lesson.** "I finished my PhD about 2 months ago, and I just want to share that: *I spent >5 of 6yrs convinced that I was uniquely behind or lost or dumb…" — @JacquieLudwig, 1,813 followers: 117,512 likes, 2,038 replies. Numbers make the confession believable; the last line is forwardable ("Struggling doesn't mean you don't belong").
6. **Shared confession.** "When I'm [state], I [oddly specific behaviour]." No clean real example in the SupaBird set — the more specific the habit, the more people feel caught; vague versions ("when I'm tired I'm unproductive") get nothing.
7. **Open the loop.** End the hook unfinished: "More below.", "here's what nobody told me:", a colon. Coxon and Ludwig both do this. *Backfires if what's below is weaker than the hook — after a few, hooks stop earning the click.*

Ship 30's additional verified hooks: "If you use it right, Twitter is the most powerful platform in the world." (declarative + controversial); "When Iron Man came out in 2008…" (moment-in-time + "Robert Downey Jr. was not a marquee star… paid $500k" + "$450m+ as Tony Stark" — beginning and end given, middle withheld); "If you're a man in your 20s, read this:" (name the exact WHO, then stop); "The KING of Youtube: Mr. Beast. Over the last 12 months, he's gained 50,000,000 subscribers. So I binge-watched 100 hours of his videos…"; "Over the past 10 years, I have read over 500 business books. 99% were 1 idea stretched across 300 pages. Save yourself the time. Read these 10 ↓"; "College completely failed in teaching me how to write. So I spent 500 hours studying legendary authors… But unlike college, these won't cost you $120,000."

**The 5 headline elements (Ship 30):** be CLEAR not clever; specify the WHO; specify the WHAT; specify the WHY; twist the knife. **The 6 first-sentence openers:** strong declarative; thought-provoking question; controversial opinion; moment in time; vulnerable statement; weird unique insight.

### 6.3 Thread structure

- **Sweet spot: 7–12 tweets** (rondoflow skill: 7-tweet template; autotweet: 7–12; social-posts-plugin: 5–12 for best completion). Naval's "How to Get Rich (without getting lucky)" is the outlier at 40 tweets — it works because every tweet is a standalone aphorism; do not copy its length, copy its density.
- **Tweet 1 (hook):** most compelling insight/result, specific numbers, signal it's a thread (🧵 or "(thread)" or "↓"). **Tweet 2 (context):** expand, set up why it matters, add curiosity. **Tweets 3–6 (core value):** ONE key insight per tweet, numbered, each valuable standalone, visual break every 3–4 tweets. **Tweet 7 (bridge/summary):** takeaways. **Tweet 8 (CTA):** ask a question (generates replies), quote-tweet your own first tweet (drives reposts), or point to profile/newsletter. Never put the link in tweet 1.
- **Each tweet must earn the next click.** No filler; short sentences; if a tweet doesn't work alone, cut it. Sahil Bloom's complex-topic thread ("With the rapid deterioration of the Russia/Ukraine situation, you're going to hear a lot about SWIFT… Here's a quick breakdown") works because tweet 1 names the complexity *and* promises a translation — the reader's job is only to keep reading.
- **Thread formats that recur (Hypefury):** advice thread; complex-topic explainer; expert-skill thread; "how I did it" thread; story thread; visual thread; compilation thread. Dickie Bush's origin tweet — "Who wants to write online every day for 30 days?" — became Ship 30 for 30 ($1M+ year 1) from a single question tweet; Sahil Bloom built to $10M revenue Twitter-first; Justin Welsh to $5M with zero employees (Parag Arora's verified GTM playbook). The pattern in all three: the thread is the *top* of a funnel to a newsletter/product, never the product itself.

### 6.4 Quote-tweet commentary

- **Structure:** your insight first (under ~150 chars), original below. "Make your addition valuable. Don't just say 'This.'" (social-posts-plugin). A quote-tweet with no addition is a repost with extra steps.
- **What works:** respectful counterpoint with reasoning; a specific example or number that extends the original; a short personal experience that confirms or complicates it; a useful follow-up question. Greta Thunberg's reply to Andrew Tate is the extreme case of quote-as-weapon: "yes, please do enlighten me. email me at smalldickenergy@getalife.com" — 3.3M likes, 329M views (most-viewed post in the Sorsa ranking), and the follow-up "This is what happens when you don't recycle your pizza boxes" after Tate's arrest. The reply was 11 words; the restraint was the point.
- **What flops:** dunking without adding information (the ratio you wanted, on yourself); quote-tweeting a small account to your large audience (dogpiling — readers punish it); "This." / "👆" / "Read this." with no reason to read it.

### 6.5 Text-card images (typography, colours)

- **Two distinct formats — don't confuse them:**
  1. **Tweet screenshot card:** the real post rendered as an image (avatar, handle, verified badge, timestamp, counts). Works when *social proof is the point* — quoting a customer, sourcing a claim, showing the numbers. Keep handle/badge/timestamp visible; that's the proof (Circleboom). Sizes: 16:9-ish card for X/WhatsApp, 1:1 for feed, 9:16 for Stories.
  2. **Designed quote card:** the words re-set in your typography on a clean background. Works when *the idea matters more than the frame* and for reuse across platforms. One line, high contrast, one font family, solid colour beats busy photo (Circleboom; our DESIGN-SPECS). The line is the whole game — a sharp tweet on a plain card beats a weak line on an ornate one.
- **iOS Notes / iMessage screenshots** (native-formats library): confession/list in Notes, or a two-person text exchange. Works because it "looks like an organic screenshot shared between friends — zero ad feel". Same rule as §3: keep it believable, never fabricate a conversation and present it as real.
- **Colours:** black-on-white and white-on-black dominate the viral text-card space because they read at any size and survive recompression. Colour is used as *one* accent (a highlight, a name, a number), not as a gradient wash. Our template bank's minimal dark/white and mono-type families match this; gradient-bar families should be used sparingly for text cards.

### 6.6 Reply-guy vs original formats

- **The strategy (SupaBird, ClimbX, 2026):** consistently leave thoughtful, timely replies under larger/relevant accounts in your niche; borrow their distribution. A reply on a 50k-impression post can out-see your own 200-view post. Pick **15–50 accounts, 2–10× your size** (not celebrities — reply #4,000 is invisible; mid-size accounts with short reply sections are the sweet spot). Reply in the **first 15–30 minutes**. Write **10–20 replies/day**, by hand. Spend roughly **70–80% of X time replying, 20–30% posting originals** (the 70/30 rule, repeated across 2026 guides).
- **Good reply vs bad reply:** good = adds an insight, example, number, respectful counterpoint, or follow-up question; 1–3 sentences; stands alone without the original. Bad = "Great post!", "So true 🔥", a single emoji, a wall of text, a sales pitch, a link to your product. The algorithm agrees: in the 2023 weights an author-engaged reply was worth 75 (150× a like); in 2026 a mutual-follow reply is worth 20.0 (28× a like). Replies are content — people should recognise your perspective from them.
- **Originals still matter:** replies build distribution; originals build the profile people land on. A great reply thread that leads to an empty profile converts nothing. Pin your best original; keep the bio sharp.
- **The insult origin matters:** "reply guy" started as an insult for people who reply to everything with praise or thirst. The reclaimed version works precisely because it *isn't* that — it adds something new every time. One generic reply undoes ten good ones in the eyes of the author whose thread you're in.

### 6.7 What gets shared vs liked vs commented (X)

- **Likes:** agreement, identity ("this is me"), humour. Cheapest signal (0.708). Most-liked tweets of all time are *moments*, not arguments: Chadwick Boseman's family's death announcement (6.7–7.5M likes), Obama's Mandela quote (3.4M), Musk's Coca-Cola joke (4.2M), Biden's "It's a new day in America" (3.3M). Eight of the top 10 came out of a news moment (LurkAPI). You cannot manufacture a moment; you can only be ready and be brief when one arrives.
- **Reposts:** verdicts and identity statements. People repost what they want *their* followers to think of them. Coxon's resignation verdict, the "unpopular opinion" values post, Oreo's "You can still dunk in the dark" (16k retweets in the first hour, ~$25M earned media). A repost is a public endorsement — it needs a complete, quotable thought.
- **Replies:** questions, unfairness, debate, confession. Kvetchbian's Turnitin post (1,698 replies from a 2.4k-follower account), Ludwig's PhD confession (2,038 replies). Replies are the heaviest-weighted action — design for them.
- **Quote-tweets:** disagreement-with-substance, or amplification-with-addition. Worth 5.0 — five times a plain repost in 2026 weights.
- **Copy-link / DM shares:** the heaviest single action (20.0 / 5.0). Invisible in public counts — the post that gets pasted into group chats is the post that actually travelled. Write lines worth pasting.

---

## 7. Posting cadence and timing

### Facebook

| Source | Best times (audience local time) | Cadence |
|---|---|---|
| Buffer 14M-post dataset (via Ohana Media) | **Thursday 9am** single best slot; Wed best day; weekday mornings 6–11am; Mon evenings 7–10pm; 12–5pm weakest; Saturday worst | 3–5 slots/week, clustered Wed–Thu mornings |
| HubSpot 2025 survey | 9am–noon, then 12–3pm; Monday now best day (was Saturday in 2024); Friday ~2× Saturday | Most marketers post a few times/week; 64% post less than daily; only 19.7% post multiple times/day |
| ContentStudio (22M posts) | Tue/Wed 2–3pm; Wed 8–9am; Thu 2pm & 10pm; Fri 2pm & 5pm; Sat 1–3pm; Sun 6pm & 10pm | 4–5 posts/week |
| ClickFarm | 7–9am, 1–3pm, 7–9pm; Wed/Thu best | 3–5 feed posts/week + 3–5 Stories/week; max 2/day |
| PostNext | 9–10am Tue–Thu for mass-market US pages; B2B 11am–1pm; evening pages 6–9pm; **post 1–2h before your follower peak** | 3–5/week; daily posting often *lowers* per-post engagement |

**Synthesis:** there is no universal best time — the studies disagree with each other (mornings vs afternoons) because audiences differ. The stable findings: **weekday mornings Tue–Thu, 3–5 posts/week, never more than 1–2/day, consistency over volume, and your own Page Insights ("When Your Fans Are Online") beats every generic table.** Post 1–2 hours before peak so the post is in-feed when followers arrive; the first 60–90 minutes set the trajectory.

### X

| Source | Best times | Cadence |
|---|---|---|
| Buffer Mar 2026 (8.7M+ posts) | Tue 9am; Wed 10am & 9am; best days Wed/Tue/Thu; Sat & Fri weakest; evenings 6–11pm weakest | 3–5/day, 3–4 sustainable |
| Sprout Social Mar 2026 (~307k profiles) | Tue–Thu 12–6pm; Mon 2–3pm & 5pm; weekends weakest | Hootsuite: 2–3/day |
| Hootsuite 2025 (1M+ posts) | Wed–Fri 9–11am overall best; Mon/Tue 10am; Sat 8–10am; Sun 9am–12pm | 2–3/day |
| ContentDrifter | Mon 8–10am UTC 2.52× median hour; Tue 9am UTC 2.36× | Max 8/day, 35/week, ≥1h apart |
| Autotweet / Postel | Tue–Thu 9am–3pm ET; Sun 6–9am ET in one 290k-post study | 3–5/day spaced 2–3h apart; 1–2 originals + replies |

**Synthesis:** X wants **2–5 original posts/day** (vs Facebook's 3–5/week — a ~5× cadence difference) plus replies; weekday mornings/middays Tue–Thu; weekends weakest. Buffer's consistency finding is the most useful number in this section: accounts posting in 20+ weeks got ~450% more engagement per post than accounts posting in ≤4 weeks. **A post has ~48 hours to find readers** (For You filters out older posts) — after that it is dead, so cadence is about *being present* when moments happen, not about scheduling perfection. And: **never post more than ~8/day or within an hour of your last post** — self-competition discounts each extra post from the same author in one person's feed.

---

## 8. What NOT to do — dead patterns and AI tells

### 8.1 Dead patterns (both platforms)

- Engagement bait in any of the five named forms (§1.6) — demoted, and Page-level on repeat.
- "Comment YES / Type AMEN / Tag 3 friends / Like = X, Love = Y".
- Link-in-post on Facebook; link-in-hook-tweet on X.
- Posting 5 humour posts in a row, or the same post reworded (similarity penalty).
- Generic motivational filler with no author, no story, no number.
- "Unpopular opinion" in front of a popular opinion — readers now see the label coming (SupaBird).
- Threads whose payoff is weaker than the hook; hooks are a loan, and readers collect.
- Reply-guy spam: "Great post!", emoji-only, link drops under big accounts.
- Screenshot reposts with the handle cropped out, or of private/DM content, or fabricated.
- Buying likes/followers: FTC rule 16 CFR Part 465 (effective Oct 2024) prohibits buying fake indicators of influence — civil penalties up to $53,088 per violation (2026 figure) — and it wrecks engagement ratios anyway.
- Hashtag stuffing (5+ on Facebook), hashtags mid-sentence, hashtags as punchline on X.

### 8.2 AI-tell signs people flag (beyond the 54 in `banned_patterns.md`)

Our prompt pack already bans: `delve`, `tapestry`, `landscape`, `realm`, `it's not about X, it's about Y`, `not just X, but Y`, `in today's fast-paced world`, em-dash crutch, `unlock/elevate/game-changer`, `moreover/furthermore`, `leverage/harness/seamless/robust`, `let's dive in`, `here's the thing`, `at the end of the day`, `move the needle`, `great question`, and 30+ more. Research for this doc (OpenAdapt Herald writing guide, July 2026 taxonomy; doodledood AI-tells catalogue; Bosh ai-writing-audit REFERENCE, synced Aug 2026; Molly AI Tell Killer, citing Kobak et al. *Science Advances* 2025 — 454 excess-frequency words in 15.1M PubMed abstracts — and Liang et al. *Nature Human Behaviour* 2025) adds the patterns in §10(a). The single most important research finding: **single-word bans are perishable** — "delve" dropped sharply in frontier models through 2025 once it became notorious, and OpenAI shipped em-dash suppression in Nov 2025. **Structure outlasts vocabulary.** The durable tells are: uniform sentence length (no burstiness — humans write a long winding sentence, then a short one), the rule-of-three list, the "not X but Y" contrast, the tidy "in conclusion" arc, and sycophantic openers. Our judge should score *cluster density* (3+ tells in a short span), not single-word hits — Wikipedia's own essay made the same move.

### 8.3 The Facebook/X difference in one line

Facebook rewards **the post that starts a conversation among people who know each other** (friends, family, Groups); X rewards **the post that starts a conversation among strangers who care about the same thing** (replies, quotes, mutual follows). A Facebook draft that reads like a press release dies; an X draft that reads like a Facebook status (long, warm, no edge) dies. Same influencer, same niche — different first line, different length, different ending.

---

## 9. Honest limits — what this research could NOT verify

1. **No direct access to Facebook or X feeds.** Both platforms block anonymous text fetching; facebook.com/x.com post URLs in the bank are link-checked by search providers, not opened by us. Post text quoted here comes from secondary sources that reproduce it (news articles, breakdowns, Know Your Meme, Adweek) — each deep-dive file states whether its post text is *directly quoted from a secondary source* or *analysed from a description*.
2. **Engagement numbers are snapshots.** Counts cited (e.g. SupaBird's Nov 2026 counts) are as-of dates in their sources and will have moved. Treat them as order-of-magnitude evidence, not live data.
3. **Best-time studies disagree and are mostly vendor studies.** Buffer, Sprout, Hootsuite, ContentStudio each sell scheduling tools; their datasets are large but their incentives are not neutral. No independent replication of the 40–80-character Facebook rule exists newer than BuzzSumo 2016.
4. **Groups reach figures (20–40%) come from vendor/consultant sources**, not Meta; one 2026 source reports groups losing 60–70% reach since 2021. Both are reported here.
5. **X 2026 weights** come from analyses of the open-source repo (Nov 2026 commits); X notes live production values can differ during experiments. The 2023 weights are included only to show what is stale.
6. **Screenshot-repost evidence is thin in formal literature** — it is documented mostly in how-to articles, dictionaries (Kontentino), and community Q&A (taourl). The framing guidance in §3 is synthesised from those plus the LADbible/Jay Shetty posts surfaced in search, and is labelled as such.
7. **No non-English evidence was gathered** beyond noting Meta's engagement-bait demotion expanded across languages (Spanish, Arabic, French, Italian, German, Portuguese, Mandarin, Hindi, Indonesian, Tagalog, Vietnamese, Thai, Turkish, Bengali, Bulgarian, Dutch, Greek, Hungarian, Korean, Malay, Polish, Romanian). Our influencers post in English/Spanish/Haitian Creole; Creole-specific virality patterns were not studied here.
8. **Survivorship bias everywhere.** Every "viral post" list shows winners. SupaBird says it plainly: "For every 'I spent five hours' post that reaches 12 million views, plenty of similar posts get a handful of likes." Nothing in this doc estimates a base rate.

---

## 10. Mapping to our system (read-only notes — no code)

### (a) New banned AI-tell patterns to add to `backend/prompts/banned_patterns.md`

Already banned (54): delve, tapestry, landscape, realm, it's-not-about-X-it's-about-Y, not-just-X-but-Y, in today's fast-paced world, unlock, elevate, game-changer, moreover, furthermore, it's important to note, in conclusion, navigate, crucial, em-dash crutch, leverage, harness, seamless, robust, pivotal, foster, showcase, streamline, empower, transformative, groundbreaking, synergy, paradigm, embark, intricate, vibrant, testament, utilize, facilitate, comprehensive, nuanced, multifaceted, unleash, supercharge, let's dive in, it's worth noting, in the world of, at the end of the day, here's the thing, in a nutshell, take it to the next level, move the needle, bridge the gap, great question.

**Proposed additions (each verified in the 2026 taxonomies cited in §8.2; add as backticked bullets in the same file format):**

*Lexical — high-confidence excess-frequency words (Kobak et al. 2025, 10×+ increase; Liang et al. 2025):*
- `underscore / underscores` — "underscores the importance of…" (top marker in both studies)
- `meticulous / meticulously` — stock precision adjective
- `showcasing` — already have `showcase`; add the -ing form explicitly
- `commendable` — praise word with no content
- `bolster / bolstered` — formal verb for strengthen
- `garner` — formal verb for get/win
- `resonate / resonated` — "resonated with audiences" (vague emotional claim)
- `illuminate / illuminating` — pretty verb for explain
- `encompass` — formal verb for include
- `unveil` — press-release verb
- `catalyze` — boardroom verb for cause
- `holistic` — filler adjective claiming completeness
- `cutting-edge` — hype adjective with no proof
- `profound / profoundly` — inflated depth claim
- `invaluable` — praise with no detail
- `notably` — formal connective (with moreover/furthermore family)
- `additionally` — same family
- `subsequently` / `consequently` — same family
- `significantly` — adverb inflation
- `seamlessly` — adverb form of banned `seamless`
- `journey` — "my journey" as a noun for any experience (era-stable marker)
- `insight / insights` — when used as a vague noun ("key insights") with no fact attached
- `ecosystem` — metaphor noun hiding the real thing
- `milestone` — press-release noun for any event
- `prowess` — inflated noun for skill

*Phrases / structural tells (band 2 — fire in clusters):*
- `it's important to remember / consider` — sibling of banned `it's important to note`
- `it bears mentioning` — RLHF hedging artifact
- `in today's digital age / in today's world` — sibling of `in today's fast-paced world`
- `a testament to` — sibling of banned `testament` (phrase form)
- `stands as a testament` — era-stable inflated-symbolism phrase
- `in the realm of` — sibling of banned `realm`
- `the landscape of` — sibling of banned `landscape`
- `when it comes to` — stock throat-clearing opener
- `in order to` — formal filler for "to"
- `a wide range of` — vague completeness claim
- `plays a crucial role` — combines banned `crucial` with a stock frame
- `it is worth considering` — hedging artifact
- `delve into` — already have `delve`; add the phrasal form
- `the truth is` — fake-reveal opener (often precedes a platitude)
- `the reality is` — same
- `at its core` — stock summariser that summarises nothing
- `in summary` / `to sum up` — siblings of banned `in conclusion`
- `firstly, secondly, thirdly` — essay scaffolding in a post
- `on the other hand` — only ban when used as a mechanical pivot with no real contrast (flag as cluster-only)
- `Great question! / Absolutely! / That's a fascinating point` — sycophantic reply openers (RLHF artifacts; OpenAI rolled the behaviour back in early 2025, which is why readers now spot it instantly)
- `As an AI language model` — already have both halves; add the combined form
- `I hope this helps` / `Hope this helps!` — chat-mode leakage closer
- `Feel free to` — chat-mode leakage ("feel free to reach out")
- `Rest assured` — corporate reassurance filler
- `It's a game of` / `It's not a sprint, it's a marathon` — dead metaphor pair
- Rule-of-three with parallel structure ("X, Y, and Z" where all three are abstract nouns) — structural, judge-scored, not a word ban
- Three em-dash clauses in one post — structural version of the existing em-dash ban
- Uniform sentence length (all sentences 12–20 words) — structural, judge-scored (burstiness check)

*Do NOT add (false-positive danger, per Wikipedia's essay):* single ordinary words that humans use constantly (`important`, `key`, `value`, `focus`, `change`); the em dash itself in moderation (one em dash is human; three is a crutch); "delve" alone as proof (perishable — judge on clusters).

### (b) Screenshot-repost as a feature — mapping notes (no code)

Current state: `backend/orchestrator/screenshots.py` (Playwright) captures a public URL and validates it; the multi-influencer model already has screenshot capture as a first-class pattern, but live capture against public URLs was **not** verified (VM browser can't reach the internet; works against local fixture in tests — PHASE2.md).

Mapping from this research to the feature:

1. **Source selection:** only public posts/comments (X, Facebook public posts, Reddit public threads, news comments). Never private accounts, locked groups, or DMs. URL validation already exists — extend the allow-list explicitly and reject anything requiring login. If the URL is unreachable, fail visibly; never fabricate a screenshot.
2. **Crop rule:** capture the post/comment *including* author handle, avatar, timestamp, and visible engagement counts. Never crop identity out — that is the line between curation and misattribution (§3.2). Crop out browser chrome, sidebars, and unrelated feed items.
3. **Caption generation:** the caption must be one of three moves — reaction ("I have read this four times."), reframing (one line on what it means), or a genuine question. It must **not** repeat the screenshot text. Prompt-pack addition: a screenshot-repost caption template with those three moves, capped at 1–2 sentences, 0–1 emoji.
4. **Credit:** caption names the author and platform ("via @handle on X") even though the image already shows it. The judge should fail any screenshot-repost draft with no credit line.
5. **Cross-platform direction:** the highest-value direction is X → Facebook/Instagram (audience hasn't seen it) and Facebook comment → X. The adapt step (`backend/orchestrator/adapt.py`) should treat screenshot-repost as its own channel form: image = screenshot PNG, caption = short additive line, story version = screenshot cropped vertical with the caption as overlay text.
6. **Safety gates (judge):** (a) source URL public and reachable; (b) handle/timestamp visible in the crop — verify by checking the capture bounding box includes the header row; (c) caption adds new information (judge checks caption ≠ screenshot text); (d) no private/personal data (phone numbers, addresses, children's names) in the captured region — if detected, refuse the repost; (e) no fabricated screenshots — the feature must never render a fake post (no TweetPik-style generation of invented posts); (f) outrage check — if the screenshot's main emotion is anger at a named private individual, route to human approval even in autonomous mode (reputational risk + hide/report risk).
7. **Cadence:** screenshot-reposts are spice, not the meal — max ~1 in 5 posts per influencer per week in the content mix; more than that and the page reads as a repost aggregator, which both audiences and ranking penalise (low-effort / unoriginal-content signals).
8. **Verification gap to close before enabling:** re-run the Playwright capture against a real public X/Facebook URL from a machine with internet access and confirm handle + timestamp survive the crop; PHASE2 noted this as unverified.

---

## Sources (all public, accessed 2026-11-29)

Meta Newsroom — Fighting Engagement Bait (2017, updated 2019) · Neal Schaffer — Facebook Engagement Posts: What Works in 2026 · Coruzant — Facebook Engagement in 2026 · sociilabs/sergebulaev — facebook-skills algorithm-heuristics · Buffer 14M-post dataset via Ohana Media · HubSpot 2025 posting-frequency survey · ContentStudio 22M-post timing study · SupaBird — 7 Viral Hook Patterns That Win on X (5 real posts, counts as of 2026-11-21) · Ship 30 for 30 — Twitter Thread Hooks (6 examples) · Hypefury — 7 Twitter Thread Formats (Naval, Sahil Bloom) · Parag Arora — Twitter GTM Playbook (27 verified $1M+ ARR companies) · Medium/@farid_plus, ClickStrike, Doomers, Tereza Tizkova — X algorithm 2026 from `xai-org/x-algorithm` · ClimbX / SupaBird — Reply Guy Strategy 2026 · Echobox — emoji study (5M posts) · BuzzSumo via Sprout/SocialMediaToday/LetterCounter — post-length data · Kontentino — Screenshot Post dictionary · taourl — screenshot/repost community discussion · Inc. / Wikipedia / Platform Magazine — Humans of New York · Paperbell — How To Go Viral on Facebook 2026 (Brené Brown, Mel Robbins, Jay Shetty) · NewsBomb via Publisher in a Box — Nov 2026 leaderboard (Cute New World, 5-Minute Crafts) · Adweek — Denny's "zoom in on the syrup" (2017) · Advergize / ReferralRock / 5WPR — Oreo, Wendy's #NuggsForCarter, Arby's/Pharrell · Know Your Meme / Dexerto / NME / TheWrap — Greta Thunberg × Andrew Tate · Sorsa / LurkAPI — most-liked tweets · OpenAdapt Herald writing guide (July 2026) · doodledood AI-tells catalogue · Bosh ai-writing-audit REFERENCE (Aug 2026) · Kobak et al., Science Advances 2025; Liang et al., Nature Human Behaviour 2025 (via the above) · Hootsuite — video length guide · Meta for Creators (June 2025) — all Facebook video is Reels. Full URL list: `data/viral-bank/facebook-x-entries.json`.
