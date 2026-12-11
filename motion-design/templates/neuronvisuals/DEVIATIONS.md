# DEVIATIONS — current template vs STUDY-01.md

Ground truth: `../../neuronvisuals-study/STUDY-01.md` (0.1s frame study of the
top 12 reels by views). Every bullet below is one concrete way the current
`template.py` / `motifs.py` / `script_example.py` / `README.md` /
`../../neuronvisuals-study/GRAMMAR.md` contradicts a measured fact.
Section 4 of STUDY-01 is the corrections list; this file maps each correction
(plus further deviations found by reading the code) to the exact file and
line-level construct that is wrong.

---

## A. template.py (engine code)

- **A1. `Film.thesis()` forces thesis pinned from frame 1.** STUDY-01 §4:
  8 of the top 12 reels (ranks 2,3,4,5,6,7,12 + others) have NO thesis
  caption at any frame; rank 8's thesis arrives mid-video ("SAME MESSAGE."
  ~7s, "DIFFERENT NIGHT." ~13s). The engine must make thesis OPTIONAL and
  schedulable (t0/tout), not pinned from frame 1.
- **A2. Thesis y hardcoded to 285 (`THESIS_Y`).** Measured thesis y is
  300–510, layout-dependent (upper third, above the action); two-line
  theses sit lower. The constant bakes the wrong position into CSS.
- **A3. Watermark baked into every video** (`_stage_svg()` emits the
  `NEURONVISUALS` text, `.wm` CSS class, `WM_Y = 1730`). User rule:
  strip it entirely — steal design grammar, never identity. (Deliberate
  departure from the reference, not a study correction.)
- **A4. No camera.** There is no camera group or camera API; `.scene` divs
  are static. STUDY-01 §4: rank 10 uses a genuine tracking pan (lane
  numbers scroll, runners stay centered), rank 3 a slow ~7s pull-back
  reveal, rank 11 a macro→wide zoom-out. "Camera never moves" is false;
  correct rule is static default with slow/linear follow-or-reveal moves.
- **A5. No dip-to-black transition.** `build()` only has the whole-frame
  closer fade. Rank 5 joins its two scenes with a 0.4s dip (scene down
  12f / hold 6f / up 12f) while labels, HUD (and, in the reference, the
  watermark) PERSIST — i.e. the dip covers the scene layer only, UI is
  unaffected. The engine has no scene layer distinct from UI, so this
  transition is unbuildable.
- **A6. No motion blur / smear primitive.** Fast moves (walk-offs, head
  shakes, dives, spear flights) carry shutter blur / ghost frames in the
  reference — STUDY-01 calls it a core ingredient of the smoothness.
  `walk()`, `fall()`, `_deplete` walk-offs emit clean tweens only.
- **A7. `idle()` defaults wrong and idle is optional.** Default
  `amp=6, period=1.4`; measured idle is ±2–3px vertical sine, ~2s period,
  and it is NEVER frozen — every figure idles between beats. The engine
  should default `amp=2.5, period=2.0` and auto-apply idle, not leave it
  to the script author.
- **A8. Figure proportions don't match measured values.** Template
  mannequin (H≈300: head r=38 → d=0.25H; torso 96×140 → 0.47H×0.32H;
  limbs 28 wide → 0.093H, 88 long → 0.29H). Measured: head sphere
  d=0.14H; torso capsule 0.40H long × 0.13H wide; legs 0.40H; arms 0.35H;
  limb width 0.06H. The template figure is stubby and far too wide.
- **A9. Figure shading is radial, not the measured vertical gradient.**
  Template uses a radial gradient (cx 35% cy 28%). Measured: simple
  VERTICAL linear gradient, lit top-left (#FEFDFC → #C9C7C5 → #7F7D7B),
  thin 2–4px dark outline, plus a soft outer glow on heroes; dim figures
  (~55–65% brightness, no glow) are a casting decision from frame 1.
  Template has no hero glow and no real dim variant (its `dim` palette
  is an unmeasured guess).
- **A10. Reflection wrong.** Template: `<use>` mirrored at 12% opacity,
  full figure height below feet, no squash, no falloff. Measured: ~40%
  opacity, slight vertical squash, extends ~0.5H below feet on reflective
  surfaces, blurred (blur approximated — see ENGINE-SPEC OPEN items).
- **A11. `prop()` hits the AGENTS.md smoothOrigin trap.** Baked
  `transform="translate(x y) scale(0.01)"` on the `<g>`, then
  `tl.to(..., {scale: 1, transformOrigin: "center"})`. For asymmetric SVG
  groups smoothOrigin parks the bbox center at the target — misplacement
  of tens of px. Must position via `tl.set` x/y/scale with `svgOrigin`
  at the anchor.
- **A12. `walk()` is underspecified and mixes relative/absolute writers
  on `#w`.** `walk()` uses `x: "+=dx"` (relative) while `move_to()`
  uses absolute `x:`/`y:` on the same `#w` — the exact absolute-vs-delta
  bug class in AGENTS.md. Measured walk: 38–60px/s screen speed
  (mid-ground), linear root, sinusoidal limb swing, feet plant (no
  slide), slight body bob. None of this is enforced.
- **A13. Closer fade is wrong in two ways.** `build()` uses
  `ease: "sine.inOut"` and always fades at `duration − 0.5` (implicit
  hold). Measured: exactly 30f (0.5s), slight ease-IN, starting the
  moment the tableau completes — no hold in ranks 2 and 12 (rank 1 holds
  ~4s only because its payoff lands at 8.2s). The hold must be an
  explicit parameter defaulting to 0.
- **A14. Duration assertion `10.0 <= duration <= 14.0` is too strict.**
  Rank 11 runs 18s and still worked (826k views). Ceiling should be a
  warning past 14s and a hard fail past 18s, not an assert at 14.
- **A15. No `meaning_color` parameter.** `RED = "#E23A3A"` is hardcoded
  and imported by motifs. Measured red is `#E83A30` (shaded `#B31F17`),
  and the rule is "one MEANING color", not "red": rank 3's meaning color
  is GOLD (`#E8C547` class), rank 11's is candle AMBER (`#F5A623` class).
  The engine needs a per-video `meaning_color`.
- **A16. No scene manager.** `stage()` + `close()` assume one continuous
  stage. Rank 5 has TWO scenes (party → home); rank 8 has a lighting
  ramp (night→dawn, static camera); rank 11 ends with the 1760 scene as
  a framed painting on the wall (picture-in-picture callback). None of
  this is buildable.
- **A17. `twist()` is layout-blind.** Fixed `top: 332px`, no slide-in,
  assumes the thesis exists. Measured (M19): twist fades/slides in
  BELOW the thesis, existing text does not move, and it renders ABOVE
  the ticker (covers it — rank 1's twist covers the AGE ticker).
- **A18. Ticker/HUD zone constants are wrong** (`TICKER_Y = 455`,
  README "y=430–480"). Ticker position is semantic: rank 2's DAY sits at
  y≈955 in the split divider; rank 6's `#` at y≈880 under the hoop; only
  rank 1's AGE is at y≈473. Builders must take explicit positions or
  region anchors, not constants.

## B. motifs.py (scene devices)

- **B1. `m_split_duet`: labels pinned at `LABEL_Y = 400`, x=270/810.**
  Measured label y is 365–785, "just above the action" — layout
  dependent. The divider is a fixed vertical line (y 440–1460); rank 2
  uses a HORIZONTAL band divider (DAY ticker band at y≈955), which has
  no builder at all.
- **B2. `m_ticker` does not roll.** Docstring claims "odometer roll on
  big jumps" but the implementation is discrete `textContent` swaps
  (with interpolated intermediate swaps on large jumps). Measured: digits
  ROLL vertically, 12–18f ease-out — caught mid-roll ("AGE 3^" at rank 1,
  8.5s). Needs real digit-strip rolls, and the number is often LARGER
  than its unit label (rank 2: DAY **310**).
- **B3. `m_hud_battery`: red threshold `f <= 0.2` is wrong.** Measured:
  20% renders white, 6%/3%/1% render red — threshold ≈10%
  (`#E83A30` bright / `#B31F17` shaded).
- **B4. `_deplete` walk-off is wrong.** 1.4s `sine.in` slide of +=460px
  with opacity fade, no stand phase, no blur. Measured (M3): stand 12f
  (0.2s) → walk off 30f (0.5s), ease-IN accelerating, ~200–300px,
  motion-blurred; the set (chairs, glasses) stays — the builder's chairs
  are placeholder rects, not designed set pieces.
- **B5. `m_label_switch` invents a red heart burst.** Rank 7's switch is
  a plain 0.3s crossfade ME/MY WIFE → "US" (centered), dogs sit
  back-to-back, head shake. No particle burst in the study; and the burst
  hardcodes RED instead of the video's meaning color. Burst must be
  opt-in and meaning-colored.
- **B6. `_thought_cascade` dims flat to 0.32.** Measured: newest
  brightest, older lines dim ~10% per line (graded, not flat); rank 8's
  cascade RESETS to 2 lines by 13s — no reset primitive exists. (Also:
  lines sit inside a dark cloud bubble; the builder has no bubble.)
- **B7. `_text_prop` spear mode is wrong.** `power2.in` flight 0.55s,
  random start x, no wind-up, no settle bounce, no blur, no red tips.
  Measured (M9): thrower wind-up 18f (anticipation) → flight 36–42f at
  ~540px/s, slight ease-OUT → 6f settle bounce on stick; rank 12 spears
  have red tips; ghosts on the flight.
- **B8. `_choice_reveal` / `_open_door` are the closest to correct**
  (delayed interior reveal, sliding doors) but door slide uses relative
  `x: "+=150"` on a rect with baked `x` attribute — safe (relative
  string), keep the pattern but route through the new svgOrigin-safe
  helpers for consistency.

## C. README.md

- **C1. Law 1 "The thesis never moves… on screen from frame 1 to the last
  frame" is false** (8/12 top reels have no thesis; rank 8's arrives at
  ~7s). Thesis is optional and schedulable.
- **C2. Law 2 "camera never moves" is false** (ranks 3, 10, 11).
- **C3. Layout rules block is wrong:** thesis y≈270–300 (measured
  300–510); labels y=400 (measured 365–785); tickers/HUD y=430–480
  (semantic, not fixed); "Bottom y>1690 stays empty except the
  watermark" — the watermark is stripped, bottom stays empty, period.
- **C4. Law 4 "almost always `#E23A3A`"** — measured `#E83A30`; and the
  rule needs the meaning-color framing (gold/amber exceptions).
- **C5. Step 1 beat spec "one event every 1.5–2.5s" is wrong.** Measured
  metronome: one beat every 0.7–1.5s (rank 1: one figure exits ~every
  0.7s).
- **C6. "10–14s hard ceiling — Film asserts it"** — rank 11 (18s) worked;
  warn past 14, fail past 18.
- **C7. The 5 steps don't produce FRAMES.md.** Step 1 writes "thesis +
  labels + ticker + beat list"; the user rule is SKETCH→ANIMATE —
  FRAMES.md keyframe stills with exact px come BEFORE any build code,
  and the engine compiles stills into motion. The workflow section must
  be replaced (see ENGINE-SPEC §6).
- **C8. "Closer fade is automatic in film.build (R84)"** hides the
  closer's real spec: 0.5s, slight ease-in, zero default hold, starts
  when the tableau completes.

## D. GRAMMAR.md (old grammar — superseded by STUDY-01)

- **D1. "Thesis caption … always present from frame ~1 to the end"** —
  false (see A1).
- **D2. "Character labels … y≈380–420"** — false (see B1).
- **D3. "Tickers/HUD … y≈430–480"** — false (see A18).
- **D4. "Camera never moves"** (split-duet device) — false (see A4).
- **D5. "Rank 29's slow zoom-out … the only moving camera in the
  corpus"** — contradicted by STUDY-01 (ranks 3, 10, 11 all move).
- **D6. "Crimson red `#E23A3A` (approx)"** — measured `#E83A30`.
- **D7. "soft subsurface look"** for figures — measured is a simple
  vertical gradient + outline + hero glow (see A9).
- **D8. "1 accent color per reel, almost always red"** — needs the
  meaning-color rule with the gold/amber exceptions (see A15).
- **D9. Hook formula "Thesis caption already on screen"** — false for
  8/12 (see A1). The hook is: full tableau already composed + something
  mid-motion at frame 1; thesis conditional.
- **D10. Closer "0.5–1s hold, then a quick fade"** — measured no hold
  (ranks 2, 12); hold only when the payoff lands early (see A13).
- **D11. Ticker device "update on events"** — underspecifies the
  vertical odometer roll (see B2).

## E. Deliberate departures (user rules, not study corrections)

- **E1. Watermark stripped entirely** (see A3). The reference carries
  `NEURONVISUALS` at y≈1730 on all reels; we steal the design grammar,
  never the identity. `build()` must assert no watermark string survives.
- **E2. FRAMES.md is now the authoring contract** (SKETCH→ANIMATE). The
  engine compiles approved stills into motion; the builder never guesses
  a visual.
- **E3. `script_example.py` will be rewritten** on the new engine with
  fresh visuals (iron rule: never replay the example's motif sequence).
  Its current DAY-ticker/SCROLLER-vs-READER composition is retained only
  as a grammar reference until the rewrite.
