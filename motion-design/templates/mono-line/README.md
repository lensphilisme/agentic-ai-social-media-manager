# mono-line

`/mono-line the quiet between stars`

A standalone template for **quiet poetic line-art videos**: near-black
canvas, thin white strokes drawn live, one poetic line per scene, ~60%
stillness. No voiceover, no karaoke, no generated art — the coded vector
engine carries everything. The draw-on is the star: a small leading dot
rides each stroke as it draws, then decelerates into rest.

## The 5 laws (the whole style in one paragraph)

1. **One drawing per scene, and the drawing IS the metaphor.** A dot and
   its orbit, a constellation, a wave, a circle — every stroke on screen
   visualizes the line it carries. Decorative shapes are trash.
2. **The draw-on is the star.** Strokes never fade/scale in; they draw via
   baked `stroke-dashoffset` attribute steps (CSS dashoffset never renders
   partial values under HyperFrames seek capture — verified). A small
   leading dot rides the tip, sine.inOut, decelerating into rest.
3. **One quiet caption per scene, never subtitles.** 40px Poppins, light
   gray, fades in (1.0s, slow) only AFTER the drawing completes; it is the
   only motion during the hold. No word timings, no ignition.
4. **Slow, then still.** 1.5–2.5s draw → caption → frozen hold. ~60% of
   runtime is stillness. Physics: sine.inOut for draws and fades, linear
   nothing, bounce never.
5. **Restraint is the palette.** `#060809` black, `#F2F5F6`/`#FFFFFF` lines
   at 2–4px, `#C9CFD3` captions. Exits: fade-through-black between scenes.
   Ambient bed (if any): a soft pad, 25–35dB under nothing, mixed to
   −16 LUFS — or silence. No watermark, ever.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) and `script_example.py` are **examples of
the grammar, not a fixed show to replay**. Every new video gets **fresh
visuals designed for its own content** — same laws, new drawings. Reusing
the example's exact motif sequence ("orbit → constellation → wave →
circle") for a different video is a failure, even if the grammar is
correct.

## Making a new video (5 steps)

1. **Write the script** as short poetic lines, one per scene (4–8 scenes,
   ~4–6s each). For each line, choose the geometric metaphor that IS the
   line (see the metaphor ladder in `~/workspace/custom-skills/visual-design/SKILL.md`).
2. **Write `VISUAL_SCRIPT.md` first** (mandatory): timestamp → what's on
   screen → what content it visualizes → why this visual and not another.
   No beat without a content justification. Frame-design first: the
   viewport is fixed (1080×1920) — design px by px, SKETCH then ANIMATE.
3. **Write `script_myvideo.py`**: copy `script_example.py`; rewrite the
   `film.caption(...)` calls (plain text, auto-breaks to ≤760px) and
   compose scenes from the motif builders below; set fades.
4. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4`
   (clear `renders/work-*` before re-rendering an edited HTML).
5. **Mux the bed** (optional): `ffmpeg -i out.mp4 -ss 0 -t <dur> -i pad.mp3
   -filter_complex "[1:a]volume=0.06,apad[a];[0:a][a]amix=..."` — then
   2-pass loudnorm to −16 LUFS / ≤−1.5 dBTP. Silence is also a valid choice.

## Motif builders (`motifs.py`, all return SVG + emit timeline JS)

| Builder | What it does |
|---|---|
| `m_dot` | A quiet dot fading in (beginnings, seeds, points) |
| `m_orbit` | Dot appears, ellipse orbit draws around it (systems forming) |
| `m_constellation` | Stars fade in, lines connect in a given order, one dot rides the whole journey (connection across distance) |
| `m_wave` | Sine wave draws left→right (rhythm, breath, frequency) |
| `m_grid` | Faint geometric grid draws in, staggered (structure, the unseen scaffolding) |
| `m_particles` | Field of faint dots drifting slowly (ambient texture, never the focus) |
| `m_circle` | One circle draws; optional `converge=` sparks drift inward first (return, wholeness) |

Helpers: `film.caption` (quiet per-scene caption), `film.close_scene`,
`film.fade`, `film.draw_on` / `film.draw_poly` / `film.dot_ride`
(seek-safe primitives), `film.lead_dot`, `film.js` (raw escape hatch).

## Stacking (use mono-line inside other videos)

`motifs.py` is a clean importable module: every builder is a standalone
pure function with explicit params, no hidden globals, no side effects on
import. Any video's build script can drop a motif into its own timeline:

```python
import sys
sys.path.insert(0, "motion-reels/templates")      # 1. templates on the path
from mono_line.motifs import orbit, constellation  # 2. import builders
svg, js = orbit("hx", cx=540, cy=800, rx=300, ry=210,
                t0=12.0, dur=2.0, dot_at=11.5)     # 3. splice svg + js in
```

Stackable motifs: `dot`, `orbit`, `constellation`, `wave`, `grid`,
`particles`, `circle` — plus the seek-safe primitives `drawable_path`,
`lead_dot_svg`, `draw_poly_js`, `dot_ride_js`, `draw_on_js` for custom
draws. Each returns `(svg, js)`; splice the SVG into your scene and the JS
lines into your timeline. NOT stackable (template-level): `caption`,
`close_scene`, `fade`, the Film shell — those are mono-line's scene
system, not vocabulary.

Constraints:

- **Pass a unique id prefix** (`p="hx"`) per use — builders never check
  for id collisions with the host.
- **Timing is absolute seconds** on the host timeline; builders take
  explicit `t0`/`t_stars`/`t_appear` hooks and create no scenes.
- **Dark background assumed** unless style params are passed: defaults are
  thin `#F2F5F6` strokes with a white leading dot — invisible on light
  backgrounds. For a light host, pass `stroke=` and `fg=` explicitly
  (style isolation: a stacked motif never leaks mono-line's palette into
  the host — every color/width is a param).
- **Timeline variable** defaults to `tl`; pass `tl_var="myTl"` if yours
  differs.
- **Determinism**: pass `rng=random.Random(seed)` for reproducible
  particle/spark layouts; without it the layout is nondeterministic.
- No SVG filters, no fonts, no external assets — motifs are pure
  SVG + GSAP strings.

## Layout rules (measured, don't guess)

- Top 25% of frame always empty. Motifs in the y 450–1250 band; **keep
  motifs above y≈1340** — the caption block (center y=1460) must never
  collide.
- Caption: 40px Poppins Regular, `#C9CFD3`, 1px letterspacing, ≤760px per
  line, ≤3 lines (asserted).
- Caption fade-in starts only after the scene's draw completes; fade-out
  occupies the last 0.8s of its duration.
- Scene crossfades go through black (0.4s); never hard-cut.

## Seek-safety (the rules that keep renders honest)

- HyperFrames captures by SEEKING: every initial hidden state is baked as
  an attribute at creation (`stroke-dashoffset="1"`, `opacity="0"`).
- No `onUpdate`, no `tl.call` for visual state — real tweens / precomputed
  `tl.set` steps only.
- Draw-on is ALWAYS `draw_poly`/`draw_on` (attribute dashoffset, baked
  per-frame). A `tl.to` on the CSS `strokeDashoffset` property stays hidden
  then pops in mid-tween — verified broken.
- Multi-subpath paths are split into single-subpath `<path>` elements
  before drawing (Chrome renders multi-subpath dash draw-ons as broken
  flashes — verified).
- SVG `<g>` translate trap: GSAP parses baked `translate()` into absolute
  x/y — tween absolute coords, never deltas.
- Bound all repeats; ffprobe-verify duration after any timeline edit. No
  live SVG filters.

## Files

- `template.py` — the engine (Film class, seek-safe draw-on, quiet captions, build)
- `motifs.py` — the 7 motif builders
- `script_example.py` — full declarative example ("the quiet between stars", 20s)
- `example_build/` — generated index.html + assets
- `renders/` — verified renders of the example
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)

## Provenance

- Grammar: distilled from a "minimalistic graphics" study (inspired by,
  never copied — no watermark, no borrowed identity).
- Engine techniques: verified empirically on this VM Oct–Nov 2026 (see
  `~/AGENTS.md`: attribute dashoffset, multi-subpath split, `<g>` translate
  trap, timeline duration trap).
- Example build: "the quiet between stars" (20s, `renders/`), verified with
  `hyperframes validate --no-contrast`, snapshot frame inspection, ffprobe.
