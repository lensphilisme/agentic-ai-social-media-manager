# colored-pencil — reusable video template

A standalone template for **colored-pencil story videos**: warm paper
background, generated colored-pencil/crayon illustrations, a hand-lettered
title at the top, one illustrated scene per beat, one caption line at the
bottom, gentle slow push-ins on stills, soft crossfades. Quiet, warm,
handmade — the drawing does the talking and the motion stays out of its way.

Distilled from reference frames of a colored-pencil story reel studied
2026-11-21. The template is general: any topic, any paper color, any set
of illustrations. The example script ("The Morning Paradox") is an invented
generic topic, not a real video.

## The 5 laws (the whole style in one paragraph)

1. **Paper is the world.** The whole 1080x1920 frame is paper — warm,
   slightly textured, never pure white, never black. Everything sits ON
   the paper: title, drawing, caption. Nothing floats on a void.
2. **One drawing per beat.** Each beat gets exactly one colored-pencil
   illustration that IS the idea being spoken — a clock for time, a hand
   on a snooze button for the bargain. The drawing changes only when the
   beat changes.
3. **Motion is a slow breath, never a gesture.** The only motion on a
   still is a gentle Ken Burns push-in (1.00 → 1.06 over the whole beat).
   No bounce, no spin, no slide, no pop. Scene changes are soft 0.6s
   crossfades — the paper never goes black between beats.
4. **The title stays; the caption changes.** The hand-lettered title
   fades in once and stays for the whole video. The caption is one line,
   verbatim VO words, synced to word timings — it swaps per beat and is
   the only text that ever moves.
5. **The pencil look is the whole palette.** Warm muted pencil colors on
   cream: dusty blue, terracotta, sage, mustard, dusty rose, dark warm
   brown ink. No neon, no pure black, no gradients, no glow, no shadow
   effects. If it couldn't be drawn with pencils on paper, it doesn't
   belong here.

## The iron rule: illustrations are vocabulary, not a sequence

The example's three drawings (alarm, snooze, morning window) show the
GRAMMAR, not a show to replay. Every new video gets **fresh illustrations
designed for its own content** — same laws, new drawings. Reusing the
example's exact illustrations for a different video is a failure, even if
the grammar is correct.

## Layout grid (1080x1920 — exact px, no guessing)

The reference reel letterboxed its paper into a middle band; this template
fills the FULL 1080x1920 frame with paper. The grid below is full-frame.

```
y=0    ┌──────────────────────────────┐
       │  PAPER (full frame)          │
y=120  │  ┌─ TITLE ZONE ───────────┐  │
y=250  │  │  THE MORNING PARADOX   │  │  title line center y=250
y=300  │  └────────────────────────┘  │
       │                              │
y=340  │  ┌─ ILLUSTRATION ZONE ───┐  │  x 60–1020, y 340–1560
       │  │                       │  │  (960 x 1220)
       │  │   one drawing         │  │
       │  │   per beat            │  │
y=1560 │  └───────────────────────┘  │
       │                              │
y=1620 │  ┌─ CAPTION ZONE ────────┐  │
y=1700 │  │  one line, verbatim   │  │  caption line center y=1700
y=1780 │  └───────────────────────┘  │
       │  (140px bottom safe margin)  │
y=1920 └──────────────────────────────┘
```

| Zone | Box (x, y, w, h) | Contents |
|---|---|---|
| Title | x 60–1020, y 120–300 | Hand-lettered title, one line, centered, baseline center y=250 |
| Illustration | x 60–1020, y 340–1560 | One drawing per beat (960 x 1220) |
| Caption | x 60–1020, y 1620–1780 | One caption line, centered, line center y=1700 |
| Bottom margin | y 1780–1920 | Always empty (platform UI safe area) |

Zones never overlap: 40px gap title→illustration, 60px gap
illustration→caption. Nothing is ever placed outside its zone.

## Paper color (parameter)

`paper_color` on the `Film` constructor. Default is warm cream.

| Name | Hex | Use |
|---|---|---|
| Cream (default) | `#F6EEDC` | The reference look — warm, storybook |
| Warm white | `#FBF7EC` | Brighter, cleaner, still warm |
| Sage paper | `#E9EBDD` | Calm, nature / growth topics |
| Sky paper | `#E4EAF0` | Cool, reflective / distance topics |
| Blush paper | `#F7E8E0` | Soft, tender / family topics |

Rules: paper is always a light warm-or-muted tint, never saturated, never
dark, never pure white `#FFFFFF`. Ink `#3B2A20` must stay readable on it —
if you pick a darker paper, darken the ink to match (test: squint at a
frame; the title must still read instantly).

## Title

- Font: **Virgil** (Excalidraw's hand-lettered font, OFL — ships in this
  dir as `Virgil.ttf`). Rounded, upright, slightly irregular — the
  hand-lettered look. Caveat (cursive) is the alternative only if a
  script feel is wanted; the grammar default is Virgil.
- Size: **72px**, all caps, letter-spacing 2px, color ink `#3B2A20`.
- Position: centered, line center **y=250**, one line only.
- The engine ASSERTS the title fits in 960px — shorten the title if it
  fails; never shrink the font, never wrap it.
- Behavior: fades in over 0.8s at t=0.3, stays the whole video, fades out
  over 0.8s with the final scene. It never moves, never re-renders.
- Variant: multi-color title — pass `title_colors=[...]` and each letter
  cycles through the list (pencil-box colors:
  `#7A9BB5` `#C97B5E` `#9DB98A` `#D9B45B` `#C98A8A` `#8A7BA8`). Use
  sparingly: one multi-color title per video at most, and only when the
  topic is light. The default single-ink title is the grammar.

## Illustrations

Generated colored-pencil images, one per beat. Two modes — pick one per
scene, document the choice in the visual script:

### Cutout mode (default)

- The drawing on a plain solid background, background removed → a
  transparent PNG that sits directly on the paper, like a drawing made
  on the page itself.
- Placed `contain` in the 960x1220 zone, centered. Leave ~10% transparent
  margin around the drawing so the Ken Burns zoom never clips a pencil
  stroke.
- Best for: single subjects, small groups, objects — anything that reads
  as "a drawing on the page".

### Full-scene mode

- The drawing IS a whole scene — its own room, landscape, or sky —
  cover-fit in the 960x1220 zone (cropped to the zone's portrait aspect).
- Best for: establishing moments, places, wide emotional beats where the
  setting is part of the idea.
- The scene's own background should be close to the paper color family
  (warm cream tones) so the crop edge never reads as a hard rectangle.

### Generation prompt shape

Style tokens (same for every illustration in a video — consistency is the
style):

> colored pencil illustration, children's book style, warm crayon texture,
> visible pencil hatching and paper grain, soft muted colors, thin dark
> brown outline, simple flat shapes, gentle friendly faces, no photorealism,
> no 3D render, no text, no watermark

Then add the mode clause + the scene description:

- Cutout mode: `..., [scene description], isolated on a plain solid
  light-beige background, no shadows, no scenery, no text`
  (background removed after generation — see the genart-film skill).
- Full-scene mode: `..., [scene description], full scene with background,
  warm cream paper tones throughout, no text, no watermark`

Rules: no text inside illustrations ever (all words live in the title and
caption); no watermark, no brand, no logo; never depict a cross
(user's belief — an upright stake only, if a religious symbol is ever
needed, which it almost never is in this template).

## Motion

### Ken Burns (the only motion on a still)

- Default push-in: scale **1.00 → 1.06** over the whole scene, ease
  `sine.inOut` (slow at both ends, imperceptible in the middle).
- `kb="out"` (1.06 → 1.00) is the alternate — alternate in/out across
  beats so the video breathes instead of always zooming one way.
- `kb="none"` for beats that must sit perfectly still.
- Never exceed 1.08: beyond that the zoom stops being a breath and
  becomes a move. Never pan — the center holds.

### Transitions

- **Soft crossfade, 0.6s, overlapping**: the outgoing scene fades out
  over 0.6s while the incoming scene fades in over the same 0.6s. The
  paper is never empty mid-video and never goes black.
- In the script: the next scene's `t_in` = the previous scene's `t_out`
  minus 0.6 (the engine fades each scene in over its first 0.6s and out
  over its last 0.6s).
- End of video: the last scene fades out, the title fades out with it,
  and the video holds on **bare paper** for ~0.4s before the cut. No end
  card, no logo, no call-to-action graphic — the paper is the ending.

## Captions

- Font: **Virgil, 54px**, sentence case, color ink `#3B2A20`.
- Position: centered, line center **y=1700**, in the caption zone.
- **One line per card, never wrapped.** The engine ASSERTS the line fits
  in 960px at 54px — if it fails, shorten the line (split the beat's
  words across two caption cards if you must), never wrap, never shrink.
- Verbatim VO words, synced to word timings: the card fades in 0.35s
  before its first word and fades out 0.15s after its last word. The
  template asserts the caption words match the whisper timings 1:1.
- `white-space: nowrap` is baked into the caption CSS as a backstop.
- Optional karaoke: pass `karaoke=True` and words start pencil-gray
  `#9A8B7A`, igniting to ink on their spoken beat (keywords ignite to
  terracotta `#C97B5E` instead). Karaoke is OFF by default — the
  reference look is a static line per beat. When on, ignition uses
  SNAP-ease color tweens that run to the END of the timeline (a color
  tween that completes mid-timeline does not survive HyperFrames seek
  capture — verified 2026-11-01; never `tl.set` a word color).

## Audio

- **VO is the master clock.** Every caption, scene change, and fade is
  timed off the VO's real word timings (faster-whisper,
  `word_timestamps=True` → `words.json`).
- VO-only by default — the reference has no music. If a bed is ever
  added, it sits 30dB under the VO and never carries the emotion.
- SFX: real CC0 sounds only (soft paper rustle / page turn at most, one
  per scene change at most, 30dB under VO). No synthesized whooshes, no
  stock stingers.
- Mix target: **−16 LUFS / ≤−1.5 dBTP** (ffmpeg loudnorm on the final
  mux).

## Making a new video (6 steps)

1. **Write the script** as short spoken sentences, one beat per idea.
   Write `VISUAL_SCRIPT.md` FIRST: timestamp → what's on screen → what
   content it visualizes → why this visual (see below).
2. **Synthesize the VO** (any TTS), one file, e.g. `vo.wav`.
3. **Word timings:** faster-whisper with `word_timestamps=True` →
   `words.json` (`[{"w","s","e"}]`).
4. **Generate the illustrations** (one per beat, prompt shape above),
   cutout mode → remove backgrounds (genart-film skill). Drop the PNGs
   in `assets/` (cutout: transparent PNG; full-scene: 960x1220 or
   larger, same aspect).
5. **Write `script_myvideo.py`**: copy `script_example.py`; rewrite the
   title, `film.caption(...)` calls (the template asserts word ranges
   match whisper 1:1 and lines fit one line), and `film.scene(...)`
   calls (mode, `t_in`/`t_out` with 0.6s crossfade overlap, `kb`
   direction); set `paper_color`; `film.build(...)`.
6. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4`
   (HyperFrames 0.8.217; clear `renders/work-*` before re-rendering an
   edited HTML). Mux VO with ffmpeg; target −16 LUFS / ≤−1.5 dBTP.

## Visual script (mandatory — write this before any build code)

Every visual must earn its frame: each element on screen must directly
visualize the content of the frame it's in (the words being spoken, the
idea, the feeling). Decorative shapes that don't serve the content are
trash — the grammar is not a license to decorate.

Before writing `script_myvideo.py`, write `VISUAL_SCRIPT.md`: a shot-by-shot
plan covering the entire video:

- timestamp → what's on screen → what content it visualizes → why this
  visual and not another
- one row per beat; no beat without a content justification

Frame verification is done AGAINST this script: a frame passes only if it
shows what the script says AND the visual serves the content — "it renders"
is not a pass.

### Frame-design first, no guessing (user rule, 2026-10-31)

The viewport is fixed (1080x1920) — design px by px. The workflow is SKETCH
then ANIMATE: design every keyframe as a still FIRST (the grid above gives
the zones; the visual script gives each still's content), then compile the
approved stills into motion. Every visual in the script must be described
COMPLETELY — the builder executes the spec and NEVER guesses what to draw.
If the script leaves a visual undescribed, the script is unfinished.

### Engine economics (user rule, 2026-10-31)

Burn tokens building the ENGINE once so every future video costs almost
nothing: the engine carries the style (paper, title, caption system,
Ken Burns, crossfades), each video is just a design spec with UNIQUE
illustrations. Never cheap out on the engine to save a video.

## Seek-safety rules (HyperFrames captures by SEEKING)

- Initial hidden states are baked into the HTML at creation
  (`style="opacity:0"` on every scene, the title, and every caption).
  Never rely on a tween's from-values to hide anything.
- No `onUpdate`, no `tl.call` for visual state — all dynamic state is
  real tweens (`tl.to` / `tl.fromTo` / `tl.set`).
- No live SVG filters, no `Math.random()` in JS.
- Word-color changes are SNAP-ease tweens running to the timeline end
  (see Captions). Never `tl.set` a color.
- Bound every tween so the longest ends exactly at the intended duration
  (the timeline's duration is the latest tween end) — verify with
  `hyperframes snapshot` frame count or ffprobe after any edit.

## Files

- `template.py` — the engine (Film class, scenes, captions, build)
- `script_example.py` — full declarative example ("The Morning Paradox",
  16s, 3 beats — generic invented topic)
- `example_words.json` — hand-crafted placeholder word timings for the
  example (a real build uses faster-whisper output)
- `Virgil.ttf` — hand-lettered font (Excalidraw, OFL)
- `assets/` — illustration PNGs (placeholders in the example; real
  generated illustrations go here, one per beat)
- `example_build/` — generated `index.html` + copied assets (output of
  running `script_example.py`; render this with HyperFrames)
- `../../_shared/` — gsap.min.js (copied into the build dir by the script)

## Provenance

- Grammar: reference frames of a colored-pencil story reel, studied
  2026-11-21 (warm cream paper, hand-lettered title, one pencil
  illustration per beat, one caption line, slow push-ins, soft fades).
- Structure modeled on `../sermon-minimal/` (Film engine, whisper
  1:1 caption assertions, HyperFrames pipeline).
