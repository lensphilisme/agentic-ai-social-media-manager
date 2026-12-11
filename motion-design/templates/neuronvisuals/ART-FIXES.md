# ART-FIXES — TALKER3 8-point audit → template fixes

Parent's frame-by-frame audit of TALKER3 (2026-10-31): mechanically fine,
art-directedly weak. Every point is now carried by the template engine so
no future video re-solves it. Worker A's looks-study
(`../../neuronvisuals-study/LOOKS-STUDY.md`, 10 fresh reels, 2026-10-31)
supplied the hard numbers (figure scale, stage formula, HUD bands,
collision rule, pose readability, camera grammar); they are applied below
and cited as LOOKS-STUDY.md.

## The 8 points (before → after, one line each)

1. **Figures TOO SMALL, vast dead black space** → heroes now default to
   **0.27H = 518px** (`Layout.figure_H`, `figures.HERO_H`; study median,
   range 0.24–0.32H; TALKER3 shipped ~0.14H, half the real scale), with
   `MEDIUM_H=346` (0.18H, set shares the frame) and `SMALL_H=269`
   (0.14H, lanes/crowds). `figure(H=None)` reads the layout default.
2. **Talker poses look BROKEN (stiff limbs, odd leans)** → new 7-pose
   **confident gesture kit** (`talk_a/b`, `proclaim`, `pump`, `shrug`,
   `dismiss`, `point_up`): spine near-vertical, head level-or-up, legs
   planted, clear arm silhouettes; every pose snapshot-verified to read
   at a glance. Pose readability law banked: spine angle is the story
   (vertical + head-up = winning; folded >45° + head-down = losing),
   action poses freeze ≥0.3s at apex.
3. **WORDS/BUILT tickers OVERLAP figures' heads** → **enforced layout
   zones** (`Film.register_zone`): the frame is three territories that
   never mix — top band y 290–750 (ALL text; y<290 always empty),
   figure zone y 380–1500, floor y=1440. "Top" zones must sit inside
   290–750 and never intersect a "figure" zone (top inflated by the
   90px min text-head gap, target 300px+). Violations raise
   `AssertionError` naming both zones at build-script time. Label
   variants: pinned (~325), `follow_label` (R5: baseline at
   `head_top − 90`), `lane_label` (R3: ~146px below feet, never beside
   the figure), diegetic counters/numerals on props.
4. **Hammer is a grey LOLLIPOP** → `props.hammer_svg()`: real claw
   hammer (tapered wooden handle, pommel, grip wrap, steel collar,
   striking face + highlight, forked claw), readable the frame it
   appears; `props.hammer_strike()` glues the grip to the hand via
   **forward kinematics** (no guessed coordinates), **solves** the
   strike rotation so the face lands exactly on the contact point, and
   fires `contact_frame()` (impact star + expanding ring) per strike
   plus a recoil kick — **every strike visually LANDS**.
5. **Rocket build ILLEGIBLE (white rectangles)** → `props.rocket_*()`:
   paneled body tube with rivets, swept fins with leading-edge
   highlights, porthole window section (ring + glass + bolts), bolted
   collar, highlighted red nose cone; `rocket_full()` assembles the
   reveal from the same pieces; `prop_pop()` grows each piece from its
   base on the strike beat. Every piece reads as a rocket part the
   moment it appears (all snapshot-verified).
6. **Twist slump reads as MELTING GLITCH** → `figures.defeat_staged()`:
   **sequenced joint articulation** — head_drop → shoulder_fall →
   knee_bend (spine folds, head down, knees give), 0.5/0.55/0.6s,
   `direction` folds inward/outward; `slump1/2/3` rewritten to the same
   stages; old `slump_staged` kept as a deprecated mapper onto the new
   sequence. Dimming stays the verdict device (whole-figure), not part
   of the slump.
7. **Tables appear/vanish for no reason** → **`Film.set_piece()` + the
   set-dressing lock**: registered set pieces are scanned at `build()`;
   any `tl.to`→opacity 0 or late `tl.set`→opacity 0 on a locked piece
   fails LOUD. Once introduced, the set persists across all beats.
8. **Bubbles cramped at frame edge** → `speech_bubble` **margin-clamps**
   inside 48px frame margins (and above y=64), then zone-registers;
   `bubble_grid()` lays out piles with real gutters — no two bubbles
   overlap, none touches the edge.

## Worker A numbers applied (LOOKS-STUDY.md)

- **Scale:** hero 0.27H default (518px); medium 0.18H; small 0.14H.
- **Stage:** floor line y=1440 (0.75H); `props.floor()` textures
  (bokeh/cracked/rings — never flat black); reflections fade ~1700
  (existing masked reflection already matches); fullness recipe =
  textured floor + reflections + set/text-as-prop/numerals +
  `fx.dust`/`fx.glow` + ONE red accent; top 0–290 and bottom y>1610
  always empty.
- **HUD bands:** caption 290–370 (~330); labels pinned ~325 / follow at
  head−90 / lane at feet+146; ticker/HUD 420–750; big diegetic numerals
  ~77px (`hud.numeral`); collision rule enforced, zero-tolerance.
- **Pose readability:** spine-angle law; brightness = status (dim
  variant ≈ #B2B2B4); apex freeze rule.
- **Camera:** static per shot; **cut** (re-staged scene + hard cut)
  between 1–3 framings, ~70% wide / ~30% closer finale — never smooth
  zooms. `camera_pullback`/`zoom` demoted to measured exceptions; the
  example's scene-B pullback removed.

## What changed where

- `figures.py` — scale classes, gesture kit, `DEFEAT_STAGES` +
  `defeat_staged()`, `slump_staged` deprecated, `figure(H=None)` +
  figure-zone registration.
- `template.py` — band `Layout`, `register_zone()` (5 kinds),
  `head_top()`, `set_piece()` + `_check_set_lock()` in `build()`,
  `twist` default y=560, floor-line `_stage_bg`.
- `hud.py` — zone registration in every builder; `bubble_grid`;
  `follow_label`, `lane_label`, `numeral`/`numeral_set`;
  `counter(kind=...)`; speech-bubble margin clamp.
- `props.py` — NEW: hammer, strikes, contact frames, rocket pieces,
  textured floor.
- `fx.py` — `glow()`, `dust()`.
- `motifs.py` — divider starts below the text band (760).
- `script_example.py` + `FRAMES.md` — rebuilt on the band layout
  (labels ~325, ticker 470, excuses 577–741, heroes at floor 1440,
  static camera, staged defeat, walk-off).
- `README.md`, `ENGINE-SPEC.md` — bands, zones, props, camera grammar,
  §8 art gates.

## Verification (this pass)

- 7 negative tests: top-band violation, 90px gap, ticker-vs-figure,
  set-lock fade, bubble clamp, follow-label at head−90 all raise;
  legal layouts build.
- Stills eyeballed: 12-pose sheet (all read at a glance), hammer
  rest/windup/strike (grip glued, face lands on slab, impact star
  fires), 5 rocket pieces + full rocket (all read instantly), example
  at 1.0/3.0/6.5/8.8/10.5s (presence restored, 300px+ text gaps,
  staged defeat, clean accent, blurred walk-off).
- Bugs caught by stills: hammer handle double-scaling (poked past the
  head — fixed); scene-B waiter folded into the tower's red plate —
  fixed by moving the tower fully to the lifter's side (x=250, clear of
  the fold path) and keeping the verified inward fold (an outward fold
  tips the head past the frame edge — caught and reverted).
- **Ticker clip bug (found + fixed this pass):** the odometer digit
  strips NEVER actually rolled -- the `clip-path` sat on the moving
  strip `<g>`, and Chrome evaluates a `userSpaceOnUse` clip in the
  element's own transformed space, so the clip window traveled WITH the
  strip and only digit "0" was ever visible (rendered at the wrong y,
  overlapping the unit). Confirmed broken in sequential MP4 playback,
  not just cold-seek snapshots. Fix: the clip now lives on a STATIC
  outer `<g>`; only the inner strip `<g>` (the GSAP target) translates.
  Verified: snapshots at 1.5s/5.5s show "REPS 1" / "REPS 5" at the
  correct position; final MP4 render confirms sequential playback.

## Couldn't fix / didn't touch

- **Figure art itself** (mannequin look) — out of scope; the v2
  character-rig craft pass owns figure aesthetics. The template carries
  scale/pose/HUD/stage/prop rules only.
- **Set furniture design** — author-owned per video (motifs are
  vocabulary); the template carries floor/text/particles/glow/numerals.
- Nothing outside `templates/neuronvisuals/` was touched (no v1/v2/v3,
  no other templates).
