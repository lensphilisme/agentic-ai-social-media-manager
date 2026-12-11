---
name: object-design
description: "Use when you need to DRAW a believable object in SVG — a lantern, chair, mug, machine, tool, any prop. Read after visual-design picks the metaphor object and before build code: this is the construction gate. Covers primitives-first construction, material-cue recipes (metal/wood/glass/fabric), flat vs shaded vs neon renderings of the same object, the consistency system (grid/stroke/corners), and the animation-ready prop checklist (named groups, pivots, separable parts)."
version: 1.0
license: MIT
---

# Object Design — constructing believable objects in vector form

Read this skill AFTER visual-design has chosen *what* object to draw and BEFORE any build code. visual-design decides the metaphor; this skill builds the thing so it reads as solid, material, and real at 1080×1920. All shading is baked gradients and paths — **no live SVG filters** (feTurbulence, feGaussianBlur, roughen) per the render-speed bank. If a look needs a live filter, redesign the look.

## Related skills

- **visual-design** — picks the object (metaphor ladder, thesis object); hands you the "visual" column of VISUAL_SCRIPT.md. This skill constructs it. Do not re-choose the object here.
- **character-design** — owns people and creatures; this skill owns everything they hold, sit on, and touch.
- **animation-principles** — seeks-safe motion grammar; read its timing rules before animating the pivots you define here.
- **motion-reel-design** — the core build skill; consumes the prop groups and pivots you name.
- **excalidraw-studio** — the hand-drawn *finish*; this skill builds the construction underneath it.
- **color-grading** — verify material colors against the graded background, never flat swatches.

## When to use

- Any prop, object, machine, tool, or furniture must be drawn from scratch in SVG.
- A drawn object reads as "flat," "wrong," "cheap," or "unrecognizable" — rebuild it with the construction method.
- Rendering the SAME object in flat / shaded / neon styles (style-switching across a video).
- A family of objects (icon row, prop set, machine parts) must look like they belong together — apply the consistency system.
- An object will move, open, spin, or change state — run the animation-ready prop checklist before code.

## The one light source rule (read first)

Every object in one video shares ONE light source: **top-left, ~45°**, unless the script demands otherwise. All gradients, highlights, and shadows below assume this. Mixed light directions across objects is the fastest way to make a scene read as fake. Lock it in the style-token block.

## The construction method (CORE TECHNIQUE — primitives → details)

Adapted from industrial-design construction drawing (Robertson; Baskinger & Bardel): never draw the finished object first. Build it in five passes.

**Pass 1 — Primitives.** Name the object's big forms as spheres, cubes, cylinders, cones. A lantern = cylinder (body) + cylinder (chimney) + half-sphere (cap) + torus-arc (handle). A chair = box (seat) + box (backrest) + 4 cylinders (legs). Write the list down; if you can't name the primitives, you don't understand the object yet.

**Pass 2 — Draw through.** Build the FULL primitives including hidden back edges, as a guide layer (`opacity: 0.15`, deleted or hidden before render — the SVG analog of drawing through as if the object were clear plastic). Hidden edges are how you place everything else: the lantern's handle anchors to the cap's hidden back rim; the chair's back legs align to the seat's hidden back corners. Guessing positions without drawn-through guides is what makes objects look wrong.

**Pass 3 — Ellipse discipline.** Every horizontal circle on one prop shares ONE ellipse ratio (the slight lie reads as consistent camera height). Minor axis always vertical for upright cylinders; find ellipse centers by drawing the bounding box's diagonals (the midpoint method). In SVG you get ellipses free — the discipline is: **one ratio per prop, every ellipse aligned to its cylinder's axis.** Mixed ratios = wobbly, broken forms.

**Pass 4 — Add and subtract.** Carve and combine: boolean-style union for merged masses (handle meets cap), subtraction for cutouts (lantern's vent slots, chair's slats). In SVG: draw the union silhouette as one path where possible; small cutouts as darker inset shapes on top. Keep cutouts ≥6px at render size or they read as noise.

**Pass 5 — Proportion check.** Measure in units of the object's own width (mug height ≈ 1.2× width; chair seat height ≈ 1× seat width). Or compare to a hand-familiar reference: a lantern is roughly two fists tall. If a proportion feels off, fix it here — shading cannot rescue bad proportions.

### Worked construction example: a lantern

1. **Primitives:** body = short wide cylinder; chimney = narrow tall cylinder; cap = squashed half-sphere; handle = half-torus arc; glass = inner cylinder; flame = teardrop.
2. **Draw through:** full ellipses for body top/bottom (hidden back halves as guides), chimney ellipses on the same vertical minor axis, cap's hidden base ellipse. One ellipse ratio for all three cylinders.
3. **Assemble:** cap sits on chimney's top ellipse; chimney rises from body's top ellipse center (found via diagonals); handle arc endpoints land on the cap's left/right extremes — verify against the drawn-through back rim.
4. **Subtract:** 3 vent slots in the cap = darker rounded rects following the cap's curve; glass panels in the body frame = glass-recipe insets.
5. **Proportion:** total height ≈ 1.6× body width. Flame height ≈ ⅓ of glass height.
6. **Silhouette test:** blur 8px — reads as one lantern blob with a clear handle arch. If the handle vanishes, thicken it.

## Material-cue recipes (the object reads as its material)

Materials are read from **three cues only**: value contrast range, highlight shape/sharpness, and edge treatment. Lock these per material; the brain does the rest. All fills are linear/radial gradients or flat shapes — no filters.

**Polished metal / chrome:**
- Value range: EXTREME — near-black edges to near-white center. Base = linear gradient across the form, 5+ stops: dark → mid → bright → **white specular sliver (≤8% of width, sharp edges)** → bright → mid → dark. The sliver is the whole cue; without it, chrome reads as gray plastic.
- Secondary cue: a dark reflected band hugging the shadow edge (environment reflection), baked as a thin dark shape at 0.5 opacity.
- Edges: crisp, 1-unit stroke, darker than the fill.

**Brushed metal:** same as polished but stops are numerous and low-contrast; add 4–6 hairline strokes along the brush direction at 0.12 opacity. One specular, softer (0.4 opacity, wider).

**Wood:**
- Value range: LOW contrast. Base = gentle linear gradient, warm (light oak: `#C89B6A → #A87B4F`; walnut: `#7A5230 → #5C3D22`), light from top.
- Grain: 3–5 thin darker paths (0.15–0.3 opacity) following the form's long direction, gentle S-curves — never straight, never parallel-perfect. One knot max per board (2 concentric ellipses, 0.25 opacity).
- Matte: NO specular highlight, or a 0.06 white sheen at most. End grain (cut ends): concentric ellipse rings.
- Rough cast metal uses the same no-specular rule — the cue is "matte," not the color.

**Glass:**
- The form reads through EDGES, not fill. Body fill = background color at 0.08–0.15 opacity (barely there).
- Light-side edge: 3px white stroke at 0.7 opacity; shadow-side edge: 3px dark stroke at 0.4. This edge pair IS the glass.
- Window reflection: parallelogram at ~45°, white 0.25–0.5 opacity, upper third of the form — the classic cartoon "window" highlight.
- Contents: whatever is inside drawn at 0.85 opacity, slightly darkened; liquid gets a horizontal meniscus ellipse + one highlight line.
- Cast shadow: faint — soft ellipse at 0.12–0.15 opacity. Glass barely shadows.

**Fabric:**
- Value range: LOW, soft. Base = radial gradient (light offset toward the light source), 0.08–0.15 white broad highlight — never sharp.
- Form via creases: shadow crescents (offset-path technique: duplicate the form edge, inset, fill dark at 0.15–0.25). No blur available — fake softness with 2–3 stepped-opacity crescents; at render size the banding is invisible.
- No specular. Weave hint optional: sparse 1px strokes in one direction at 0.08.

**Plastic (bonus):** mid-contrast smooth gradient + ONE soft white highlight (0.3–0.5) + a colored bounce-light shape on the shadow side (ground color at 0.25). That bounce shape is the cue that separates plastic from metal.

**Line weight as depth:** outer silhouette stroke = 2 units; interior detail strokes = 1 unit; shadow-side lines darker/thicker (traditional inking rule). Ratio 2:1 minimum, min 2px silhouette at render size.

## Three renderings, one object (style-switching)

Build the silhouette ONCE, then swap the shading stack. Never redraw the object per style.

- **Flat:** solid fills only; form shown with ONE darker shade-shape per major plane (the "two-tone split"); silhouette stroke 2 units. For icon rows, background props, fast reads.
- **Shaded ("real"):** flat base + material recipe above (gradients, specular shapes, contact shadow). For hero props, holds ≥1s, thesis objects.
- **Neon line-art:** fills transparent; ALL form carried by strokes in the accent color; fake glow = double stroke (outer 6px at 0.25 opacity + inner 2px at 1.0) — no feGaussianBlur. Interior detail at 0.6 opacity. For dark backgrounds, tech/mindset styles.

Rule: pick the rendering by the object's screen job — background props flat, hero props shaded. A shaded prop at 150px wide is wasted work; a flat thesis object is a wasted beat.

## The consistency system (object families)

Adapted from icon-system practice (Material, PUMA): a family of objects reads as one set when FIVE things match. Lock them in a style-token block at the top of every build script.

```
// STYLE TOKENS — object-design
STROKE_SILHOUETTE = 6px      // silhouette weight (render size)
STROKE_DETAIL    = 3px       // interior weight (2:1 ratio)
CORNER_OUTER     = 12px      // exterior corner radius
CORNER_INNER     = 4px       // interior corners: small or square
LIGHT            = top-left 45°
SHADOW_OPACITY   = 0.25
```

1. **One stroke system:** silhouette 2 units, detail 1 unit, everywhere. Never pre-round thin strokes; corner radius applies to silhouette forms only.
2. **One corner logic:** exterior corners share one radius (scaled to object size); interior corners square or one small radius. Mixed corner philosophies = mixed families.
3. **One light direction:** all gradients/highlights/shadows obey the locked light. Check: cover all but one object — its light must still read top-left.
4. **Optical, not mathematical, sizing:** a circle drawn to the same bbox as a square looks smaller — draw round objects ~8% larger than boxy ones at the same nominal size. Keyline-style: test silhouettes side by side at render size, nudge until they feel equal.
5. **One detail density:** background props get silhouette + 1–2 details; hero props get full material recipes. Within a tier, detail counts match — a hyper-detailed mug next to a flat chair reads as two videos.

## The animation-ready prop checklist

Run BEFORE any GSAP code. An object that will move must be BUILT to move.

- [ ] **Named groups:** every logical part is its own `<g>` with a semantic id: `lantern-body`, `lantern-cap`, `lantern-handle`, `lantern-flame`, `lantern-glass`. No anonymous groups on moving parts.
- [ ] **Pivots pre-computed:** for every rotating part, know the exact anchor point in SVG coordinates NOW (lid hinge, wheel axle, lever fulcrum, handle hang points). Animate with `svgOrigin: "x y"` at that anchor — never `transformOrigin: "center"` on asymmetric groups (banked smoothOrigin trap: it parks the bbox center at the target and misplaces parts).
- [ ] **Separate what moves:** lid ≠ body, wheel ≠ chassis, flame ≠ lantern, switch ≠ flashlight. If two parts move independently, they are two groups — no exceptions.
- [ ] **Overlap insurance:** moving parts are drawn slightly UNDER static parts (or with 4–8px bleed past the joint) so rotation never reveals a background gap at the seam.
- [ ] **State variants as sibling groups:** open/closed, on/off, full/empty = separate groups toggled with `tl.set()` (seek-safe). Never morph-dependent states.
- [ ] **Draw-through guides kept:** the construction guide layer (hidden) stays in the source file — when the art director asks for "the same lantern from the side," you rebuild from guides, not from memory.
- [ ] **LOD assigned:** hero (shaded, full recipe) / mid (flat two-tone) / background (silhouette only). Recorded per prop in the build notes.

## Worked breakdown 1: wooden chair (boxes + wood recipe)

- **Primitives:** seat = flat box; backrest = tall thin box tilted ~8°; legs = 4 tapered boxes (wider at top); rungs = 3 thin cylinders between legs.
- **Draw through:** full seat box with hidden back edges — back legs must land on the seat's hidden back corners, front legs on the visible front corners. Draw the backrest's hidden bottom edge to seat it into the seat box.
- **Perspective shortcut:** one ellipse ratio is irrelevant here (no cylinders) — instead keep all vertical edges truly vertical and all depth edges parallel (oblique-ish prop perspective; reads clean at 9:16 and avoids vanishing-point math).
- **Add/subtract:** backrest slats = 3 subtracted gaps (darker inset rects); leg taper = narrower bottom via path, not separate shapes.
- **Material:** wood recipe — low-contrast warm gradient on each box face (top face lightest, front face mid, side face darkest: the three-face value step IS the box's 3D); grain S-curves on seat top and backrest; no specular.
- **Prop checklist:** legs + seat + backrest one static group (chair doesn't articulate); if a rocking chair: rockers = separate group, pivot = contact point with floor via `svgOrigin`.

## Worked breakdown 2: coffee mug (cylinder + handle, ceramic + liquid)

- **Primitives:** body = cylinder (ONE ellipse ratio, minor axis vertical); handle = half-torus — build as a stroked path (stroke 14px, round caps) following a half-ellipse curve anchored to the body's side; coffee = top ellipse inset.
- **Draw through:** full top and bottom ellipses with hidden back halves; handle anchor points placed on the body's side at the ellipse's left/right extremes — verify against the drawn-through back rim so the handle doesn't float.
- **Proportion:** height ≈ 1.2× width; handle outer extent ≈ 0.45× body width; wall thickness reads via a 10px inner rim ellipse (darker).
- **Material — ceramic (gloss plastic recipe):** smooth mid-contrast linear gradient across the body (light-left), ONE soft white highlight bar (0.4 opacity, vertical, left third), bounce-light shape on the right edge in the table color (0.25). Coffee: near-black-brown radial, meniscus = 3px lighter ellipse rim + one white glint arc.
- **Steam (if animated):** 2–3 separate wavy paths above the mug, own group `mug-steam`, opacity-cycled with `tl.set` steps — never a filter blur.
- **Prop checklist:** `mug-body`, `mug-handle`, `mug-coffee`, `mug-steam` separate; handle drawn UNDER body group (overlap insurance at the joint).

## Worked breakdown 3: flashlight (stacked cylinders, mixed materials)

- **Primitives:** body = long cylinder; head = wider short cylinder (bezel); tail cap = short cylinder; lens = front ellipse; switch = small rounded box on the body; grip rings = 3 thin torus bands (stroked ellipses).
- **Draw through:** all four cylinders share the minor axis line (flashlight lying horizontal: minor axis horizontal, ellipses at each joint). Ellipse ratio identical across parts — this is what makes stacked cylinders read as ONE object.
- **Joints:** each part overlaps the next by 6–10px (overlap insurance doubles as construction tolerance); bezel knurling = short vertical ticks around the rim, 12–16 of them, 0.5 opacity.
- **Materials:** body = brushed metal recipe (low-contrast multi-stop gradient + hairlines along the body axis); grip rings = rubber (near-matte, no specular, darker value); bezel = polished metal (extreme contrast + white sliver); lens = glass recipe (edge pair + 45° window reflection, faint); switch = plastic recipe.
- **Light beam (state variant):** `torch-beam-on` / `torch-beam-off` sibling groups — beam = long triangle/trapezoid, white-yellow gradient fading to transparent (gradient alpha, not a filter), toggled with `tl.set()`. Beam pivot irrelevant (no rotation) — but the HEAD twists: `torch-head` group, `svgOrigin` at the bezel's center axis point.
- **Prop checklist:** `torch-body`, `torch-head` (rotates), `torch-tailcap`, `torch-switch` (presses: y-shift, not scale), `torch-lens`, `torch-beam-on/off`.

## Pipeline rules (HyperFrames + GSAP, 1080×1920)

- **Seek-safe construction:** every shading shape is a static SVG element with baked values at its timestamp. No shading that only exists mid-tween.
- **No live filters, ever:** feTurbulence, feGaussianBlur, feDropShadow are banned from prop art (render-speed bank: ~3x slower capture). Softness = stepped-opacity shapes; texture = baked path data; grain = ffmpeg mux step.
- **Bake initial states:** parts that start hidden get `opacity="0"` (or the off-state group visible) in the markup — never rely on a tween's from-values (seek-capture trap).
- **Buildability check:** a hero prop should be constructible in ~30–45 minutes; a background prop in ~10. If slower, drop a render tier (shaded → flat), never the silhouette quality.
- **Gradient budget:** ≤3 gradients per hero prop, ≤1 per background prop. Gradients are defined once in `<defs>` and referenced — duplicate gradient defs bloat the file and the capture.
- **The prop must survive a still frame:** export the prop alone on the graded background; silhouette test (blur 8px, one clear blob); material read test (name the material in 2 seconds).

## Do / Do Not

**Do:**
- List primitives before drawing anything; draw through hidden edges as a guide layer.
- Lock ONE light source (top-left 45°) per video and obey it in every gradient and shadow.
- Use the material recipes' three cues (value range, highlight shape, edge treatment) — they carry the material, not the hue.
- Keep the 2:1 silhouette-to-detail stroke ratio and one corner logic across every object in a family.
- Name every moving part's group and pre-compute its pivot coordinates before animation code.
- Draw moving parts with overlap bleed so joints never gap.
- Build state variants (on/off, open/closed) as sibling groups toggled with `tl.set()`.

**Do Not:**
- Draw the finished object first and hope the proportions work out.
- Mix ellipse ratios on one prop, or let verticals lean on boxy props.
- Use a live SVG filter for shading, softness, glow, or texture — bake it.
- Give two objects in one scene different light directions.
- Animate rotation with `transformOrigin: "center"` on an asymmetric part — use `svgOrigin` at the anchor.
- Spend the shaded recipe on a prop that appears under 1 second or under 200px wide.
- Redraw an object to change its style — swap the shading stack on the same silhouette.

## Verify loop (the object check)

Before the prop enters any scene:

1. **Silhouette test:** blur 8px — one clear blob, recognizable in 2 seconds.
2. **Material read:** name the material in 2 seconds (metal/wood/glass/fabric). Wrong answer → fix the three cues.
3. **Light check:** cover everything but this object — light still reads top-left 45°.
4. **Family check:** place beside the video's other props — stroke weights, corners, detail density match.
5. **Pivot check:** every moving part's `svgOrigin` coordinates marked on the still; rotate mentally 30° — no gaps, no drift.
6. **Proportion check:** measure in own-width units against the reference (hand/fist/phone).
7. **Still-frame render:** prop alone on the graded background, inspected at 1080×1920. "It renders" is not a pass.

## References

- **Scott Robertson & Thomas Bertling, *How to Draw* (Design Studio Press)** — construction drawing: primitives-first, drawing through forms, add/subtract volumes, ellipse discipline. General technique knowledge.
- **Mark Baskinger & William Bardel, *Drawing Ideas*** — cubes as building blocks, rotational forms, two-point perspective sketching. General technique knowledge.
- **Drawabox (drawabox.com)** — cylinder construction: minor axis through the full form, drawing through ellipses, no cleanup passes. Free educational content.
- **BYU-Idaho ART 110 construction drawing notes (courses.byui.edu)** — drawing through as if clear plastic; back-side ellipses locate visible parts. Educational use.
- **Roy Illustration, "Rendering a Matte Cone in Illustrator" (royillustration.com)** — engineering gradients to wrap tapered forms; blends and draw-inside for shadow control.
- **Game Art Guppy, "Shading 3-Dimensional Characters With Gradients in Illustrator" (gameartguppy.com)** — the light-source rule: lighter color closest to the light, radial centers shifted toward it; vector highlight shapes at low opacity.
- **Silphium Design, "Mastering Light Usage as a Tool in Graphic Design" (silphiumdesign.com)** — specular highlight shape/sharpness as material language; contact AO grounding objects.
- **Lopez et al., "Depicting Stylized Materials with Vector Shade Trees" (INRIA, 2013)** — gradient fills + layer blending as the two vector material tools; material depiction guidelines. Academic citation.
- **Material Design iconography (m1.material.io/style/icons.html)** — 24dp grid, 2dp stroke, 2dp exterior corner radius, square interior corners, keyline shapes. CC BY 4.0.
- **PUMA Unified Design System iconography (designsystem.puma.com)** — keyline grid, consistent 2px stroke, corner-radius logic per family.
- **UX Encyclopedia, Iconography & Imagery (ux.detroit3d.com)** — optical vs mathematical sizing; keylines compensate for geometry lying to the eye.
- **GreenSock forums (gsap.com)** — `svgOrigin` vs `transformOrigin`: SVG elements default to the canvas corner; pin rotation to explicit SVG coordinates for asymmetric groups.
- **unDraw (undraw.co)** — flat illustration family consistency: one style, one accent, clean named SVG. Custom permissive license (free commercial use, no redistribution as packs).
- **Blyth AI, "Generative AI for Game Assets" production guide (blyth.ai, 2026)** — modular prop assembly: separate logical parts, pivot placement, snapping rules; interactive parts need geometry + pivots, not just looks.
