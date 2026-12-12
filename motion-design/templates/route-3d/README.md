# route-3d — reusable video template

`/route-3d home to the gym`

A standalone template for **3D-ish journey films**: a dark stylized map,
an origin pin that drops with a pulse, a route that draws itself along
the streets with a glowing dot leading the head, a destination pin drop,
and a premium ETA/distance card sliding up. Slow camera drift follows
the route head. ~14 seconds, satisfying, premium.

## The 5 laws (the whole style in one paragraph)

1. **The map is the stage, the route is the story.** One dark map fills
   the frame for the whole video; nothing else competes with it. Every
   visual sits ON the map or in the card zone — no floating decoration.
2. **The route draws itself, never fades in.** The line reveals via a
   seek-safe dashoffset bake with a glowing dot riding the head; the dot
   decelerates (sine.inOut) into each waypoint. Lines never pop or fade.
3. **Pins land with weight.** Gravity ease-in drop, one small rebound
   settle, expanding pulse rings on impact. Origin reads warm (gold),
   destination reads cool (cyan).
4. **The camera follows the head, gently.** Slow drift keeps the route
   head near the (540, 980) anchor; scale breathes 1.04→1.10. Never a
   hard cut, never a fast pan — the map glides.
5. **One card, one moment.** The ETA card slides up exactly once, after
   the destination pin lands, and holds to the end. Dark glass
   (`#0E1319` @ 95%), one gold divider, two numbers. No other UI.

## The iron rule: motifs are vocabulary, not a sequence

The motif emitters (`motifs.py`) and `script_example.py` are **examples
of the grammar, not a fixed show to replay**. Every new video gets
**fresh visuals designed for its own content** — same laws, new route,
new pins, new card copy. Reusing the example's exact motif sequence for
a different video is a failure, even if the grammar is correct.

## Making a new video (5 steps)

1. **Pick the route** as lat/lon waypoints (origin → turns → destination).
   Keep 4–8 waypoints; the engine smooths corners (Chaikin ×2).
2. **Build the map** (once per area): `cd assets && python3 build_map.py`
   — fetches OSM tiles (cached in `assets/tiles/`), dark-tints, writes
   `assets/map-dark.png` + `assets/map-meta.json`. To point the template
   at a NEW route in the same area, skip this; for a new city, edit
   `CENTER_LAT/CENTER_LON` in `build_map.py` and rebuild.
3. **Write `script_myroute.py`**: copy `script_example.py`; replace
   `WPS_LL`, pin labels, card title/numbers; retime beats; recompute
   camera keys (the `key()` helper centers any map point on screen).
4. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`
   `npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4`
   from a build dir containing `index.html` + `map-dark.png` +
   `gsap.min.js` + Poppins fonts (clear `renders/work-*` before
   re-rendering an edited HTML).
5. **Mix SFX** (real recordings from `~/workspace/studio-assets/sfx-kit/`):
   whooshes on pin drops, a soft whoosh under the route draw, a soft
   thud under the card. Mux with ffmpeg.

**Audio note (measured):** route-3d videos are sparse SFX over silence
(~2.8 s of sound in 14 s). The example ships the SFX at natural levels
(whoosh peaks −13.8 dBFS, integrated −31.9 LUFS, TP −13.8). Forcing
−16 LUFS integrated on this content pushes the pin-drop whooshes to
−1.5 dBFS peaks — the opposite of "subtle". If a future video adds a
VO or music bed, renormalize the full mix to −16 LUFS / ≤−1.5 dBTP.

## Visual script (mandatory — write this before any build code)

Every visual must earn its frame: each element on screen must directly
visualize the content of the frame it is in. A pin marks a real place,
the route IS the journey, the card IS the payoff. Decorative shapes that
don't serve the content are trash.

Before writing `script_myroute.py`, write `VISUAL_SCRIPT.md`: timestamp →
what's on screen → what content it visualizes → why this visual. Frame
verification is done AGAINST this script — "it renders" is not a pass.

### Frame-design first, no guessing

Viewport is fixed (1080×1920) — design px by px. SKETCH then ANIMATE:
`FRAMES.md` keyframe stills with exact px positions first, then compile
to motion. The builder never guesses.

### Engine economics

Burn tokens building the ENGINE once so every future video costs almost
nothing: `template.py` + `motifs.py` carry the style; each video is just
a design spec (waypoints + labels + card + camera keys).

## Map source (method A, committed)

**Real OpenStreetMap tiles, fetched once at BUILD time** (never at render
time — the comp only ever reads the local `assets/map-dark.png`).

- `assets/build_map.py` downloads a 5×8 grid at z15 around
  `CENTER_LAT/CENTER_LON` (default: San Marco, Jacksonville FL),
  respecting the OSM tile usage policy: ≤2 tiles/sec (0.5 s delay), a
  real `User-Agent`, one-time 40-tile pull, tiles cached in
  `assets/tiles/` so rebuilds are offline and instant.
- Dark tint is a color-segmentation pass (white roads + yellow/orange
  arterials → light lines; water → deep blue; parks → deep green;
  everything else → near-black), then a vignette + bottom shade for the
  card zone. Tuned against a real z15 tile; verified by eye.
- Rendered videos carry the required attribution line
  "© OpenStreetMap contributors" (bottom-right, baked into the layout).
- **Fallback (method B):** if any tile fetch fails, the builder emits a
  coded stylized dark street grid (seeded, deterministic) at the same
  1080×1920 — the template renders either way. `map-meta.json` records
  which method produced the map.

**Pointing at a new route:** same city → just change `WPS_LL` in your
script (lat/lon → px conversion reads `map-meta.json`, so it survives
map rebuilds). New city → set `CENTER_LAT/CENTER_LON`, delete
`assets/tiles/`, rerun `build_map.py`.

## Motif builders (`motifs.py` — all stackable, see below)

| Emitter | What it does |
|---|---|
| `emit_pin` | Gravity-drop pin + impact pulse rings + label chip |
| `emit_pulse` | Standalone expanding pulse ring(s), bounded count |
| `emit_route` | Route draw-on (glow + main + core) with leading dot + 2 trail dots; returns baked head positions for cameras |
| `emit_chip` | Small-caps label chip at a map point |
| `emit_eta_card` | Premium dark card: title + distance + ETA columns, slides up |
| `dot_svg` | Glowing dot primitive (hidden at creation) |

Helpers: `film.route`, `film.pin`, `film.chip`, `film.pulse`,
`film.eta_card`, `film.camera`, `film.js` (raw escape hatch).

## Stacking (using route-3d motifs inside other videos)

The motif vocabulary is a clean importable module — no side effects on
import, every visual choice an explicit parameter (position, size,
colors, timing), style isolated behind params whose defaults match
route-3d. Another video's build script can drop builders into any
timeline:

```python
import sys; sys.path.insert(0, "<motion-reels root>")
from templates.route_3d.motifs import emit_pin, emit_route, emit_eta_card
```

(The template dir is named `route-3d` with a hyphen, which Python can't
import; the `templates/route_3d/` shim package re-exports `motifs.py`
under the importable name.)

**Stackable:** `emit_pin`, `emit_pulse`, `emit_route`, `emit_chip`,
`emit_eta_card`, `dot_svg` — all six.

**The contract:** each emitter takes a `film` host that only needs four
methods — `film.js(str)` (append a GSAP statement), `film.esc(text)`,
`film.cam(svg)` (append SVG to the map/camera layer), `film.ui(svg)`
(append SVG to the screen-space overlay layer). route-3d's `RouteFilm`
is one such host; any other template adapts its film with a 4-method
shim. Pass your own `color`/`accent`/`font_family` and nothing of
route-3d's house style leaks into the host video.

**Constraints:**
- `emit_route` / `emit_pin` / `emit_chip` draw into `film.cam` — the host
  must provide a map or background layer of its own; the OSM tile layer
  (`map_layer`, `build_map.py`) is NOT stackable.
- `emit_eta_card` draws into `film.ui` and is positioned for 1080×1920 —
  pass `x/y/w/h` to reposition, or adapt for other canvases.
- `RouteFilm.camera()` (the drift rig) is route-3d-specific; stacked
  motifs don't need it.
- IDs must stay unique per timeline: pass distinct `pid`/`rid`/`cid`
  prefixes when stacking multiple motifs.

## Layout rules (measured, don't guess)

- Pins: tip at the exact map point; chip 58px below the tip.
- Card zone: y 1400–1800; route head anchor (540, 980) keeps the action
  clear of the card.
- Attribution: bottom-right, 20px, always on screen.
- Camera scale 1.04→1.10; translations are absolute GSAP x/y on `#cam`
  (no pre-existing transform — never deltas).

## Files

- `template.py` — the engine (RouteFilm: map layer, camera, film protocol)
- `motifs.py` — the 6 stackable motif emitters (source of truth)
- `route_3d/` — import shim (`templates.route_3d.motifs`) for stacking
- `script_example.py` — full declarative example (home → the gym, 14s)
- `example_build/` — example inputs/outputs (index.html + map + fonts)
- `assets/build_map.py` — tile fetch + dark tint + coded-grid fallback
- `assets/map-dark.png` / `assets/map-meta.json` — baked map + geo mapping
- `assets/tiles/` — cached OSM tiles (build-time only)
- `renders/` — verified example render

## Seek-safety notes (verified patterns)

- Route reveal uses baked per-frame `tl.set` on the `stroke-dashoffset`
  ATTRIBUTE — the CSS property does not interpolate under HyperFrames
  seek capture (verified: stroke stays hidden, then pops).
- Head/trail dot positions are baked per-frame `tl.set` (no
  MotionPathPlugin, no onUpdate, no tl.call for visual state).
- Pulse rings use `svgOrigin` in BOTH the set and the tween var sets.
- All repeats are bounded (2 pulses, fixed trail length); duration
  verified with ffprobe after every timeline edit.
