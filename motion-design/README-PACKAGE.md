# Motion Design Engine — the package

The complete motion-design video system built with Muse (Oct–Nov 2026): the render engine, every standalone template, the skills (playbooks), and the design bank docs. This is the exact system used to produce the studio's reels — paradox remakes, explainers, sermons, ads.

## What's inside

### `engine/`
- **test-reel/** — the HyperFrames scaffold project: `index.html`, `hyperframes.json`, `package.json`, `meta.json`. HyperFrames (HTML + GSAP, captured by seeking the timeline) renders the MP4.
  Render: `export TMPDIR=$HOME/workspace/motion-reels/.tmp` then
  `npx --yes hyperframes@0.8.217 render -f 30 --format mp4 -c index.html -o out.mp4`
- **_shared/** — shared fonts (Poppins, Silkscreen) + `gsap.min.js` used across templates.
- **excalidraw-full/** — the working excalidraw build: rough.js draw-on engine (`doodles.py`, `build.py`, `beats_xc.py`, `index.html`). This is the real hand-drawn draw-on engine used inside the stacked-template videos.

### `templates/` — 12 standalone templates
Each is self-contained: `README.md` (the grammar), `template.py` (the engine), `script_example.py` (a working example — copy it, rewrite the script, run).
- `sermon-minimal` — karaoke word-color captions, one line per card
- `mindsetvibrations` — gold vector + hand-drawn art on black ("millionaire mindset")
- `neuronvisuals` — silent split-duet morality plays
- `she-explained` — neon-anatomy explainer
- `colored-pencil` — generated colored-pencil illustrations on paper (any paper color), title top, one caption line bottom, Ken Burns
- `stick-toon`, `mono-line`, `big-number`, `explode-view`, `route-3d` (+ `route_3d` motifs), `storyboard-film` (film grammar: camera moves, scene structure)

### `skills/` — the playbooks (26 + STUDIO.md)
- `motion-reel-design` — the master design skill (modes, kinetic typography, motion grammar)
- `genart-film` — the generated-art pipeline: generate → remove background → composite → animate as cutouts
- `excalidraw-studio`, `caption-design`, `typography-design`, `animation-principles`, `motion-taste`, `color-grading`, `visual-design`, `object-design`, `character-design`, `character-3d`, `script-studio`, `stop-scroll`, `studio-audio`, `vfx-looks`, `video-editing`, `vox-explainer`, `paint-mv`, `product-video`, `cartoon-channel`, `ai-presenter`, `synfig-animation`, `raw_footage_topic_video`, `final_cut_verification`, `nonstop_multipart_build`
- `STUDIO.md` — the studio index.

### `design-bank/`
`DESIGN_BANK.md` + `RECIPES.md` — the technique bank harvested from studied creators (motifs are vocabulary, not a sequence), plus `notes/` and `REHOMING.md`. Docs only — the raw harvested reference media (~3.4 GB) is not included.

### `AGENTS-studio-rules.md`
The studio iron laws and every verified bug rule (HyperFrames seek traps, GSAP traps, karaoke rules, dash draw-on rules). Read this before building — it is the expensive lessons file.

## How a video is made with this system
1. **Brief** — topic, duration, verbatim voiceover text, beat structure.
2. **FRAMES.md** — every keyframe designed as a still first (exact px positions, what moves). Sketch, then animate. The builder never guesses a visual.
3. **Build** — pick/stack templates, write the script against the template engine; generated images (backgrounds removed) animate as cutouts; excalidraw draws on live; captions are one line, synced to the real word timings.
4. **Render** — HyperFrames → MP4 (1080×1920, 30fps), audio mastered to −16 LUFS.
5. **QC** — frames pulled from the FINAL mp4 and checked (captions, cutouts, motion) before delivery.

## Requirements
Node (for `npx hyperframes@0.8.217`), Python 3.12, ffmpeg. No GPU needed.

## Not included
Rendered videos and example builds (regenerable from the scripts), Python venvs / node_modules, the design-bank raw media, finished project folders, and the SFX sound banks.
