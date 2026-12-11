# motion-taste — Motion Taste for Video

Distilled from Emil Kowalski's animation philosophy (MIT, `emilkowalski/skills` — repo cloned at `~/workspace/ek-skills/`), adapted from web UI to motion reels. The UI specifics (CSS, React, hover, reduced-motion) are dropped; the TASTE transfers completely. Read this before choreographing any video, and use it as the review gate on verification frames.

## 1. The gate: name the purpose

Every motion in a video must answer "why does it move?" in ONE of these words:

- **Beat** — landing on music or rhythm
- **Emphasis** — making a word or moment hit harder
- **Spatial** — showing where something came from, keeping orientation
- **Explanation** — demonstrating how something works
- **Delight** — allowed ONLY at rare peaks (finale, punchline). Never the default.

Can't name it? Delete the motion. "It looks cool" on a frequently-seen element is a reason to stop, not to ship.

## 2. Easing — GSAP mapping

| Situation | Ease |
|---|---|
| Entering the frame | `expo.out` (strong ease-out) |
| Exiting the frame | `expo.in` — fast, deliberate |
| Moving across the frame | `expo.inOut` |
| Constant motion (drift, marquee) | `none` / linear |
| Alive / bouncy | `back.out(1.2)` — ONLY when momentum justifies it (a flick, a throw, a snap). Bounce on something that just faded in feels wrong. |

**Never `ease-in` on entrances.** It starts slow, delaying the exact moment the viewer is watching. `expo.out` at 0.25s *feels* faster than `ease-in` at 0.25s. Built-in `power1` easings are too weak for deliberate motion — reach for `expo`/`strong` curves.

## 3. Physicality

- **Never scale from 0.** Pop from `scale(0.92)` + `opacity: 0`. Nothing in the real world appears from nothing.
- **Origin at the visual anchor.** A card grows from its pin, a punch extends from the shoulder — not from center by default.
- **Anticipation before every hit** — a small counter-move (dip, wind-up) 80–120ms before the strike. **Follow-through after** — settle slightly past the target, then rest.
- **Asymmetric timing.** Slow wind-up, SNAP hit. The hit is always faster than the setup. Symmetric in/out on a strike feels dead.
- **Fast motion gets smear, not sharp streaks.** A stretched ghost encodes speed better than a crisp frame.
- **Transform + opacity only.** Everything moves via x/y/scale/rotation/opacity — never layout properties.

## 4. Choreography

- **Stagger groups 30–80ms.** Never everything at once — cascade entrances.
- **Exit the way it entered.** Symmetric paths keep orientation.
- **Continuous beats discrete.** One flowing motion beats three small ones. In-between frames should point at the outcome, not just interpolate blindly.
- **Cohesion.** Motion matches the video's personality — playful can bounce, reverent stays smooth. Mismatched energy is a finding.

## 5. The review gate

Check every video against these before calling it done:

1. **Justified motion** — every move has a named purpose?
2. **Responsive easing** — `expo.out` on entrances, never `ease-in`?
3. **Physical correctness** — origin right, no scale-from-0, anticipation present?
4. **Asymmetric timing** — hits snap, setups breathe?
5. **Cohesion** — motion matches the mood?
6. **When unsure, delete.** The strongest move is often less motion, not more.

## 6. Vocabulary — words that direct precisely

Use these terms when directing motion (each maps to an exact implementation):

- **Pop in** — appear with slight overshoot, bounces into place (`back.out`)
- **Slide in** — enter from off-screen (name the side)
- **Scale in** — grow from 0.92 + fade
- **Reveal** — uncovered gradually (clip-path wipe = hand-drawing effect)
- **Stagger** — cascade with 30–80ms delays
- **Crossfade / dissolve** — fade over each other in place
- **Snap** — instant, hard cut to the pose (no ease)
- **Settle** — expo.out landing into rest
- **Wind-up** — anticipation counter-move before a hit
- **Overshoot / bounce** — passes the target, springs back (momentum only)
- **Squash & stretch** — deform on impact for weight
- **Smear** — stretched ghost on fast motion
- **Float** — gentle continuous drift (idle life)
- **Pulse** — repeating scale/opacity draw of attention
- **Parallax** — layers moving at different speeds for depth
- **Rubber-band** — resistance then snap-back at a boundary
- **Ease-out** — fast start, slow end (entrances, responses)
- **Ease-in-out** — slow, fast, slow (on-screen travel)

## Source

- `~/workspace/ek-skills/skills/animate/SKILL.md` — the build sequence (gate → purpose → properties → easing → interruption)
- `~/workspace/ek-skills/skills/review-animations/SKILL.md` — the 10 non-negotiable standards
- `~/workspace/ek-skills/skills/animation-vocabulary/SKILL.md` — the full glossary
- `~/workspace/ek-skills/skills/apple-design/SKILL.md` — fluid interfaces: continuous motion, velocity inheritance, momentum
- Skipped as non-transferable: `animate-expo`, `write-swift`, `pick-ui-library`, `ask-sonner`, `break-ui`, `mobile-native` (platform-specific), `prototype`, `improve-animations`, `find-animation-opportunities`, `remove-animations`, `animation-performance` (codebase-audit tools; their *principles* — justify/delete, GPU-only — are already above)
