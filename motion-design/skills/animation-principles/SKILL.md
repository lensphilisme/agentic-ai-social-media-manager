---
name: animation-principles
description: "Use when the user asks about 'animation principles', 'easing choice', 'which ease', 'bounce rules', 'timing per genre', 'entrances/holds/exits', or says motion feels 'off', 'flat', 'too bouncy', or 'cheap'. Translates Disney's 12 principles into seek-safe GSAP code for the HyperFrames pipeline. Read before animating any video."
version: 1.0
license: MIT
---

# Animation Principles — motion grammar for the seek-based pipeline

Disney's 12 principles (Frank Thomas & Ollie Johnston, *The Illusion of Life*, 1981) and Richard Williams' *Animator's Survival Kit* timing craft, translated into our reality: **HyperFrames + GSAP, seek-based rendering, no live SVG filters, 1080×1920 MP4, −16 LUFS audio.** Every technique in this file obeys the seek law. Read this skill before designing any beat's motion.

## Related skills

- **motion-reel-design** — the core kinetic-typography skill; this skill supplies the motion grammar it builds on.
- **character-3d** — where squash & stretch, anticipation, arcs and appeal hit hardest (characters deform; type doesn't).
- **excalidraw-studio** — draw-on animation is the arcs + slow-in/out principle made visible; hand-drawn assets must be built to the solid-drawing bar.
- **studio-audio** — timing locks to VO word-timings (whisper) and beat maps (librosa); audio is the sync spine for entrances, holds, and hits.

## When to use

- Before animating any video: lock the genre's easing vocabulary, bounce budget, and timing scale (see the motion-language spec below).
- When motion feels wrong — flat, bouncy, cheap, weightless — diagnose against the 12 principles before touching code.
- When choosing an ease, deciding an entrance/hold/exit rhythm, or arguing about whether a beat needs anticipation, squash, or stillness.

## The seek law (non-negotiable)

HyperFrames captures frames by SEEKING the timeline. Anything that isn't a real tween or set does not exist in the render:

- **All visual state = `tl.to` / `tl.fromTo` / `tl.set`, or precomputed at build time.** Never `onUpdate`, never `tl.call` for visual state (it never fires on seek), never `Math.random()` for anything visible — deterministic functions of time/index only.
- **Bake the initial hidden state into the element at creation** (inline `opacity:0`, or `stroke-dasharray/dashoffset` attributes). GSAP `fromTo(..., {immediateRender:false})` does NOT hide an element before its tween starts under seek capture.
- **No live SVG filters.** Bake wobble/texture into path data at build time; add grain at the ffmpeg mux step (`noise=alls=8:allf=t`).
- **`<g>` + existing `translate` trap:** GSAP parses `transform="translate(x y)"` into its own x/y, so `tl.to(el,{x:600})` sets x=600 ABSOLUTE, not +600. Compute FINAL scene coordinates as tween targets; use `"x":"+=120"` string syntax for relative moves.
- **`transformOrigin:"center"` + baked `scale(0.01)` MISPLACES asymmetric SVG groups** (measured −22 to −93px shifts = exactly −bboxCenter). Position with `tl.set` x/y/scale using **`svgOrigin`** at the anchor point.
- **Timeline duration = latest tween end.** Bound every repeat/yoyo so the longest tween ends exactly at the intended duration; verify with ffprobe after any timeline edit.
- Consequence for this skill: every "how" below is a tween you can write. If a principle can't be expressed as a tween, it becomes a build-time decision (asset construction, composition, or a cut).

## Seeded randomness (the `Math.random()` replacement)

The seek law bans randomness for visible state — but organic scatter (particles, confetti, convergence bursts) needs it. The replacement: **seeded PRNG + precomputed arrays at build time** (adapted from charlie947/motion-graphics-skills, MIT):

```python
def mulberry32(seed):
    s = seed & 0xFFFFFFFF
    def rnd():
        nonlocal s
        s = (s + 0x6D2B79F5) & 0xFFFFFFFF
        t = s
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= t + ((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd
rnd = mulberry32(1234)  # fixed seed per video — identical every render, every seek
parts = [[x0, y0, x0 + (rnd()-0.5)*400, y0 - rnd()*300, rnd()*0.5] for _ in range(60)]
```
Then one `fromTo` per particle with `delay: d` inside the timeline. Seeking is deterministic because every tween value is baked. This is the sanctioned way to do recipe #31 (particle-convergence whoosh) and any scatter/converge effect.

## The 12 principles — what, GSAP how, and when NOT to

### 1. Squash & Stretch
- **One line:** Shapes deform to show weight and speed — the most important principle; volume stays constant (stretch gets thinner, squash gets wider).
- **GSAP:** opposing scale tweens anchored at the contact point with `svgOrigin`. `tl.to(ball,{scaleY:0.72,scaleX:1.18,svgOrigin:"540 1340",duration:0.12,ease:"power2.in"}).to(ball,{scaleY:1,scaleX:1,duration:0.35,ease:"expo.out"})` — impact squash on the way in, recovery on settle. In code loops, drive it as a deterministic function of beat index: `s = 1 - 0.08*Math.sin(i*Math.PI)` style math is fine because it's precomputed, not random.
- **When NOT to:** never on typography in minimalist-sermon (squashing type reads as cheap in this genre — verified across the sermon reference bank); never with overshoot eases (`elastic`/`back`) in sermon or luxury. Squash belongs on icon/shape/character motifs only.

### 2. Anticipation
- **One line:** A small opposite move before the big one prepares the eye — crouch before the jump, wind-up before the throw.
- **GSAP:** a short counter-tween immediately before the main action. `tl.to(el,{y:"+=18",duration:0.12,ease:"power2.in"},t).to(el,{y:"-=260",duration:0.45,ease:"power3.out"},t+0.12)` — 0.1–0.15s dip, then the rise. For type entrances: `tl.to(word,{y:"+=8",opacity:0.4,duration:0.08},t)` before the reveal.
- **When NOT to:** sermon and affirmation genres forbid visible wind-up — anticipation must shrink to an invisible 0.05–0.1s, ≤10px micro-dip, or be dropped entirely in favor of a hard cut. Big anticipation kills the stillness these genres sell.

### 3. Staging
- **One line:** Present one idea so that it is unmistakably clear — motion directs the eye to what matters.
- **GSAP:** not a tween, a budget rule — one hero moves, everything else holds or dims. `tl.to(".bg-layer",{opacity:0.25,duration:0.4,ease:"power2.out"},t)` while the hero's full entrance runs; spotlight by dimming, never by adding more motion. In scene code: each beat spends its motion budget on exactly one element.
- **When NOT to:** never split attention between two moving heroes in one beat (halves both); never animate background and foreground simultaneously in sermon/luxury. Staging is a subtraction discipline.

### 4. Straight Ahead vs Pose-to-Pose
- **One line:** Straight ahead draws frame-by-frame from start to end (fluid, spontaneous); pose-to-pose plans the key poses first, then in-betweens (controlled, readable).
- **GSAP:** our pipeline uses both. Pose-to-pose = authoring against VO word timings and beat maps: place `tl.set()`/tween keys at known timestamps first. Straight-ahead analog = build-time code loops that generate keyframe sequences from deterministic functions (e.g., a walk cycle precomputed as attr-transform keyframes) — never live `onUpdate`, always materialized as `tl.set()` steps or real tweens so seeking works.
- **When NOT to:** don't hand-place dozens of keys for repetitive cycles (loop them in code); don't generate smooth continuous motion from random or `onUpdate` logic (it won't survive seek).

### 5. Follow-Through & Overlapping Action
- **One line:** Nothing stops all at once — parts keep moving after the body stops, and the next action starts before the last one ends.
- **GSAP:** `stagger` with settle offsets: `tl.to(parts,{y:0,duration:0.5,ease:"expo.out",stagger:{each:0.06}})` — trailing parts land later, like hair catching up to a head. Overlap: start the next beat's entrance in the tail of the current hold (`tl.to(next,...,"-=0.25")`).
- **When NOT to:** sermon — follow-through only on motif parts, subtle, and never as a bounce (settle with `expo.out`, not `elastic`/`back`); affirmation — no overlap at all, hard cuts between chunks. Overlap in a stillness genre reads as mess.

### 6. Slow In & Slow Out (easing)
- **One line:** Everything accelerates and decelerates — constant speed looks robotic. This is the easing vocabulary; see "Easing as meaning" below.
- **GSAP:** the ease argument IS this principle. Entrances land: `ease:"expo.out"` (or `power3.out`). Exits commit: `ease:"power3.in"`. Moves within the frame: `ease:"power2.inOut"`. Never leave a tween on GSAP's default (`power1.out` is fine, but choose deliberately).
- **When NOT to:** never `linear` except spinners/progress/tickers. Never the wrong direction (see the meaning table — ease-in on an entrance feels like hesitation, not confidence).

### 7. Arcs
- **One line:** Natural movement follows curved paths, not straight lines — arcs give flow.
- **GSAP:** `MotionPathPlugin` (tween-based, seek-safe): `tl.to(el,{motionPath:{path:[{x:0,y:0},{x:120,y:-160},{x:260,y:-40}],curviness:1.5},duration:0.8,ease:"power1.inOut"})`. For draw-on (excalidraw-studio), arcs are baked into path data at build time with `stroke-dashoffset` tweened for the draw.
- **When NOT to:** sermon — arcs only for motif micro-movements, never for type (type travels on straight rails in this genre); luxury — arcs are shallow and slow or absent. Straight-line type motion is a genre choice, not a failure.

### 8. Secondary Action
- **One line:** A smaller action supports the main one — arms swinging while walking — adding richness without stealing focus.
- **GSAP:** offset a low-amplitude tween after the main action: main motif draws at `t`, `tl.to(caption,{opacity:1,duration:0.3},t+0.15)` and a faint `tl.to(glow,{opacity:0.5,duration:0.6},t+0.1)`. Amplitude ≤30% of the main action's, and it must support the beat's single idea.
- **When NOT to:** the #1 cause of "busy" frames. If the secondary action is visible enough to name, it's too big. In sermon/affirmation: one secondary action per scene maximum, and the restraint pass (below) should try to kill it first.

### 9. Timing
- **One line:** Frame count sets weight and mood — heavy is slow, light is fast. Timing is meaning.
- **GSAP:** the duration and the hold. A 0.8s `expo.out` entrance reads weighty and deliberate; a 0.25s one reads snappy. The Timing cheat sheet below is this principle as numbers — pick durations per genre, never per whim.
- **When NOT to:** don't compress timing to "fit" — if the text won't fit the time, cut words (typography-design reads sheet), never speed the reveal. Rushed timing in sermon/luxury destroys the genre.

### 10. Exaggeration
- **One line:** Push beyond realism for clarity — a cartoon double-take reads better than an accurate one.
- **GSAP:** exaggerate amplitude, scale contrast, or distance — not physics. Kinetic-hype: `scale:1.35` punch words, `y:-=220` rises. Sermon: exaggerate STILLNESS (longer holds) and scale contrast (~10:1 hero vs body), never motion amplitude. Same principle, opposite dial.
- **When NOT to:** sermon, affirmation, luxury — exaggeration of physics (big moves, overshoot, squash) is forbidden. Exaggeration must match the genre's dial: in calm genres you exaggerate restraint itself.

### 11. Solid Drawing
- **One line:** Characters/objects need form, weight, and volume in 3D space — the draftsmanship bar.
- **GSAP:** in our pipeline this is an ASSET-CONSTRUCTION principle, not a tween. Every SVG asset must ship with: baked initial hidden state, a declared `svgOrigin` anchor per moving part, clean path data (no self-intersections that strobe at render), consistent stroke weights, and precomputed wobble baked into geometry (never live filters). A malformed asset will fail frame inspection no matter how good the easing is.
- **When NOT to:** never ship a build-time asset straight from a generator without the frame-inspection gate — inspect rendered frames against the visual script, not the spec.

### 12. Appeal
- **One line:** Charm that pleases the eye — personality, charisma, easy-to-read design. Villains can have appeal; boring can't.
- **GSAP:** not a tween — a consistency discipline. One easing family (~90% of moves), one transition family, one motif language per video. Appeal comes from the motion-language spec holding across every beat, plus confident composition (hook frame works as a thumbnail).
- **When NOT to:** appeal never means decoration. A beautiful secondary action that doesn't serve the beat's idea violates principle #3 (staging) and dies in the restraint pass.

## Easing as meaning

Every curve tells a physical story. Pick the story deliberately — the audience feels the mismatch even when they can't name it. (Grounding: Figma motion fundamentals, designer-daily physics-of-UI.)

| Ease (GSAP / CSS) | Physical story | Communicates | Use for |
|---|---|---|---|
| `linear` / `none` | Uniform speed, no acceleration | Mechanical, robotic, honest-in-a-machine-way | Spinners, progress bars, ticker loops ONLY |
| `power2.in`–`power3.in` / ease-in | Starts slow, accelerates away | Commitment, gravity, decisiveness — "it's gone" | Exits, dismissals, falling objects |
| `power3.out`–`expo.out` / ease-out | Fast start, gentle settle | Confidence, arrival, landing — "it's here" | **Entrances (the default, ~90% of moves)** |
| `power2.inOut` / ease-in-out | Cushioned both ends | Deliberate travel, visible journey | Moves WITHIN the frame (both ends visible) |
| `back.out(1.4)` / ease-out-back | Overshoots ~10%, settles back | Playful confidence, delight, pop | Small elements in kinetic-hype/explainer ONLY |
| `elastic.out(1,0.5)` | Multiple wobbles | Cartoon energy, bounciness | Tiny UI-ish elements in kinetic-hype ONLY |
| `bounce.out` | Literal bounce | Physical comedy, toy-like | Almost never — kinetic-hype accents only |

Two-ease maximum per video: one "in" (exits) and one "out" (entrances/landings). A third curve must justify its existence. Steeper = faster; flatter = slower — that's the whole grammar of a curve.

## Bounce & overshoot: genre rules

Bounce is a genre dial, not a quality dial. Getting this wrong is the fastest way to break a video's register.

- **minimalist-sermon: ZERO overshoot, ZERO bounce.** Measured: 151s of sermon-reference footage contains not a single overshoot. No `back.*`, no `elastic.*`, no `bounce.*` — anywhere. Landings are `expo.out` / `power3.out` only. Anticipation and squash exist only as invisible micro-moves on motifs. A bounce in this genre reads as cheap instantly. Audit builds by grepping for `back.`/`elastic.`/`bounce.` — any hit is a spec violation.
- **affirmation: hard cuts, no overshoot.** The genre runs on stillness + cuts (the innertune bank: beds never drop, zero SFX, hard end on the CTA). Entrances are cuts or ≤0.15s fades; overshoot would fight the calm. Exits use the blur-swipe (`x:-160, blur(14px)`, 0.22s `power3.in`).
- **luxury: zero overshoot, slow eases only.** `power2.inOut` / `sine.inOut`, long durations, travel ≤24px, scale 0.96→1.0. Restraint communicates value — the quietest motion is the most premium.
- **explainer: small overshoot allowed.** `back.out(1.2)` on icon pops and UI reveals only, ≤5% overshoot, never on body text or scene transitions. Communicates friendliness without comedy.
- **kinetic-hype: bounce is the point.** `back.out`/`elastic.out` on punch words and small accents, ≤10% overshoot, fast durations. Never on large surfaces — on a big element a wobble reads sloppy instead of fun. Never on scene transitions (hard cuts carry the energy).

## Entrances, holds, exits: rhythm

Every beat has three phases. Getting the rhythm right matters more than any single tween.

- **Entrance:** the arrival. Default `expo.out` (or genre ease), sized to genre duration. One reveal style per beat, two at most per video. Total reveal ≤800ms (a beat that takes longer to reveal than to read is broken).
- **Hold:** the payoff. The frame sits STILL and the viewer reads/feels. Minimums: labels ≥0.8s, sentences ≈0.3s/word after full reveal (typography-design reads sheet). **Hold discipline: ≥0.3s of stillness after every beat, no exceptions** — motion that never rests reads as noise.
- **Exit:** the departure. Faster than the entrance (nobody wants to watch something leave). Default `power3.in` (commits) or a hard cut in high-energy genres. Never ease-out on an exit — deceleration on departure reads as hesitation.
- **Rhythm rule:** entrance → HOLD → exit, in that order, one beat at a time. Overlap (next entrance in the current hold's tail) only in kinetic-hype and explainer; sermon/affirmation/luxury keep beats separated by stillness. The VO word-timings (whisper) and the beat map (librosa) are the metronome — entrances land on words and downbeats, holds fill the space between.

## The 50%-stillness rule

**Half of every reel's runtime should be still frames — held poses, readable holds, deliberate pauses.** Stillness is not dead air; it is the canvas that makes motion legible. The reference studies confirm it: viral calm genres are built on hold-and-cut, and even kinetic genres land their punches because the frame rests between them.

- Author with the stillness first: lay out holds on the timeline, then place entrances and exits in the gaps. A timeline that is 50% tweens is over-animated by definition.
- The restraint pass (do this before any build): for each element ask *does this motion carry meaning?* If not, hold it still. List what stays static — that's a design decision, not laziness.
- Test: scrub the timeline at 2× speed. If the video never visually rests, cut motion until it does.

## Timing cheat sheet

Durations in seconds. Holds measured from full reveal to exit start. Calibrate per genre; consistency within a video matters more than hitting these numbers exactly.

| Genre | Entrance | Hold (min) | Exit | Signature ease | Overshoot budget |
|---|---|---|---|---|---|
| minimalist-sermon | 0.5–0.8 | 1.5 | 0.3–0.5 | `expo.out` in / `power3.in` out | 0 — none, ever |
| kinetic-hype | 0.25–0.4 | 0.5 | 0.2–0.3 (hard cut ok) | `back.out` / `expo.out` | ≤10%, small elements only |
| explainer | 0.4–0.6 | 0.8–1.2 | 0.3 | `power2.out` / `back.out(1.2)` on icons | ≤5%, icons/UI only |
| affirmation | cut / 0.15 | 1.2–1.8 (per VO chunk) | 0.22 (blur-swipe) | hard cut / `power3.in` | 0 — hard cuts only |
| luxury | 0.8–1.2 | 2.0 | 0.6–0.8 (fade) | `power2.inOut` / `sine.inOut` | 0 — slow settle only |

Genre constants: one easing family (~90% of moves), one transition family, one stagger rhythm, one motion-intensity budget (distance/scale/overshoot). Write the motion-language spec into the per-video token file before animating — consistency reads as confidence, variety reads as noise.

## Staging for readability

- **One idea per frame, one hero per beat.** The motion budget is spent on the hero; everything else holds or dims. If you can't name the hero of a beat, the beat is unstaged.
- **Sequence the eye:** dim non-essentials BEFORE the hero moves (`opacity:0.25`, 0.4s `power2.out`), not during. The eye follows contrast.
- **Safe zones hold:** no motion targets inside the top 270px or bottom 670px (9:16 UI chrome) — staging includes where the platform UI lives.
- **Read-before-move:** captions/labels must satisfy the reads sheet (≥0.8s labels, ≈0.3s/word sentences) during the HOLD, not during the entrance. Motion time doesn't count as reading time.

## Do / Do Not

**Do:**
- Write the motion-language spec (ease family, timing scale, transition family, overshoot budget) before any keyframes.
- Default every entrance to `expo.out`; choose a different ease only with a reason.
- Hold ≥0.3s after every beat; aim for ~50% stillness across the reel.
- Sync entrances to VO word-timings and beat-map downbeats (studio-audio owns the sync spine).
- Bake initial hidden states and `svgOrigin` anchors at asset build time.
- Grep builds for `back.`/`elastic.`/`bounce.` in zero-overshoot genres — any hit fails review.
- **The 1/3 rules** (iart-ai/animation-principles, MIT): (a) *Distance* — no element travels more than ~1/3 of the screen without an intermediate keyframe or a scale/opacity change ("long unbroken slides read as 'the template moved,' not 'something happened'"); (b) *Simultaneity* — with 3+ elements, no more than ~1/3 in active motion at once; the rest hold or drift as ambient ("everything moving together = noise with no focal point").

**Do Not:**
- Any bounce/overshoot/elastic in minimalist-sermon, affirmation, or luxury — ever.
- `onUpdate`, `tl.call` for visual state, or `Math.random()` for anything visible — seek capture will silently drop them.
- Live SVG filters — bake texture at build time, grain at mux.
- Linear easing outside spinners/progress/tickers.
- Ease-in on an entrance or ease-out on an exit (the curve must match the physical story).
- Two moving heroes in one beat; motion on background + foreground simultaneously in calm genres.
- Reveal longer than ~800ms total; holds shorter than the reads sheet allows.
- `transformOrigin:"center"` + baked `scale(0.01)` on asymmetric SVG groups — use `svgOrigin` at the anchor.

## Verify loop

1. Scrub at 2×: does the video rest? (~50% stillness, ≥0.3s holds.)
2. Render the hook frame, a mid beat, and the CTA as stills — check staging, contrast, and the motion-language consistency.
3. Step through entrances: one hero moves, everything else holds or dims.
4. Check every exit is faster than its entrance and uses an in-curve or a hard cut.
5. Zero-overshoot genres: grep the build script for `back.`/`elastic.`/`bounce.` — zero hits required.
6. ffprobe the output duration — every repeat bounded, no runaway tween stretched the timeline.

## References

- **Frank Thomas & Ollie Johnston, *The Illusion of Life: Disney Animation* (1981)** — the 12 principles, from Disney studio practice 1930s onward.
- **Richard Williams, *The Animator's Survival Kit* (2001)** — timing charts, spacing, ease in/out, "timing is meaning."
- **Figma motion fundamentals: Easing** (help.figma.com) — easing as meaning; enter = ease-out, exit = ease-in, move = ease-in-out; back curves for playful overshoot.
- **designer-daily.com, "The Physics of UI"** — mass/momentum/elasticity; overshoot budgets (5–10%), when elasticity is forbidden (formal/serious contexts).
- **harness-start/plugins, video-motion-direction SKILL.md** — motion-language spec discipline: one ease family, base timing unit, overshoot budget, hold discipline ≥0.3s, restraint pass.
- **akanoodles.com Motion Techniques** — named vocabulary for the 12 principles + spring damping regimes (critically damped default; underdamped only where bounce is budgeted).
- **omebly.com, "12 Principles of Animation Explained"** — principle summaries incl. motion-graphics applications (logo reveals, kinetic typography, UI).
