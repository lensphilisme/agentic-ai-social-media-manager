# she.explained — reusable video template

A standalone template for **neon-anatomy explainer videos about women's
bodies**: deep maroon-black canvas with drifting pink bokeh, glowing pink
HER vs periwinkle HIM neon line-art, gold stat badges, phrase-chunk captions
at the TOP of frame, ~3.5s hard-cut scenes on a clock independent from the
caption changes, fast female VO (~160 WPM), a music bed that never drops,
zero SFX, and a validation-thesis closer. Distilled frame-by-frame from all
6 reels of [@she.explained](https://www.instagram.com/she.explained)
(`../../she-explained-study/GRAMMAR.md`) and proven by the example build
"Why can she smell what you can't?" (46s, `example_build/`).

## The 6 laws (the whole style in one paragraph)

1. **The question is the hook, and it's always about HER body.**
   "Why [body paradox]?" Frame 1 already shows the paradox visual (HER vs
   HIM, or the impossible thing). No title card, no logo sting — the first
   caption chunk IS the hook.
2. **Negate before you explain.** Within the first 5 seconds the VO rules
   out the obvious answer ("It's not X"). The negation is always
   visualized: crossed-out icons, dimmed organs.
3. **One thesis object per video, escalated.** Each video picks ONE everyday
   object as its metaphor engine and returns to it 3+ times, each time
   loaded with more meaning. The closer re-stages the thesis object.
4. **Numbers are jewelry.** Every stat arrives in a gold/amber rounded badge
   or pill — never as plain text. Badges pop on the beat the number is
   spoken.
5. **Validation is the payoff.** The final beat reframes mechanism into
   self-validation aimed at the viewer ("you're not dramatic", "she's not
   being dramatic about the milk"). Mechanism explains; the thesis absolves.
6. **The bed never drops and nothing startles.** Continuous airy music bed
   (no >15 dB drops), zero isolated SFX hits, no flash cuts. Motion is
   smooth glow/pulse work, never slam/impact.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) and `script_example.py` demonstrate the
**GRAMMAR, not a fixed show to replay**. Every new video gets **fresh
visuals designed for its own content** — same laws, new drawings. The
example's thesis object is a flower because the example is about smell;
your video about pain, cold, or the heart needs its OWN object (knob,
house, bathtub, spare tyre...) with 3+ stagings of its own. Reusing the
example's exact motif sequence for a different video is a failure, even if
the grammar is correct. (Lesson banked 2026-10-31 on the sermon-minimal
template: the first "Fourteen Years" build replayed the compounding video's
motifs beat-for-beat and was rejected; the rebuild with story-specific
visuals was the keeper.)

## Making a new video (6 steps)

1. **Pick a HER-body question** with a validation thesis. Generic wellness
   trivia without an identity payoff underperforms (their dizzy reel did
   50x worse than the top — same grammar, no soul).
2. **Write the script** as short sentences, ~150–170 words per 60s
   (~160 WPM, second-person). Spine: hook question → "it's not X"
   negation → 4–6 mechanism beats (one thesis-object metaphor + one gold
   stat badge each) → proof → validation thesis closer (cold end, no
   "Follow" — the top performers end on the thesis).
3. **Synthesize the VO** (female voice), one file, e.g. `vo.wav`.
4. **Word timings:** faster-whisper with `word_timestamps=True` →
   `words.json` (`[{"w","s","e"}]`). Timings are used ONLY for chunk
   boundaries — never per-word display.
5. **Write `script_myvideo.py`**: copy `script_example.py`; rewrite the
   `film.caption(...)` calls (the template asserts your word ranges match
   whisper 1:1 and auto-breaks lines to ≤860px at 72px Inter); draw FRESH
   visuals with the `film.neon_*` / `film.glow_dot` primitives; compose
   scenes from the motif builders below; hard-cut scenes with `film.cut`;
   `film.build(...)`.
6. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4`
   (clear `renders/work-*` before re-rendering an edited HTML).
   Mux VO + airy bed at ~−24 dB under VO (zero SFX); film grain at mux
   (`noise=alls=6:allf=t`); target −16 LUFS.

## Visual script (mandatory — write this before any build code)

Every visual must earn its frame: each element on screen must directly
visualize the content of the frame it is in (the words being spoken, the
idea, the feeling). Decorative shapes that don't serve the content are
trash — the grammar is not a license to decorate.

Before writing `script_myvideo.py`, write `VISUAL_SCRIPT.md`: a shot-by-shot
plan covering the entire video:

- timestamp → what's on screen → what content it visualizes → why this
  visual and not another
- one row per beat; no beat without a content justification

Frame verification is done AGAINST this script: a frame passes only if it
shows what the script says AND the visual serves the content — "it renders"
is not a pass. Take time as if someone drew it by hand: fewer, better-chosen
visuals beat more decoration. (User rule, 2026-10-31: the tally marks worked
because they WERE the content — seven strokes for seven years. Random
circles did not.)

### Frame-design first, no guessing (user rule, 2026-10-31)

The viewport is fixed (1080x1920) — design px by px. The workflow is SKETCH
then ANIMATE: design every keyframe as a still FIRST (`FRAMES.md`: exact px
positions of every element, what it looks like, what content it serves),
then compile the approved stills into motion. Every visual in the script
must be described COMPLETELY — the builder executes the spec and NEVER
guesses what to draw. If the script leaves a visual undescribed, the script
is unfinished.

### Engine economics (user rule, 2026-10-31)

Burn tokens building the ENGINE once so every future video costs almost
nothing: the engine carries the style (primitives, caption systems,
transitions, timing), each video is just a design spec with UNIQUE visuals.
Invest in the motif/primitive library, the caption engine, the transition
kit — that work pays off on every video after. Never cheap out on the
engine to save a video.

**Do this step with the visual-design skill**
(`~/workspace/custom-skills/visual-design/SKILL.md`): the metaphor ladder,
thesis object, escalation, and negation visuals are how a script line becomes
an image. For timing and easing choices in the build, read
`~/workspace/custom-skills/animation-principles/SKILL.md` (12 principles as
seek-safe GSAP, easing-as-meaning, genre overshoot rules, timing cheat sheet).

## Motif builders (`motifs.py`, all return SVG + emit timeline JS)

| Builder | What it does | Recipe |
|---|---|---|
| `m_her_him_duet` | Pink HER + blue HIM neon line-art, gold HER/HIM micro-labels; fade/scale in together; the "losing" side dims on cue | #55 semantic dual-code |
| `m_thesis_object` | Stages ANY svg as the thesis object: pop-in, slow rotate/pulse, scent/spark particles on activation. The drawing is yours — this is only the staging | #75 keyword-metaphor bloom |
| `m_stat_badge` | Gold pill (dark fill, 3px amber border), pop scale 0.8→1.0 on the spoken number | #97 stat-badge reveals |
| `m_gold_label` | ALL-CAPS letterspaced gold micro-label + optional leader line; fade in only | (caption system kin #58) |
| `m_cross_section` | Macro zoom disc: gold rim, pink volume, inner detail; slow 1.0→1.15 push-in over the beat | #64 compound-vis kin |
| `m_icon_grid` | Rows of neon dots as diegetic dataviz; staggered pop-in left→right, one turns gold | #68 metaphor-chart fusion |
| `m_negation` | Wrong-answer icon, red-pink X draws over it, whole thing dims to 30% | #87 VO-icon substitution |
| `m_brand_figure` | Pixel-grid HER + magnifier-with-gold-knob mark; gentle float, needle flick. Closer only | #119 gold closer lockup |

Helpers: `film.caption` (chunk + exactly 1 bold-white keyword, hard cut),
`film.close_scene`, `film.cut` / `film.fade`, `film.neon_layers` /
`film.neon_circle` / `film.neon_draw` (baked 3-layer glow, no live filters),
`film.glow_dot`, `film.stat_badge`, `film.gold_label`, `film.js` (escape hatch).
Background bokeh is automatic and seeded (always-on slow drift).

## Layout rules (measured, don't guess)

- Canvas 1080×1920. **Caption zone y240–420, TOP of frame**, 72px Inter,
  2–6 word chunks, hard-cut every ~1.5–2.2s, exactly 1 bold-white keyword
  per chunk, carriers dim `#8E7F88`. Never karaoke, never per-word.
- Hero scene zone y500–1500. Motifs stay clear of the caption zone;
  **nothing meaningful below y1500** (IG UI safe); top 0–240 always empty.
- Scene changes and caption changes are TWO INDEPENDENT clocks (both hard
  cuts). Scene ~3.5s; captions follow VO phrasing.
- Colors: `BG #14070E`, `PINK_CORE #FF97C0` (HER), `PINK_HALO #CA6688`,
  `BLUE_CORE #A9BBE5` (HIM), `GOLD #F9BB0F` (badges/labels/thesis accents
  ONLY), `CAP_DIM #8E7F88`, `BOKEH #5A2438` @ low alpha.
- Glow is baked as layered strokes at build time. NO live SVG filters —
  film grain goes in at the ffmpeg mux step.
- Closer: thesis reframe held on the re-staged thesis object (Variant A,
  no "Follow" — correlates with their top performers). `hold_until` on the
  final caption keeps the thesis line up through the hold.

## Files

- `template.py` — the engine (Film class, chunk captions, bokeh, neon/gold
  primitives, build)
- `motifs.py` — the 8 motif builders
- `script_example.py` — full declarative example (the smell video; ONE
  example composition, not the fixed order)
- `example_words.json` / `example_build/` — example inputs/outputs
  (index.html, gsap.min.js, Inter Regular/Bold OFL)
- `../../_shared/` — gsap.min.js (Inter lives in this template dir)

## Provenance

- Grammar: `../../she-explained-study/GRAMMAR.md` (6/6 reels, frames @3fps
  + keyframes, librosa audio, faster-whisper timings, 2026-10-31)
- First build: this template's `example_build/` ("Why can she smell what
  you can't?", 46s)
- Template verification: canonical timeline diff = **zero structural
  difference**; `hyperframes check` 0 errors; 3 snapshots frame-inspected
  (hook / mid-mechanism / closer).
