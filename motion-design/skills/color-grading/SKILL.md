---
name: color-grading
description: "Use when the user asks to 'grade this footage', says 'the colors look flat', wants a 'cinematic look', asks to 'match the shots', or wants to 'apply a LUT'. Hero-frame-first workflow: perfect one frame, match every shot to it, export a .cube LUT at 60-80% intensity. Named look recipes (teal-orange, cyberpunk neon, vintage film, Morandi), consistency rules, and an HDR/SDR separation note."
version: 1.0
license: MIT
---

# Color Grading

## Related skills

- video-editing — the edit pipeline this grade sits inside (grade locks after the base cut)
- vfx-looks — stylistic looks layered with or after the grade
- caption-design — text overlays that must survive the grade unchanged
- publishing — delivery specs the graded master must meet

## When to use

- Grading footage: the user says "grade this footage", "the colors look flat", "cinematic look", "match the shots", or "apply a LUT".
- Building or applying a reusable look for a video or series.
- Matching multiple shots to each other.

## Core rules

### Grade-one-frame → LUT workflow

- Perfect a single hero frame first.
- Match every other shot to the hero frame.
- Export the result as a `.cube` LUT.
- One frame decides the film's look.

### FFmpeg grade chain (in this order)

1. eq — exposure / contrast / saturation
2. curves
3. vignette
4. `.cube` LUT

### LUT intensity 60–80%

- Apply the LUT at reduced strength so footage keeps its own character.
- A LUT at 100% is a filter, not a grade.

### One look, locked

- One grade per video.
- One grade across a series: every episode shares the same LUT for consistency.

### Named look recipes

Qualitative moves — describe the recipe, don't chase exact numbers:

- **Cinematic teal-orange** — warm skin tones against cool shadows.
- **Cyberpunk neon** — pushed magentas and cyans, crushed blacks with color in them.
- **Vintage film** — lifted blacks, warm highlights, soft contrast.
- **Morandi** — desaturated, muted, low-contrast harmony.

### Consistency rules

- Same skin-tone handling across every shot.
- Same black point across every shot.
- Check the grade on at least three different frames (dark, mid, bright) before locking.

### HDR → SDR note

- Tone-map HDR sources down before grading for SDR delivery.
- Never grade HDR and SDR in the same chain.

## Do / Do Not

**Do:**
- Start with the hero frame.
- Match every shot to the hero frame.
- Run the LUT at 60–80%.
- Lock one look per video (and one per series).

**Do Not:**
- Use a LUT at 100% as the grade.
- Give each shot a different look.
- Grade HDR and SDR in the same chain.

## Verify loop

- Compare three frames side by side — dark, mid, bright.
- Skin tones consistent across all three.
- Black point identical across all three.
- No clipped highlights introduced by the grade.
- LUT exported and versioned with the project.

## References

- Workflow skill — credit FFmpeg filter chain practice; no single repo.
