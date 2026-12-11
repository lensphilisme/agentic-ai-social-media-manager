`/explode-view brake caliper`

# explode-view — reusable video template

A standalone template for **dark-premium exploded-view product videos**:
a product sits assembled center-frame → its layers separate vertically on
the beat with machined precision → numbered callouts (1, 2, 3…) fade in
with thin leader lines → the layers re-stack bottom-up with one metallic
latch click per dock. Near-black canvas, rim-lit coded isometric parts,
exactly one accent color (amber `#F5A524` — committed). No VO; ~16s.
Proven by the brake-caliper example (`script_example.py`, `renders/`).

## The 5 laws (the whole style in one paragraph)

1. **One product, one axis.** Everything separates along a single vertical
   dissection axis. No lateral drift, no rotation, no scatter.
2. **Machined motion.** `expo.out` to separate, `expo.inOut` to re-stack;
   tiny stagger (0.06–0.09s); parts travel like they're on rails. Zero
   bounce, zero overshoot — ever.
3. **Callouts are numbered evidence.** Chips 1…N in assembly order, thin
   leader lines with one machined elbow, alternating left/right; part
   names in small caps. They must be readable at a glance — that is their
   only job.
4. **Dark premium, one accent.** Near-black `#0B0D10`, rim-lit parts, and
   exactly one accent color. The accent marks numbers, one edge per part,
   and the confirmation flash — nothing else.
5. **Sound is mechanical.** One real recorded latch per dock, bottom-up;
   a single deep metal transient on the final dock. Silence everywhere
   else. No music bed, no whoosh wall.

## The iron rule: motifs are vocabulary, not a sequence

The part builders (`motifs.py`) and `script_example.py` are **examples of
the grammar, not a fixed show to replay**. Every new video gets **fresh
parts drawn for its own product** — same laws, new drawings. Reusing the
brake-caliper parts for a different product is a failure, even if the
choreography is correct.

## Making a new video (5 steps)

1. **List the layer stack** top→bottom in assembly order (3–7 layers),
   with mechanically sensible names (see below).
2. **Draw each part** with `iso_box` / `iso_cylinder` (or write a new
   `part_*` builder in `motifs.py`). Local coords, origin = part center.
3. **Copy `script_example.py`** → `script_myproduct.py`; fill the `LAYERS`
   table (exploded_y / assembled_y / side / anchor) and `BUILDERS`.
4. **Run it**: `python3 script_myproduct.py` → `example_build/index.html`
   + `example_build/audio.wav` (clicks land on the dock times the engine
   returns from `film.implode()`).
5. **Render + verify**: `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o video.mp4`
   (clear `renders/work-*` before re-rendering); mux the audio;
   `hyperframes validate --no-contrast`; inspect 2+ snapshot frames;
   `ffprobe` the duration.

## Defining a new product's layer stack

Each layer needs: `num` (1 = top), `name`, `exploded_y`, `assembled_y`,
`side` (`left`/`right` for its callout), `anchor` (the (x, y) point on the
part, in local coords, where the leader line lands).

- **exploded_y**: walk top→bottom accumulating half-heights + a parked
  gap (70px works). Brake caliper: body half 82/75 → piston at
  602+75+70+44 = 791; seal at 791+140+70+48 = 1048; pads at
  1048+50+70+7 = 1175; bracket at 1175+36+70+74 = 1355. Total span
  ~880px — fits 1080×1920 with the title at y≈250.
- **assembled_y**: nest the parts with slight overlaps so they read as
  one unit (caliper: uniform 58px spacing around center 960).
- **anchors**: pick a point on the part's silhouette edge facing its
  callout side (e.g. body `(170, 10)` for the right chip).
- **sides**: alternate `right, left, right, …` so leader lines never cross.

## Stacking (use explode-view motifs inside other videos)

`motifs.py` is a clean importable module: every builder is a pure
function with explicit params (position, size, colors, ids), no hidden
globals, no side effects on import, no dependency on `template.py`.

```python
import sys
sys.path.insert(0, "<motion-reels>/templates/explode-view")  # hyphenated dir: import by path
import motifs as ev
svg = ev.part_piston(gid="p1", accent="#35D3E8")   # any accent color
```

**Stackable motifs** (all return SVG strings, no CSS classes, fonts set
inline — nothing leaks into the host's styles):

| Builder | Params of note | Stable ids for your timeline |
|---|---|---|
| `iso_box(w,d,h,…)` | `palette`, `accent`, `rim`, `cx`, `cy`, `gid` | gradient ids `{gid}t/r/f` |
| `iso_cylinder(r,h,…)` | `palette` (+optional `body`/`rim` keys), `cx`, `cy`, `gid` | gradient ids `{gid}b/t` |
| `part_body/part_piston/part_seal/part_pads/part_bracket` | `accent`, palette overrides, `gid` | internal `{gid}…` |
| `callout_chip(num,name,x,y,…)` | `accent`, `panel`, `text`, `font`, `visible`, `gid` | `gid` |
| `leader_line(x1,y1,x2,y2,…)` | `elbow`, `color`, `width`, `hidden`, `gid` | `gid` |
| `title_block(title,subtitle,…)` | `cx`, `y`, `accent`, `text`, `font`, `visible`, `gid` | `gid` |
| `flash_rings(cx,cy,…)` | `accent`, `gid` | `{gid}0`, `{gid}1` |
| `axis_line(cx,y0,y1,…)` | `color`, `visible`, `gid` | `gid` |

**Constraints:**

- Callout chips + leader lines stack **anywhere**; they are position-explicit.
- The full layer-stack choreography (`Film.explode/implode`) needs
  **~600px of vertical room** for 5 layers at 70px parked gaps — scale
  `exploded_y` spacing down for shorter hosts.
- `hidden=True` (leaders) / `visible=False` (chips, titles) bake the
  hidden initial state; reveal with your own tweens. Baked-hidden leaders
  must be drawn via per-frame `attr: {stroke-dashoffset}` sets —
  CSS `strokeDashoffset` tweens do not interpolate under HyperFrames seek
  capture (verified).
- Moving a part? Wrap the builder's SVG in your own `<g>` and tween the
  **group's** x/y (never put a transform on the same element you tween —
  the `<g>` translate trap).
- Palettes (`CAST`, `STEEL`, `RUBBER`, `FRICTION`) are documented default
  dicts; pass your own to restyle.

## Motif builders (`motifs.py`, all pure functions returning SVG)

`iso_box`, `iso_cylinder` (30° dimetric primitives, baked gradients),
`part_body` (caliper casting + bore + bleeder screw + line port),
`part_piston` (hollow steel cylinder), `part_seal` (rubber ring),
`part_pads` (twin plates, backing + friction), `part_bracket`
(base bar + bolt ears), `callout_chip`, `leader_line`, `title_block`,
`flash_rings`, `axis_line`.

Engine (`template.py`, `Film`): the layer-stack model (`add_layer`),
`assemble` / `explode` / `callouts` / `implode` (returns dock times for
SFX), `restack_flash`, `title_block`, `axis_line`, `build`.

## Visual script (mandatory — write this before any build code)

Same rule as every studio template: every visual must earn its frame.
Before writing a new `script_*.py`, write `VISUAL_SCRIPT.md`: timestamp
→ what's on screen → what content it visualizes → why. The example's
plan is in `VISUAL_SCRIPT.md`. Frame verification is done AGAINST it —
"it renders" is not a pass. Frame-design first: the viewport is fixed
(1080×1920), design px by px, SKETCH then ANIMATE. Engine economics: the
engine carries the style; each video is just a design spec.

## Layout rules (measured, don't guess)

- Title block at y≈250; keep all parts below y≈470 and above y≈1430.
- Chips at x=190 / x=890, r=30; labels 24px under the chip.
- Leader lines: 2px, one 44px elbow, opacity 0.65.
- No live SVG filters (capture runs ~3x faster without them); no
  watermark, ever.

## Files

- `template.py` — the engine (Film: layer stack, choreography, build)
- `motifs.py` — pure-function visual vocabulary (also the stacking API)
- `script_example.py` — complete declarative example (brake caliper, 16s)
- `VISUAL_SCRIPT.md` — the example's shot-by-shot plan
- `audio/` — CC0 SFX copies used by the example (self-contained)
- `example_build/` — generated `index.html` + `audio.wav` (build artifact)
- `renders/` — verified example render(s)
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)

## Provenance

- SFX: `~/workspace/studio-assets/sfx-kit` (CC0 1.0, Wyzowl):
  `mechanical/mechanical-latch-heavy.wav` (dock clicks),
  `whooshes/whoosh-medium-soft.wav` (explode),
  `cinematic-hits/cinematic-metal-big.wav` (final clunk transient).
- Grammar: original to this template (product-breakdown genre study).
