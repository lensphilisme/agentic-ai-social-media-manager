---
name: product-video
description: "Screenshots → cinematic product videos: reproduce a real product page from real screenshots, pick shots from a 124-card recipe library, sync cuts to the music beat, design sound, and deliver a polished promo. Generically useful for product promos from screenshots (for example Lisays Beauty / ebaybuddy product videos). Use when the user wants a cinematic video of a product, store, or app from its real pages."
version: 1.0
license: MIT
---

# Product Video (Shotcraft)

Source: Vincentwei1021/video-shotcraft (Apache License 2.0). A whole
pipeline for turning screenshots of a real product into a cinematic
promo video. Folded 2026-11-11 from the okaashish "7 Secret GitHub
Repos" study. (The upstream skill text is in Chinese; the techniques
below are translated, not copied.)

## What it is

The product's real pages are the footage. A local dev server plus a
headless browser captures full-page screenshots at 2x, element cutouts,
and a layout.json with every element's coordinates — and the video is
built from those real pixels, never from a redrawn mockup.

## Rule 1 — reproduce with real screenshots, never redraw

- A real page is reproduced ONLY with real screenshots: full-page 2x
  texture + element cutouts + layout.json coordinates.
- Hand-built UI is allowed ONLY for scenes that are not reproductions
  of a real page, and ONLY if the build reaches publication quality.
  A mediocre hand-built mockup is worse than no scene at all.

## Rule 2 — the visual language grows from the product

Extract the product's own design system into a design spec first:
fonts, sizes, grid, colors. Every title, subtitle, number and effect
in the video reuses those tokens. The video looks like the product
because it is built from the product's own design language — never
from a generic video template.

## Rule 3 — cinematic feel comes from camera, light, rhythm, sound

Not from flashy animation. The core moves:

- **Single-hero complete action arc:** spotlight → push in → float →
  return. One hero, one complete arc, then rest.
- **Physics-driven acceleration.** Moves ease like real mass — never
  linear, never floaty.
- **Side-angle orbit close-ups** for the money detail.
- **Riser → impact → sparkle sound phrases** — the sound arc matches
  the visual arc.

## Rule 4 — one shot = one effect, then HOLD

- One shot carries exactly one effect. After the key information
  lands, HOLD: brand lockup ≥1s, batch-animation tail 0.5s still,
  opening hero action a full 3s.
- Never repeat a technique or a tagline in one video. A second use
  reads as a mistake, not a motif.

## The shot-recipe-card system (the core)

124 shot recipe cards in 11 categories: camera, data, effects,
interaction, opening, outro, rhythm, transition, typography,
ui-entrance (plus an attribution file). Each card is structured as:

- **name** — a short slug (e.g. `crash-zoom-punch`).
- **One-line summary** — what the shot does, in one sentence.
- **Applies to** — which part of the video this shot serves.
- **Duration** — the action length plus the hold before and after.
- **Energy** — low / medium / high, and whether the energy is instant
  or sustained.
- **Tags** — what family it belongs to.
- **Intent** — why this shot exists; what it makes the viewer feel or
  notice.
- **Motion core** — the exact move: distances, easing, frame counts,
  what moves and what stays still.
- **Parameter table** — typical values per parameter and how each one
  feels when adjusted.
- **Known pitfalls** — what goes wrong and the exact parameter values
  that avoid it. Never downgrade a pitfall parameter.
- **Reference implementation** — the demo source that is the tuned
  truth. The card gives semantics and parameters; the demo source is
  what actually works. Read it before building the shot.

### How to pick shots for a product

1. Map each product moment to one card: the opening hero gets an
   opening card, the feature callout gets a camera or ui-entrance
   card, the numbers get a data card, the close gets an outro card.
2. Validate the card name and style-key against the library index
   before using it — never use a card from memory.
3. Read the card's reference implementation (demo source) and build
   from that, not from the card's prose alone.
4. One hero per shot, one effect per shot, one technique used once.

## Beat sync (for strong-BGM films)

- Beat analysis FIRST: fit the true BPM and phase (librosa grid fit)
  plus kick / snare / hi-hat detection.
- The timeline is written in beat numbers, not seconds.
- Cut error ≤3 frames on re-measurement — re-measure after the edit,
  don't trust the first pass.
- Deliver TWO versions: with BGM, and without BGM but keeping the SFX.

## Deterministic rendering

No `Date.now()`, no `Math.random()`. Seeded pseudo-random only
(mulberry32 / hash-based). The same inputs always render the same
frames.

## Sound design

- SFX sourced from Freesound: CC0 by default, verify the license per
  item, and auto-generate attribution + hash + audio measurements for
  every sound used.
- Keep BGM alternatives in an assets folder so the track can be swapped
  without rebuilding the edit.

## Three working modes

- **Template** (Ink Press): the fixed template drives the video; the
  product's screenshots and copy fill it.
- **Free creation:** the agent decides the brief, the shots and the
  structure; no staged confirmations.
- **Co-creation:** the user confirms the brief, the decisions, the
  visual direction, the shot mapping and the storyboard before building.

## Final review

An independent final review by a clean-context subagent before
delivery. The reviewer checks the finished video against the brief and
the shot cards — the builder never signs off on their own cut.

## What does NOT transfer (flagged, not runnable here)

The upstream pipeline renders in Remotion + Node, which is NOT
installed on this VM. The techniques above transfer to HyperFrames /
GSAP: the recipe-card system, the real-screenshot rule, the design-spec
discipline, the beat-sync method, the hold discipline and the sound
sourcing. Say plainly that Remotion is not the engine here — the engine
is HyperFrames, the shot grammar is Shotcraft's.
