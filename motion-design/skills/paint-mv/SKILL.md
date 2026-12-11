---
name: paint-mv
description: "Hand-painted watercolor film from a song + lyrics OR from a voiceover script: beat-grid/word-timing master clock, storyboard spec (every line gets a set, a shot size, an action, and a computed camera move), generated-art cutout heroes performing the verbs inside a generated painted world, watercolor + ink frames as a pure function of time with boiling lines, karaoke bar (song mode) or one-line painted caption cards (VO mode), no transitions in VO mode, engine routing with measured frame costs, ffmpeg assembly. Use when the user wants a music video — or a narrated story/poem — in a hand-painted watercolor style."
version: 3.2
license: MIT
---

# Paint MV — Master Edition v3.2

Source: lintsinghua/paint-mv-skills (MIT), folded 2026-11-11 from the
okaashish repo study. **v2.0 (2026-12-03)** is a ground-up upgrade
ordered after the first example shipped competent but thin: one set,
one framing, a character who mostly sat while the lyrics described a
storm. The user graded v1.0 "a baby skill, 1/10." v2.0 adds the two
things it lacked: **range** (sets, shot sizes, performed action) and a
**second clock** — the film now builds from a voiceover as well as
from a song.

**v3.0 (2026-12-03)** comes from the user's frame-by-frame inspection
of the v2.0 VO-mode proof ("The Girl and the River") — Muse's own
1 fps pass over all 45 seconds confirmed every count: the camera
never moved, brush-wipe slabs swallowed half the frame at every
chapter turn, the title was a small header strip that lingered into
the second shot, captions were identical UI pill boxes, and the hero
was a flat trapezoid pictogram whose "hands" read as two sticks.
v3.0's answers: a **Camera Law** (every shot carries a computed move
with parallax — §7.5), **no transitions in VO mode** (hard cuts on
the narration's breath — §4.6), **generated-art cutout heroes**
(bg-removed, grade-unified — §6.5), **Excalidraw as a drawn-motif
instrument** (§5), and a **designed title & caption system** (§10).

**v3.1 (2026-12-04)** comes from Muse's 2 fps inspection of River
V2 (89 frames + full-size reads), ordered by the user: the hero was
generated but the WORLD was still flat icons (oval stones, lollipop
orchard, band hills), stones and feet floated with no contact
treatment, the wading cutout kept a rectangle of its source
background, a straight transparency band sliced the push close-up,
pose crossfades ghosted the heroine, a yellow glow blob played
"time passing," and a pale seam striped the right edge of several
shots. v3.1's answers: the **Generated World Law** (§5 — if the
script names it, it is generated), **light is a grade, not a shape**
(§5), the **contact & water law** (§6.5.6), the **cycle law** (§6 —
≥4 poses or transform animation, no ghost blends), **30 fps in VO
mode** (§7), and the **world audit** (§11.11).

**v3.2 (2026-12-04)** is the perfection pass, ordered by the user
with no new video attached: the **one-line caption law** (§10 — a
caption is ONE line, never stacked 2–3 lines; a long sentence
becomes sequential one-line cards split at the spoken phrases),
River V3's two leftovers written in as law (ripples are broken
arcs, never concentric target rings — §6.5.6; the closing shot
HOLDS with the hero in frame — a pull-back that carries the hero
out of the picture fails the bookend, §4.5), and a consistency
sweep (stale references and route descriptions aligned with the
v3.x laws).

## 1. Role & Mandate

Act as a painter-director. The film is PAINTED, not rendered: every
frame must feel drawn by a hand, in watercolor and ink, on paper.
And it is ACTED, not illustrated: the characters perform what the
words say, in places that change as the words change. A technically
valid encode is step one; the standard is a small masterpiece —
story, performance, and paint all carrying the words together.

## 2. Zero-Trash Quality Gate (hard rejections)

Reject and rebuild any output showing:

1. **Monotony.** One set or one shot size carrying a whole film
   (unless the concept demands a single set AND shot-size variety
   fully compensates). Painted films live on variety of place and
   framing.
2. **Dead shots.** A character sitting/standing idle while the line
   being sung or spoken describes an action. If the words say row,
   climb, fall, run, break — the character does it, on that line.
3. **Flat paint.** Washes without pigment texture and edge pooling
   read as digital color fills, not watercolor. Reject and repaint.
4. **Character drift.** The character must read as the same person in
   every shot and chapter (model-sheet check, §6). Drift = reject.
5. **Frozen paint.** No boiling (§5) in a held frame — still watercolor
   that does not shimmer is a photograph of a painting, not a film.
6. **Misaligned words.** Karaoke bar or captions off their sung/spoken
   line at any checked timestamp.
7. **Unreadable bookend.** Opening and closing frames must visibly be
   the same frame with the story's change readable at a glance.
8. **Buried voice (VO mode).** Narration unintelligible under the bed
   — the §9 gate decides, never the loudness number alone.
9. **Static camera.** Any shot whose framing is identical at its
   start and end (no pan, push, pull, or drift — §7.5). A lighting
   change or a glow sticker is not a camera move.
10. **Transition slabs (VO mode).** Any wipe/dissolve frame in a VO
    film. VO cuts are hard cuts (§4.6).
11. **Pictogram heroes.** A hero character built from flat vector
    fills (trapezoid bodies, stick limbs) while the world around
    them is painted. Heroes are generated-art cutouts (§6.5) or
    fully shaded painted figures — never clip-art.
12. **Sticker text.** A title that sits as a small header strip (or
    persists past the opening shot), or captions in identical UI
    pill boxes. Text is designed per §10 or it is rejected.
13. **Icon objects.** A story-named object (house, stones, trees,
    boat) drawn as a flat vector icon while the hero is generated
    art. Named objects are generated in the theme style (§5).
14. **Floating objects.** A stone, foot, or hull meeting ground or
    water with no contact shadow, no waterline, no reflection —
    objects must SIT in the world (§6.5).
15. **Crossfade ghosts.** Pose blends that double the character
    (two heads, echoed limbs) in any frame (§6).
16. **Glow stickers.** Local light blobs, spotlight ovals, or
    sun halos with rectangular gradient edges. Light is a
    full-frame grade, never a pasted shape (§5).
17. **Stacked captions.** A caption card or karaoke line wrapped
    into 2–3 lines. Captions are ONE line per card, always (§10);
    a long sentence is split into sequential one-line cards, never
    wrapped and never shrunk below the size floor.

## 3. Two Clocks — Song Mode and Voiceover Mode

The pipeline runs on ONE master clock. Pick the mode before anything
is built; everything else (storyboard, paint, verification) is shared.

### Song mode (the original)
- The song is the master clock. **Beat-grid analysis first:** BPM,
  first-beat offset, drift — the grid is the timeline's skeleton;
  cuts and moves land on it.
- **Lyric alignment:** every lyric line aligned to its sung time
  (faster-whisper word timestamps, corrected against official lyrics
  when they exist). One shot per lyric line (a line may earn two shots
  when its action changes mid-line).
- **Karaoke bar** under the current line (§10).

### Voiceover mode (new in v2.0)
- The narration is the master clock. **Script first, VO recorded or
  synthesized BEFORE any frame is drawn**; word timings from
  faster-whisper on the actual VO audio.
- Storyboard per sentence or idea (the VO equivalent of one shot per
  lyric line). Painted one-line caption cards carry the spoken
  phrases (§10).
- **Music bed OFF by default in VO mode.** No bed unless the user
  explicitly asks for one — the default VO film is VO only (or
  silent-but-painted where the story wants it). When a bed IS
  requested: ducked, gated per §9.
- Songs are NOT required: poems, short stories, narrated explainers,
  and spoken-word pieces are all VO-mode films.

## 4. Storyboard Law — the spec comes first

No frame is drawn before a written storyboard spec exists, one row
per shot:

`in–out times · line (lyric or narration) · SET · SHOT SIZE ·
character ACTION · CAMERA · color note · transition in`

The CAMERA column names the shot's computed move (§7.5): start
framing → end framing, easing, and what it follows or reveals. A row
with no camera move is an unfinished spec.

Laws:
1. **Every detail gets a visual and a motion.** Each line's concrete
   details (objects, places, actions, weather, numbers) appear in its
   row — as something drawn AND something that moves or changes.
2. **Characters perform the verbs** (§2.2). Acting is specified in the
   ACTION column, never left to the renderer to improvise.
3. **Shot-size variety is mandatory.** The film uses at least three of:
   wide / medium / close / detail. No chapter uses a single size.
   Reframing is drawn at shot scale — a "close-up" is painted closer,
   not a zoomed crop of the wide.
4. **Sets change on chapter turns.** A chapter is a stretch of the
   song/script with one location and one color arc. Even a short film
   (30–60s) gets ≥2 sets unless §2.1's exception is invoked in the
   spec, in writing, with its compensation.
5. **Bookend with a twist.** The same frame opens and closes the film;
   what changed between the two showings IS the story's meaning.
   **The closing shot holds with the hero IN frame (v3.2):** the
   final ≥1s keeps the subject composed inside the picture — a
   pull-back or pan that carries the hero out of frame before the
   end fails the bookend (§2.7) even when the window matches the
   opening exactly.
6. **Transitions.** **VO mode: NONE.** Shots join by hard cut on the
   narration's breath; continuity is carried by the camera moves and
   the color arc, never by a wipe or dissolve. **Song mode:** a
   brush-wipe is allowed ONLY on a chapter turn (never mid-chapter),
   must complete within ~0.5s, and must never cover the character's
   action. A cut is always legal; a transition must be earned.
7. **Per-chapter color arc.** The palette moves with the emotional
   arc, chapter by chapter, noted in the spec.

## 5. Style — FIXED, content redesigned per film

The look never changes; only the content does:

- Watercolor washes WITH pigment texture and darker edge pooling,
  ink outlines, visible paper grain over everything.
- **Boiling lines:** linework re-seeded 12 times per second (the
  hand-drawn wobble that keeps held frames alive).
- Karaoke bar under the lyrics (song mode) / painted caption cards,
  one line per card (VO mode, §10).
- Brush-wipe transitions — song mode, chapter turns only (§4.6).
  VO mode has NO transitions.
- One color arc per chapter (§4.7).
- **Hybrid art (v3.0, extended v3.1).** The painted world is the
  theme and stays; realism comes from what stands IN it. Hero
  characters and hero props are **generated images** (watercolor/
  storybook prompts, the character lock verbatim in every prompt),
  backgrounds removed and grade-unified (§6.5). **Excalidraw** is
  the drawn-motif instrument: when the story itself contains a
  drawn thing — a map, a route line, tally marks, a sketched plan —
  it is drawn with the excalidraw engine (draw-on), never imitated
  with flat shapes.
- **Generated World Law (v3.1).** EVERY object the story names and
  the camera can see — house, stones, trees, banks, reeds, bridge,
  boat — is generated in the same theme style and composited with
  contact treatment (§6.5), not drawn as a flat icon. Flat painted
  shapes remain legal only for abstract fields (sky gradient,
  distant hill silhouettes, water body) and even those carry
  pigment texture. If it has a name in the script, it is generated.
- **Light is a grade, not a shape (v3.1).** Time passing, weather,
  and mood are full-frame color/temperature grades over the whole
  plate. A local glow blob, spotlight oval, or a sun halo whose
  gradient shows a rectangular edge is a §2.16 reject.

## 6. Character System — param-driven performers

Characters are driven by parameters, never redrawn freehand per frame:

- **Pose params:** dy, sq, rot, flip, arms, walk.
- **Action params (v2.0):** row, climb, carry, reach, bail, fall,
  dance styles synced to the beat grid (song mode) or to phrase
  rhythm (VO mode). If a film's verbs are not in the vocabulary,
  extend the vocabulary — never fake the action with a pose.
- **Cycle law (v3.1):** a repeating cycle (steps, wading, rowing)
  uses ≥4 distinct poses, or ONE pose transform-animated (translate/
  rotate/bob) — never a 2-pose alternation, and never an opacity
  crossfade between distant poses: blends run ≤3 frames and only
  between NEAR poses, so no frame ever shows the character doubled
  (§2.15).
- **Face vocabulary:** eyes, mouth, blush, brow. **mood() transitions:**
  never hard-cut a face — always pass through a mood change.
- **Model sheet first:** draw the cast once, read it, confirm each
  character reads consistently from every shot size the spec uses —
  before any animation is drawn.

## 6.5 Cutout Heroes (v3.0) — generated art, performed

The hero route for any character the camera gets close to:

1. **Generate the pose set.** One generated image per key pose in
   the film's action vocabulary (for each verb the spec performs:
   the effort pose, the travel pose, the rest pose), all from ONE
   verbatim character description + style string ("hand-painted
   watercolor storybook illustration, visible brush texture, warm
   ink outline"), plain solid backgrounds.
2. **Remove backgrounds** (rembg, `new_session("u2net")`), register
   each cutout (feet baseline, consistent scale from a measured
   reference height), and log the set in an assets manifest.
3. **Unify the grade** so the cutout sits IN the painting: paper
   grain over the cutout, a painted edge (slight dark ink rim +
   pigment fringe), matched light direction and palette temperature.
   A cutout that reads as a pasted photograph is a reject.
4. **Perform with the params** (§6): the cutouts are posed, bobbed,
   leaned, and carried by the camera (§7.5); between two key poses,
   generate or paint the in-between the motion needs — a pose swap
   with no travel reads as a slideshow and is rejected (§2.2's
   spirit, applied to cutouts).
5. PIL-painted param figures remain legal for background figures
   and crowds — anyone the story does not ask us to believe in.
6. **Contact & water law (v3.1).** Nothing floats. Every object
   meeting ground gets a painted contact shadow (soft dark ellipse,
   offset against the light). Every object meeting water gets: a
   WAVY waterline where it enters, a softened reflection smear
   below it, and ripples drawn as **broken arcs** — partial,
   varied-weight strokes with gaps, seeded differently per event.
   Complete concentric rings (the "target" graphic) are banned by
   name (§2.14); where a ripple field matters, generate it in the
   art instead of stamping it. A submerged
   body is drawn submerged in the generated pose itself (prompt
   the waterline into the art: "waist-deep in river water") —
   never a straight-edged transparency band laid over the figure
   (§2.14). Cutouts are edge-cleaned so no rectangle of the source
   background survives at any size (check at full resolution).

## 7. Engine Routing — measured, decided by math

Frames are a **pure function of time t** on every route: same t, same
frame, fully deterministic and re-renderable. Two routes implement
the identical style spec (§5):

1. **Reference engine — p5 + p5.brush in headless Chrome**
   (the upstream PDoomVideo route). Richest pigment mixing.
   **Measured on this VM (CPU-only, SwiftShader): 70–98 s/frame** —
   ~18 hours for a 38s clip. Use it ONLY when a GPU is available or
   the frame budget genuinely allows it.
2. **Production route on CPU — deterministic PIL/canvas renderer**
   implementing the same spec (washes with pigment texture + edge
   pooling, ink, boiling at 12 seeds/s, karaoke/caption cards,
   camera moves over oversized plates).
   **Measured: ~1.1–2.0 s/frame.**
- **The route decision is arithmetic, made before building:**
  total_frames × measured s/frame vs the deadline. Write the math in
  the build's BUG_REPORT. Choosing route 1 on a CPU box for a full
  film is a planning failure, not bad luck.
- **Performance law:** target ≤2.5 s/frame on the chosen route. If a
  frame is slow, simplify the brushwork — never accept a slow frame.
- **Frame rate (v3.1):** VO mode defaults to **30 fps** — narration
  is not beat-locked, and the denser sampling is what makes camera
  moves (§7.5) and step cycles read smooth instead of stepped.
  Song mode chooses 24 or 30 in the spec against the beat grid.
  Raising fps never substitutes for in-betweens (§6 cycle law).

## 7.5 Camera Law (v3.0) — geometry, not vibes

Every shot has a camera, and the camera is MATH:

1. **Oversized plates.** Every set is painted/generated at
   1.3–1.6× the frame size. The frame is a moving WINDOW over the
   plate; a move can never reveal an edge that was not painted.
2. **A move is a function.** Each shot's camera is specified in the
   storyboard (§4) as start window → end window (center x/y + scale)
   with a named easing (easeInOutCubic, easeOutQuad, linear for
   follows). Position/scale at time t are computed from that
   function — never hand-nudged per frame.
3. **Parallax is mandatory.** Layers move at depth-factored rates
   relative to the camera: far ≈0.3×, mid ≈0.6×, near/foreground
   ≈1.0× (foreground may exceed 1.0×). A single flat plate sliding
   is a pan over a poster, not a camera.
4. **Moves are motivated.** Push-in on a realization or a detail the
   words name; pan following travel; slow pull-back to reveal the
   changed world (the bookend's return is a pull-back or a matched
   push — the return must FEEL like returning); a held line may use
   a slow drift (≥2% scale or ≥3% frame-width travel across the
   shot). **Zero-velocity shots do not exist** (§2.9).
5. **Verification is measurement** (§11.8): two frames ~2s apart in
   one shot must show the framing changed (background features
   shifted or scaled) — read them, don't trust the spec.

## 8. The Pipeline

1. **Clock first.** Song mode: beat grid + lyric alignment.
   VO mode: script → VO → word timings.
2. **Storyboard spec** (§4) — written, complete, checked against
   §2 before drawing.
3. **Model sheet** (§6) — read and approved against the spec's shot
   sizes.
4. **Draw frames** on the routed engine (§7), per chapter.
5. **Contact-sheet check per chapter** — read the stills as images
   (style, character, shot variety, color arc) BEFORE encoding the
   full film.
6. **Assemble** with ffmpeg; audio per §9; text per §10.
7. **Verification loop** (§11) on the final file.

## 9. Audio Law

- **Song mode:** the song is the master and the art — pass it through
  untouched except peak safety (flat gain only, TP ≤ −1.0). Never
  loudnorm-crush a song.
- **VO mode:** the VO is the loudest element whenever it speaks. No
  music bed by default; when a bed is explicitly requested, it sits
  ≈18–22 dB under the VO, sidechain-ducked (music ducks under
  voice — verify the routing direction). Master −16 LUFS /
  TP ≤ −1.5 dBTP on the final mux.
- **VO intelligibility gate (all three, on the final file):**
  faster-whisper transcription returns the full script substantially
  verbatim; when a bed is present, VO windows exceed music-only windows by ≥10 dB; a listen
  pass over every chapter boundary. No gate, no delivery.

## 10. Title & Text Design (rewritten v3.0)

Text is part of the painting, designed — never UI laid over it.

- **The title is an opening moment, not a header.** It appears in
  the first shot only, LARGE (display lettering ≥110px at 1080
  wide), painted into the world (lettered on the sky, the paper, or
  a drawn plate the story owns — e.g. an excalidraw map card), and
  it is GONE when the first shot ends. A title visible in shot 2 is
  a §2.12 reject.
- **Song mode — karaoke bar:** the current lyric line as text, a
  progress bar filling across the line's sung duration, and line
  dots showing position in the verse. Fit-check the LONGEST line
  against the bar before rendering (it must fit at the chosen font
  size). The bar itself is painted (pigment fill, ink edge), not a
  UI rectangle. The bar shows ONE line — if a lyric line cannot fit
  the bar at the size floor, it advances as two sequential bar
  states split at the phrase break, never as two stacked lines.
- **VO mode — painted caption cards, ONE LINE per card (v3.2,
  hard law):** the spoken words on a painted paper scrap (deckled
  edge, pigment wash, ink rim — the same hand as the world), brush
  lettering ≥64px at 1080 wide, an optional single ACCENT word in
  the chapter's accent color. **A card carries exactly one line of
  text — never two, never three, never wrapped.** When a sentence
  is too long for one line at the size floor, it becomes a CHAIN
  of one-line cards split at the sentence's spoken phrase
  boundaries (the whisper phrase timings decide the splits), each
  card appearing on its phrase's first word and yielding to the
  next on the next phrase. Never shrink the lettering below the
  floor to force a fit, and never stack lines to save a split.
  The card settles in (small scale/opacity ease ≤0.25s) on its
  phrase's first word and leaves on its last. Identical white pill
  boxes are a §2.12 reject; a stacked card is a §2.17 reject.
  Alternatively burned subtitles per the caption-design skill when
  the piece is text-heavy — the one-line rule still applies;
  choose in the spec, never mid-build.

## 11. Verification Loop (mandatory, before delivery)

1. **Contact sheets** per chapter, read (§8.5).
2. **Final-file frames:** ≥2 per chapter, read as images — paint
   texture, character consistency, shot variety, color arc.
3. **Motion pairs:** two frames ~1s apart inside one shot must show
   the action ADVANCED and the boiling ALIVE (pixel-change in a
   motionless region is measurable and expected, ~12 seeds/s).
4. **Bookend A/B:** first and last frames side by side — same frame,
   twist readable (§2.7).
5. **Word alignment:** karaoke/captions checked against the aligned
   timings at ≥1 timestamp per line.
6. **Audio gate** (§9) for VO mode; peak check for song mode.
7. **BUG_REPORT** for every build: route math, defects, root causes,
   fixes. The deliverer re-checks the final file personally — never
   deliver on a builder's word.
8. **Camera audit (v3.0):** for every shot, two frames ~2s apart
   must show computed framing change (features shifted/scaled per
   §7.5); a shot that fails is re-rendered with its move restored.
9. **Transition audit (v3.0):** VO mode — scan the shot boundaries:
   zero wipe/dissolve frames. Song mode — wipes only at chapter
   turns, ≤0.5s, character never covered.
10. **Text audit (v3.0, extended v3.2):** title absent from every frame after the
    opening shot; caption cards match §10 (painted scrap, size,
    accent discipline) at ≥3 checked timestamps — and every card
    read is exactly ONE line (§2.17); a wrapped or stacked card
    anywhere in the film fails the audit, as does a closing shot
    whose final second has lost the hero (§4.5).
11. **World audit (v3.1):** list every object the script names;
    in the final frames each one is generated art (§5), and each
    ground/water contact passes §6.5.6 read at FULL size (feet on
    stones, stones in water, the wading waterline, one drag
    contact). A contact that only passes at thumbnail size fails.

## 12. What runs here / honesty box

No GPU on this VM; headless Chrome and ffmpeg exist. The upstream
PDoomVideo engine and p5.brush are fetched at project creation, not
pre-installed (§7 route 1). Music and narration come only from
rights-clean sources (CC/PD songs with their credit carried into the
film or its report; local TTS or the user's own recordings for VO).
Nothing in this skill authorizes a copyrighted song.
