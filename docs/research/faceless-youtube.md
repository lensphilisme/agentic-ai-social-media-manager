# Faceless YouTube — Deep Analysis

**Date:** 2026-11-29 · **Research-only** (no code changes) · **Bank:** 130 verified
entries in `data/viral-bank/youtube-entries.json`, 12 deep dives in
`data/viral-bank/deep-dives/`

## Method and evidence limits — read this first

This doc is built from public sources only: search results, public video pages,
published transcripts (youtube2text.diguardia.org, youtubetotranscript.com,
summ.site, lingodew.com), channel statistics pages (vidIQ, Social Blade and
similar), public archive listings (archive.ventilaar.net), and published
analyses of retention, captions, licensing and policy. **No video was watched
directly in a player**; every deep dive says so in its own header and marks
reconstructed timestamps with ≈. Where a claim rests on a practitioner guide
rather than platform data, it is labelled as a guide claim. Where a creator
attribution rests on search context rather than a verified channel page, it is
flagged. Exact cuts-per-minute and B-roll percentages are **estimates from
practitioner guides, not measured frame counts** — treat them as working ranges,
not data. View and subscriber counts are as reported by public sources on
2026-11-29 and will have moved since.

Two sourcing notes matter for anyone reusing this work:

- **Video IDs** in the bank come from verbatim URLs returned by search/open
  results (watch URLs, embed URLs, and archive listings that print the video ID
  next to its title). One Kurzgesagt entry's ID was taken from a vidIQ video
  page URL returned by `browser.open`. No ID was guessed or reconstructed.
- **Entries were dropped** when a title or creator could not be verified
  (e.g. several IDs from multi-channel search results with no title attached,
  and a Bright Side attribution that could not be confirmed). The bank has 130
  entries; the count was verified by script (130 entries, 130 unique URLs, 29
  creators).

---

## 1. Niches that dominate faceless

Faceless YouTube is not one genre. It is a set of niches that share a production
model (no on-camera host) but differ sharply in hook, length, voice and money.
The RPM picture (vidrush.ai analysis of 7,038 faceless long-form channels,
figures as of Nov 2026) sets the economics: business median RPM **$3.11**,
personal finance **$3.01**, history **$2.99**, psychology **$2.66**, science
**$2.57**; finance CPMs run **$10–$20**. Horror and true crime earn *more in
total* than their RPM suggests, because their view counts are higher. The
implication for our system: niche choice is a revenue decision before it is a
creative one, and the highest-RPM niches (business, finance) are also the ones
with the strictest accuracy demands.

### 1.1 History

The oldest and most durable faceless niche. Two sub-types: **animated explainers**
and **long-form documentaries**.

- **OverSimplified** (9.6M subs / 1.4B views) — cartoon history with a joke every
  15–20 seconds. "WW2 – OverSimplified (Part 1)"
  (https://www.youtube.com/watch?v=_uk_6vfqwTA, ~105M views, 15 Mar 2018) opens
  with a sponsor read turned into a Churchill joke. Part 2
  (https://www.youtube.com/watch?v=fo2Rb9h788s, 68M) exists because Part 1's
  ending is a cliffhanger. Publishes 1–2 videos a year on a ~12-month production
  cycle, 33 videos total — proof that density of jokes and accuracy of the
  skeleton beat frequency.
- **Kings and Generals** (4.2M subs / 1.1B views) — animated battle documentaries,
  ~7 videos a week, long-form averaging ~2h (mega-documentary compilations).
  Top video "How Rome Conquered Greece" (20M, Nov 2020). The opposite cadence
  model to OverSimplified: volume plus compilation length.
- **Fall of Civilizations** — 1–7 hour episodes; the extreme long-form end of
  the niche, built for the "watch while doing something else" audience.
- **Weird History** — "Why Medieval People Slept Twice a Night and More |
  Weird History for Sleep" (https://www.youtube.com/watch?v=LrqOaDSPnhE, 3h)
  is a *sleep compilation*: the video is designed to be fallen asleep to, which
  inverts every retention metric and still earns millions of views.
- **Odyssey / History Hit** — "The Complete Story Of The Rise & Fall Of The
  Aztecs" (https://www.youtube.com/watch?v=cXEgBoO4EJg). Institutional backing
  (History Hit) is the authority signal.
- **Smithsonian Channel** — "The Rise and Fall of the Aztec Civilization"
  (https://www.youtube.com/watch?v=y0fFpNyNJsM). Same topic as Odyssey's video;
  the Smithsonian name is the hook.

**What makes history work:** the past is a bottomless source of stories with
known endings, so the video's job is not to report news but to *retell well*.
The winning formats are comedy-first (OverSimplified), scale-first (Kings and
Generals' maps), or sleep-first (Weird History). The failure mode is the
textbook voice — a narrator who sounds like they are reading Wikipedia.

### 1.2 Finance and money

The highest-RPM niche, and the one where the July 2025 policy update bites
hardest (generic "make money online" is specifically targeted).

- **MagnatesMedia** (1.9M subs) — long-form business documentaries. "The Secret
  Chinese Company That Owns Everything"
  (https://www.youtube.com/watch?v=51fWzJ-A5w4, 12.1M views, 24 Feb 2023)
  opens with a verbatim audience question: "Can I have a quick show of hands,
  who's heard of 10cent?" Channel top 10 includes Rockefeller (7.8M),
  Coca-Cola (7.65M), Netflix collapsing (6.56M), Silk Road (6.06M).
- **Economics Explained** — country-comparison explainers with charts and maps.
  "Why Is Mexico So Poor? (It Was 3x Richer Than South Korea)"
  (https://www.youtube.com/watch?v=foZrrWwV7Po); "Why Is America So Rich?"
  (https://www.youtube.com/watch?v=BGWIRowgSE8); "Why China Still Makes
  Everything and India Doesnt"
  (https://www.youtube.com/watch?v=KfceZb9Q7jk). The format is a question the
  viewer cannot answer, answered with data.
- **Alux.com** (5.1M subs, 3,000+ videos) — daily numbered lists. "15 FASTEST
  Ways to Get RICH (Legally)"
  (https://www.youtube.com/watch?v=7N2WFtovJCQ, chapters 0:00–18:10); "15
  Things To Do If You Win The Lottery"
  (https://www.youtube.com/watch?v=Q3EcbIwmVNQ). Roughly daily for 9+ years —
  the highest-volume format in the bank.
- **Graham Stephan** (~5M subs), **The Plain Bagel**, **Primate Economics**
  (577K) — the explainer end of the niche, where the host is often on camera;
  included here as the contrast that shows finance splits between faceless
  lists and face-led explainers.

**What makes finance work:** a number in the title, a comparison the viewer
cannot resolve alone, and a specific mechanism (not just an outcome). The
failure mode is the generic listicle with interchangeable items — exactly what
the July 2025 "inauthentic content" rules describe.

### 1.3 True crime

The highest-view niche in the bank, and the one where the human voice matters
most.

- **MrBallen** (11.3–11.4M subs, ~232M views in the 12 months to 2026-10-20) —
  strange true stories told like campfire tales. "Born Together"
  (https://www.youtube.com/watch?v=uDzjbV_g4iI); "The Clearing"
  (https://www.youtube.com/watch?v=MHmmd6rGRSw); "Into the Woods"
  (https://youtu.be/JsDQD4AmwQY).
- **JCS – Criminal Psychology** (5.64M subs) — real interrogation footage
  dissected by a calm narrator. "What pretending to be crazy looks like"
  (https://www.youtube.com/watch?v=Mwt35SEeR9w, 59:06, 67.1M views, 26 May
  2021; 30M+ views in its first week). Only 25 videos total — scarcity plus
  depth.
- **fern** (5.7M subs, 252M views in the same 12 months, #1 true-crime channel
  by views) — armchair documentaries, almost weekly, each with a public Google
  Doc of sources. "The Man Who Outsmarted EVERY Casino Employee"
  (https://www.youtube.com/watch?v=FiuamEo2K_k); "How the Most Dangerous Nazi
  was Assassinated" (https://www.youtube.com/watch?v=VKXQnBlzqzs); "Why Otto
  Warmbier Didn't Survive North Korea"
  (https://www.youtube.com/watch?v=yXdzKqhEA9M); "Camp 14: The Most Horrible
  Place in North Korea" (https://www.youtube.com/watch?v=8Gm7kSUkBAk).
- **That Chapter** (2.29M) — case analysis through documents and photos. "MAN
  EATER: The Twisted Case of Tracey Richter"
  (https://www.youtube.com/watch?v=VpzW4R_Fv6Y); "She Whispered to the Bank
  Teller That Her Family Was Tied Up"
  (https://www.youtube.com/watch?v=bddMsJxU9ZA).
- **Kendall Rae** (4.1M), **Bailey Sarian** (8M), **Rotten Mango**, **Dr
  Insanity** (6.1M), **Explore With Us**, **Coffeehouse Crime** — the long tail
  that proves the niche supports many voices, not one winner.

**What makes true crime work:** real footage or real documents, a calm narrator,
and a case structure the viewer can follow. The failure mode is sensationalism
without sources — the audience can tell, and the July 2025 rules punish
repetitive retellings of the same case with no new research.

### 1.4 Business documentaries

A sub-niche of finance, but distinct: the story is a company, not a market.

- **ColdFusion** (~5.22M subs) — calm tech-history documentaries. "Enron – The
  Biggest Fraud in History"
  (https://www.youtube.com/watch?v=e5qC1YGRMKI) opens: "Hi, welcome to another
  ColdFusion video… Enron was once the seventh largest corporation…"; "How
  This 31 Year Old Woman Scammed JP Morgan"
  (https://www.youtube.com/watch?v=Kfdj3AfDD74); "Scandal and Betrayal: The
  Story of How Twitter Started"
  (https://www.youtube.com/watch?v=p8N0xN0ihMA).
- **James Jani** (2.2M) — exposés. "The Dark World of New Age Gurus"
  (https://www.youtube.com/watch?v=yyktccr5apU). Dormant — last upload ~731
  days before the analysis, which shows even a strong channel can stall.
- **Company Man** (1.79M), **Moon** — the company-profile format.
- **Corporate Autopsy** — "How Bernard Arnault Bought the World's Most
  Expensive Empire for $1"
  (https://www.youtube.com/watch?v=h3B4mT0F6N8).
- **The Fallout File** — "They Were Warned: 5 Ways Billion-Dollar Companies
  Fail" (https://www.youtube.com/watch?v=VCJk6qNiXsc). Its description
  discloses AI voice (ElevenLabs v3), AI-generated collage images, and a
  Remotion edit — the honest version of the AI-assisted format.
- **The Rise & Ruin** — "Blockbuster Laughed Netflix Out of the Room — Then
  Lost Everything" (https://www.youtube.com/watch?v=mzwdTgx8yA0).

**What makes business docs work:** a rise-and-fall arc, a mechanism explained
clearly (not just an outcome), and a human consequence at the end. The failure
mode is a Wikipedia summary with stock footage — no mechanism, no consequence.

### 1.5 Science

The niche where custom visuals are the moat.

- **Kurzgesagt – In a Nutshell** (25.8M subs / 4.03B views / 403 videos) — 100%
  custom animation. "The Egg – A Short Story"
  (https://www.youtube.com/watch?v=h6fcK_fRYaI, 8:06, 35.6M views, 1 Sep
  2019) opens: "You were on your way home when you died." "Optimistic
  Nihilism" (https://www.youtube.com/watch?v=MBRqu0YOH14) opens: "The world
  was made for us…" Recent long-form runs 12–22 min: "AI Just Crossed the
  Terrifying Line – Now What?" (https://www.youtube.com/watch?v=ujkD4SxPKOI,
  21:44, 24.4M views, Oct 2026). Shorts run ~1:11–1:23. All-time top: "The
  Coronavirus Explained & What You Should Do" (~89.5–90M).
- **AsapSCIENCE** (10.8M / 2.1B / 569 videos) — whiteboard science. Top videos:
  "Do You Hear 'Yanny' or 'Laurel'?" (68M), "The Periodic Table Song (2018
  Update!)" (66M), "How To Fall Asleep In 2 Minutes" (32.8M).
- **The Infographics Show** (15.5M / 7.0B / ~6,400 videos) — daily animated
  explainers. "What Happens When You Die?" (27.4M, Feb 2018); "Russian Sleep
  Experiment – EXPLAINED" (22.5M). The volume extreme: ~daily uploads.
- **Veritasium** — host-on-camera, included as the contrast: the same science
  niche, but the face is the brand. "Why Are 96,000,000 Black Balls on This
  Reservoir?" (113M). The shade-balls transcript opens: "These are shade balls.
  They're being dumped into this water reservoir in Los Angeles, and contrary
  to what you may have heard, their main purpose is not to reduce evaporation."
- **LEMMiNO** — the research-first end of science/mystery. See §1.8.

**What makes science work:** a visual language that cannot be confused with
any other channel (Kurzgesagt's flat vector style, AsapSCIENCE's whiteboard),
and a question the viewer has actually asked. The failure mode is the generic
"amazing facts" video with stock footage — no visual identity, no question.

### 1.6 Geography and systems

- **Wendover Productions** (4.9M / 849M / 293 videos) — systems explained
  through maps. Top: "Cities at Sea: How Aircraft Carriers Work" (14.1M);
  "China's Geography Problem" (12.7M); "The Economics of Airline Class"
  (12.2M).
- **RealLifeLore** (7.9M / 2.0B) — "The Ocean is Way Deeper Than You Think"
  (50M); "What's the Deepest Hole We Can Possibly Dig?" (48M).
- **Half as Interesting** (~2.95M) — "What's the Longest Drivable Distance on
  Earth?" (8.22M).
- **PolyMatter** — "Why Has Every Perfect Society Failed? 5 Reasons (and 1
  Surprise)" (https://www.youtube.com/watch?v=Ehom32PIcys).

**What makes it work:** the map is the argument. A geography video that does
not show the viewer something spatial is a podcast with pictures.

### 1.7 Sports stories

- **Secret Base / SB Nation** (1.51M) — series-led: Dorktown, Pretty Good, Beef
  History, Collapse. The series format turns one-off stories into a franchise
  the audience follows.
- **JxmyHighroller** (2.57M / 218 videos) — NBA stories told with the same
  documentary grammar as true crime: a mystery, an investigation, a payoff.

**What makes it work:** sports is true crime with a box score — the same
case-structure, the same calm narration, the same payoff timing. The audience
already cares about the outcome, so the video's job is to explain *why* it
happened.

### 1.8 Mystery and internet rabbit holes

- **LEMMiNO** — the research-first extreme. "The Universal S"
  (https://www.youtube.com/watch?v=RQdxHi4_Pvc, 18:52, 8.6–8.7M views, 10 Aug
  2019) opens: "After five years of searching, I have finally found…
  something." The payoff is an 1890 textbook by Frederick Newton Willson,
  "Mechanical Graphics". "The Kennedy Assassination: Inside the Book
  Depository" (https://www.youtube.com/watch?v=5u7euN1HTuU, ~90 min);
  "The Unbreakable Kryptos Code"
  (https://www.youtube.com/watch?v=jVpsLMCIB0Y); "Cicada 3301: An Internet
  Mystery" (https://www.youtube.com/watch?v=I2O7blSSzpI); "The Dyatlov Pass
  Case" (https://www.youtube.com/watch?v=Y8RigxxiilI). Publishes roughly once
  a year.
- **Nexpo** — "The Internet's Deepest Rabbit Hole"
  (https://www.youtube.com/watch?v=6zLCZ_Ic1hI, chapters 0:00 "A Desperate
  Plea" … 46:40 title chapter) opens at 0:34: "Saturday. Wildfires are
  decimating Hawaii." **Nick Crowley** — "YouTube's Darkest Rabbit Hole (feat.
  Nexpo)" (https://www.youtube.com/watch?v=aH0PopW5nEk).
- **fern** also plays here (see §1.3) — the niches overlap, and the best
  channels straddle two or three.

**What makes mystery work:** a genuine question the narrator has spent real
time on, an elimination structure (theories ruled out one by one), and a
specific, verifiable payoff (a date, a name, a document). The failure mode is
the unsolved mystery with no resolution — a shrug dressed as a cliffhanger.

### 1.9 Horror narration

- **Mr. Nightmare** (7.2M) — first-person true scary stories, slow flat
  narration, near-black visuals. "School Lockdown Stories"
  (https://www.youtube.com/watch?v=t281rgbCfLI); "Nightshift Stories"
  (https://www.youtube.com/watch?v=UgOAIxjyDhQ); "3 True Scary Field Trip
  Horror Stories (Vol. 3)"
  (https://www.youtube.com/watch?v=0iAbxGxxU-Y). A published transcript of "3
  Terrifying TRUE Scary Stories" opens: "This happened many years ago. I've
  never liked camping…" (video ID unverified — see deep dive 11).
- **Chills** (6.2M), **MrCreepyPasta** (1.7M), **Lazy Masquerade**, **Darkness
  Prevails** — the long tail.
- **Cursed Voices** — "4 Books That Taught People to Fake Possession"
  (https://www.youtube.com/watch?v=ZOiNv1OMz-g).

**What makes horror work:** first-person voice, slowness, and a specific
opening (a place, a time, a feeling). The format is the cheapest in the bank
to produce — which is why it is the most copied by AI slop channels, and the
most exposed to the July 2025 rules.

### 1.10 Motivation and self-improvement

- **Ben Lionel Scott** (3.5M), **Pursuit of Wonder**, **Escaping Ordinary** —
  cinematic montages over philosophical narration. The format is footage plus
  voice; the voice is the product.
- **Alux.com** also plays here (see §1.2) — "15 Underrated Luxuries You Already
  Have Access To" (https://www.youtube.com/watch?v=PPcM2KAc7IQ) is a reframe,
  not a wealth list.

**What makes motivation work:** a usable idea, not a platitude. The failure
mode is the generic quote video — specifically targeted by the July 2025 update.

### 1.11 What-if / hypothetical (including Shorts)

- **Zack D. Films** (29.7M subs, ~83.3B total views as of 2026-11-16) — 3D
  animated hypotheticals. "What If Everyone Got $10,000 Every Month? (It's a
  Trap)" (https://www.youtube.com/watch?v=ShHYvZqvygE) opens, per its
  description: "You wake up. Your phone buzzes. $10,000 just landed in your
  bank account." "What If You Had Infinite IQ for 24 Hours?"
  (https://www.youtube.com/watch?v=za9zU4qJ5eY, chapters 00:00 "Hour 23" …
  09:47); "What If Every Adult Disappeared Tomorrow?"
  (https://www.youtube.com/watch?v=k2ubDoYlCMQ); Shorts: "What Happens If You
  Use a Giant Pole to Jump Over a Building?"
  (https://www.youtube.com/shorts/RLODAInvpJs).
- **Bright Side** — "What If You Woke Up in the Game You Last Played"
  (https://www.youtube.com/watch?v=1wpN5VjxGVc); "What If We Had Eagle Vision"
  (https://www.youtube.com/watch?v=dqrtlEtrUJI); "What If the Color Green
  Disappeared for 24 Hours"
  (https://www.youtube.com/watch?v=RaGX0tWsgX4); "What If You Ate Moldy Bread
  by Accident?" (https://www.youtube.com/watch?v=BTqGTv-_MYc).
- **What If channel** — the namesake of the niche.

**What makes what-if work:** a concrete, imaginable premise (a number, a time
limit, a specific change), a cost or twist (not just a power fantasy), and a
structure the viewer can track (hours, steps, stages). The 3D animation is the
moat — a what-if script over generic stock reads as AI slop, because the
audience expects the distinctive look.

### 1.12 Compilations

- **Daily Dose Of Internet** (20.7M subs / 17.7B views / 2,031 videos, 2–3
  uploads a week) — "The Best Of The Internet (2024)"
  (https://www.youtube.com/watch?v=lC9emrW0F2o); "He Pressed The Wrong
  Button" (https://www.youtube.com/watch?v=YM_F5lTeEPg, chapters 0:03–14:04).
  Top videos: "Skiers Didn't See the Cliff Coming" (238M); "He Didn't Think
  This Through..." (211M).
- **YourWTFacts** — "17 Weird True Stories That Sound Made Up"
  (https://www.youtube.com/watch?v=qRAfF7u65AI).

**What makes compilations work:** payoff density (a surprising clip every 20–30
seconds) and curation judgement. The failure mode is the unattributed reupload
— a compilation without provenance is a copyright problem, not a format.

### 1.13 Sleep and ambient

- **Michelle's Sanctuary**, **Lofi Girl** (13M+) — long ambient videos
  designed to be slept or worked to. The retention metric is inverted: the
  audience *wants* to fall asleep, and the video succeeds by not waking them.

---

## 2. Hooks: the first 15–30 seconds

The data point that anchors this section comes from a retention-scripting guide
(guide claim, not platform data): the steepest drop-off is in the first 30
seconds; ~55% of viewers are lost in the first 60 seconds and ~20% in the first
10 seconds. The working target in the same guide is 70%+ retention at 30 seconds
(80%+ is exceptional). In the autoplay era (2025+), the first 5 seconds act as
an extension of the thumbnail — the viewer has already decided to click, and the
opening either confirms the click or wastes it.

The verified openings in this bank fall into six patterns. Each is illustrated
with a verbatim line where one could be verified; where no verbatim line was
available, the pattern is described without inventing one.

### 2.1 The knowledge-gap question

> "Can I have a quick show of hands, who's heard of 10cent?" — MagnatesMedia,
> "The Secret Chinese Company That Owns Everything"
> (https://www.youtube.com/watch?v=51fWzJ-A5w4)

The viewer is asked a question they will answer wrong. The gap between what
they know and what they use is the video. **Mechanics:** the question flatters
nobody and accuses nobody; it just exposes a gap, and the video is the answer.
Works best for business and systems topics where the audience's ignorance is
structural (they use the product, they do not know the company).

### 2.2 The second-person death sentence

> "You were on your way home when you died." — Kurzgesagt, "The Egg – A Short
> Story" (https://www.youtube.com/watch?v=h6fcK_fRYaI)

The viewer *is* the protagonist, and they are already dead. There is no way to
be a passive viewer after that sentence. **Mechanics:** second person plus an
extreme event in the first sentence. Only reproducible for stories that can
genuinely address the viewer; applied to a listicle it reads as a gimmick.

### 2.3 The assumption stated, then broken

> "The world was made for us…" — Kurzgesagt, "Optimistic Nihilism"
> (https://www.youtube.com/watch?v=MBRqu0YOH14)

One sentence of agreement, then the dismantling. **Mechanics:** the viewer
walks in holding a belief; the video states it and takes it away in the same
breath. The small, personal loss creates the need to keep watching for the
recovery. Works for philosophy, science and any topic where the audience holds
a wrong intuition.

### 2.4 The personal quest with a withheld answer

> "After five years of searching, I have finally found… something." — LEMMiNO,
> "The Universal S" (https://www.youtube.com/watch?v=RQdxHi4_Pvc)

"I have finally found… something" — not "the answer", just "something". The
hesitation is the hook. **Mechanics:** state the time invested (five years),
state that you found something, do not say what. The gap between "found" and
"what" is the retention engine. Only works when the research is real; a faked
quest reads as a tease and the audience punishes it.

### 2.5 The in-medias-res crisis

> "Saturday. Wildfires are decimating Hawaii." — Nexpo, "The Internet's Deepest
> Rabbit Hole" (https://www.youtube.com/watch?v=6zLCZ_Ic1hI, 0:34)

Present tense, inside an unfolding disaster, with 24 seconds of music before
the first word. **Mechanics:** start inside the event, not before it. The
viewer does not know why Hawaii matters to the rabbit hole yet, and that
not-knowing is the first open loop. The present tense creates urgency that past
tense cannot.

### 2.6 The scale fact

> "Hi, welcome to another ColdFusion video… Enron was once the seventh largest
> corporation…" — ColdFusion, "Enron – The Biggest Fraud in History"
> (https://www.youtube.com/watch?v=e5qC1YGRMKI)

One sentence of greeting, then the biggest number in the story. **Mechanics:**
a number makes the fraud that follows feel enormous. The greeting lasts one
sentence — the channel's brand is that the greeting is the *only* greeting, and
then the story starts.

### 2.7 The first-person confession

> "This happened many years ago. I've never liked camping…" — Mr. Nightmare,
> "3 Terrifying TRUE Scary Stories" (transcript via summ.site; video ID
> unverified)

A confession, not a summary. **Mechanics:** "this happened" promises a true
story; "I've never liked camping" gives the viewer a person with a feeling.
The viewer is being told a secret by someone who lived it.

### 2.8 The joke first

> "This video was made possible by Skillshare. Churchill was a man with many
> talents." — OverSimplified, "WW2 – OverSimplified (Part 1)"
> (https://www.youtube.com/watch?v=_uk_6vfqwTA)

The sponsor read *is* the joke. **Mechanics:** the first line makes the viewer
laugh, not informs them. Information is the second line's job. Putting the
sponsor read inside the joke means the ad becomes content and nobody skips it.

### 2.9 What never opens a video

Across every channel in this bank, the following never appear in the first 30
seconds of a successful video: a greeting longer than one sentence, a logo or
intro bumper, a "smash that subscribe button", a channel trailer, or a summary
of what the video will cover. The cold open is the rule, not the exception. A
narrated intro that *explains* the video before showing it is the single most
common leak in faceless long-form, and it is the first thing our judge should
flag.

---

## 3. Retention structure

### 3.1 The shape: open loops and the suspension bridge

The dominant retention model in this bank is the **open loop**: a question
raised early and answered late, with smaller payoffs in between. The shape is
sometimes called a suspension bridge — the viewer crosses from payoff to payoff
on the strength of curiosity, and the video's job is to keep the next payoff
close enough that the viewer never looks down.

- **LEMMiNO's "The Universal S"** is the extreme version: the answer (an 1890
  textbook) lands at ~90% of the 18:52 runtime. It works only because the
  journey is an elimination structure — each theory ruled out is a micro-payoff
  and a renewed loop.
- **Nexpo's "The Internet's Deepest Rabbit Hole"** puts its title subject at
  46:40 — 98% of the way through. The delay is filled with a chain of smaller
  discoveries, roughly one new thread every few minutes. A delayed payoff only
  works if the delay is *full*.
- **MagnatesMedia's Tencent video** uses the opposite shape: the first payoff
  (the scale reveal — Tencent owns pieces of your daily life) lands in the
  first few minutes, then three more payoffs follow roughly every 15–20
  minutes (biography → WeChat mechanism → state tension → loop-closing
  conclusion).
- **JCS** uses show-then-tell repeated three times: the viewer watches raw
  footage, forms a suspicion, and the narrator confirms or corrects it. The
  viewer learns the method in case 1, practises it in case 2, and confirms it
  in case 3. Participation is retention.
- **Zack D. Films' "Infinite IQ"** uses a countdown (Hour 23 → Hour 0) as a
  built-in progress bar, with a twist at ~50% (infinite intelligence has a
  cost) and the origin revealed in the final chapter.

**The rule that follows:** first payoff ideally within the first minute, not at
the end. A video that withholds everything until the end is a video the viewer
leaves at 2 minutes. The only exception is the LEMMiNO shape, and it requires
genuinely interesting research in the middle — filler in the middle is a leak,
not a delay.

### 3.2 Pattern interrupts

Practitioner guides (guide claims, not measured data) put a pattern interrupt
every ~30 seconds in long-form and every 2–3 seconds in Shorts, with a 23%
higher retention for an interrupt in the first 5 seconds. The bank shows what
interrupts actually look like per niche:

- **Visual scale shifts** (Kurzgesagt): the same scene re-framed at cosmic
  scale every 60–90 seconds.
- **Running gags** (OverSimplified): a joke that returns with variations — the
  viewer recognises it and feels clever for recognising it. Recognition is a
  micro-payoff.
- **Tonal shifts** (OverSimplified WW2, ColdFusion Enron): the video gets
  serious at ~60% after being funny or calm. The shift itself is the interrupt,
  and it earns the gravity that follows.
- **New sub-topics / chapters** (MagnatesMedia, fern, LEMMiNO): a new chapter
  every ~8–10 minutes in long-form. The chapter title on screen is a
  progress signal as much as a divider.
- **Long uncut takes** (JCS): in an era of 2-second cuts, a 3-minute uncut
  interrogation clip *is* the interrupt. Stillness can interrupt noise.
- **Calm against strange content** (Nexpo, JCS): the content gets stranger, the
  voice gets steadier. The gap between the two holds attention.

**Energy patterns:** the guides describe a calm-burst oscillation (quiet
exposition, then a burst of energy) and an anchor pattern (returning to the
thesis every 2–3 minutes). The bank supports the anchor pattern clearly —
MagnatesMedia, fern and LEMMiNO all restate the thesis at chapter boundaries —
and supports calm-burst only in the what-if and horror niches, where the burst
is a visual or a scare rather than a volume change.

### 3.3 Chapter and section rhythm

Chapter lists are a retention device in themselves: they tell the viewer how
far through the video they are and what is coming. Verified examples in the
bank: MagnatesMedia Tencent (0:00 Prologue … 1:06:11 Chapter 8); LEMMiNO
Kryptos (00:00 Intro … 45:45 Outro); LEMMiNO Kennedy Assassination (12
chapters, 00:00:00 Intro … 01:27:44 Ending); Nexpo Deepest Rabbit Hole (0:00
"A Desperate Plea" … 46:40); Zack D. Films Infinite IQ (00:00 "Hour 23" …
09:47); Alux "15 FASTEST Ways to Get RICH" (0:00–18:10, 15 items); Daily Dose
"He Pressed The Wrong Button" (0:03–14:04). The pattern is consistent: a
chapter every 3–10 minutes in long-form, and the chapter titles are written as
promises ("The Double Event", "The Sniper's Nest", "Hour 23"), not as labels
("Part 3", "Section B").

### 3.4 Payoff timing by niche

| Niche | First payoff | Payoff rhythm | Source in bank |
|---|---|---|---|
| Business doc (MagnatesMedia, ColdFusion) | First few minutes (scale reveal) | Every 15–20 min, one per chapter | Tencent, Enron dives |
| Mystery (LEMMiNO, Nexpo) | A theory ruled out in the first 5 min | One elimination/discovery every few minutes; big payoff at 90–98% | Universal S, Deepest Rabbit Hole dives |
| True crime (JCS, fern) | First case evidence in the first 3 min | One case per ~15–20 min | JCS dive |
| History comedy (OverSimplified) | First joke in the first 30 s | A joke every 15–20 s | WW2 Pt 1 dive |
| What-if (Zack D.) | Premise confirmed in the first minute | One hour/stage every ~40 s | Infinite IQ dive |
| Listicle (Alux) | Item 1 in the first minute | One item every ~60–70 s | Alux dive |
| Compilation (Daily Dose) | First clip in the first 30 s | A clip every 20–30 s | Daily Dose dive |
| Horror narration (Mr. Nightmare) | First scare setup in the first minute | One story per ~8 min | Mr. Nightmare dive |

---

## 4. Narration style

### 4.1 Human vs TTS — who uses what, and does it matter?

The biggest channels in this bank use **human voices, and the voice is the
brand**:

- **Kurzgesagt** — Steve Taylor. The calm, slightly amused voice is as
  recognisable as the animation.
- **JCS** — an unnamed calm narrator. The calm against tense footage is the
  format.
- **MrBallen** — the storyteller's cadence is the product; the channel is named
  after the man.
- **LEMMiNO** — the narrator's own voice, informal, thinking aloud. The format's
  value is the *person* behind the research; an AI voice would fail here
  because the audience roots for the amateur who out-researched the
  professionals.
- **ColdFusion** — Dagogo Altraide. Measured, no hype.
- **Nexpo** — calm and steady throughout; the calm is the trust signal.
- **Mr. Nightmare** — slow, flat, first-person. The flatness is the scare.

**ElevenLabs is the benchmark for narrated faceless** — it won 4–1 in one blind
realism test by AI Tool Court (Nov 2026); Murf is the pick for
tutorial/explainer. OS built-in TTS ranked last by every listener in the same
test and misread 11/20 numbers. Free-tier ElevenLabs audio requires attribution
and cannot be monetised. One self-reported tracker (SmartRemoteGigs, 20
projects — flag as self-reported, not verified) claims legacy flat TTS fell to
28% retention by 15 seconds vs 60% at 3 minutes for emotional AI voices.
Premium AI narration is identified as AI only 35–50% of the time vs 85–90% for
basic TTS (per aividgenie.com — vendor claim, treat as directional).

**Does it matter?** Yes, and the mechanism is specific. Viewers do not flag AI
voice *per se*; they flag the *combination* of AI voice + stock footage +
copied script. Researched script + AI voice is fine; the Fallout File
discloses ElevenLabs v3 in its description and the video works. The pattern
reviewers flag is: flat prosody, mispronounced names and numbers, generic stock
montage, identical structure across videos. A human voice is a moat in
mystery, true crime and horror — niches where the narrator's personality is the
trust signal. In listicles and what-ifs, a good AI voice is acceptable *if*
the script is specific and the visuals are distinctive.

**Disclosure:** since March 2024, realistic altered/synthetic content —
including synthetically generated voice narration — must be disclosed on
YouTube. Undisclosed AI voice is a policy violation, not just a quality issue.

### 4.2 Sentence length, pacing, tone per niche

- **True crime / mystery:** short sentences, long pauses. JCS and LEMMiNO both
  use pauses that let the evidence land. The narrator never raises their voice.
- **History comedy:** fast, dry, deadpan. OverSimplified's flat delivery is
  what makes the jokes land — the contrast between a flat voice and an absurd
  visual is the comedy.
- **Business doc:** measured, one idea per sentence. ColdFusion and
  MagnatesMedia both use the "one fact, one sentence" rhythm that makes complex
  mechanisms legible.
- **Horror narration:** slow, flat, first-person. Short sentences, long pauses.
  A narrator who sounds frightened is less frightening than one who sounds
  like they are still processing what happened.
- **What-if:** fast, energetic. Zack D. Films' narrator matches the 2–3 second
  visual pace.
- **Listicle:** confident, slightly formal, aspirational. Alux sounds like
  wealth, and the audience buys the sound as much as the content.
- **Science (Kurzgesagt):** long sentences with pauses that let the idea land.
  The pacing is the opposite of Shorts-style cutting, and that contrast is the
  brand.

**The general rule:** the voice's pace must match the visual pace and the
topic's gravity. Fast voice over slow visuals feels anxious; slow voice over
fast visuals feels drugged. The mismatch is itself an AI-tell — TTS narration
often runs at a single speed regardless of what is on screen.

---

## 5. B-roll

### 5.1 How much B-roll, and what kind — working ranges, not measured data

Faceless long-form needs **80–100% visual coverage** — there is no host on
camera, so every second must be filled with *something*. Practitioner guides
put the requirement at **60–120+ clips per 10 minutes** for faceless long-form,
vs 24–48 cutaways (20–40% of runtime, 3–8 second inserts) for talking-head
video. These are guide figures, not measured frame counts, and the bank shows
the real variation is by niche:

| Niche | Dominant visual | B-roll share (estimate) | Shot hold |
|---|---|---|---|
| Kurzgesagt science | 100% custom animation | 0% stock; 100% custom | Continuous animation, no "shots" |
| OverSimplified history | 100% cartoon animation | 0% stock; 100% custom | Continuous animation |
| Zack D. what-if | 100% 3D animation | 0% stock; 100% custom | 2–3 s per visual beat |
| LEMMiNO mystery | Archival images, documents, minimal motion graphics | ~70% stills/documents, ~30% motion graphics | Long holds (5–15 s) on evidence |
| JCS true crime | Real interrogation footage | ~100% primary source; 0% stock | Minutes-long uncut takes |
| fern / ColdFusion / MagnatesMedia | Stock + archival + motion graphics | ~70% graphics/maps, ~30% archival/stock | 3–8 s per clip |
| Alux listicle | Stock B-roll | ~90% stock, ~10% graphics | 2–4 s per clip |
| Daily Dose compilation | Found clips | 100% found footage | 10–30 s per clip |
| Mr. Nightmare horror | Near-black screen, minimal imagery | ~0% B-roll; voice is the video | Static |
| Economics Explained | Charts, maps, motion graphics | ~80% graphics, ~20% stock | 3–6 s per graphic |

**The key distinction the bank supports:** the strongest channels use visuals
that are *evidence* (interrogation footage, documents, the S symbol itself,
a map that proves the argument) or *identity* (custom animation nobody else
has). The weakest use visuals that are *decoration* (generic stock over a
generic script). B-roll placement follows the same rule: a clip goes where it
proves, illustrates, or interrupts — never where it merely fills silence.

### 5.2 B-roll placement and hold length

- **At the hook:** the visual must confirm the title in the first 5 seconds
  (the S symbol on screen for LEMMiNO; the interrogation room for JCS; the
  car on the road for Kurzgesagt's Egg).
- **At every claim:** a number gets a graphic; a place gets a map; a person
  gets a photo or footage. The claim and the visual arrive together.
- **At every chapter boundary:** a visual change marks the section change
  (a new map, a new timeline, a new hour in the countdown).
- **Hold length:** 2–4 seconds for listicles and what-ifs (the pace is the
  product); 3–8 seconds for business docs; 5–15 seconds for evidence
  (LEMMiNO holds on a document page so the viewer can read it); minutes for
  JCS's uncut interrogation takes. A hold that is too short for the viewer to
  read the evidence is a leak; a hold that is too long for a decorative clip
  is a leak in the other direction.

### 5.3 Common B-roll sources and licensing

Licence and monetisation are **two separate tests**: a clip can be legally
usable and still get the video demonetised (or vice versa). Stock music carries
Content ID risk — Storyblocks advises adding the channel ID to clear claims.
Keep a provenance record per clip (provider, asset ID, licence, download date);
that record is the difference between a defensible video and a strike.

- **Pexels / Pixabay:** free, no attribution required. No unmodified re-uploads;
  no implying endorsement. The most-used sources in the bank's listicle and
  business-doc formats.
- **Mixkit:** free, but some clips carry a Restricted licence barring commercial
  use — check per clip, not per site.
- **Coverr:** free, similar terms to Pexels.
- **Storyblocks:** subscription ~$21/mo billed annually, unlimited downloads,
  licence tied to the account. The workhorse for channels that publish daily.
- **Envato Elements, Artlist, Motion Array:** subscription libraries; Artlist
  and Epidemic Sound dominate the music in fern's and LEMMiNO's description
  credits (fern lists Artlist, Epidemic Sound, Audiio and Lens Distortions
  track by track, per video).
- **Pond5:** best for archival, news and niche footage — the source for the
  historical material in documentaries.
- **Shutterstock:** Standard licence caps at 500,000 reproductions — a real
  constraint for a video that goes viral.
- **Public-domain archives:** NASA/ESA imagery, DVIDS/US military footage,
  Wikimedia Commons, National Archives newsreels. Free, but provenance still
  matters — a public-domain clip used without context can still be flagged as
  reused content.
- **Music licensing in practice (from fern's own descriptions):** Epidemic
  Sound, Artlist, Audiio and Lens Distortions, credited track by track. That
  credit list is itself a trust signal — the channel shows its sources.

**The rule for our system:** every generated video needs a clip-level
provenance record, and the judge should check that the visuals are *evidence
or identity*, not decoration. A video whose B-roll could be swapped into any
other video without anyone noticing is a video the July 2025 rules describe.

---

## 6. On-screen captions and subtitles

### 6.1 Two grammars, split by format

**Short-form (and what-if long-form): kinetic word-by-word captions.**
1–3 words per cluster, the active word highlighted in yellow #FFE600, green
#00FF66 or neon cyan, in a heavy bold sans (Montserrat Extra Bold / Futura
Bold) with a black drop shadow or stroke. A KreateFlo analysis of 13.5M
short-form clips claims 78.6% of top performers used kinetic captions vs 1.6%
static subtitles (vendor analysis — directional, not platform data). Zack D.
Films applies this grammar to long-form what-if videos, and Bright Side does
the same. The captions are part of the entertainment, not an accessibility
layer.

**Long-form documentary: full-line subtitle blocks.** 5–8 words per block, at
the bottom of the frame, for comprehension. Kinetic pop-ups annoy over long
durations — the viewer is reading a book, not watching a music video. The
documentary channels in this bank (Kurzgesagt, LEMMiNO, fern, ColdFusion, JCS,
MagnatesMedia) use **no burned-in captions at all**; they rely on YouTube
auto-subtitles, and the narration carries the story. OverSimplified is the
exception: dialogue is rendered as animated text *in-scene* (the cartoon
captions are part of the animation, not an overlay).

### 6.2 Position, timing, highlighting

- **Position:** bottom-centre for subtitle blocks; centre or lower-third for
  kinetic captions. Avoid the platform UI dead zones — bottom 15% and right
  10% of the frame, where YouTube's own controls and end screens sit.
- **When they appear:** kinetic captions appear word-by-word in sync with the
  voice, with the active word highlighted. Subtitle blocks appear as full
  sentences. The rule is that the caption never *leads* the voice by more
  than a beat — a caption that arrives before the word is spoken spoils the
  line; a caption that arrives late feels broken.
- **Keyword highlighting:** the highlighted word is the *information* word
  (a number, a name, a twist), not the loudest word. In Zack D. Films' format,
  the highlighted word is usually the number or the outcome of each hour.
- **70%+ of mobile users scroll on mute** (guide figure), so captions are a
  retention lever, not just an accessibility feature. A Short without captions
  loses the muted majority in the first second. A long-form documentary without
  captions loses less — the audience watches long-form with sound — but the
  transcript still matters for search, chapters and Shorts extraction.

### 6.3 What this means for our caption engine

The engine must support **two distinct styles**, not one: kinetic word-by-word
(Shorts and what-if) and full-line subtitle blocks (long-form). The style must
be chosen by *format*, not by user preference — a kinetic caption on a
59-minute JCS-style video would be unwatchable, and a subtitle block on a
60-second Short would be invisible. The engine also needs a dead-zone rule
(bottom 15%, right 10%) and a highlight rule (highlight the information word,
not the loudest word).

---

## 7. Pacing, cuts and music

### 7.1 Cuts per minute — working ranges, not measured data

No frame-accurate cut counts were measured in this research; the ranges below
are practitioner-guide figures cross-checked against the formats in the bank.

| Format | Visual change rate | Notes |
|---|---|---|
| Shorts / what-if Shorts | Every 2–3 s | Kinetic captions, constant motion |
| What-if long-form (Zack D.) | Every 2–3 s | Same grammar as Shorts, applied to 10 min |
| Listicle (Alux) | Every 2–4 s | Stock clip per item beat |
| Compilation (Daily Dose) | One clip every 10–30 s | The clip *is* the cut |
| Business doc (fern, ColdFusion, MagnatesMedia) | Every 3–8 s | Graphics + archival, paced to the narration |
| Science (Kurzgesagt) | Continuous animation; a scale shift every 60–90 s | No cuts in the conventional sense |
| Mystery (LEMMiNO, Nexpo) | Long holds on evidence (5–15 s); a new thread every few minutes | Slowness is deliberate |
| True crime (JCS) | Minutes-long uncut takes | Stillness is the pattern interrupt |
| Horror narration (Mr. Nightmare) | Near-static | The voice is the pace |

**The lesson:** cut rate must match the footage's own tension and the topic's
gravity. Fast cuts are not universally better — JCS holds a single shot for
minutes and retains 67M viewers, while Zack D. Films cuts every 2 seconds and
retains 29.7M subscribers. The error is applying one pace to every format. Our
MoneyPrinter templates must carry a pace parameter per format, not a global
default.

### 7.2 Sentence length and narration pace

Covered in §4.2. The summary rule: short sentences and long pauses for true
crime, mystery and horror; fast and deadpan for comedy history; measured and
one-idea-per-sentence for business; fast and energetic for what-if. The
narration pace and the cut rate must agree — a mismatch between them is an
AI-tell.

### 7.3 Music

- **Genre by niche:** cinematic ambient beds for documentaries (fern lists
  Epidemic Sound, Artlist, Audiio and Lens Distortions track by track);
  dark ambient for horror (Mr. Nightmare, Nexpo); upbeat aspirational for
  listicles (Alux); driving and tense for what-ifs (Zack D.); near-silence for
  Kurzgesagt's philosophical videos, where the quiet is the point.
- **Loudness:** the score sits *under* the narration in every successful
  format in this bank. The moment the music competes with the voice, the
  viewer reaches for the volume — and then for the back button.
- **When it drops out:** at the hook (Nexpo lets 24 seconds of music run
  *before* the voice, then the voice takes over); at the payoff (Kurzgesagt's
  Egg ends in silence); at the evidence (JCS runs interrogation footage with
  no score at all — the room's own audio is the sound). The dropout is a
  pattern interrupt: silence after music feels louder than music after silence.
- **Licensing:** stock music carries Content ID risk. Epidemic Sound and
  Artlist are subscription libraries whose licences cover YouTube use; the
  channel must still add its channel ID where the library requires it to clear
  claims. Using a popular song without a licence is the fastest way to lose
  monetisation on a video that would otherwise earn.

---

## 8. Thumbnail–title interplay

### 8.1 The split rule

The thumbnail raises a question; the title supplies the subject that makes it
matter. They never duplicate each other. The thumbnail is recognised, not read,
in under a second — so it carries an image, an emotion, or a number, while the
title carries the words.

Verified title patterns in this bank, and what the thumbnail must do for each:

- **The absurd number:** "How Bernard Arnault Bought the World's Most Expensive
  Empire for $1" (Corporate Autopsy,
  https://www.youtube.com/watch?v=h3B4mT0F6N8). The title's "$1" is the hook;
  the thumbnail's job is to show the empire — the contrast between the price
  and the thing is the click.
- **The knowledge-gap question:** "Can I have a quick show of hands, who's
  heard of 10cent?" (MagnatesMedia). The title names the company; the thumbnail
  must show that the company is everywhere (logos the viewer recognises).
- **The warning and the dare:** "Why You Should Never Go to North Sentinel"
  (fern, https://www.youtube.com/watch?v=_JPyhs6-0Gc). The title is a warning;
  the thumbnail must show the forbidden place.
- **The comparison that breaks intuition:** "Why Is Mexico So Poor? (It Was 3x
  Richer Than South Korea)" (Economics Explained). The title's "3x" is the
  dissonant fact; the thumbnail's job is the two countries, side by side.
- **The parenthetical twist:** "What If Everyone Got $10,000 Every Month?
  (It's a Trap)" (Zack D. Films). The "(It's a Trap)" is the gap between the
  wish and the outcome; the thumbnail must show the money *and* the trap.
- **The last-words title:** "This Is It, Baby" (MrBallen,
  https://www.youtube.com/watch?v=XCAXfw9MDxg). The title is a phrase, not a
  description; the thumbnail must supply the context the title withholds.
- **The "nobody talks about" frame:** "The Trump Business Nobody Talks About"
  (fern, https://www.youtube.com/watch?v=X9BblS3qGaU). The title promises new
  information on the most covered person alive; the thumbnail must show which
  business, or the promise feels empty.

### 8.2 Thumbnail formulas that recur

- **Shock number** (a price, a count, a percentage) — the number is the largest
  element after the face or the object.
- **Before/after split** — two images, one dividing line, the change is the
  story.
- **Curiosity gap** (partial or obscured visual) — the thumbnail shows *almost*
  the thing, and the title names it. The gap between the two is the click.
- **Contrast shock** — the smallest thing next to the biggest thing, or the
  poorest next to the richest.
- **Numbered-list tease** — the number from the title, rendered large, with one
  item visible and the rest hidden.
- **Data visualisation** — a chart that already tells a story (a line going up,
  a line collapsing). Economics Explained and PolyMatter use this.

### 8.3 Craft rules (guide claims, not platform data)

- **Text:** 3–5 words maximum on the thumbnail, readable at 120px wide. The
  thumbnail text must not repeat the title — it must add a word the title does
  not have.
- **CTR:** average 2–10% overall; faceless typically 4–8%, top faceless 8–15%
  (per an eliro.pro guide — treat as a guide claim, not platform data). The
  thumbnail and title together are the CTR; neither works alone.
- **Composition:** rule of thirds, Z-pattern reading (top-left to bottom-right
  in Western audiences), high contrast, one focal point. Test at real display
  sizes: mobile 168×94px is the suggested check, desktop 246×138px on home,
  360×202px in search.
- **The test that matters:** shrink the thumbnail to 120px wide. If the idea
  is still legible, it works. If it becomes a blur of text, it fails — and no
  amount of title optimisation will save it.

---

## 9. Length sweet spots and posting cadence per niche

### 9.1 Length

| Niche | Sweet spot | Evidence in bank |
|---|---|---|
| History (animated explainer) | 16–30 min | OverSimplified ~14 min per part; Kings and Generals compilations ~2h |
| History (documentary) | 1–7 h (extreme long-form) | Fall of Civilizations 1–7h episodes |
| True crime | 20–45 min | JCS 59:06 is the long end; MrBallen stories shorter; fern ~20–40 min |
| Business documentary | 12–20 min | MagnatesMedia ~75 min is the long end; ColdFusion typically 12–20 min |
| Science | 7–15 min | Kurzgesagt long-form 12–22 min; AsapSCIENCE shorter |
| Finance / economics explainer | 8–15 min | Economics Explained ~10 min; Alux ~18 min for a 15-item list |
| Mystery / rabbit hole | 18–50 min | LEMMiNO 18:52 (Universal S) to ~90 min (Kennedy); Nexpo ~47 min |
| Horror narration | 10–25 min | Three stories at ~8 min each |
| What-if | 8–12 min long-form; ~1 min Shorts | Zack D. Films ~10 min; Shorts ~1:11–1:23 for Kurzgesagt |
| Compilation | 10–15 min | Daily Dose ~14 min; year-in-review longer |
| Sleep / ambient | 1–3 h | Weird History for Sleep 3h |

**The rule behind the numbers:** length follows the *amount of real content*,
not a target. LEMMiNO's 90-minute Kennedy video works because there are 90
minutes of evidence; a 90-minute video with 20 minutes of evidence is a leak.
The sweet spot is the length at which the last payoff lands — and the video
ends there, not 10 minutes later.

### 9.2 Posting cadence of the big channels

| Channel | Cadence | Notes |
|---|---|---|
| The Infographics Show | ~Daily (median 1-day gap) | 6,400 videos; volume is the model |
| Alux.com | Roughly daily for 9+ years | 3,000+ videos; the daily listicle |
| Kings and Generals | ~7 videos/week | Volume plus compilation length |
| Daily Dose Of Internet | 2–3x/week | Curation, not production — the finding is the work |
| Kurzgesagt | Median 3 days between uploads; 12 long-form + 36 Shorts in the Apr–Nov 2026 vidIQ sample | Long-form 12–22 min, Shorts ~1:11 |
| fern | Almost weekly | "Armchair documentaries, almost weekly" — the cadence matches the research cost |
| OverSimplified | 1–2/year | 12-month production cycle; 33 videos total |
| LEMMiNO | ~1/year recently | Depth is the growth variable, not frequency |
| JCS | Irregular; 25 videos total | Scarcity plus depth; 67M views on one video |
| James Jani | Dormant (~731 days since last upload at time of analysis) | Even a strong channel can stall |

**The rule behind the numbers:** cadence must match the production cost of the
format. A daily listicle works because a listicle is cheap to research; a
yearly documentary works because a documentary is expensive to research. The
error is forcing a documentary format onto a daily cadence (the research
thins out, the videos become interchangeable, and the July 2025 rules catch
them) or forcing a listicle format onto a yearly cadence (the audience forgets
the channel exists). Our orchestrator must set cadence *per format*, not per
influencer.

---

## 10. What NOT to do

### 10.1 Patterns that used to work and now flop

- **The same template with only the topic noun swapped.** Ten videos with
  identical structure, identical B-roll and identical narration, differing only
  in the subject. This is the exact pattern the July 2025 policy update names
  as "inauthentic content" (see §10.3).
- **Stock footage + robot voice with no original opinion or research.** The
  combination is the flag, not either element alone. Researched script + AI
  voice is fine; generic script + AI voice + generic stock is not.
- **Reuploads with a new title and thumbnail.** The same video, re-posted with
  different packaging. The platform detects it, and the audience recognises it.
- **Titles and thumbnails that promise what the video does not deliver.**
  The click is won and the retention is lost — and retention is the metric that
  decides whether the video is recommended again.
- **Generic listicles, motivation quotes and make-money-online videos with no
  specific claims.** Specifically targeted by the July 2025 update. A listicle
  whose items could be swapped between videos without anyone noticing is the
  definition of the problem.
- **Undisclosed realistic AI voice or video.** A disclosure violation since
  March 2024, and a trust violation with the audience whether or not the
  platform catches it.

### 10.2 AI-tell signs viewers flag

- **Flat prosody** — a voice that runs at one speed and one pitch regardless of
  what is on screen. The mismatch between narration pace and visual pace is
  the most reliable tell.
- **Mispronounced names and numbers** — TTS misreads 11/20 numbers in the
  blind test cited in §4.1. A narrator who mispronounces the subject's name
  has not done the research.
- **Generic stock montage** — B-roll that could belong to any video on any
  topic. If the visuals are interchangeable, the video is interchangeable.
- **Identical structure across videos** — the same hook, the same chapter
  titles, the same ending, only the noun changed. Viewers notice the template
  before they notice the topic.
- **"AI slop" copying of a real channel's style** — fern itself published "The
  Death of Educational Content on YouTube" (2 Sep 2026) about AI channels
  copying its work. The copy is the tell: the format is recognisable, the
  research is absent, and the audience can feel the difference.

### 10.3 The July 2025 policy change — what it actually says

On **15 July 2025**, YouTube renamed "repetitious content" to **"inauthentic
content"** in its monetisation rules. Mass-produced or repetitive content is
ineligible for monetisation. The examples given include narrated stories with
only superficial differences between them, and slideshows with the same
narration. **AI use is not banned** — channels using AI remain eligible if the
content is original. The separate disclosure rule (March 2024) requires
realistic altered or synthetic content, including synthetically generated voice
narration, to be disclosed.

One secondary source (craftomorrow.com) claims YouTube terminated 16 such
channels with a combined 35M subscribers in January 2026. **Treat as
unverified** — no primary source was found in this research, and it is not
stated as fact here. Do not cite it in planning.

**The practical reading for our system:** the policy does not punish AI; it
punishes *interchangeability*. A video is safe when its script names specific
people, numbers, dates and sources; when its visuals are evidence or identity
rather than decoration; and when its structure fits its subject rather than a
template. A video is at risk when swapping the topic noun would leave the
video unchanged. Our judge should be built around that test.

---

## 11. Mapping to our system

Our system has `backend/captions/` (faster-whisper transcription + FFmpeg
caption burn-in), `backend/video_pipeline/` (long-to-short), `vendor/
MoneyPrinterTurbo` and `vendor/autoclip` (video engines), and a LangGraph
orchestrator. The patterns in this doc map to those pieces as follows. These
are mapping notes only — no code is proposed or changed here.

### 11.1 Caption engine (`backend/captions/`)

- **Two styles, chosen by format.** Kinetic word-by-word (1–3 words per
  cluster, active word highlighted yellow #FFE600 / green #00FF66 / neon cyan,
  Montserrat Extra Bold or Futura Bold, black drop shadow) for Shorts and
  what-if long-form. Full-line subtitle blocks (5–8 words, bottom of frame)
  for long-form documentary. The engine must not apply one style globally.
- **Dead-zone rule.** No captions in the bottom 15% or right 10% of the frame
  (YouTube UI overlap). This is a hard constraint on the burn-in layout.
- **Highlight rule.** Highlight the *information* word (a number, a name, a
  twist), not the loudest word. The caption model needs a keyword signal from
  the script — the words the script itself emphasises — not just volume.
- **Transcript as an asset.** The documentary channels in this bank use no
  burned-in captions at all; their transcript is what feeds search, chapters
  and Shorts extraction. faster-whisper output should be stored with
  timestamps and treated as a first-class artefact, not a by-product.
- **Timing rule.** A caption must not lead the voice by more than a beat. The
  burn-in must be frame-aligned to the whisper word timings, not to sentence
  boundaries.

### 11.2 MoneyPrinterTurbo / autoclip (`vendor/`)

- **Pace is a per-format parameter, not a global default.** What-if: a visual
  change every 2–3 s. Business doc: every 3–8 s. Mystery: long holds (5–15 s)
  on evidence. True crime (JCS-style): minutes-long uncut takes. A template
  that cuts every 3 seconds regardless of format will fail the documentary
  formats and succeed only at Shorts.
- **B-roll must be evidence or identity, not decoration.** The engine's clip
  selection should prefer clips that *prove* a claim (a map for a place, a
  document for a date, footage for an event) over clips that merely match a
  keyword. A clip-level provenance record (provider, asset ID, licence,
  download date) is required for every clip — see §5.3.
- **Chapter markers are a first-class output.** The bank's retention structure
  runs on chapters (a chapter every 3–10 minutes, titled as a promise). The
  video pipeline should emit chapter metadata alongside the video, not as an
  afterthought.
- **The what-if caution.** The what-if format's moat is distinctive 3D
  animation. If the pipeline cannot produce or source that look, what-if is a
  weak category for us — the script alone is not enough, and stock footage
  over a what-if script reads as AI slop.
- **The compilation caution.** Compilation is a curation task, not a
  generation task. An automated compilation of unattributed clips is a
  reupload, and reuploads are what the July 2025 rules target. Compilation
  needs a human (or a very good judge) in the loop and a provenance record per
  clip.

### 11.3 Templates

- **One template per retention shape, not one template per niche.** The shapes
  in this doc are: knowledge-gap question (business), second-person story
  (Kurzgesagt-style philosophy), elimination structure (mystery), show-then-tell
  x3 (true crime), reverse chronology + countdown (what-if), numbered list with
  escalation (listicle), clip chain with delayed title payoff (compilation),
  first-person confession x3 (horror). A template that encodes the *shape*
  (where the payoff lands, where the twist goes, where the chapters fall) is
  reusable; a template that encodes a single video's script is the
  interchangeability the policy punishes.
- **Hook templates must be specific.** The first line of a template should be
  a slot for a verifiable, specific sentence ("You were on your way home when
  you died", "Can I have a quick show of hands…"), not a generic opener
  ("In this video we will explore…"). A template whose first line is generic
  will produce generic videos.
- **Thumbnail-title split.** Templates should carry a thumbnail brief as well
  as a script brief: the thumbnail raises the question, the title supplies the
  subject. A template that writes the same words into both is a template that
  wastes the click.

### 11.4 Judge (self-judge gate)

The judge is the single highest-leverage place to apply this research. Checks
derived from the bank, in priority order:

1. **First-30-seconds check.** Is there a specific hook in the first 30
   seconds — a question the viewer will answer wrong, a second-person
   sentence, a scale fact, a joke, a confession? A video that opens with a
   greeting, a logo, or a summary of what the video will cover fails.
2. **Specificity check.** Does the script name specific people, numbers, dates
   and sources? A script whose topic noun could be swapped without changing
   anything else fails — that is the July 2025 definition of inauthentic.
3. **Payoff-timing check.** Is there a payoff in the first minute? Is there a
   payoff (or a chapter, a twist, a new case) at least every 10–15 minutes in
   long-form? A script that withholds everything until the end fails, unless
   the middle is genuinely interesting research (the LEMMiNO exception — and
   the judge should demand evidence for the exception).
4. **Reversal / usable-idea check.** Does the video contain a thesis reversal
   or a usable closing idea (Kurzgesagt's shape)? A script that ends on its
   bleakest note, or on a recap, scores lower than one that ends on something
   the viewer can use or quote.
5. **Mechanism check (business/finance).** Does the script explain *how*
   something worked, not just that it happened? A collapse without a mechanism
   fails.
6. **Evidence check (mystery/true crime).** Does the script cite real footage,
   real documents, real names and real dates? A script that invents dialogue
   or dramatises without labelling it fails.
7. **Voice-format match.** Does the narration pace match the visual pace and
   the topic's gravity? A flat TTS voice over a horror story fails; a hyped
   voice over a JCS-style interrogation fails.
8. **B-roll provenance and relevance.** Is every clip sourced and licensed?
   Is every clip evidence or identity, rather than decoration? A video whose
   B-roll could be swapped into any other video fails.
9. **Disclosure check.** Is synthetic voice or video disclosed where the March
   2024 rule requires it? Undisclosed synthetic narration fails.
10. **Template-interchangeability check.** Take the script, swap the topic
    noun for a different topic in the same niche, and ask whether the video
    would still make sense. If yes, it fails — the script is a template with a
    noun in it, not a video about a subject.

### 11.5 Orchestrator (LangGraph)

- **Cadence is per-format, not per-influencer.** Daily for listicles, 2–3x/week
  for compilations, weekly for business docs, monthly-to-yearly for
  documentaries and mystery. The orchestrator must not force a documentary
  format onto a daily cadence — the research thins out and the videos become
  interchangeable.
- **Research time is a scheduled resource, not a gap between tasks.** LEMMiNO
  publishes once a year because the research takes a year. The orchestrator
  should protect research time for mystery and documentary formats, and should
  treat a thinly researched script as a scheduling failure, not a content
  failure.
- **The hook is a gate, not a step.** The orchestrator should not proceed to
  production until the hook passes the judge's first-30-seconds check. A video
  with a weak hook wastes the entire production budget — the viewer leaves in
  10 seconds and the rest of the video is never seen.
- **Long-form first, Shorts second.** The bank's strongest channels build
  long-form first and cut Shorts from it (Kurzgesagt's Shorts are cut from the
  long-form grammar). The video pipeline's long-to-short flow matches this:
  the long video is the asset, the Short is the derivative. The orchestrator
  should not commission a Short without a long-form source (or a deliberate,
  standalone Short premise, as in Zack D. Films' Shorts).
- **The "what NOT to do" list is a blocklist for the orchestrator.** Any
  generated plan that matches §10 (same template with a swapped noun, stock +
  robot voice with no research, reupload with a new title, undisclosed AI
  voice) should be blocked before production, not caught by the judge after it.

---

## 12. Honest limits

- **No video was watched directly.** Every deep dive is transcript-, chapter-
  or summary-based, and says so. Timestamp ranges marked ≈ are reconstructions,
  not measurements. Exact cuts-per-minute and B-roll percentages are
  practitioner-guide estimates.
- **Some creator attributions rest on search context.** Where a video's creator
  could not be confirmed from a channel page or a description, the entry was
  dropped rather than included with a guess. A small number of entries rest on
  the search result's own attribution (notably the Economics Explained set);
  these are flagged in the research notes, not in the bank file.
- **The Mr. Nightmare transcript dive (11) has no verified video ID.** It is a
  format study from a published transcript, not a citable video entry, and the
  bank contains only the five verified Mr. Nightmare IDs.
- **View and subscriber counts are from public sources on 2026-11-29** and will
  have moved. The July 2025 policy summary is from YouTube's published rules
  and public reporting; the claim about 16 channels terminated in January 2026
  is unverified and is not stated as fact.
- **The RPM figures** come from a vidrush.ai analysis of 7,038 faceless
  long-form channels (figures as of Nov 2026). They are the best public
  benchmark found; they are not YouTube's own data.
- **The KreateFlo caption figure** (78.6% of top performers used kinetic
  captions vs 1.6% static subtitles, from 13.5M short-form clips) is a vendor
  analysis. Treat as directional.
- **The retention figures** (~55% lost in the first 60 seconds, ~20% in the
  first 10 seconds, 70%+ retention at 30 seconds as a target) come from a
  retention-scripting guide, not from platform data.
- **Geography note:** the research was done from public web sources on
  2026-11-29. Channel pages, video pages and statistics pages that required
  login or were blocked were not accessed, and the limit is recorded here
  rather than worked around.

## Sources (public, accessed 2026-11-29)

- YouTube watch/embed URLs as listed in `data/viral-bank/youtube-entries.json`
  (130 entries, 29 creators).
- Published transcripts: youtube2text.diguardia.org (MagnatesMedia Tencent;
  OverSimplified WW2 Pt 1; Nexpo Deepest Rabbit Hole), youtubetotranscript.com
  (LEMMiNO Universal S; Alux), summ.site (Mr. Nightmare), lingodew.com
  (Veritasium shade balls).
- Channel statistics and video lists: vidIQ channel/video pages (Kurzgesagt,
  and the vidIQ video page that yielded the "AI Just Crossed the Terrifying
  Line" ID), Social Blade and similar public stat pages as returned by search.
- Channel archives: archive.ventilaar.net (LEMMiNO and fern full video lists
  with IDs and dates).
- Practitioner guides and analyses: retention-scripting guides (first-30s
  drop-off, pattern interrupts, open loops), KreateFlo short-form caption
  analysis, vidrush.ai RPM analysis of 7,038 faceless channels, eliro.pro
  thumbnail/CTR guide, AI Tool Court TTS blind test (Nov 2026), aividgenie.com
  AI-voice detection figures.
- Licensing sources: Pexels, Pixabay, Mixkit, Coverr, Storyblocks, Envato
  Elements, Artlist, Motion Array, Pond5 and Shutterstock licence pages as
  returned by search; fern's per-video music credits (Artlist, Epidemic Sound,
  Audiio, Lens Distortions).
- Policy sources: YouTube's July 15 2025 "inauthentic content" update and
  March 2024 synthetic-content disclosure rule, as reported in public sources.
- Deep dives: `data/viral-bank/deep-dives/youtube-01` through `youtube-12`.
