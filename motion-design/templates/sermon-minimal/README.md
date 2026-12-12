# sermon-minimal — reusable video template

A standalone template for **minimalist law-sermon videos**: near-black canvas,
thin champagne-gold/white line-art, stroke draw-ons with a leading glow dot,
word-timed karaoke captions, physics easing, ~50% deliberate stillness.
Distilled frame-by-frame from a 151s viral reference reel
(`../../study-reel/PERFECT_GRAMMAR.md`) and proven by
"The Law of Compounding" (39s, `../../compounding/`).

## The 5 laws (the whole style in one paragraph)

1. **One idea per scene, then stillness.** 1–2s entry burst → frozen hold
   (1–7s). ~50% of runtime is stillness; the karaoke caption is the only
   motion during holds.
2. **Stroke draw-on with a leading glow dot** is the signature entrance.
   Lines never fade/scale in. The dot decelerates (sine.inOut) into rest.
3. **Word-timed karaoke captions, never subtitles.** 52px Poppins; words go
   dark gray → light gray on their spoken beat (brief flare); 1–2 takeaway
   words ignite to **bold white** and stay lit. Keywords are bold from the
   start but dark until their beat.
4. **Motion obeys physics.** Gravity ease-in for falls, sine.inOut for
   draws, linear for orbits. Zero bounce/overshoot — ever.
5. **Restraint is the palette.** 95% empty black; 5 colors
   (`#0A0C0E`, `#FFFFFF`, `#E9D189`, `#3D3D3D`/`#B8B8B8` grays,
   `#F0E9C8` labels). Exits: fade-through-black or in-place morphs.
   Music 25–35dB under VO; ≤2 sub-bass accents per 150s at thesis pivots.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) and `script_example.py` are **examples of
the grammar, not a fixed show to replay**. Every new video gets **fresh
visuals designed for its own content** — same laws, new drawings. Reusing
the example's exact motif sequence for a different video is a failure, even
if the grammar is correct. (Lesson learned 2026-10-31: the first "Fourteen
Years" build replayed the compounding video's 7 motifs beat-for-beat and was
rejected; the rebuild with story-specific visuals — tally, swap, hourglass,
cracked heart, fork, daily ring, tablet — was the keeper.)

## Making a new video (5 steps)

1. **Write the script** as short punchy sentences. Note each sentence's
   word indices and 1–2 keyword takeaways.
2. **Synthesize the VO** (any TTS), one file, e.g. `vo.wav`.
3. **Word timings:** faster-whisper with `word_timestamps=True` →
   `words.json` (`[{"w","s","e"}]`).
4. **Write `script_myvideo.py`**: copy `script_example.py`; rewrite the
   `film.caption(...)` calls (the template asserts your word ranges match
   whisper 1:1 and auto-breaks lines to ≤610px); compose scenes from the
   motif builders below; set fades; `film.build(...)`.
5. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4`
   (clear `renders/work-*` before re-rendering an edited HTML).
   Mux VO + bed + booms with ffmpeg; target −16 LUFS / ≤−1.5 dBTP.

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

| Builder | What it does |
|---|---|
| `m_dots_grid` | Scattered dots → snap to grid → small-caps label ignites |
| `m_circle` | Gold dot pulses → circle draws (tip dot stays as glow) |
| `m_bars` | Bars grow up from baseline, staggered, power2.out |
| `m_tree` | Node tree, dot→line→dot, generations double, ×2/×4 counter |
| `m_staircase` | L-segments draw stepwise, gold dot stays lit per landing |
| `m_flatline` | Flat line + effort ticks + MONTH 01→NN readout |
| `m_exp_curve` | Exponential curve draw + tip dot + discrete trail + end ring |
| `m_scatter_order` | Dots dock precisely onto a circle, white→gold |

Helpers: `film.caption`, `film.close_scene`, `film.fade`, `film.label` /
`film.show`, `film.draw_on` (any custom path), `film.js` (raw escape hatch).

## Layout rules (measured, don't guess)

- Top 25% of frame always empty. Motif in y 25–70% band; **keep motifs
  above y≈1340** — the caption block (center y=1440) must never collide.
- Scene labels: 26px Poppins, 8px letterspacing, `#F0E9C8`, fade in only.
- Caption fade-out tween must **start** at (tout − 0.2), never at tout —
  otherwise contiguous captions ghost over each other (verified bug).

## Files

- `template.py` — the engine (Film class, karaoke, draw_on, build)
- `motifs.py` — the 8 motif builders
- `script_example.py` — full declarative example (the compounding video)
- `example_words.json` / `example_build/` — example inputs/outputs
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)

## Provenance

- Grammar: `../../study-reel/PERFECT_GRAMMAR.md` (758 frames @ 0.2s,
  whisper + librosa analysis, 2026-10-31)
- First build: `../../compounding/` (+ `BUILD.md` with measured corrections)
- Template verification: canonical timeline diff vs the compounding build =
  **zero structural difference** (1229 statements).
