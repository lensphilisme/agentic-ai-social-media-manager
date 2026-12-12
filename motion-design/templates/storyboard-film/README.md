# storyboard-film — a FILM template (camera grammar, not a visual style)

This template owns **how a film is shot**, not how it looks. The LOOK
comes from the art (call the `genart-film` skill) or any other visual
system. This template owns: scene sequencing, camera moves, pacing,
and the storyboard-first law.

## The grammar

A film = a sequence of **shots**. Each shot has:
- **art layers** — bg / mid / fg plates (parallax-ready), each an exact
  px box + z-order per the layout contract
- **camera move** — one verb from `camera.py`, with duration = the shot
- **why** — what the move MEANS for the story

Camera verbs and their meaning:
| verb | move | meaning |
|---|---|---|
| `zoom_in` | scale 1.0 → 1.35, slow | intimacy, attention narrowing |
| `zoom_out` | scale 1.35 → 1.0, slow | vastness, context, aftermath |
| `pan` | x drift ±120px | surveying, time passing |
| `parallax` | layers drift at 0.3×/0.6×/1.0× | depth, world is real |
| `push_through` | fg scales past camera | transition: entering the next world |
| `hold` | micro-drift only | let the moment breathe |

**Pacing law:** the film breathes. Slow deliberate moves (4–6s each),
no whip-pans, no crash zooms unless the story earns them. A 30s film
gets ~6 shots. Stillness is a move too.

## Storyboard-first law (iron)

No build code until `STORYBOARD.md` is approved. One row per shot:

`timestamp → shot → camera move → art → why`

Every visual earns its frame (AGENTS.md iron law #3). The builder
executes the storyboard and never guesses.

## Files

- `camera.py` — the camera verbs. Pure functions returning GSAP
  timeline ops on a `#camera` rig (`#camera > .layer-bg/.layer-mid/
  .layer-fg`). All seek-safe per AGENTS.md: baked initial states,
  real tweens only, no onUpdate/tl.call for visual state, no live
  SVG filters, bounded repeats.
- `template.py` — the composition engine: takes a shot list, builds
  the HyperFrames composition (1080×1920, 30fps), sequences scenes
  back-to-back, wires the audio bed, renders the checklist
  (validate → render → snapshot verify → ffprobe → loudnorm).

## Using it for a new film

1. Write STORYBOARD.md (shot → camera → art → why).
2. Generate art via `genart-film` (one locked style; parallax plates
   where depth is wanted).
3. Fill the shot list in `template.py`; pick camera verbs.
4. Render, verify 8+ frames AGAINST the storyboard, master audio.

## What this template does NOT own

Visual style (that's the art). Captions/VO (that's the film's own
script). Music choice (the film's call — real recordings only).
