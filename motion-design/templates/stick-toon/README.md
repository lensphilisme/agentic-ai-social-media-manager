# stick-toon — reusable video template

`/stick-toon dave vs monday morning`

A standalone template for **caption-driven cartoon gag videos**: colorful
cartoon stick figures with big expressive emoji-like faces act out tiny
3–4 beat story gags (setup → attempt → fail → reaction). Flat coded color
washes and minimal props; the characters are AI-generated sprite sheets
(one generation → expression row → cutout → peg-register); face/expression
swaps plus physical reactions (shake, hop, flop, rise) are the acting.
Captions carry the joke. Proven by "Dave vs Monday Morning" (16s,
`example_build/` → `renders/`).

## The 5 laws (the whole style in one paragraph)

1. **Captions carry the joke, one beat at a time.** One short block caption
   per beat (≤2 lines, Poppins Bold 76px, white with dark outline);
   1–2 punchline words ignite in **yellow** (`#FFD93D`). The caption pops in
   on the beat and is fully gone before the next beat lands — beats never
   ghost over each other.
2. **Expression swaps are the acting.** The character never morphs: acting
   is a hard cut between peg-registered expression cells
   (sleepy / happy / shocked / sad / determined), optionally with a
   squash-pop on the swap. The body stays put; only the face changes.
3. **Reactions are physical and cartoon-broad.** shock = shake, joy =
   hop with a squash landing, defeat = flop flat with a thud, resolve =
   rise. Real GSAP tweens with absolute targets, bounded repeats, arcs for
   travel (up on power2.out, down on power2.in) — never linear, never
   onUpdate/tl.call (HyperFrames captures by seeking).
4. **Everything lands on an audible beat grid.** Fixed beat timings at the
   template bpm (default 120); scene changes on the grid; a generated click
   track (or TTS voiceover) is muxed under the render so the sync is
   hearable, not just visible.
5. **Color does the mood work.** One flat wash per beat
   (night navy / morning orange / day teal…), a darker floor band, and 1–3
   coded props that ARE the gag (bed, alarm, mug + spill). No gradients-as-
   decoration, no filters, no watermark — ever.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) and `script_example.py` are **examples of
the grammar, not a fixed show to replay**. Every new video gets **fresh
visuals designed for its own content** — same laws, new drawings, new gags.
Reusing the example's exact beat sequence (bed → alarm → spill) for a
different video is a failure, even if the grammar is correct.

## Making a new video (5 steps)

1. **Write the gag** as 3–4 beats: setup → attempt → fail → reaction.
   One caption per beat, ≤2 lines; mark the 1–2 punchline words.
2. **Generate the character** (or reuse Dave): one sprite-sheet generation
   → 5-expression row (neutral, happy, shocked, sad, determined), plain
   background, no text → slice → rembg `new_session("u2net")` cutout →
   peg-register (uniform height, feet on one baseline, centered) →
   `assets/<name>_<expr>.png`. See `prep_assets.py`. Eye-check every
   cutout: smudges WILL show on color washes.
3. **Write the visual script** (`VISUAL_SCRIPT.md`): timestamp → what's on
   screen → what content it visualizes → why this visual. Every visual
   must earn its frame; decorative shapes are trash.
4. **Write `script_myvideo.py`**: copy `script_example.py`; rewrite the
   beats (washes, props, expression sequence, reactions, captions); keep
   every beat on the bpm grid; `film.build(...)` + `film.render_click_track(...)`.
5. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `cd example_build && npx hyperframes render -f 30 --format mp4
   -c index.html -o ../renders/myvideo.mp4`
   (clear `renders/work-*` before re-rendering an edited HTML).
   Mux the click track (or TTS VO) with ffmpeg; verify with
   `hyperframes validate --no-contrast`, 2+ inspected snapshot frames,
   and ffprobe duration.

Optional voiceover: synthesize TTS to `vo.wav`, time your captions to it
(or keep the fixed grid), and mux the VO instead of / under the clicks:
`ffmpeg -y -i video.mp4 -i vo.wav -c:v copy -c:a aac -shortest out.mp4`.

## Stacking (using stick-toon motifs inside other videos)

`motifs.py` is a clean importable module: every visual builder is a
standalone function with explicit params (position, size, colors, timing
hooks), no hidden globals, no side effects on import. It emits inline
styles only — no stick-toon CSS classes, fonts, or background colors leak
into the host video (style params default to stick-toon values; override
them).

```python
import sys; sys.path.insert(0, "/home/hatch/workspace/motion-reels")
from templates.stick_toon.motifs import m_bed, m_alarm, fx_shake
```

Stackable motifs: `m_wash`, `m_bed`, `m_alarm`, `m_ring_lines`, `m_mug`,
`m_spill`, `m_moon`, `m_stars`, `m_sun` (visuals — return HTML strings,
drop into any 1080×1920 stage; outer element id = your `pid`) and
`fx_shake`, `fx_hop`, `fx_flop`, `fx_rise`, `fx_pop_in`, `fx_zzz`,
`fx_ring` (motion — need a `film` object exposing `js(str)`,
`get_pose(tid) -> (tx, ty, rot)`, `set_pose(tid, tx, ty, rot)`; all tweens
use absolute targets and bounded repeats, seek-safe).

Constraints:
- `m_character_stack` needs the generated sprite-sheet PNGs present
  (`assets/dave_<expr>.png`, peg-registered; see `prep_assets.py`).
- Text builders default to `Poppins, sans-serif` — the host must load
  Poppins or pass `font_family=`.
- `m_moon`'s crescent cutout needs the wash color behind it (`bg=`).

## Motif builders (`motifs.py`)

| Builder | What it does |
|---|---|
| `m_wash` | Flat color wash + optional floor band |
| `m_bed` / `m_alarm` / `m_mug` / `m_spill` | Coded cartoon props (explicit x, y, size, colors) |
| `m_ring_lines` | Alarm ringing arcs (animate with `fx_ring`) |
| `m_moon` / `m_stars` / `m_sun` | Sky dressing (deterministic `seed` on stars) |
| `m_character_stack` | Stacked expression-cell `<img>`s for a character |
| `m_caption_html` | Beat caption block, punchline-word highlighting |
| `m_zzz_html` | Static sleep-Z spans (animate with `fx_zzz`) |
| `fx_shake` / `fx_hop` / `fx_flop` / `fx_rise` | Physical reaction verbs (timing hooks: t, dur, …) |
| `fx_pop_in` / `fx_zzz` / `fx_ring` | Prop pop, floating Z's, alarm ring pulse |

Engine verbs (`template.py` `Film`): `caption`, `character`, `express`,
`move`, `rotate`, `shake`, `hop`, `flop`, `rise`, `zzz`, `prop` /
`prop_show` / `prop_hide`, `close_scene` / `fade`, `beat_grid`,
`render_click_track`, `build`.

## Layout rules (measured, don't guess)

- Caption block center y=1560 (lower third); keep characters and props
  above y≈1480 — the caption must never collide with the acting.
- Character feet anchor: standing gags at y≈1330, h≈760, x centered 540.
- Bed scenes: bed 860 wide at (60, 900); flopped Dave's feet anchor at
  (880, 1124) — head lands on the pillow.
- Caption fade-out tween **starts** at (t1 − 0.2), never at t1 — otherwise
  contiguous captions ghost over each other (verified bug class).
- Scene crossfades: old scene fades out (0.4s) while the new fades in —
  overlap the fades by ~0.3s, never hard-cut washes.

## Frame-design first, no guessing (user rule, 2026-10-31)

The viewport is fixed (1080×1920) — design px by px. SKETCH then ANIMATE:
design every keyframe as a still FIRST, then compile the approved stills
into motion. Every visual in the script must be described COMPLETELY — the
builder executes the spec and NEVER guesses what to draw.

## Engine economics (user rule, 2026-10-31)

Burn tokens building the ENGINE once so every future video costs almost
nothing: the engine carries the style (beat grid, caption system,
expression sequencing, reaction verbs); each video is just a design spec
with UNIQUE gags. Never cheap out on the engine to save a video.

## Files

- `template.py` — the engine (Film class: beats, captions, characters,
  reactions, click track, build)
- `motifs.py` — the visual vocabulary (importable, style-isolated)
- `script_example.py` — "Dave vs Monday Morning" (renders as-is)
- `prep_assets.py` — sprite sheet → cutout → peg-registered cells
- `assets/` — generated sprite sheet + `dave_<expr>.png` cells
- `example_build/` — built `index.html` + `clicks.wav` (+ vendored gsap/font)
- `renders/` — verified example render(s)
- `../_shared/` — gsap.min.js + Poppins (OFL)

## Provenance

- Grammar: original to this template (cartoon stick-figure gag reels),
  built 2026-11-01.
- Character art: 1 generation → 5-expression sprite sheet (media pipeline),
  rembg `u2net` cutout, peg-registered 900×900 cells, feet at y=880.
- First build: "Dave vs Monday Morning" (16s, 4 beats, 120bpm grid).
