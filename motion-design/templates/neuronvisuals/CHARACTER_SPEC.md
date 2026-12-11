# CHARACTER SPEC — "signal" variant (Phase 2)

**Date:** 2026-10-31 · **Status:** designed, proof-rendered, integrated
**Builder:** `figures._figure_signal()` in
`~/workspace/motion-reels/templates/neuronvisuals/figures.py`
**Proof:** `proof/proof_signal.png` (4 poses, hero 518px) ·
`proof/compare.png` (vs mannequin) · `proof/dim_test.png` (bright/dim)

## 1. Design thesis

The channel-variety study (`neuronvisuals-study/CHARACTER-VARIETY.md`)
established that the reference channel runs ONE actor in different render
presets, and that its moat is silhouette/metaphor/restraint — not rendering
fidelity. Their DNA (taken — do not copy): round blank floating head,
capsule limbs, white monochrome, black outline, red accent, 0.2–0.3H head.

**Signal** takes the study's recommended open territory outright:
**cream/bone figure + deep-indigo outline + non-circle head**, with two
further differentiators — baked cel shading instead of their gradient clay,
and proportions outside their 0.2–0.3H comfort band. Same premium spirit:
abstract, reads at a glance, stage-worthy; near-faceless grammar kept.

Why distinct at a glance (verified in `proof/compare.png`):
| | theirs (mannequin) | ours (signal) |
|---|---|---|
| head | perfect circle, 0.14H | **egg** (brow-wide, tapered chin), 0.30H chunky / 0.155H natural |
| body color | neutral white-gray | **warm cream/bone** |
| outline | black `#141414` | **deep indigo `#262A66`** |
| limbs | capsules, uniform width | **tapered** (wide at root → narrow at tip) |
| joints | visible dot caps | **no hardware** — overlap + rounded ends, crease lines only |
| shading | vertical gradient (clay) | **flat fills + baked cel bands** (graphic, thumbnail-first) |
| depth cue | none in builder | **far-side (L) limbs darkened** |
| accent | red | none on the figure (outline is identity, not accent) |

## 2. Proportion ladders (fractions of H; feet (0,0), y-down-negative)

Head top is pinned at **−0.94H on both props** so `Film.head_top()`
(feet y − 0.94H) and the HUD collision zone stay correct.

### chunky (default) — 0.30H head, outside their band above

| landmark | y (×H) | notes |
|---|---|---|
| head top | −0.94 | egg apex |
| head brow (widest, 0.266H wide) | −0.85 | head 0.30H tall, 0.27H max wide |
| chin | −0.65 | dips 0.01H into torso top |
| neck pivot (head group origin) | −0.68 | head local: top −0.26, chin +0.03 |
| torso top (center) | −0.66 | trapezius shelf rises to −0.67 at shoulders |
| shoulder pivots | (±0.075, −0.60) | |
| waist (narrowest, 0.14H wide) | −0.41 | torso tapers: 0.236H shoulders → 0.14H waist → 0.19H hips |
| hip pivots | (±0.045, −0.295) | |
| torso bottom | −0.25 | rounded |
| elbow | −0.43 | upper arm 0.17H |
| wrist/hand tip | −0.27 | forearm 0.15H + mitten |
| knee | −0.135 | thigh 0.16H |
| ankle / sole | 0.0 | shin 0.135H + shoe |

### natural — 0.155H head, outside their band below

Same ladder shape, slimmer: neck −0.80H, head local top −0.14H,
shoulders (±0.065, −0.745), upper arm 0.19H, forearm 0.17H, hips
(±0.035, −0.38), thigh 0.19H, shin 0.19H, torso 0.20H shoulders →
0.12H waist. Mirrors the mannequin's joint layout with our identity.

### scale classes (shared with the template)
`HERO_H = 518` (0.27H) · `MEDIUM_H = 346` (0.18H) · `SMALL_H = 269`
(0.14H). `prop` selects the proportion variant independently of scale.

## 3. Construction per body part

All geometry is built in joint-local bone space (limbs point DOWN from
pivot (0,0); head content extends UP from the neck) inside the same joint
groups the mannequin uses — DOM ids, `_pin` stabilizers and the px
transformOrigin system are unchanged.

- **Head** — closed Catmull-Rom egg through the `(y, half-width)` profile
  (10 points chunky / 8 natural): dome apex → brow (widest) → cheek →
  jaw → tapered chin. No neck cylinder: the chin overlaps the torso top
  by 0.01H and the head group rotates about the neck pivot below the
  head's vertical center, so pitch reads naturally.
- **Torso** — closed spline through a 15-point `(y, half-width)` profile:
  trapezius shelf → deltoid → armpit → chest → waist → hip → rounded
  bottom. Static (part of `#p_body`), like the mannequin's torso rect.
- **Limbs** — tapered capsules (`_sig_taper`): width lerps root→tip with
  semicircle caps. Upper arm 0.064→0.056H, forearm 0.058→0.042H, thigh
  0.080→0.062H, shin 0.064→0.050H (chunky). Muscle lives in the taper,
  not in decoration.
- **Hands** — mitten ellipse (rx 0.032H, ry 0.038H) + small thumb nub
  (triangle) on the inner side. No fingers (fiddly at 0.14H scale; the
  skill's minimum viable hand).
- **Feet** — closed-spline shoe blob, toe toward +x, sole exactly at the
  feet point (leg-space 0.295H chunky / 0.380H natural). The shin segment
  ends 0.03H above the sole so its rounded cap hides inside the shoe.

## 4. Shading model — baked, no live filters

Flat fills + hard cel bands (all geometry, seek-safe, deterministic).
Light from upper-left, consistent across every part:

| role | bright (hero) | dim (loser) |
|---|---|---|
| body fill `BODY` | `#F4EAD2` cream | `#9C9178` (~×0.63) |
| far-limb fill `FAR` (L side) | `#D5C6A2` | `#847857` |
| cel shadow `CEL` | `#C6A86F` | `#6B5E44` |
| far cel `FARCEL` | `#AE8F5C` | `#5F543C` |
| head highlight `HL` | `#FFFDF3` | `#D6D0BE` |
| outline (both states) | `#262A66` indigo | `#262A66` |

Baked elements: right-edge cel band on every limb segment (0.32 width
fraction); right-flank crescent on the torso; jaw crescent on the head;
chin contact-shadow band (baked AO where head meets torso) + matching
shadow crescent on the torso top; dome highlight ellipse (upper-left).
Outline: **one weight per figure**, `max(2, round(0.011·H))` (6px at
hero) — outline discipline per the study. `dim=True` swaps the palette,
kills the halo; reflection stays (same contract as the mannequin).

## 5. Joint system — overlap table (fractions of H)

No dot caps (v2 correction: dots read as hardware). Each segment carries
a fat rounded end centered **within ~0.03H of the pivot on both sides**,
so the two end-discs always overlap at any bend angle — verified
pixel-clean at fore=150°, fore=95°, knee=140° (`proof/e2_*.png`).

| pivot | parent extends past | parent end width | child starts above | child top width | bury check |
|---|---|---|---|---|---|
| shoulder | — (static torso) | — | 0.040 above (arm top) | 0.064 | arm top cap buried in trapezius shelf; bump ≤0.017H reads as deltoid |
| elbow | 0.025 past | 0.056 | 0.028 above | 0.058 | end-discs overlap at 150° flexion |
| hip | — (static torso) | — | 0.040 above (thigh top) | 0.080 | thigh top 0.10H inside torso |
| knee | 0.025 past | 0.062 | 0.028 above | 0.064 | end-discs overlap at 140° flexion |
| neck | — (static torso) | — | chin 0.01 into torso | — | chin overlap, baked contact shadow |

Pin radii are sized to **dominate content at every angle** (pivot→child
box-center + child-box half-diagonal), so the px transformOrigin never
drifts: chunky head 0.30 / arm 0.52 / fore 0.24 / leg 0.46 / shin 0.20 /
tilt 1.25; natural head 0.17 / arm 0.57 / fore 0.26 / leg 0.54 /
shin 0.24 / tilt 1.25.

## 6. Presence strategy (faceless, but present)

1. **Directional head** — the egg is wider at the brow and tapers to the
   chin, so head pitch/yaw reads as facing even with no face (asymmetry
   = direction cue). 0.30H on chunky = thumbnail readability.
2. **Consistent baked light** — upper-left key: dome highlight, right-side
   cel bands, jaw crescent. Light consistency is a premium marker; it
   also gives the blank head a "lit side / shadow side" that reads as
   form, not flatness.
3. **Contact grounding** — baked chin shadow where head meets torso;
   contact-shadow ellipse + floor reflection under every figure (their
   grammar, kept).
4. **Posture carries emotion** — unchanged: POSE_LIB's spine-angle acting
   (vertical + head-up = confident; folded >45° + head-down = defeated).
5. **Restraint** — no face, no costume, no accent color on the figure.
   The figure is the actor; meaning-beats get the reel's one accent.

Minimal-face was rejected for v1 per the study (highest-risk move).

## 7. Integration contract (how it fits `figures.py`)

- `figure(..., variant="signal", prop="chunky"|"natural")` — new `prop`
  kwarg defaults so existing callers are untouched; unknown variant/prop
  raises `ValueError`.
- The mannequin code path is **byte-identical** (branch returns before it;
  its block was not edited — only the signature/docstring/branch around
  it changed).
- DOM ids, `_pin`/`_org`, `_apply_pose`, POSE_LIB, and all motion
  primitives (`idle`, `walk`, `defeat_staged`, …) are reused unchanged —
  verified: all 34 poses × 2 props × bright/dim build (136 figures), all
  joint ids present, all org keys registered, every primitive runs.
- Hard rules honored: seek-safe (all state = real tweens/sets), no live
  SVG filters (all shading is baked geometry), deterministic (no
  `Math.random`), no baked transforms on rotating joint groups.

## 8. Proof results

`proof/proof_signal.png` — 4 poses at hero 518px:
**stand** (clean rest silhouette, deltoid shoulders read as anatomy),
**talk_a** (crossed-gesture reads, no tangles), **wave** (arm 170° +
fore 150°: joint holds, no gap), **slump3** (42° spine fold + 65° head
drop + knee bend: fully articulated, no detached parts). Elbow/knee
zoom crops at 95°/140°/150° show continuous flesh, crease lines only.
Dim variant verified (`proof/dim_test.png`).
