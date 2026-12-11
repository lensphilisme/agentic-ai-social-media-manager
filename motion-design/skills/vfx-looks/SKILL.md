---
name: vfx-looks
description: "Use when the user asks for 'add VFX', 'glitch effect', 'film grain', 'chromatic aberration', 'make it look cinematic', or says 'key out the green screen' — named, reusable post-processing looks applied by name over motion graphics and video."
version: 1.0
license: MIT
---

# VFX Looks

Named, reusable post-processing looks. Apply a look **by name** — never rebuild its chain from scratch.

## Related skills

- motion-reel-design (kinetic-typography reel builder)
- multi_character_video_swap
- color-grading
- studio-audio
- video-editing
- character-3d

## When to use

- The user asks for a specific effect: glitch, grain, chromatic aberration, bloom, VHS, cinematic finish.
- A beat needs emotional emphasis a look can deliver in one preset (nostalgia, impact, grit, hand-drawn).
- Green/blue screen footage must become a transparent asset for compositing over graphics.

## WebGL2 post chain recipes

Each recipe is one stage in a WebGL2 post-processing chain. Know what it does and when to reach for it:

- **Line boil** — hand-drawn frame wobble; adds sketchy, alive energy. Use for hand-drawn sections.
- **Palette LUT** — remaps colors to a fixed palette; unifies disparate footage into one color world. Use for nostalgia or stylized grades.
- **Bloom** — glow on highlights; adds glow and punch. Use for punch moments and neon scenes.
- **Chromatic aberration** — RGB edge split; adds grit and impact. Use for conflict beats and tech moments.
- **Glitch** — digital breakup; use for transitions and tech beats.
- **Grain** — film grain; adds texture and cohesion. Use to sell a composite.
- **Flash** — single-frame punch on the beat; use to land a hit exactly on a music or voice accent.

## Chain order (non-negotiable)

```
denoise → key/grade → stylize → grain LAST
```

- **Grain always goes last.** It sells the composite — every layer must share the same grain.
- Do not put grain before the composite; a clean layer over grain reads as fake.

## Chroma-key → RGBA asset pipeline

1. Key green/blue screen footage to a transparent RGBA asset.
2. Export formats: WebM VP9 with alpha, or a PNG sequence.
3. **Clean the key before the stylize pass** — fix edges and spill first, then apply looks.
4. Composite the cleaned RGBA asset over motion graphics, then grain last.

## Named look presets

Write each preset as: **name + one-line intent + chain order + when-to-use**. Agents pick the preset that matches the beat's emotion.

- **VHS Memory** — nostalgia beats. Grain + chromatic aberration + palette LUT. Use when the story flashes back or gets sentimental.
- **Neon Impact** — punch moments. Bloom + chromatic aberration + flash. Use when a beat must land hard.
- **Paper Sketch** — hand-drawn sections. Line boil + grain. Use when the segment is playful, rough, or explainer-sketch.
- **12fps Stutter** — deliberate frame-stepping for the editorial/graphic look (Vox-style maps; iart-ai/map-animation-skills, MIT). Motion reads as graphic, not photographic. Seek-safe by construction — it IS precomputation: `tl.to(el, {x: target, duration: D, ease: SteppedEase.config(Math.round(12 * D))})` or precomputed 12fps `tl.set` keyframe steps. Use for data/map/editorial beats where smoothness would feel wrong.

## Match the look to the emotion

- Gritty looks (aberration, glitch) for **conflict beats**.
- Clean looks (subtle grade, light bloom) for **clarity beats**.
- The effect argues for the story — never decoration. If the look doesn't match the beat's emotion, pick another preset.

## Do

- Apply looks by preset name.
- Grain last, always.
- Clean keys before stylizing.

## Do Not

- Stack every effect at once — one preset per beat.
- Put grain before the composite.
- Use a look that fights the beat's emotion.

## Verify loop

1. Render a still of each look applied.
2. Check the effect reads **at a glance** — a viewer must feel it in under a second.
3. On keyed assets: edges are clean, no spill, no halos.
4. Grain is uniform across the whole composite.
5. A/B with the look bypassed — confirm the look earns its place; if bypassed looks the same, drop it.

## References

- WebGL2 post-processing practice; chain-order discipline (denoise → key/grade → stylize → grain last).
