# Motion design — local render family

**Date:** 2026-12-01. **Status:** vendored, wired, proven (cutout supply
chain + sermon-minimal build; HyperFrames render proof in
`motion-design-proof/` — see §7).

The user's own motion-design studio system (built Oct–Nov 2026), supplied
as `motion-design-engine.zip` (9.6 MB) + `motion-design-tools.zip` and
vendored into this repo as a **local render family** — HTML+GSAP
compositions built from a script + word timings and rendered to MP4 by
HyperFrames. No AI video model, no key, no per-second charge: the render
happens on the machine that runs the backend.

**Architecture (user, 2026-12-01 09:33 EST): AI generation STILL supplies
the template visuals.** The motion templates are the render/animation
layer, not a replacement for AI generation. When a template needs visuals,
AI generation provides them — the genart-film flow: generate an image,
remove its background (rembg/u2net), composite it, animate it as a cutout
inside the template. Motion templates are the render layer; AI is the
visual supply layer. See §4 for the wired supply chain.

## 1. Where it lives

```
motion-design/                     # vendored package (zip layout preserved)
  README-PACKAGE.md                # the package's own readme
  AGENTS-studio-rules.md           # studio iron laws + verified bug rules
  engine/
    test-reel/                     # HyperFrames scaffold project
    excalidraw-full/               # rough.js draw-on engine
    _shared/                       # Poppins + Silkscreen fonts, gsap.min.js
  templates/                       # 12 templates (see §2); route-3d +
                                   # route_3d dirs stay on disk as archived
                                   # motif source, and sermon-minimal +
                                   # mono-line stay on disk as archived
                                   # source for the merged
                                   # mindsetvibrations template
                                   # (NOT templates — see §2)
  template-map/                    # user's TEMPLATE_MAP.md (Dec 2026,
                                   # AUTHORITATIVE per-template skill map)
                                   # + its 10 real-frame thumbnails +
                                   # contact-sheet.png
  skills/                          # 26 playbook skills + STUDIO.md +
                                   # route-3d-motifs entry (27 indexed)
  design-bank/                     # DESIGN_BANK.md, RECIPES.md, 61 reel notes
  tools/                           # toolchain scripts (from tools zip)
    TOOLS.md  transcribe.py  loudnorm.sh  setup.sh
    requirements.txt  requirements-full.txt  kokoro/
```

Vendored with `rsync` from the supplied zips; file list verified identical
to the zip contents modulo the exclusions below.

**Excluded, and why:**

| Excluded | Why |
|---|---|
| `engine/*/​.hyperframes/` (19 files: `video-state.json`, `render-outputs.json`, `artifacts/checks/*`, locks) | Tool state — render snapshots/checks from the studio's machine, not source. Regenerated on render. |
| `__pycache__`, `node_modules`, rendered MP4s | None present in the zips; excluded by policy, not by find. |

Original zips kept at `~/workspace/user/files/motion-design-engine.zip`
and `motion-design-tools.zip`. Nothing in `motion-design/` is edited by the
system at runtime: builds stage work copies outside the vendored tree
(`backend/video_pipeline/motion_design.py: build_motion_template_html`).

**Known layout quirk:** the shipped `script_example.py` files pass
`assets_dir="../../_shared"`, but in the vendored layout the shared dir
lives at `motion-design/engine/_shared/` — there is no `_shared/` at the
package root. The render path works around it by staging a work copy with
`_shared/` copied to `out_dir/_shared` so the shipped path resolves. The
vendored files are never edited. (If the user re-zips with `_shared/` at
the root, the workaround still works — the staged copy wins.)

## 2. Inventory — 12 templates, 27 skill entries

`backend/video_pipeline/motion_design.py` is the inventory + render entry
point (`list_motion_templates()` / `get_motion_template()` /
`list_motion_skills()` / `render_motion_template()`), exposed read-only at
`GET /templates/motion` and `GET /templates/motion/{key}`. The inventory
is mapping-driven: `TEMPLATE_SKILLS` is the source of truth for what
counts as a template, so a directory under `templates/` with no mapping
entry is not inventoried.

| Key | Kind | What it renders |
|---|---|---|
| `mindsetvibrations` | template | Gold vector line-art diagrams on black ("millionaire mindset") — the merged line-art masterpiece: gold diagrams, karaoke with keyword ignition, quiet poetic stillness (see below) |
| `neuronvisuals` | template | Silent split-duet morality plays, clay mannequins, pixel type |
| `she-explained` | template | Neon-anatomy explainer, pink/periwinkle line-art, stat badges |
| `colored-pencil` | template | Colored-pencil illustrations on paper, title top, one caption line |
| `stick-toon` | template | Caption-driven cartoon gags, stick figures, emoji faces |
| `big-number` | template | Data-punch: one GIANT count-up number, graph drawing beneath |
| `explode-view` | template | Dark-premium exploded-view product video, layers separate |
| `storyboard-film` | film | Camera grammar (shots, moves, pacing) — NOT a visual style; no `script_example.py`, no standalone render |
| `paint-mv` | template | Hand-painted watercolor music videos: beat grid, boiling lines, karaoke bar, brush wipes — proven by \"Paper Boats\" (24s) |
| `product-video` | template | Cinematic product videos from real screenshots (Shotcraft): one shot = one effect, then HOLD — proven by the Domino lobby promo (16s) |
| `vox-explainer` | template | Paper-collage documentary explainers, VO-first master clock — proven by \"Why 28 tiles\" (33s, −16 LUFS) |
| `raw_footage_topic_video` | template | Comparison videos from real raw footage — a pipeline template (ffmpeg EDL, no HyperFrames comp); proven by \"A street, 120 years apart\" (12s) |

11 templates ship a runnable `script_example.py`. Skills: 27 indexed
entries — 26 playbooks + `STUDIO.md` (pipeline map: script → visual
script → storyboard → type → motion → character/object → edit → grade →
captions → audio → publish) + the `route-3d-motifs` motifs entry.
Linked from `docs/VIDEO-SKILLS.md` (§ Motion-design skills).

**`route-3d` / `route_3d` — DELETED as templates (user decision
2026-12-03 02:46 EST).** Both keys were removed from `TEMPLATE_SKILLS`;
the inventory skips both directories, `GET /templates/motion` no longer
lists them, and `get_motion_template("route-3d")` 404s; the
`route-3d.jpg` thumbnail was deleted. The directories stay on disk as
archived motif source — do NOT delete them — and the motif vocabulary
lives on as a skills-index entry, `motion-design/skills/
route-3d-motifs/SKILL.md`, pointing at `motion-design/templates/
route_3d/motifs.py`, so any template can list it among its skills. The
vendored template map (`motion-design/template-map/`) still contains
route-3d's thumbnail as the user supplied it; that is the archived map,
not a live template.

**`sermon-minimal` / `mono-line` — MERGED into `mindsetvibrations`
(user decision 2026-12-03 03:04 EST, simplified 2026-12-03 03:11 EST:
no mode machinery — just merge them together).** The three draw-on
line-art siblings are ONE template now: `mindsetvibrations` stays as
the flagship name and look (glowing textured gold strokes, real
diagrams, karaoke with the keyword lighting up), with the best of the
other two folded in — `sermon-minimal`'s karaoke engine (thin clean
gold lines + karaoke; its frame was mostly empty black and it never
carried a video alone, but its karaoke engine earned its place as a
layer) and `mono-line`'s quiet poetic stillness (weakest of the three;
its example frame is one white ellipse and two dots, no voice, no
karaoke). Both keys were removed from `TEMPLATE_SKILLS`, so
`GET /templates/motion` no longer lists them, `get_motion_template`
raises for both, and their thumbnails (`sermon-minimal.jpg`,
`mono-line.jpg`) were deleted. The directories stay on disk as archived
source — do NOT delete them. Their map frames stay vendored as
reference images for the merged template
(`motion-design/template-map/thumbnails/sermon-minimal.png` and
`mono-line.png` — see §8). Counts: 12 − 2 (route-3d) − 2 (merge) =
**8 templates**, + 4 new templates built in the template-map round
(`paint-mv`, `product-video`, `vox-explainer`,
`raw_footage_topic_video` — each with a real rendered proof in
`motion-template-map-proof/<key>/`) = **12 templates**.

## 3. Two render families — do not confuse them

| | AI-video prompts (`video_templates.py`) | Motion templates (`motion_design.py`) |
|---|---|---|
| What it is | Prompt text for an external video model (fal/Wan/…) | Python engines building HTML+GSAP comps, rendered locally by HyperFrames |
| Visuals come from | The video model, from the prompt | AI generation (see §4) + coded SVG + templates' own motif builders |
| Audio | None from the model (visuals-only rule); our Kokoro narration muxed on | Our Kokoro narration muxed on; studio masters to −16 LUFS |
| Captions | ASS burn-in from Whisper timings (our caption layer) | Karaoke word-color inside the GSAP timeline (seek-safe SNAP tweens) |
| Cost | Per-second model pricing | CPU time only |
| Needs | Engine choice + key + credits | Node + HyperFrames + ffmpeg (see §6) |

They stack: an AI-video clip can be staged as a visual input to a motion
template (§4), and a motion render can be cut into shorts by the existing
long→short pipeline. Neither replaces the other.

## 4. Visual supply chain — AI visual → cutout → motion template

The genart-film flow, wired as code (not just a doc):

```
AI image (generate) ──> rembg / u2net ──> RGBA cutout PNG ──> staged into
the template build's assets/ ──> template script animates it as a cutout
AI video clip ──> ffprobe validation ──> staged as-is into assets/
```

- `prepare_cutout(image_path, out_path)` — `backend/video_pipeline/
  motion_design.py`. Always `new_session("u2net")`; plain `remove()`
  defaults to bria-rmbg (~1 GB) and OOM-kills small machines (studio
  rule). First use downloads the u2net model (~176 MB) to the rembg
  cache — a network fetch, reported, not silent. Raises a clear
  `MotionDesignPrereqError` when rembg is not installed.
- `stage_visuals(visuals, assets_dir)` — maps asset names to
  `{"path", "kind"}` with kind `cutout` / `image` / `video`; validates
  (video via ffprobe: must have a video stream) and stages into the
  build dir. Asset names must be plain filenames.
- `render_motion_template(key, out_dir, visuals={...})` — builds the
  template example, stages visuals into `example_build/assets/`, then
  renders. **Honest limit:** the shipped example scripts do not consume
  staged visuals yet (their visuals are baked in) — staged assets are
  available by name to custom template scripts, which is the next step
  (a script author references `assets/<name>.png` in their own
  `script_myvideo.py`). The staging path itself is proven (§7).

**Proven 2026-12-01:** an AI-generated red alarm clock on white
(`motion-design-proof/media-generation-cutout-source-clock-0-*.webp`)
→ u2net cutout `motion-design-proof/cutout/clock.png` (1920×1280 RGBA,
1,757,045 transparent pixels, ~71% of frame) → composited on black and
viewed: clean edges, clock intact. The same cutout + a 10.0 s AI-video
clip were staged into a sermon-minimal build via `render_motion_template`
(`example_build/assets/clock.png`, `assets/ref_clip.mp4`).

## 5. How a video is made with this system

The studio flow (`README-PACKAGE.md` § How a video is made, `skills/
STUDIO.md` pipeline map):

1. **Brief** — topic, duration, verbatim voiceover text, beat structure.
2. **FRAMES.md** — every keyframe designed as a still first (exact px
   positions, what moves). Sketch, then animate. The builder never
   guesses a visual.
3. **Build** — pick/stack templates, write the script against the
   template engine; generated images (backgrounds removed) animate as
   cutouts; excalidraw draws on live; captions are one line, synced to
   the real word timings.
4. **Render** — HyperFrames → MP4 (1080×1920, 30 fps), audio mastered
   to −16 LUFS.
5. **QC** — frames pulled from the FINAL mp4 and checked (captions,
   cutouts, motion) before delivery.

Iron laws (`AGENTS-studio-rules.md`, user 2026-10-31, apply to EVERY
video): engine economics (build the engine once, each video costs almost
nothing); frame-design first, no guessing; every visual earns its frame
(motifs are vocabulary, not a sequence); steal the design, never the
identity (no other account's watermark/brand).

Seek-safety rules that matter for anyone editing a template: bake initial
hidden states at creation (HyperFrames captures by seeking; GSAP
`fromTo` + `immediateRender:false` hides nothing before its tween);
karaoke word-color = one SNAP-ease tween per word running to timeline
end (short tweens / `tl.set` lose their color on seek); never `onUpdate`,
`tl.call`, or `Math.random()` for visual state; draw-on strokes split
into single-subpath paths with real-length dashes.

## 6. Local AND online — what each mode needs

Everything is wired with repo-relative paths only: the module locates the
package from its own file (`Path(__file__).parents[2]`), render work dirs
are caller-chosen, and `tmpdir` defaults to `out_dir/.tmp` — never `/tmp`
(512 MB tmpfs on this VM) and never a hardcoded home path. Kokoro is
reached via `config.settings.kokoro_base_url` (or `KOKORO_BASE_URL`).

| Need | Local (this VM, no-Docker) | Online (Docker deployment) |
|---|---|---|
| ffmpeg 8.1.2 | Present at /usr/bin/ffmpeg | **Declared:** `backend/Dockerfile` installs ffmpeg via apt (it was previously only on dev machines, not in the image) |
| Node + HyperFrames 0.8.217 | Node v24.22.1 present; HyperFrames fetched on demand via `npx --yes hyperframes@0.8.217` (first render = npm download) | **Declared:** `backend/Dockerfile` installs Node 22 LTS via NodeSource (Debian bookworm's apt nodejs is 18, too old) + copies `motion-design/` into the image |
| rembg / u2net | Installed in the repo venv (`rembg==2.0.86`); u2net model downloaded to `~/.rembg` (168 MB) on first use | **Declared:** `rembg==2.0.86` added to `backend/requirements.txt`; Dockerfile pre-downloads the u2net model best-effort (runs once rembg is in the lock — see below) |
| TMPDIR / work disk | `out_dir/.tmp` under the caller's out dir | Render `out_dir` must be a writable volume (`/app/media`); do not point it at container `/tmp` |
| Kokoro narration | Service at 127.0.0.1:8880 | Same service, via `kokoro_base_url` (existing deployment) |
| Whisper timings | Repo venv faster-whisper 1.2.1, `tiny` model cached | Same package; `small` model downloads on first use if requested |

**Before the next deploy, refresh the lock:** `rembg` is in
`backend/requirements.txt` but the deployed image installs from
`backend/requirements.lock`, which does not have it yet. Refresh with the
documented command (`docs/DEPLOYMENT.md`): `uv pip compile
backend/requirements.txt --python-version 3.12 --universal --no-annotate
-o backend/requirements.lock`, then rebuild. Until then the Dockerfile's
u2net pre-download step prints a warning and continues, and the cutout
step online raises a clear "rembg is not installed" error instead of
failing silently.

**Dockerfile change is untested here:** there is no Docker on this VM, so
the `backend/Dockerfile` edits (node install, ffmpeg, `COPY
motion-design`, u2net pre-download) have not been built. Verify with
`docker build` / `scripts/verify-release.py` on a Docker host before
relying on them (see `docs/DEPLOYMENT.md`).

**Only-local notes (explicit):** the sermon-minimal HyperFrames render
proof (§7) is local evidence — it proves the words/code render on this
VM, not that the deployed image renders (that needs the Docker build
above). The `motion-design-proof/` MP4s are proof artifacts, not
shipped content.

## 7. Proof

- **Inventory + build + thumbnails (suite, real):** `backend/tests/
  test_motion_design.py` — 60 tests: 8-template inventory (short
  display names pinned), 27 skill entries, the 18-stage pipeline and
  the map's per-template Uses, resolver, prereq errors,
  mindsetvibrations example build producing a 292 KB `index.html`
  (GSAP + Poppins + `window.__timelines`), routes, and the thumbnail
  route (200 + real 540×960 JPEG per renderable template, 404
  otherwise; `route-3d` / `route_3d` 404 as deleted templates,
  `sermon-minimal` / `mono-line` 404 as merged templates).
  The vendored tree is never written to by a build (asserted).
- **Cutout supply chain (real, viewed):** §4 — AI clock → u2net cutout
  → black composite viewed clean; cutout + AI-video clip staged into a
  sermon-minimal build's `example_build/assets/`.
- **Sermon-minimal HyperFrames render (real, verified by the
  coordinator and re-checked independently):**
  `motion-design-proof/sermon-minimal.mp4` — 39.00 s, 1080×1920, 30 fps,
  h264 + AAC, 2.6 MB. Full loop proven: Kokoro service narration
  (`af_heart`, 94 words, 32.55 s) → repo-venv faster-whisper `tiny`
  timings (94 words, 12 segments, word count matched exactly) → template
  build (`index.html` 99 KB, 1353 timeline statements, 13 captions, 7
  scenes) → HyperFrames 0.8.217 render → ffmpeg mux (`-t 39` +
  apad/atrim, no `-shortest`) → loudnorm −16 LUFS. Loudness re-measured
  on the final file: **−16.13 LUFS, −1.48 dBTP** (true peak 0.02 dB over
  the −1.5 ceiling — the AAC re-encode effect TOOLS.md warns about;
  integrated loudness on spec). Frames at 1/10/20/38 s viewed: dots →
  gold circle + label → staircase → docked circle, karaoke words igniting
  on their beats, no black frames. Driver:
  `motion-design-proof/build_sermon.py`, record:
  `motion-design-proof/PROOF.md`. Downloads for this proof: HyperFrames
  0.8.217 via npx (117 MB) + chrome-headless-shell 261 MB; no model
  downloads (tiny + Kokoro already cached), no apt, no second Kokoro,
  `setup.sh` not run. Deviations: `assets_dir` fix (§1); 8 word-label
  normalizations (7 punctuation/case-only; 1 real Whisper mishear,
  spoken "tend" transcribed as "10" — label corrected to ground truth,
  timing kept). Timeline count 1353 vs the 1229 quoted in the template
  README — not investigated; same captions/scenes, different timings.

## 8. Thumbnails — real frames, how they are made

Every motion template card on the Templates page shows a real frame from
that template's own render — never a placeholder, mock, or AI-generated
stand-in. A thumbnail is a 540×960 JPEG at
`backend/video_pipeline/thumbnails/<key>.jpg` (same convention and
directory as the AI-video template thumbnails; keys do not collide).

- **Pipeline:** build the template's shipped example with
  `build_motion_template_html()` (staged copy, vendored tree untouched),
  load the built `index.html` in headless Chromium at a 540×960
  viewport, let the GSAP timeline play in real time, and screenshot at a
  representative timestamp (~40–60% through the composition) — the frame
  is viewed and must show the template's look clearly, not a blank
  opening fade. A full HyperFrames MP4 per template is not needed for a
  thumbnail; the screenshot is a real frame of the same comp. Record:
  `motion-thumbnails-proof/THUMBNAILS.md` (per-template timestamp and
  what the frame shows) with the full-size captured frames under
  `motion-thumbnails-proof/frames/`.
- **sermon-minimal** (while it was a template) reused its proof frame
  (`motion-design-proof/frames/frame_10s.png` — gold circle drawn,
  "THE LAW OF COMPOUNDING") downscaled to 540×960, instead of a second
  render of the same comp. That thumbnail was deleted with the merge
  (§2); the proof frame remains one of the merged template's reference
  images — see the note below.
- **Five thumbnails come from the user's template map** (Dec 3, 2026):
  `colored-pencil`, `mindsetvibrations`, `neuronvisuals`,
  `she-explained`, `stick-toon` use the map's frames (real frames pulled
  from real rendered videos, sources named in the map) instead of the
  earlier headless-Chromium comp screenshots — the map frames show the
  templates' signature systems more clearly (mindsetvibrations' signal
  diagram + karaoke, neuronvisuals' duet mid-action, she-explained's
  top caption + neon line-art, stick-toon's warm palette). The
  `colored-pencil` swap is the important one: the map's frame is from a
  real Dec 3 render of the template's example ("The Morning Paradox");
  the old one was a comp screenshot. The other two (`big-number`,
  `explode-view`) kept the comp screenshots — the map frames were not
  clearly better for them. (`sermon-minimal` and `mono-line` also kept
  comp screenshots while they were templates; their thumbnails were
  deleted with the merge — §2.)
  `colored-pencil`'s placeholder warning still stands (below).
- **Merged template — reference images.** The merged `mindsetvibrations`
  thumbnail stays the flagship frame (`mindsetvibrations.jpg`). The two
  absorbed siblings' strengths are shown by their map frames, vendored
  at `motion-design/template-map/thumbnails/` (do NOT delete these —
  they are reference images for the merged template, not
  live-template thumbnails): `sermon-minimal.png` — thin clean gold
  lines + karaoke ("The Law of Compounding"); `mono-line.png` — quiet
  poetic line-art, one white ellipse and two dots.
- **Four thumbnails come from the new templates' own proof renders**
  (template-map round, Dec 3, 2026): `paint-mv` (\"Paper Boats\",
  24s), `product-video` (Domino lobby promo, 16s), `vox-explainer`
  (\"Why 28 tiles\", 33s), `raw_footage_topic_video` (\"A street, 120
  years apart\", 12s) — each a real frame from its proof render in
  `motion-template-map-proof/<key>/`, downscaled to 540×960.
- **One template has no thumbnail, honestly:** `storyboard-film` is a
  camera-grammar film template with no `script_example.py` — it cannot
  produce a real frame. Its card shows "Thumbnail unavailable — no
  render yet for this template" and
  `GET /templates/motion/storyboard-film/thumbnail` returns 404.
  (`route-3d` is deleted, not thumbnail-less — §2.)
- **Serving:** `GET /templates/motion/<key>/thumbnail` (404 for unknown
  keys and for templates without a rendered thumbnail, never a
  placeholder). `GET /templates/motion` and `GET /templates/motion/{key}`
  include `thumbnail_url` and `thumbnail_exists` per template.
- **Visible where:** Templates page → "Motion templates" tab — all 12
  templates as cards with their real thumbnails, same card style as the
  video templates. The tab count is API-driven
  (`String(motionTemplates.templates.length)` in the Templates page),
  so deleting `route-3d` dropped it from 12 to 10 with no frontend
  change, merging the line-art siblings dropped it from 10 to 8 the
  same way, and adding the 4 new templates raised it from 8 to 12.
  The Studio AI-video picker does NOT list motion
  templates: it feeds the AI-video prompt registry, and a motion key
  would misroute there — a Studio render trigger for this local family
  is a separate build, still open.
- **Tests:** `backend/tests/test_motion_design.py`,
  `MotionThumbnailTests` — 200 + JPEG + 540×960 for every renderable
  template, 404 for unknown keys and for the one without a render
  (`storyboard-film`), list and detail carry `thumbnail_url` /
  `thumbnail_exists`. `sermon-minimal` / `mono-line` 404 as merged
  templates (their thumbnails were deleted); `route-3d` / `route_3d`
  404 as deleted templates.

## 9. Skills per template — wired, not displayed

Every template now carries its skills functionally, not as a label.
The mapping is the user's **TEMPLATE_MAP.md** (vendored at
`motion-design/template-map/TEMPLATE_MAP.md`, Dec 2026) — per-template
"Uses" lists made from each template's own README/code, plus the
18-stage pipeline that wraps every production. Where the map conflicts
with the earlier derived mapping (2026-12-03 ~00:58 EST), the map wins.
Source zip kept at `~/workspace/user/files/template-map.zip`.

**No card display (user decision 2026-12-03):** skills are NOT shown
on the Templates page cards. They live in the inventory
(`backend/video_pipeline/motion_design.py`) and the render path.

**Shared workflow — the 18-stage pipeline, loaded for every render.**
These stage skills wrap every production and are loaded when their
stage comes up, so they live once in `SHARED_WORKFLOW_SKILLS`
(`backend/video_pipeline/motion_design.py`):

| Skill | Stage / job (map's roles) |
|---|---|
| `script-studio` | script, hooks, storyboard — always first |
| `visual-design` | the visual script gate — every visual must earn its frame |
| `typography-design` | type system / tokens every template reads |
| `animation-principles` | motion language, easing and timing choices |
| `motion-reel-design` | the core kinetic-typography + vector animation skill |
| `excalidraw-studio` | the hand-drawn draw-on engine, called when a video needs it |
| `genart-film` | generate → remove background → animate as cutouts, whenever generated art appears |
| `character-design` | 2D characters, expressions, poses |
| `character-3d` | 3D character shots, when a video needs them |
| `object-design` | props and coded objects |
| `vfx-looks` | looks, grain, keyed assets |
| `video-editing` | assembly of footage, animation, overlays |
| `color-grading` | final look / LUT |
| `caption-design` | captions and karaoke |
| `studio-audio` | voiceover, SFX, mix and master (−16 LUFS) |
| `motion-taste` | the motion taste bar for any video |
| `stop-scroll` | hook/retention grammar for every reel's opening |
| `final_cut_verification` | frame-check the FINAL cut before anything is delivered |

**Per-template skills** (`TEMPLATE_SKILLS`, resolved by
`skills_for_template(key)`; `GET /templates/motion` returns each
template's own skills plus `shared_workflow_skills` once at the top).
The "Uses" lists name the skills that own each template's signature
systems — the rest are pipeline stages, loaded anyway. The two lists
may overlap (a signature skill is often also a pipeline stage);
`load_template_skill_playbooks` dedupes by skill key so nothing loads
twice. For the 8 map-era templates every own skill is also a pipeline
stage, so their deduped per-template group is empty and the render is
governed by the 18 shared playbooks + `STUDIO.md`. The 4 new templates
each carry one own skill that is NOT a pipeline stage (their own skill:
`paint-mv`, `product-video`, `vox-explainer`,
`raw_footage_topic_video`), so their deduped per-template group holds
exactly that one skill.

| Template | Own skills (map Uses + draw-on family) |
|---|---|
| big-number | motion-reel-design, typography-design |
| mindsetvibrations | motion-reel-design (its vector mode), visual-design, caption-design (karaoke — from sermon-minimal), animation-principles (draw-on easing — from sermon-minimal), excalidraw-studio |
| neuronvisuals | animation-principles, visual-design, character-design (the SVG figures) |
| she-explained | caption-design, studio-audio (the VO + bed rules), animation-principles, visual-design |
| colored-pencil | genart-film (wired; the generated illustrations), caption-design, excalidraw-studio |
| stick-toon | genart-film (wired; the character sprite sheets are generated, then cut out), character-design (expression/pose system), caption-design |
| explode-view | object-design (the coded product assemblies), motion-reel-design |
| storyboard-film | genart-film (wired; its own README: "the LOOK comes from the art — call the genart-film skill") |
| paint-mv | paint-mv (beat-grid watercolor pipeline), script-studio, caption-design (karaoke bar) |
| product-video | product-video (Shotcraft: real screenshots as footage), typography-design (design-spec tokens) |
| vox-explainer | vox-explainer (VO-first paper-collage pipeline), script-studio, studio-audio, caption-design, genart-film (wired; collage keyframes as cutouts) |
| raw_footage_topic_video | raw_footage_topic_video (comparison method: source, watch, match, EDL), video-editing (ffmpeg assembly) |

`mindsetvibrations` is the MERGED line-art template (user decision
2026-12-03): its own skills are the UNION of the three siblings' map
Uses — mindsetvibrations (motion-reel-design, visual-design) +
sermon-minimal (caption-design, animation-principles); mono-line added
nothing new (visual-design, motion-reel-design) — plus excalidraw-studio
from the draw-on family. The retired `sermon-minimal` and `mono-line`
rows are not listed separately any more; their skills live in the
merged row.

**The draw-on family.** `excalidraw-studio` is the hand-drawn draw-on
engine in the shared pipeline, and the user directs it at the draw-on
family — `colored-pencil` and `mindsetvibrations` — so it is listed in
those two templates' own skills as well as in the pipeline. The family:
draw-on line-art on black (or paper, for colored-pencil).
`sermon-minimal` and `mono-line` were mini versions of
`mindsetvibrations` — all three draw-on line-art on black with a
leading dot/glow; `mindsetvibrations` is the full gold-diagram version —
and their strengths now live on in the merged template (§2).
`color-grading`, `vfx-looks` and `video-editing`
are pipeline stages in the shared workflow (final look / LUT, effects
pass, assembly) — wired as stages with the map's roles, not orphans.

**How it is wired.** `build_motion_template_html` (called by
`render_motion_template`) loads the playbooks into the build context
before any build code runs — `load_template_skill_playbooks(key)`
reads `STUDIO.md` + the shared playbooks + the template's own
playbooks (deduped against shared) and records them in the build
result (`skills_loaded`).
Every file must exist: a missing playbook or an unknown skill key
raises `MotionDesignError` and fails the build loudly — a render
never silently runs ungoverned. Where a skill maps to code, the code
path is the wiring: `genart-film` → `prepare_cutout` /
`stage_visuals`; `caption-design` → the template's own karaoke build
(`template.py: caption()` / `_karaoke()`); `studio-audio` → the
loudnorm path (`motion-design/tools/loudnorm.sh`, −16 LUFS). The
other skills are reference playbooks whose rules the vendored
template code already embodies; loading them makes the governance
explicit, it does not execute them.

**Skills with NO template link (4 remain of the map's 8).** The other
four became templates in the template-map round (`paint-mv`,
`product-video`, `vox-explainer`, `raw_footage_topic_video` — see
above). These four stay in the index as reference playbooks; they are
not attached to any template, and that is honest, not a gap to pad
over. Standalone systems, in the engine zip, but no template calls
them:

| Skill | What it actually is (map) |
|---|---|
| `cartoon-channel` | its own production system (faceless cartoon channel episodes) |
| `ai-presenter` | an alternative/parallel track — lip-synced AI presenter videos |
| `synfig-animation` | a different tool entirely (Synfig Studio), not the HyperFrames engine — see below |
| `nonstop_multipart_build` | a process skill for multi-part film builds, not a video style |

### Synfig: why it could not be used here

`synfig-animation` is an orphan for a tooling reason, not a judgement
call: there is no Synfig on this machine to run it with. Verified
2026-12-03:

- **No binary:** `which synfig synfigstudio` returns nothing (exit 1).
- **No launcher:** the skill's required launcher
  `~/workspace/studio-tools/synfig/synfig.sh` does not exist here —
  there is no `~/workspace/studio-tools` directory at all.
- **Not installable via apt:** `apt-cache policy synfigstudio synfig`
  returns nothing for either package.
- **The skill is a hand-write-`.sif`-XML expert playbook, not a
  "generate animation" button.** It teaches authoring Synfig's native
  `.sif` XML by hand (canvas header, group layers, waypoints) and its
  Zero-Trash Rule lists the failure modes that only a real render
  catches: XML corruption, coordinate drift, joint dissection,
  waypoint overshoot (plus blend-mode clipping, deformed characters,
  mechanical movement, flicker). Without a renderer, none of that can
  be validated — writing `.sif` blind would be guessing.
- **Canvas is 16:9, vertical unverified:** the skill's canvas header is
  1920×1080 16:9 (`view-box="-9.6 -5.4 9.6 5.4"`, 24 fps, "verified on
  this build" — the studio machine's build, not this VM). A vertical
  1080×1920 canvas is unverified; the skill itself warns against
  switching view-box conventions without a render test.

**What it would take:** a Synfig binary — from synfig.org (AppImage)
or the launcher copied from the user's studio machine — plus a
vertical-canvas render test (1080×1920 header, one draw-on, frames
inspected) before any template work. Do NOT install Synfig — no install
is approved. Until then, `synfig-animation` stays an orphan playbook:
indexed, never loaded into a render.

## 10. Overlaps and differences vs the existing pipeline (do NOT conflate)

- **Mastering:** studio masters to **−16 LUFS / ≤ −1.5 dBTP**
  (`motion-design/tools/loudnorm.sh`, two-pass). The system's P1
  MoneyPrinter path masters to **−14 LUFS**. Both are intentional; do
  NOT silently change either. A motion render keeps −16; an AI-video /
  MoneyPrinter render keeps −14.
- **Whisper model:** studio uses **`small`** (medium for hard lines);
  the system uses **`tiny`** (Phase 1). Timings from either feed the
  same `[{"w","s","e"}]` format. The sermon proof used `tiny` (cached);
  `small` downloads on first use if requested.
- **Kokoro:** the system runs Kokoro as a **service** (:8880). The
  studio zip ships a **CLI** (`motion-design/tools/kokoro/say.py`) whose
  ~109 MB model file is NOT included — use the service, do not install a
  second Kokoro.
- **Captions:** system = **ASS burn-in** from Whisper timings (8
  templates, keyword highlight, editable styles). Motion engine =
  **karaoke word-color inside the GSAP timeline** (words ignite on their
  spoken beat; seek-safe SNAP tweens). Different mechanisms, same
  ground truth (word timings).
- **Whisper cannot transcribe Haitian Creole** (studio rule, TOOLS.md):
  for Kreyòl videos the script text is the caption ground truth and
  Whisper runs with `--language fr` for timings only. The system follows
  the same rule for its caption layer.
- **Loudnorm caution (TOOLS.md):** AAC muxing can add ~3 dB true peak —
  always re-measure the FINAL muxed file, never trust the WAV master
  numbers. Never `-shortest` — use `-t` + apad/atrim.

## 11. What still needs the user

- **SFX banks** (~143 MB, not in either zip): `sfx-kit` (320 CC0) +
  `sfx-bank` (Mixkit). Real recorded sounds only. Ask as a separate
  download if wanted.
- **Design-bank raw media** (~3.4 GB): the 61 reel notes are vendored
  (docs only); the harvested reference videos are not included.
- **Film voices:** narration voices for films came from the original
  reel audio or the Muse app's TTS (Aria/Helio) — a platform feature,
  not portable. Kokoro is the local stand-in for narration.
- **Lock refresh + Docker build** (§6) before the online render path is
  real.
- **Template scripts that consume staged visuals:** the staging path is
  wired (§4), but the shipped examples bake their visuals in. A custom
  `script_myvideo.py` referencing `assets/<name>.png` is the next build
  step, not part of this round.
- **No Studio UI for this family yet:** inventory, render, real
  thumbnails and the Templates page tab are live (§8); a Studio render
  trigger / picker is a later round. The Studio AI-video picker
  deliberately does not list motion templates (different render family —
  a motion key would misroute to the AI-video prompt registry).

## Autonomous supply modes (wave 4, local)

All 12 motion templates now have an autonomous supply; none fakes
its subject:

- **Script** (8): fresh composition from script beats alone.
- **Gateway-art** (`colored-pencil`, `storyboard-film`): one Muse
  gateway image per beat/shot (cap 6), requested under the agent
  owner's `user_id`. Storyboard panels carry a burned-in
  "AI STORYBOARD" label + beat caption. Gateway failure fails the
  render honestly — placeholder/example art is never substituted.
- **Pool** (`product-video`, `raw_footage_topic_video`): render
  only from the user's own uploads in the media pools
  (`backend/media_pools.py`, Templates → Media pools; bytes in
  durable media storage, ownership-scoped). Product needs ≥1
  screenshot, raw footage ≥2 clips. Below the minimum the
  template is excluded from autonomous rotation and the picker
  badges it "Needs upload" with the reason + upload CTA. AI art
  never stands in for a product or for footage.

Proof renders (fixture supply, frame-QA'd):
`~/workspace/agentic-template-qa/wave4/<template>/`.
