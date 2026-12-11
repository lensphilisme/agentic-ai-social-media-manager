---
name: genart-film
description: "Production method for films built from AI-generated art: generate style-locked artwork, remove backgrounds, composite with px discipline, animate with real motion grammar. Use when any template needs organic/complex visuals (characters, nature, crowds), when hand-coding SVG art is the bottleneck, or when building walk cycles, sprite-sheet animation, or storyboard films."
version: 1.0
license: MIT
---

# GenArt Film — the generated-art production method

A PRODUCTION METHOD, not a visual style. Any template can call it. It
replaces hand-coded SVG art for organic/complex visuals while coded art
keeps doing what it does best. Proven on REZIREKSYON-V2 (19 generated
cutouts), DANCE-BEAT-V5 (71 hand-drawn in-betweens), DANCE-BEAT-V6
(sprite-sheet walk cycle: 1 generation → 8 frames).

**Iron division of labor:** GENERATED = organic/complex (characters,
nature, crowds, textures). CODED = precise/graphic (text, diagrams,
geometry, glows, effects, UI). They stack, never compete.

**Iron px discipline:** layout contract BEFORE compositing. FRAMES.md
with exact px boxes + z-order per element. Overlap is a bug unless the
storyboard explicitly wants layered depth (parallax).

## When to use

- A template needs a character, creature, plant, crowd, landscape, or
  any visual too complex/organic to hand-code well in SVG.
- Walk cycles, dance moves, or any character motion — sprite sheets
  first, individual drawings second.
- A storyboard film needs cinematic art fast without a huge token bill.
- NOT for: text, diagrams, precise geometry, UI chrome — code those.

## The pipeline: Generate → Cutout → Composite → Animate

### 1. GENERATE — style-locked art

One subject per generation. Plain background (white for light styles,
black for dark). **No text in the image, ever** — the model mangles it.

Style-lock prompt pattern (commit to ONE per film, repeat verbatim):
> `[subject], [style phrase e.g. "warm hand-drawn storybook illustration" / "gold-sepia sketch style" / "rough wobbly excalidraw ink"], plain [white/black] background, no text`

Rules that exist because drafts failed without them:
- **Describe the body mid-transition, not a midpoint blend.** "The
  natural midway moment of a real person moving from X to Y — weight
  shifting, knees bending first on drops, momentum carrying through."
  Ask: *would a real body move like that?*
- **Comedy/full-body reads in silhouette.** Hands, feet, body — every
  pose must read at thumbnail size.
- **Sprite-sheet method (PROVEN) for cycles:** "walk cycle reference
  sheet: the same [character], 8 frames side by side in a single
  horizontal row, left to right, one full [walk stride / motion],
  [style], plain white background, each frame clearly separated."
  Then crop equal slices + inner trim (e.g. 342px slices, 14px trim —
  verify no border remnants, re-slice full-width if the figure clips).
  Walk cycles are a well-understood image concept — the model nails
  them. Token math: 1 generation → 8 consistent frames.
- **Snapshot chaining:** `resume_from_snapshot_id` is SESSION-SCOPED.
  A worker chains only from its own generations; cross-worker/cross-
  session resume always fails. Robust fallback: fresh generation with
  the reference PNGs passed as image inputs.
- **In-between drawings beat tweens** for the "real animation" read:
  2 hand-drawn in-betweens per beat interval (new picture every
  ~145ms) + arcs/slow-in-slow-out travel reads as hand-drawn;
  tween-only between key poses reads as slideshow even with doubled
  amplitude. Slight line-boil inconsistency is FINE — it reads as alive.

### 2. CUTOUT — background removal

```python
from rembg import remove, new_session
session = new_session("u2net")          # ALWAYS explicit
out = remove(img, session=session)
```

- **NEVER plain `remove()`** — it now defaults to the bria-rmbg
  session (1GB download, OOM-kills a CPU-only VM, exit 137).
- If u2net corrupts thin/light regions (smudged limbs, eaten lines):
  fall back to **color-key segmentation** (luminance/distance key +
  hole-fill, u2net mask as guide). It beat u2net 0.94–1.00 IoU on
  thin limbs in production.
- If thin lines get eaten in ANY cutout: regenerate the art with
  bolder strokes, don't ship the damaged cutout.
- Eye-check every cutout at least once. Smudges and shadows that
  survive the cutout WILL show on dark stages.

### 3. COMPOSITE — peg-registration is MANDATORY

Separately-generated drawings drift: up to 17% scale variance and
360px framing variance measured in production. Unregistered sequences
read as teleporting.

**Normalize BEFORE building the timeline** (`normalize_art.py`
pattern): uniform character height, feet on ONE shared baseline,
horizontally centered. Then sequence.

Then the layout contract: every element gets an exact px box
(x, y, w, h) + z-order in FRAMES.md BEFORE compositing. For parallax:
separate foreground / midground / background plates, each its own
layer, each with its own px box. Verify boxes don't overlap unless
the storyboard wants depth.

### 4. ANIMATE — real motion grammar

**Arcs, never straight lines.** All travel follows curves (chained
offset-phase tweens: y on power2.in/power3.in/sine.out while x rides
sine.inOut). Slow-out of each pose, slow-in to the next. Linear =
mechanical = wrong.

Per-beat/per-interval stack:
- **Anticipation:** 80–120ms counter-move before each hit (dip,
  wind-up, lean-back), then spring ON the beat.
- **Squash-and-stretch:** 0.90/1.08 on landings, stronger on accents.
- **Motion-smear ghosts:** stretched copies leading fast transitions,
  cleared by landing so hit frames stay readable.
- **Constant secondary motion:** hips sway, bob, braid/cloth sway —
  something ALWAYS moves. The only true static frames allowed are
  deliberate holds (finale, freeze hits).
- **Dissolves:** 80–150ms between drawings. Hard cuts are legitimate
  for walk cycles (that's how they work).

**Beat-sync (when music drives):** track the KICK (40–130Hz band),
not full-spectrum onsets — snare-chasing grids drift up to 280ms
early of the groove (measured). Verify each grid point sits on real
pulse energy. If the user says the sync feels off after some point,
re-track the kick before touching anything else.

**Seek-safety (from AGENTS.md, non-negotiable):** bake initial hidden
states at creation; real tweens / precomputed `tl.set()` only — no
`onUpdate`, no `tl.call` for visual state; no live SVG filters;
deterministic randomness; bound every repeat; ffprobe-verify duration
after every build. TMPDIR=`$HOME/workspace/motion-reels/.tmp`;
clear `renders/work-*` before re-rendering.

## Rollout checklist (for a template adopting this)

1. Pick the film's ONE locked style phrase; write it down.
2. List every visual the storyboard needs; mark each GENERATED
   (organic) or CODED (graphic).
3. Generate (sprite sheets for cycles, individuals for hero moments).
4. Cutout + eye-check every piece.
5. Peg-register + write FRAMES.md px boxes / z-order.
6. Animate per the grammar above; verify 8+ frames against the
  storyboard ("it renders" is not a pass).
7. Master audio −16 LUFS / ≤−1.5 dBTP, two-pass loudnorm.
