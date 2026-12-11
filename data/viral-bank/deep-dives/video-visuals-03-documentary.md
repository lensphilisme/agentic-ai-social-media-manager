# Deep dive — Kurzgesagt / documentary, visual system (reconstructed)

**Channel:** Kurzgesagt – In a Nutshell — 25.8M subs / 4.03B views / 403
videos. Long-form 12–22 min; Shorts ~1:11–1:23.
**Videos:** "The Egg – A Short Story"
(https://www.youtube.com/watch?v=h6fcK_fRYaI, 8:06, 35.6M views);
"Optimistic Nihilism" (https://www.youtube.com/watch?v=MBRqu0YOH14).
**Method:** NO video was watched directly in a player. Reconstructed from
the published descriptions in `docs/research/faceless-youtube.md` §§1.5, 5,
7 (custom flat-vector style, scale shifts, chapter rhythm) and the channel's
public stats. Timestamps marked ≈ are beats, not frame-exact measurements.

## What each frame looks like

100% custom flat vector animation: bold simple shapes, a limited palette
(deep space blues, warm oranges, flat pastels), generous negative space, one
focal object per frame (a planet, a cell, a bird, a rocket). No photorealism,
no stock, no talking head. Scale is the visual argument: the same scene
re-framed at cosmic scale every 60–90 s. Text on screen is rare and
diagrammatic (a label, a number, an arrow); the narration carries the story.

## Shot list (≈, 60 s Short cut)

- 0:00–0:03 — one object, huge, centre-frame, on a flat-colour field. No
  caption, no title card. The image IS the hook.
- 0:03–0:15 — slow zoom-out revealing context (object → planet → system).
  One scale shift, held long enough to read.
- 0:15–0:35 — diagram beats: a labelled shape, a number rendered large (the
  number is the largest element after the object), an arrow showing the
  mechanism.
- 0:35–0:55 — the consequence visualised; the score drops out or never
  arrives.
- 0:55–1:00 — final frame: the opening object again, reframed. Silence or a
  single line.

## Measurements (guide ranges)

- Text: almost none burned in. A number/label is large (≈6–8% of frame
  height), flat sans, white or palette accent, centred or beside the object.
- Cuts: continuous animation — no cuts in the conventional sense; a scale
  shift every 60–90 s is the "cut".
- Visual mix: 100% custom animation, 0% stock, 0% stills.
- Zooms: slow continuous zoom-outs (the scale shift); no punch-ins.
- Colour: flat limited palette; deep blue field, warm orange focal object;
  no teal/orange grade, no vignette.
- Sound: calm narration, long sentences with pauses; music near-silent or
  absent; silence at the payoff.
- Pacing: payoff withheld to the final third — the template's pacing niche is
  `documentary` (payoff interval 180 s), NOT the 3–4 s short-form rule.

## What our template does

`documentary-style` maps to P0 `clean_lower` (small, static, sentence case,
bottom) as the least intrusive burn-in, and its prompt block tells the LLM to
write FEW on-screen words (labels and numbers only). The render uses colour
segments as stand-ins for the custom animation — labelled as such, never
presented as Kurzgesagt frames.
