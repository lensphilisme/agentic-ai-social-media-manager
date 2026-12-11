# neuronvisuals — reusable video template

A standalone template for **silent 3D morality plays**: near-black void
stage, one soft spotlight pool, white clay mannequin figures (2D SVG with
baked vertical-gradient shading), pixel type (Silkscreen, ALL CAPS), one
meaning color, and the winning engine — **labeled contrast driven by
diegetic tickers/HUD**: two named characters act out opposite behaviors
while a counter (DAY/AGE/REPS, battery %) quantifies the divergence until
the action proves the point in the last 2 seconds. No voiceover, no
karaoke, no SFX — one continuous music bed. 10–14 seconds, hard ceiling.
**No watermark.** Distilled frame-by-frame from the account's top reels
(`../../neuronvisuals-study/STUDY-01.md`).

## The laws (the whole style in one paragraph)

1. **Labels + action carry it; the thesis is optional.** The thesis caption
   is ABSENT in 8 of 12 top reels — the contrast pair and the ticker do the
   work. When used, one ALL-CAPS line, auto-fit, schedulable (it can arrive
   late as the twist). It never moves once placed.
2. **Labeled contrast + ticker is the engine.** Two named characters, a
   static wide shot, a diegetic counter under a label (DAY 1→365, REPS
   00→12, battery 100%→0%) that proves the point while the figures act it
   out. The losing side renders dimmer gray (casting decision, not a filter).
3. **Comedy is in the timing, not dialogue.** Slapstick physics — falls,
   bounces, exaggerated walks, mid-action hook poses. Anticipation before
   every accent, ease-out dominant, beats on a 0.7–1.5s metronome. The bed
   never drops, zero SFX.
4. **Red always means.** One accent color per reel (`#E83A30` default): the
   gap to cross, the thing that matters. Never decoration.
5. **The closer resolves, never sells.** Proving image → twist caption
   (added under the action, never replacing it; it may COVER the ticker —
   rank-1 gag) → 0.5s fade. No CTA, no logo sting, no watermark.

## The iron rule: motifs are vocabulary, not a sequence

The motif builders (`motifs.py`) and `script_example.py` are **examples of
the grammar, not a fixed show to replay**. Every new video gets **fresh
visuals designed for its own content** — same laws, new drawings. Reusing
the example's exact motif sequence for a different video is a failure, even
if the grammar is correct. The builders are blocking/timing skeletons:
split-duet framing, ticker mechanics, battery HUD, text-as-prop physics,
thought cascades, depletion, two-door reveals, label switches. What the
characters ARE, what the set IS, what the ticker COUNTS — that's the new
video's job to invent.

## Authoring workflow (7 steps)

1. **Concept lock.** One line: the contrast pair (or single-subject
   engine), the ticker/HUD mechanic, the meaning color, the payoff gag.
   Decide: thesis or no thesis (8/12 top reels: NO thesis — labels +
   action carry it); if thesis, one line ≤750px.
2. **Beat sheet.** Events on the metronome grid (0.7–1.5s, default 1.0s):
   hook (frame 1: full tableau, something mid-motion) → divergence beats
   → payoff → closer. One beat = one row: time, event, which primitive.
3. **FRAMES.md.** Keyframe stills — exact px, full geometry, `serves:` +
   `why:` per element (see contract below). Use the visual-design skill
   (metaphor ladder, thesis object, escalation, negation). **Approval
   gate: FRAMES.md is reviewed before any build code.**
4. **script_myvideo.py.** Translate the approved FRAMES.md into engine
   calls (`Film` + `figures`/`hud`/`camera`/`transitions`/`fx` + `motifs`
   skeletons). Fresh visuals — never replay the example's motif sequence
   (iron rule).
5. **Render.** `export TMPDIR=~/workspace/motion-reels/.tmp` then
   HyperFrames render at 30fps to MP4. Clear `renders/work-*` before
   re-rendering an edited HTML.
6. **Verify.** Snapshot frames AT the FRAMES.md keyframe times and check
   them AGAINST the spec ("it renders" is not a pass — the visual must
   serve the content). `hyperframes check` clean. `ffprobe` duration =
   intended duration. Latest tween end ≤ duration.
7. **Mux the bed.** One continuous track, 100–130 BPM sweet spot,
   constant level, ≥ video length, target −16 LUFS, no ducking, ZERO SFX.

## FRAMES.md contract (summary)

One `## FRAME fN @ t=Ns — "name"` section per keyframe, in order. Header
line: viewport, duration, beat, meaning color, thesis status, layout
constants. Each frame lists: camera state, scene, beat number, and every
visible element as `id | type | geometry (exact px) | serves: | why:`.
`[accent]` marks beats with anticipation; `[hold]` marks stills. The frame
passes verification only if it shows what the spec says AND each visual
serves the content. See `FRAMES.md` (the REPS example) for the full format.

## Visual script (mandatory — write this before any build code)

Every visual must earn its frame: each element on screen must directly
visualize the content of the frame it is in (the words being spoken, the
idea, the feeling). Decorative shapes that don't serve the content are
trash — the grammar is not a license to decorate.

Before writing `script_myvideo.py`, write the shot-by-shot plan (it lives
in `FRAMES.md` per the contract above):

- timestamp → what's on screen → what content it visualizes → why this
  visual and not another
- one row per beat; no beat without a content justification

Frame verification is done AGAINST this script: a frame passes only if it
shows what the script says AND the visual serves the content — "it renders"
is not a pass. Take time as if someone drew it by hand: fewer, better-chosen
visuals beat more decoration.

### Frame-design first, no guessing (user rule, 2026-10-31)

The viewport is fixed (1080x1920) — design px by px. The workflow is SKETCH
then ANIMATE: design every keyframe as a still FIRST (`FRAMES.md`: exact px
positions of every element, what it looks like, what content it serves),
then compile the approved stills into motion. Every visual in the script
must be described COMPLETELY — the builder executes the spec and NEVER
guesses what to draw. If the script leaves a visual undescribed, the script
is unfinished.

### Engine economics (user rule, 2026-10-31)

Burn tokens building the ENGINE once so every future video costs almost
nothing: the engine carries the style (primitives, caption systems,
transitions, timing), each video is just a design spec with UNIQUE visuals.
Invest in the motif/primitive library, the caption engine, the transition
kit — that work pays off on every video after. Never cheap out on the
engine to save a video.

**Do this step with the visual-design skill**
(`~/workspace/custom-skills/visual-design/SKILL.md`): the metaphor ladder,
thesis object, escalation, and negation visuals are how a script line becomes
an image. For timing and easing choices in the build, read
`~/workspace/custom-skills/animation-principles/SKILL.md` (12 principles as
seek-safe GSAP, easing-as-meaning, genre overshoot rules, timing cheat sheet).

## Motif builders (`motifs.py`, all return SVG + emit timeline JS)

| Builder | What it does | Recipe |
|---|---|---|
| `m_split_duet` | Two pinned labels + optional divider; the versus-card framing | R61, R52 |
| `m_ticker` | Diegetic counter with REAL vertical odometer digit-strip rolls | R97 |
| `m_hud_battery` | Battery-as-emotion meter; drains on beats, red ≤10% | R68 |
| `m_text_prop` | Words as physical objects: spears / ladder rungs / floor | R75 |
| `m_thought_cascade` | Accumulating thought list beside a head, older lines dim 10%/line | study device |
| `m_deplete` | N figures leave one by one; the set stays | study device |
| `m_choice_reveal` / `m_open_door` | Two-door set; delayed interior reveals | study device |
| `m_label_switch` | Label crossfade + red heart burst reframes the scene | study device |

Figure engine (`figures.py`): `figure()` — parametric clay mannequin
(measured proportions, baked vertical-gradient shading, halo glow, dim
variant, masked floor reflection, contact shadow); `H` defaults to
`layout.figure_H` (518). `POSE_LIB` (28 poses + 7-pose confident gesture
kit: `talk_a/b`, `proclaim`, `pump`, `shrug`, `dismiss`, `point_up`);
`pose()` with absolute rotation targets; motion primitives `idle`,
`walk`, `walk_off`, `run_cycle`, `dive`, `climb`, `defeat_staged`,
`slump_staged` (deprecated), `lunge`, `aim_sway`, `shoot_cycle`, `hop`,
`fall`, `move_to`, `pose_arm`, `pose_head`.
Pose readability (LOOKS-STUDY.md): the spine angle is the whole story --
vertical spine + head up = winning; folded spine + head down = losing;
brightness = status. `defeat_staged()` sequences head_drop →
shoulder_fall → knee_bend (joint-articulated, never a diagonal slide).
Action poses freeze at apex ≥0.3s. Pivots: px `transformOrigin` over
stabilizer-circle-pinned joint bboxes — ancestor-motion-proof,
pixel-verified. **Idle contract:** idle owns `#p_body` y; ALL other
vertical figure motion goes on `#p_w`; never two writers on the same
property.

Camera (`camera.py`): seek-safe pan / pull-back / zoom on a `#camera`
group (linear only — the reference never eases the camera). Scene manager
with hard cuts. Transitions (`transitions.py`): dip-to-black (12/6/12f
default), closer (fade, explicit hold). FX (`fx.py`): ghost-`<use>` smear,
scratch trails, bursts, svgOrigin-safe pop.

Props (`props.py`, `import props`): `hammer_svg()` — a real claw hammer
(tapered handle, grip wrap, steel face + forked claw), readable the frame
it appears; `hammer_strike()` — FK-glued grip, SOLVED strike rotation so
the face lands exactly on the contact point, `contact_frame()` impact
star + ring per strike, recoil kick; `rocket_body/fins/window/collar/nose/
full()` — each piece reads as a rocket part the moment it appears;
`floor()` — textured floor (bokeh/cracked/rings); `prop_pop()` — base-
anchored pop-in. `Film.set_piece()` + the build-time **set-dressing lock**:
once introduced, a set piece may never fade/hide (fails LOUD).

`template.py` is the single import surface (`from template import Film`,
then `import motifs`, `import props`); `Film.build()` appends the closer
automatically and asserts latest-tween-end ≤ duration, duration ≤ 18s,
and the set-dressing lock.

## Layout rules (LOOKS-STUDY.md bands -- measured, not guessed)

The frame is three territories that NEVER mix (enforced by
`Film.register_zone`, which fails LOUD on violations -- not suggestions):
- **Top band y 290–750: ALL text.** Caption band 290–370 (center ~330);
  pinned labels ~325; ticker/HUD band 420–750. y 0–290 is ALWAYS empty
  black. Min text-to-head gap 90px (target 300px+).
- **Figure zone y 380–1500:** figures act here; heads stay below y=380
  while text is up top. Feet land on the floor at **y=1440**; reflections
  fade by ~1700; bottom y>1610 stays empty black.
- **Figure scale:** hero **0.27H = 518px** (study median; range 0.24–0.32H),
  medium 0.18H = 346px (set shares the frame), small 0.14H = 269px
  (lanes/crowds). `Layout.figure_H` (default 518); `figures.HERO_H /
  MEDIUM_H / SMALL_H`. TALKER3's 0.14H heroes were half the real scale.
- **Stage fullness (5–6 layers, the study's average):** textured floor
  (`props.floor`: bokeh/cracked/rings -- never flat black) + figure
  reflections + set furniture OR text-as-props OR giant diegetic numerals
  + particles (`fx.dust`) / glow (`fx.glow`) + ONE red accent on the
  meaning-beat. Split pairs leave 108–162px between figure bboxes.
- Label variants: pinned (~325, no caption), follow-head (R5:
  `hud.follow_label`, baseline at head-top − 90), lane labels (R3:
  `hud.lane_label`, ~146px below the feet, never beside the figure),
  diegetic counters ON props (`hud.counter(kind="diegetic")`,
  `hud.numeral` -- R3's ~77px giants).
- **No watermark.** Our videos carry no brand mark (user rule: steal the
  design grammar, never the identity).
- Hook: full tableau composed at frame 1, something mid-motion (a figure
  mid-rep, mid-hop). No fade-in, no title card.
- **Camera: static per shot; CUT between 1–3 framings, never smooth
  zooms** (~70% wide, ~30% closer re-staging cut at the finale).
  `camera_pullback`/`camera_zoom` are measured exceptions, not the
  default grammar.

## Hard rules (from studio standing rules)

- **Seek-safe**: no `onUpdate`, no `tl.call` for visual state — real tweens
  or precomputed `tl.set()` only. Initial hidden states baked at creation.
  No `Math.random` in JS (seeded `random.Random` in Python). Never two
  writers on the same property — `hyperframes check` lints this.
- **No live SVG filters** — shading is baked gradients; grain goes in at
  the ffmpeg mux step.
- **10–14s** target (`Film` warns >14s, asserts ≤18s); verify with ffprobe.
- **No percentage `transformOrigin`** on SVG groups (smoothOrigin trap);
  pivots use px origins over stabilizer-pinned bboxes. `svgOrigin` only
  where the ancestor is static during the tween.
- Thesis/twist never overlap the action; MP4 output (iOS).
- **Enforced layout zones**: every HUD element and every figure registers
  a zone at build-script time; top-band (290–750) and 90px text-head gap
  violations raise `AssertionError` naming both zones. The twist is
  exempt (rank-1 gag: it may cover tickers).
- **Set-dressing lock**: `film.set_piece()` registers set dressing;
  `build()` fails LOUD if any locked piece is faded/hidden later. Once
  introduced, the set persists across all beats.
- **Bubble margins**: `speech_bubble` clamps inside 48px frame margins;
  `bubble_grid` lays out piles with real gutters -- breathing room is
  enforced, not hoped for.

## Files

- `template.py` — the engine (Film: stage, scenes, thesis/twist,
  camera-home guarantee, closer, duration/watermark asserts)
- `figures.py` — parametric figure builder, POSE_LIB, motion primitives,
  idle contract
- `hud.py` — labels, odometer ticker, battery, clock, thought cascade,
  dividers, speech bubbles
- `camera.py` — seek-safe camera rig + scene manager
- `transitions.py` — dip-to-black, closer
- `fx.py` — smear, scratch trails, bursts, flash, pop, glow, dust
- `props.py` — hammer + strikes, rocket pieces, textured floor
  (attaches as `Film.hammer_*`, `Film.rocket_*`, `Film.floor`, …)
- `ART-FIXES.md` — the TALKER3 8-point art-direction audit: what changed
- `motifs.py` — the 8 scene-device skeletons (attaches as `Film.m_*`)
- `ENGINE-SPEC.md` — the full build spec (blueprint)
- `DEVIATIONS.md` — what the old engine got wrong
- `FRAMES.md` — keyframe spec for the example (the contract, worked)
- `script_example.py` — full declarative example ("REPS", LIFTER vs
  WAITER, 12s) — **one composition to compose from, not the fixed order**
- `example_build/` — example inputs/outputs (index.html, gsap.min.js,
  Silkscreen-Regular.ttf, final.mp4)

## Provenance

- Grammar: `../../neuronvisuals-study/STUDY-01.md` (top reels,
  frame-verified, 2026-10-31); corrections in `DEVIATIONS.md`
- Template verification: regenerate → **zero structural difference**
  (byte-identical md5); `hyperframes check` passed (0 errors);
  pivot architecture pixel-verified at 90° rotations; 6 frames
  snapshot-inspected against FRAMES.md (0.5/1.0/3.0/6.5/8.8/10.45);
  ffprobe 12.000000s
