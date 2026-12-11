---
name: character-design
description: "Use when the user asks for 'character animation', 'make the character walk / point / talk', 'character rig', 'expressions', 'IK for the arm', or says a character 'looks blobby / fake / not real'. Headless 2D character design + animation for the HyperFrames/GSAP pipeline: rigs, expression systems, pose libraries, two-bone IK, walk cycles. Read before building any character shot."
version: 1.0
license: MIT
---

# Character Design — headless 2D characters that read as real

Characters look "blobby" for structural reasons, never rendering reasons: no skeleton underneath, limbs as single bent tubes, circle head with dot eyes, hands as circles. This skill fixes the structure. Everything here is implementable headless: Python generates the SVG, all motion is precomputed numbers, GSAP plays them back. No GUI tools, no runtime randomness, no `onUpdate`.

**The non-negotiables of this pipeline** (from the studio's banked bug list):

- HyperFrames captures by SEEKING. `tl.eventCallback("onUpdate")`, child-tween `onUpdate`, and `tl.call()` do **not** fire during capture. All visual state = real tweens (`tl.to`/`tl.fromTo`) or discrete `tl.set()` steps. Never `onUpdate`, never `Math.random()` for anything seek-visible (fixed seeds / deterministic functions only).
- No live SVG filters (`feTurbulence`, displacement). Bake texture/wobble into path data at build time (rough.js with fixed seeds, or Python-baked wobble); grain goes in at the ffmpeg mux step.
- `<g>` + existing `transform="translate(x y)"` trap: GSAP parses it into absolute x/y, so `tl.to(el,{x:600})` sets x=600 absolute, not +600. Animate limbs as **numeric x/y/rotation tweens on pre-parsed transforms**, or `tl.set()` whole `transform` attributes per keyframe.
- `transformOrigin:"center"` + baked `scale(0.01)` misplaces asymmetric groups (the smoothOrigin trap). Joint groups rotate about their own local origin — see the rig pattern below — so you never need transformOrigin at all.
- Timeline duration = latest tween end. Bound every `repeat`/`yoyo`; verify duration with ffprobe after any timeline edit.

## Related skills

- **character-3d** — the 3D counterpart (Blender rigs, mocap, ARKit lip-sync). Use that for 3D characters; this skill is 2D SVG only. Do not duplicate its content.
- **motion-reel-design** — the core animation skill; characters built here perform inside its compositions.
- **excalidraw-studio** — hand-drawn rendering of the generated SVG (rough.js, fixed seeds) when the video wants the sketch look.
- **script-studio** — shot list / staging table: which pose and expression each beat needs, before any keyframes.
- **studio-audio** — whisper word timings drive mouth shapes and gesture hits; SFX placement rules for footsteps/impacts.
- **video-editing** — the edit timeline that receives the rendered character shots.

## When to use

- Any shot with a human(oid) character: walk, talk, point, hold, sit, react.
- When a character "looks fake" — run the looks-real checklist before touching rendering.
- Before animating: lock the rig, the expression set, and the pose keyframes. **No keyframes before the rig is approved** (same discipline as type-lock in typography-design).

## Prior art in this studio (read before building)

- `~/workspace/motion-reels/character-rig/` — **`rig.py` is the studio's reusable parametric rig** (built Oct 31 2026 from this skill's spec): `Character(age, height, build, presentation, …)` → FK `solve()` → `Emitter(skin="vector"|"neon")` → named flat SVG groups + GSAP `pose_js`/`expression_js`. Start here for any new character; extend `rig.py`, don't fork it. See `RIG.md` for the API.
- `~/workspace/motion-reels/god-proof/` — `gen_character.cjs` generates a named-joint SVG rig with rough.js (fixed seeds, zero flicker); `PROOF.md` documents the seek-safe walk keyframes (10 keys, legs ±28°, arms counter-swing, 2× bob). Single-piece limbs, no knee/elbow joints — this skill is the upgrade path.
- `~/workspace/motion-reels/walk/` — `human_rig.py` is a **proven** part-based rig: forward kinematics, tapered tube parts, 24-frame walk cycle with real joint angles, far-side darkening, ponytail secondary motion. Steal its numbers (cited in the walk table below).

---

## 1. Construction — skeleton first, head-unit proportions

A character that reads as "real" is a skeleton with shapes hung on it, drawn in this order: **line of action → skeleton → masses → face → hands**. Never start with the outline.

### Head-unit system

Measure everything in heads. 1 head = the head height (crown to chin) = **100 units** in the generator.

| Style | Total height | Use |
|---|---|---|
| Realistic adult | 7.5–8 heads | grounded drama, explainer presenters |
| **Motion-graphics default** | **6 heads** | **this pipeline's sweet spot: face stays readable at reel sizes** |
| Stylized/cute | 4–5 heads | comedy, mascots (bigger head = more readable face) |

### Parametric age ladder (a child is never a scaled adult)

The builder takes `age_years` and interpolates this ladder (anatomy refs):

| age | heads tall | leg frac (hip→ankle ÷ H) | arm frac (shoulder→wrist ÷ H) |
|---|---|---|---|
| newborn | 4.0 | 0.38 | 0.33 |
| 1 | 4.5 | 0.40 | 0.34 |
| 2 | 5.0 | 0.42 | 0.35 |
| 5 | 5.5 | 0.45 | 0.36 |
| 8 | 6.0 | 0.47 | 0.37 |
| 12 | 6.5 | 0.48 | 0.37 |
| 16 | 7.0 | 0.49 | 0.38 |
| 25+ adult | 7.5 | 0.50 | 0.38 |

**Chain-math rule (authoritative):** `hip_y = leg_frac · H`; `thigh_len = shin_len = (hip_y − ankle_h) / 2`. Segment-fraction tables are sanity checks; the chain is what the builder solves — this prevents thigh+shin ≠ leg-length inconsistencies.

### Parameter API

```python
generate_character(age_years=25, height_cm=170, build=0.5, muscle=0.5,
                   presentation=0.5, skin_tone=..., hair_style='short',
                   palette={...}) -> Character
```

- **build** 0..1 (slim→heavy): width multipliers — chest 0.80→1.35, waist 0.75→1.55, hips 0.85→1.45, thigh 0.85→1.30 (interpolate; full table in RIG_SPEC §3.3).
- **presentation** 0..1 (masc→fem): shoulder 1.30→1.00 heads, hip 0.70→1.00 heads, waist/chest 0.95→0.75, jaw/head width 0.85→0.70, hair long+ponytail option, limb width ±8%.
- **muscle** sharpens the tube profile (wide mid-limb, taper at joints); **weight** widens uniformly. Keep both sliders.
- Full numbers: `~/workspace/skill-harvest/workerA-character/RIG_SPEC.md` §3.

Landmarks for the 6-head rig (y-down SVG, origin at feet center on the ground, y negative upward):

| Landmark | y | Notes |
|---|---|---|
| Crown | −600 | head 100 tall: crown −600, chin −500 |
| Chin / neck | −500 / −480 | head pivot at neck (0,−480) |
| Shoulder joints | −460 | at x = ±55 (shoulder width ≈ 1.1 heads — stylized narrow is fine, keep ≥1 head) |
| Hip joints | −280 | at x = ±25 |
| Knee | −140 | mid-leg: thigh 140, shin 140 |
| Ankle / ground | 0 | foot extends +x (facing direction) |

Proportions to hard-code: torso (neck→hip) ≈ 2 heads; leg (hip→ankle) ≈ 2.8 heads, knee at midpoint; arm (shoulder→wrist) ≈ 1.7 heads, elbow slightly above midpoint (upper 90, fore 80); hand ≈ 0.6 head; foot ≈ 0.9 head long. Shoulder width 1–1.5 heads, hip width 0.5 head. These numbers are the difference between "person" and "blob": a blob has no waist, no knee midpoint, no shoulder line.

### Anti-blob construction rules

1. **Every limb is two segments with a visible joint.** Single bent tubes read as worms. Thigh+shin, upper+forearm, always.
2. **Torso is a tapered shape, not an oval.** Shoulders wider than waist wider than hips (or the reverse for heavy builds). Draw the center line of action first, then hang width on it.
3. **Head is not a circle.** Ellipse + jaw: take the ellipse and pinch the lower third into a chin wedge (two extra points). Even 6 px of jaw reads as "skull".
4. **Joints at real anatomical points.** Shoulder at the deltoid cap, elbow at the arm's midpoint, hip at the crotch line, knee at mid-leg. A joint 20 px off reads instantly as wrong.
5. **Two-tone side shading.** Far-side limbs darkened ×0.72–0.8 (as in `human_rig.py`'s `dc()`). Instant depth with zero extra geometry.

---

## 2. The rig pattern — flat FK groups, precomputed transforms

### SVG group hierarchy

Named groups, one per rigid segment. **Flat, not nested**: every segment is a direct child of `#char`, positioned by its own baked transform. This kills the nested-`svgOrigin` problem entirely — each segment's local origin IS its joint.

```
#char                       (root; origin at feet center, ground y=0; squash & stretch applied here)
  #torso      joint (0,-280)    drawn rel joint: neck at (0,-200), width ±38→±30
  #head       joint (0,-480)    drawn rel joint: ellipse center (0,-50) rx45 ry50 + jaw
    #eye-l #eye-r #brow-l #brow-r #mouth   (face parts, head-local coords)
  #uarm-l     joint (-55,-460)  drawn (0,0)→(0,90),  width 20→16
  #farm-l     joint = elbow     drawn (0,0)→(0,80),  width 16→13; hand at (0,86)
  #uarm-r / #farm-r             (mirror)
  #thigh-l    joint (-25,-280)  drawn (0,0)→(0,140), width 30→24
  #shin-l     joint = knee      drawn (0,0)→(0,140), width 24→18; foot at (0,140)
  #thigh-r / #shin-r            (mirror)
```

Draw order back-to-front: `#uarm-far, #farm-far, #thigh-far, #shin-far, #torso, #thigh-near, #shin-near, #head, #uarm-near, #farm-near`. (Near/far = which side faces camera in a 3/4 view; far side gets the ×0.75 darkening and a −8 px x-offset.)

Joint caps: small circles at shoulder/hip/elbow/knee pivots hide hinge gaps (as in `gen_character.cjs`'s `cap-*` groups).

> **v2 correction (Oct 31, 2026 — character-rig rebuild, parent audit):**
> Dot caps READ AS HARDWARE. Blue circles at elbows/knees made the v1
> character look like a wooden mannequin — the parent killed it on sight.
> **Never draw joint hardware.** Instead: give every segment 12–16 hu of
> axial overlap past/above the pivot with ROUNDED ends (parent segment
> extends past the joint, child segment starts above it). The overlap
> rotates with the segments and the rounded ends merge into continuous
> flesh at every angle. Joints are implied by anatomy (crease shading,
> muscle profile), never drawn as circles. Verified: 98° knee, 120°
> shoulder, 90° hip all hold with zero background gaps and zero caps.

### Angle convention (authoring)

Author angles as **φ = degrees forward from vertical, positive = toward the facing direction**. Facing = +x. The generator converts to SVG rotation with `rotation = −φ` (because SVG positive rotation is clockwise = backward for a right-facing character). Elbow/knee **flexion f ≥ 0** = how much the joint bends from straight; child segment angle = parent φ ± f (sign by pole: knees bend backward, elbows bend forward — see §5).

### Forward kinematics (Python, build time)

```python
import math
def seg(root, phi_deg, L):
    """child joint position; phi measured forward-from-down, y-down coords"""
    a = math.radians(phi_deg)
    return (root[0] + L*math.sin(a), root[1] + L*math.cos(a))
```

Chain: `knee = seg(hip, thigh_phi, 140)`; `ankle = seg(knee, thigh_phi - knee_flex, 140)` (knee bends backward ⇒ subtract). `elbow = seg(shoulder, arm_phi, 90)`; `wrist = seg(elbow, arm_phi + elbow_flex, 80)` (elbow bends forward ⇒ add). Emit each segment as `<g id="..." transform="translate(jx jy) rotate(-phi)">` with geometry drawn relative to the joint.

### GSAP playback (seek-safe)

GSAP parses the baked `transform` into numeric x/y/rotation. Animate with **numeric tweens only**:

```js
// keyframe table from Python: [{t, seg: {id: [x, y, rot]}}]
keys.forEach((k, i) => {
  for (const [id, [x, y, r]] of Object.entries(k.seg))
    tl.to('#' + id, {x, y, rotation: r, duration: k.dt, ease: 'power2.inOut'}, k.t);
});
```

For stepped/pose-to-pose motion use `tl.set(el, {x, y, rotation: r})` at key times. Either way: no `svgOrigin`, no `transformOrigin`, no nested rotation math at runtime. **All joint math happens in Python at build time; GSAP only interpolates numbers.**

### 3/4 view and facing

Default character faces +x (screen right). Mirror for −x by negating x positions and φ signs (as `human_rig.py` does with `mirrored`). Head is the only part that needs true 3/4 geometry; body stays profile — this is the standard motion-graphics cheat and it reads fine.

### Bones, slots, skins (the Spine model, adapted)

Formalizing what the rig already approximates (Spine runtimes are MIT — architecture described, not cloned):

- **Bone** = invisible transform node: `name` (snake_case + `_l`/`_r` anatomical sides), `parent`, rest x/y/rot, `len`. Chains read parent-first: `chest → shoulder_l → upperarm_l → forearm_l → hand_l`. Every bone's local origin IS its joint — geometry is drawn in bone space as a child group, so rotation about the origin = rotation about the joint. No `svgOrigin`/`transformOrigin` ever.
- **Slot** = named mount point on a bone holding exactly one attachment at a time. The mouth/eyelid/hand `tl.set()` swaps are precisely this — name the pattern so every future replaceable part follows it: new swappable part = new slot + attachment list (eyes: `lid_open_100/75/50/25/0`; hands: `hand_open/hand_fist/hand_point`).
- **Skin** = named attachment set per slot. The parametric generator (§1) is a skin factory: same bones + same pose/expression data drive `skin_male_adult`, `skin_female_child`, etc. Geometry builders are functions of `(bone_lengths, widths, palette, hair_style, face_params)` — the animator never touches geometry.
- **Draw order = explicit slot list**, independent of the bone tree: `uarm_far, farm_far, thigh_far, shin_far, foot_far, torso, thigh_near, shin_near, foot_near, head, face, features, uarm_near, farm_near, hand_near`.
- **Transform constraints as a builder post-pass** (never runtime): after FK, apply `head_pitch = −(torso_pitch)·0.8` (head counter-rotation) and shoulder-follow — replaces hand-tuned head-stabilization numbers with a rule every animation gets free. IK↔FK blending = lerp the two solutions' joint angles over 2–3 frames (no pop when a foot leaves the ground).

---

## 3. Expression system — FACS action units, not illustrations

Expressions are **AU intensity vectors** (Ekman & Friesen — AU numbers/names are public facts), not illustrations. Each AU maps to a concrete geometry parameter; intensities 0..1. This buys the single highest-value "reads real" upgrade: the **Duchenne distinction** — genuine smile = AU6 (cheek raiser, lower-lid squint + crow's feet) + AU12; polite smile = AU12 alone. Animate AU6 and the same mouth reads sincere vs fake.

### AU → 2D geometry map

| AU | Name | 2D geometry effect |
|---|---|---|
| AU1 | inner brow raiser | brow path inner ends rise 8px·i |
| AU2 | outer brow raiser | brow path outer ends rise 6px·i |
| AU4 | brow lowerer | brows drop 7px·i + pull together 8px·i |
| AU5 | upper lid raiser | eye aperture +0.25·i (clamp 1) |
| AU6 | cheek raiser | **lower lid rises** (squint from below), eye_open −0.3·i; 2 short crow's-feet arcs at outer eye corner |
| AU7 | lid tightener | lids narrow, eye_open −0.35·i |
| AU9 | nose wrinkler | 2 short diagonal lines at nose bridge (draw/hide) |
| AU10 | upper lip raiser | upper lip lifts 8px·i, teeth show |
| AU12 | lip corner puller | mouth corners up/out 10px·i, mouth_w +6px·i |
| AU14 | dimpler | mouth widens 8px·i, corners tighten |
| AU15 | lip corner depressor | mouth corners down 10px·i |
| AU17 | chin raiser | chin crease (draw/hide) |
| AU18 | lip pucker | mouth small + round (w=12, pushed) |
| AU20 | lip stretcher | mouth wide +14px·i, thin, corners back |
| AU24 | lip presser | lips pressed to a line (slight down-curve) |
| AU25/26/27 | lips part / jaw drop / mouth stretch | mouth_open 6/16/28px·i; head pitch +3/+5°·i |
| AU43 | eye closure | lids shut |
| AU61–64 | gaze | pupil offset (±6, ±4)px·i |

### Expression presets (AU intensity dicts)

| Expression | AUs | Head | Notes |
|---|---|---|---|
| neutral | {} | 0/0 | baseline |
| happy_duchenne | AU6:0.7, AU12:0.8, AU25:0.3 | tilt +4, pitch −3 | crow's feet visible — genuine |
| happy_polite | AU12:0.6 | tilt +2 | no AU6 — "camera smile" |
| sad | AU1:0.8, AU4:0.5, AU15:0.8, AU17:0.4 | pitch +8 | grief brow: inner up + together |
| cry | AU1:1.0, AU4:0.7, AU15:0.9, AU6:0.5, AU7:0.5 + tears (§3b) | pitch +12 | squint through tears + shoulder tremor |
| angry | AU4:1.0, AU5:0.6, AU7:0.7, AU24:0.8, AU17:0.4 | pitch +5 | lids tight, lips pressed line |
| fear | AU1:0.8, AU2:0.8, AU4:0.6, AU5:0.8, AU20:0.7, AU26:0.6 | pitch +3, tilt −4 | brow raised AND knitted |
| surprise | AU1:1.0, AU2:1.0, AU5:1.0, AU27:0.8 | pitch −6 | no AU4 (distinguishes from fear) |
| disgust | AU9:0.8, AU10:0.6, AU15:0.6, AU17:0.5 | tilt +6 | nose wrinkle is the marker |
| contempt | AU12R:0.7 (unilateral) | tilt +5 | one-sided smirk — asymmetry sells it |
| determined | AU4:0.7, AU7:0.5, AU24:0.6 | pitch +4 | brow down, lids tight, lips pressed |
| peaceful | AU43:0.7, AU12:0.25 | pitch +6, tilt +3 | heavy lids + faint smile |
| thinking | AU1R:0.6, gaze +5px side, AU14:0.3 | tilt +8 | asymmetry = cognition |

**Asymmetry rule:** perfectly symmetric faces read as mannequins. Every expression gets ≥1 asymmetric element. **Brows lead the mouth by ~80 ms** on transitions (brow muscles are faster — reads natural). Transition time 0.25–0.4 s, `power2.inOut`.

### §3a Eye construction (reads real, not cartoon)

Per eye, head-local (head 90×100, eye centers (±20,−55)):

1. **Sclera:** almond path, fill `#ece7dd` — warm off-white, **never pure white** (pure white = flat). Upper-lid shadow band: overlay path, `#00000022`, top 25% of sclera.
2. **Iris:** circle, diameter = **1/3 of eye width** (~13 units), top 15% tucked under upper lid. 3 baked concentric circles (limbal ring darkest `#2a1f14` → mid iris color → inner lighter) + 12–16 fixed-seed radial striation strokes.
3. **Pupil:** 45% of iris diameter, `#0d0a08`.
4. **Highlight (the #1 realism cue):** ONE clean white shape at upper-left of pupil overlapping the pupil/iris boundary (light-source side), ~18% of pupil diameter, opacity 0.95; faint secondary arc on lower iris edge (0.25). **Must match the scene light direction** — bake per shot.
5. **Lids:** upper lid 3px stroke along almond top; lid crease arc 6px above; lower lid 1.5px; tear duct = small pink wedge at inner corner; lash line = short tapered strokes fanning outward, denser upper, varying length (uniform lashes read fake).
6. **Gaze:** iris+pupil+highlight move as one group, ±6px x, ±4px y max.

### §3b Tears (crying)

- **Meniscus:** 1.5px white 0.6 line along lower lid when crying ≥ 0.5.
- **Well-up:** small ellipse at inner canthus, scale 0→1 over 0.5 s.
- **Teardrop (parametric):** circle radius r + quadratic tip — `M(−r,0) A(r,r) … Q(0,−2.6r)(0,−3.2r) Q(0,−2.6r)(r,0)`; fill `#cfe8ff`, white 0.7 highlight dot.
- **Streak:** vertical wobble path from inner canthus down cheek (`x += 2·sin(y·0.3)` baked), 2px `#bcd8f055` + drop at tip.
- **Animation (seek-safe):** 4 attachment stages per eye via `tl.set` — `dry → welling → streak → drop_falling` (drop translates down 30px); wells at cry+0.5s, streaks at +1.5s, drops loop every 1.2s with deterministic per-eye phase offsets.

### Implementation: replacement mouths + parametric brows/eyes

- **Brows/eyes:** parametric. Brow = short path; numeric `tl.to()` on y/rotation. Eyelid = precomputed `d` per `eye_open` step (5 steps: 0/.25/.5/.75/1), swapped with `tl.set()`.
- **Mouth:** expression mouths + 9 visemes (§3c) as precomputed path `d` strings. Swap with `tl.set(mouth, {attr:{d: MOUTHS.happy}})` — seek-safe replacement, same technique as caption word-swap engines. No runtime path morphing.
- **Blinks:** every 3–5 s (deterministic schedule): `tl.set()` lids through closed for 0.12 s.
- **Talk:** visemes driven from whisper word timings (studio-audio); jaw (`head` pitch +2–4°) follows `mouth_open`.

### §3c Visemes — the 9-shape set (shape facts; never bundle a binary)

The de-facto 2D standard (Hanna-Barbera 6 + 3 extended). 9 mouth attachments per skin, swapped with `tl.set`. Mouth-local units, center (0,−28), rest width 22. License note: adapt the shape set (facts); the Rhubarb binary's license is unclear ("Other") — do not bundle it.

| Viseme | Shape | w | open | corner | teeth | Sounds |
|---|---|---|---|---|---|---|
| A | open | 24 | 18 | 0 | lower teeth | cat, bat |
| B | **closed** | 22 | 0 | 0 | — | my, buy, pie (m/b/p) |
| C | narrow | 14 | 5 | 0 | slight | eat, see |
| D | wide | 34 | 7 | +2 | upper+lower | ate, aid |
| E | relaxed | 24 | 4 | 0 | — | bird, her |
| F | teeth-on-lip | 24 | 3 | 0 | **upper teeth bar on lower lip** | if, off |
| G | rounded | 14 | 10 round | 0 | — | school, blue |
| H | smile | 36 | 5 | +8 | upper teeth | heat, tree |
| X | rest | 22 | 2 | 0 | — | silence/pauses |

Preston Blair mapping: A→MBP, B→etc, C→E, D→AI, E→O, F→U, G→FV, H→L, X→rest. **Driving:** whisper word timings → visemes (B on m/b/p boundaries, A on vowel peaks, G on rounded vowels, F on f/v); **minimum 2-frame hold** per viseme (faster = chatter); jaw follows `mouth_open`.

---

## 4. Pose library — joint angles per pose

Angles in the §2 authoring convention (φ forward-positive, flexion f ≥ 0). `hips_y` = vertical offset of the hip joints (bob/crouch). Facing +x.

| Pose | head | torso | shL/elL | shR/elR | hipL/knL/anL | hipR/knR/anR | hips_y | Notes |
|---|---|---|---|---|---|---|---|---|
| **stand** | 0 | +2 | 4/8 | 4/8 | 0/4/0 | 0/4/0 | 0 | weight even; slight elbow/knee softness — locked-straight limbs read robotic |
| **stand-relaxed** | +3 tilt | +4 | 8/14 | 2/10 | 2/6/0 | −4/4/0 | −4 | contrapposto: one hip dropped, torso counter-lean |
| **point-R** | +4 toward target | +8 | 6/10 | **78/5** | 2/6/0 | −6/8/+4 | −6 | pointing arm forward-up; other arm relaxed; lean into it |
| **hold-box** | 0 | +10 | 55/65 | 55/65 | 0/6/0 | 0/6/0 | −10 | both forearms up/in; torso leans back +10 to counter weight |
| **sit** | 0 | −4 | 22/30 | 22/30 | **90/−88/0** | **90/−88/0** | **−150** | thighs horizontal, shins vertical; hands rest toward knees |
| **reach-up** | −8 | −6 | 150/10 | 150/10 | 0/4/−8 (heels lift) | 0/4/−8 | +10 | stretch: scaleY 1.04 on #char (see §7) |
| **wave** | +2 | +2 | 6/10 | 120/15→(forearm oscillates ±20° at 6 Hz, precomputed) | 0/4/0 | 0/4/0 | 0 | wave is forearm-only; upper arm plants |
| **crouch** | +6 | +28 | 30/40 | 30/40 | 55/−70/+10 | 55/−70/+10 | −110 | knees track over feet; heels may lift (ankle +10) |

Rules: **torso counter-rotates against hips** (walk: ±3°; point: shoulders square to target); **head counter-tilts to stabilize** (keeps gaze level — the #1 "real" cue); **never bend a joint past its anatomical stop** (elbow f ≤ 145, knee f ≤ 135); **feet plant**: in any grounded pose the support foot stays flat (ankle compensates: `ankle_flex = −(thigh_φ + knee_flex·0.5)`).

### Extended poses (harvest additions)

| Pose | head | torso | shL/elL | shR/elR | hipL/knL/anL | hipR/knR/anR | hips_y | Notes |
|---|---|---|---|---|---|---|---|---|
| **kneel** | +4 | +12 | 20/30 | 20/30 | 95/95/0 (down knee) | 85/85/0 (up, foot flat) | −185 | one knee on ground; back tall |
| **bend_fwd** | +10 | +38 | 25/15 | 25/15 | 8/8/−8 | 8/8/−8 | −25 | hinge at hips, knees soft; head counter-pitches to keep gaze |
| **jump_anticip** | +6 | +22 | 25/35 | 25/35 | 50/65/+8 | 50/65/+8 | −95 | the crouch before the leap |
| **jump_apex** | −6 | −4 | 120/20 | 120/20 | 35/45/−10 | 25/55/−10 | +140 | tucked, arms up/out; **asymmetric legs read natural** |
| **jump_land** | +8 | +25 | 30/40 | 30/40 | 55/70/+8 | 55/70/+8 | −110 | = deep crouch; squash 0.92 on #char |
| **cry_sit** | +18 | +24 | 45/70 | 45/70 | 90/86/0 | 90/86/0 | −150 | head bowed, arms wrap knees; + tremor |
| **determined** | +4 | +6 | 10/95 fist | 10/95 fist | 2/6/0 | −4/6/0 | −6 | fists clenched at sides |

**Hand attachments** (slot swaps): `hand_open` (mitten + thumb wedge), `hand_fist` (rounded box + thumb bar), `hand_point` (index extended). Wrist angle = forearm angle ±10°.

**Pose import from pose-estimation (OpenPose BODY_25 — naming facts only, custom license, no code):** keypoints 0 nose, 1 neck, 2/5 shoulders, 3/6 elbows, 4/7 wrists, 8 mid-hip, 9/12 hips, 10/13 knees, 11/14 ankles. Convert: `φ = atan2` per segment pair, `flex = 180° − interior_angle`; smooth temporally (Savitzky–Golay window 5, deterministic); clamp to anatomical stops. **Unvalidated on real footage — hand-tune the contact/down/passing/up keys after import.**

Pose transitions: 0.35–0.5 s `power2.inOut` between pose keyframes; add 0.12 s anticipation (slight opposite move) before big gestures — anticipation is what sells weight.

## 5. Two-bone IK — trigonometry, precomputed per frame

Use IK when the **end effector has a job**: foot planted on the ground, hand on a prop, finger on a button. Author the target path; Python solves the joints; GSAP tweens the numbers. (FK §2 is for authored swings; IK is for planted contacts. Walk stance phase = IK; walk swing phase = FK.)

### The math (law of cosines)

Root R=(rx,ry), bones L1 (upper) → L2 (lower), target T=(tx,ty), pole s = +1 (elbow/knee bends toward +φ/forward) or −1 (backward). y-down, φ forward-from-down as in §2.

```python
import math
def ik2(root, target, L1, L2, pole):
    dx, dy = target[0]-root[0], target[1]-root[1]
    d = math.hypot(dx, dy)
    d = min(max(d, abs(L1-L2)+1), L1+L2-1)          # clamp to reachable annulus
    phi_base = math.degrees(math.atan2(dx, dy))      # direction root→target, forward-from-down
    cosA = (d*d + L1*L1 - L2*L2) / (2*d*L1)
    A = math.degrees(math.acos(min(1, max(-1, cosA))))  # root-to-target vs root-to-elbow
    root_phi = phi_base - pole*A
    cosE = (L1*L1 + L2*L2 - d*d) / (2*L1*L2)
    E = math.degrees(math.acos(min(1, max(-1, cosE))))  # interior angle at elbow/knee
    flex = 180.0 - E                                    # >= 0 when bent
    # child segment angle: knee bends backward (subtract), elbow forward (add)
    child_phi = root_phi + pole*flex
    elbow = (root[0] + L1*math.sin(math.radians(root_phi)),
             root[1] + L1*math.cos(math.radians(root_phi)))
    return root_phi, flex, elbow, child_phi
```

Pole conventions: **legs s = −1** (knees bend backward), **arms s = +1** (elbows bend forward). The clamp on `d` is load-bearing: at full extension the elbow plane is undefined and the solution snaps — always keep 1 px of bend (the `L1+L2−1` clamp) exactly like game-engine two-bone solvers do.

### Seek-safe usage pattern

1. Author the effector path in Python: e.g. foot target = ground line, x moving at walk speed during stance; hand target = prop position with a small arc.
2. Solve `ik2()` per frame (every frame for stance, or every 2–3 frames + GSAP tween between).
3. Feed (root_phi, flex) into the §2 FK emitter → segment transforms → GSAP numeric tweens.
4. Blend IK↔FK at phase boundaries over 2–3 frames (lerp the joint angles) so there is no pop when the foot leaves the ground.

Never solve IK at runtime in the browser. The solver runs in Python; the timeline only ever sees numbers.

---

## 6. Walk cycle — phase table → precomputed keyframes

One full cycle = **2 steps**, 24 frames @ 24 fps (1.0 s; 1.25–2.0 s also fine for heavier characters). 8 keys: contact / down / passing / up per leg, mirrored. Angles follow §2 convention; near leg = the leg making contact at key 0. (Numbers cross-checked against the proven `walk/human_rig.py`: thigh ±26°, knee 8→42°, arms ∓19°, bob 0.075·cos(2ph), torso pitch 4±1.5°.)

| Key | f | Near thigh φ | Near knee f | Near ankle | Far thigh φ | Far knee f | Far ankle | hips_y | Torso pitch | Arm-N φ / flex | Arm-F φ / flex | What's happening |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **contact** | 0 | +26 | 6 | +6 (heel) | −22 | 10 | +14 | 0 | +3 | −19 / 14 | +19 / 14 | leading heel strikes; arms counter the legs |
| **down** | 3 | +16 | 18 | +2 (flat) | −10 | 30 | +18 | **−12** | +4 | −13 / 16 | +13 / 16 | weight loads, knee cushions, body lowest |
| **passing** | 6 | −4 | **55** | −6 | +6 | 16 | +6 | −4 | +3 | +2 / 20 | −2 / 20 | swing leg folds and passes; body rising |
| **up** | 9 | −20 | 20 | **−14 (toe-off)** | +18 | 8 | +8 | **+6** | +2 | +16 / 14 | −16 / 14 | push off the toe, body highest |
| **contact′** | 12 | −22 | 10 | +14 | +26 | 6 | +6 | 0 | +3 | +19 / 14 | −19 / 14 | mirror of key 0 (other leg leads) |
| **down′** | 15 | −10 | 30 | +18 | +16 | 18 | +2 | −12 | +4 | +13 / 16 | −13 / 16 | mirror of key 3 |
| **passing′** | 18 | +6 | 16 | +6 | −4 | 55 | −6 | −4 | +3 | −2 / 20 | +2 / 20 | mirror of key 6 |
| **up′** | 21 | +18 | 8 | +8 | −20 | 20 | −14 | +6 | +2 | −16 / 14 | +16 / 14 | mirror of key 9 |

Then key 24 = key 0 exactly (loop point; do NOT duplicate-render it — the cycle timeline ends at f24 which re-poses key 0).

Mechanics notes:

- **Two bobs per cycle.** hips_y hits its minima at the two down keys and maxima at the two up keys. This double-bounce is the walk's heartbeat — one bob per step reads as limping.
- **Arms oppose legs, elbows soft.** Arm swing ≈ 0.7× leg swing; elbow flex breathes 14→20° (never locked). Hands stay loose — fists read as marching.
- **Head stabilizes.** Head pitch = −(torso pitch)·0.8 + tiny nod (±1.5° at 2× step frequency). The head staying level while the body bobs is the strongest "real" cue in the whole cycle.
- **Foot during stance ≈ IK.** The planted foot should not slide: solve the stance leg with `ik2()` (§5) against a ground target moving at constant speed, or verify post-hoc that the ankle x-velocity ≈ ground speed. Foot skate is the fastest way to kill a walk.
- **Loop as a child timeline.** Build the 24-frame cycle as its own `gsap.timeline()`, `repeat: n` (bounded — duration trap), nested inside the master. Verify the loop point with ffprobe/frame inspection: f0 and f24 pixel-identical.
- **Secondary motion is precomputed, not simulated.** Ponytail/coat: sine offset growing toward the tip, phase-lagged 0.9 rad behind the body (`walk/human_rig.py` does exactly this). Deterministic, seek-safe.

Personality dials (same rig, different walk): step length (thigh ±26° → ±18° timid, ±34° confident), bob amplitude (0.075 → 0.04 sneak, 0.12 march), torso pitch (+4 → +12° tired hunch, −2° proud), arm swing (×0.3 → ×1.2), cycle length (24f → 18f hurry, 32f swagger). Change numbers, never structure.

### §6a Run cycle

One cycle = 2 steps, **16–20 frames** (8–10 f/step). Four keys per leg: **strike → down/compression → passing → up/flight**. Differences from walk:

- **Flight phase: both feet off ground 3–5 frames** — the defining feature. No flight, no run.
- Torso lean +10–15° forward; head counter-pitches to keep gaze level.
- Arms: elbows bent 80–100°, pumping opposite the legs, hands loose fists.
- Bob 2×/cycle, amplitude 1.5–2× walk; hips_y min at compression.
- **Foot lands under the body, not ahead** (ahead = braking look).
- Cycle dial: 20f jog → 14f sprint (stride ±34°, lean +18°).

### §6b Jump (7 phases, COM on a parabola)

COM: `y(t) = v0·t − g·t²/2`, sampled per frame (seek-safe by construction). 24 fps:

| Phase | Frames | Pose | #char scale | Notes |
|---|---|---|---|---|
| anticipation | 8–12 | jump_anticip | 0.96 (squash) | crouch; arms swing back |
| takeoff | 3–4 | legs extend → apex | 1.05 (stretch) | stretch leads by 1–2 f |
| rise | 6–10 | jump_apex | 1.02 | body rises, limbs tuck |
| apex hang | 4–6 | jump_apex, arms out | 1.00 | near-zero vertical velocity |
| fall | 6–10 | legs extend down, arms up | 1.03 | slight stretch |
| landing | 2–3 | jump_land | **0.90** (squash) | fast in (2 f) |
| recovery | 6–8 | → stand | → 1.00 | slow out; knees absorb |

Total ≈ 35–50 frames. **Asymmetric legs at apex** (one knee higher) read natural; symmetric = gymnastic.

---

## 7. Squash & stretch — without breaking the rig

Squash & stretch sells weight, but scaling limb segments breaks joint registration. Rules:

1. **Scale only `#char` (the root), never segments.** Origin at the feet, so squash reads as impact into the ground.
2. **Preserve volume:** `scaleX = 1/√scaleY`. Squash: scaleY 0.90–0.94 (landing/down key). Stretch: scaleY 1.04–1.07 (up key, reach, jump apex).
3. **Head counter-scale (optional, +10% real):** scale the `#head` group by the inverse (1/scaleY vertically) so the face doesn't distort — faces distorting reads as "cartoon", which is fine when intended, wrong when not.
4. **Timing:** squash over 2–3 frames on impact (fast in), recover over 6–8 (slow out). Stretch leads the motion by 1–2 frames (anticipation).
5. **GSAP:** numeric `tl.to('#char', {scaleX, scaleY, ...})` — root has no baked transform, so no origin trap. Cap the effect: beyond ±8% it stops reading as weight and starts reading as rubber-hose.

### §7a Secondary motion — deterministic bake (no runtime physics)

Bake in Python at build time (fixed `dt=1/60`, fixed seed — the timeline only sees keyframes). Verlet per chain node (after VRM4U spring bones, MIT):

```
inertia = (pos − prev) · (1 − drag)
spring  = (rest_pos − pos) · stiffness
accel   = gravity_vec · gravity + wind(t) · wind_strength
next    = pos + inertia + spring + accel·dt²
# distance-constrain |next − parent| = bone_len (2 iterations)
# angular clamp: deflection from rest ≤ max_angle  ← load-bearing; without it a fast head-turn throws the ponytail through the face
```

`wind(t)` = deterministic sum of sines. Material table:

| Material | stiffness | drag | gravity | max_angle | examples |
|---|---|---|---|---|---|
| hair_ponytail | 0.20 | 0.05 | 0.30 | 35° | ponytail, long strands |
| hair_short | 0.45 | 0.10 | 0.20 | 15° | bob cuts, fringe |
| cloth_light | 0.10 | 0.10 | 0.50 | 50° | skirt, loose sleeves |
| cloth_heavy | 0.25 | 0.20 | 0.60 | 25° | coat, jacket |
| accessory | 0.30 | 0.08 | 0.40 | 30° | earrings, ties, scarves |

Emit per-frame tail-joint angles as `tl.set` keys every 2 frames (12 keys/s is plenty for follow-through). **Cheap alternative** (proven in `human_rig.py`): phase-lagged sine — `offset_i = A·(i/n)·sin(phase − 0.9·(i/n))`, amplitude growing toward the tip.

---

## 8. The "looks real" checklist

Run this on a still frame BEFORE any motion work. Fix structure first; rendering never saves structure.

**Structure**
- [ ] Skeleton visible in the construction file (line of action → joints → masses), not just the outline.
- [ ] Head-unit proportions match the intended style row (§1 table); check 3 landmarks: shoulder width, knee midpoint, elbow midpoint.
- [ ] Every limb has two segments + a visible joint; torso tapers; head has a jaw.

**Silhouette (the blackout test)**
- [ ] Fill the character solid black, hide all interior detail, shrink to thumbnail size. Can a stranger name the action (walking? pointing? sitting?)?
- [ ] **Merge-point hunt:** no hand merged into torso, no forearm merged into thigh, no head merged into the shoulder line. Fix with **spacing, not detail**: move the elbow out 10 px, open the leg gap, turn the head.
- [ ] Negative space is intentional: clear gaps between arm/torso and between legs in every key pose. A pose with no negative space reads as a blob — the #1 cause of "why can't they look real?"
- [ ] Headless procedure: render the PNG, threshold to pure black/white in Python (PIL), view at 120 px tall. If it fails at 120 px it fails in motion.

**Face**
- [ ] Three systems present and independent: eyes (lids + pupils), brows (separate groups), mouth (replacement set). A face painted as one path can't act.
- [ ] Expression matches the parameter table (§3) — check brow angle and mouth corners numerically, not by vibe.
- [ ] ≥1 asymmetric element per expression. Blinks scheduled.

**Hands**
- [ ] Hands are **not circles**. Minimum viable hand: mitten path + thumb wedge (a small triangle on the inner side). Three poses as precomputed paths: open, fist, point.
- [ ] Wrist angle follows the forearm; hands don't dangle at anatomically impossible angles.

**Motion**
- [ ] Walk: two bobs per cycle, arms oppose legs, head stabilized, no foot skate, loop point pixel-identical.
- [ ] Run: flight phase visible (both feet off ground 3–5 f); foot lands under body.
- [ ] Transitions have anticipation (0.12 s opposite move) before big gestures.
- [ ] No locked-straight limbs in any held pose (min 4° softness in elbows/knees).
- [ ] Grounded poses: COM projection inside the support polygon (between feet / over stance foot); add torso counter-lean until it is.
- [ ] Genuine smiles show AU6 (cheek raiser + crow's feet); highlight present on the light-source side; tears staged for cry; viseme minimum-hold (2 f) respected.

---

## Do / Do Not

**Do:**
- Build skeleton-first; check head-unit proportions before drawing anything.
- Precompute ALL joint math in Python; GSAP tweens numbers only.
- Use flat segment groups (joint = local origin) — no nested rotation, no svgOrigin math.
- Swap mouths/eyelids with `tl.set()` replacement; tween brows/limbs numerically.
- Blackout-test every key pose at thumbnail size.
- Keep 1 px of knee/elbow bend always (IK clamp); never fully straight limbs.

**Do Not:**
- Single-segment limbs, circle heads, circle hands (the blob kit).
- `onUpdate` / `tl.call` for visual state; `Math.random()` anywhere seek-visible.
- Live SVG filters; runtime IK solving; transformOrigin on asymmetric groups.
- Symmetric faces; blink-less characters; foot skate; unbounded repeats.

## Verify loop

1. Render stills: neutral stand, one expression, one action pose — blackout-test each.
2. Render the walk loop; check f0 vs f24 identical, feet planted during stance, two bobs visible in a side-view trace.
3. Frame-inspect at speed: if the silhouette reads at thumbnail size and the head stays level, it passes.

## References

- **Studio prior art:** `~/workspace/motion-reels/god-proof/` (named-joint SVG rig, seek-safe walk keys, PROOF.md) and `~/workspace/motion-reels/walk/` (`human_rig.py` — FK rig, 24f walk numbers, far-side darkening, ponytail secondary motion).
- **Proportions:** head-unit system — 7.5–8 heads realistic adult, 4–5 stylized (multic.com character-proportions guide; awn.com Vilppu figure-drawing series).
- **Expressions:** Ekman 6 families + neutral (Scott McCloud's *Making Comics* six-families framework; Preston Blair expression studies — brows carry the acting, mouth carries the shape).
- **Two-bone IK:** law-of-cosines analytic solution, reachable-annulus clamp, pole vectors (blog.littlepolygon.com two-bone IK; kevsrobots.com IK reference).
- **Walk cycle:** contact / down (recoil) / passing / up (high point) keys, mirrored per leg; arms oppose legs; ground-speed-matched stance (Adobe walk-cycle guide; Richard Williams' *Animator's Survival Kit* key/blocking/breakdown method).
- **Silhouette:** blackout test, merge-point hunt, negative space as design material (Disney/Pixar staging practice; cursa.app character-animation starter kit — fix readability with spacing, not detail).
- **Rig architecture:** bone/slot/skin/constraint data model — Spine runtimes (MIT; editor proprietary, architecture only), DragonBones (MIT: slot-swap, bend direction, pose-tool IK).
- **Parametric bodies:** 6-slider macro model (gender/age/muscle/weight/height/proportions) — MakeHuman/MPFB docs (AGPL, concepts only); age ladder newborn 1:4 → adult 1:7.5 heads (anatomy refs, general knowledge).
- **Expressions:** FACS action units (Ekman & Friesen — published science; AU facts public, manual proprietary); Duchenne smile = AU6+AU12.
- **Visemes:** 9-shape set + Preston Blair mapping — shape facts; Rhubarb binary license unclear ("Other"), never bundle.
- **Secondary motion:** Verlet spring-bone formulation — VRM4U docs (MIT); parameter names after Blender Wiggle 2 (GPL, concepts only).
- **Pose import:** OpenPose BODY_25 keypoint layout — naming facts only (custom license, no code).
- **Full builder spec:** `~/workspace/skill-harvest/workerA-character/RIG_SPEC.md` (Oct 31 2026 harvest).
