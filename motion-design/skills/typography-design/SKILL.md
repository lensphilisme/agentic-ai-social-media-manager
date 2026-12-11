---
name: typography-design
description: "Use when the user asks for 'pick fonts for the video', 'typography for this reel', 'type system', or says 'text doesn't read well' or asks about 'font pairing'. Read-first companion to motion-reel-design: lock the type system before animating a single keyframe."
version: 1.0
license: MIT
---

# Typography Design — video type systems

Read this skill BEFORE motion-reel-design on any project with on-screen text. Motion cannot rescue bad type: lock the type system first, animate second.

## Related skills

- **motion-reel-design** — the core kinetic-typography animation skill; reads your token file from this skill.
- **script-studio** — staging table defines how much text each beat gets and for how long.
- **caption-design** — captions, not display type; different rules, different typefaces allowed.
- **color-grading** — verify contrast against graded backgrounds, not flat swatches.

## When to use

- Any video with on-screen text: choosing fonts, pairing typefaces, setting hierarchy, building a type token file.
- When text doesn't read well at render size or in a still frame.
- Before animation begins: type lock is a gate, not a preference.

## Roles before fonts

Assign every text element a role FIRST, then pick faces to fill the roles. Never pick a font and look for a use.

- **Display** — punch words, hook text, the one hero per beat. Read at a glance, big and loud.
- **Heading** — section labels, beat titles, wayfinding.
- **Body** — sentences, short paragraphs, captions-adjacent.
- **UI** — buttons, pills, HUD chrome, timecodes, corner metadata.
- **Mono** — data, numbers, code framing, stats.

**Max 2 typefaces per video.** One workhorse face can cover Display+Heading+Body; the second, if used, is for UI/Mono contrast. Two typefaces is a hard ceiling, not a target.

## Display measurements

- Line-height: **0.9–1.25** on display type. Below 0.9 collides descenders; above 1.25 floats apart and kills punch.
- Tracking: **−2% to −5%** on display. Tight tracking makes display read as one solid silhouette.
- **3–7 words per display beat.** More words than this is not display type — demote it to Heading or Body.

## Reading science (bouma / silhouette)

Readers recognize whole **word shapes**, not letters. Consequences:

- Mixed case reads faster than all-caps for anything longer than a punch word — capitals erase ascenders/descenders and flatten the silhouette.
- Keep display strings short so the silhouette reads **instantly at a glance**. If the viewer has to decode it, it failed.
- One hero word per beat: the eye lands on the biggest silhouette first.

## Scale contrast

- Aim for **~10:1 scale contrast** between hero type and the smallest type on screen. This is what makes a beat feel designed instead of flat.
- Enforce it through size first; then weight, color, spacing, case — in that order of power.

## Typeface quality bar

Test every candidate face **at the actual render size**, in a still frame, against real footage:

- Tall-enough x-height; open apertures (c, e, a don't fill in).
- **I / l / 1** and **0 / O** distinguishable at a glance.
- Reject faces that blur, clog, or sparkle at small sizes. If it fails the render-size test, it fails.

## Variable fonts as motion

- Animate weight with **`font-variation-settings`** (e.g. `font-variation-settings: 'wght' 200` → `'wght' 800`), **never `font-weight`**.
- Reason: `font-weight` steps between discrete cuts; `font-variation-settings` interpolates the axis smoothly. Weight morphs become a transition device — a word that thickens into its punch.
- Only works on true variable fonts; confirm the axis exists before designing around it.
- **Motion vocabulary** (iart-ai/kinetic-typography-skills, MIT): any axis interpolates (`wght`/`wdth`/`slnt`/`opsz`); per-fragment duration 400–600ms; stagger lines 60–100ms / words 40–70ms / chars 20–40ms; **cap total reveal ~800ms** (reduce per-char offset or switch granularity rather than exceed it); granularity ladder line→word→char matched to calm→kinetic; mask/clip reveal is the most robust workhorse.
- Seek-safe note: axis values are plain numeric tween targets — tween a proxy object's numeric property and write it to the DOM attribute; attribute writes replay on seek. Never drive axes from `onUpdate` or `Math.random`.

## Color roles + measured contrast

- Text: **4.5:1** minimum (WCAG). Large display: **3:1** minimum.
- Measure against the **actual background color in the frame** — graded footage, gradients, moving backgrounds — never against a flat swatch.
- Assign color roles, not colors: bg / ink / accent / alert. One accent color per scene.

## 60-30-10 color distribution

Across the whole type system: **60%** dominant background tone, **30%** primary ink, **10%** accent. The accent stays scarce so it keeps its punch on the word that matters.

## Composition rules

- Size words to **frame width**, not font size. Pick the word, scale it until it fills the intended portion of the frame — the pt value is whatever it ends up being.
- **One hero per beat.** A second large element splits attention and halves both.
- Generous negative space: the empty frame is doing half the work. Crowded type reads as cheap.

## Caption engines (affirmation-reel bank, @innertune.affirmations, 2026-10-31)

Keyword captions, never transcription (~15–30% of VO words). Three engines, never mixed within one reel:

- **Center-italic word-swap (#108):** heavy oblique grotesque, white + soft dark shadow, centered y≈50%. Only the current 1–2 spoken words; chunk fully REPLACED per word boundary (`tl.set()` textContent swaps on whisper timings). ≤3 words visible.
- **Phrase-card ladder (#130):** 2–4-word bold white sans cards, 2px dark stroke, mid-frame ~55% height, swapped per VO phrase (~1.2–1.8s) on a layer INDEPENDENT of scenes.
- **Blur-swipe word swap (#134):** the signature EXIT — outgoing chunk smears `x:-160, blur(14px)`, 0.22s `power3.in`; next pops from the right +0.05s.
- **Stack-and-swipe (#137):** words stack vertically, earlier words dim to 0.35 but persist; whole stack exits via #134 at line end.
- **Caps-over-light (#116):** bold white ALL-CAPS keyword line + light lowercase continuation below, simultaneous entrance.
- **Hero-word display beat (#123):** one keyword blown to ~30% frame height (font-agnostic: serif-italic glow, sans caps, gold roman), alternating with small-caption beats; hard cut in/out.
- **Ghost-double (#141):** one enlarged dim duplicate (1.6×, 0.25 opacity, 8px blur) locked behind the active word — it radiates. Single-word captions only.
- **Serif-echo thesis (#140):** large italic serif stacked over its small bold-sans twin; serif exits after ~1.2s.
- **Caption hue-follow (#142):** whole-caption recolor per scene cut from a scene→accent map.
- **Handwritten-voice essay (#128):** music-only narrative carried by full-sentence Caveat-class captions — the font IS the voice.
- **Static-card zero-motion (#118/#144):** one still + static text for the entire reel; loops trivially by construction.

## Hook-frame-as-thumbnail

- The **first frame must work as the video's thumbnail/poster**. It carries the hook text, the accent color, and the strongest visual.
- Design it as a still image first. If it fails as a thumbnail, the reel opens weak.

## Stills-first workflow

1. Design beats as **still frames**.
2. Approve type, hierarchy, contrast, and composition in stills.
3. Only then animate. **No keyframes before type approval.**

## Per-video token file

Write a tokens file (brand.md style) that every later step reads first. Example fields:

```md
## Tokens — project name
- display: Anton / heading: Anton / body: Space Grotesk / mono: IBM Plex Mono
- ink: #111111 / bg: #f5efe6 / accent: #ff7d1e / alert: #e5484d
- display line-height: 1.0 / tracking: -3%
- reveal: 500ms easeOutExpo / stagger word: 50ms / total cap: 800ms
- safe zones: top 270px, bottom 670px (9:16)
- read rules: label ≥0.8s / sentence ≈0.3s/word
```

- Token file is the source of truth. Animation, color, and captions read it; nobody freelances type mid-build.

## Split granularity → energy

How you split text before animating sets the energy:

- **Line splits** — calm, premium, editorial.
- **Word splits** — energetic, the default for reels.
- **Character splits** — playful, high energy. **Reserve per-character for short strings**; on long strings it feels jittery and expensive.

## Workhorse reveals (ranked by reliability)

1. **Mask/clip reveal** — GPU-cheap, the industry standard. Reach for this first.
2. **Blur-in** — soft, premium; costs more GPU.
3. **Clip-path wipe** — directional, good for headings.
4. **Character stagger** — playful; short strings only.

Combine reveals sparingly. One reveal style per beat; two at most per video.

## Timing numbers

- Easing: **easeOutExpo — cubic-bezier(0.16, 1, 0.3, 1)** feels premium.
- Per-fragment reveal: **400–600ms**.
- Staggers: lines **60–100ms** / words **40–70ms** / chars **20–40ms**.
- **Cap total reveal at ~800ms.** A beat that takes longer to reveal than to read is broken.

## Reads sheet

- Labels/stickers: **≥0.8s** on screen.
- Sentences: **≈0.3s/word** once fully revealed (the reveal time doesn't count toward reading time).
- If the text won't fit the time available, **cut words rather than speed up**. Fast type that can't be read is decoration, not communication.

## Safe zones (9:16)

- **No text in the top 270px** (profile header, caption overlays) or the **bottom 670px** (UI chrome, progress bar, action buttons).
- Check against platform UI in a still frame, not in your head.

## Do / Do Not

**Do:**
- Measure contrast on real backgrounds.
- Test faces at actual render size.
- Write the token file before any motion work.
- Size words to frame width.
- Approve stills before keyframes.

**Do Not:**
- More than 2 typefaces per video.
- All-caps paragraphs (punch words only).
- Animate before type is locked.
- Text in the unsafe zones.
- Reveal longer than ~800ms total.

## Verify loop

Before any animation work starts:

1. Render stills of the **hook frame**, a **mid beat**, and the **CTA**.
2. Check silhouette readability **at a glance** — if you have to look twice, cut words.
3. Verify contrast ratios against the actual backgrounds.
4. Confirm the token file is complete: faces, colors, timing, safe zones, read rules.
5. Fix type now. Animation starts only after type approval.

## References

- **iart-ai/motion-skills** — kinetic-typography pack: reveal ranking, split granularity, stagger numbers.
- **PHANTOMTONYT/motion-design-skills** — type quality bar, reads-sheet timing, safe zones.
- **charlie947/motion-graphics-skills** — brand-intake token files (tokens-before-motion discipline).
- **greensock/gsap-skills** — SplitText for line/word/char splits, `font-variation-settings` weight morphs.
