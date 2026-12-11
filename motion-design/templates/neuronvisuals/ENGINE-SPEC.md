# ENGINE-SPEC — neuronvisuals template rebuild

The complete build spec for the implementation worker. Ground truth is
`../../neuronvisuals-study/STUDY-01.md` (0.1s reverse-engineering of the top
12 reels); every number below comes from it unless marked otherwise. The
implementation worker gets ONLY this doc + the study + DEVIATIONS.md — it
must not re-derive anything. Deviations of the old engine are listed in
DEVIATIONS.md and are not repeated here except where the fix needs stating.

## 0. Non-negotiables

1. **No watermark.** No `NEURONVISUALS` string, no substitute mark, no logo
   sting. `Film.build()` asserts the watermark string is absent from the
   emitted HTML. Our videos carry no watermark.
2. **SKETCH → ANIMATE.** A video is first specified as `FRAMES.md` —
   every keyframe a still with EXACT px positions of every element
   (viewport fixed 1080×1920), what each element looks like, and what
   content it serves. The engine compiles approved stills into motion.
   The builder NEVER guesses a visual; an undescribed visual = unfinished
   spec.
3. **Seek-safe (AGENTS.md hard rules).** All visual state via real tweens
   (`tl.to`/`tl.fromTo`/`tl.set`) or precomputed `tl.set()` steps. NO
   `onUpdate`, NO `tl.call` for visual state, NO `Math.random()` for
   visible state (seeded RNG in Python only). Initial hidden states baked
   at creation (inline `opacity="0"`, or `stroke-dasharray/dashoffset`
   for draw-ons). No live SVG filters — shading baked into gradients at
   build time, grain added at the ffmpeg mux step. Timeline duration
   bounded: every repeat/yoyo count computed from the video duration, so
   the longest tween ends at exactly the intended duration; verify with
   ffprobe after any timeline edit. **svgOrigin rule:** never
   `transformOrigin:"center"` (or any percentage origin) on asymmetric
   SVG groups — position via `tl.set` x/y/scale with `svgOrigin` at the
   computed px anchor. Caption fade-outs start at `tout − duration`.
4. **Motion grammar (measured).** Ease-out dominant (fast attack, soft
   settle). Anticipation before every accent (crouch before dive, wind-up
   before throw, plant before lunge). Beats on a 0.7–1.5s metronome grid
   (default 1.0s). Between beats, figures hold a subtle idle: ±2–3px
   vertical sine bob, ~2s period — NEVER frozen.
5. **Engine economics.** The engine carries the style (primitive library,
   caption engine, transition kit, camera rig); each video is a design
   spec with UNIQUE visuals. Invest in the primitives.

---

## 1. Global conventions

- **Viewport:** 1080×1920, origin top-left, +x right, +y down. All px as
  numbers (integers where the study measured integers).
- **Figure position** = feet point `(x, y)`. **Text position** = `(x, y)`
  where `x` is the `text-anchor` point and `y` is the ALPHABETIC BASELINE.
  Rects/ellipses = their SVG attributes as usual. Rotation = degrees,
  positive = clockwise on screen; pivot ALWAYS via `svgOrigin: "px py"`
  computed in Python — never percentage `transformOrigin` on SVG groups.
- **SVG rotate() sign trap (AGENTS.md):** limbs are drawn pointing DOWN
  from their joint. For an anatomical swing angle `a` (positive =
  forward/clockwise on screen), the SVG rotation must be `−a`, or limbs
  render mirrored. Decide the mapping once in `figures.py`, then
  frame-verify one LARGE-angle pose (dive apex, wave) — small angles hide
  the flip.
- **No baked translate on GSAP-positioned groups.** `#camera`, figure
  `#p_w` wrappers, digit strips, sliding doors: NO `transform="translate"`
  in the markup — position via `tl.set(..., {x, y}, 0)` with absolute
  targets thereafter. (GSAP parses a baked translate into its own x/y, so
  a later `x: 600` tween would be absolute 600, not +600.) Scale-only
  bakes on decorative inner groups are safe. Relative `"+="` strings are
  allowed ONLY when no other writer touches that property in overlapping
  time — `hyperframes check` lints this; the compiler (§5) serializes
  writers per property.
- **DOM layering** (bottom → top):
  1. `#stage` > `svg#world` > `g#camera` > `g.scene-*` (set pieces, in
     scene order) > `rect#dip` (dip-to-black overlay, scene only)
  2. `svg#ui` — labels, tickers, batteries, thought bubbles, thesis,
     twist. OUTSIDE `#camera`: camera moves and dip-to-black never touch
     UI (rank 5: labels/HUD persist through the dip).
  3. `rect#closer` — whole-frame fade, topmost.
  Z-order inside a scene: set < reflections < figures/props < dividers <
  diegetic micro-text. Twist caption renders ABOVE tickers (it covers the
  ticker — rank 1).
- **Type:** Silkscreen (in `_shared/`), rendered anti-aliased — use the TTF
  directly in SVG; do NOT pixelate. ALL CAPS everywhere. No serif/script/
  bold/outline on text. Letter-spacing: thesis 4–6px, labels ~6px, HUD
  ~2px.
- **Color tokens (measured):**

  | Token | Hex | Use |
  |---|---|---|
  | Void black | `#050505`–`#0B0B0B` | canvas (reel 2 is pure `#000`) |
  | Spotlight gray | `#1A1A1A`–`#2A2A2A` | light pools; warm variants in lamp scenes |
  | Figure lit | `#FEFDFC` | hero highlight |
  | Figure mid | `#C9C7C5` | gradient stop |
  | Figure shadow | `#7F7D7B` | gradient foot |
  | Figure dim | `#B2B2B4` class | losing side / background cast (~55–65%), no glow |
  | Meaning red | `#E83A30` / shaded `#B31F17` | default `meaning_color`: the ONE accent |
  | Gold | `#E8C547` class | meaning-color override (reel 3) |
  | Amber | `#F5A623` class | meaning-color override (reel 11) |
  | Basketball orange | `#C76327` | diegetic prop only |
  | Dirt | `#322B24` | cross-section sets |
  | Ice | `#202428` | rink sets |

  One MEANING color per video (default red); it always *means* — never
  decoration. `Film(meaning_color=...)` threads it through every
  primitive; motifs must never hardcode red.

---

## 2. Layout / region system (LOOKS-STUDY.md -- measured, not guessed)

The frame is three horizontal territories that NEVER mix. The collision
rule (zero violations observed in 10 reels): **text never shares the
figure's vertical band.** Enforced by `Film.register_zone()` at
build-script time -- violations raise `AssertionError` naming both
zones. Not suggestions.

```python
Layout(
    left_cx=270, right_cx=810,       # split side centers
    divider_x=540,                    # vertical divider x
    floor_y=1440,                     # feet land here (study: 1410-1485)
    figure_H=518,                     # default hero height (0.27H)
    caption_baseline=350,             # caption band 290-370
    label_pinned_y=325,               # pinned labels (no caption)
    ticker_band=(420, 750),           # tickers/HUD live here
    top_empty=290,                    # y < 290: ALWAYS empty black
    bottom_empty=1610,                # y > 1610: always empty black
    min_text_head_gap=90,             # target 300px+
    lane_label_drop=146,              # lane labels below the feet
    hud_margin=48,                    # bubble edge margin
)
```

- **Top band y 290–750: ALL text** (captions, labels, tickers, bubbles).
  `register_zone(kind="top")` asserts 290 ≤ y0 and y1 ≤ 750.
- **Figure zone y 380–1500:** heads stay below y=380 while text is up
  top. `figure()` registers kind="figure" (rest-pose body bbox, top
  inflated by the 90px min gap); "top" zones may never intersect it.
- **Figure scale classes** (`figures.HERO_H=518` 0.27H / `MEDIUM_H=346`
  0.18H / `SMALL_H=269` 0.14H). Split pairs leave 108–162px between
  figure bboxes.
- **Label variants:** pinned (`label_pos()` → ~325); follow-head (R5:
  `hud.follow_label()`, baseline = `Film.head_top(pid)` − 90,
  kind="follow"); lane labels (R3: `hud.lane_label()`, ~146px below the
  feet, never beside the figure, kind="floor"); diegetic counters ON
  props (`hud.counter(kind="diegetic")`, `hud.numeral()` ~77px giants).
- `layout.thesis_y()` → `caption_baseline` (350). Explicit `y=` overrides.
- `layout.ticker_pos(x, y)` → explicit pass-through; the engine never
  invents a ticker position (asserted inside the 420–750 band).
- Thesis auto-fit: shrink font until width ≤ 750px (PIL measure),
  cap-height target 20–30px (fs ≈ 28–40 for Silkscreen), floor fs 18.
- Labels: cap-height ~19px → fs ≈ 26, letter-spacing 6px. Tickers: label
  part fs 16–20, NUMBER part larger (fs 24–32, rank 2: number bigger than
  the "DAY" unit label).
- **Stage fullness** (study average 5–6 concurrent layers): textured
  floor (`props.floor`: bokeh/cracked/rings, y 1440–1700 -- never flat
  black) + figure reflections (fade by ~1700) + set furniture OR
  text-as-props OR giant diegetic numerals + particles (`fx.dust`) /
  glow (`fx.glow`) + ONE red accent on the meaning-beat.

---

## 3. Primitive catalog

For EACH primitive: Python signature, parameters + defaults, px-precise
construction notes, and the exact GSAP it emits. All times in seconds.

### 3.1 `figures.py` — parametric figure builder + poses + motion

#### `figure(p, x, y, H=None, pose="stand", dim=False, glow=None, reflection=True, variant="mannequin") -> svg`

`H` defaults to `film.layout.figure_H` (518 = 0.27H hero, LOOKS-STUDY.md).
Scale classes: `figures.HERO_H=518` (0.27H, acting figure), `MEDIUM_H=346`
(0.18H, set shares the frame), `SMALL_H=269` (0.14H, lanes/crowds).

`figure()` registers a kind="figure" collision zone (rest-pose body bbox;
top inflated by the 90px min text-head gap). `Film.head_top(pid)` returns
the rest-pose head-top y for follow-label pinning. Poses that throw the
body far from rest (bend, glide, deep knee_bend) need author
frame-verification against the HUD.

Parametric white-clay figure. Feet at local `(0,0)`. Proportions of
standing height `H` (measured):

- head: sphere d = 0.14H, center at `(0, −0.87H)`
- torso: capsule 0.40H long × 0.13H wide, `rx = 0.065H`, spanning
  y ∈ [−0.80H, −0.40H]
- arms: 0.35H long, width 0.06H; shoulder pivots at `(±0.065H, −0.76H)`;
  forearm groups hinged at elbow (0.19H below shoulder)
- legs: 0.40H long, width 0.06H; hip pivots at `(±0.035H, −0.38H)`;
  shin groups hinged at knee (0.20H below hip)
- outline: `stroke #141414`, width `max(2, 0.01H)`

Construction:

- Shading: ONE vertical `linearGradient` per figure
  (`x1=0 y1=0 x2=0.35 y2=1`): `#FEFDFC → #C9C7C5 (55%) → #7F7D7B`.
  Lit top-left. Baked at build time — no filters.
- Hero glow (`glow=True`, default when `dim=False`): baked halo — an
  `<ellipse cx=0 cy=−0.5H rx=0.30H ry=0.55H>` with a radial gradient
  `white 0.22 → transparent`, drawn BEHIND the figure group. (No SVG
  blur filter — halo is the seek-safe approximation; see §9 OPEN-1.)
- Dim variant (`dim=True`): palette scaled to ~60% brightness
  (`#D8D8DA → #B2B2B4 → #7E7E80`), NO halo, no reflection boost. Casting
  decision from frame 1 — the "losing" side renders dim the whole video
  (except battery-driven slumps, which animate on the bright figure).
- Reflection (`reflection=True`, for ice/wet/polished floors): `<use
  href="#p_body" transform="translate(0, 2) scale(1, -0.85)" opacity="0.4"
  mask="url(#p_refmask)"/>` where the mask is a `linearGradient`
  white→black fading to 0 at 0.5H below feet (masks are not filters —
  allowed). Extends ~0.5H below feet, slight vertical squash (0.85).
  Drawn BEFORE (below) the figure.
- Contact shadow: ellipse `rx=0.33H ry=0.05H`, black 0.5, at y=+0.03H.
- DOM: `g#p_w` (world position; NO baked transform; `tl.set x/y` at t=0)
  > `ellipse` shadow + `use` reflection + `g#p_tilt` (whole-body rotation,
  0 pivot at feet via svgOrigin `"x y"`) > `g#p_body` (idle bob +
  squash) > part groups, each part an inner group with a NAMED pivot:
  `#p_head` (neck), `#p_armL/R` (shoulder), `#p_foreL/R` (elbow),
  `#p_legL/R` (hip), `#p_shinL/R` (knee).
- Emits: `tl.set("#p_w", {x, y}, 0)` and applies `pose` at t=0 via
  `pose()` below (absolute joint angles, `svgOrigin` at joint px).
- `variant="mannequin"` default. `variant="dog"` and
  `variant="human"` are extension hooks — the implementer provides the
  same joint-group contract (named pivots, feet-origin) so all motion
  primitives keep working. Rank 7 dogs and rank 9 clothed human prove
  variants are needed; they are NOT in the first build unless cheap.

#### `POSE_LIB` — required poses

`pose(p, name_or_angles, t, dur=0.3, ease="sine.inOut")`: `name_or_angles`
is a key into `POSE_LIB` or a dict `{joint: deg, "root_dy": px,
"root_rot": deg}`. Emits one `tl.to` per joint with ABSOLUTE rotation
targets and `svgOrigin` at that joint's px anchor (computed from H and
the figure's base x/y — anchors move with `#p_w`, so compute anchor =
base + local). `root_dy`/`root_rot` target `#p_w`/`#p_tilt`.

Angle convention: degrees, positive = clockwise on screen (anatomical
"forward swing" for limbs drawn pointing down = SVG rotation `−a` per
the sign trap — the implementer bakes the sign ONCE inside `pose()` and
documents it; authors always write anatomical angles).

Required poses (implementer designs exact angles; keep neutral = 0):
`stand, sit, kneel, bend, crouch, cling, dig, skate, aim, shoot,
run_a, run_b, walk_a, walk_b, plant, glide, slump1, slump2, slump3,
asleep, sit_up, clink, embrace, wave, point, carry, look_down`,
plus the confident gesture kit: `talk_a, talk_b` (alternate on yap
beats), `proclaim, pump, shrug, dismiss, point_up`.

POSE READABILITY (LOOKS-STUDY.md): the spine angle is the whole story.
Confident/winning = vertical spine + head up (every gesture above keeps
the spine near-vertical, head level-or-up, legs planted, arms in a clear
silhouette). Defeated/losing = spine folded >45deg forward + head down
(`slump1/2/3` = head_drop → shoulder_fall → knee_bend, cumulative,
joint-articulated). Brightness = status (dim variant). Action poses
(pump, proclaim, hammer windup) FREEZE at apex ≥0.3s before release.

#### Motion primitives (all seek-safe; all targets absolute)

- `idle(p, t0=0, t1=None, amp=2.5, period=2.0, phase=0.0)` — the
  universal idle. `t1` defaults to film duration. Emits on `#p_body` y:
  optional phase lead-in `tl.to(y: -amp*phase, dur=phase*period/2,
  ease="sine.inOut")`, then `tl.to(y: "-=amp", dur=period/2,
  ease="sine.inOut", yoyo=True, repeat=K)` with
  `K = round(2*(t1-t0)/period) - 1` (bounded — never `repeat: -1`, which
  would stretch the timeline to infinity). Phase offsets per figure so a
  crowd doesn't bob in sync. CONTRACT: idle owns `#p_body` y; ALL other
  vertical figure motion goes on `#p_w`. The compiler (§5) auto-applies
  idle to every figure over `[0, duration]` minus declared `no_idle`
  windows (dives, climbs, walk-offs); `walk()`/`run_cycle()` require
  their window in `no_idle`.
- `walk(p, t0, dur, dx, step_hz=2.0)` — 38–60px/s screen speed
  (mid-ground; author picks `dur = |dx|/speed`). Root: ONE
  `tl.to("#p_w", {x: x0+dx, dur, ease: "none"})` (linear). Limbs:
  keyframed `pose()` alternation `walk_a`/`walk_b` at `step_hz`
  (sine.inOut, no slide illusion — feet plant). Body: 2px bob is
  FORBIDDEN here (idle owns `#p_body` y) — put the walk bob on `#p_w`
  y as small `"+="`/`"-="` pairs INSIDE the walk window only (no
  overlap with other `#p_w` y writers; compiler serializes).
- `defeat_staged(p, stages, direction=1)` — M17 staged defeat
  (LOOKS-STUDY.md): `stages=[(t, name), ...]`, name in `head_drop` /
  `shoulder_fall` / `knee_bend` (or a raw `{joint: deg}` dict). The head
  drops first, then the shoulders round, then the spine FOLDS and the
  knees give -- joint-articulated absolute targets, 0.5/0.55/0.6s
  `power2.inOut`, each stage landing on a HUD tick. `direction=+1`
  folds toward +x, `-1` toward -x (fold inward by default). Replaces the
  old diagonal `slump_staged` (kept as a deprecated mapper).
- `walk_off(p, t0, dist=250, direction=1)` — M3. Stand 0.2s (tiny
  anticipation: `tl.to #p_w y: y0-4, 0.2, power2.out`), then
  `tl.to("#p_w", {x: x0+direction*dist, dur: 0.5, ease: "power2.in"})`
  (accelerating), with `fx.smear` ghosts on for the 0.5s. Then the
  figure keeps walking into darkness (author extends or fades).
- `run_cycle(p, t0, dur, dx)` — like `walk` with `run_a`/`run_b`,
  step_hz ≈ 3, slight forward `root_rot`.
- `dive(p, t0)` — M11. Plant/crouch anticipation 0.3s (`pose plant`,
  `power2.in`), launch 0.2s (`tl.to #p_w` toward target start,
  `power3.out`), extended glide 0.6s (linear x across the gap,
  `pose glide`, `fx.smear` on), land: slide ease-out 0.4s
  (`power2.out`) + arm raise (`pose`).
- `climb(p, points, t0, speed=900)` — M10. Per segment:
  `tl.to("#p_w", {x, y, dur: dist/900, ease: "none"})` (near-linear),
  then a 0.2s settle (`power2.out`, y −6px). Beat-pauses are author
  gaps between segments. Final: `pose` stand + look_down.
- `slump_staged(p, stages)` — M17. `stages = [(t, dy, rot), ...]` (2–3
  tied to HUD ticks): each `tl.to #p_w y += dy` + `tl.to #p_tilt
  rotation += rot` (svgOrigin at feet), `sine.inOut`, 0.5–0.8s.
- `lunge(p, t0, dist=35)` — M12. 0.2s snap (`power3.out`, ease-out),
  hold 0.1s, rock back 0.3s (`sine.inOut`). Bark marks / leash handled
  by the video's prop code via `fx.flash`.
- `aim_sway(p, target_id, t0, t1, amp=10, period=1.0)` — M13. Bounded
  `tl.to` yoyo sine on the laser-dot prop, ±10px, ~60f period. NEVER
  releases (the gag) — no payoff tween on the dot.
- `shoot_cycle(p, ball_id, t0, hoop_x, hoop_y)` — M14. grab 0.3s → shoot
  0.4s (`pose shoot`) → ball arc 0.6s: ball x linear, ball y TWO tweens
  (up `power2.out` 0.3s, down `power2.in` 0.3s — gravity without
  onUpdate) → swish+drop 0.3s → counter tick via `hud.counter`.
- `hop(p, t0, h=44)`, `fall(p, t0, direction=1)`, `move_to(p, x, y, t0,
  dur=0.3, ease="power2.inOut")` — absolute targets on `#p_w`
  (fall also rotates `#p_tilt` to ±78° then bounce-settles to ±70°).
- `pose_arm/pose_head` — thin wrappers over `pose()` for single joints.

### 3.2 `hud.py` — pixel-HUD kit

All text: Silkscreen, ALL CAPS, anti-aliased, `fill` white unless
stated. All HUD lives in `svg#ui` (outside `#camera`).

ENFORCED ZONES: every builder below registers a layout zone via
`Film.register_zone()` -- "top" elements must sit inside y 290-750 and
may never intersect a "figure" zone (90px min text-head gap, target
300px+). Violations raise `AssertionError` naming both zones. The twist
is exempt (rank-1 gag: it may cover tickers).

- `label(p, text, x, y, fs=26, ls=6, t0=0, tout=None, anchor="middle")`
  — character label. Baked `opacity="0"`; `tl.set opacity 1` at `t0`;
  if `tout`: fade starts at `tout − 0.25` (`tl.to opacity 0, 0.25`).
  Position from `Layout.label_pos()` or explicit — never a constant.
- `ticker(p, x, y, unit, value_fs=30, unit_fs=18, pad=0, t0=0,
  layout="stacked")` — diegetic counter with VERTICAL ODometer ROLL
  (M4). Construction: unit text (fs `unit_fs`) + digit columns below
  it (`stacked`) or right of it (`inline`). Each column: `clipPath`
  rect (w = digit advance, h = cell) + `<g class="strip">` with ten
  `<text>` 0–9 stacked at `y = i*cell`. Digit advance and cell height
  measured in Python via PIL on the Silkscreen TTF (fixed-width face —
  measure `"0"`). NO baked translate on strips; `tl.set(strip, {y:
  -d0*cell}, t0)`. `ticker_roll(p, t, value)`: per column
  `tl.to(strip, {y: -d*cell, duration: 0.22, ease: "power2.out"}, t)`
  (12–18f ease-out; carries handled naturally per-column).
  `layout="inline"` puts the (larger) number right of the unit
  (rank 2: DAY **310**).
- `counter(p, x, y, prefix="#", fs=24, t0=0)` — simple integer readout
  (`#1 → #11 → #15`, rank 6); `counter_set(p, t, v)` = `tl.set`
  textContent (discrete; no roll for small counts).
- `battery(p, x, y, label, w=150, h=20, t0=0)` + `battery_set(p, t,
  frac, dur=0.4)` — M5. Label text + `%` text + meter rect + fill rect.
  Fill: `tl.to(fill, {attr: {width: (w-8)*frac}, duration: dur,
  ease: "power2.out"}, t)` (smooth tween between stepped values).
  `%` text: discrete `tl.set` textContent at `t`. Color rule: fill AND
  `%` text turn meaning-red when `frac <= 0.10` (measured threshold;
  20% is WHITE), else figure-white. Steps every 0.5–1.0s, ±20%/s
  typical.
- `clock(p, x, y, t0)` + `clock_set(p, t, "6:59 AM")` — red digital
  clock (rank 8: red = time passing). Discrete `tl.set`.
- `thought_cascade(p, x, y, bubble_w=360, size=19, lh=40, t0=0)` +
  `thought_add(p, t, text)` + `thought_reset(p, t, keep=2)` — M6.
  Dark rounded cloud bubble baked behind. Each line: fade/slide in
  0.3s at stack end (`tl.to opacity 1 + y −8px settle`). Brightness:
  newest opacity 1.0, older `max(0.25, 1 − 0.10*age_lines)` — graded,
  re-emitted as `tl.to opacity` on every add. `thought_reset`: all but
  first `keep` lines fade out 0.4s (rank 8 resets to 2 lines by 13s).
- `divider_v(p, x=540, y0=700, y1=1500)` — thin vertical line
  (rank 12: x≈540, y 700–1500, `#2E2E2E` 2px). `divider_band(p, y,
  h=64)` — horizontal band divider carrying a centered ticker
  (rank 2: DAY band at y≈955).
- `speech_bubble(p, x, y, text, t0, tout=None)` — diegetic micro-text
  ("!", "OK?", bark "<" marks): rounded rect + text, pop-in 0.15s,
  `fx.flash` for apex flashes. MARGIN CLAMP: the bubble is clamped
  inside `[hud_margin, 1080-hud_margin]` (48px) and above y=64, then
  zone-registered -- breathing room is enforced, not hoped for.
- `bubble_grid(p, texts, x0, x1, row_ys, fs=22, t0=0, dt=0.8)` — a pile
  of bubbles laid out with REAL margins: texts flow into rows, each
  row evenly spaced across `[x0+margin, x1-margin]`; staggered
  appearance; no two bubbles overlap, none touches the frame edge.
- `follow_label(p, text, x, head_top_y, ...)` — R5 overhead variant:
  baseline pinned at `head_top - 90` (`Layout.label_follow`);
  kind="follow" (no top-band assert; the 90px gap is enforced).
- `lane_label(p, text, x, feet_y, ...)` — R3 stacked-lane label: ~146px
  BELOW the feet (`Layout.lane_label_drop`), never beside the figure;
  kind="floor".
- `counter(..., kind="top")` — kind="diegetic" puts it ON a prop (R8
  desk fronts) instead of the top band.
- `numeral(p, x, y, value, fs=77, t0=0)` + `numeral_set(p, t, v)` —
  giant diegetic numerals (R3: ~77px tall hit counters on the set);
  kind="diegetic".

### 3.3 `camera.py` — seek-safe camera + scene manager

`svg#world` contains exactly one `g#camera` (no baked transform;
`tl.set` at 0). All scene content lives inside it; all UI outside it.

- `camera_pan(t0, dur, dx, dy=0)` — tracking pan (rank 10):
  `tl.to("#camera", {x: dx, y: dy, duration: dur, ease: "none"}, t0)`.
  Linear, never shaky. Subject stays ~center-x; the world scrolls
  (author draws the scrolling world — lane numbers, crowd — wide
  enough to cover the pan).
- `camera_pullback(t0, dur, s_from, s_to, cx=540, cy=960)` — slow
  reveal (rank 3, ~7s): `tl.to("#camera", {scale: s_to, svgOrigin:
  "cx cy", duration: dur, ease: "none"}, t0)` after `tl.set` scale
  `s_from` at `t0`. Linear.
- `camera_zoom(t0, dur, s_from, s_to, fx, fy, tx, ty)` — macro→wide
  (rank 11, ~2s): scale tween + x/y recenter tween, both linear,
  `svgOrigin "540 960"`.
- `camera_reset(t)` — `tl.to("#camera", {x:0, y:0, scale:1,
  duration: 0.01}, t)`.
- Rule: STATIC PER SHOT; cut between 1-3 framings, never smooth zooms
  (LOOKS-STUDY.md: ~70% static wide, ~30% closer re-staging cut at the
  finale). Re-stage via a second scene + hard cut (`show_scene` /
  `hide_scene`), not `camera_zoom`. `camera_pullback`/`camera_zoom` are
  measured exceptions, not the default grammar. NEVER handheld/shake.
- `scene(sid, svg_inner, t0=0)` — appends `<g id="scene-{sid}"
  opacity="0|1">` inside `#camera`. `show_scene(sid, t, fade=0.0)` —
  hard cut default (`tl.set` opacities); `fade>0` = real opacity
  tweens. Rank 5's party→home is `dip_to_black` + `show_scene`
  (hard cut under the dip), NOT a crossfade.
- `lighting_ramp(sid, t0, dur, color_to, op_to)` — lighting change with
  a STATIC camera (rank 8 night→dawn): overlay rect inside the scene,
  `tl.to(rect, {fill: color_to, opacity: op_to, duration: dur,
  ease: "none"}, t0)`.
- `framed_callback(p, x, y, w, h, scene_svg, label, t)` — rank 11's
  payoff: the earlier scene hung on the wall as a framed painting.
  Construction: frame rects + `<use>`/inline miniature of the scene
  SVG + caption label; pop-in via `fx.pop`.

### 3.4 `transitions.py`

- `dip_to_black(t, down=0.2, hold=0.1, up=0.2)` — M7. `rect#dip`
  (1080×1920, black, baked `opacity="0"`) is the LAST child of
  `#camera` (above scenes, below UI). `tl.to("#dip", {opacity: 1,
  duration: down, ease: "power2.in"}, t)` → `tl.to("#dip", {opacity: 0,
  duration: up, ease: "power1.out"}, t+down+hold)`. Scene goes
  bright→black→bright; labels/HUD/thesis (outside `#camera`) persist.
  Default total 0.5s (12/6/12f @60fps); rank 5's faster 0.4s variant
  via `dip_to_black(t, 0.17, 0.06, 0.17)`.
- `closer(t_start=None, dur=0.5)` — M8. `rect#closer` topmost over
  `#stage`, baked `opacity="0"`. `tl.to("#closer", {opacity: 1,
  duration: dur, ease: "power1.in"}, t_start)`; `t_start` defaults to
  `duration − 0.5`. Hold before the fade is an explicit author
  parameter (`hold=0.0` default — the fade starts the moment the
  tableau completes; rank 1 passes `hold≈4.0` because its payoff lands
  at 8.2s).
- Hard cuts: `show_scene(..., fade=0.0)`.

### 3.5 `fx.py` — blur/smear, trails, vibration, bursts

- `glow(p, x, y, rx, ry, color="#FFFFFF", opacity=0.18, t0=0,
  tout=None)` — baked radial-gradient glow ellipse (LOOKS-STUDY.md
  fullness layer 5: moon/lamp/phone-glow atmosphere). No live filters.
- `dust(p, x0, x1, y0, y1, n=40, t0=0, dur=12, seed=7, ...)` — seeded
  atmosphere particles (rain/debris/dust bokeh -- never a flat void).
  One linear drift tween per particle (absolute targets), deterministic
  via `random.Random(seed)`.
- `smear(p, target_id, t0, t1, dx, dy, ghosts=3, peak=0.25)` — the
  seek-safe motion-blur approximation (real shutter blur is impossible
  under seek capture). `ghosts` `<use href="#target_id">` copies with
  BAKED translate offsets at fractions `−0.25/−0.5/−0.75 × (dx, dy)`
  (behind the velocity vector), baked `opacity="0"`. `tl.set(opacity=
  peak)` at `t0`, `tl.to(opacity=0, 0.15)` at `t1`. Because `<use>`
  clones the LIVE animated target, ghosts track it correctly through
  the move. Opacities 0.15–0.25. Use on: walk-offs (M3), spear flights
  (M9), dive glides (M11), fast ascents (M10).
- `smear_rot(p, target_id, pivot_xy, t0, t1, spread=8, peak=0.2)` —
  rotational smear for head shakes / bark-lunges: two `<use>` ghosts
  with baked `rotate(±spread)` about the pivot.
- `scratch_trail(p, path_d, t0, dur)` — M21, motion drawn into the set
  (rank 4 skate scratches accumulate, never fade). Path with baked
  `stroke-dasharray = L`, `stroke-dashoffset = L` (hidden at creation);
  `tl.to(path, {stroke-dashoffset: 0, duration: dur, ease: "none"},
  t0)`. Persistent — no fade-out.
- `vibrate(p, target_id, glow_id, t0, t1, amp=3, hz=15)` — M22 (rank 11
  phone). Precomputed `tl.set` x/y steps every `1/hz` s with seeded
  ±`amp`px offsets (deterministic — seeded in Python, never
  `Math.random`). Red glow pulse: `tl.to(glow, {opacity: hi,
  duration: 0.2, ease: "sine.inOut", yoyo: True, repeat: K})`, K
  bounded by `(t1−t0)`.
- `burst(p, x, y, n, color, t0, spread=160)` — seeded particle burst
  (hearts, sparks): `tl.set` visible + `tl.to` outward drift
  (`power2.out`, 0.9s) + fade. Opt-in only (rank 7's label switch has
  NO burst — don't decorate).
- `flash(p, target_id, t, dur=0.1)` — opacity blink for bark "<" marks
  at lunge apex, "!" bubbles.
- `pop(p, target_id, x, y, anchor_xy, t0, dur=0.3)` — svgOrigin-safe
  pop-in replacing the old `prop()`: `tl.set(el, {x, y, scale: 0.01,
  svgOrigin: "ax ay", opacity: 0}, t0)` →
  `tl.to(el, {opacity: 1, duration: 0.12}, t0)` →
  `tl.to(el, {scale: 1, duration: dur, ease: "back.out(2)"}, t0)`.
  Absolute targets, anchored pivot — no smoothOrigin trap.

### 3.6 `template.py` — Film (composition surface)

```python
Film(title, duration, assets_dir="../_shared", seed=7,
     meaning_color="#E83A30", beat=1.0)
```

- Owns: `#stage` assembly (`svg#world` + `g#camera` + `rect#dip`,
  `svg#ui`, `rect#closer`), `Layout`, caption engine, `build()`.
- `film.stage()` — emits the stage skeleton: void background
  (`#050505`–`#0B0B0B`), ONE baked-radial spotlight pool behind the
  action (no live gradients animating — static), wall/floor split at
  `layout.floor_y` (1440) with a floor sheen band (texture comes from
  `props.floor()`, per-scene), mild vignette (baked radial). Top 0–290
  stays empty. NO watermark.
- `film.thesis(text, t0=0.0, tout=None, y=None, fs=None)` — OPTIONAL
  and schedulable. Auto-fit ≤750px, cap-height 20–30px, ls 4–6px,
  centered, `y` defaults to `layout.thesis_y()`. Fade-in 0.3s at `t0`
  (baked `opacity="0"`); if `tout`, fade-out starts at `tout − 0.3`.
  May arrive mid-video (rank 8). Absent entirely in thesis-less videos
  (8/12) — the argument is carried by labels + action.
- `film.twist(text, t, y=None)` — M19. Second line fades/slides in
  BELOW the thesis (`y` default = thesis baseline + 44px, or 560 in the
  top band when there is no thesis): `tl.to` opacity 0→1 + y `-18`,
  0.3s `power2.out`. Existing text does not move. Renders in `svg#ui`
  ABOVE tickers (covers them — rank 1). Exempt from the zone system.
- `film.head_top(pid)` — rest-pose head-top y (feet − 0.94H), for
  follow-label pinning.
- `film.set_piece(p, svg, t0=0.0)` — registers set dressing; returns
  the svg. THE SET-DRESSING LOCK: `build()` scans the timeline and
  fails LOUD if any locked piece is faded (`tl.to` opacity 0) or
  hidden (`tl.set` opacity 0 after t0). Once introduced, the set
  persists across all beats.
- `film.figure(...)`, `film.camera_*`, `film.dip_to_black`,
  `film.scene/show_scene`, `film.hud.*`, `film.fx.*` — thin
  re-exports so `from template import Film` remains the single import
  surface.
- `film.build(out_html)`:
  1. Appends `closer()` (explicit `hold` param, default 0).
  1b. Runs the set-dressing lock scan (§3.8).
  2. Computes the latest tween END across all statements; asserts
     `<= duration` (the duration trap — a stray `repeat: 2` on a long
     tween must fail LOUD here, not in ffprobe).
  3. Warns if `duration > 14` ("rank-11 exception — 18s max"),
     asserts `duration <= 18`.
  4. Asserts `"NEURONVISUALS"` (any case) not in the HTML — the
     no-watermark guard.
  5. Emits HTML with `@font-face` Silkscreen, `gsap.min.js`,
     `window.__timelines = {main: tl}`.
  6. Prints statement count. (Duration verified separately with
     ffprobe — §8.)

### 3.7 `motifs.py` — the 8 scene devices (blocking/timing SKELETONS)

Rewritten onto the new primitives. Each is a timing/blocking skeleton —
fresh visuals per video (iron rule). Signatures:

- `m_split_duet(p, left_label, right_label, layout="vertical",
  t0=0.0)` — `layout`: `"vertical"` (divider line), `"band"`
  (horizontal ticker band), `"none"` (set itself divides: two cliffs,
  two beds, two hoops). Labels via `hud.label` at
  `layout.label_pos()`; figures placed by the script.
- `m_ticker(p, unit, events, region, ...)` — `events=[(t, value)]`;
  emits `hud.ticker` + `ticker_roll` per event. (Thin wrapper.)
- `m_hud_battery(p, label, events, x, y, ...)` — `events=[(t, frac)]`;
  10% red threshold.
- `m_text_prop(p, items)` — items: `{"mode": "spear", "word", "t0",
  "tx", "ty", "sx", "sy"}` → wind-up 0.3s on the thrower (author's
  figure), flight `dist/540` s (`power1.out` — slight ease-out),
  `fx.smear` during flight, red meaning-colored tip, 0.1s settle
  bounce on stick; `{"mode": "rung", ...}` / `{"mode": "floor",
  ...}` → placed words, 0.1s settle bounce on land.
- `m_thought_cascade(p, x, y, lines, ...)` — `lines=[(t, text)]`;
  graded dimming + `thought_reset`.
- `m_deplete(p, figures, set_svg, events)` — the SET (table/chairs/
  glasses — designed per video, not placeholder rects) stays;
  `events=[(t, pid)]` → `figures.walk_off(pid, t)` + `fx.smear`.
- `m_choice_reveal(p, doors, t0, ...)` + `m_open_door(p, i, t)` —
  symmetrical set, delayed interior reveals (rank 9).
- `m_label_switch(p, label_id, to_text, t, burst=False, ...)` —
  0.3s crossfade (0.15 out → `tl.set` textContent → 0.15 in),
  re-centering x tween if the new label needs it; burst opt-in with
  `meaning_color`.

---

### 3.8 `props.py` — readable diegetic props (`import props`)

Art-direction fixes from the TALKER3 audit, carried by the engine so no
future video re-solves them. Seek-safe throughout: no baked transforms
on animated groups (stabilizer pins + px transformOrigins), absolute
targets, initial states at t=0.

- `hammer_svg(p, H_fig)` — a REAL claw hammer, grip at local (0,0), no
  baked transform. Tapered wooden handle (0.62H), pommel cap, diagonal
  grip wrap, steel collar, cheek block, striking face with highlight
  (right), forked claw with V slot (left). Outline #141414, baked
  shading. Readable the frame it appears (the v3 grey lollipop is
  retired). Scales with the figure.
- `hammer_strike(film, p, fig_pid, side, contact_xy, t_windup, t_strike,
  t_rest=None, ...)` — one full beat, fully glued: the grip rides the
  builder's hand via forward kinematics (shoulder 0.19H + forearm 0.16H,
  tilt-aware; no guessed coordinates); the strike rotation is SOLVED so
  the face lands exactly on `contact_xy`; `contact_frame()` fires at the
  landing instant; a recoil kick (rotation −14deg, 0.15s) follows; the
  rest settle is optional. Default poses per side (mirror images). The
  author must not pose the striking arm in `[t_windup, t_rest]`.
- `contact_frame(film, p, x, y, t, size=72, color=None)` — impact star
  (white, meaning-colored core) + expanding ring at the landing point:
  baked opacity 0 → pop 0.5→1.15 + fade (0.14/0.22s), ring 0.3→1.6 +
  fade (0.3s). Every strike visually LANDS.
- `rocket_body/fins/window/collar/nose(p, ...)` — each piece reads as a
  rocket part the moment it appears (paneled tube + rivets, swept deltas
  + leading-edge highlights, porthole + glass + bolts, bolted collar,
  highlighted nose cone). Local frame: base at (0,0), growing upward;
  no baked transform on the outer group. `rocket_full(p, w, mc)`
  assembles the reveal from the same pieces. `prop_pop(film, pid, x, y,
  t0)` pops a piece from its base anchor (strike → piece causality).
- `floor(p, variant="bokeh"|"cracked"|"rings", y=1440, seed=7)` —
  textured floor (LOOKS-STUDY.md fullness layer 1: NEVER flat black).
  Seeded, deterministic.

## 4. FRAMES.md contract

`FRAMES.md` is the SKETCH: every keyframe a still. One file per video,
approved BEFORE any build code. Exact format:

```markdown
# FRAMES — <title>
viewport: 1080x1920 · duration: 12.0s · beat: 1.0s
meaning_color: #E83A30 · thesis: none | "TEXT" @ t0
layout: action_top=1000, horizon=1020

## FRAME f1 @ t=0.0s — "hook: full table, mid-toast"
camera: {x: 0, y: 0, scale: 1} · scene: A · beat: 1
- id: thesis      | type: caption | text: "AT 18, YOU HAVE 10 BEST FRIENDS."
                 | x: 540 center | y: 300 baseline | fs: 28 | ls: 4
                 | serves: states the bet — ten friends at eighteen
                 | why: top-center, above the action; no art needed, the table is the image
- id: age        | type: ticker  | unit: AGE | value: 18 | x: 540 | y: 473
                 | serves: the quantification engine — age ticks as friends leave
                 | why: centered under thesis, above the table; adjacent to its referent (the group)
- id: fig0       | type: figure  | feet: (300, 1250) | H: 200 | pose: sit | dim: false
                 | serves: one of the ten — the crowd that will deplete
                 | why: seated around the table; oblique top-down makes ten readable
... (every visible element, one row each)

## FRAME f2 @ t=1.2s — "AGE→19, first leaver stands"  [accent]
camera: same: f1 · scene: A · beat: 2
- id: age        | value: 19            (changed)
- id: fig0       | same: f1             (unchanged — compiler resolves)
- id: fig9       | pose: stand | feet: (820, 1250)  (changed)
...
```

Field rules:

- **Every FRAME lists every visible element.** Shorthand `same: fN`
  (identical to that frame's spec) keeps it writable; the compiler
  resolves it to exact values — the resolved spec still has exact px
  for everything.
- **Geometry by type:** `figure` → `feet: (x, y)`, `H`, `pose`,
  `dim`; `caption` → `x` (+anchor), `y` (baseline), `fs`, `ls`;
  `ticker` → `x`, `y`, `unit`, `value`; `prop` → `x`, `y`, `scale`,
  `rotation`; `camera:` line → `{x, y, scale}` (default 0,0,1).
- **Two justification fields are MANDATORY per element:** `serves:`
  (what content/beat this element visualizes) and `why:` (why THIS
  visual and not another). A frame without both is unfinished.
- **Keyframe kinds:** plain beat frames; `[accent]` frames (the
  compiler inserts an anticipation pre-keyframe — the author MUST
  supply a `windup:` block with the wind-up pose, e.g. crouch before
  a dive, arm-back before a throw); `[hold]` frames (deliberate
  beat-pause, e.g. climber mid-ladder — no motion emitted, idle
  continues).
- **Changed-only deltas are FORBIDDEN as the primary spec** — the
  still must be fully described. (`same:` is a resolved alias, not a
  delta.)
- Optional per-frame: `no_idle: [pid, ...]` windows (compiler turns
  idle off for those figures between this frame and the next);
  `off_grid: true` (exempt this frame's time from beat quantization).

---

## 5. Compilation: keyframes → timeline

The engine compiles resolved FRAMES.md into GSAP. Rules (implement in
`template.py` as `Film.compile(frames)` or a `framesc.py` module —
implementer's choice, but the rules are fixed):

1. **Tween generation.** For each element, walk its keyframe specs in
   time order. Changed scalar/vector props → ONE `tl.to(target,
   {props}, t_prev)` with `duration = t - t_prev`, absolute targets.
   Discrete changes (textContent, visibility, digit values handled by
   ticker rolls) → `tl.set` at `t`. Opacity 0→1 appearances → `tl.to`
   (never `fromTo` with `immediateRender` semantics — initial states
   are baked).
2. **Easing selection (motion grammar).** Default: `"power2.out"`
   (ease-out dominant). `[accent]` frames: the compiler inserts a
   pre-keyframe at `t − 0.3s` applying the author's `windup:` pose
   with `ease: "power2.in"` (anticipation), then the accent tween
   `power3.out`. `settle: bounce` on a frame → `bounce.out` for the
   last 0.35s. Camera moves → `"none"` (linear). Idle → `sine.inOut`.
   Battery fills → `power2.out`. Ticker rolls → `power2.out`.
3. **Beat quantization.** Frame times snap to the metronome grid
   (`beat` interval, default 1.0s, allowed 0.7–1.5s) unless the frame
   sets `off_grid: true`. The compiler warns on snaps > 0.15s.
4. **Idle auto-apply.** Every `figure` element gets `idle(pid, 0,
   duration, phase=seeded)` minus `no_idle` windows. Idle targets
   `#p_body` y ONLY; all action verticals target `#p_w` (§3.1
   contract). Two writers on one property in overlapping time is a
   compile error.
5. **Smear auto-suggest (not auto-apply).** The compiler WARNS when a
   `#p_w` x/y tween exceeds 400px/s without an `fx.smear` in the same
   window — the author adds it. (Smears are editorial; the engine
   doesn't guess.)
6. **Duration bound.** Compiler computes the latest tween END; asserts
   `≤ duration`; warns `> 14s`; fails `> 18s`. After ANY timeline edit,
   verify with ffprobe — never assume.
7. **Caption fade rule.** Any caption/HUD with `tout` gets its
   fade-out STARTING at `tout − fade_duration` (AGENTS.md).
8. **Z-order.** Emission order follows §1 layering; twist above
   tickers; dip inside camera below UI; closer topmost.

---

## 6. Authoring workflow (replaces README's 5 steps)

1. **Concept lock.** One line: the contrast pair (or single-subject
   engine), the ticker/HUD mechanic, the meaning color, the payoff
   gag. Decide: thesis or no thesis (8/12 top reels: NO thesis —
   labels + action carry it); if thesis, one line ≤750px.
2. **Beat sheet.** Events on the metronome grid (0.7–1.5s, default
   1.0s): hook (frame 1: full tableau, something mid-motion) →
   divergence beats → payoff → closer. One beat = one row: time,
   event, which primitive.
3. **FRAMES.md.** Keyframe stills per §4 — exact px, full geometry,
   `serves:` + `why:` per element. Use the visual-design skill
   (metaphor ladder, thesis object, escalation, negation). **Approval
   gate: FRAMES.md is reviewed before any build code.**
4. **script_myvideo.py.** Translate the approved FRAMES.md into engine
   calls (`Film` + `figures`/`hud`/`camera`/`transitions`/`fx` +
   `motifs` skeletons), or run the §5 compiler if implemented. Fresh
   visuals — never replay the example's motif sequence (iron rule).
5. **Render.** `export TMPDIR=~/workspace/motion-reels/.tmp` then
   HyperFrames render at 30fps to MP4. Clear `renders/work-*` before
   re-rendering an edited HTML.
6. **Verify.** Snapshot frames AT the FRAMES.md keyframe times and
   check them AGAINST the spec ("it renders" is not a pass — the
   visual must serve the content). `hyperframes check` clean.
   `ffprobe` duration = intended duration. Latest tween end ≤
   duration.
7. **Mux the bed.** One continuous track, 100–130 BPM sweet spot,
   constant level, ≥ video length, target −16 LUFS, no ducking, ZERO
   SFX (the reference has none — the comedy lands on silent slapstick
   timing).

---

## 7. File layout

```
templates/neuronvisuals/
  template.py       — Film: stage/camera/UI assembly, Layout, caption
                      engine (thesis/twist), compile(), build() with
                      guards (duration, watermark, tween-end). Single
                      import surface: re-exports figures/hud/camera/
                      transitions/fx/motifs.
  figures.py        — NEW. Parametric figure builder (proportions,
                      baked vertical-gradient shading, halo glow, dim
                      variant, reflection, variants hook), POSE_LIB,
                      pose(), all figure motion primitives (idle,
                      walk, walk_off, run, dive, climb, slump,
                      lunge, aim_sway, shoot_cycle, hop, fall...).
                      Owns the rotate-sign-trap mapping.
  hud.py            — NEW. label, ticker (odometer digit strips),
                      counter, battery (10% red rule), clock,
                      thought_cascade (+reset), divider_v,
                      divider_band, speech_bubble.
  camera.py         — NEW. #camera rig (pan/pullback/zoom, linear
                      only), scene()/show_scene(), lighting_ramp(),
                      framed_callback().
  transitions.py    — NEW. dip_to_black(), closer(). (Hard cuts via
                      show_scene.)
  fx.py             — NEW. smear(), smear_rot(), scratch_trail(),
                      vibrate(), burst(), flash(), pop(), glow(), dust().
                      The seek-safe motion-blur approximation lives
                      here and nowhere else.
  props.py          — NEW. hammer_svg(), hammer_strike(),
                      contact_frame(), rocket_*(), floor(), prop_pop();
                      Film.set_piece() + the set-dressing lock live in
                      template.py.
  motifs.py         — REWRITE onto the new primitives. The 8 devices
                      stay blocking/timing SKELETONS (split_duet,
                      ticker, hud_battery, text_prop, thought_cascade,
                      deplete, choice_reveal/open_door, label_switch).
  script_example.py — REWRITE on the new API with FRESH visuals
                      (iron rule). Demonstrates: thesis-less or
                      mid-video thesis, layout-dependent labels,
                      odometer ticker, one camera move OR dip, smear
                      on a fast move, idle everywhere.
  FRAMES.md         — NEW per-video convention (§4). The example's
                      FRAMES.md ships alongside as the format
                      reference.
  DEVIATIONS.md     — (this rebuild's correction log; keep)
  ENGINE-SPEC.md    — (this file; keep as the build authority)
  README.md         — REWRITE after the rebuild: new laws, new
                      workflow (§6), new API table.
```

Why: each primitive family is independently buildable and testable
(render one test page per module); `template.py` stays the composition
surface so existing call patterns (`from template import Film`) keep
working; `motifs.py` owns DEVICES (scene-level timing skeletons), never
primitives — a motif composes primitives, it doesn't reimplement them.

---

## 8. Verification gates (per video AND per engine change)

1. Frame 1: full tableau composed, something mid-motion (no title
   card, no fade-in). Thesis present ONLY if the concept has one.
2. Last 3s: the proving image on screen; twist (if any) below thesis
   and above ticker.
3. `hyperframes check` clean (no overlapping relative writers).
4. Snapshot frames at the FRAMES.md keyframe times — verify AGAINST
   the spec: positions match px, and each visual serves its content.
5. `ffprobe` duration == intended duration; latest tween end ≤
   duration (catches the repeat/yoyo duration trap).
6. Idle check: scrub any 2s window — no figure perfectly still
   (±2–3px bob visible).
7. No-watermark assert passes in `build()`.
8. ART gates (TALKER3 audit -- verify like the user does, frame by
   frame):
   a. Presence: heroes at 0.24–0.32H (default 0.27H = 518px). The
      frame must not feel empty -- 5-6 fullness layers (textured
      floor, reflections, set/text-as-prop/numerals, second figure
      or crowd, particles/glow, ONE red accent).
   b. Text/head gap: no text within 90px of a head (zone system
      asserts this at build time; eyeball the snapshot anyway).
   c. Poses: every new pose snapshot-eyeballed -- reads at a glance
      with no explanation (spine vertical + head up = winning;
      folded + head down = losing).
   d. Props: hammer reads as a hammer the frame it appears; every
      strike has a contact frame ON the work; every rocket piece
      reads as a rocket part the moment it appears.
   e. Defeat: staged (head → shoulders → knees), never a diagonal
      smear; dimming is the verdict, applied whole-figure.
   f. Set-dressing: every introduced piece visible in every later
      beat (the lock asserts this; eyeball the tableau).
   g. Bubbles: 48px+ margins, no edge cramping, no overlaps.
   h. Camera: static per shot; cuts (never zooms) between framings.

---

## 9. OPEN items (study left uncertain — recommended resolutions)

- **OPEN-1. Hero glow without SVG filters.** The reference has a soft
  outer glow on heroes; live `feGaussianBlur` is banned (render cost).
  RECOMMENDATION: baked halo ellipse (radial gradient, §3.1) — cheap,
  seek-safe, no filter. Accept the slight look difference.
- **OPEN-2. Reflection blur.** Reference reflections are blurred;
  blur needs a live filter. RECOMMENDATION: skip blur; use the
  gradient opacity mask (§3.1) + 0.85 vertical squash. The 40%
  opacity + falloff carries most of the read.
- **OPEN-3. Dip timing 0.4s vs 0.5s.** Rank 5 measured 0.4s
  (12f down / 12f up, no hold); M7 table says 24–30f with a 6f hold.
  RECOMMENDATION: default `dip_to_black(t)` = 12/6/12f (0.5s total);
  the 0.4s rank-5 timing available via parameters. Difference is
  below perceptual threshold for a transition.
- **OPEN-4. Idle vs action writer conflicts.** Resolved by contract:
  idle owns `#p_body` y, action owns `#p_w`; compiler errors on
  overlap (§5 rule 4). No runtime arbitration.
- **OPEN-5. Anticipation authoring.** Auto-deriving wind-up poses
  would guess the author's intent. RECOMMENDATION: `[accent]` frames
  REQUIRE an author-supplied `windup:` block; the compiler inserts it
  but never invents it (§4, §5 rule 2).
- **OPEN-6. Duration ceiling.** 10–14s standard; rank 11 (18s) worked.
  RECOMMENDATION: warn > 14s, hard fail > 18s (§3.6, §5 rule 6).
- **OPEN-7. Digit-strip metrics.** Silkscreen advance measured at
  build time via PIL — but the BROWSER renders the same TTF, so
  advances match. RECOMMENDATION: measure in Python, bake cell
  geometry into the strip markup. If a glyph ever misaligns, the
  frame-verify gate (§8.4) catches it.
- **OPEN-8. Smear fidelity.** Ghost `<use>` copies at 15–25% opacity
  approximate shutter blur; they can't smear along curved paths
  perfectly. RECOMMENDATION: accept — the reference's own blur is
  subtle at 0.1s inspection, and ghosts on linear fast moves (the
  common case: walk-offs, flights, glides) read correctly.
- **OPEN-9. `variant="dog"` / `variant="human"`.** Needed for
  relationship/elevator topics (ranks 7, 9) but each needs designed
  art. RECOMMENDATION: ship the joint-contract + mannequin first;
  add variants per-video as designed SVG, reusing all motion
  primitives unchanged.
- **OPEN-10. Compiler (`Film.compile`).** §5 is specified so a
  future worker can build FRAMES.md → timeline compilation.
  RECOMMENDATION: first rebuild ships the hand-authored path
  (workflow step 4: translate FRAMES.md into engine calls by hand);
  the compiler is a follow-up once two videos validate the rule set.
- **OPEN-11. Thesis-less hook composition.** With no thesis, frame 1
  must still hook: full tableau + mid-motion + labels. RECOMMENDATION:
  the FRAMES.md approval gate (§6 step 3) is the enforcement — the
  reviewer checks the hook frame has a readable contrast without a
  caption.
- **OPEN-12. Audio.** One bed, −16 LUFS, zero SFX per the study.
  RECOMMENDATION: no SFX channel in the engine at all (not even an
  API) — the study found none across 12 reels, and an unused SFX
  hook invites decoration.
