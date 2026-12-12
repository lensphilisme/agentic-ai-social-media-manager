# vox-explainer — reusable video template

A standalone template for **documentary-style explainers in a
mixed-media paper-collage look**: script in beats → voiceover FIRST
(the master clock) → keyframes with a style anchor → subtle animation
→ music → ffmpeg assembly. Proven by the example: "Why 28 tiles"
(33s, 3 beats, `script_example.py`).

## The 5 laws (the whole style in one paragraph)

1. **Voiceover first, always.** The VO track is the master clock. Every
   keyframe, cut and caption is placed against the VO timeline, never
   the other way round. No visuals are built before the VO exists.
2. **One beat = one idea.** A beat is 1–3 sentences, 8–14 seconds
   spoken. Never two ideas in one beat — split it.
3. **One style anchor.** One reference keyframe locks the look for the
   whole video (palette, paper, border weight, type); every later
   keyframe is checked against it so the style never drifts.
4. **Subtle motion only.** Slow 2D push-ins, layer parallax, one moving
   element at a time. FORBIDDEN: 3D rotation, morphing, face animation,
   camera shake. If a move calls attention to itself, it is too much.
   The collage is the star; motion is the quiet hand turning the page.
5. **The paper is the world.** Aged-cream paper as the base; cutouts
   with white sticker borders (3–6px) + soft drop shadows; halftone
   dots and washi tape as texture; ONE accent color and a limited
   palette; bold condensed editorial type for headlines — newspaper
   energy, not tech-sans energy. Never a flat digital background.

## Narrative arc

- **Cold-open hook.** The strongest claim or image first — the reason
  to keep watching, in the first seconds.
- **Context turn.** "To understand X, go back to…" — rewind to the
  origin of the idea before explaining it.
- **Escalating explanation.** One throughline; each beat raises the
  stakes or deepens the idea.
- **Complication.** The twist, the counter-example, the thing that
  breaks the simple story.
- **Resolution.** Reframe the hook: the opening claim now means
  something richer than it did at the start.

(The example runs hook → context turn → resolution; a longer video
adds the escalation + complication beats in the middle.)

## The iron rule: beats are vocabulary, not a sequence

The three beats in `script_example.py` are **examples of the grammar,
not a fixed show to replay**. Every new video gets a fresh script in
beats, a fresh VO, fresh keyframes checked against its own style
anchor — same laws, new explanation. Reusing the example's exact
beats for a different topic is a failure, even if the grammar is
correct.

## Making a new video (6 steps)

1. **Script in beats** (1–3 sentences, 8–14s spoken, one idea each).
2. **Voiceover first** — record or synthesize the VO, then transcribe
   (faster-whisper, word timings). The VO timings ARE the timeline.
3. **Style anchor:** one reference keyframe (palette, paper, border
   weight, type). Every later keyframe is checked against it.
4. **Keyframes:** one collage keyframe per beat — cutouts with sticker
   borders, halftone, tape, one accent. See "Collage art" below.
5. **Copy `script_example.py`** → `script_myvideo.py`; set beats,
   headlines, subtitle chunks (chunked at clause boundaries, never
   split a phrase; max 2 lines, ~42 chars/line; accent-color keyword
   per chunk).
6. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`, then from
   `example_build/`: `npx hyperframes render -f 30 --format mp4 -c
   index.html -o out.mp4`. Then the ffmpeg assembly (below).

## Subtitles

Bold white type with a heavy black outline, bottom-center. Max 2
lines, ~42 characters per line. Chunk at clause boundaries — never
split a phrase across a chunk. Accent-color highlight on the keyword
of each chunk. (Implemented as SVG text with `paint-order="stroke"`,
stroke 9px — a real outline, not a shadow.)

## ffmpeg assembly recipes

- **Conform:** every clip trimmed to its beat, or held on its last
  frame with `tpad` so no beat runs short.
- **Concat:** join the conformed clips in beat order.
- **VO track:** 0.5s gaps between VO segments; music sidechain-ducked
  under the voice (threshold 0.03, ratio 8).
- **Subtitles:** burn from an .ass file (bold white, black outline,
  bottom-center). (This template burns them in the comp itself, from
  the same word timings — same result, one fewer pass.)
- **Encode:** H.264, CRF 18. Master to −16 LUFS / ≤−1.5 dBTP.

## Engine (`template.py`)

`Film(title, duration, words_json, assets_dir, paper, accent)`:

| Method | What it does |
|---|---|
| `beat(sid, headline, t_in, t_out, img, rot, scrap_color, tape)` | One beat: collage bed + headline + slow push-in (one moving element) |
| `subtitle(cid, a, b, text, keywords)` | One VO-timed chunk, ≤2 lines, accent keyword |
| `build(out_html)` | Writes the 1080×1920 HTML+GSAP comp |

- **Collage bed (coded):** torn-paper rectangles (seeded jagged
  edges), halftone dot fields, washi tape strips — all static SVG,
  seek-safe.
- **Cutout:** `.cutout` — white 14px sticker border + soft drop
  shadow + slight rotation; slow push-in 1.00 → 1.04 over the beat.
- **Seek-safe:** plain GSAP opacity/scale tweens; hidden states baked
  as attributes; no `onUpdate`, no `tl.call`, no `Math.random`.

## Collage art — what the example uses, and what a real video uses

The example's collage is **coded paper pieces** (torn shapes in the
accent + ink, halftone, tape). That is the honest fallback, not the
real art: a real video stages **generated collage keyframes** as
cutouts through the genart-film supply chain
(`prepare_cutout`/`stage_visuals`: generated image → rembg/u2net
background removal → transparent PNG staged into
`example_build/assets/`), and passes the filename to `beat(img=...)`.
The `beat()` cutout path is the wired code for that chain — which is
why this template marks genart-film `wired: True` in TEMPLATE_SKILLS.
Until art is staged, the coded pieces carry the look; never present a
coded piece as generated art.

## What transfers from the skill — and what does not

The skill (`motion-design/skills/vox-explainer/SKILL.md`) generates
its images, voice and music through **paid cloud services** (Atlas
Cloud API ~$3–8 per 60s film, Seedream 5.0 Pro, Gemini Omni Flash,
xAI TTS, MiniMax Music 2.6). None of those is installed or paid for
here. What transfers is everything above: the beat structure, the
VO-first clock, the style-anchor pattern, the collage grammar, the
motion rules and the ffmpeg assembly. Images, voice and music come
from this workspace's own tools (hand-built or generated art, local
Kokoro TTS, real CC0 recordings).

## What is missing (honest gaps)

- **Generated collage keyframes.** The example has no generated art —
  coded pieces only (see above). A real video needs keyframes
  generated + cut out + staged per beat, checked against the style
  anchor.
- **Music bed — OFF by default.** The example has VO only; no bed is
  bundled. A bed is added only when explicitly requested, ducked
  under the VO (sidechain, threshold 0.03, ratio 8).
- **Distinctness note.** The map says vox-explainer's techniques were
  "folded into motion-reel-design" — this template is still distinct:
  no other template does VO-first beats + paper-collage grammar +
  outlined bottom-center subtitles + the hook/context/resolution arc.
  It shares the pipeline (motion-reel-design + animation-principles
  are the shared workflow for every template), not the style.

## Layout rules (measured, don't guess)

- Headline: 96px Poppins Bold, top y=250, ≤980px wide, uppercase.
- Collage bed: torn scrap x 90–990, y 480–1360; cutout zone
  x 140–940, y 520–1340; tape strips at y≈430.
- Subtitles: 52px Poppins Bold, bottom-center y=1690, ≤2 lines.
- Beat crossfade 0.6s; push-in 1.00 → 1.04, sine.inOut.
- Timeline duration = latest tween end; verify with `ffprobe`.

## Files

- `template.py` — the engine (Film: beats, subtitles, build)
- `script_example.py` — complete declarative example ("Why 28 tiles", 33s)
- `example_words.json` — faster-whisper tiny timings of the Kokoro VO
  (atempo 0.8), labels normalized to ground truth (see script header)
- `example_build/` — generated `index.html` + assets
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)
