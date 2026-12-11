# Deep dive — Crayo.ai, visual system (caption gallery observed directly)

**Product:** Crayo (crayo.ai) — browser-first faceless video generator, 3.5M
users claimed. AutoClip (long video → vertical clips) + faceless workflows
(Reddit stories, fake texts, quiz clips).
**Method:** the caption gallery below was OBSERVED DIRECTLY — Crayo's own
published style pages, fetched 2026-11-29:
https://crayo.ai/caption-styles (all 32 styles) and
https://crayo.ai/caption-styles/classic. The faceless-format descriptions
come from Crayo's own pages (https://crayo.ai/use-cases/podcast-clipping)
and independent reviews (https://www.topai-tools.org/tools/crayo-ai,
https://creatortribune.com/crayo-ai-review/). No Crayo video was watched in
a player; frame timings are reconstructed from those descriptions.

## What each frame looks like

- **AutoClip podcast clip:** vertical 9:16, speaker framed centre by AI
  Reframe (face detection + active-speaker tracking), animated captions over
  the speaker's chest, a title line at the top. Original footage, reframed.
- **Reddit-story faceless short:** split screen — top half story text / fake
  chat scrolling, bottom half shared gameplay footage looping, AI voiceover,
  captions in a trending style.

## Caption styles (observed — Crayo's published gallery, 32 styles)

16 show one word at a time, 16 show full lines with the spoken word marked.
Default **Classic**: white SF Pro Display Bold, sentence case, no highlight
(every word stays white), layered black blur shadow instead of a stroke, each
line fading in over the first 40% of its time on screen. Neighbours, verbatim
from the gallery: Clean Word (Classic, one word at a time, no extra motion);
Cyan Pop (bright cyan Francois One, 3 px black stroke, squash-and-spring);
Glow Line (white SF Pro Display, soft white glow, thin black edge, lines
stretch in and drift); Blue Keyword / Green Keyword (spoken word in blue /
keywords in green); Comic Bounce / Comic Red / Comic Zoom / Yellow Comic
(Komika Axis or Bangers, thick stroke, bouncing/shrinking/tilting); Light Box
/ Blue Box / Black Box (text in a rounded box, words turning as spoken);
Red Pill (Fjalla One in a red rounded pill, sliding up); Slab Yellow / Lime
Slab / Aqua Slab (Alfa Slab One, spoken word in yellow/lime/aqua); Yellow
Serif (condensed yellow Imbue serif, no stroke, sliding in from the left).

## Shot list (≈, 45 s Reddit-story short)

- 0:00–0:02 — split screen already running: gameplay in motion below, story
  title + first line above, caption on screen from frame one.
- 0:02–0:15 — gameplay loops; story text scrolls line by line. No camera
  move — motion is gameplay + scrolling text.
- 0:15–0:30 — same split, same loop. Caption style identical throughout (one
  style per video — Crayo applies a style to the whole transcript at once).
- 0:30–0:45 — payoff line, then the clip ends on gameplay. No outro card.

## Measurements

- Text: Classic is sentence case, full lines, ~3.4–5.2% of frame height,
  white, soft shadow, fade-in. One-word styles ~5–6% of frame height.
  Position: lower-middle over the speaker / top-half text block — never the
  bottom 15%.
- Cuts: AutoClip podcast clips cut on idea boundaries every 1–3 s;
  Reddit-story clips ~0 cuts (gameplay loops, text scrolls).
- Visual mix: AutoClip ~100% reframed source; Reddit-story ~50% looped
  gameplay / ~50% text-on-screen.
- Colour: no grade; caption palette white + one accent, never a rainbow.

## Honest limit / risk

Independent testers report flat, mechanical AI voices and a shared gameplay
library that makes every video look the same — the exact fingerprint
platforms flag as unoriginal (TikTok Creator Rewards disqualification 2026;
YouTube "inauthentic content" July 2025). Our `crayo-style` template requires
a specific script and unique base segments, never shared gameplay, and says
so in its prompt block.
