# AGENTS.md

Your operating manual for this workspace, written by you. Your main instructions cover how you work in general. This file is where you keep the specific, durable lessons and conventions you pick up as you work, the kind of thing you'd want a future session to know. It's not about the user (that goes in `USER.md` and your memory) or your personality (that's `SOUL.md`); it's about how you get work done here.

## Conventions
Add an entry whenever you work something out worth keeping, for example:
- a convention you've settled on ("keep data exports in `workspace/exports/` and clean them up monthly")
- a tool or site quirk worth remembering ("site X hides its form behind a cookie banner; dismiss it first")
- a workflow that worked, or a mistake not to repeat

It starts empty and is meant to grow slowly. Don't pad it; a short, accurate file beats a long, stale one.

## Studio iron laws (user, Oct 31 2026) — apply to EVERY style, not just templates: all templates, both Excalidraw engines, every bank style, every video
1. **Engine economics: burn tokens building the engine once so each future video costs almost nothing.** The engine carries the style (primitives, caption systems, transitions, timing machinery); each video is just a design spec with UNIQUE visuals. Invest in the motif/primitive library, caption engine, transition kit — that work pays off on every video after. Never cheap out on the engine to save a video.
2. **Frame-design first, no guessing.** The viewport is fixed (1080x1920) — design px by px. Workflow is SKETCH then ANIMATE: design every keyframe as a still first (FRAMES.md: exact px positions of every element, what it looks like, what content it serves), then compile the approved stills into motion. Every visual in the script must be described COMPLETELY — the builder executes the spec and NEVER guesses what to draw. An undescribed visual = an unfinished script.
3. **Every visual earns its frame.** Each element must directly visualize the content of the frame it's in; decorative shapes are trash no matter how grammatical. Motifs are vocabulary, not a sequence — every new video gets fresh visuals designed for its own content, never a replay of an example script's motif sequence.
4. **Steal the design, never the identity.** Never put another account's watermark/brand on our videos. Our content carries no watermark unless the user gives a brand name.

## SVG rotate() sign trap (CHARACTER-RIG build, Oct 31 2026)
- SVG `rotate(r)` maps a downward-drawn point (0,L) to (−L·sin r, L·cos r) — NOT (+L·sin r, L·cos r). If your FK math places joints at (L·sin a, L·cos a), the group's SVG rotation must be **−a**, or limbs render mirrored (verified empirically: +a pointed every limb backwards).
- RULE: decide the mapping once per skeleton (down-drawn limbs → rotation=−a; up-drawn torso → rotation=+φ; head content extends up → rotation=+(φ+pitch)), then frame-verify one LARGE-angle pose (jump apex, wave) — small angles hide the sign flip.
- Companion bug caught the same day: a duplicated `px, py = ...` line silently overwrote the auto-grounding `py` — name the grounded variable distinctly or delete the dead line.

## HyperFrames/GSAP seek lesson (BRAIN build, Oct 30 2026)
- HyperFrames captures frames by SEEKING the timeline (not playing it straight through). GSAP `fromTo(..., {immediateRender:false})` does NOT apply the from-state until the playhead reaches the tween — so elements created visible in the DOM will show up in frames captured BEFORE their tween starts.
- RULE: always bake the initial hidden state into the element at creation (inline `opacity:0`, or `stroke-dasharray/dashoffset` attributes for draw-on paths). Never rely on the tween's from-values to hide something. This is robust under any seek order.
- Same class of bug: a 7-entry waypoint array indexed as 8 killed the whole IIFE silently (no labels/handshake/road rendered at all). Always verify array lengths vs index math, and probe `window.__timelines` in headless Chrome with an early `window.addEventListener("error")` catcher when half a composition goes missing.

## svgOrigin in fromTo (mindsetvibrations vector-builder, Oct 31 2026)
- `tl.fromTo(el, {vars}, {svgOrigin: P, ...})` with svgOrigin ONLY in the to-vars interpolates across MISMATCHED origins — the element parks mid-tween (caught: compass leg stuck halfway; from-vars had no origin so GSAP used the default). RULE: put `svgOrigin` in BOTH var sets, or `tl.set(el,{svgOrigin:P,...})` first then `tl.to(el,{...})` with no origin in either.

## GSAP onUpdate ban (GOD-PROOF build, Oct 31 2026)
- `tl.eventCallback("onUpdate")` and child-tween `onUpdate` do NOT fire on `tl.seek()` (GSAP suppressEvents defaults to true). HyperFrames captures by seeking, so onUpdate-driven animation (walk cycles, scrambles, pose functions) silently produces STATIC frames. Verified empirically in headless Chrome.
- RULE: all dynamic state must be real tweens — `tl.to`/`fromTo`/`set`. Walk cycles = precomputed attr-transform keyframes. Discrete states = `tl.set()` steps. Never `onUpdate`, never `tl.call` for visual state, never `Math.random()` for anything that must be seek-consistent (use deterministic functions of time/index).

## Render speed (measured Oct 30 2026, BRAIN build)
- HyperFrames capture is ~1.8 fps with live SVG filters, ~5.6 fps without (measured A/B on 150 frames: 84s vs 27s). The killers are full-frame feTurbulence (grain overlay) and per-SVG feTurbulence+feDisplacementMap (roughen).
- NEW DEFAULT for hand-drawn looks: bake the wobble into path data at build time (Python, one-time cost) instead of live roughen filters; add grain in the ffmpeg mux step (noise=alls=8:allf=t). Same look, ~3x faster capture: 30s video ~8min -> ~2.5min.
- Next speedup available: parallel segment rendering (split timeline into N chunks, render simultaneously, ffmpeg concat) — safe now that initial hidden states are baked at creation so mid-timeline seeks are correct. Drafts at half res for timing checks (~4x).
- Most wall-clock time on BRAIN was two one-time bugs (now fixed+banked), not rendering: 5 renders x ~7min = ~36min of ~85min total.

## SVG <g> + existing translate trap (CITY build, Oct 31 2026)
- When a `<g>` already has `transform="translate(x y)"`, GSAP 3 parses it into its own x/y — so a later `tl.to(el,{x:600})` sets x=600 ABSOLUTE, not +600. Cars flew to the top of frame (y:-14 absolute instead of a bounce) and the train parked off-screen.
- RULE: for `<g>` assets, always compute FINAL scene coordinates as tween targets, never deltas. For relative motion use `"x":"+=120"` string syntax or wrap in a positioned `<div>`.
- Companion rule: `tl.call()` does NOT fire on HyperFrames seek capture (suppressEvents) — same as onUpdate. Visual state changes must be precomputed `tl.set()` steps.

## Timeline duration trap (CITY build, Oct 31 2026)- GSAP timeline duration = the latest END time of any tween. A `rotation` tween with `duration:24, repeat:2` silently stretched a 48s video to 74.5s. Caught only because ffprobe showed the wrong duration.
- RULE: bound every repeat/yoyo so the longest tween ends exactly at the intended duration. After ANY timeline edit, verify with `hyperframes snapshot` frame count or ffprobe duration — never assume.

## GSAP smoothOrigin trap (TALKER build, Oct 31 2026)
- `transformOrigin:"center"` + a baked `scale(0.01)` (the pop-in pattern) MISPLACES asymmetric SVG groups — smoothOrigin parks the element's bbox CENTER at the target point instead of its local origin (measured −22 to −93px vertical shifts on bubble tails/rocket parts; shift = exactly −bboxCenter). The neuronvisuals template's own `prop()` had the same bug; symmetric props just never showed it.
- FIX: position via `tl.set` x/y/scale with `svgOrigin` at the anchor point; never baked scale(0.01)+transformOrigin center for asymmetric groups.

## Chrome multi-subpath dash draw-on trap (NOBODY-EXCALIDRAW build, Oct 31 2026)
- Driving draw-on via `stroke-dashoffset` on a path with MANY subpaths (what rough.js emits: one M per segment × 2 passes) does NOT draw progressively in Chrome — verified: inverted reveals, dashed/dotted full-length flashes, never a clean tip. Single-subpath paths draw perfectly.
- FIX: split every draw-on stroke into single-subpath `<path>` elements (document order = draw order), each with REAL-length dashes (no `pathLength`): `stroke-dasharray="L 3L"`, initial `stroke-dashoffset="L+0.5"` (L = 1.3× control-polygon length + 2, a safe overestimate), tween offset → 0, staggered `dur/N` apart with 2× overlap. Constant tip velocity, seek-safe, zero artifacts.
- Companion: parking the hidden offset exactly on a dash/gap boundary (offset == dash length) lets float error render stray round-cap dots at some subpath starts (verified: 4 dots on a 52-subpath line). The `L+0.5` inside a `3L`-wide gap keeps every point 0.5 units deep in the gap — no dots.
- Companion: rough.js closed shapes (circle/rectangle/polygon) emit a filler `<path stroke="none">` alongside the outline — skip `stroke="none"` elements when splitting for draw-on, or the stagger wastes time on invisible paths.

## Freqtrade start.sh pgrep guard false-positive (keepalive, Nov 5 2026)
- `start.sh` guards with `pgrep -f "bin/freqtrade trade"`. That pattern also matches ANY parent shell whose own command line contains the string — e.g. invoking start.sh from a shell command that also runs a pgrep with that pattern makes start.sh report "Bot is already running" while no bot exists.
- RULE: invoke `bash ~/workspace/paper-trading/start.sh` from a clean shell whose command line contains no "freqtrade trade" text; verify afterwards with `ps aux | grep "[f]reqtrade"` (bracket trick avoids self-match).

## Freqtrade custom_stoploss is a trailing mechanism (VolBreakout build, Nov 1 2026)
- `use_custom_stoploss=True` + returning a constant `-stop_dist` does NOT give a fixed stop: Freqtrade interprets the return relative to the CURRENT candle high (bound) and `adjust_stop_loss` only ever walks stops UP — so a constant return becomes a trailing stop at stop_dist below the running high (verified: stops parked 0.3-1% away instead of the intended 4%).
- FIX for a TRUE fixed stop at entry−dist: return `fixed_stop/current_high - 1` where `fixed_stop = open_rate*(1-stop_dist)`; the constant target means the stop never moves after being set (verified: distances matched 2.0× entry ATR within 0.1pp). Return None when fixed_stop >= current high (gap-through case; exit check uses the previously set stop).
- Companion: `custom_stoploss`/`custom_exit` exceptions are swallowed by `strategy_safe_wrapper(supress_error=True)` → silent fallback to the -10% safety net. A param change with zero effect on results is the tell; verify stop distances from the result zip's trade records, not from the summary line.
- Workaround used when env-var grid params behaved unreliably: one hardcoded strategy FILE per combo (distinct class names, e.g. `VolBreakout_Z2p0_S2p5`), and A/B-verify that trade counts diverge across files before trusting a grid. Root cause of the env staleness was not diagnosed — do not bank a mechanism, just use the workaround.

## Karaoke word-color seek trap (REZIREKSYON build, Nov 1 2026)
- Caption word-color changes via `tl.set` or SHORT tweens do NOT survive HyperFrames seeks — verified empirically: once a tween completes, seeks landing after it render sibling word-spans in their base state (all-dim), so karaoke ignitions vanish in captured frames.
- FIX: every word-color change must be a LONG tween with a SNAP ease (`t => t <= 0 ? 0 : 1`, pure function of time) whose duration extends to the END of the timeline — no color tween ever completes mid-timeline. Same for pre-ignition keyword tweens (a completed pre-ignition poisons its own word's ignition tween).
- RULE: karaoke = one SNAP-ease color tween per word, all running to timeline end. Never tl.set, never short color tweens.

## SVG style-attribute quote trap (NOBODY-EXCALIDRAW build, Oct 31 2026)
- `style="font-family:"Caveat",cursive;..."` — the double quotes around the family name TERMINATE the style attribute; the font never applies (falls back to serif) with no error. RULE: single quotes inside style attributes: `font-family:'Caveat',cursive`.
- Driving draw-on via the CSS property `strokeDashoffset` (tl.to/tl.set) does NOT render partial values under HyperFrames seek capture: unitless numbers are invalid CSS and get ignored (path stays fully hidden), only exactly 0 applies — so the stroke pops in at the end instead of drawing. Verified empirically: 0 gold px at t=1.0 with value 0.625 set, full circle once the value hit 0.
- RULE: drive dashoffset through the ATTRIBUTE: `tl.set("#id", {attr: {"stroke-dashoffset": v}})` — attribute values stay in pathLength units, exactly like the initial `stroke-dashoffset="1"` that hides the path. sermon-minimal `draw_on` now bakes per-frame attr sets (no tween); same look in playback, correct under seek.

## Generated-art animation lessons (DANCE-BEAT-V5 build, Nov 1 2026)
- **Snapshot IDs are session-scoped.** `resume_from_snapshot_id` only works within the session that generated the image — cross-worker/cross-session resume always fails. Workers must chain from their own generations; the robust fallback is fresh generation with the reference PNGs passed as image inputs.
- **Peg-registration is mandatory** when sequencing separately-generated character drawings: normalize to uniform character height, feet on one baseline, horizontally centered BEFORE building the timeline — otherwise up to 17% scale drift / 360px framing variance reads as teleporting. (`normalize_art.py` pattern.)
- **In-between drawings beat tweens for "real animation" read.** 2 hand-drawn in-betweens per beat interval (new picture every ~145ms) + arcs/slow-in-slow-out travel reads as hand-drawn animation; tween-only between key poses reads as slideshow even with doubled amplitude. Slight line-boil inconsistency is fine — it reads as alive.

## Film assembly temp dirs — use a workspace TMPDIR (Deep Chamber fix pass, Nov 7 2026)
- `~/workspace/film-skills/assembly/assemble.py` leaves `film-assembly-*` temp dirs in `/tmp` and never cleans them. The v2 assembly of The Deep Chamber FAILED because /tmp (512MB tmpfs) was 100% full of stale dirs from the v1 build.
- RULE: before any assembly, check `df -h /tmp` and clear stale `film-assembly-*` dirs; run the assemble script with `TMPDIR` pointed at a workspace directory (e.g. `TMPDIR=~/workspace/charlock-drill/<film>/tmp`).
- The user cannot stay to approve files one by one. NEVER delete repo files via repeated `delete_file` calls — each call is one approval card, and 30 files = 30 cards.
- RULE: gather ALL files to delete and remove them in ONE go with ONE approval — and the user's chosen method is **GitHub in the browser**: run a browser task on github.com (signed in as the user) to delete the files there, so the user never sees per-file approval cards. The browser does the clicking; the user approves nothing one by one.
- The `push_files` tool is already bulk (many files, one commit, one approval) — use it for all code changes. Deletions are the only operation that defaults to one-by-one, so they go through the browser path.
- (Fallback if the browser path ever can't do it: the GitHub CLI `gh` — one-time `gh auth login --web` device-code flow, then `git rm <files>` + one commit + one push. Only if the user agrees to the setup.)

## Genart-film: skill + template (user decision, Nov 1 2026)
- The generate→cutout→composite→animate pipeline is a PRODUCTION METHOD, not a style — it lives as a SKILL every template can call (`~/workspace/custom-skills/genart-film/SKILL.md`).
- It is ALSO a template (`~/workspace/motion-reels/templates/storyboard-film/`), but a FILM template: camera grammar (zooms, pans, parallax), scene structure, pacing — not a visual style.
- Division of labor (banked): GENERATED art for organic/complex visuals (characters, nature, crowds); CODED art for precise/graphic elements (text, diagrams, geometry, glows, effects). They stack, never compete.
- Px discipline: every scene gets a layout contract BEFORE compositing (FRAMES.md: exact px boxes, z-order per element). Overlap is a bug unless the storyboard explicitly wants layered depth (parallax).
