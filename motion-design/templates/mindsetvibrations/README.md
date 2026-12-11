# mindsetvibrations — VECTOR SCENE BUILDER (v3, 2026-10-31)

A standalone template for the @mindsetvibrations **vector reels**: original
thin gold line-art diagrams drawn and animated per topic on a dark void.
**The engine draws; it does not fetch.** There is zero photographic
footage in this lane — the diagram IS the content.

Rebuilt from the vector restudy (`../../mindsetvibrations-study/
vector-restudy/VECTOR_GRAMMAR.md` — 2 reels, 577 frames at 5 fps,
pixel-measured) plus `MORE_VECTOR_REELS.md` (7 more vector reels,
9 total, confirming a stable recurring Oct 2026 series).

## The grammar in one paragraph

Every abstract idea becomes a *technical line diagram* drawn live on flat
`#060809`: hand-drawn gold circles (wobble ±25px) vs geometrically perfect
teal circles, waveforms, reduction ladders, orbital maps, tally lists,
infinity loops, node constellations, dial gauges, numerology equations —
each annotated like a scientific figure in letterspaced gold small caps.
Two instruments are the "hands" of the thesis: a line-art **pen** (human,
gold) and a teal **drafting compass** (machine) whose nibs track the dash
frontier at a constant ~275 px/s, timeline-fixed, never VO-synced. The
signature glow is a **halftone dot halo** — discrete gold dots baked into
the geometry around every stroke, NOT a blur filter. Karaoke captions
(geometric sans ~48px or slab serif ~50px, bottom third) flip dim-gray →
white left-to-right, keywords igniting dim-gold → bright-gold-bold when
spoken. Beats hard-cut ~every 4s; CTA enders are concentric wobble rings
+ pill button, or a corner-bracket frame + serif hero word. No grain, no
vignette, no camera moves, no crossfades, no watermark — ever.

## What v3 killed

- **`fetch_broll` / `prep_clip` as the design path — REMOVED.** The v2
  template was built on a false "stock footage" premise. The account's
  vector reels use zero footage; the engine draws. Both functions now
  raise `RuntimeError` with this explanation. (See "Legacy footage lane"
  below for what caption-system knowledge was kept.)
- The old example ("The Magnet", NASA footage) — replaced by "The Hand
  That Draws", a 24s original vector-diagram composition.
- The global push-in, the watermark (`brand=` still raises `ValueError`),
  pink dips and flash cuts (footage-lane transitions; hard cuts only in
  the vector lane), SFX, and any live SVG filter.

## Diagram builders (`motifs.py`)

| Builder | Diagram (spec §) |
|---|---|
| `m_circle` | Hand-drawn gold circle, pen-drawn, wobble, label (D1/D5) |
| `m_teal_circle` | Perfect teal circle, compass-drawn, wobble 0 (D1) |
| `m_rings` | Concentric wobble rings, inner→outer (D6 / CTA bed) |
| `m_cylinder` | Teal wireframe cylinder + gold base ellipse + dot-matrix odometer (D2) |
| `m_waveform` | Gold wave: bump → flat → scribble burst → decay + dotted baseline (D3) |
| `m_ellipse_morph` | 3D ellipse→circle morph (D3 enter) |
| `m_spoked_copy` | Spoked gold circle; slides away as compass draws teal copy (D4) |
| `m_crosshair` | Crosshair circle + `1 OF 1` dot-matrix + inner re-draw (D5) |
| `m_stacked_waves` | Stacked white sine waves + `AMP` labels (D9) |
| `m_infinity` | Lemniscate + orbiting bright dot + IN/OUT (D10) |
| `m_tally` | Numbered rows draw sequentially + X's + diagonal sweep (D11) |
| `m_occupancy` | Segment bar fills bottom-up / drains top-down + `OCCUPIED n/8` (D12) |
| `m_ladder` | Reduction ladder: micro → numerals → rule → sum → hero (D7) |
| `m_orbital` | Starfield + SIRIUS/SOL/EARTH + alignment line draw-on (D8) |
| `m_brackets` | Corner-bracket frame, fade in/out (D13) |
| `m_eclipse_dial` / `m_date_timeline` | Tick dial + `TOTALITY` + labeled date timeline (D10 variant) |
| `m_nodes` | Constellation node graph: dots pop, edges draw (luck reel) |
| `m_dial` | Dial-gauge tick ring (luck reel) |
| `m_numerology` | Drawn equation (`2+0+2+6` → gold result) (10/10/10 reel) |
| `m_sine_bands` | Sine frequency bands (wi-fi reel) |
| `m_moons` | Moon-phase row (Hunter's Moon reel) |
| `m_scale` | Balance scale, optional tilt (karma reel) |
| `m_wire` | Wireframe objects: building / phone / radio / prism (wi-fi reel) |
| `m_orbits` | Planet + orbit arcs + moon riding the orbit (moon reel) |
| `m_body` | Body wireframe + glowing chakra nodes (chakra reel) |
| `m_pill_cta` | mv1 CTA pill: `✦ COMMENT X` → hard-swap → `✓ ...` |
| `m_bracket_cta` | mv2 CTA: brackets + COMMENT + serif hero + rule + sub-line |
| `m_label` / `m_dot_text` / `m_starfield` | Small-caps labels, dot-matrix readouts, sparse stars |

Core machinery: `_stroke` (5px gold + 2px `#FFF4C5` hot core + baked
halftone dot halo in 12 ignite-along-the-frontier bins), `_instr_pen`
(stepped 1/30s nib tracking, seek-safe), `_instr_compass` (rotation
tween about the hinge, synced to the dash start angle), seeded wobble
circles (2–3 sine harmonics, ±25px; teal = 0).

## Caption engine (`Film.karaoke`, vector lane)

`style="mv1"`: Poppins 48px, bottom third (baselines 1437/1493),
`style="mv2"`: Zilla Slab Bold 50px, adaptive top/bottom.
3-state per word: upcoming dim `#4A4A48` → spoken white `#EDEDEB`;
keyword: dim olive-gold `#847C46` upcoming → bright gold `#D3C46A`
**bold** the instant it is spoken, staying gold. Phrases hard-cut in/out
(≤0.2s), words flip strictly left-to-right, no entrance animation, no
backing plate. Accepts whisper `[{"w","s","e"}]` or authored
`[(word, t)]` tuples; per-line width guard asserts the measured max.

## Pacing (measured, don't guess)

- Beats hard-cut (~4s); within-beat: draw-on, ellipse morph, odometer
  count-up, bar fill/drain, orbiting dot, copy slide — all
  constant-velocity, timeline-fixed.
- Draw speed ≈ 275 px/s, NOT VO-synced; captions cut independently
  (may lead/trail the diagram cut by ~0.8s).
- Structure: HOOK (pen draws, 0–4s) → DIAGRAM SEQUENCE (one idea per
  beat) → CLOSER beat → CTA ender (4–5s).

## Making a new video (5 steps)

1. **Write the script** as short punchy sentences. Split into phrases;
   mark ONE gold keyword per phrase (authoring input).
2. **Write `VISUAL_SCRIPT.md` first** (mandatory): timestamp → visual →
   what content it serves → why. Every visual must earn its frame —
   decorative shapes are trash no matter how grammatical.
3. **Sketch `FRAMES.md`**: every keyframe as a still with exact px
   positions before any build code (frame-design first, no guessing).
4. **Write `script_myvideo.py`**: copy `script_example.py`; open
   `film.scene(bid, t_in, t_out)` beats, compose FRESH diagrams from
   `motifs.py` for your own content (motifs are vocabulary, not a
   sequence — never replay the example's exact diagram order), add
   `film.karaoke(...)` phrases; `film.build("index.html")`.
5. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`;
   `npx hyperframes check .` (0 errors) then
   `npx hyperframes render -f 30 --format mp4 -c index.html -o silent.mp4`
   (clear `renders/work-*` before re-rendering an edited HTML);
   ffprobe-verify duration. Mux VO (first word ≈ t=0) + flat bed at
   −24 dB under VO, zero SFX; target −16 LUFS / ≤−1.5 dBTP. For the
   karaoke timings, transcribe the VO with faster-whisper
   (`word_timestamps=True`) and pass the words.json straight in.

## The iron rules (user, 2026-10-31 — apply to everything)

- **Every visual earns its frame**; verify frames AGAINST the visual
  script ("it renders" is not a pass).
- **Motifs are vocabulary, not a sequence** — fresh visuals per video.
- **Steal the design, never the identity** — no watermark, no brand.
- **Frame-design first, no guessing** — SKETCH then ANIMATE.
- **Engine economics** — the engine (builders, caption system,
  instruments, halo machinery) carries the style; each video is a cheap
  design spec.

## Seek-safety rules (hard, from `~/AGENTS.md`)

Real tweens / `tl.set` only; initial hidden states baked at creation
(dashoffset=1, opacity=0, butt linecap while hidden); deterministic
seeded geometry; no `Math.random` in JS; no live SVG filters (the halo
is baked dots); `fromTo` + `svgOrigin` needs the origin in BOTH var
sets (a fromTo with svgOrigin only in the to-vars interpolates across
mismatched origins — caught on the compass leg, fixed to set+to).

## Legacy footage lane (caption-system knowledge, kept separable)

Engines `speaker` / `narrator` / `letterbox` and their caption methods
(`caption`, `caption_abs`, `hero_numeral`, `cta`, `title_card`,
`video_scene`, `flash_cut`, `pink_dip`) are retained from the 0.2s
restudy as measured caption-system knowledge for the account's
footage-based reels. The footage *pipeline* is gone — an author using
these engines supplies their own licensable file. The vector engine
(`engine="vector"`, the default) is the flagship; it has no footage
path at all.

## Files

- `template.py` — Film: vector scene/karaoke/CTA engine + legacy
  footage-lane caption systems (clearly sectioned)
- `motifs.py` — the vector diagram library (builders attach to Film);
  `fetch_broll`/`prep_clip` raise (design path killed, documented)
- `script_example.py` — "THE HAND THAT DRAWS" (24s, 6 beats, 6 diagram
  types: pen circle, compass circle, waveform, tally, infinity, bracket
  CTA) — compose from it, don't replay it
- `VISUAL_SCRIPT.md` / `FRAMES.md` — the example's content contract
- `example_build/` — `index.html` + `silent.mp4` (24.0s, 1080×1920,
  30fps; hyperframes check 0 errors)
- `verification/` — 7 frames inspected against FRAMES.md + 3
  side-by-sides vs mv1/mv2 study frames (linework/glow match)
- `assets/` — Poppins-Regular/Bold (OFL, new), ZillaSlab-Bold,
  Caprasimo, OpenSans-BoldItalic (OFL, legacy), gsap.min.js

## Provenance

- Grammar: `../../mindsetvibrations-study/vector-restudy/
  VECTOR_GRAMMAR.md` (mv1 52.4s + mv2 63.0s, 577 frames, 2026-10-31)
  and `MORE_VECTOR_REELS.md` (7 more reels, 9 total — stable series).
- Verification: regeneration = deterministic (seeded); `hyperframes
  check` = 0 errors; 7 frames inspected against FRAMES.md (all pass);
  side-by-sides confirm the halftone halo, hot-core stroke, wobble,
  two-hue code, tally layout, and karaoke 3-state against the study
  frames. Known minor deltas: our halo is slightly sparser than mv1's
  densest fields; mv2's loop stroke is thinner/halo-less where ours
  keeps the signature halo; tally X's are brighter gold than mv2's.
