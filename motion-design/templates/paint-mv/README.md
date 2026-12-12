# paint-mv — reusable video template

A standalone template for **hand-painted watercolor music videos**: a
song + its lyrics become a beat-gridded film — watercolor + ink line on
paper, "boiling" lines re-seeded 12 times per second, a karaoke bar
under the lyrics, brush-wipe transitions. Proven by the example:
"Paper Boats" (24s, 2 chapters, 4 lyric lines, `script_example.py`).

## The 5 laws (the whole style in one paragraph)

1. **The beat grid is the skeleton.** BPM + first-beat offset first;
   every cut and move lands on a beat. No cut for its own sake — every
   cut is earned by a lyric turn or a beat.
2. **One shot per lyric line, one set per chapter.** A chapter is one
   location and one color arc; the palette moves with the song's
   emotional arc, chapter by chapter.
3. **The look never changes; only the content does.** Watercolor + ink,
   paper texture, boiling lines, karaoke bar, brush wipes. A new song
   gets fresh drawings and fresh palettes — same laws, new art.
4. **Bookend the video.** The same frame opens and closes it — the
   twist is what changed between the two showings.
5. **Seek-safe or it doesn't ship.** HyperFrames captures by seeking:
   ink draw-ons and the karaoke bar are precomputed `tl.set` attribute
   steps, boiling is precomputed `tl.set` jitter steps (seeded
   Python-side, never `Math.random`), no `onUpdate`, no `tl.call` for
   visual state, all repeats bounded.

## The iron rule: washes and drawings are vocabulary, not a sequence

The wash blobs, ink paths and lyric lines in `script_example.py` are
**examples of the grammar, not a fixed show to replay**. Every new song
gets fresh visuals designed for its own lyrics — same laws, new
drawings. Reusing the example's exact boat/rain/wave sequence for a
different song is a failure, even if the grammar is correct.

## Making a new video (5 steps)

1. **Beat-grid analysis:** find the song's BPM, first-beat offset, and
   drift. The grid is the timeline's skeleton.
2. **Lyric alignment:** align each lyric line to its sung time
   (faster-whisper). One shot per lyric line.
3. **Storyboard from the lyrics:** concept with a twist that bookends
   the video; cast designed from what the song is actually about; one
   set per chapter, one shot per lyric line; motivated transitions;
   per-chapter color arc.
4. **Copy `script_example.py`** → `script_myvideo.py`; set TITLE, BPM,
   FIRST_BEAT, chapters (paper + washes), shots (line, draw polyline,
   wash, keyword). Keep cuts on the beat grid (`film.beat_times`).
5. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`, then from
   `example_build/`: `npx hyperframes render -f 30 --format mp4 -c
   index.html -o out.mp4`. Mix the song under it (the song is the
   master clock; music bed rules in `studio-audio`).

## Engine (`template.py`)

`Film(title, duration, bpm, first_beat, seed)`:

| Method | What it does |
|---|---|
| `chapter(cid, paper, t_in, t_out, washes)` | One set + paper color + color arc; background washes set the palette |
| `shot(sid, line, t0, t1, draw, wash, keyword)` | One lyric line: ink draw-on + own wash + lyric + karaoke bar fill |
| `wipe(t, color, dur)` | Brush-stroke wipe sweeping left → right at a chapter boundary |
| `beat_times(t0, t1)` | Beat boundaries inside a window, from the grid |
| `build(out_html)` | Writes the 1080×1920 HTML+GSAP comp |

- **Wash:** two layered seeded blobs (irregular Catmull-Rom outline),
  same hue, ~0.38 / ~0.27 opacity — watercolor, not flat color.
- **Ink draw-on:** `pathLength="1"` + baked `stroke-dashoffset`
  attribute steps (30, sine.inOut), a leading dot riding sampled
  polyline points on the same steps.
- **Boiling:** the drawing group gets a fresh tiny seeded offset
  (≤1.6px, ≤0.5°) 12×/second while its shot is on screen — the
  hand-drawn wobble that makes still frames feel alive.
- **Karaoke bar:** track + fill under the lyric; the fill is 40 baked
  `width` attribute steps across the line's sung time. `keyword` is
  set in the bar-fill color.
- **Paper:** flat paper color + 48 static seeded fibre speckles per
  chapter (no live SVG filters — they don't survive seek capture).

## What transfers from the skill — and what does not

The skill (`motion-design/skills/paint-mv/SKILL.md`) draws every frame
as a pure function of song time with **p5 + p5.brush in headless
Chrome**, one frame per timestep, encoded with ffmpeg, at 24 fps and
≤2.5s/frame. That renderer is **not** what runs here: this template is
the same grammar on the **HyperFrames+GSAP** engine (the render family
every motion template shares), so the watercolor is coded SVG washes +
ink draw-ons instead of p5.brush strokes, and the frame rate is the
family standard 30 fps. The upstream PDoomVideo engine and p5.brush
are fetched at project creation per the skill and are not installed
here — fetch them only if a video needs true p5.brush frames.

What DOES transfer, faithfully: beat-grid skeleton, lyric-aligned
storyboard (bookend twist, cast from the lyrics, one set per chapter,
one shot per lyric line, motivated transitions, per-chapter color arc),
the fixed style (watercolor + ink, paper, boiling 12/s, karaoke bar,
brush wipes), the character API shape (pose params / face vocabulary /
`mood()` transitions / beat-synced `move()` — as shot parameters, not
redrawn characters), and determinism (seeded RNG everywhere; the same
inputs always render the same frames).

## What is missing (honest gaps)

- **A real song.** The example uses original lyrics and is silent —
  no song is bundled. A real MV needs the track (BPM/first-beat/drift
  analysis) and sung lyric timings; the grid is built to take them.
- **True p5.brush watercolor.** Coded SVG washes are the honest
  stand-in; per-frame p5.brush painting is a different renderer (see
  above) and is not wired here.
- **Sung lyric timings.** The example's lyric windows are placed on
  the beat grid by hand; a real video aligns them with faster-whisper
  word timings of the sung vocal.
- **Character API as code.** Pose/face/mood/move are storyboard
  parameters in this template, not a character rig — a cast that must
  read as the same character in every chapter needs a model sheet +
  generated cutouts (genart-film supply chain) staged per shot.

## Layout rules (measured, don't guess)

- Lyric: 54px Poppins, center y=1560; karaoke bar y=1638, x 140–940.
- Illustration zone: y 340–1500; keep drawings clear of the lyric.
- Chapter crossfade 0.6s; wipe 0.55s, power2.inOut.
- Timeline duration = latest tween end; verify with `ffprobe` after
  any timeline edit.

## Files

- `template.py` — the engine (Film: chapters, shots, wipes, build)
- `script_example.py` — complete declarative example ("Paper Boats", 24s)
- `example_build/` — generated `index.html` + assets
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)
