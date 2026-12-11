---
name: visual-design
description: "Use when the user asks for 'what should the visuals be', 'design the visuals for this reel', 'turn this script into visuals', or when a video looks decorative instead of content-driven. Read after script-studio's staging table, before any build code or animation: this is the design-thinking gate where every visual must earn its frame."
version: 1.0
license: MIT
---

# Visual Design — turning abstract ideas into images that serve the content

Read this skill AFTER script-studio's staging table and BEFORE any build code. Motion cannot rescue decoration: if the visual doesn't serve the script line, no animation will fix it. Design the stills first; animate approved stills.

## Related skills

- **script-studio** — the staging table (beat #, in–out, line, visual, SFX, notes) is your input; this skill designs the "visual" column.
- **motion-reel-design** — the core animation skill; reads your approved VISUAL_SCRIPT.md.
- **typography-design** — text hierarchy, type tokens, and text safe zones (top 270px / bottom 670px); visuals never fight the type.
- **excalidraw-studio** — hand-drawn look as a visual *element*; this skill decides *what* gets drawn.
- **color-grading** — verify contrast and color roles against graded backgrounds, never flat swatches.

## When to use

- Writing or approving a VISUAL_SCRIPT.md (timestamp → visual → content it serves → why).
- Any scene where a visual feels decorative: run the earn-its-frame test and redesign or delete.
- Choosing a palette, assigning color meaning, laying out a 9:16 frame.
- Before any code, keyframes, or asset generation. Design lock is a gate, not a preference.

## The earn-its-frame test (the whole skill in one rule)

Every element on screen must do at least ONE of these jobs:

1. **Carry meaning** — it IS the metaphor, the thesis object, the comparison.
2. **Show state or change** — it grows, fills, cracks, moves; it proves the script line.
3. **Direct attention** — it leads the eye to the hero or the next beat.
4. **Group content** — it separates or binds elements the brain must read as one.
5. **Reinforce identity** — brand/system mark, kept small and consistent.

If an element does none of these, **delete it**. This is the test the user's "every visual must earn its frame" verdict enforces. Run it on every beat, on every still, before any animation.

## The metaphor ladder (CORE TECHNIQUE — abstract → concrete → everyday object)

Never draw an abstract idea directly. Walk it down the ladder in four steps:

1. **Deconstruct.** Write the abstract idea as one plain sentence. List its *felt qualities*: what it does, how it behaves, what it feels like physically.
2. **Bridge.** Pick a concrete domain that shares the *structure* of the idea (not just the mood). Pressure → plumbing. Growth → living things. Waste → holes, leaks, drains.
3. **Pick the everyday object.** It must be: (a) familiar to anyone — drawable from muscle memory, (b) simple enough to build in SVG in under 30 minutes, (c) capable of *changing state* (filling, breaking, growing, draining). Embodied cognition: concrete visuals cut cognitive load because the viewer's hands already know the object.
4. **Test.** Show the still to a stranger for 2 seconds. If they can't name the idea, climb back up one rung and re-pick.

Stock rungs that work (steal these before inventing new ones): time = river/road/spiral; memory = box/labyrinth; fear = locked door/dark shadow/tangled web; hope = sunrise/seedling; joy = sunlight through clouds; knowledge = key unlocking a door; anger = fire; ideas = seeds; life = a journey.

### Worked mini-examples

**1. "Your attention is your most valuable asset."** Abstract: attention is a finite resource that leaks away. Concrete domain: money in a container. Everyday object: **a wallet with a hole**. Visual: a wallet in the power band; every phone ping shakes a glowing coin out of the tear. Why it works: the viewer has felt a wallet get lighter. The coins give a countable state (3 → 2 → 1 → empty), which becomes the escalation.

**2. "Small habits compound."** Abstract: tiny repeated actions accumulate into large outcomes. Concrete domain: accumulation under gravity. Everyday object: **a snowball rolling downhill**. Visual: one snowflake → snowball → boulder, same slope, same object, three beats. Why it works: the thesis object carries the whole argument; the viewer *sees* accumulation instead of being told about it.

**3. "It's not about working harder."** Abstract: effort is not the bottleneck — leverage is. Negation first: **a big hammer with a red 45° slash through it** (held ≥0.5s so the eye registers the rejection), then the slash wipes into a small lever lifting a boulder. Why it works: the negation *shows the wrong idea and kills it* — never show the wrong thing unslashed, or the viewer learns it.

**4. "Debt compounds against you."** Abstract: interest makes the hole deeper every month. Concrete domain: digging. Everyday object: **a shovel and a hole**. Visual, three intensifications: knee-deep → waist-deep → only hands above ground. Same shovel, same dirt color, deepening hole. Why it works: escalation turns one metaphor into a rising arc the viewer can feel in their gut.

## The thesis object

One physical metaphor carried through the whole video. Rules:

- **Exactly 1 per video.** If you think you need two, the first one was wrong.
- Introduce it in the **hook frame** (frame 1). The viewer's brain bookmarks it; every return is free comprehension.
- Every return must show a **state change**: bigger, smaller, fuller, emptier, cracked, healed, lit, dark. A thesis object that appears unchanged is decoration.
- It must **resolve**: the last appearance answers the first. The snowball becomes the boulder; the wallet gets patched; the gauge drops back to green.

## Escalation

Same metaphor, intensified **3+ times** across beats. Each intensification must be *bigger, clearer, or more extreme* than the last — never a lateral move to a different metaphor.

- Map intensifications to the staging-table beats before drawing: beat 2 = seed, beat 4 = growth, beat 6 = extreme.
- Keep the object constant; change its **state and scale**. New objects reset comprehension to zero.
- The final intensification is the frame the video is remembered by. Design it first, then de-escalate backwards.

## Negation visuals ("it's not X")

- Show X, **then** cross it: a diagonal slash at ~45° (upper-left to lower-right), full-frame stroke, in the alert/red role.
- Hold the slashed frame **≥0.5s** so the eye registers the rejection before the replacement arrives.
- The replacement must **visually answer** the negated object (hammer → lever, same boulder it failed to move).
- Never animate the negated object doing its thing successfully — a slashed hammer that still smashes reads as "hammers work."

## Staging: one hero per beat

From Disney's staging principle: present each idea so it is **completely and unmistakably clear**. The audience can only see one thing at a time.

- **One hero per beat.** A second large element splits attention and halves both. Hero = the metaphor object or the punch word, never both at full size.
- **Max 3 hierarchy levels per frame:** hero → support (context) → texture (background). Anything else is clutter.
- **Background never competes:** background = one tone step from the base color, no detail, no texture behind the hero. Background and hero work as one pictorial unit.
- **Silhouette test:** squint at the still (or blur it 8px). The hero must read as a single clear dark/light blob. If two blobs compete, demote one.
- **Motion-contrast rule:** in a still scene, the eye goes to the moving thing; in a busy scene, to the still thing. Use this deliberately — freeze everything except the hero when you need focus; freeze the hero when everything else moves.

## Composition for 9:16 motion

Frame = 1080×1920. Think in thirds: vertical lines at x=360/720, horizontal at y=640/1280. Power points at their intersections.

- **Hero on a power point**, biased to the upper-center (x=540±180, y=640–960 is the strongest hero territory on a phone).
- **Rule of thirds placement:** never park the hero dead-center unless the beat is symmetrical on purpose (symmetry = formality, ceremony, finality).
- **Leading lines point at the hero:** arms, roads, arrows, light beams, gaze direction, even the angle of the caption — every line in the frame should either point at the hero or get out of the frame.
- **Rule of space:** leave empty space in the direction the hero faces or moves. A hero moving right needs ≥200px of clear space on the right.
- **Rule of odds:** 3 objects read better than 2 or 4. If you have 2, add negative space as the third "object."
- **Diagonals = energy, horizontals = calm, verticals = power.** Match the geometry to the beat's emotion.
- **Negative space ≥40% of the safe area.** Crowded frames read as cheap; the empty frame is doing half the work.

## Eye flow: entry, path, destination

The eye is a traveler. Design its whole journey, not just the destination.

- **Entry point:** the eye lands on the highest contrast in the frame (brightest in dark, sharpest in blur, saturated in muted, text among shapes). Place ONE deliberate entry point — if there are three, the eye picks at random.
- **Path:** build stepping stones from entry to hero: a sequence of 2–3 descending-contrast elements, repeated shapes, or a value ramp. Repetition of one shape/color is the cheapest path-builder.
- **Destination:** the hero. The path ends here; the hero has the frame's highest contrast and largest scale.
- **The circuit test:** trace the eye path with a finger on the still. It must **loop back to the hero**, never run off a frame edge. A leading line that points out of the frame is a viewer leak — bend it, crop it, or delete it.
- **Reading gravity:** Western viewers scan top→bottom, left→right. Top of frame = setup, bottom = payoff; an element on the right reads as the *destination*.
- **Motion direction:** left→right motion feels natural and smooth; right→left introduces tension. Use right→left deliberately (conflict beats) or not at all.
- Across cuts: the **exit of one beat's eye path should land near the entry of the next beat**. Don't make the eye teleport from bottom-right to top-left every cut.

## Camera & depth: parallax speeds, enter/exit semantics (iart-ai/shot-composition, MIT)

- **Parallax speed table** (distance ratios for push moves): background layer 0.1–0.3x, midground 0.5–0.7x, foreground 1.0–1.5x. Three motion layers = three depth roles; the ratio difference is what sells depth, not the absolute travel.
- **One camera move per beat** (push / pan / follow / parallax — never stacked). A push is `tl.to(cam, {scale: 1.10, duration: 1.6, ease: "power2.inOut"})` with `svgOrigin` on the focal point.
- **Enter/exit direction carries meaning:** new content enters from right/below (reading direction); going BACK reverses it (exits left/up); drilling DEEPER into a topic = scale up / push in. Never assign directions at random.
- **16:9 → 9:16 restacks vertically, never blind-crops.** Recompose the hierarchy for the tall frame; a center crop is a design failure.

## Visual hierarchy: the order of power

When two elements compete, resolve it with the strongest tool first:

1. **Size** (strongest) — ~10:1 scale contrast between hero and smallest element on screen. This is what makes a beat feel designed instead of flat.
2. **Weight** — thickness, fill vs. line, bold vs. light.
3. **Color** — saturation and value contrast.
4. **Position** — power points beat edges; upper beats lower for first read.

Change ONE dimension at a time to promote an element. Changing all four at once is shouting.

## Color: roles before colors

Assign every color a job before picking any hex.

- **Roles:** bg (dominant, ~60%) / ink (primary forms, ~30%) / accent (the one thing that matters, ~10%) / semantic-state (meaning colors, used consistently).
- **Max 3–4 hues per video.** One accent per scene; never two saturated colors competing at the same level.
- **Semantic color = color as meaning, not decoration.** If red means "the problem" in beat 2, red means the problem in every beat. Build a meaning map: e.g. red = problem/danger, gold = insight/punch, blue = calm/state, green = resolution. The same hue carrying different meanings in different scenes is a lie told in color.
- **Quarantine saturation:** the accent is the most saturated thing on screen. If the background is saturated, the accent has nothing to beat — mute the background.
- **Contrast (WCAG):** text 4.5:1 minimum, large display 3:1 minimum, measured against the *actual graded background* in the frame — never a flat swatch. See color-grading.
- **Harmony system:** pick one per video — monochromatic (one hue, value steps; premium, serious), complementary (opposites; energy, tension), analogous (neighbors; calm, cohesive). Don't mix systems mid-video.
- Test every palette at render size in a still frame. A palette that looks good as swatches and bad as frames is a bad palette.

## 9:16 layout grid

The frame has landlords (platform UI). Design around them.

- **Visual safe zone:** keep hero visuals inside x 54–1026, y 120–1600. No-go: top ~120px (status bar, tabs), bottom ~320px (captions, CTA, progress), right rail ~140px wide (like/comment/share column).
- **Text** follows typography-design's stricter zones: top 270px / bottom 670px. Visuals may use the wider visual zone; text never does.
- **Edge margin:** no element closer than 54px to any frame edge (title-safe 5%).
- **Cross-platform center:** when one export serves TikTok + Reels + Shorts, keep everything essential inside the central ~900×1400px rectangle.
- **Zones:** top band = eyebrows and small labels only; center band (y 640–1280) = hero territory; bottom-of-safe band = payoff, CTA, resolve. Never stack hero + caption + CTA in the same band.
- **Check against real platform UI** in a still frame (overlay a screenshot), not in your head.

## Storyboarding craft: thumbnails before anything

- Draw **thumbnails first**: rough 9:16 boxes, stick figures and blobs welcome, ≤5 minutes per frame. Fancy drawing at this stage distracts from story flaws.
- **One panel per beat** from the staging table. Each panel annotates: hero, entry point, eye path (draw the arrow), exit guard.
- Draw **what the camera sees**, not what the VO says. If a panel only makes sense with the narration, the visual is weak.
- **The 2-second test:** show each thumbnail to someone cold. If they can't name the idea in 2 seconds, redraw — don't explain it.
- **Merge duplicate panels.** If two thumbnails communicate the same action and emotion, delete one or give the second a new consequence. Repetition is only allowed when the held moment is intentional.
- Thumbnails approved → full stills → animation. **No keyframes before still approval.** This is the stills-first workflow, and it is a gate.

## VISUAL_SCRIPT.md — the design contract

Written after script-studio's staging table, approved before any build code. One row per beat:

| in–out | script line | visual | content it serves | why |
|---|---|---|---|---|
| 0.0–1.2s | "Your attention is your most valuable asset." | Wallet with a tear, 3 glowing coins inside, phone pinging beside it | Attention = a finite resource that leaks | Wallet is hand-familiar; coins make the leak countable for escalation |

Every row must pass: (1) the visual is a metaphor-ladder product, not the first idea off the top of your head; (2) the "why" names the job from the earn-its-frame list; (3) the still could pass the 2-second test.

## Mechanical anti-PPT checks (build-script lint — bangtutorial/bang-motion, MIT)

The anti-slideshow test is mechanically checkable, not vibes. Run this lint over the build script before any render:
- **≥3 scenes toggled by opacity/autoAlpha alone → slide deck.** Scenes must change because the world or camera moves (whip, push-through, cut to an instrument), not because layers fade. Every scene boundary needs a camera-move tween or a world-move — assert it in code.
- **Max TWO text tiers per scene.** Eyebrow + title + body = PowerPoint.
- **Ken Burns (1.00→1.05 scale) as the SOLE motion on a photo → PPT.** Camera drift must accompany staged element entrances, never substitute for them.
- **Transitions limited to fade + scale across all cuts → template PPT.** Vary the transition family per the intent-keyed catalogue (video-editing).
- **"One image + one sentence per scene" is still a slideshow** even with camera moves — each scene needs 3–5 elements entering in stages.
All of these are static code checks (count scene groups, text nodes, tween types) — zero render cost.

## Pipeline rules (HyperFrames + GSAP, 1080×1920)

- **Design for seek-capture:** every visual must be a static SVG/CSS state at each timestamp — no visual that only exists mid-tween.
- **No live SVG filters** in the design (feTurbulence, roughen, glows). Bake texture into path data or add grain at the ffmpeg mux step. If the design needs a look that requires a live filter, redesign the look.
- **Buildability check:** if a visual can't be built from SVG primitives in under ~30 minutes, simplify the visual, not the pipeline. Complexity belongs in the idea, not the asset count.
- **The design must survive a still frame.** Every beat's hero frame gets exported and inspected (hook, mid, CTA minimum). "It renders" is not a pass.

## Hook frame = visual thumbnail

- **The first frame works as the video's poster.** It carries the thesis object, the accent color, and the hook — designed as a still image first.
- The thesis object debuts here. The viewer meets the metaphor before hearing the argument.
- Never fade up from black; the first frame is already there, full energy. (See script-studio retention contract.)

## Do / Do Not

**Do:**
- Walk every abstract line down the metaphor ladder; show stills to a stranger for 2 seconds.
- Give each video exactly one thesis object, introduced in frame 1, resolved in the last beat.
- Escalate the same metaphor 3+ times; design the peak frame first, de-escalate backwards.
- Slash negations at 45° and hold ≥0.5s before the replacement.
- Trace the eye path with a finger on every still — entry, path, destination, loop back.
- Assign color roles (and a meaning map) before picking hexes; quarantine saturation to the accent.
- Keep hero visuals in the visual safe zone, text in typography-design's text zones.
- Approve thumbnails, then stills, then animate. No keyframes before design lock.

**Do Not:**
- Draw the abstract idea directly (a glowing brain for "intelligence" is not a metaphor).
- Two heroes, two accents, or two thesis objects in one video.
- Show the wrong idea unslashed in a negation beat.
- Let any line point the eye off a frame edge.
- Add a second hue because the frame "feels empty" — emptiness is negative space doing its job.
- Place essential text outside the text safe zones to "make it fit" — cut words instead.
- Start build code before VISUAL_SCRIPT.md is approved.

## Verify loop

Before any animation work starts:

1. Render stills of the **hook frame**, a **mid beat**, and the **CTA**.
2. **Earn-its-frame audit:** point at every element in each still and name its job. No job → delete, re-render.
3. **2-second test** on each still with someone cold (or a fresh-eyes pass after a break).
4. **Silhouette test:** blur 8px — one clear hero blob per frame.
5. **Circuit test:** finger-trace the eye path — loops back to hero, never exits the frame.
6. **Color audit:** every color maps to its role; semantic colors carry the same meaning in every beat; contrast ratios measured on the graded background.
7. **Safe-zone check:** essential visuals inside the visual safe zone, text inside typography-design's zones, against a real platform-UI overlay.
8. Fix design now. Animation starts only after design approval.

## References

- **imMamdouhaboammar/motion-graphics-skills** (`design-taste.md`) — fewest objects, color roles, decoration-justification rule, frame-0/mid/final still checks.
- **Johnston & Thomas, *Disney Animation: The Illusion of Life* (1981); SIGGRAPH education staging notes** — staging: one idea per shot, "completely and unmistakably clear"; silhouette readability; background must not compete; eye drawn to motion in still scenes, stillness in busy ones.
- **Fiveable screenwriting notes (symbolism & metaphor)** — visual metaphor = abstract ideas through concrete elements; recurring visual motifs reinforce theme; extended metaphor = one metaphor developed through the whole script.
- **Embodied cognition / conceptual metaphor research (Lakoff & Johnson lineage)** — concrete visuals ground abstract concepts, cut cognitive load, enable mental simulation.
- **thedrawingpath.com (Focal Points & Eye Flow)** — entry at highest contrast, path via leading lines/value steps, destination focal point, circuit back; thumbnails decide focal hierarchy before detail.
- **smartphonephotographytraining.com (Visual Flow)** — entry/ path/ rest-stop model; left-to-right reading gravity; subjects on the right read as destinations.
- **creatora.be (2026 safe-zone guide); velosofy.com; flashsoftapps.com** — 9:16 platform UI no-go zones, shared cross-platform safe center ~900×1400.
- **drawntoanimation.com; cursa.app (Storyboard to Screen)** — thumbnail storyboards, beat lists of 5–12, one panel per key moment, animatic/blocking before polish.
- **social.colostate.edu (Color Schemes in Video)** — semantic color, harmony systems, color as transition and meaning.
