/big-number followers jan-sep 100000

# big-number — reusable video template

A standalone template for **data-punch videos**: white canvas, one GIANT
count-up number, a minimal line or bar graph drawing on beneath it,
one-line label. ~10s, ruthless minimalism: number, graph, label, nothing
else. Proven by the example: "followers Jan→Sep → 100,000"
(`script_example.py` → `renders/big-number-followers.mp4`).

## The 5 laws (the whole style in one paragraph)

1. **One number, nothing else competes.** White canvas, ink type, ONE accent
   (electric blue `#0F62FE`, committed). The accent only ever touches the
   graph and its dot.
2. **The landing is the whole video.** Count-up, graph endpoint, dot pop,
   impact SFX — all at the exact same frame. Weighted easing (fast start,
   decelerating into the final digit) so the landing FEELS expensive.
3. **Seek-safe or it doesn't ship.** HyperFrames captures by seeking: the
   count-up is precomputed `tl.set` text steps (no `onUpdate` — it never
   fires on seek), the graph draws via baked dashoffset ATTRIBUTE sets, no
   `tl.call` for visual state, all repeats bounded.
4. **Every visual earns its frame.** No axes, no gridlines, no decoration.
   The label names the number, JAN/SEP name the range, the line IS the story.
5. **Restraint is the palette.** Four colors: `#FFFFFF`, `#111111`,
   `#0F62FE`, `#8A8A8A`. No watermark, ever.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) are **examples of the grammar, not a fixed
show to replay**. Every new video gets **fresh visuals designed for its own
content** — same laws, new drawings. Reusing the example's exact motif
sequence for a different video is a failure, even if the grammar is correct.

## Making a new video (5 steps)

1. **Write the plain-words line:** `/big-number <label> <mon1>-<mon2>
   <target>` — e.g. `/big-number revenue q1-q4 2500000`.
2. **Feed the data:** monthly values as a Python list ending at the target
   (same units, e.g. thousands). No data? `synth_growth(target, n)` draws a
   deterministic smooth curve ending exactly on target — a fallback, not a
   first choice; real numbers beat synthesized ones.
3. **Copy `script_example.py`** → `script_myvideo.py`; set LABEL, MONTHS,
   TARGET, DATA, timing (T0, COUNT_DUR). Keep the landing sync: the graph's
   `dur` and the count-up's `dur` must be identical so the endpoint arrives
   exactly when the number lands.
4. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`, then from
   `example_build/`: `npx hyperframes render -f 30 --format mp4 -c
   index.html -o silent.mp4` (clear `renders/work-*` before re-rendering an
   edited HTML).
5. **Mix the tick track (optional)** with `Film.mix_audio(...)` (see
   Audio), then verify: `hyperframes validate --no-contrast`, inspect 2+
   snapshot frames yourself, `ffprobe` the duration.

## The count-up stepping method (read before touching)

`count_up(nid, target, t0, dur, steps=36)` in `motifs.py`:

- Step **times** are uniform: `t_i = t0 + dur·i/(steps−1)` (36 steps over
  6s ≈ one tick every 0.17s).
- Step **values** follow easeOutExpo: `v_i = round(target·(1−2^(−10·i/(N−1))))`
  — fast start (huge early jumps), decelerating into the final digit (the
  last steps tick by tens and ones, dense near the end).
- Values are then forced to strictly increasing integers ending EXACTLY on
  target (walk from the end: `v[i] = min(v[i], v[i+1]−1)`).
- Each step is one statement: `tl.set("#anum", {textContent: "12,847"},
  7.033);` — precomputed, deterministic, seek-safe. Commas via `fmt()`.
- The final step lands at `t_land = t0 + dur`. Sync everything to it: the
  line graph is drawn with the same `t0`/`dur` so its endpoint arrives on
  the same frame; `endpoint_pop` and the impact SFX fire at `t_land`.

## Stacking (using big-number motifs inside other videos)

`motifs.py` is a **clean importable module**: every builder is a standalone
pure function with explicit params (position, size, colors, timing hooks),
no hidden globals, **no side effects on import** (it patches nothing).
Builders return `(svg, js)` — inline SVG with inline presentation attributes
only (no CSS classes), so **no global styles leak into the host video**;
style params default to the big-number palette.

```python
from templates.big_number.motifs import line_graph
svg, js, (ex, ey) = line_graph("bn", [3, 5, 8, 13], t0=2.0, dur=3.0)
scene_svg += svg; timeline_js += js
```

(The template dir is `templates/big-number/`; `templates/big_number` is a
symlink so the dotted import path works. Either `import motifs` with the
template dir on `sys.path`, or the dotted path with `motion-reels/` on
`sys.path`.)

**Stackable motifs** (all take `tl=` for your timeline's variable name,
default `"tl"`, and a `p` id-prefix — pass a unique prefix per instance so
stacked ids never collide):

| Builder | Returns | Notes |
|---|---|---|
| `label` | `(svg, js)` | small-caps one-line label; `size`, `letter_spacing`, `color` params |
| `giant_numeral` | `(svg, js)` | the giant "0"; drive with `count_up` |
| `count_up` | `(js, times, values)` | the expo stepper; `t_land = t0 + dur` |
| `line_graph` | `(svg, js, endpoint)` | endpoint arrives exactly at `t0 + dur` |
| `endpoint_pop` | `(svg, js)` | dot pop + ring at any `(x, y, t_land)` |
| `bar_set` | `(svg, js)` | scaleY bars from baseline, svgOrigin-safe |
| `synth_growth` | `list[int]` | deterministic data fallback |

**Constraints:**

- The giant numeral defaults to ink `#111111` — it needs a light background
  unless you flip `ink=` (e.g. `ink="#FFFFFF"` on dark).
- `giant_numeral(size=None)` auto-fits via `font_path`, which defaults to
  big-number's bundled Poppins-Bold (resolved from the module's own path).
  Stacking without that font: pass `size=` explicitly or `font_path=` to a
  real bold TTF — it raises instead of guessing wrong.
- Motifs set `font-family="Poppins, sans-serif"` inline; the host page must
  provide the font or override `font_family=`.
- `line_graph` normalizes by `max(values)`: the endpoint sits at
  `(x1, y_top)` only when the last value is the max (true for growth data).
- Emitted JS references the timeline variable by name — if yours isn't
  `tl`, pass `tl="myTimeline"`.

## Audio (optional tick track)

No VO. The example places soft ticks on the final 8 count steps
(`click-hover-soft.wav` at −24 dBFS — faint) and one light impact exactly
at the landing (`impact-light-hard.wav` at −12 dBFS — felt, not loud), both
real CC0 recordings from `~/workspace/studio-assets/sfx-kit/`
(the sfx-bank carries no tick recording; the kit is the same studio-assets
tree, same "real recordings only" rule).

Levels are **absolute peak calibrations, not loudnorm**: on a near-silent
bed, loudnorm to −16 LUFS would apply ~+18 dB of gain and destroy the
subtlety — ticks would stop being ticks. `Film.mix_audio()` gain-stages
each event to its planned peak and asserts true peak ≤ −1.5 dBTP. (The −16
LUFS target applies to programs with continuous audio — VO, bed — not to
sparse SFX.)

## Motif builders (`motifs.py`, all return `(svg, js)`)

`label`, `giant_numeral`, `count_up`, `line_graph`, `endpoint_pop`,
`bar_set`, plus `synth_growth` and `fmt`. Engine (`template.py`): `Film`
(scene composition, timeline buffer, `sfx_at`, `write_sfx_plan`,
`mix_audio`, `build`).

## Layout rules (measured, don't guess)

- "100,000" auto-fits to 239px Poppins Bold at 940px max width (85% of
  frame — appropriately giant).
- Label: 44px Poppins, 16px letterspacing, y=600. Numeral baseline y=1050.
- Graph: x 140–940, y 1250–1620 (endpoint lands at (940, 1250)); month
  ticks 26px gray at y≈1698. Bottom 220px intentionally empty.
- Timeline duration = latest tween end (ring fade at t_land+0.7). After ANY
  timeline edit, verify with `ffprobe` — never assume.

## Files

- `template.py` — the engine (Film: scenes, timeline, SFX, build)
- `motifs.py` — stackable visual vocabulary (pure functions, no import
  side effects)
- `script_example.py` — complete declarative example (renders as-is)
- `example_build/` — generated `index.html` + `sfx_plan.json` (+ assets)
- `renders/` — verified example render(s)
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)
- `big_number` — symlink → `big-number` (dotted import path for stacking)
