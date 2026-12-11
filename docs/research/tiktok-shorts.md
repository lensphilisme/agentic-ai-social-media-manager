# TikTok / Reels / Shorts — how short-form vertical video goes viral

**Research date:** 2026-11-29 · **Scope:** TikTok, Instagram Reels, YouTube Shorts ·
**Method:** public sources only — leaderboards, published frame-by-frame studies,
platform and analyst write-ups, and the platforms' own search results. No login
walls, no private accounts, no playback in a player: where a claim rests on a
published breakdown rather than a frame-accurate viewing, the deep-dive files say
so. Evidence base: 151 catalogued videos in
`data/viral-bank/shorts-entries.json` (26 TikTok, 60 YouTube Shorts, 65 Instagram
Reels), 10 deep dives in `data/viral-bank/deep-dives/`.

**Headline numbers (all sourced, all dated):**

- YouTube Shorts: 200B+ views/day in 2025; the most-viewed Short,
  Colin Amazing's "BEST Duo Trick Shots" (https://www.youtube.com/shorts/aU2KRF87RPc),
  holds ~5.2B views and a Guinness record. 76 of the top 100 Shorts are
  made-for-kids; median top-50 Short is 22s, 70% under 30s (Virlo, Nov 2026).
- TikTok: most-viewed video ever is Zach King's Harry Potter broom illusion,
  ~2.4B views (https://www.tiktok.com/@zachking/video/6768504823336815877);
  most-liked is Bella Poarch's "M to the B", ~65M likes
  (https://www.tiktok.com/@bellapoarch/video/6862153058223197445).
  Across the top 50 most-viewed TikToks: 68% run ≤20s, 60% ride trending audio,
  39% open with a pattern interrupt (TransClipper, Nov 2026).
- Median like-to-view ratio across the top 50 most-liked TikToks is 9.4% —
  roughly 1 in 10 viewers double-taps, nearly double the ~5.5% platform average.

---

## 1. First 1–3 second hooks

### The data

- TikTok's own research: 65% of viewers who pass the 3-second mark watch at
  least 10 more seconds; the algorithm tests a video on its first 300–500
  impressions, and a failed hook never reaches a wider audience
  (DigitalZoomStudio, citing TikTok internal data).
- TikTok: over 63% of the highest click-through videos show the key message or
  product in the first 3 seconds; 90% of ad recall and 80% of awareness impact
  come in the first 6 seconds (Toluna for TikTok, 2023; TikTok help centre, Jun 2025).
- Videlyze's study of 5,778 TikToks (Nov 2025–Nov 2026): median views by hook
  score — 9/10 hooks: **14,206** median views; 2/10 hooks: **502**. The sharpest
  jump is 8/10 → 9/10 (4,290 → 14,206). Hooks under 2 seconds had a 23% higher
  completion rate than hooks stretching to 4–5 seconds (Later.com analysis of
  10,000 viral TikToks, cited by DigitalZoomStudio). The sweet spot is the hook
  out in the first **1.5 seconds** while the visual reinforces it simultaneously.
- Videlyze's diagnostics add a crucial correction: in the first 3 seconds, the
  most frequent problems are about the *image*, not the words — "static hook
  visuals", "visual flatline", "frozen visual hook", "lack of visual stimulus".
  A hook is three things at once: what people see, what they hear, what they read.

### The seven hook patterns that recur (with verified examples)

| Pattern | How it works | Verified example |
|---|---|---|
| **Pattern interrupt** (39% of top 50) | Frame 1 is impossible, incongruent or in motion | Zach King opens *mid-flight on a broom* — no setup, the illusion is the first frame |
| **Curiosity gap** (33%) | Tease an outcome, withhold the payoff | Amaury Guichon pours a 50-lb cylinder of chocolate — you don't know it's an 8-foot giraffe until second 30 (https://www.tiktok.com/@amauryguichon/video/7089412094812094822) |
| **Shock / contrast** (16%) | Expectation vs reality in one shot | Khaby Lame watches a knife-based banana "hack", then peels it by hand (https://www.tiktok.com/@khaby.lame/video/6950701904569584901); Zach King steps on a "puddle" that peels off like cake |
| **Direct address** (6–14%) | Speak to the viewer as "you" | Gordon Ramsay: *"Wait, what are you doing to that A5 Wagyu?!"* (https://www.tiktok.com/@gordonramsayofficial/video/7128102948120948102); The Rock: *"Kevin has no idea I'm standing right behind his trailer door with a megaphone."* |
| **Bold claim** (4%) | A stake too big to ignore | MrBeast (TikTok): *"I just put a real Lamborghini inside this giant industrial shredder"* (leaderboard quote; URL not verified — see Limits) |
| **Result first** | Show the ending, then rewind | Videlyze before/after: close-up of brioche torn apart + text "No stand mixer, and it pulls apart like this" beats "Today we're making homemade brioche" |
| **Zero-intro / cold open** | Start mid-action, mid-song, mid-dance | Charli D'Amelio's "Renegade" launches into the hand-clap combo on frame one; Bella Poarch's "M to the B" starts on the lyric |

### Visual hooks vs spoken hooks

- **Visual hooks dominate the all-time lists.** The top TikToks are nearly all
  visual-first: an illusion (Zach King), a transition (James Charles, Will
  Smith's "Wipe It Down"), a face on a beat (Bella Poarch), a skill (Khaby's
  shrug, Charli's dance). The spoken line, where it exists, is a caption or a
  one-liner, not an explanation.
- **Spoken hooks dominate talking-head / advice content.** Hormozi-style clips
  open with a provocative statement or question ("Here's how one video becomes
  30 posts" beats "Hey guys, welcome back"). The rule is the same — payoff
  before context — but the channel is voice + caption, not image.
- **The strongest hooks stack both.** James Charles' Christmas transition:
  pitch-black frame with glowing neon makeup lines (visual) + a beat building
  to a drop (audio) — the viewer gets a visual question *and* an audio promise
  at the same time.

### Pattern interrupts in second 0–1

What actually interrupts in the first second, from the evidence:

1. **Motion in frame 1.** Doggface is already rolling down a highway; Bella
   Poarch is already mid-lyric; the Colin Amazing Short opens mid-trick. The
   opposite — a static talking head that starts with "Hey guys" — is the
   single most common hook failure in the Videlyze diagnostics.
2. **Impossibility.** A flying man, a puddle that is cake, a kitten climbing a
   vertical glass wall. The brain stops to resolve the impossible.
3. **Darkness / emptiness.** James Charles opens on near-black with floating
   neon lines — the eye stops because it cannot parse the frame.
4. **A face, close, looking at you.** Bella Poarch, Khaby Lame. Eye contact at
   full-frame is a pattern interrupt in a feed of wide shots.
5. **A number or a stake, on screen, immediately.** "$1,000 saved in six
   months, without a raise. Two settings." / "3 things I wish I knew…".
   Hootsuite's 2025 Social Trends Report: hooks with a specific number had 37%
   higher completion rates than generic openings.

---

## 2. Caption templates and shapes

### The measured Hormozi spec (frame-by-frame study, not lore)

PandaStudio (Jul 2026) measured three Hormozi Shorts frame by frame — a
listicle, a call-in clip, a live Q&A — logging every cut, sampling caption
colours, counting words per group:

| Property | Measured value |
|---|---|
| Words per screen | 1–4, median 3; whole group swaps at once, **no karaoke** |
| Swap cadence | New group every ~0.8–1.0s |
| Case / colour | Mixed case (not all-caps), white #FFFFFF bold geometric sans, heavy drop shadow, no background box, no emoji |
| Emphasis | Extra-bold weight on the operative word only; occasional size bump on a single-word screen. **Never** colour changes or karaoke per-word timing |
| Position | Vertical centre to chest height, ~48–66% down the frame, floating over the speaker's chest |
| Speaker coding | Other voices in italic; in the Q&A the asker's captions are vivid yellow (#FFEB00) italic, host stays upright white |
| Idea density | 12 complete aphorisms in 52.8s — a finished payoff every 4.2s |
| B-roll / memes / screenshots | Zero. ~100% face time. Speech starts at 0.0s, caption on screen from frame one |

Two cautions. First, the popular "Hormozi style" sold by caption tools
(all-caps, yellow word-by-word highlight, Montserrat Black, lower third) is the
*imitation*, not the source — the measured source is more restrained. Second,
Submagic traces Hormozi's own font from TheBoldFont (older) to Anton (newer).
Treat any single "Hormozi preset" as a family of looks, not a spec.

### The five caption styles and when each fits

Synthesised from CapCut's own guide, Monty/Fast (2026), Vidpal (2026),
ScribeStamp (2026) and the PandaStudio measurement:

| Style | On screen | Fits | Fails when |
|---|---|---|---|
| **Hormozi-style** | 1–3 words, uppercase heavy sans, white + one accent word (yellow #FFE600 / green), thick black stroke, pop-in | Talking head, opinions, list videos | Slow or emotional delivery — constant motion feels jumpy |
| **Karaoke highlight** | Full line stays, spoken word changes colour (karaoke fill) | Explainers, language content, talking heads | Lines run long and the highlight races across a block of text |
| **Word pop** | 1–3 words appear with a quick scale-in / bounce per word | Hooks, hype clips, gaming | Slow delivery; also reads as "AI" if the timing is off by even 100ms |
| **MrBeast-style** | Chunky comic display font (Komika Axis is the common pick), brighter colours, bouncier motion | Loud, playful, kid-adjacent content | Anything premium, calm or serious — it shouts |
| **Static line / minimal** | Full phrase, sentence case, small, no motion, subtle shadow | Dense tutorials, calm/premium brands, cinematic | Fast speaker — lines change quicker than people can read |

### What the data says about caption choices

- **Chunking: 1–3 words at a time is the gold standard.** OpusClip processed
  13.5M clips in Jan–Mar 2026: **78.6% used animated captions**, static captions
  ~1.6%. The chunk exists so reading pace matches speaking pace — a 5-word line
  is read at a glance; a sentence is not.
- **Which words get highlighted, and why.** The accent word is the word that
  carries the phrase's meaning — the number, the negation, the payoff ("never",
  "$10,000", "free", "mistake"). Highlighting every word or a random word is
  the tell of an auto-preset with no semantic pass. One accent word per phrase,
  maximum.
- **Fonts.** Heavy geometric or condensed sans at weight 800–900: Montserrat
  Black/Extra Bold, Anton, Futura Bold, The Bold Font. Heavy strokes survive a
  busy background; thin fonts die on it.
- **Colour and stroke.** White fill + black stroke (8–14px) or heavy drop
  shadow (Submagic's CapCut recipe: shadow 100% opacity, 70% blur, 14%
  distance). Accent: yellow #FFE600 / #FFEB00, emerald #00FF66, or neon cyan.
  One accent colour per video, never a rainbow.
- **Position.** Lower-middle, centred between **35% and 65% of screen height**
  — above the band each app covers with the description, buttons and sound icon
  (bottom ~25% is dead space). The measured Hormozi position (48–66%) and the
  CapCut safe-zone guidance agree. Never more than 2 lines.
- **Animation.** Pop/scale-in that finishes *before* the next word lands;
  bounce on the active word (the "Hormozi bounce" preset in editing tools);
  karaoke fill where the word fills with colour exactly as spoken. The animation
  is a short scale/position shift per word — minimal per word, cumulative over
  60 seconds it becomes a continuous visual pulse.
- **Line length.** CapCut's auto-caption pipeline targets ≤42 characters per
  line — the same ~42-char window our own caption engine already uses. Lines
  are broken for readability, not at sentence boundaries.

### The caption decision most teams get wrong

Not every clip wants captions. Wordless clips (Zach King, Colin Amazing,
Spider-Man vs T-Rex, Daniel LaBelle, Khaby Lame) need **no captions at all** —
forcing word-by-word text onto a silent shrug or a trick shot adds noise where
the eye should be on the action. Lip-sync clips need no captions either (the
song is the text). The caption engine needs an explicit **"no captions"**
output, not a default-on. Conversely, a talking-head clip *without* captions
loses the muted majority: captions are the second input channel that makes
muted viewing feel synchronised rather than laggy.

---

## 3. Jump cuts, zooms, speed ramps

### Cuts per 15 seconds, by format (measured / documented)

| Format | Cuts per 15s | What the cuts do |
|---|---|---|
| Talking-head advice (Hormozi) | ~5–10 (every 1–3s, on idea boundaries) | Remove dead air/fillers; land on emphasis words; alternate medium ↔ tight close-up |
| Hormozi listicle (measured) | ~12 payoffs in 53s; cuts on idea boundaries, not a timer | Semantic cuts + slow zoom drift between cuts so the frame is never fully static |
| Trick-shot / satisfying (Colin Amazing) | ~5 (one per trick, ~1 per 3s) | Cut *on the landing*; setup invisible, payoff visible |
| Illusion (Zach King) | ~0 | The content of the frame changes instead of the edit |
| Lip-sync (Bella Poarch) | 0 cuts; zoom pulses on snares | Scale pulses substitute for cuts |
| Silent reaction (Khaby) | 1 meaningful cut (the stitch boundary) | Their complexity → his simplicity; the cut is the joke |
| Physical comedy (Daniel LaBelle) | ~5–6 (one per gag/room) | Location/object change per cut; the body supplies motion |
| Transition (James Charles) | 1 (the reveal) | Everything before is tension, everything after is payoff |

### What cuts signal

- **A cut on an idea boundary** signals "new point" — the viewer parses it as
  structure, not noise. A cut on a timer (every 2s regardless of content) reads
  as anxiety and is a known AI-tell.
- **A punch-in (10–20% scale jump)** signals emphasis. Hormozi-style edits use
  100% → 115% punch zooms at key transitions to mimic camera movement. The
  rule: punch in on the emphasis word, punch out (or cut) when the idea ends.
- **A jump cut that removes a breath** signals density ("this person talks at
  1.25× even at normal speed"). Removing *all* pauses without keeping any
  breathing room signals automation — real speakers pause, and the measured
  Hormozi style keeps a slow zoom drift during longer listening shots.
- **Speed ramps** are rare in the top of the bank and mostly invisible when they
  work: MrBeast's pizza video compresses a ~30-minute wait into seconds via a
  timer graphic, not a visible ramp. Visible ramps (slow-mo on the landing,
  speed-up on the boring part) belong to sports/trick content; in talking-head
  content they read as a gimmick.

### The underlying principle

Every cut, zoom or ramp must answer "what changed?" — a new idea, a new payoff,
a new room, a landing. Edits that change nothing (a zoom because 2 seconds
passed) are the signature of template editing. The measured Hormozi style is
instructive: between cuts the frame is *never fully static* (slow zoom drift),
so the editor does not need a cut to create motion — and the cuts that do exist
land on meaning.

---

## 4. Sound and trend use

### Trending sounds vs original audio

- **60% of the top 50 most-viewed TikToks ride a recognisable beat drop or
  sound meme** rather than spoken dialogue alone (TransClipper). The sound is
  doing targeting: anyone who knows "M to the B", "Dreams", "Say It Right" or
  "SugarCrash!" stops on recognition.
- **Original audio wins when the visual is the trend.** Zach King's broom video
  uses original music ("Zach Kings Magic Broomstick"); Colin Amazing's Shorts
  use music/effects only; MrBeast's pizza video uses no trending sound at all —
  the premise is the discovery mechanism. The rule: borrow a sound when the
  sound *is* the format (dance, lip-sync, trend template); use original audio
  when the visual is the format (illusion, trick, stunt).
- **A sound can revive, not just ride.** Doggface's "Dreams" (1977) returned to
  the charts after his video; Ocean Spray sales spiked. The video revived the
  sound — the strongest possible evidence that sound fit is downstream, not
  just views.
- **Trending sounds are a discovery tax with an expiry date.** A sound that is
  hot this week is noise next week, and using a sound 2 weeks late is worse
  than using no sound: viewers read it as "this creator is late". The bank
  entries that aged best (Zach King, Khaby, Colin Amazing) are the ones that do
  not depend on a dated sound.

### Silence as a tool

- **Khaby Lame is the case study.** His half of a stitch is silent; the borrowed
  hack clip is noisy. The drop to silence is itself a pattern interrupt — in a
  feed where everything is loud, quiet is the loudest thing. Silence also makes
  the format borderless: no language, no captions, no translation.
- **Daniel LaBelle's physical comedy** uses effects + music, no dialogue. The
  final hallway shot (toy train rolling past) works because the audio drops to
  near-quiet after 35 seconds of chaos — stillness as a punchline.
- **Silence must be deliberate.** A video that is silent because the creator
  forgot audio reads as broken. A video that is silent *after* a loud borrowed
  clip, or silent while the visual is loud, reads as a choice. The judge should
  score the contrast, not the volume.

### When sound drives the format

- **Dance / lip-sync:** the song is the format. The choreography is timed to
  the track; the track is the hook, the metronome and the loop point.
- **Transitions:** the beat drop is the reveal trigger (James Charles). The
  sound tells the viewer *when* the payoff is coming, so they wait.
- **Beat-sync edits:** Bella Poarch's face-zoom pulses land on snare hits. The
  edit is inaudible without the sound — which is why these videos underperform
  muted, and why they overperform with sound on.
- **Satisfying / ASMR:** the sound *is* the content (knife scrape, water pour).
  The top-50 TikTok #20 is a "rapid-cut ASMR knife scrape across crispy bacon
  wrapped around a block of cheddar in under 1.5 seconds" — the sound is the
  first 1.5 seconds.

---

## 5. Loop design

Short-form feeds autoplay and loop. A video engineered to loop earns replays,
and replays are views (YouTube counts every play/loop as a view since Mar 2025).

### The four loop mechanisms in the bank

1. **The sentence bridge.** The most reliable mechanism (Yiha/Creaseed guides):
   split a single sentence between the close and the hook. The video ends with
   "...and that is exactly why you need to know..." and begins with "...how to
   make a loop video that holds attention." The viewer hears a coherent thought
   across the boundary cut. For our system: the clip pipeline can *construct*
   this by choosing the cut points so the last spoken clause completes in the
   first spoken clause.
2. **The match cut / same pose.** Start and end in the same pose, framing and
   lighting (tripod-locked, same focal distance). Zach King's broom video ends
   riding away mid-glide, rhyming with the opening glide. Outfit/pose
   transitions use the same trick: cross arms to hide the change, end in the
   starting pose. The two-copy test (place two copies back to back, play across
   the join) is the verification.
3. **The process loop.** Open with the finished dish/object, end with the last
   step before it is complete. Restarting returns the viewer to the result.
   Cooking and craft Shorts (Fizzle_Wop's jewellery box, AnviCuteArt's grapes)
   use this shape implicitly.
4. **The no-arc loop.** Doggface (mood, no narrative), Bella Poarch (song
   snippet), Colin Amazing (tricks) — the clip has no conclusion, so there is
   nothing to "finish". The loop is clean by default. This is the cheapest loop
   and the one most often missed: not every clip needs an ending.

### Loop design rules

- **Shorter loops better:** videos under 15 seconds are the easiest to loop
  seamlessly (GB Times guide); the top-50 TikTok median is 15s and 68% run
  ≤20s. A 52-second MrBeast Short does not loop on seamlessness — it loops on
  premise (viewers rewatch to see the driver's face again).
- **End on a payoff, never on an outro.** End cards, "follow for part 2" and
  subscribe pleas break the loop. The last frame should be a landing, a reveal,
  a reaction held — something the viewer wants to see again.
- **Match the audio loop point.** For music-led clips, end at the audio's loop
  point, not at a sentence end. For speech-led clips, use the sentence bridge.
- **The end frame should rhyme with the first frame** (same motion, same
  framing, same subject position). Our clip pipeline should score end-to-start
  visual match as a loop score.

---

## 6. Text-on-screen vs voiceover balance

### Which niches are silent-with-text, which are narrated — and why

| Niche | Dominant mode | Why |
|---|---|---|
| Illusion / magic (Zach King) | Silent + post caption | The visual is the argument; words would explain the trick before the reveal |
| Trick shots / satisfying (Colin Amazing, AnviCuteArt, DIYMiniHouse) | Silent, no text | The payoff is physical; language adds nothing and translation subtracts audience |
| Physical comedy (Daniel LaBelle, JiembaSands animals) | Silent + title-as-premise | The body is the joke; the title frames the feeling |
| Reaction / stitch (Khaby, Ramsay) | Silent or minimal speech | The reaction face is the content; speech would dilute it |
| Lip-sync / dance (Bella Poarch, Charli, Doja) | Song audio, no voiceover | The song is the text; the performance is the punctuation |
| Kids / animation (CoComelon, Monica Toy, Bluey) | Song / wordless | Pre-literate audience; the video must work with zero reading |
| Food / craft tutorials (Fizzle_Wop, albert_cancook, 5-Minute Crafts) | Minimal text + process visuals, sometimes voiceover | The finished object is the payoff; text labels steps, voiceover is optional |
| Talking-head advice (Hormozi, creators) | Voiceover + word-by-word captions | The *words* are the product; captions are the second channel for muted viewers |
| Challenge / stunt (MrBeast) | Voiceover + on-screen graphics (timer, logos) | The premise needs stating; the graphics carry structure so muted viewers can follow |
| Sports highlights (Real Madrid, Champions League, ESPN) | Raw ambient audio, no voiceover | The crowd/stadium is the emotion; commentary would shrink it |

### The principle

**The mode follows the payload.** If the payload is an idea, narrate it and
caption it. If the payload is a sight, shut up and show it. If the payload is a
feeling, use music. The most common failure in the bank's weak tail is a
mismatch: a visual payoff buried under a voiceover explaining it, or an idea
delivered as pure visuals with no caption to anchor it. Our system should pick
the mode from the moment type, not from a global default.

---

## 7. Series / part formats, duet / stitch / comment-response

### "Part 2" and episodic formats

- **Why it works (in theory):** a cliffhanger creates an open loop — the viewer
  must return for the resolution. Part 1 earns the view; the missing ending
  earns the follow, the profile visit, and the return visit. Each part resolves
  the previous cliffhanger while opening a new one (the TV-episode structure).
  Storytimes are the canonical form: cold open, escalating detail, dramatic
  pauses, captions, and a cliffhanger that sends the ending into Part 2 — or
  Part 27. The comment ritual ("storytime") is itself demand discovery: the
  audience asks for the sequel before the creator invests in it.
- **Why it often underperforms (in data):** Blossom's library analysis (2026):
  series videos ("Part 1", "Day 12") reached **1.28×** their account's usual
  views (459 videos) vs **2.26×** for the typical video (51,125 videos) — series
  posts landed ~43% lower. The split costs twice: Part 1 loses the finish and
  the save (half an answer is rarely saved or shared), and Part 2 opens with a
  recap ("So in my last video…") that gives a cold viewer a reason to swipe.
  At a generous 60% survival per step (see Part 1 → want ending → find Part 2 →
  choose it over the feed), Part 2 reaches ~13% of Part 1's audience.
- **The rule that survives the data:** each part must stand alone. A Part 2
  that opens as if Part 1 were brand new to the viewer works — and proves the
  split was optional. Episodic formats that *do* work are "same format, new
  instance" (Day N, Episode N with a recurring cast/premise) rather than "one
  story chopped in half". Numbering in the caption/on-screen text makes the
  series legible; playlists group parts for bingeing.
- **For our system:** the judge should penalise a clip that ends on an
  unresolved "to be continued" *unless* the clip also delivers a standalone
  payoff. The splitter should prefer "one complete beat per part" over "one
  story cut in half".

### Duet / stitch

- **Definitions:** a stitch opens with up to 5 seconds borrowed from another
  creator's video, then cuts to your response (the borrowed clip is the setup,
  your part is the answer). A duet plays both videos side by side
  simultaneously (best for reactions, sing-alongs, side-by-side demos).
- **Scale (Virlo scan, 15 Sep–18 Nov 2026, 3,514,561 TikToks):** 702 stitches
  (2.0 per 10,000 TikToks) vs 488 duets (1.4 per 10,000). Median stitch:
  2,776 views; median duet: 1,929 views. 0.71% of stitches passed 1M views vs
  1.02% of duets. Both formats are *rare* — but the ones that hit, hit because
  they borrow a proven audience.
- **Highest-performing stitch styles (TikoMate, 2025):** the "addition" stitch
  ("they forgot the most important step…"), the expert correction ("doctor
  reacts to viral health advice"), the contrarian stitch ("respectfully, here's
  why I disagree…"), and the test stitch ("I tested this viral hack and here's
  what happened"). Khaby Lame's entire format is a stitch: borrowed hack clip
  → silent correction → shrug. Gordon Ramsay's #ramsayreacts is the same shape
  with outrage instead of silence.
- **Timing:** post a stitch within 24–48 hours of the original going viral.
  Later than that, the borrowed clip's audience has moved on.
- **For our system:** stitch/duet is a first-class clip structure, not a
  template: borrowed clip (hook) + boundary cut (the most important edit) +
  response (payoff). The clip pipeline needs a "borrowed segment" input and the
  judge needs to score the boundary cut.

### Reply-to-comment videos

- TikTok's native reply-to-comment format turns a comment into the video's
  opening frame: the comment is shown on screen, the creator answers it on
  camera. It works because (a) the question is pre-validated by likes, (b) the
  commenter and their friends return to see the answer, and (c) it converts a
  comment section into a content pipeline — every good comment is a future
  video. Stanley's 2023 reply ("We've all seen your video… And we're all
  really glad you're safe") is a cited example of the format done well.
- **For our system:** comment-response is the highest-ROI format for an agent
  that already monitors comments (our engagement engine). The pipeline should
  be able to take a top comment → generate a video reply → post it as a reply.
  The judge should score reply videos on whether the comment is legible in the
  first second (it is the hook).

---

## 8. Length sweet spots, posting cadence, platform differences

### Length

| Platform | Sourced sweet spot | Evidence |
|---|---|---|
| TikTok | **21–34s** (1 in 4 top videos); drifting longer — 60–180s now outperforming 15s clips | WIRED analysis of most-liked TikToks; TikTok's own signals (via AutoShort/Miru, 2026). Top-50 most-viewed median is 15s — the *outliers* are short, the *typical* viral band is 21–34s |
| Instagram Reels | **15–30s for reach; 60–90s for engagement** | Shortimize round-up (2024 analysis + later research, via QuickReel). Two different goals, not a contradiction: short for views, longer when retention holds |
| YouTube Shorts | **50–60s** top-viewing band; median top-50 is 22s | Inflow Network, 5,400 Shorts (Apr 2023): 50–60s drew the most views (~1.7M). Caveat: predates the 3-min cap (Oct 2024) and the Mar 2025 loop-counting change. Virlo Nov 2026: median 22s, 70% under 30s |

The practical takeaway: **the same moment should often leave the editor at
two or three different lengths**, one tuned to each destination. TikTok and
Reels score completion rate (favour the short end); Shorts weights total watch
time more heavily (a tight 55-second Short can out-travel a 15-second one
there and flop as a TikTok). Our clip pipeline should export per-platform
length variants from one moment, not one cut for all three.

### Posting cadence of big short-form creators

- **TikTok:** 3×/week minimum is the cited floor (AutoShort 2026 comparison);
  daily posting was the 2024 norm for growth accounts, but the 2025–26 signal
  is shifting toward fewer, longer (60–180s), higher-substance posts. Volume
  still matters for discovery — short-form publishing expanded 71% year-over-year,
  TikTok post volume +156% (Metricool 2025, via Revid) — but the top of the
  bank is dominated by *outliers*, not by volume: a single 10-second clip
  (Bella Poarch) can out-earn a year of daily posts.
- **Shorts:** the Shorts feed rewards *new* uploads over evergreen; each new
  Short is tested against a small seed audience and promoted if ~70% watch
  through. Cadence matters less than the seed-audience pass rate.
- **Reels:** reach rate averages 30.81% (vs 14.45% for carousels); Reels
  distributes to followers first, then expands through Explore — so cadence
  interacts with follower habits more than on TikTok.
- **Honest limit:** no reliable public dataset in this session pins a single
  "best cadence" per platform with creator-level posting logs. The claims above
  are the consensus of the 2026 comparisons cited; treat cadence as a
  second-order lever behind hook quality and payoff cadence.

### TikTok vs Reels vs Shorts — audiences and what crosses over

| | TikTok | Instagram Reels | YouTube Shorts |
|---|---|---|---|
| **Discovery** | Interest graph, not social graph. ~98% of views from non-followers via For You; 67% of viral content from accounts with <10K followers | Relationship engine: followers first, then Explore. DM shares weighted 3–5× above likes for new audiences | Search-discovery hybrid. 74% of views from non-subscribers — strongest pure discovery metric. Seed-audience test (~70% watch-through → promotion) |
| **Ranking signals** | Watch time + completion ~40–50% of weight; saves/shares weighted above likes since late 2025; completion threshold for viral distribution ~70% (up from 50% in 2024) | Mosseri (Jan 2025): watch time, likes per reach, DM shares per reach. Dec 2025 update penalised aggregators, rewarded original creators (+40–60% reach) | Swipe-away ratio in the first seconds; total watch time; every play/loop counts as a view since Mar 2025 |
| **Audience skew** | Gen Z + younger millennials; 2B MAU (Sensor Tower, early 2026) | 18–34; 3B+ monthly users (Instagram overall) | Broad 18–49; 2B+ monthly users (YouTube overall); 200B daily Shorts views |
| **Wants** | Raw, unpolished, trend-first | Aesthetic, curated, polished; converts best for e-commerce (1.3× TikTok) | Educational, searchable, evergreen; funnels to long-form |
| **Money** | Creator Rewards Program (1-min+ videos; 10K followers + 100K views/30d) | No standing per-view programme; bonuses, gifts, subscriptions | 45% of allocated Shorts ad revenue to creators (1K subs + 10M Shorts views/90d) |
| **Best for** | Viral reach, trends, search | Brand deals, existing followers | Monetisation, funnelling to long-form |

**What crosses over:** the *same video* can travel, but the *same edit*
cannot be assumed to. Wordless, visual-first clips (trick shots, illusions,
physical comedy, claymation) cross over with zero changes — they are the
majority of the all-time lists on all three platforms. Talking-head advice
crosses over only if the captions are burned in (Reels/Shorts audiences will
not turn sound on for a stranger) and the hook survives without TikTok's
interest-graph boost. Dance/lip-sync crosses over via the sound, which is
platform-native everywhere. The practical rule: **produce the visual payoff
once, then re-cut the length, the caption position (safe zones differ) and the
title per platform.**

**2026 caveat:** TikTok's US app is now run by the TikTok USDS joint venture,
retraining the recommendation algorithm on US data with Oracle as security
partner (2026 comparisons). Any TikTok-specific ranking claim from before 2026
should be treated as provisional.

---

## 9. What NOT to do — dead patterns and AI-tell signs

### Dead patterns (evidence-backed)

- **"Hey guys, welcome back" openings.** The hook literature is unanimous:
  greetings, channel intros, and throat-clearing in the first 3 seconds are the
  lowest-performing openings in every dataset cited. State the payoff first.
- **Part 2 as a crutch.** See §7: series posts reach ~43% fewer views than a
  typical video (Blossom 2026). "Just tell us" / "part 2 for engagement" are
  among the most common negative comments on split videos.
- **Recap openings.** "So in my last video I was telling you about…" gives a
  cold viewer a reason to swipe. Every part must open as if it were new.
- **Outro cards and subscribe pleas in a <60s clip.** They break the loop and
  waste the last 3 seconds — the exact seconds that determine whether the
  viewer replays.
- **The 2020–22 trend templates, unmodified.** "Wipe It Down", Renegade, "M to
  the B" as a format (not as a song) — using a dead trend's *template* signals
  "late". The sounds survive as nostalgia; the templates do not.

### AI-tell signs viewers flag (2025–26)

"Slop" was Merriam-Webster's Word of the Year for 2025 (low-quality digital
content produced in quantity by AI). YouTube updated its monetisation policy on
15 Jul 2025, renaming "repetitious content" as **"inauthentic content"** —
image slideshows or templated storylines with little narrative/commentary, and
AI-generated content made with generic templates, cannot be monetised. A Kapwing
study found ~21% of the first 500 videos recommended to a new account were AI
slop; the NYT found >40% of recommended Shorts aimed at kids in a 15-minute
session were low-quality AI content. Viewers flag:

1. **Robotic / flat voiceover.** One pace, wrong stress, no breath. The voice
   runs at one speed while the visuals change — the mismatch is the tell.
2. **Generic script.** "In today's fast-paced world…" / "Here are 3 tips…"
   with nothing specific. A script with no number, no name, no concrete detail
   is read as generated.
3. **Caption style that changes video to video** (or mid-video). Inconsistent
   fonts, colours, positions = no human made a choice.
4. **Captions that are mistimed by ~100ms+.** Word-by-word captions whose
   highlight lags or leads the speech break the rhythm instantly. Subtitle
   accuracy above ~97% is necessary for the kinetic-caption style to work at
   all (EditorDuel).
5. **Visuals that change style scene to scene** (AI stills + stock + generated
   B-roll with no grade match), warped hands, garbled text in images, words
   inside AI images.
6. **A wasted opening.** "An opening that wastes the first seconds" is listed
   by Vidpal as one of the six things viewers notice first. AI videos open
   with filler because the generator had nothing to say yet.
7. **Templated storylines with no commentary.** Slideshow + robotic voice +
   no human judgement = the exact definition of YouTube's "inauthentic
   content".
8. **Over-cutting on a timer.** Cuts every 2 seconds regardless of content
   signal template editing, not human editing (see §3).

### The anti-slop checklist (for our judge)

A clip passes if: one human-visible choice is evident (a real location, a real
face, a real object, a specific number); the captions are consistent and
on-time; the voice has breath and stress variation (or there is no voice at
all, deliberately); the opening 3 seconds contain something specific; and the
edit changes only when something changes. A clip fails if any two AI-tells
co-occur.

---

## 10. Mapping to our system (notes only — no code)

Read-only grounding: `backend/captions/` (faster-whisper transcription +
FFmpeg burn-in, word-grouping ~42 chars / ~2.5s), `backend/video_pipeline/`
(long-to-short: ingest, moments, clip, reframe to 1080×1920 centre-crop),
`vendor/autoclip` (caption presets, per-word scale/karaoke, MediaPipe face
tracking), `vendor/MoneyPrinterTurbo`. Each pattern below names the piece it
feeds.

| Pattern | Feeds | Note |
|---|---|---|
| Hook in first 1.5s (visual + spoken + text simultaneously) | **Judge** + **clip pipeline (moments)** | Moment detection must score the first 1.5s on all three channels, not just speech. A moment whose first 1.5s is a static frame should be rejected or re-cut. |
| 1–3 word caption chunks, ~0.8–1.0s swap, one accent word | **Caption engine** | Our ~42-char / ~2.5s grouping is too coarse for the kinetic style: it produces line-level captions, not 1–3-word chunks. Add a word-group mode (1–3 words, ~0.8s) alongside the existing line mode. Accent-word selection needs a semantic pass (numbers, negations, payoff words) — not random. |
| Karaoke fill / per-word scale / bounce | **Caption engine + vendor/autoclip** | Autoclip already has per-word scale and `karaoke_fill` presets — wire them as named presets ("hormozi", "karaoke", "word-pop", "minimal") instead of re-implementing. ASS styling in `burn.py` already supports colour/outline; it needs per-word timing from the word-level transcript. |
| Position 35–65% height, ≤2 lines, heavy stroke, one accent colour | **Caption engine + templates** | Encode as a style preset (safe-zone aware per platform — TikTok/Reels/Shorts UI bands differ). Our templates should carry the safe-zone, not leave it to the creator. |
| "No captions" as a valid output | **Caption engine + judge** | Add an explicit `captions: none` decision for wordless/silent/music clips (Zach King, Colin Amazing, Khaby, LaBelle). The judge must not penalise a clip for having no captions when the moment type is visual. |
| Cuts on idea boundaries / landings; punch-ins 100→115% | **Clip pipeline (clip.py)** | Cut placement should land on detected boundaries (idea change, landing, reveal), not on a fixed interval. Punch-in is a scale keyframe on the emphasis word — cheap to add in the FFmpeg filter chain. |
| Payoff cadence ≤3–4s | **Judge + moments** | New judge metric: seconds between payoffs (reveal, landing, punchline, idea). Flag any 5s+ stretch with no payoff. This is the single most transferable number in this report. |
| Loop design (sentence bridge, match cut, no-arc) | **Clip pipeline** | Add a loop score: end-to-start visual match + audio loop-point alignment. For speech clips, choose cut points so the last clause completes in the first clause (sentence bridge). For mood clips, skip the loop edit entirely. |
| Per-platform length variants (TikTok 21–34s, Reels 15–30s, Shorts 50–60s) | **Clip pipeline** | One moment → 2–3 length variants. The reframe step already centre-crops to 9:16; the missing piece is length targeting per platform, not reframing. |
| Stitch / duet / reply-to-comment structure | **Clip pipeline + judge** | First-class structure: borrowed clip (hook) + boundary cut + response (payoff). Needs a "borrowed segment" input and a boundary-cut score. Reply-to-comment needs a comment → video path from the engagement engine. |
| Series / part formats | **Clip pipeline (splitter) + judge** | Splitter rule: one complete beat per part, never "one story cut in half". Judge penalises unresolved "to be continued" endings without a standalone payoff. |
| Trending sound vs original audio | **Judge + moments** | Score the first 2s of audio for recognisability (trending sound) vs originality. A dated trending sound should score *lower* than original audio, not higher. |
| Silence as a pattern interrupt | **Caption engine + judge** | Do not hallucinate captions onto silent stretches. Score deliberate silence (audio drop after a loud segment) as a pattern interrupt. |
| AI-tell detection (robotic voice, generic script, mistimed captions, style drift) | **Judge (Autorubric)** | New judge checks: caption timing error (target <100ms), caption style consistency across the clip, script specificity (numbers/names present?), voice naturalness. Two concurrent tells = fail. This is also a monetisation risk (YouTube "inauthentic content", Jul 2025). |
| Face tracking reframe | **Clip pipeline + vendor/autoclip** | `clip.py` notes face-tracking reframe (Autoclip's speaker tracking) as a later step after the centre-crop baseline. The evidence supports prioritising it for talking-head clips: the measured Hormozi framing keeps the speaker at 48–66% height with the face tracked — centre-crop alone can decapitate a speaker who moves. |
| MoneyPrinterTurbo (faceless template pipeline) | **Templates + judge** | The highest-risk piece for AI-tells: templated faceless output is exactly what YouTube's "inauthentic content" policy targets. Mitigation is not a code change here, but a policy note: MoneyPrinterTurbo output must pass the anti-slop checklist (§9) — specific script, one consistent caption preset, real (not stock-AI-mixed) visuals, a real hook — or it should not publish. |

---

## 11. Limits — what I could not access or verify

- **No live playback.** I did not watch any video frame-by-frame in a player.
  The 10 deep dives are reconstructed from verified public breakdowns and say
  so per file; per-second timestamps there are approximate beats, not
  frame-exact measurements. Deep dive 10 (LeoNataFamily) has the thinnest
  evidence and is flagged as a format reconstruction.
- **TikTok metadata is sparse through the text-fetch path.** Most TikTok video
  pages returned only the author and the resolved URL; description/duration/likes
  had to come from the leaderboard pages. A subset of the resolved TikTok URLs
  (the later batch) contain repeated digit patterns in the video ID, which is
  unusual for TikTok snowflake IDs — those URLs are exactly what the tool's
  redirect resolution returned, but they could not be independently re-verified
  with full metadata. They are included with their source noted in the bank
  file; re-verify before using them in any customer-facing surface.
- **Verbatim hooks are rare.** Only 3 of 151 bank entries carry a verbatim hook
  (Bella Poarch "M to the B", Ramsay's Wagyu line, The Rock's Kevin Hart line).
  Everything else is `null` by design — a described hook is not a verbatim hook.
- **Instagram Reels evidence skews to cooking.** The platform's own search
  returned mostly food/cooking reels (38 of 65 are food/cooking). The bank
  reflects what was retrievable, not the true distribution of viral Reels.
  Dance, comedy and sports Reels are under-represented relative to their real
  share.
- **No creator-level posting logs.** Cadence claims (§8) are the consensus of
  2026 comparison articles, not a dataset of posting histories. No reliable
  public source in this session pinned "best cadence" per platform.
- **View/like counts move.** Counts are as reported by the cited leaderboards in
  Nov 2026 (TransClipper, Virlo, SortViral, Guinness). The Colin Amazing count
  alone moved from 4.66B (Guinness, 10 Mar 2026) to ~5.2B by Nov 2026.
- **"Most viewed" lists disagree.** Virlo's library (one Short per channel,
  brand-safe, English/wordless) puts LeoNataFamily first at 1.89B; the
  all-time list puts Colin Amazing first at 5.2B. Different samples, different
  #1s — both are cited with their method, and the bank notes which list each
  entry came from.

## Sources (public, accessed 2026-11-29)

- TransClipper, Most Viewed TikTok Videos (Nov 2026) — https://transclipper.ai/most-viewed-tiktok-videos
- TransClipper, Most Liked TikTok Videos (Nov 2026) — https://transclipper.ai/most-liked-tiktok-videos
- Capital FM, Most Viewed TikTok Video: The Top 10 Revealed — https://www.capitalfm.com/internet/most-viewed-video-tiktok/
- TrendReport, Most Viewed YouTube Shorts of All Time — https://trendreport.com/videos/most-viewed/shorts/
- Virlo, Most Viewed YouTube Shorts (2026 Leaderboard) — https://virlo.ai/data/most-viewed-youtube-shorts
- SortViral, Most Viewed YouTube Shorts of All Time (Top 10, 2026) — https://www.sortviral.com/most-viewed-youtube-shorts/
- Guinness World Records, Most viewed YouTube shorts video — https://www.guinnessworldrecords.com/world-records/771115-most-viewed-youtube-shorts-video
- Videlyze, TikTok hook examples: 20 before-and-afters and a method — https://videlyze.com/articles/tiktok-hook-examples-before-after
- DigitalZoomStudio, 150 TikTok hooks that stop the scroll — https://digitalzoomstudio.net/2026/06/150-tiktok-hooks-that-stop-the-scroll-organized-by-niche/
- PandaStudio, The Hormozi caption style, measured frame by frame — https://www.writepanda.ai/blog/hormozi-style-shorts-editing/
- Choppity, Free Alex Hormozi Video Editing Style — https://www.choppity.com/tools/recreate-video-editing-style/alex-hormozi/
- EditorDuel, Alex Hormozi's Retention-First Editing Playbook — https://blog.editorduel.com/alex-hormozi-retention-first-editing-playbook
- ScribeStamp, Word-by-Word Animated Subtitles (2026 Creator Guide) — https://scribestamp.com/blog/how-to-create-word-by-word-animated-subtitles-tiktok-reels-shorts/
- Monty/Fast, Hormozi-Style Captions — https://monty.fast/blog/hormozi-style-captions/
- Vidpal, Hormozi-Style Captions: How to Make Them (2026) — https://www.vidpal.ai/blog/how-to-make-hormozi-style-captions-2026
- Yiha, How to Make a Loop Video for TikTok and Reels — http://yiha.ai/blogs/how-to-make-a-loop-video-for-tiktok-and-reels
- Virlo, TikTok Stitch: How to Stitch a Video on TikTok (2026) — https://virlo.ai/data/how-to-stitch-on-tiktok
- TikoMate, How to Use TikTok Duet & Stitch to Grow Fast (2025) — https://tikomate.com/formats/duet-stitch
- BrewtifulLiving, TikTok Storytime Trend: Why Every Video Has a Part 2 — https://www.brewtifulliving.com/culture/why-is-everyone-a-narrator-now-tiktok-storyteller-trend
- Blossom, Do Part 2 TikToks Work? What the Series Data Shows — https://www.blossai.com/blog/part-2-series-content
- AutoShort, Instagram Reels vs TikTok vs YouTube Shorts (2026 Comparison) — https://autoshort.io/blog/tiktok-vs-youtube-shorts-vs-reels-2026
- Miru, TikTok vs Reels vs Shorts: Where Should Your Brand Post in 2026? — https://miru.video/blog/tiktok-vs-reels-vs-shorts-where-to-post
- QuickReel, Optimal Clip Length by Platform: A Data Study — https://quickreel.io/blog/optimal-clip-length-by-platform-study
- Vidpal, Make AI Videos Look Less AI-Generated: 12 Fixes — https://www.vidpal.ai/blog/how-to-make-ai-videos-not-look-ai-generated-2026
- Digital Trends, YouTube is outsourcing its AI slop problem to you — https://www.digitaltrends.com/movies/youtube-is-outsourcing-its-ai-slop-problem-to-you-and-thats-a-terrible-idea/
- LADbible, What is the most viewed TikTok video of all time? — https://www.ladbible.com/entertainment/most-viewed-video-tiktok-20221005
- StoryPick, Magician 'Flies' On Broomstick Just Like Harry Potter — https://storypick.com/magician-flies-on-broomstick-harry-potter/
