# Captions + Editing Craft — Research Catalog

**Program:** Autonomous Influencer — research-only phase (no code changes).
**Date found / written:** 2026-11-29.
**Scope:** what viral short-form video actually looks like and sounds like, and what our
engines can already do vs. what the best tools do. Public sources only — no login walls,
no private accounts. Every major claim cites a public source; where evidence is thin,
that is stated plainly.

**How to read the numbers:** most "exact" figures below come from creator guides and
tool docs, not from platform-published specs (TikTok, Instagram and YouTube do not publish
caption or pacing specs). Treat them as the working consensus of working editors, not as
ground truth. Where two reputable guides disagree, both values are given.

**Sources consulted (all public, accessed 2026-11-29):**
- Ascynd, "Hormozi Captions: Free Preset + Exact Font & Color" — ascynd.io/en/blog/hormozi-captions
- ClipFlame, "How to Make Alex Hormozi Style Captions" — clipflame.com/blog/hormozi-style-captions
- Choppity, "Free Alex Hormozi Video Editing Style" — choppity.com/tools/recreate-video-editing-style/alex-hormozi/
- Creator Autopilot, "Hormozi-Style Captions for Podcast Clips (2026)" — thecreatorautopilot.com/en/hormozi-style-captions/
- CapsAI, "TikTok Caption Styles: 6 Looks and How to Make Each One" — capsai.co/blogs/top-trending-tiktok-caption-styles-and-how-to-create-them
- ScribeStamp, "How to Create Word-by-Word Animated Subtitles for TikTok, Reels & Shorts (2026)" — scribestamp.com/blog/how-to-create-word-by-word-animated-subtitles-tiktok-reels-shorts/
- VideoWizardTools, "CapCut Karaoke Captions Guide" and "CapCut Captions for TikTok: Best Settings & Positioning" — videowizardtools.com
- Bratify, "How to Make Bouncing Karaoke & Word-by-Word Highlight Captions" — bratify.app/blog/how-to-make-karaoke-style-scrolling-captions
- NemoVideo, "How to Add Captions in CapCut" and "Best CapCut Caption Template" — nemovideo.com
- BlitzCut, "TikTok Fonts in CapCut" — blitzcutai.com/blog/tiktok-fonts-capcut
- Descript, "Video Caption Generator" (descript.com) and Help Center, "Sound good with AI tools" — help.descript.com
- AnimateCaptions, "How to Add Animated Captions in Descript" — animatecaptions.com
- OpusClip Help Center, "What is the Virality Score on OpusClip?" — help.opus.pro/docs/article/virality-score
- OpusClip Blog, "Detect Viral Moments Programmatically (OpusClip API)" and "9 Best Tools to Remove Filler Words From Video (2026)" — opus.pro/blog/
- OpusClip, "YouTube Video Size" and "Resize MP4 Online" (Reframe Anything) — opus.pro/tools/
- ScaleReach, "How Accurate Is the Opus Clip Virality Score?" — scalereach.ai
- Clyper, "What is a virality score?" — clyper.io/guides/what-is-a-virality-score
- Montage, "B-Roll: What It Is, How to Shoot It and How to Cut It In" — montage.app/blog/
- Infinite Creation, "How to Shoot B-Roll" — infinitecreation.io/tutorial-broll
- Zella, "How to Add B-Roll to a Talking Head Video" — zellahq.com/blog/how-to-add-b-roll-to-a-talking-head-video/
- Overseeros, "How to Use B-Roll in YouTube Videos" — overseeros.com/blog/how-to-use-b-roll-in-youtube-videos
- VidRush, "B Roll Footage for YouTube" — vidrush.ai/blog/b-roll-footage-for-youtube
- FrameOS, "Free Stock Video Sites in 2026: What the Licences Actually Say" — frameos.studio/blog/free-stock-video-sites
- Increditors, "Video Pacing for YouTube Retention" — increditors.com/video-pacing-youtube-retention-science/
- Datafield / "Why They Watch", Ch. 20 "Editing Rhythm" — datafield.dev/why-they-watch/part-04/chapter-20/
- Sycamore, "Pacing in Short-Form Video: How Fast Should You Cut?" — sycamore.to/blog/pacing-in-short-form-video-how-fast-should-you-cut
- Jeff.ro, "Zoom in effect: punch-in zoom in CapCut" — jeff.ro/en/articles/punch-in-zoom-and-word-effects
- Rescroll, "Punch-Ins Where You Ask" — rescroll.ai/auto-zoom-video-editor
- Evgeny Maximov, "Talking Head Video Editing: 9 Ways to Keep People Watching" — evgenymaximov.com
- Cutistic, "How to edit talking-head videos people watch to the end" — cutistic.com
- Woven Video, "How to Zoom In on a Video" — woven.video/guides/zoom-in-on-video
- PHLEARN, "Cinematic Film Tone LUTs: 5 Teal and Orange Looks" — phlearn.com/tutorial/cinematic-lut-pack/
- Filmora, "Teal and Orange Cinematic LUT Filter Presets" — filmora.wondershare.com
- MotionArray, "Create the Orange & Teal LUT Look" — blog.motionarray.com
- Luttie, "Teal and Orange Look — How to Grade It" — luttie.app/looks/teal-and-orange
- OpenMontage, "Sound Design for Video Production" — github.com/OpenMontageInc/OpenMontage (skills/creative/sound-design.md)
- Ultimate Video Editing Skills, "Sound Effects & Foley" — github.com/Rajbharti06/Ultimate-Video-Editing-Skills
- Submagic reviews: AgentBrisk, CreatorEconomyTools, ViralClips.video
- MoneyPrinterTurbo README-en.md, config.example.toml, app/services/video.py, subtitle.py, voice.py, bgm.py (vendor/, read-only)
- Autoclip backend/autoclip/pipeline/captions.py, boundaries.py (vendor/, read-only)
- AI-Youtube-Shorts-Generator shorts_generator/ (vendor/, read-only)
- Our engines: backend/captions/ (transcribe.py, srt.py, burn.py, service.py, models.py), backend/video_pipeline/ (clip.py, moments.py, service.py)

---

## 1. Caption templates / shapes observed in the wild

### 1.1 The six-look taxonomy (CapsAI)

CapsAI's survey of TikTok reduces almost everything visible on the platform to six
looks. This is the most useful top-level taxonomy found; every other guide's styles
map into it.

| # | Look | What it looks like | Suits | Watch out for |
|---|------|--------------------|-------|---------------|
| 1 | Word-by-word | 1–3 words at a time, in step with speech | Hooks, comedy timing, fast talkers | Tiring over a full minute |
| 2 | Karaoke fill | Whole line visible, spoken word changes color | Tutorials, stories, >30 s talks | Highlight color too close to base color |
| 3 | Bold outline | Heavy capitals, thick dark stroke | Moving/busy backgrounds, gaming | Thick outline fills in small letters ("e", "a") |
| 4 | Boxed | Text on solid bar or rounded pill | Bright footage, explainers, news-style | Wide boxes covering faces/products |
| 5 | Emoji | Emoji beside key words | Lifestyle, food, reactions, comedy | An emoji on every line becomes noise |
| 6 | Keyword color | One word per caption in a second color | Teaching, money, business advice | Highlighting a word that does not matter |

(CapsAI, "TikTok Caption Styles: 6 Looks".)

### 1.2 Shape-by-shape catalog with params

#### S1 — Hormozi / bold-pop word-by-word (the dominant business/fitness/motivation shape)
The single most-copied caption style on short-form video, popularized by Alex Hormozi
(13M+ followers across platforms, per Ascynd). Four independent breakdowns agree on
nearly every number:

- **Font:** Montserrat Black (900), fallback Anton or Bebas Neue. Older Hormozi clips
  used "TheBoldFont"; newer ones use Anton (Submagic's guide, via Creator Autopilot).
  Weight must be ≥700 — anything lighter will not survive the stroke (Ascynd).
- **Case:** ALL CAPS, always.
- **Size (1080×1920):** 80–120 px, nominally **100 px ≈ 10–15% of frame height**
  (Ascynd: "about 12% of frame height"). ScribeStamp's general rule: a caption line
  should occupy roughly 5–8% of frame height; Hormozi runs hotter than that.
- **Fill:** white `#FFFFFF`, never off-white.
- **Highlight:** exactly **one keyword per beat** in yellow `#FFD93D` (acceptable band
  `#FFD400`–`#FFEE33`); green alternate `#39FF14` / `#A6FF00` on money content.
  Highlight the noun/verb carrying the meaning — never adjectives, never filler, never
  two words in one beat (Ascynd).
- **Stroke:** pure black `#000000`, **8–12 px** on 1080×1920 (Ascynd preset: 10 px).
  Dark-grey strokes vanish after platform re-compression.
- **Shadow:** light drop shadow optional; newer variant adds a yellow stroke and
  pop-in from the bottom (Creator Autopilot / Submagic).
- **Words on screen:** 1–3 per beat, synced word by word; per-word display 200–500 ms.
- **Position:** Y ≈ 60–70% from top (≈1150–1350 px on a 1920-high canvas; Ascynd
  preset: Y 1250 px, ~65%). Centre horizontally. NOT bottom — bottom is platform UI.
- **Animation:** instant pop-in, optional ≤105% scale. "No bounce, no zoom, no spin,
  no fade" (Ascynd). Choppity's frame analysis adds: word-by-word pop-in with a subtle
  bounce as spoken; active word turns yellow, previous words stay white; 2–4 words
  visible at a time.
- **Edit context (Choppity):** aggressive jump cuts every 1–3 s between medium and
  tighter close-up; zero dead air; 10–20% digital punch-ins; speaker fills ≥60% of
  frame; dark high-contrast background, crushed blacks, warm skin tones; hook is an
  immediate bold/contrarian statement, captions from the first frame.
- **Why it works (Ascynd's cited figures — treat as vendor-cited, not independently
  verified):** 92% of mobile video watched with sound off (Verizon Media/Publicis);
  TikTok research: text overlays/captions → 55.7% higher impression rate; captioned
  videos up to 40% more views (Rev); 80% of viewers more likely to watch to the end
  with captions.

#### S2 — Karaoke fill (line visible, spoken word fills/changes color)
- **Mechanics:** full line on screen in a muted state (grey `#888888` or white at 50%
  opacity), then the "played" portion in bright yellow `#FFDD00`, cyan `#00DDFF`, or
  white (VideoWizardTools). In ASS terms this is a `\kf` sweep: fill moves across each
  word over its own duration in centiseconds (Autoclip's implementation; see §6).
- **Variants:** (a) line-by-line reveal — full line appears, highlights as sung, fades;
  (b) word-by-word reveal — each word appears + highlights individually;
  (c) syllable-by-syllable — advanced, beyond standard CapCut workflows (VideoWizardTools).
- **Best for:** tutorials, storytimes, anything past ~30 s — viewers can read ahead
  (CapsAI). Highlight must contrast strongly with base: green/yellow on white works,
  pale yellow on white does not.
- **Colors in the wild:** active lime `#8ACE00` (acid lime, Bratify), green `#31E981`
  (Autoclip karaoke_fill preset), yellow `#FFE500`.
- **Font/size:** same heavy sans family as S1 but often slightly smaller; Autoclip's
  karaoke_fill: Anton, size_ratio 0.058 of frame height, outline 4.0, max 5 words.

#### S3 — Bouncing scale pop (kinetic)
- **Mechanics:** active word scales up **~115% for ~100 ms** then returns to base
  (Bratify table). Autoclip's bold_pop preset: scale 118%; boxed preset: 112%.
  MoneyPrinterTurbo's pop_spring: spring curve `1 − e^(−6p)·cos(2.5πp)`, 0.18 s
  duration, overshoot cap 1.35× (vendor code, see §6).
- **Best for:** high-energy beat drops, EDM, phonk, fast motivational clips.
- **Risk:** reads as nervous if applied to every word; reserve for emphasis words.

#### S4 — Single-word flash / RSVP (rapid serial visual presentation)
- **Mechanics:** only one word visible at any moment, centred at huge scale.
- **Best for:** fast motivational clips, rap hooks, hyperpop (Bratify).
- **Cost:** viewers cannot read ahead; exhausting past ~15–20 s. Use for hooks only.

#### S5 — Line-by-line (classic subtitle)
- **Mechanics:** whole line (up to ~42 chars — CapCut discards sub-captions over
  42 characters or longer than 7.0 s, per ScribeStamp) appears at once, holds for the
  sentence, replaced by the next line. No per-word animation.
- **Best for:** interviews, documentaries, calm explainers, accessibility-first content.
- **Our engine's current default is this shape** (SRT cues, max 42 chars, max 2.5 s —
  see §6). It is the least "viral" shape on the list and the most readable.

#### S6 — Clean lower third (professional / talking-head)
- **Mechanics:** minimal lower third, no animation, sentence case, smaller type.
- **Params (Autoclip clean_lower preset):** Inter, size_ratio 0.034 of frame height
  (~65 px on 1920), white, no accent, outline 2.0, shadow 1.0, not bold, not all-caps,
  margin from bottom 10% of height, max 8 words.
- **Best for:** talks, professional cuts, finance authority content, LinkedIn.

#### S7 — Boxed / pill (high-contrast block)
- **Mechanics:** text on solid black bar or rounded pill behind each word/line (ASS
  BorderStyle 3, opaque box using back-color).
- **Params (Autoclip boxed preset):** Anton, size_ratio 0.052, white text, red accent
  `#FF4D4D`, outline 0, scale pop 112%, max 4 words, box black at alpha 30.
- **Best for:** bright footage (white walls, snow, sky), explainers, news-style clips.
- **Watch out:** wide boxes cover faces/products; keep the box narrow (CapsAI).

#### S8 — Keyword color (single-word second color)
- **Mechanics:** most of caption white; one important word per caption in yellow,
  green or red. The word is chosen for meaning (number, product name, action verb,
  emotionally loaded word), not by an algorithm's whim (CapsAI; Submagic's keyword
  detection targets product names, action verbs, numbers, emotionally loaded words).
- **Best for:** teaching, finance, business advice.
- **Failure mode:** coloring a word because a tool chose it rather than because it
  matters; coloring two words in one caption (CapsAI).

#### S9 — Emoji captions
- **Mechanics:** an emoji next to/above the word it illustrates (🔥 after "spicy",
  ⏰ after "in 5 minutes"). In CapsAI's styles the emoji is a still image that scales
  in, not animated. Submagic auto-places emojis by transcript analysis (food word →
  food emoji, emotion word → expression emoji) and shows them in an inline editor for
  review — reviewers note auto-placement is "not accurate enough to publish without
  checking" (AgentBrisk).
- **Rules:** only on words carrying feeling, a few per video; never let an emoji
  replace a word sound-off viewers need (CapsAI). "An emoji on every line becomes
  noise."
- **Best for:** lifestyle, food, reactions, comedy. Avoid in finance/authority content.

#### S10 — Typewriter / character-by-character
- **Mechanics:** characters appear sequentially.
- **Best for:** storytelling, dramatic reveals (viral-captions skill table, MCP Market).
- **Cost:** slow; only for short lines.

#### S11 — Highlight sweep / color-fill line
- **Mechanics:** color sweeps across words left-to-right as they are spoken
  (distinct from karaoke fill only in that the sweep is continuous rather than
  word-stepped).
- **Best for:** professional/educational — reads calmer than pop (MCP Market skill).

#### S12 — Scale pulse on appear
- **Mechanics:** words pulse larger on appear (emphasis, key points). See S3 for numbers.

#### S13 — Two-speaker color split (podcast/interview)
- **Mechanics:** host in white, guest in italic yellow (Kapwing's Hormozi interview
  template, via Creator Autopilot); or one color per speaker, kept consistent through
  the whole clip. Descript supports separate caption styles per speaker.
- **Best for:** podcasts, interviews, 2-person clips. A single color makes it hard to
  tell who is talking with sound off.

#### S14 — TikTok-native / platform auto-caption look
- **Font:** TikTok Sans (free, OFL, since July 2025; github.com/tiktok/TikTokSans) —
  geometric sans, wide open letters, tall lowercase. Closest free matches: Montserrat,
  Poppins, Figtree, Nunito Sans (BlitzCut).
- **Settings that matter more than the font (BlitzCut):** bold weight always; white
  text + black stroke ~20–40% thickness; size so a line occupies ~5–8% of frame
  height; position centre/slightly below centre, NOT bottom.
- **TikTok's own auto-caption style:** geometric sans (Classic / Montserrat-like),
  white, black shadow/stroke, centred.

#### S15 — Bold outline (heavy capitals, no highlight)
- **Mechanics:** S1 minus the yellow highlight — heavy capitals, thick black stroke,
  often drop shadow. Readable when the background changes shot to shot.
- **Best for:** gaming, outdoor, challenge videos (CapsAI).

### 1.3 Placement — the safe-zone rules

The most consistent finding across guides: **do not put captions at the very bottom.**

- **TikTok sweet spot:** 55–60% of frame height, centred horizontally (VideoWizardTools);
  Ascynd/Hormozi: 60–70%. Middle 70% vertical × middle 80% horizontal is the safe zone
  (VideoWizardTools). Keep clear of the bottom ~15% and the right-hand button rail.
- **CapCut default is wrong:** it drops text near the bottom, where TikTok's username,
  description, sound info and button rail cover it (BlitzCut).
- **Bottom-margin rule (NemoVideo):** ≥96 px from the bottom on 1080×1920 to avoid UI;
  max line width ~80% of frame, centred.
- **RNID guidance (via CapsAI):** captions must not obscure the lips of anyone talking
  to camera; sufficient contrast for everyone.
- **Two lines max, ~32–42 chars per line** (NemoVideo; CapCut's 42-char cap).
- **Autoclip's margin_v_ratio:** bold_pop 0.24 of height from bottom (≈460 px on 1920 —
  well above the UI); clean_lower 0.10. Our engine's current CaptionStyle only supports
  top/bottom with no margin control — a gap (see spec).
- **Top placement:** used for reaction/duet-style videos where the bottom is occupied,
  and for captions that must not cover the speaker's hands/product. Rare as a default.

### 1.4 Fonts per niche (consensus)

| Niche | Fonts seen | Notes |
|---|---|---|
| Business / finance / motivation | Montserrat Black, Anton, Bebas Neue, TheBoldFont | Heavy, condensed, all-caps; yellow/green keyword |
| Comedy / Gen Z / entertainment | Komika Axis, The Bold Font, Futura Bold, Montserrat Extra Bold | Same weight, more playful; emoji-heavy |
| Gaming / challenge / outdoor | Heavy capitals + thick stroke (any bold sans) | Outline matters more than font name |
| Education / explainer | Poppins, Inter, Montserrat | Sentence case OK; keyword color for the one term that matters |
| Professional / talks / LinkedIn | Inter, clean sans, sentence case | Small, static, lower third |
| Lifestyle / food / beauty | Rounded geometric sans (Poppins, Nunito Sans, Figtree) | Warmer; emoji captions fit |
| News / documentary | Boxed black-bar style, condensed sans | Authority; readability over flash |
| Music / lyric | Bebas Neue, Montserrat Black; karaoke fill | Syllable timing matters |

**Weight and contrast matter more than the font name** (CapsAI). Every guide agrees:
bold always; regular weight disappears against footage.

### 1.5 Colors per niche

| Niche | Base | Highlight | Stroke/box |
|---|---|---|---|
| Business/motivation | White `#FFFFFF` | Yellow `#FFD93D` / `#FFE500` | Black 8–12 px |
| Finance/money | White | Green `#39FF14` / `#00FF66` / `#31E981` | Black |
| Comedy/entertainment | White | Neon cyan `#00DDFF`, lime `#8ACE00`, yellow | Black |
| Education | White | Yellow or green, one keyword only | Black 4–6 px |
| Professional | White | None (or brand color) | Thin outline / shadow only |
| News/boxed | White | Red `#FF4D4D` (Autoclip boxed) | Black box, no outline |
| Karaoke/music | Grey `#888888` unplayed → yellow/cyan played | — | Black |

**Contrast rule:** highlight must contrast strongly with base — green/yellow on white
works, pale yellow on white does not (CapsAI). Pure black stroke survives platform
re-compression; dark grey does not (Ascynd).

### 1.6 Stroke / outline / shadow / background — exact values found

- **Stroke:** 2–6 px for general templates (NemoVideo); 4–6 px in NemoVideo's readable
  preset; 6 px in the "bold sans + 6px stroke" template; 8–12 px for Hormozi at
  100 px font; ~20–40% of font size as a rule of thumb (BlitzCut). Autoclip: bold_pop
  5.0, karaoke 4.0, clean_lower 2.0 (units scale with frame height).
- **Shadow:** 40% opacity, blur 8, offset 2 (NemoVideo preset). Autoclip clean_lower:
  shadow 1.0; bold styles: shadow 0 (stroke does the work).
- **Line spacing:** 90–100% (NemoVideo).
- **Background boxes:** off by default in most viral styles; on for boxed/news/bright
  footage. Autoclip boxed: black box alpha 30. MoneyPrinterTurbo: background off by
  default, optional rounded background (radius ≈ 0.4× font size).
- **Letter spacing:** 0 to −2% (tight) for Hormozi (Ascynd).

### 1.7 Chunking (words per chunk)

| Style | Words per caption | Max chars | Max duration |
|---|---|---|---|
| Hormozi / word-by-word | 1–3 | ~15 (Premiere guide: max 15 chars/line, min 2 s, double line) | 200–500 ms/word |
| Karaoke fill | 4–5 (Autoclip) | ~42 | line duration |
| Bold pop (Autoclip) | 4 | — | break on pause >0.4 s |
| Boxed (Autoclip) | 4 | — | — |
| Clean lower (Autoclip) | 8 | — | — |
| General CapCut template | 3–6 words/beat, ≤2 lines | 32–42/line | ≤7 s (CapCut cap) |
| Our engine (srt.py) | ~7–9 words (42 chars) | 42 | 2.5 s |
| BBC guidance (via CapsAI) | — | — | ≥0.3 s per word minimum |

**Chunking rules that recur:** break on sentence-ending punctuation first, then on
pauses >0.4 s, then on the word-count ceiling (Autoclip group_words). Never let a
caption span two sentences. Never split a long word.

### 1.8 All-caps vs sentence case

- **All-caps:** Hormozi, comedy, motivation, gaming — the "shouty" viral default.
  Instantly recognizable; reads as emphasis.
- **Sentence case:** professional, education, storytelling, clean lower — calmer,
  more trustworthy; better for long viewing.
- **Rule of thumb from the guides:** caps for hooks and emphasis beats; sentence case
  for anything over ~60 s or where authority matters. Mixing caps (hook) → sentence
  (body) inside one video was not observed as a named pattern; one style per video,
  ideally one per series, so viewers learn where to look (CapsAI).

### 1.9 Timing — when the caption appears

- **On the word, exactly:** every guide: align the caption in-point to the first
  phoneme / audio transient of the word; nudge in 2–3 frame increments (NemoVideo).
  CapCut karaoke: each colored segment starts exactly with the sung word.
- **Slightly before:** no guide recommends leading the word; the one exception is
  SFX (whoosh starts 10–20 ms before the visual — see §3). For captions, "on the
  word" is the rule; Autoclip rolls the inter-word gap into the preceding word's
  karaoke duration so the sweep stays locked to audio instead of drifting late.
- **Hold the last word** until the group ends so the caption doesn't blink out early
  when a word's measured end precedes the next word's start (Autoclip).
- **Minimum readability:** ~0.3 s per word (BBC via CapsAI); 200–500 ms per word in
  Hormozi-style speech.

### 1.10 Emoji in captions — see S9 above. Summary rule: few, meaningful, never
replacing a word the sound-off viewer needs.

---

## 2. Editing grammar

### 2.1 B-roll — rules

**What B-roll is for (three jobs, Montage):** (1) shows what is being described;
(2) paces the edit — a single unbroken talking head is exhausting past ~40 s;
(3) hides your cuts — every trim/splice creates a jump cut; B-roll over the seam
makes it disappear. Job (3) is the one that makes it indispensable.

**When to cut to B-roll (decision rules, synthesized from Zella / Overseeros / Montage):**
- The speaker named a physical object, place, person, tool, document or screen.
- The speaker gave a number or a process worth showing.
- The speaker said something they are about to demonstrate.
- A jump cut / edit seam needs covering (trimmed stumble, deleted tangent, spliced takes).
- The same shot has run long and the eye needs somewhere else to go.
- **Do NOT cut away** when the speaker is making an argument, expressing an opinion,
  or looking directly at the viewer to say something that matters — those moments
  need the face. "Cutting away from a sincere line to a stock shot of a laptop is
  how a video stops being yours" (Zella).

**How long to hold it (the guides disagree by context — all values below are
attested, not harmonized):**

| Source | Hold |
|---|---|
| Zella (talking-head shorts) | **2–4 s**, cut back before the sentence finishes; past 6 s it is no longer B-roll, it is the video |
| Infinite Creation | **3–6 s** per clip in the edit; shoot 5–10 s per clip |
| Overseeros (YouTube) | starting framework: impact insert 0.5–1.5 s; simple object 1.5–3 s; standard cutaway 2–5 s; establishing 2–6 s; emotional 4–8+ s; photo 3–8+ s; screenshot 4–10+ s; chart 5–12+ s; map 5–12+ s |
| Montage | shoot 10–15 s minimum per shot (short-form), ~60 s for slow pieces; a 3 s clip gives the editor nothing to trim |
| Zella worked example (60 s talking head) | 4 B-roll slots × 2–4 s = 8–16 s cutaway, 44–52 s face; auto-spacing ~1 keyword card per 9 s, ~1 stock clip per 7 s |

**The better rule (Overseeros):** hold the visual until the viewer has extracted the
information it was introduced to communicate. A simple object can be understood in
1 s; a detailed chart may need 8–12 s.

**What counts as a good B-roll cut:**
- Lands on a natural breath pause or word break in the A-roll (Infinite Creation).
- Matches the energy of the audio: fast sentence → shorter clip; slow reflective
  moment → wider, slower shot.
- Varies shot distance: don't cut close-up → close-up; go close-up → wide/medium
  (Infinite Creation). Shoot wide + medium + close-up of each subject.
- Shows the thing, proves a claim, demonstrates a process, establishes place/time,
  visualizes scale, creates contrast, adds emotion (Overseeros' "10 jobs").
- **Bad B-roll:** generic stock that doesn't match the words (the "generic
  stock-footage look" that makes faceless videos feel automated — Overseeros); a shot
  so short the viewer can't identify what it shows; a chart that changes before the
  relationship is understood; every visual becoming disposable (slideshow feel).

**Shoot ratio:** 4–6× as much B-roll as you expect to use; keep ~1/5 (Montage).
At least 3× as much as you think you need (Infinite Creation). Hold each shot longer
than feels necessary; keep the camera still unless movement has a reason; match
A-roll resolution, frame rate, color profile, white balance; 180° shutter rule.

**B-roll sources and licensing:**
- **Free, commercial use, no attribution:** Pexels (200 req/hr API, videos have no
  audio), Pixabay (100k+ clips, up to 4K; also free music/SFX), Mixkit (curated,
  reviewed; **read the badge — Restricted-license clips are personal/non-commercial
  only**), Coverr (lifestyle/tech). (FrameOS, Oct 2026 re-read of each licence;
  VidRush; Colorlib.)
- **Paid/subscription:** Storyblocks, Envato Elements, Artgrid (cinematic), Shutterstock,
  Getty, Adobe Stock.
- **Public domain / archival:** Wikimedia Commons (per-clip CC BY / BY-SA / NC —
  check each), Internet Archive / Prelinger.
- **Hard licence limits (all free licences):** cannot sell a clip unaltered; cannot
  redistribute footage as-is (e.g. on another stock platform); cannot use as a
  trademark; cannot use identifiable people in an offensive/misleading way or imply
  endorsement; Pixabay bars commercial use of clips showing recognizable trademarks.
  Pexels: uploading a Pexels clip to YouTube unchanged is not allowed — you must
  create your own video with it. Pixabay allows AI-generated uploads if labeled —
  check for the AI label if you want real camera footage. Recognizable people/brands
  may still need model/property releases for commercial use even when the base
  licence is commercial.
- **MoneyPrinterTurbo's sources (vendor README):** Pexels, Pixabay, Coverr APIs;
  local uploads; AI image/video generation (LoomLoom, MuAPI, Veo/Kling/Seedance
  via useapi, OpenAI-compatible image, local SDXL). Note: MPT's bundled default
  music comes from YouTube videos and its README itself flags "if there are
  copyright issues, please delete" — a licence risk to fix, not copy.

### 2.2 Transitions

| Transition | Communicates | Use when | Avoid when |
|---|---|---|---|
| Hard cut | Directness, energy | Default for shorts; ~all cuts in talking-head | — |
| Jump cut (same subject, time skip) | Compression, personality | Removing filler/pauses; the dominant short-form style | Emotional/cinematic content; overuse reads as nervous |
| Dissolve / fade | Time passing, softness | Scene changes, emotional beats, montages | Fast content — reads as slow/old |
| Whip pan / swipe | Energy, topic change | Comedy, vlogs, challenges | Calm/authority content |
| Zoom (in/out as transition) | Emphasis, reveal | Punchline, number, key line | Every sentence |
| J-cut (audio leads picture) | Anticipation, entering a space | Scene changes, storytelling | — |
| L-cut (picture leads audio) | Continuity | Interviews, dialogue | — |
| Smash cut | Abrupt surprise | Comedy punch | Drama without setup |
| Match cut | Connection between ideas | Visual storytelling | Talking-head (no visual rhyme to match) |

(Datafield Ch. 20 transition toolkit; Sycamore; Cutistic.)
**Short-form reality:** hard cuts and jump cuts do ~95% of the work. MoneyPrinterTurbo
offers Shuffle / FadeIn / FadeOut / SlideIn / SlideOut / ZoomIn / ZoomOut transitions
between stock clips — fades and slides between unrelated stock clips are exactly the
"generic AI video" tell; the spec (separate doc) defaults to hard cuts.

### 2.3 Zooms / punch-ins

- **Punch-in (fast):** jump to **105–115%** on a key sentence, return after it
  (Jeff.ro). Rescroll default: **112%**. Woven: punch 120–130% reads as an obvious
  new shot; 105% reads as a wobble/error. Cutistic: 110–120% at cuts, 130%+ for
  emphasis (punchline/key sentence). Evgeny Maximov: light zoom ~110% hides a jump
  cut; punch-in 120–150% lands on the key word/conclusion for 1–3 s.
- **Slow push-in:** 100% → ~108–118% over several seconds (Jeff.ro: 8–15% push feels
  instructional; Rescroll example: 100% → 118% over the line). Use for explaining,
  tutorials, building toward a point. A monologue running >20 s with nothing else on
  screen gets a slow 100% → 120% push (Maximov).
- **When:** on a new idea / number / tip / conclusion; at a cut (zoom one side so the
  jump reads as a second camera); when one shot runs long; on the word (start the
  push exactly as the word is said, ease until the line ends, never across a cut —
  Rescroll).
- **How often:** 2–3 zooms per 30 s clip is plenty (Jeff.ro); not more often than once
  every 3–4 cuts (Maximov); "zoom every sentence and nothing stands out."
- **Rules:** aim the zoom at the eyes/face, not frame centre (zooming to centre crops
  the head — Woven, Jeff.ro); finish on a held size for a beat, don't stop mid-move;
  one effect per sentence, one family of effects per clip; captions do NOT move with
  the zoom (Woven). Resolution: 1080p footage tops out ~120% before softening;
  150% is the practical limit; 4K source → 1080p export allows ~2× zoom cleanly.
- **Zoom-out to close:** slow zoom-out over the last sentence reads as an ending;
  finish on the last word (Rescroll).

### 2.4 Sound design

**Levels (OpenMontage sound-design skill, citing W3C/BBC/YouTube specs):**
- Dialogue/narration: −12 dB peak; −16 to −14 LUFS integrated. Target −14 LUFS
  (YouTube/TikTok/IG), true peak never above −1.5 dBTP.
- Music bed: −30 to −20 dB, i.e. **18–20 dB below dialogue**; W3C accessibility:
  music must be 20 dB lower than foreground speech. BBC: lower music another 4 dB
  from where you think it sounds right.
- SFX: −18 to −12 dB (6 dB below dialogue minimum).
- **Ducking:** duck music 6–12 dB when narration is active; up to 22 dB for complex
  educational topics. In volume terms: music 100% → ~20% under speech → back to
  100% (audio-director skill); fade in 0.5 s before speech, fade out 1.0 s after.
  FFmpeg: `sidechaincompress=threshold=0.02:ratio=8:attack=100:release=500`.
  EQ trick: cut 2–4 kHz on background music to make room for speech.
- **Voice chain:** HPF 80 Hz, cut ~500 Hz, boost 2–5 kHz, cut 6–8 kHz; compression
  3:1, attack 1–5 ms, release 10–20 ms.
- **MoneyPrinterTurbo default:** `bgm_volume = 0.2` — i.e. music at 20% volume, which
  is in the right ballpark as a static level but is NOT ducking (no sidechain; the
  level never moves with speech). Our engines currently do no music mixing at all.

**Music beds by content type (OpenMontage / audio-director):**
- Calm 60–80 BPM; standard 90–110; upbeat 120–140.
- Educational: ambient lo-fi, piano, 70–90 BPM. Entertainment: upbeat electronic,
  110–130 BPM. Always instrumental under voiceover — lyrics compete with narration.
- Music should run 5–10 s longer than the video (trim in assembly).

**SFX placement:**
- Whoosh/swish (transition, slide change): 400–500 ms, −18 to −12 dB; **start
  10–20 ms before the visual**; peak energy at the moment of greatest visual change.
- Pop/pluck (text appearing, bullet): <200 ms, −15 to −12 dB.
- Click/tap (UI): <100 ms, −20 to −15 dB.
- Riser/swell (building to reveal): 1–3 s, −18 to −12 dB.
- Impact hit: sub-bass thump 30–60 Hz + mid + click at peak.
- **Rules:** 2–3 well-placed SFX beat 20 random ones; one sound event = 2–4 layers
  (sub + body + air + click); SFX <0.5 s, subtle, relevant to on-screen action.
  Submagic's pipeline adds swishes/pops/hits under text animations plus ducked
  royalty-free beds (CreatorEconomyTools).
- **Silence as a tool:** hook opening → silence or a single hit/boom for tension;
  keep a pause when it's doing work — a beat before a punchline or after a big claim
  gives the point room to land (Sycamore). Never strip every pause: Descript's
  "Shorten Word Gaps" is a slider, not a delete-all.

**Free/licensed SFX + music sources:** Pixabay Music/SFX, Freesound, Mixkit,
YouTube Audio Library; paid: Artlist, Epidemic Sound, Storyblocks. MPT's Sonilo and
ElevenLabs Video-to-Music generate video-matched music (vendor README).

### 2.5 Pacing by category

**Cut-frequency benchmarks (Increditors — aggregate data from 100k+ subscriber
channels with above-average retention; long-form YouTube, not shorts):**

| Niche | Cuts/min (high retention) | Typical length | Strategy |
|---|---|---|---|
| Tech reviews | 4–7 | 8–15 min | Demo-heavy B-roll, verdict tease in hook |
| Educational / explainer | 3–5 | 10–20 min | Concept-visual sync, open loops at chapter breaks |
| Vlogs / daily life | 6–10 | 10–20 min | Narrative arc, emotional payoff, music-driven rhythm |
| Gaming | 8–15 | 10–25 min | Highlight compression, commentary pacing |
| Finance / business | 2–4 | 8–18 min | Data visualization, authority signaling |
| Comedy / entertainment | 10–20 | 5–12 min | Punch-then-breath rhythm, reaction timing |
| Fitness / tutorials | 5–9 | 8–15 min | Form close-ups, energy-matching music tempo |

**Short-form pacing (Sycamore; Datafield Ch. 20):** the long-form numbers above
understate short-form density by ~2–4×. Working rules for talking-head shorts:
- Cut silences >~0.5 s; cut every "um"; change what's on screen every **2–4 s**
  (punch-in, cutaway, on-screen text, caption emphasis). Never let a static frame
  run past ~4 s.
- Platform guides disagree: one set says TikTok a cut every 1.5–3 s, Reels 2.5–4 s,
  Shorts 3–5 s; another says TikTok 3–4 s, Reels 4–5 s, Shorts 5–6 s (Sycamore).
  The gap is style, not platform — a fast comedy clip and a calm founder explainer
  need different rhythms on the same app. **Platforms publish no pace to hit.**
- Jump-cut frequency guide (Datafield): every 1–2 s = hyper-energetic (comedy,
  montages); every 3–5 s = energetic standard (most creator content); every 8–15 s =
  moderate conversational (storytelling); rare (20+ s) = slow, contemplative
  (emotional, ASMR, aesthetic).
- Cut-rate framework (Datafield): 30+/min hyperspeed (music videos, montages);
  15–30 fast (comedy, vlogs, challenges); 8–15 moderate (commentary, reviews,
  tutorials); 4–8 slow (storytelling, documentary); <4 contemplative (art, ASMR).
- **Pacing-retention is an inverted-U:** too slow bores, too fast exhausts. Three
  factors set the optimum: content complexity (simple → faster), audience familiarity
  (familiar → faster), emotional intent (excitement → faster, contemplation → slower).
- **Dual pacing:** different cut rates per segment — fast for energy, slow for
  delivery. "Fast pacing says 'pay attention.' Slow pacing says 'think about this.'"
- **Structure within a short:** first 3 s are the fastest part (strongest line, no
  greeting/setup); middle varies rhythm with speech (quick run through a list, longer
  shot on a story); ending can slow slightly — leave a short pause after the takeaway
  and let the viewer read the caption (Sycamore).

**Short-form pacing table for our engine (synthesized — mark as synthesis, not a
single source):**

| Category (shorts) | Visual change every | Silences | B-roll cadence | Zoom cadence |
|---|---|---|---|---|
| Finance / business authority | 4–6 s | trim >0.7 s | every ~12–15 s, charts | 1 per clip, on the number |
| Education / explainer | 3–5 s | trim >0.5 s | every ~8–10 s, demo/visual | on each new concept |
| Motivation / Hormozi-style | 1–3 s (jump cuts) | trim all | minimal/none | every 3–4 cuts, 110–120% |
| Comedy | 1–2 s | trim all; keep beat before punchline | reaction shots | punch-in on punchline, 130% |
| News / commentary | 3–5 s | trim >0.5 s | evidence shots 4–10 s | sparingly |
| Fitness / tutorial | 3–5 s | trim >0.5 s | form close-ups | on the key cue |
| Story / emotional | 8–15 s | keep pauses that do work | emotional shots 4–8 s | slow push-in only |

### 2.6 Color grading looks

- **Teal & orange (the default "cinematic" look):** push shadows toward teal/cyan
  (~5–10% of the color wheel), highlights toward orange (about half the shadow move);
  lift blue-channel shadow end, pull highlight end down (RGB curves); gentle S-curve
  last; lift orange saturation slightly, shift hue a degree or two toward red so skin
  stays skin (Luttie). Works because teal is opposite orange on the wheel and skin
  is orange — maximum subject/background separation with minimum saturation. Survives
  compression and small screens. PHLEARN's pack: 4 of 5 LUTs keep true blacks, cool
  shadows toward blue/teal, push greens toward teal; "Matte Anchor" lifts blacks,
  warms midtones, mutes blues.
- **When to avoid teal/orange:** warm backgrounds (sunset, wood interior) turn muddy;
  documentary/product work where accurate color matters (Luttie).
- **Hormozi grade (Choppity frame analysis):** high contrast, warm skin tones against
  a nearly black background, crushed blacks — the dark background makes white/yellow
  captions pop. This is a lighting/set choice as much as a grade.
- **General rules:** shoot flat/log if grading; apply LUT at reduced intensity
  (opacity/intensity slider) when the look is too strong; match color across all
  clips in a sequence (AI color match on a hero shot — Filmora); never grade so hard
  that skin goes sunburnt or shadows tint visibly.
- **What our engines do:** nothing — no grading step exists in backend/captions or
  backend/video_pipeline. MoneyPrinterTurbo does BT.709 color tagging (correct) but
  no creative grade. A light, fixed grade (contrast + saturation + teal/orange at low
  intensity, per-influencer) is a spec item, not a current capability.

### 2.7 Aspect-ratio reframing — long to short

- **Target:** 1080×1920, 9:16, up to 60 s for Shorts (OpusClip). TikTok/Reels same
  canvas. 1:1 for feed, 4:5 for Facebook.
- **Centre crop fails:** "a straight centre crop is why so many reposted Shorts have
  a headless presenter or a caption running off the edge" (OpusClip). OpusClip's
  Reframe Anything identifies key objects/actions and tracks them; for two people it
  tracks the active speaker, switching focus as conversation moves; split-screen
  stacking is an alternative layout for two-speaker content.
- **What to keep in frame (priority order):** (1) active speaker's face, eyes in the
  upper third; (2) the thing being pointed at / demonstrated; (3) on-screen text or
  graphics the speaker references. **Face tracking vs centre crop:** face/active-
  speaker tracking wins whenever the speaker moves or there are two speakers; centre
  crop is only acceptable for a locked-off single speaker who never moves.
- **Failure mode of speaker tracking (independent review):** if the presenter
  gestures to something off to the side, shares a detailed interface, or uses
  physical props, the 9:16 active-speaker crop cuts off the visual context — "it
  only cares about keeping the speaker's face in the center" (FindAIGuide review
  of OpusClip). Rule: when the transcript references a visible object/screen, widen
  or cut to B-roll of that object instead of staying tight on the face.
- **Our engine's current state:** centre crop only (`clip.py`: scale to cover, then
  crop 1080×1920; docstring honestly labels face-tracking as "a later step").
  AI-Youtube-Shorts-Generator delegates autocrop to MuAPI (`/autocrop`); Autoclip
  has speaker tracking in its pipeline (per its docs — not re-verified here).
- **Safe zones in the reframe:** captions live in the middle 70% vertical; keep the
  face out of the caption band (don't cover the mouth — RNID); keep the face clear
  of the right-hand button rail.

---

## 3. What the best tools do

### 3.1 OpusClip — virality scoring, ClipAnything, ReframeAnything
- **Virality Score (help.opus.pro, updated 2026-11-12):** 0–99, Pro/Starter only,
  clips sorted highest-first by default. Four published factors: **Hook** (does the
  intro grab attention and relate to the topic?), **Flow** (logical flow, satisfying
  conclusion?), **Value** (value, emotional resonance, personal connection?),
  **Trend** (aligned with current trends/audience interests?). Plus prompt-relevance
  for ClipAnything. **What OpusClip does NOT publish:** the weighting between the
  four factors or the training data behind "Trend".
- **Developer blog (opus.pro/blog/viral-moment-detection-api):** signals in three
  dimensions — transcript (hook strength in first 3 s, narrative arc completion,
  information density, emotional valence, quotability); audio (pace shifts, pitch
  range, laughter/applause, pause patterns); visual (gesture intensity, facial
  expression, cut/edit dynamics). Trained on "hundreds of thousands of (clip,
  performance) pairs", calibrated to predict above-median performance; scores ≥70
  predict above-median ~75% of the time on talking-head content (OpusClip's own
  figure, measurement method not published).
- **Independent view (ScaleReach, 2026-09-26):** treat the score as a ranking signal
  for a review queue, not a predictor of views — no public calibration ties a score
  to real-world performance; ~40% of generated clips get discarded in independent
  testing (DataStudios); the score reads spoken-word signals, so it misses
  visual-only humor and silent gameplay; OpusClip's own docs say to lower the
  threshold for non-talking content. "Some 60-scored clips outperform 85-scored ones"
  (OpusClip's own admission, via Clyper).
- **ClipAnything:** multimodal — visual frames, audio sentiment, facial expression,
  emotional peaks, in parallel (not transcript-only). Works on gaming/sports/wordless
  content where transcript tools fail; natural-language prompt can target a moment
  ("find where he talks about pricing").
- **ReframeAnything:** speaker tracking, active-speaker switching, split-screen option.
- **Other automation:** AI animated captions (~97% accuracy claimed), AI B-roll
  insertion, filler-word and silence removal (Speech Cleanup), speech enhancement,
  brand templates, XML export to Premiere/DaVinci, auto-posting.
- **Scale note:** OpusClip reports 10M+ users, 172M+ clips generated (2026).

### 3.2 Descript — text-based editing, filler removal, word gaps
- Captions built from the script; transcript edits update captions automatically.
  Presets: Classic, Clean, Karaoke; per-word active-word fill/stroke/background;
  future-words styling; animate-by-word (Pop in); per-speaker styles; SRT/VTT export
  or burned-in export; ~95% transcription accuracy claimed.
- **Remove Filler Words:** detects "um", "uh", "you know" (English only) and removes
  from transcript + audio; **Remove Retakes** (repeated lines/false starts);
  **Shorten Word Gaps** (long pauses, preview individually or all at once);
  **Edit for Clarity** (wordiness/retakes/off-topic, intensity slider, optional AI
  speech rewording + jump-cut smoothing); **Studio Sound** (clarity, echo removal).
  Deleting script text removes the media — use Correct (not overwrite) to fix a
  misheard word without touching audio.
- **Gap for us:** we have no filler detection, no gap shortening, no retake removal,
  no jump-cut smoothing. Our transcript has word timings, so filler/gap detection is
  a pure-transcript computation — the cheapest item on this whole list.

### 3.3 CapCut — auto captions + templates
- Auto captions from speech (language must match: English US vs UK matters);
  word-by-word / Karaoke / Glow templates; "Style captions with AI"; caption
  animation tab. CapCut discards sub-captions >42 chars or >7.0 s. Auto captions
  now need Pro on some plans (Creator Autopilot, Nov 2026). Identify-filter-words
  highlights fillers for review (OpusClip blog comparison). Zoom via keyframes or
  effects; slow 8–15% push-in reads as instructional (CapCut's own guide, via Jeff.ro).

### 3.4 Submagic — caption finishing
- 50+ caption templates (Hormozi 1–5, MrBeast, Ali Abdaal styles); kinetic
  auto-captions with keyword highlights in brand colors; contextual animated emojis;
  Magic B-Roll (Storyblocks + Pexels) inserted at transcript-matched moments;
  auto-cuts + jump zooms (trims pauses/stumbles, cuts closer on beats); SFX + ducked
  beds. Transcription claimed 98.8% in 48+ languages. Whole pipeline ~60–90 s for a
  60–90 s clip. Pricing ~$9–25/mo (reviews differ; $20/mo Starter in one 2026 review).
- **What it proves:** the winning product is not a full editor — it is a *finishing*
  pass over an already-trimmed clip: captions + emoji + B-roll + zooms + sound in
  one automated step. That is the exact shape our spec should copy.

### 3.5 Captions app (captions.ai), CapsAI, and others
- Captions app: 1 free template ("Eclipse"); paid from $9.99/mo. CapsAI: 30 styles,
  3 free; word-by-word (Ice), karaoke (Tommy Soft, Story, Newsroom, Poppins Italic),
  boxed (Newsroom, Tommy Soft), keyword (Glint, Focus — rule-chosen emphasis word).
  Free tiers are thin; the pattern is the same everywhere: templates + word timing +
  one-click export.

---

## 4. Our engines today (read-only inspection, 2026-11-29)

### 4.1 backend/captions/ — what it can do
- **transcribe.py:** faster-whisper, word-level timestamps, lazy model load, injectable
  transcriber for tests. Good: real word timings exist.
- **srt.py:** groups words into cues: max 42 chars, max 2.5 s per cue; words never
  split. No sentence-boundary awareness, no pause-based breaks, no filler handling.
- **burn.py:** single FFmpeg `subtitles=` call with `force_style` — Fontsize, PrimaryColour,
  Alignment (bottom=2 / top=8) only. No font selection, no stroke/outline width, no
  shadow, no background box, no per-word color, no animation, no karaoke. Watermark
  via drawtext (Montserrat, 3.7% of width, 50% opacity, bottom-right default). SRT
  only — ASS is never generated, so per-word styling is structurally impossible in
  the current path.
- **models.py CaptionStyle:** font_size=24, color FFFFFF, position bottom|top,
  max_chars_per_line=42, watermark fields. That is the entire style surface.
- **service.py:** CaptionJob lifecycle (path/URL/upload → transcribe → burn), 200 MB
  download cap, audio/video suffix allow-list. No style choice is plumbed through
  from the API (style defaults to `CaptionStyle()` everywhere it is used).
- **Net:** a correct, honest, minimal subtitle burner. It produces S5 (line-by-line)
  and nothing else.

### 4.2 backend/video_pipeline/ — what it can do
- **moments.py:** candidate windows 15–60 s sliding over transcript segments; LLM
  ranking if an OpenAI key exists (prompt: hook in first seconds, complete idea,
  emotion/surprise, topic fit; 0–100), else a transparent heuristic (word count +
  15 for "?", +8 for "!", +10 per topic-keyword hit). Method + reason recorded per
  moment. Honest labeling ("heuristic, not an LLM").
- **clip.py:** cut + centre-crop reframe to 1080×1920 (scale-to-cover, crop), then
  burn windowed captions. Docstring labels face-tracking as a later step.
- **service.py:** ingest → transcribe → score → cut/reframe/burn; refuses URL ingest
  without own_or_licensed=True. No silence trimming, no filler removal, no zoom,
  no B-roll, no music, no grading, no virality score beyond the moment score.
- **ingest.py / tasks.py / clip.py:** not re-read in full for this report; the
  orchestration above is what matters for the gap analysis.

### 4.3 Vendor engines (read-only) — what they already solve
- **Autoclip captions.py:** the closest thing to a reference implementation in the
  repo. 4 presets (bold_pop, karaoke_fill, clean_lower, boxed) with exact params
  (font, size_ratio of frame height, primary/accent/outline colors, outline width,
  shadow, bold, all_caps, margin_v_ratio, max_words, animation none|scale|karaoke,
  scale_percent, boxed + box color/alpha). Grouping breaks on sentence punctuation,
  then pauses >0.4 s, then word-count ceiling. ASS generation via pysubs2: karaoke
  via `\kf` centisecond sweeps (gaps rolled into the preceding word); scale-pop via
  one Dialogue event per word with `\c` color + `\fscx/\fscy` overrides; last word
  held to group end. Reference height 1920; styles scale to any canvas.
  **boundaries.py:** sentence snap (±12 words search), duration clamp (20–90 s
  default), silence alignment (search radius 0.75 s, lead 0.12 s into the silence,
  tail 0.28 s hold, 0.04 s margin, fallback pad 0.25 s lead / 0.35 s tail).
  **Gap vs our engine:** Autoclip already implements ~70% of the caption spec. The
  spec should adopt its preset schema and grouping rules, not reinvent them.
- **MoneyPrinterTurbo:** full faceless-video pipeline — LLM script → TTS (Edge free,
  Azure, ElevenLabs, Kokoro, Fish, MiniMax, Gemini, SiliconFlow, Chatterbox…) →
  footage (Pexels/Pixabay/Coverr, uploads, AI image/video) → subtitles (edge TTS
  timestamps or faster-whisper large-v3, sentence or word_by_word, pop_spring
  animation 0.18 s, spring overshoot 1.35×) → MoviePy assembly → BGM (volume 0.2
  default, random/preset/upload/Sonilo/ElevenLabs-music) → transitions (Shuffle,
  FadeIn/Out, SlideIn/Out, ZoomIn/Out), clip speed, cover/letterbox fit,
  max_clip_duration 5 s, BT.709 color tagging. Subtitle defaults (config.example.toml):
  font MicrosoftYaHeiBold, size 60, white `#FFFFFF`, stroke black 1.5, position
  bottom, background off. Voice rate 1.0, voice volume 1.0.
- **AI-Youtube-Shorts-Generator:** yt-dlp + faster-whisper (VAD) + LLM highlight
  detection (MuAPI or local OpenAI/Gemini) + MuAPI `/autocrop` for the vertical
  crop. No caption burn-in of its own in the local path; no B-roll, no scoring
  beyond LLM highlights. Its value is the highlight-detection prompt design and the
  VAD config, not the edit.

### 4.4 MoneyPrinterTurbo gap analysis — where its defaults look generic/AI
1. **Subtitles:** default is sentence mode, size 60, MicrosoftYaHeiBold, thin 1.5
   stroke, bottom position, no keyword highlight, no per-word color. That is a
   readable subtitle track, not a viral caption. The pop_spring animation exists
   but defaults off (`subtitle_animation = "none"`). Word-by-word exists but
   defaults off. → Change defaults to word-by-word + pop, per §5 of the spec.
2. **Visual selection:** random or sequential stock clips, max 5 s each, cover-fit,
   no semantic matching between script line and footage beyond the search keyword.
   Random stock + hard cuts at fixed 5 s intervals is the single biggest "AI video"
   tell. → Match footage to the sentence's entities/actions; vary clip length by
   content (see B-roll hold table); never reuse the same clip twice in one video
   (MPT already has `_prioritize_unique_source_clips` — keep it on).
3. **Pacing:** one clip length for the whole video, one playback speed, no
   silence/filler logic (TTS has no fillers, but it has flat, even pacing — no
   emphasis, no pauses before punchlines). TTS `[pause: 2s]` tags exist (Edge TTS)
   and are underused. → Vary clip duration with sentence energy; insert pauses
   before key lines; vary TTS rate per sentence (0.95–1.05×).
4. **Voice:** Edge TTS default voice is serviceable and recognizable as "AI
   narrator" within seconds. No per-influencer voice identity, no prosody direction
   in the script prompt. → Assign one consistent voice per influencer; prefer
   Kokoro/ElevenLabs/Chatterbox-cloned voices over Edge default; add SSML-ish
   pause/emphasis markup at generation time.
5. **Music:** static volume 0.2, random track, no ducking, no beat awareness, no
   per-category BPM selection. → Duck under narration (sidechain or volume
   automation); pick BPM by category (§2.4); never lyrics under voice.
6. **Transitions:** Shuffle/Fade/Slide between unrelated stock clips. Fades between
   unrelated footage read as slideshow. → Default to hard cuts; reserve ZoomIn/Out
   for emphasis; drop Slide entirely for faceless content.
7. **Color:** BT.709 tagging is correct and should stay; no creative grade. A fixed
   light grade per influencer (contrast + saturation, optional teal/orange at low
   intensity) removes the flat stock look.
8. **Script:** LLM scripts default to generic listicle cadence ("Firstly… Secondly…
   In conclusion"). No hook-first structure, no open loops, no quotable line per
   segment. → Script prompt must demand a hook in the first line, one quotable
   sentence per 15–20 s, and a payoff line at the end (feeds the virality scorer).
9. **No scoring, no selection feedback:** MPT renders one video per topic; nothing
   scores it. Our moments scorer (heuristic/LLM) should run over the finished video's
   transcript + audio features and reject/re-render below-threshold outputs.

---

## 5. Evidence gaps — stated plainly

- **Retention / view-lift numbers** (40% more views, 55.7% impressions, 92% sound-off)
  are vendor-cited (Rev, TikTok, Verizon/Publicis) via secondary guides. None was
  independently verified against the primary study in this pass. Treat as directional.
- **Cuts-per-minute benchmarks** (Increditors) are aggregate data from 100k+ channels
  with above-average retention — the methodology is not published in the article.
  The short-form numbers are guides' consensus, and the guides disagree with each
  other (see §2.5). No platform publishes a pace target.
- **OpusClip's virality accuracy** (≥70 predicts above-median ~75% of the time) is
  OpusClip's own figure with no published measurement method; independent reviewers
  explicitly warn against treating it as a view predictor.
- **No direct video watching was possible in this pass.** Caption timings, B-roll
  placements and zoom points in the deep dives are reconstructed from published
  frame-by-frame breakdowns (Choppity, Ascynd, Zella's worked example), not from
  watching the videos. Anything labeled "reconstructed" is a synthesis from those
  breakdowns, not a claim about a specific video's frames.
- **Hormozi's exact font** is not officially confirmed by Hormozi or his editors;
  every guide says the font has changed across editors/years and only the category
  (heavy condensed sans, all caps) is constant.
- **MoneyPrinterTurbo subtitle rendering** was inspected in code (video.py,
  config.example.toml), not by rendering a video — the "generic" judgement is about
  the defaults as configured, not about a rendered sample.
- **Faceless vs. face channels:** most caption/pacing evidence comes from talking-head
  business/motivation/comedy. Faceless (stock + TTS) evidence is thinner and mostly
  comes from MPT's own docs and the B-roll guides, not from a faceless-channel
  breakdown. That is a known hole for the next research pass.
- **Non-English captions:** almost all sources are English. Haitian Creole / Spanish
  caption conventions (line-breaking, accent handling, font coverage for à/è/ò/ñ)
  were not covered by any source found; flagged in the spec as an open item.

---

## 6. Quick reference — numbers to carry into the spec

- Hormozi preset (1080×1920): Montserrat Black / Anton, ALL CAPS, 100 px, white,
  `#FFD93D` one keyword, black stroke 10 px, 1–3 words, Y 1250 px (65%), pop ≤105%.
- Safe zone: middle 70% vertical, middle 80% horizontal; ≥96 px bottom margin.
- Chunking: punctuation → pause >0.4 s → word cap (4 viral / 8 clean); 42 chars max.
- Silence trim: cut gaps >0.5 s (short-form); keep pauses doing work; boundary lead
  0.12 s into silence, tail 0.28 s (Autoclip).
- B-roll hold: 2–4 s talking-head shorts; 2–5 s standard; charts 5–12 s; >6 s stops
  being B-roll.
- Punch-in: 110–120% at cuts, 120–130% emphasis, 100→118% slow push; 2–3 per 30 s.
- Audio: dialogue −14 LUFS, music 18–20 dB below dialogue, duck 6–12 dB (up to 22 dB
  educational), SFX −18 to −12 dB, whoosh 400–500 ms starting 10–20 ms early.
- Virality score (Opus model): 0–99, hook + flow + value + trend; use as a ranking
  signal, never as a view prediction.
- Reframe: 1080×1920; face/active-speaker tracking beats centre crop; widen or cut
  to B-roll when the speaker references something off-frame.
