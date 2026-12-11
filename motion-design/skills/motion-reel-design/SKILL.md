---
name: motion-reel-design
description: "Use when the user asks for a motion-graphics video, Instagram/TikTok reel, kinetic-typography video, animated short, animated ad, or promo video from a script or audio. Also use when the user sends reference reels to study for design."
version: 2.0
license: MIT
---

# Motion Reel Design

The design authority for scroll-stopping kinetic-typography reels and
motion-graphics shorts. Distilled from 20 Instagram reference reels studied
Oct 2026 (all code-built — Claude Code + HyperFrames/Remotion, no After
Effects) and 16 open-source motion skills (greensock/gsap-skills,
iart-ai org, Barty-Bart, charlie947, lottiefiles, PHANTOMTONYT, ANVEAI).
Every rule below exists because a real draft failed without it.

## When to use

- User asks for a reel, short, promo, kinetic-typography video, animated ad,
  or motion-graphics video from a script or audio.
- User sends reference reels to study: split each into MOVES (video → pace,
  scene changes, the one idea) vs LOOK (still → colors, fonts, feel). Take the
  pace, the scene changes and the one idea — leave its logo, copy, colors and
  characters behind. Five-line breakdown: Pace / Change / Type / Colour / the
  one idea. Then map to a mode below, or name a new one.

## The 11 style modes — pick one before designing

**A. Ad-punch** (default for hype/promo/motivational). Full-bleed saturated
backgrounds changing per story section (lime, cream, blush pink, black).
Near-black extra-bold condensed type (Anton-class), tight tracking, hero words
at 40–60% of frame height, massive negative space. Every entrance = elastic
scale pop with overshoot + faked motion blur (scaleX smear + ghost layer),
whole words as a unit. Hand-drawn highlighter swash under punch words.
Ruthless palette discipline: black + ONE saturated accent per scene. Hard cuts
every 1–2s, no dissolves. Playful 3D mascot/character accents optional.
*Dark variants:* near-black bg, warm-white glowing type, outline/stroke-only
type treatments alternating with solid, glow as the depth device instead of 3D,
HUD chrome (mono micro-labels, segmented progress bars, technical grids),
neon laser-beam wipe transitions, prompt-editor text-selection highlights.

**B. Voxel tutorial** (explainers, step-by-steps). A full 3D voxel/Minecraft
world is the star (terrain, character, particles, drifting camera). Text is
small wayfinding headlines (8–12% frame height, medium-bold rounded sans,
sentence case) with ONE flat accent word per beat. Pixel/blocky display font
for numbers. Pastel hue-per-beat backgrounds with subtle checkerboard texture
+ vignette. Frosted-glass cards tilted in 3D. Clean pops, NO motion blur.
3–4s beats, calm friendly energy.

**C. Cinematic anime** (brand films, mood pieces). Full-frame painterly 2D
illustration animation. Serif white captions on black letterbox bars — text
labels, never the visual. Dramatic color lighting (orange/blue chiaroscuro) as
the primary design device. Slow pacing, camera drift. No type beats.

**D. Full-3D kinetic type** (lyric videos, data drops). True extruded/beveled
3D letterforms ARE the set. Fisheye-distorted 3D grid room as stage.
Continuous camera FLIGHT instead of cuts. Beat-synced word hits (~1/sec) with
sparkle bursts. Pixel-font stat pills, laser scan lines, 3D infographic props
(gauges, bar charts).

**E. Warm editorial serif** (premium calm, fashion/editorial). Classic serif
as the design voice (sentence case + accent caps). Thin draw-on line art —
arcs/circles sketching themselves around words (DrawSVG). Editing-timeline bar
metaphor. Warm beige/terracotta palette. Slow 3–4s meditative pacing. Soft
fades only.

**F. Dark signal minimalism** (tech brand films, fintech). Near-black void.
One glowing node emitting thin waveform/signal lines that undulate, branch,
and connect to line-art icons. Tiny glowing lowercase text bracketed by `< >`
on a scan line. Blur-to-sharp logo reveals (logo emerges from an out-of-focus
glow blob). Dotted-arc flight paths on duotone maps (MotionPath). Slow,
premium, quiet.

**G. Explainer anatomy** (SaaS explainers). Persistent section tabs
(Intro → Problem → Use Case → Call to Action) highlighting in sync with
playback — the structure IS the design. Rounded tab pills with active state
(black tab + glowing vertical line). Ring collages of thumbnails per section.
Calm 3–4s sections.

**H. Soft UI-card explainer** (friendly product). Pastel blobs behind rounded
white UI cards with soft shadows. Giant italic serif type-sweep flying across
the frame with motion blur — doubles as the transition device. Map graphics
(route lines, time badges). Bright, upbeat, 2–3s beats.

**I. Warm clay 3D story explainer.** Clay-style 3D desk tableaux with a cute
block character that *presents* each screen. Black pill "prompt bubbles" as a
recurring narrative device. Workflow visualized as fanned paper stacks
(RESEARCH → SCRIPT with check badges). Warm paper-cream palette (tan → cream →
brown), never full-bleed saturated. Orange keyword underlines instead of
highlighter swashes. 2–3s beats, medium energy, warm/friendly/playful.

**J. Monochrome step tutorial.** Numbered-step system: white numeral on a
black square + condensed bold all-caps headlines with keyword color-blocking
in ONE accent (red). Full-screen color wipes between steps (not hard cuts).
Cartoon app-window mockups with an animated cursor pointer as the interaction
metaphor. Persistent avatar sticker as brand chrome. Brisk 1.5–2s beats.

**K. Minimalist law-sermon** (faith/mindset explainers, premium calm).
Near-black `#0A0C0E`, ultra-thin (2–4px) champagne-gold `#E9D189` / white
line-art, 95% negative space, top 25% of frame always empty. ONE motif per
scene in the y 25–70% band: drawn ON with a glow dot riding the stroke tip
(dashoffset + per-frame baked dot positions — seek-safe, no MotionPathPlugin),
decelerating into rest; data-viz metaphors (bars, node trees doubling
1→2→4→8, staircases, exponential curves, scatter-to-order dot morphs).
Captions are word-timed KARAOKE (not subtitles): 52px Poppins, words start
dark gray `#3D3D3D`, flip to light gray on their spoken beat with a brief
flare, 1–2 takeaway words ignite to bold white and stay lit — keywords are
bold from the start but dark until their beat. ~50% of runtime is deliberate
stillness; the karaoke is the only motion during holds. Physics easing only:
gravity ease-in for falls, sine.inOut for draws, linear for orbits — zero
bounce/overshoot in the entire grammar. Exits: fade-through-black (0.8–1.2s)
or in-place morphs; zero hard cuts. Audio: VO is everything (~158 WPM brisk
sermon cadence, short punchy sentences); arrhythmic ambient pad 25–35dB under
VO; ≤2 sub-bass accents per 150s at thesis pivots, placed in VO pauses.
Full spec: `~/workspace/motion-reels/study-reel/PERFECT_GRAMMAR.md`.
Proven build: `~/workspace/motion-reels/compounding/` (39s, "The Law of
Compounding"). Caption fade-out tween must START at (tout − duration), never
at tout, or contiguous captions ghost. Motifs stay above y≈1340 so the
caption block (center y=1440) never collides.

**L. Black-canvas explainer** (Anything2Explainer grammar —
Vincentwei1021/anything2explainer, PolyForm Noncommercial 1.0.0:
noncommercial use is free; commercial use of the toolkit needs the
author's prior authorization). Black canvas (dot-field wave default, or
star-field + fog), white line graphics + purple accent (`#6630F8`),
heavy black type, 44px subtitles with black outline (scale to the
1080×1920 frame), chapter progress bar, top capsule HUD.
Narration-first: the script is locked before any build; TTS path is real
here — Kokoro is already installed (`~/workspace/.venv-studio`,
verified working Nov 10, 2026), English voice ~2.3 words/sec
(~125 words/min). Shots are grouped by visual unit, not by sentence;
a single shot is ≥120 frames; continuous action + a 30–45 frame settle
after landing. NEVER add floating/breathing to a still object to fake
motion; no camera move during the settle. One hero per shot (≥170px, or
big text ≥96px) with the light following the hero; glitch entrance ≤1
per shot, only for the core term; three-round light sweep ≤2 per whole
film, only for the core concept's first appearance. Chapter boundaries
need a handoff (hook at the end of one chapter, callback at the start
of the next). Facts must carry source URLs; one running example context
throughout. QC: longest still ≤3s, settle ≥30 frames.

## Brief first (before any code)

- One memorable sentence: what the viewer must remember after watching.
- Beats as 1–4 word punch phrases, one hero word marked per beat.
- Energy peak mapped to a colour flip or the biggest entrance in the piece.
- Ending lockup planned: hold 1–1.5s, match the opening frame so it loops.
- Hook variants: write 2–3 hook options, pick the strongest — never assume
  the first one.

## Reads sheet + static type (before any motion)

- Minimum readable holds: labels ≥0.8s on screen; sentences ≈0.3s/word once
  fully revealed.
- If the text won't fit the time, CUT WORDS — never speed up.
- Lock line-height (1.1–1.2 display), tracking (−1% to −3%), alignment and
  weight BEFORE animating anything. Motion cannot rescue bad type.
- Split granularity = energy dial: line splits read calm/premium; word splits
  read energetic; character splits read playful — reserve per-character for
  short strings only.

## Motion discipline

- One main direction of travel for the whole video. Exits set up entries:
  same axis, direction and speed — carry one object across the cut.
- No idle filler motion on text — hold still; at most one deliberate camera
  drift.
- Stillness before payoff: 0.3–0.75s of near-stillness right before the
  biggest hit. Silence makes the punch land.
- Three motion layers per beat — name the Hero, Support, and Texture move.
  Flat animation = a missing layer.
- Motion personality: pick ONE archetype per project (Playful / Premium /
  Corporate / Energetic) + 3 constants (signature easing, 3-duration palette,
  one entrance pattern). Apply to every beat.
- Banned-defaults list per video: write down what's forbidden (e.g.
  typewriter text, glow, bounce, gradient text, purple-to-blue backgrounds).
  Bans are as much a style as the allowed moves.
- Facts first: every number, name and quote on screen comes from the user's
  approved list. Never invent stats, prices or results.

## Non-negotiable rules

1. Keyword display type only — ~20–30% of script words ever on screen.
   ≤6 words per beat; split the beat if more.
2. Palette discipline — one bg + near-black/white type + ONE accent per
   scene; accent on ≤1 word per beat.
3. Entrances carry the energy. Punch modes: elastic overshoot + motion-blur
   smear, 0.18–0.35s ("snappier than you think"). Enters decelerate
   (`"expo.out"` / power2.out, 300–500ms, cubic-bezier(0.16,1,0.3,1)); exits
   accelerate (power2.in, 200–300ms); overshoot via `"back.out(1.7)"` or
   CustomBounce for real bounces. Never linear for spatial movement; never
   opacity-only for important changes.
4. Cuts land on the beat. Hard cuts default; colour flips on 2–3 key phrases;
   tempo map lands cuts on downbeats.
5. Hook: strongest visual + hook text on screen BY FRAME 1 — never fade up
   from black. First 2 seconds must hook.
6. Retention: one idea per video; open a loop in the first ~3s, close it last;
   pattern interrupt every 2–4s with UNEVEN intervals (a metronome reads as
   boredom; uneven cuts read as momentum). Punch-in 112% zoom is the cheapest
   interrupt. Scale the body, never the hook.
7. CTA closes it — largest type in the video.
8. Loop craft (for loopable shorts): match last frame to first; sentence
   loops that feed frame 0; 7–15s is the re-watch sweet spot.
9. Safe zones (9:16): center 900×1400 safe box; keep text clear of top ~120px,
   bottom ~320px, right ~120px (platform UI).
10. THE V1 GATE: if any snapshot shows small centred text on a plain
    background, it isn't done.
11. ENGINE ECONOMICS (user law, 2026-10-31 — applies to every style mode,
    the Excalidraw engines, and all bank styles, not just templates): burn
    tokens building the ENGINE once so each future video costs almost
    nothing. The engine carries the style (primitives, caption systems,
    transitions, timing); each video is just a design spec with UNIQUE
    visuals. Never cheap out on the engine to save a video.
12. FRAME-DESIGN FIRST, NO GUESSING (user law): viewport is fixed 1080x1920
    — design px by px. SKETCH then ANIMATE: every keyframe as a still first
    (FRAMES.md — exact px positions, what it looks like, what content it
    serves), then compile the approved stills into motion. Every visual
    described COMPLETELY; the builder executes, never guesses.
13. EVERY VISUAL EARNS ITS FRAME (user law): each element must directly
    visualize the content of its frame — decorative shapes are trash no
    matter how grammatical. Motifs are vocabulary, not a sequence: fresh
    visuals per video, never replay an example's motif sequence.
14. STEAL THE DESIGN, NEVER THE IDENTITY (user law): never put another
    account's watermark/brand on our videos. No watermark unless the user
    gives a brand name.

## Motion-language spec (per-project contract — iart-ai/motion-art-direction, MIT)

Write a one-page `MOTION-LANGUAGE.md` at storyboard time and enforce it pre-render. It locks: ONE easing family for ~90% of moves, ONE base timing unit (others as multiples), ONE transition family, ONE stagger rhythm, a motion-intensity budget (max travel px, scale range, overshoot %), and hold discipline (≥0.3s stillness between beats). Named personalities with exact numbers (Playful / Premium / Corporate / Energetic). End with a **consistency audit**: every shot checked against the spec — any "no" is a direction defect, not a craft preference. Map the lock to `tl.defaults({ ease, duration })` per project; the audit is a Python pass over the generated timeline code (each tween's ease ∈ the two locked curves, each duration a multiple of the base unit). Our template grammars are the house personalities; this spec makes them enforceable per video.

## Shared-element continuity (charlie947/motion-graphics-skills, MIT)

The premium detail: **it is one object changing shape, never a fade from one thing to another.** The title travels from card to title bar — it moves, it is never duplicated. A dashed ghost of the closed card stays at the origin (0.28 opacity `tl.set` clone) so the eye sees where the player came from. Contents fade in only once the shell is past halfway. Corner brackets snap around the chosen tile BEFORE it moves ("the brackets say 'this one' before anything moves"). Build: single element repositioned between absolute keyframes (never duplicate+crossfade); bracket snap = 4 corner `fromTo` tweens 0–0.9s. All precomputed, all seek-safe.

## Technique library (steal freely)

- Type afterimages: echo-outline ghost repeats, or a persistent motion-blur
  ghost left attached to a word as a design element.
- Timeline chrome: running timecode, corner brackets, chapter numbers,
  section labels, codec metadata ("1920x1080 · 60fps") as frame furniture.
- Highlighter swash / text-editor selection blocks / orange keyword
  underlines.
- Blur-to-sharp reveals; terminal-prompt opener (`> _` + glowing block
  cursor); ScrambleText glitch reveals (`scrambleText: { text, chars: "01" }`).
- Meta-code framing: filename captions, numbered chapters, filmstrip
  self-reference with geometric frames.
- Giant italic serif type-sweep as a transition device.
- Synced section-tab wayfinding (mode G).
- Waveform line narrative: one glowing line undulating/branching to icons
  (mode F).
- Rewind beats: scanline texture + rewind glyph + resetting number counter
  as a storytelling device.
- Prompt bubbles (black pill) as a recurring narrative device; paper-stack
  workflow cards (mode I).
- Step-number system: white numeral on black square + single-accent colour
  wipes (mode J).
- Emoji-bearing pill captions; persistent avatar sticker as brand chrome.
- Count-ups for numbers; punch-in 112% zoom; colour flips on key phrases.
- DrawSVG stroke-draw (`drawSVG: "0% 100%"`) for line art and waveforms.
- MorphSVG icon/logo morphs as a transition device.
- MotionPath route animation (`motionPath: { path, align, alignOrigin }`).
- Depth minimum: every piece needs parallax layers, soft shadows, glow, or
  true 3D. No depth cue = the failure mode. Never ship it.
- **Every visual must earn its frame.** Each element on screen must directly
  visualize the content of the frame it is in — the words, the idea, the
  feeling. Decorative shapes that don't serve the content are trash, no
  matter how well they follow the grammar. (User rejection 2026-10-31:
  tally marks worked because they WERE the content — seven strokes for
  seven years. Random circles did not.)
- **Visual script before build code.** Every video gets a shot-by-shot
  `VISUAL_SCRIPT.md` first: timestamp → what's on screen → what content it
  visualizes → why this visual. No beat without a content justification.
  Frame verification is done AGAINST the script — "it renders" is not a
  pass. Take time as if someone drew it by hand.
- **Stop-scroll gate BEFORE the visual script.** The `stop-scroll` skill runs
  first: 6 hook variations from the subject's own content (opening + contrast,
  no questions), one chosen with a one-line why, retention beats marked on the
  timeline (pattern interrupts every 5–8s, payoff at 70–80%). The chosen hook
  IS shot 1. No storyboard starts before this gate — the studio doesn't guess.
  (Distilled 2026-11-01 from charlie947/social-media-skills + taste-skill.)
- Affirmation-reel devices (banked 2026-10-31, #107–#145): white-breath
  beat (#107, tinted-white hold carrying the caption); caption-carry
  flash cut (#121, captions on an independent layer above scenes);
  whip-blur wipe (#115); turn-card pivot (#125, visual→typographic flip);
  emphasis-bloom (#111, lens-flare swell on the spoken word);
  desire-hologram (#113, wireframe future over photo); prop-anchor
  (#114, persistent edge prop + macro closer); portal-window stage
  (#127); card-stage float (#133); quoted-keyword comment ender (#120);
  caption hue-follow (#142).

## GSAP build patterns (HyperFrames renders GSAP timelines)

- Text engine: `SplitText.create(el, { type: "words, chars" })` → animate
  `split.words` / `split.chars`. `mask: "words"` for overflow-clip reveals.
  `autoSplit: true` + `onSplit(self) { return tween }`, or split after
  `document.fonts.ready`. Never home-roll span splitting. Avoid
  `text-wrap: balance`; set `font-kerning: none` on char splits.
- `autoAlpha` instead of `opacity` everywhere — invisible elements must not
  block clicks.
- Compositor-only animation: `x/y/scale/rotation` — never width/height/
  top/left/margin/padding. `will-change: transform` on animating elements
  only. `gsap.quickTo()` for continuous camera drift. Kill/pause off-screen
  tweens.
- Timeline grammar: one label per beat (`tl.addLabel("hook", 0)`); position
  params `"<"`, `"-=0.2"`, `"label+=0.3"`; nested per-beat child timelines;
  `defaults` in the constructor; `immediateRender: false` on stacked
  `from()`/`fromTo()` on the same property; `overwrite: "auto"`.
- Easing strings: `"expo.out"` / `"power2.out"` enters, `"power2.in"` exits,
  `"back.out(1.7)"` overshoot, `"elastic.out(1, 0.3)"`. CustomEase for custom
  beziers. `clearProps` to hand styles back to CSS after a tween.
- Staggers: lines 60–100ms / words 40–70ms / chars 20–40ms; total stagger
  always <500ms; cap the whole reveal at ~800ms.
- `gsap.utils`: mapRange, interpolate, snap, distribute, wrapYoyo,
  `"random(-100,100,5)"` — the math toolkit for data-driven motion.
- GSDevTools.create({ animation: tl }) — dev-only timeline scrubber for
  debugging; debug before polish, never shipped.

## Sound (measured, not felt)

- Build a cue list from the timeline first. Real CC0 recordings only — never
  synthesize SFX in code. Licence-check every sound at use time; write
  CREDITS.txt.
- Cue map: movement/scene-cut → whoosh placed 2 frames EARLY; appear → pop;
  build-up → riser ending ON the next hit; reveal → impact (the loudest).
- Verify the beat grid against actual kick drums (librosa); shift if off-beat.
  Pace to speech, not music — one change per spoken beat, 0.4–1.2s apart.
- Mix priority: voiceover > SFX > music. Music −12dB under SFX, ducks 8–12dB
  under VO. Target −16 LUFS / true peak <−4 dBFS, measured on the exported
  MP4 (ebur128).
- Hand the user the 5 riskiest timestamps to check with headphones.

## Build pipeline (HyperFrames)

1. Brief → beats (1.5–2.5s punch / 3–4s calm), each with punch phrase, bg,
   accent word, entrance, per the chosen mode.
2. Audio (when provided): Whisper → word timings → snap each beat's entrance
   to the actual spoken emphasis words. No audio → steady beat grid at
   ~120 BPM feel (500ms beat / 250ms eighth grid).
3. Audio bed: precompute the amplitude envelope offline (FFmpeg/numpy) and
   drive visuals as a pure function of frame — never realtime analysis.
4. Composition: 1080×1920, 30fps.
   `npx hyperframes init <name> --resolution portrait --non-interactive`.
   Single paused GSAP root timeline registered on `window.__timelines` —
   REQUIRED for deterministic rendering. Vendor GSAP + fonts locally
   (@font-face); no CDN at render time. `data-*` timing attributes per the
   HyperFrames contract.
5. Render (this VM): `export TMPDIR=$HOME/workspace/motion-reels/.tmp`, then
   `npx hyperframes render -f 30 -o renders/<name>.mp4 --frames-cache-dir
   $HOME/workspace/motion-reels/.tmp/frames-cache` (mkdir -p both first).
   /tmp is a 512MB tmpfs — renders refuse without the redirect. Node 22+ and
   FFmpeg are present.
6. Deliverables: the MP4 + a baked poster frame as thumbnail + a ready-to-post
   caption.

## Verification gate — never skip

- `npm run check`: 0 errors. A/V sync check FAILS the render if a cut misses
  the beat; layout audit: no text colliding with text or sitting on objects.
- ffprobe: 1080×1920, 30fps, sane duration/size.
- 3-frame check minimum (hook / mid / loop-seam); extract ≥8 frames across the
  timeline and READ THEM AS IMAGES.
- Per frame: (a) bg follows the mode's palette? (b) layout varies beat to
  beat? (c) depth cue present? (d) entrance energy felt from the still?
  (e) reads-sheet holds met? (f) safe zones respected? (g) V1 gate passed?
- Failure modes (symptom → fix): slideshow → vary moves; captions-not-design
  → size words to frame width, not font size; messy → one phrase, one hero;
  off-beat → use transcript times, land 2–3 frames early; clipped →
  line-height 0.92–1.0; flat/cheap → add secondary + ambient layers;
  robotic → add arcs, anticipation (60–120ms counter-dip), follow-through;
  stiff → ease-out; floaty → cut duration 30%.
- Max 3 render iterations (~15–20 min each) — make fixes count. Never report
  success on a build report alone; only on inspected frames.

## Genre grammars (mega-study, 263 reels / 14 categories, 2026-10-31)

Modes A–J above are starting points. When the brief names a mood below, use
its grammar INSTEAD of improvising — each row is measured from real reels.
Full findings: `~/workspace/motion-reels/mega-study/MEGA_BRIEF.md`.
Per-reel notes: `~/workspace/motion-reels/mega-study/notes/<category>/`.

**How to apply a row:** take its palette + the ONE edit grammar + hero effect
+ audio rules + pacing. Steal ≤3 techniques from the vocabulary. Never mix
grammars within one video.

- **KINETIC-TYPE** (hype edits): near-black + cream + 1 volt accent. Grammar:
  word-onset hard cuts/cascades. Hero: VARIABLE-FONT-MORPH (`wght`/`wdth`
  axes, 6–10Hz from audio envelope) or OUTLINE-FILL-DUEL (hollow scale-pop vs
  solid y-rise on VO onsets). Audio: VO drives; SFX on emphasis words.
  1–3 hits/s. Runners-up: GLITCH-SLICE, INVERSION-BEAT, PORTRAIT-KNOCKOUT.
- **CINEMATIC-SAD** (emotional film): warm amber `#602000`-fam = memory,
  cold teal `#002020`-fam = present. Grammar: slow dissolves / one-shot
  drift. Hero: EMOTIONAL-GRADE-CODE shift on the turn (0.6s filter crossfade).
  Audio: 41–75wpm intimate VO; SILENCE is the primary SFX; piano/strings bed.
  0.05–0.3 cuts/s; 5–15s holds. Type performs (outline captions) or vanishes
  entirely — never wallpaper. Also: DOUBLE-EXPOSURE-MEMORY (screen blend,
  0→0.45→0 over 3–4s on vocal swells). Closing device: NEGATION-FLIP —
  restate the closing line negated ("SO HE DOES." → "SO HE DOESN'T.");
  the contradiction IS the payoff, no SFX, text replaces itself.
  Dream/memory grade: FOCAL-BAND GRADE (#82) — persistent tilt-shift band
  with bokeh falloff, never resolving; slow y-drift of the band.
- **LUXURY-MINIMAL** (premium product): ≤4 hues; champagne `#C9A24A`,
  warm browns, white voids. Grammar: blur-as-cut / slow push. Hero:
  STREAK-AS-CAMERA (2–3px streak, `sine.inOut` 8–10s — `sine.inOut` reads
  physical dolly = expensive; `power3.out` reads digital = cheap) or
  SERIF-WIDE-HOLD (letterspaced serif, 6–8s hold; the hold IS the luxury).
  Audio: 15/16 have NO VO; NO whooshes/hits/foley — restraint is the signal;
  60–136 BPM dark beds at RMS 0.02–0.16. 0.04–0.3 cuts/s.
- **COMEDY-MEME**: native-meme color tiers (blue/white setup, red punchline).
  Grammar: setup → hold → punchline. Hero: ROAST-CUT (setup 2.5–3× too long
  → 0.35s dead air → red ALL-CAPS `scale 1.4→1` + scratch SFX). Audio:
  measured pauses 0.32–0.5s between joke beats; BEAT-DROP-HOLD (freeze 0.6s
  pre-drop, gag on downbeat). Time comedy with a stopwatch.
- **HORROR-GLITCH**: black + blood red + signal white. Grammar: flicker /
  signal-loss cuts. Hero: RGB-BAND TEAR (vertical slices, ±x, hold 1–3
  frames) or the HIT itself. Audio: drone beds; 3–4s near-silence (RMS<0.01)
  before the hit — quiet-quiet-HIT. Also: CRT-DECAY STACK (scanlines +
  chromatic clones + animated feTurbulence, zero assets).
- **CGI-3D** (product/cinematic): one-hue worlds + rim-light separation.
  Grammar: ONE slow camera move, whole runtime (push/orbit/track, single
  ease); the EDIT carries excitement (hard cuts on beats). Hero:
  LIGHT-TUNNEL-REFLECT (5 screen-blend streak divs masked to product) or
  INGREDIENT-TORNADO (30–50 divs on elliptical MotionPaths). Audio: 99–161
  BPM; drops land on hero beats. Remember: light behavior > geometry — fake
  it with gradients + blend modes.
- **WHITEBOARD-EXPLAINER**: white/black + 1–2 accents. Grammar: continuous
  draw, zero cuts. Hero: DRAW-AHEAD STAGGER (icon draws 2–4s BEFORE the word;
  fill/label pops on it). Audio: VO drives everything — build a word→draw
  map from Whisper timestamps; light or no music. Transitions: ERASE-AS
  (hand erases, draws next). Scene anchors: STAT-NUMERAL at 40% frame.
- **LOGO-STINGS** (openers/closers): brand palette, disciplined. Grammar:
  tease→reveal→hold→resolve; hit at 30–60% runtime; end-frame holds 1.5–3s
  or fades to black. Hero: FLASH-BORN LOGO (reveal inside the hit flash;
  logo "arrives") or PHASE-INVERT IDENT (polarity flip IS the hit + zap).
  Audio: whoosh-hit-tail OR hard silence — 4/20 resolve in silence, which
  hits harder than tails. Fuse device: PARTICLE-CONVERGENCE WHOOSH.
- **LYRIC-SYNC** (transfers to VO builds): vocal→type, beat→background —
  never both on one grid. Sync tolerance: words ON onset ±200ms; the
  "dreamy lag" school runs +0.3–0.8s late AS STYLE; nothing leads. Hero:
  SEMANTIC-TYPE-MORPH (keyword style from meaning: gold=pride,
  mirrored=power) or TWO-STAGE-GLOW-UP (dim in, glow +0.5s — beats
  BLUR-RESOLVE for sad/serious VO). Implement the 20–30% keyword rule with
  KEYWORD-TRACK + SUBTITLE-STRIP (big keywords on onsets, small strip
  carries the sentence). Object-level cousin: KEYWORD-METAPHOR BLOOM (#75)
  — a visual pun blooms on the keyword (eye→flower on "send"), one per
  video, never two.
- **SPORTS-HYPE**: black/white + team color; red `#ff2020` = exactly ONE
  confession word, white = resolve. Grammar: EDIT-drops (interview
  tone→game audio, critics→training — only ~5/22 are true bass drops).
  Hero: DROP-FLIP (10s build → 0.2s silence → hit + letterbox→fullbleed +
  grade shift) or RAMP-TO-BEAT + IMPACT-FLASH (40%→100% speed on downbeat
  + 2-frame white flash). Audio: 2-frame flashes land on onset hits.
  Median 0.3 cuts/s — ramps carry energy, not cuts. Also: VO-WORD CHAPTER
  CARDS (timestamped nouns slam as 160px serif).
- **FOOD**: warm ambers/reds/creams. Grammar: beat-cut montage (cuts ≤60ms
  on beats, ~68 BPM measured) OR one-take process. Hero: the money shot
  (pull/steam/sizzle). Audio: ASMR foley LOUD under the bed (sizzle,
  thumps, taps — 9/16) — the foley IS the signature. VO: VO-KEYWORD
  CAPTIONS (one neon word per emphasis beat, `#DFFF00` on `#0A0A0C`).
  Draw-on: EDIBLE (sauce letters; template = dash draw timed to a pour).
  Camera: FIXED-VESSEL JUMP-CUT (locked camera, steps accumulate).
- **TRAVEL-LIFESTYLE**: teal-orange / golden-hour grades. TWO grammars —
  pick one per video: (a) zero-cut one-shot (hyperlapse/drone; music drives
  SPEED not edits) or (b) beat-cut montage (1.3–2.5 cuts/s). Hero
  transitions: SCREEN-PORTAL (`scale 1→28` through a screen, 1.1s),
  PUSH-WIPE (slide from edge, direction = travel direction), FLASH-FRAME
  CUT (2–3 overexposed frames tinted to outgoing hue hide the cut). Text:
  diegetic > designed (Route 66 signs beat location titles).
- **TECH-UI**: dark-mode + neon accent. Grammar: micro-interaction
  choreography; log every interaction's duration+ease (easing IS the
  brand). Hero: RADIAL-BLOOM + POP-SFX-MAP (icons `back.out(1.8)` to
  orbit + one mapped pop per bloom) or HUE-FOLLOW (bg tweens to product
  hue per swap + price pill). Framing: NEON-FRAME-DRAW (dual-stroke glow
  frame). The cursor is a character — choreograph it. For chat/conversation
  stories: MESSAGE-THREAD TIMELINE (bubbles = beats, typing dots = 0.8s
  anticipation, #50).
- **ANIME-CARTOON**: semantic accents (blood red, hit yellow, alien
  lavender, speed pink). Grammar: hold → SINGLE-FRAME impact → hold;
  hold:burst 5:1–30:1. Hero: COLLAPSE-TO-POINT (1 black frame + tiny dot
  → expanding ring; anti-explosion > explosion) or WHITE-FLASH-BLACK-CUT
  (1 white + 1 black frame per scene change). Sound hits map 1:1 to
  impact frames; silence between is discipline. Speed trick: BODY-AS-
  STREAKS (replace character with directional streaks).
- **EDITORIAL-DATA** (user-drop 2026-10-30, financial/news explainers):  alternating black `#0A0A0C` / cream `#F5F1E6` polarity cards; red for
  negatives only. Grammar: INVERSION-BEAT as the whole video — hard cuts
  only, one stat + one chart + one headline per card, VO sentence = card
  boundary. Hero: none — the polarity rhythm IS the effect (restraint =
  confidence). Audio: neutral bed; card flips land on sentence starts.
  Proven: INVERSION-BEAT can carry an entire 123s reel as the ONLY
  transition (no accent needed — polarity carries meaning).
  6–9s per card. Charts draw on VO numbers: CANDLESTICK-DRAW (`scaleY`
  from baseline, 0.05s stagger), PARTICLE-MORPH DATAVIZ (dots assemble
  the chart, #56). Card-level variant: STAGE-POLARITY NEWS GRAMMAR (#90)
  — stage palette flips per sentence (white=setup, dark-green=consequence);
  the flip IS the story turn, strict alternation. Claim builds:
  CLAIM-PILL STACK (#89) — multi-part claims accumulate as persistent
  pills; value compression: STRIKE-SHRINK (#88) — thick diagonal strike
  replaces the value in-frame, soft hit at impact.
- **SERMON-MINIMAL** (mode K; faith/mindset, from 151s "Laws" reel studied
  frame-by-frame 2026-10-31): near-black + champagne gold + white, 5 colors
  total, 95% negative space. Grammar: 1–2s entry burst (stroke draw-on with
  leading glow dot, or staggered reveal) → pixel-frozen hold 1–7s → soft
  exit; ~50% stillness overall. Hero: the KARAOKE CAPTION — 52px Poppins
  (measured, not 68px), dark-gray→light-gray word flips on VO beats,
  keyword ignites bold-white on its exact beat; captions swap on sentence
  boundaries with ≤0.2s crossfade, never overlapping. Motion obeys physics
  (gravity ease-in, sine.inOut draws, linear orbits), zero bounce. Data-viz
  metaphors only: bars (T4), node-tree doubling (T5), staircases (T6),
  scatter-to-order morph (T7), exponential curve draw (T8). Audio: brisk
  VO (~158 WPM, short sentences + micro-pauses ≤0.68s); arrhythmic pad
  −25–35dB; ≤2 sub-bass pivots per 150s. 31 scenes @ avg 4.9s in the
  reference. Full spec: `~/workspace/motion-reels/study-reel/`
  `PERFECT_GRAMMAR.md`; 18-technique catalog in `techniques.md`.
- **AFFIRMATION-REEL** (@innertune.affirmations house style, 27 reels
  2026-10-31, 1.9M followers): 30–90s, calm second-person VO over
  AI illustrations changing per sentence/list-item. Grammar: hook by
  FRAME 1 (1–3 word caption + strongest visual, zero fade-ups); keyword
  captions only (~15–30% of VO, three engines — #108 center-italic
  word-swap, #130 phrase-card ladder, #134 blur-swipe chunks — never
  mixed); hard end on CTA lockup (25/27, no loops, no fade-outs).
  Growth mechanic: #120 QUOTED-KEYWORD COMMENT ENDER (`"HEAL"` as the
  video's largest type + benefit line). Layouts: #133 card-stage float
  or one-hue/duotone full-bleed. Breaths: #107 white-breath beat,
  #122 color-breath interlude. Audio: bed never drops (quiet_frac 0.0),
  ZERO SFX in 27/27, VO 85–194 WPM drives, beat grid ignored. Closers:
  #119 serif-gold CTA lockup, #136 full-runtime hook+CTA letterbox.
  Listicles: #109 chapter-numeral veil, #129 giant list-numeral scene.
  Formats: #112 prayer-scroll, #124 word-illustrated montage
  (~3 cuts/s), #118/#144 static-card zero-motion. Anti-format #145
  (found footage) underperforms — audience is trained on the grammar.
  Full: `~/workspace/motion-reels/innertune-harvest/HARVEST.md`;
  recipes #107–#145.

**Universal laws (re-confirmed across all 263):** one grammar per video;
one hero effect; ≤5 colors with semantic accents; hook by frame 1; holds
are a technique; end-frame discipline; sync tolerance is genre-defined
(≤60ms sizzle / ±200ms VO / +0.3–0.8s dreamy-lag / tenths for comedy);
the turn is always a sensory flip of something already on screen
(grade flip, polarity invert, letterbox→fullbleed) — never new content.

## Bang Motion explainer styles + kinetic typography (bangtutorial/bang-motion, MIT)

Source: bangtutorial/bang-motion. Its engine idea — one single
`index.html` of motion graphics — IS HyperFrames, which already exists
here; take only the styles and recipes below, not the engine. (The
mechanical anti-PPT check from this repo is already imported — see
References. The skill text is in Indonesian; the techniques below are
translated, not copied.)

- **Law #1 — video, not slides.** One short sentence + max one main
  object per scene; new information = a new visual response; lists
  become visuals, never three tiles; scenes must live; the camera
  moves to follow or reveal. Mechanical anti-PPT test: grep for
  `<section>` scenes toggled by opacity (≥3 = slide deck); one
  continuous visual thread (subject or world); max 2 text levels per
  scene; Ken Burns alone = PPT; transitions must vary.
- **Law #2 — deterministic.** Everything is a pure function of
  `tl.time()`; no `Date.now()`, no `Math.random()`.
- **Law #3 — style from theme, not starter.** A style brief comes
  FIRST: theme + 3 feeling words, palette from the brand with hex +
  source, display font with character, background-motion language, a
  signature move, background never static, never default dark.
- **Law #4 — living text, submissive background.** Sentence case
  500–600 weight, no automatic periods, keyword highlight optional,
  text pocket luminance ≤25% or ≥80%, background rich outside the
  pocket.
- **10 style directions:** dark cinematic, color-block poster, bright
  editorial, paper & print, retro/analog, brutal mono, cheerful pastel,
  dark luxury, flat pop with photo, grainy gradient.
- **5 explainer styles:** kartun (cartoon collage), jurnalisme (visual
  journalism), katalog (white catalog), sketsa (vintage sketch), aksi
  kontinu (continuous action). Explainer grammar: one scene = 3–5
  elements entering gradually per phrase; camera choreography
  (close-up → glide → zoom out); named entities must show their photo;
  the viewpoint must change.
- **Kinetic typography:** text IS the subject — split per word/letter,
  rhythm follows the audio, directional motion blur on text in and out.
- **Deliverable shape:** one `index.html`, autoplay, loop, no visible
  player, `?debug=1` scrub panel.
- **Verify visually** via snapshots / contact sheet — never a full
  render just for checking.

## Remotion motion grammar — techniques transferred to HyperFrames/GSAP (haidrrrry/claude-remotion-skill, MIT)

Source: haidrrrry/claude-remotion-skill. **Plain statement: Remotion is
NOT installed here and is NOT runnable on this VM.** Everything below
is technique transferred to HyperFrames/GSAP — the grammar, not the
runtime.

- **Never linear interpolation.** Every interpolation gets an easing
  curve; entrances prefer spring().
- **Entrances animate 2–3 properties together** (opacity + translateY +
  scale) — a lone fade is forbidden.
- **Stagger everything 3–6 frames.**
- **Exits exist and are faster than entrances** (~10 frames vs ~20).
- **Five-layer stack per scene** (background mesh → assets →
  graphics/type → color grade → grain + vignette) — never a flat solid
  background.
- **Every still image gets Ken Burns** (slow scale 1→1.08 + pan).
- **Idle elements breathe** with sin-wave micro-motion.
- **All timing derives from fps.**
- **ONE theme object** (colors, easings, spring presets, fonts) — never
  inline a hex or an easing.
- **Scene rhythm:** HIT → hold (15–20 still frames) → build → HIT.
  Something must move in the first 15 frames; never >90 frames without
  a new visual element.
- **Verification is mandatory:** render, extract frames, LOOK at them,
  fix, re-render.
- **Common failures:** emoji as icons (breaks the palette); shipping
  silent — never ship silent, source real CC0 SFX (standing rule here:
  never synthesize SFX in code); spacing bugs — em resolves against
  the parent font-size, use px.

## References (credited)

- Reels: damianodesu (Ditch + sound promo), showrov.studio, ashokreddyai,
  ai.withphil, learneditxion, wecreate, motionloved, elibrandow,
  anmoldoesmotion, shayancmc, jako.frames, stepan.straufvfx, sultanmotions,
  kreatively.ke, corammersmedia, cevox__, ghostless.ai, inzicreates.ai,
  innertune.affirmations (27 reels 2026-10-31 → AFFIRMATION-REEL grammar,
  recipes #107–#145).
- Skills: greensock/gsap-skills, iart-ai/motion-skills + iart-ai org packs
  (motion-design-skills, tiktok-video-skills, youtube-video-skills,
  javascript-animation-skills, explainer-video-skills, map-animation-skills),
  Barty-Bart/motion-graphics, charlie947/motion-graphics-skills,
  lottiefiles/motion-design-skill, PHANTOMTONYT/motion-design-skills,
  ANVEAI/motion-pack, fernandokaraka/remotion-motion-graphics-skill.
- Skill-repo harvest 2026-10-31 (19 repos, all MIT/CC0 — full report
  `~/workspace/skill-harvest/worker1-skill-repos.md`): iart-ai org
  (motion-design-skills: animation-principles, motion-art-direction,
  shot-composition, beat-sync-editing; kinetic-typography-skills;
  map-animation-skills; data-animation-skills; tiktok-video-skills),
  charlie947/motion-graphics-skills (16 motion-effects recipes, 9:16
  ffmpeg export), Barty-Bart/motion-graphics (sound-effects,
  object-separation, motion-broll), lottiefiles/motion-design-skill,
  Orkas-AI/Orkas-VideoStudio (video-craft production standard),
  bangtutorial/bang-motion (mechanical anti-PPT checks),
  tuzhechen2005/opus-video-skills (kinetic-reel: intent-keyed transitions,
  per-shot storyboard contract), fernandokaraka/remotion-motion-graphics-skill,
  frankxai/awesome-motion-design-agent-skills (CC0 discovery list).
  Dead ends: PHANTOMTONYT/motion-pack (404 — org renamed to
  motion-design-skills), tricklekit (no such repo), ANVEAI/motion-pack
  (empty skeleton). Imported: motion-language spec, intent-keyed
  transitions, seeded randomness, anti-PPT lint, ear-lead SFX, shared-element
  continuity, 12fps stutter, 1/3 rules, J/L-cuts, variable-font vocabulary.
- Skill-repo harvest 2026-11-11 (okaashish "7 Secret GitHub Repos"
  carousel — 6 repos folded, full report
  `~/workspace/skills-inbox/okaashish-20261111/FOLD_REPORT.md`):
  vox-explainer skill (CK42BB/vox-explainer-skill, MIT) — paper-collage
  documentary explainer pipeline, see
  `~/workspace/custom-skills/vox-explainer/SKILL.md`; paint-mv skill
  (lintsinghua/paint-mv-skills, MIT) — watercolor music videos, see
  `~/workspace/custom-skills/paint-mv/SKILL.md`; product-video skill
  (Vincentwei1021/video-shotcraft, Apache 2.0) — screenshot-to-cinematic
  product videos, see `~/workspace/custom-skills/product-video/SKILL.md`;
  Anything2Explainer (Vincentwei1021/anything2explainer, PolyForm
  Noncommercial 1.0.0) — black-canvas explainer grammar, mode L above;
  Bang Motion (bangtutorial/bang-motion, MIT) — 5 explainer styles +
  kinetic typography, section above; Claude Remotion Skill
  (haidrrrry/claude-remotion-skill, MIT) — motion grammar techniques
  only (Remotion not runnable here), section above.
