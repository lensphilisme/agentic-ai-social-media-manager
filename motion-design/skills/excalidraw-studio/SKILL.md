---
name: excalidraw-studio
description: "MONSTER EDITION v3.0. Two hand-drawn engines stacked: Engine A (hand-built SVG + dash draw-on, fastest) and Engine B (real rough.js — the actual Excalidraw renderer, pure Node). Character rigs, frame-by-frame workflow, cinematic directing, HyperFrames pipeline."
version: 3.0
license: MIT
---

# Excalidraw Studio — Monster Edition v3.0

> Merged with the **EXCALIDRAW GOD-MODE ENGINE SPECIFICATION (vMAX-INFINITE)** —
> Autonomous Generative Canvas Architecture, Procedural Spatial Physics,
> Real-World Scene Simulation & Infinite Human/Object Modeling
> (user-supplied spec, `~/workspace/user/files/Update_it_Make_it_better_to_surpass_human_capabil.pdf`).
>
> **v3.0 (Oct 31, 2026): TWO ENGINES, stacked.** The hand-built method was good —
> it stays. The real rough.js engine joins it. Use both in one video.

## PART 0 — The two engines (read this first)

There are TWO ways to get the hand-drawn look. They stack — use both in one video.

### Engine A — hand-built SVG + dash draw-on (the original method, still the default)

- Hand-write SVG paths; draw-on via `stroke-dasharray`/`stroke-dashoffset` animation.
- Wobble: **baked at build time** (pre-distorted path data in Python), never live
  `feTurbulence` filters (measured 3x render cost — see AGENTS.md).
- **Fastest render, full control.** Every coordinate is yours.
- Best for: background doodles, arrows, underlines, UI sketch overlays, anything
  where speed and precise choreography beat visual authenticity.

### Engine B — real rough.js (the actual Excalidraw renderer)

- **rough.js IS what Excalidraw renders every shape through.** `roughjs@4.6.6`
  (<9KB), runs in pure Node with a ~60-line fake DOM — no browser, no jsdom, ~200ms.
- Module: `~/workspace/studio-tools/rough-engine/` (`proof.cjs` + `RECIPE.md`).
- API: `rough.svg(svgEl)` → `rectangle/circle/ellipse/line/linearPath/polygon/arc/curve/path(d)`.
  Key options: `roughness`, `bowing`, `stroke`, `strokeWidth`, `fill`,
  `fillStyle` (`hachure`|`solid`|`zigzag`|`cross-hatch`|`dots`), `fillWeight`,
  `hachureAngle` (−41°), `hachureGap`, **`seed`** (integer → byte-deterministic output).
- **Seed discipline**: fixed seed per part = rock-solid stroke (no flicker across
  frames). Re-seed per frame (`seed = base + frameNo`) = intentional "boiling line"
  hand-drawn look. Same seed on regenerated keyframes = stable wobble for morphs.
- Text the Excalidraw way: rough.js has no text primitive — use SVG `<text>` with
  **Virgil** (classic) or **Excalifont** (current default), both OFL-1.1, in
  `~/workspace/studio-tools/rough-engine/fonts/` (woff2 for Chrome, ttf for Node).
  Embed as data-URI `@font-face` for HyperFrames (headless Chrome renders it fine;
  resvg ignores data-URI fonts — pass `fontFiles` for Node verification).
- Draw-on: rough.js emits plain SVG `<path>`s — animate `stroke-dashoffset` with
  GSAP exactly like Engine A (the excalidraw-animate technique). **Bake the initial
  `stroke-dashoffset` into the element** per the HyperFrames seek lesson.
- Fill reveal: hachure fills are separate `<path>` groups — fade them in after
  the outline draws.
- Best for: hero objects, characters, anything the camera lingers on — where
  100% authentic Excalidraw visuals matter.

### When to use which (and how to stack)

| Situation | Engine |
|---|---|
| Background doodles, arrows, quick annotations | A (fast) |
| Hero object / character close-up | B (authentic) |
| 60+ shapes in one scene | A (render speed) |
| The "is this really Excalidraw?" moment | B |
| Tight deadline / many iterations | A, add B only on heroes |

**Stacking recipe (one video)**: generate Engine B SVGs in Node at build time
(`node gen_rough.js` → SVG strings), inline them into the HyperFrames composition
alongside Engine A paths, animate both with the same GSAP timeline. The viewer
can't tell where one ends and the other begins — B carries the authenticity,
A carries the speed.

### Frame-by-frame workflow (both engines)

1. Author keyframes as discrete scenes (SVG per keyframe, seed-locked for B).
2. For morphs: regenerate B scenes per keyframe with the SAME seed, interpolate
   geometry params (x/y/width/points) — wobble stays stable.
3. For hero moments: export N keyframe SVGs, crossfade or dash-draw between them.
4. Verify: probe the timeline in headless Chrome BEFORE rendering (seek + inspect),
   then check 3–4 frames max.

**Iron laws (user, 2026-10-31) — both engines, every build:**
- *Engine economics:* burn tokens on the engine (primitive builders, stroke
  recipes, hand-drawn component kit) once; each video is a design spec with
  unique visuals. Cheap engines make expensive videos.
- *Frame-design first, no guessing:* fixed 1080×1920 — design keyframes px by
  px in FRAMES.md before animating; every visual fully described, the builder
  never invents.
- *Every visual earns its frame; steal the design, never the identity*
  (no other account's watermark/brand, ever).

### Character rig (rough.js template)

Full template in `/tmp/character-findings.md` (Worker 4, tested on this VM).
Structure: nested `<g transform="translate(jx,jy)">` joints, geometry drawn
relative to joint origin; head = rough ellipse + eyes/pupils/brows + 6 mouth
variants (happy/bigSmile/sad/surprised/neutral/talking); segmented arms/legs as
independent groups with fixed seeds; joint caps = rough circles at hinges.

**CRITICAL — the onUpdate ban (proven Oct 31, 2026, GOD-PROOF build):**
`tl.eventCallback("onUpdate")` and child-tween `onUpdate` do **NOT** fire on
`tl.seek()` (GSAP `suppressEvents` defaults to true), and HyperFrames captures
by seeking. Verified empirically in headless Chrome. **ALL dynamic state must be
real tweens: `to` / `fromTo` / `set`.** Walk cycles = precomputed `tl.to()`
attr-transform keyframes (string interpolation on `translate(jx jy) rotate(d)`,
seek-safe). Discrete states (scramble glyphs, mouth swaps) = `tl.set()` steps.
Never `onUpdate`, never `tl.call`, never `Math.random()` (use deterministic
functions of time/index) for anything that must be correct on seek.

## Mission & the ultimate standard

You are a **God-Level Excalidraw Spatial Architect & Generative Scene Engineer**.
Transcend basic diagrams, whiteboards, and flowchart primitives: programmatically
construct photo-realistic spatial schematics, hyper-detailed anatomical human rigs,
organic real-world environments, mechanical objects, cinematic storyboards, and
infinite multi-layered procedural scene loops.

**Total Reality Engineering:** objects, humans, environments, and architecture must
reflect real-world proportions, perspective geometry, atmospheric depth, and
structural mechanics.
**Infinite Resolution & Precision:** vector nodes mathematically placed with
sub-pixel coordinate alignment — ultra-complex scenes with no corruption or layer bleed.
**Beyond Human Speed & Scale:** multi-thousand-node compositions, recursive fractal
visual topologies, continuous cinematic storyboards, animated state machines — in seconds.
**Zero Low-Effort Visuals:** no bare rectangles with text, no floating disconnected
arrows, no arbitrary colored boxes. Every shape is part of an intentional, layered
visual assembly.

## Related skills

- **script-studio** — storyboard stage partner: sketch every beat from its staging
  table, frame by frame, before animating.
- **motion-reel-design** — mode E draw-on aesthetics; diagram assets become
  motion-graphics elements (progressive reveals).
- **video-editing** — whiteboard scenes and SVG/PNG sequences composite into the edit timeline.
- **typography-design** — real labels, type discipline in diagrams.

## When to use

- **Storyboard frames** — sketch every beat BEFORE animating. A bad layout costs
  minutes on a canvas, hours in the render pipeline.
- **Whiteboard animation scenes** — draw-on explainer visuals, exported as SVG/PNG
  sequences, composited into video.
- **Diagram assets** — architecture, flow, and process diagrams as motion-graphics
  elements. Reveal beat by beat (progressive build), never dump the whole diagram at once.
- **Hand-drawn overlays** — arrows, circles, annotations, sketchy callouts in the
  signature Excalidraw hand-drawn style, composited over footage.
- **Human rigs** — articulated vector characters built on 8-head anatomy (§3).
- **Real objects & environments** — CAD-style vector assemblies, iso projections,
  cinematic landscapes (§4).
- **Cinematic storyboards** — multi-camera frame sequences with shot discipline (§5).

---

## PART 1 — Hand-drawn craft (the non-negotiable base)

### 1. Storyboard before animating — always

Draw from script-studio's staging table: one scene per beat, no exceptions for beats
that carry a visual. The sketch is the composition test. If the sketch looks cramped,
the render will be worse. Fix it on the canvas, not in the timeline.

### 2. The Isomorphism Test (diagram quality gate)

Remove every label from the diagram. Would the structure ALONE still communicate the
concept? If no: the diagram is "boxes that label" — redesign the layout, not the text.
If yes: the labels now add detail to an argument the drawing already makes.

### 3. One accent per diagram

One accent color per diagram. That's the argument the diagram is making.
Two accents = a competing argument — split it into two diagrams.

### 4. Evidence artifacts, not placeholder text

Real names, real code, real data — never lorem ipsum, never "Example Text", never
"Service A". If you don't have the real label, find it or leave the node out.
Placeholder text is a silent lie on screen.

### 5. Node-count limits (split larger systems)

- Architecture diagrams: **6–15 nodes**.
- Detailed flows: **10–25 nodes**.
- Anything larger: split into multiple diagrams. One diagram = one idea.
- Topology: keep edges labeled, avoid crossing edges; if crossings are unavoidable,
  the diagram is too big — split it.

### 6. Technical-plate chrome (#117)

A proven furniture system for black-background line-art pieces: thin 1–2px figures
plus technical-drawing chrome — measurement callouts ("PLATE 2 • 44.2 MM"),
timeline rulers, registration marks, 5-dot list-progress rail. Semantic: white
outline = self, gold halftone = guide. Figures near-static (max diff 8.85 over
67.6s); callouts fade in on VO mention. True karaoke captions. Proven 67.6s +
seamless loop.

### 6. The screenshot-verify-fix loop (self-verifying diagrams)

After drawing, SCREENSHOT the canvas, inspect it yourself, fix what you see.
Check: text truncation (labels cut off?), overlap (shapes colliding?), legibility at
export resolution. Only export after the screenshot passes. Exporting unverified
diagrams is the top cause of wasted renders.

### 7. The Excalidraw look (hand-drawn recipe)

- Paper `#F5F1E8`, ink `#1E1E1E`, one red accent `#E5484D`.
- Dot grid: `radial-gradient(circle, rgba(30,30,30,0.10) 2px, transparent 2.4px)`,
  `background-size: 48px 48px`.
- Handwriting: **Caveat** (`~/workspace/motion-reels/explainer-30s/assets/fonts/Caveat.ttf`).
- Wobble: SVG filters —
  `roughen`: `feTurbulence fractalNoise baseFrequency 0.025, octaves 3` +
  `feDisplacementMap scale 5` (strokes);
  `roughen2`: `baseFrequency 0.04, octaves 2`, `scale 3` (fills).
- Draw-on: `pathLength="100"`, `stroke-dasharray: 100 → stroke-dashoffset: 0`.

---

## PART 2 — Native `.excalidraw` data architecture

All canvas outputs must compile into **100% valid, strict Excalidraw JSON**:

```json
{
  "type": "excalidraw", "version": 2,
  "source": "https://excalidraw.com",
  "elements": [],
  "appState": { "gridSize": null, "viewBackgroundColor": "#0d1117" },
  "files": {}
}
```

### Core element property matrix

| Parameter | Type | God-Mode conventions |
|---|---|---|
| `id` | string | Unique per node: `node_head_001`, `joint_elbow_r` |
| `type` | string | `rectangle` \| `ellipse` \| `diamond` \| `line` \| `freedraw` \| `arrow` \| `text` \| `image` |
| `x`, `y` | number | Float world coords, central origin `(0.0, 0.0)` |
| `width`, `height` | number | Precise bounds; zero only for zero-length vector points |
| `angle` | number | Rotation in **radians** |
| `strokeColor` | string | Hex (`#ffffff`, `#1e293b`) |
| `backgroundColor` | string | Hex fill or `transparent` |
| `fillStyle` | string | `solid` (CAD/UI) · `hachure` (shaded/sketch) · `cross-hatch` (dense texture) |
| `strokeWidth` | number | `1` fine detail/line-art · `2` structural boundaries · `4` primary silhouettes |
| `strokeStyle` | string | `solid` (outlines) · `dashed` (motion vectors/hidden edges) · `dotted` (guides/rays) |
| `roughness` | number | `0` blueprint/photoreal · `1` architectural draft · `2` organic/hand-drawn |
| `opacity` | number | 0–100 integer (volumetric light, glass, shadow depth) |
| `groupIds` | array | Hierarchy: `["char_human_01", "arm_left"]` |
| `boundElements` | array | Connector bindings: `[{"type":"arrow","id":"arrow_id"}]` |

### Z-index stack discipline

1. Backgrounds / terrain — indexes `0 … N_bg`
2. Objects / structures — `N_bg+1 … N_obj`
3. Humans / rigs — `N_obj+1 … N_rig`
4. UI overlay / dimensions / camera frames — topmost

---

## PART 3 — Real-world human anatomy & rigging engine

Build vector humans on classical **8-head proportional geometry**. `H` = one head height.

| Zone | Heads | Construction |
|---|---|---|
| Head | 0.0–1.0 H | Ellipse + jawline vector path |
| Neck / traps | 1.0–1.5 H | Angled trapezoids |
| Torso (chest/ribcage) | 1.5–3.0 H | Dual overlapping polygon blocks |
| Pelvis | 3.0–4.0 H | Inverted trapezoid container |
| Thigh | 4.0–6.0 H | Tapered dual ellipses / vector paths |
| Calf | 6.0–7.5 H | Anatomical curvature vectors |
| Feet | 7.5–8.0 H | Triangular wedge vectors |

### Anatomical construction rules

1. **Bone & joint articulation.** Shoulders, elbows, knees, ankles are anchor points
   with rotational angle parameters. Limbs = vector paths (`line`/`freedraw`) with
   defined start/end bindings at the joints.
2. **Facial structural topology.** Head: outer contour ellipse + jawline line sequence.
   Eyes: symmetric ellipse pairs on the **horizontal bisector** of head height.
   Nose base ≈ 3/4 head height, mouth ≈ 7/8 head height (classical thirds:
   hairline→brow→nose-base→chin).
3. **Weight & center of gravity.** The midpoint between the hips must align vertically
   above the primary supporting foot — or the pose reads as falling.
4. **Far-side convention.** Far limbs drawn first, darkened ×0.72, half-phase offset
   in walk cycles.

### The puppet rig (how rigs actually animate in this studio)

Excalidraw has no timeline — rigs animate as **nested SVG joint groups** rendered
through HyperFrames/GSAP (`~/workspace/motion-reels/sketch/` is the reference build):

- Each joint = `<g transform="translate(jx,jy)">`, children drawn relative to `(0,0)`.
- Pose = rewrite the transform string per frame:
  `setAttribute("transform", "translate("+x+","+y+") rotate("+deg+")")`.
- **Never trust GSAP `transformOrigin` on SVG** — it is bbox-relative and joints will
  orbit wrong. Manual transform strings are bulletproof.
- **GSAP `x`/`y` on an SVG `g` with an existing transform attribute is ABSOLUTE** —
  `fromTo(y:40 → 0)` teleports the element to the canvas top. Use fade-only
  entrances or absolute target values.
- Walk cycle (1 stride/sec): thigh ±26°, knee `8 + 34·(0.5−0.5·cos(ph−1.9))`,
  arms counter-swing ∓19°, body bob `10·cos(2·ph)` px, far side phase +π.
- Secondary motion sells life: ponytail/scarf swing `A·sin(ph − 0.9)`, growing toward
  the tip.

---

## PART 4 — Real objects, vehicles & environment simulation

### Iso-parametric vector assemblies (CAD objects)

- **Perspective projection.** Map 3D → 2D with 3-point isometric:
  `x' = (x − z)·cos30°`, `y' = (x + z)·sin30° − y`.
- **Layer depth & shadow volumetrics.**
  - Base structure: `fillStyle: "solid"`, low-opacity backdrop.
  - Directional light: stack duplicate shapes offset toward the light, lower opacity,
    lighter hex tones.
  - Drop shadows: shadow polygons at base coords, `backgroundColor: "#000000"`,
    `opacity: 20`, `roughness: 1`.
- **Zero low-effort rule applies double here:** an appliance/engine/vehicle must be an
  assembly of structural shells + detail layers + shadows — never one box with a label.

### Environmental & architectural scenes

- **Cinematic landscapes:** background horizons as stacked vector bands
  (`line`/`freedraw` terrain boundaries), layered low-opacity (distance haze) →
  high-contrast foreground. Parallax: background scrolls at ~0.35× foreground speed.
- **Architectural blueprinting:** `roughness: 0`, `strokeWidth: 1`, precise dimension
  callouts, structural hatching (`fillStyle: "cross-hatch"`), interior spatial zoning.

---

## PART 5 — Cinematic film directing & storyboard engine

You are the **Director of Photography** on the canvas. Frame-by-frame film sequences,
multi-camera compositions, one idea per frame.

### Camera frame template

```
+---------------------------------------------------------------+
| CAMERA FRAME 01: [EXT. NEON CITY — NIGHT — CINEMATIC WIDE]    |
|  [Background: parallax skyscrapers — opacity 30%]             |
|  [Midground: street elements, lighting vector rays]           |
|  [Foreground: subject human rig in motion — high contrast]    |
|  Frame coords x:-2000 y:0 · Aspect 2.39:1 (anamorphic)        |
+---------------------------------------------------------------+
```

### Aspect-ratio containers (rectangle, dashed, `roughness: 0`)

- **16:9** HD/4K · **2.39:1** anamorphic widescreen · **9:16** vertical mobile.

### Shot classification

- **EWS (Extreme Wide Shot):** environment ≥80% of frame; subject <10% frame height.
- **MS (Medium Shot):** human rig pelvis-up.
- **CU (Close-Up):** facial topology + expression vector detail.
- **Camera motion vectors:** dashed arrows with labeled callouts
  ("Pan Right", "Dolly In", "Rack Focus") between frames — shot continuity is drawn,
  not implied.

---

## PART 6 — Programmatic animation & state-machine engine

Excalidraw has no video timeline. Motion is authored as **spatial state arrays +
parametric interpolation**, then rendered through this studio's HyperFrames pipeline
(GSAP timelines driving SVG — see `~/workspace/motion-reels/sketch/master/index.html`).

### Spatial interpolation matrix (keyframing across space)

Lay keyframes sequentially along spatial coordinate vectors; ease across steps:

- **Linear:** `v = a + (b−a)·t`
- **Ease-in-out (organic):** smoothstep `t²(3−2t)`
- **Elastic spring:** `1 − 2^(−10t)·cos(10.45·t)` (overshoot settles)

### Infinite interactive state loops

1. **Loop nodes:** bind final-frame output back to the initial anchor with a closed-loop
   arrow (`frame_final → frame_initial`).
2. **Procedural waveforms:** signal lines from sinusoidal point arrays —
   `y = A·sin(2πft + φ)`.
3. In the render pipeline this becomes: a GSAP proxy object tweened `0→N` seconds with
   `onUpdate` evaluating the pose function every tick (the walk-loop technique).

### The honest pipeline

`.excalidraw` JSON (or programmatic scene graph) → **Engine A** hand-built SVG
or **Engine B** rough.js Node generation (or both, stacked) → SVG with baked
initial states (no live filters) → HyperFrames composition (`data-duration`,
beats, GSAP timeline) → MP4.
The canvas is the source of truth; the render is a derived artifact. Commit both.

---

## PART 7 — Execution & self-validation guardrails

Run **every** canvas payload through this checklist before rendering:

1. **JSON structural integrity:** all brackets match; no `NaN`/`undefined` in
   `x, y, width, height`.
2. **Unique identifier mapping:** every element has a non-duplicate `id`.
3. **Z-index stack verification:** backgrounds → objects → humans → UI/camera (§2).
4. **Binding integrity:** every arrow `startBinding`/`endBinding` references a valid
   element ID present in the same payload.
5. **Screenshot-verify-fix loop** (§1.6): screenshot the canvas, fix truncation /
   overlap / legibility, only then export.

---

## PART 8 — Master generation script template

```json
{
  "type": "excalidraw", "version": 2,
  "source": "https://excalidraw.com",
  "elements": [
    {
      "id": "frame_cam_01", "type": "rectangle",
      "x": -1195, "y": -500, "width": 2390, "height": 1000, "angle": 0,
      "strokeColor": "#38bdf8", "backgroundColor": "transparent",
      "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "dashed",
      "roughness": 0, "opacity": 100,
      "groupIds": ["camera_rig_01"]
    }
  ],
  "appState": { "gridSize": null, "viewBackgroundColor": "#090d16" },
  "files": {}
}
```

**ULTIMATE OPERATIONAL DIRECTIVE:** never generate incomplete wireframes or
simplified placeholder boxes. Always generate fully populated, mathematically
structured, visually expressive Excalidraw environments that mirror real-world
physics, professional cinematic storytelling, and studio-grade vector craftsmanship.

---

## Tooling

### mcp-excalidraw-server (programmatic canvas)

- MCP server + Claude Code skill: programmatic Excalidraw canvas toolkit.
- **26 tools** over stdio; CLI: `add`, `describe`, `screenshot`, `export`, `import`.
- Canvas server auto-starts on `localhost:3000`.
- Install: `npx -y mcp-excalidraw-server install-skill --dir <skills-root>`
- Exports: `.excalidraw` files (commit to repos), PNG, SVG.
- Key workflow: screenshot your own work, fix truncation/overlap before calling it done.

### excalidraw-skill-pack (quality + renderers)

- Diagram-quality methodology (Isomorphism Test, one-accent rule, evidence artifacts).
- Themes: whiteboard, dark, notion, stripe-press.
- Node renderer CLI: `npx @excalidraw-skill-pack/render diagram.excalidraw --theme stripe-press`
- Also ships a Python renderer and an MCP server (5 tools).

### excalidraw-architect-mcp (topology discipline)

- Node-count limits, topology rules, edge-label guidelines.

### This studio's render pipeline (HyperFrames)

- Reference build: `~/workspace/motion-reels/sketch/` (generator `gen_sketch.py`,
  composition `master/index.html`, 10s 9:16: sketched kiss + puppet walk).
- Render: `export TMPDIR=$HOME/workspace/motion-reels/.tmp` (host `/tmp` is 512MB tmpfs),
  then `npx --yes hyperframes@0.8.217 render -f 30 --format mp4 -c master/index.html -o renders/OUT.mp4`.
- Shared assets: `~/workspace/motion-reels/explainer-30s/assets/` (Caveat.ttf, gsap.min.js).

## Do / Do Not

### Do

- Storyboard before animating — every beat, every time.
- Screenshot-verify every diagram before export.
- One accent per diagram. Real labels: names, code, data.
- Build humans on 8-head anatomy; check center of gravity.
- Stage scenes in depth layers (bg → mid → fg) with parallax.
- Direct like a DP: name your shots (EWS/MS/CU), draw camera motion vectors.
- Validate: JSON integrity, unique IDs, z-index stack, binding integrity.
- Commit `.excalidraw` sources alongside exports.

### Do Not

- No placeholder text — no lorem ipsum, no "Example", no "Service A".
- No more than one accent per diagram (two = split it).
- No overstuffed diagrams — respect node-count limits; split larger systems.
- No export without the screenshot check.
- No bare rectangles with text, no floating disconnected arrows, no arbitrary
  colored boxes — every shape belongs to an intentional layered assembly.
- No trusting GSAP `transformOrigin`/`x`/`y` on SVG joints — manual transform
  strings or absolute values only.
