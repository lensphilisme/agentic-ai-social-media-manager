# TEMPLATE MAP — what each template looks like, and which skills it uses

For the auto-video system: every template below has a thumbnail in `thumbnails/`
(a real frame pulled from a real rendered video — the source video is named for
each one), the skills that template uses, and then the two skill lists that
apply across templates. `contact-sheet.png` shows all 10 thumbnails at once.

**How the skill lists were made:** from each template's own README/code (skills
it names) plus the skill that owns its signature system (e.g. karaoke captions →
caption-design). Nothing here is guessed from the thumbnail.

---

## The templates

### big-number — `thumbnails/big-number.png`
- **Source video:** the template's own example render, `renders/big-number-followers.mp4` (10s, frame at 5.0s)
- **What it is:** data-punch videos — white canvas, one giant count-up number, a line graph drawing under it, one-line label.
- **Uses:** motion-reel-design, typography-design

### colored-pencil — `thumbnails/colored-pencil.png`
- **Source video:** `example_build/colored-pencil-example.mp4` (16s, frame at 8.0s) — the template's example script ("The Morning Paradox"), rendered Dec 3, 2026 (the example build existed as HTML but had never been rendered to video before).
- **⚠️ Placeholder warning:** the example's illustration panels are PIL placeholders — the frame shows the layout (paper, hand-lettered title top, one caption line bottom) exactly as a real render has it, but in a real video the dashed box holds a **generated colored-pencil illustration**, not the placeholder text.
- **What it is:** colored-pencil story videos on paper (any paper color), one generated illustration per beat, slow push-ins, soft crossfades.
- **Uses:** genart-film (the generated illustrations), caption-design

### explode-view — `thumbnails/explode-view.png`
- **Source video:** the template's own example render, `renders/brake-caliper-video.mp4` (16s, frame at 8.0s)
- **What it is:** dark-premium exploded-view product videos — a product's layers separate on one axis, numbered callouts with leader lines, then re-stack. No voiceover.
- **Uses:** object-design (the coded product assemblies), motion-reel-design

### mindsetvibrations — `thumbnails/mindsetvibrations.png`
- **Source video:** the template's example build, `example_build/silent.mp4` (24s, frame at 10.8s)
- **What it is:** gold vector line-diagrams drawn live on black ("millionaire mindset") — every abstract idea becomes a technical diagram, with karaoke captions.
- **Uses:** motion-reel-design (its vector mode), visual-design

### mono-line — `thumbnails/mono-line.png`
- **Source video:** the template's own example render, `renders/quiet-between-stars.mp4` (20.1s, frame at 3.0s)
- **What it is:** quiet poetic line-art — near-black canvas, thin white strokes drawn live with a leading dot, one poetic line per scene. No voiceover, no karaoke.
- **Uses:** visual-design, motion-reel-design

### neuronvisuals — `thumbnails/neuronvisuals.png`
- **Source video:** the template's example build, `example_build/final.mp4` (12s, frame at 6.0s)
- **What it is:** silent morality plays — white clay mannequin figures on a black stage, two labeled characters acting out opposite behaviors while a counter (DAY/REPS/%) proves the point. No voiceover.
- **Uses:** animation-principles, visual-design, character-design (the SVG figures)

### route-3d — `thumbnails/route-3d.png`
- **Source video:** the template's own example render, `renders/route-3d-home-to-gym-small.mp4` (14s, frame at 7.0s)
- **What it is:** 3D-ish journey films — dark map, pins drop, the route draws itself with a glowing dot leading, ETA/distance card slides up.
- **Uses:** motion-reel-design
- **Note:** the `route_3d` folder (underscore) is not a separate template — it is a motifs-only fragment of this one, with no render of its own. The thumbnail above covers it.

### sermon-minimal — `thumbnails/sermon-minimal.png`
- **Source video:** a real delivered video built from this template — `REZIREKSYON-FINAL.mp4` (63.3s, frame at 31.6s), from the rezireksyon project.
- **What it is:** minimalist sermon/law videos — near-black canvas, thin gold/white line-art draw-ons with a leading glow dot, word-timed karaoke captions, ~50% deliberate stillness.
- **Uses:** caption-design (the karaoke system is its signature), animation-principles, visual-design

### she-explained — `thumbnails/she-explained.png`
- **Source video:** the template's example build, `example_build/she-explained-example.mp4` (46s, frame at 23.0s)
- **What it is:** neon-anatomy explainers — maroon-black canvas with pink bokeh, glowing pink HER vs periwinkle HIM neon line-art, phrase-chunk captions at the TOP, fast female voiceover, music bed.
- **Uses:** caption-design, studio-audio (the VO + bed rules), animation-principles, visual-design

### stick-toon — `thumbnails/stick-toon.png`
- **Source video:** the template's own example render, `renders/dave-vs-monday-final.mp4` (16s, frame at 8.0s)
- **What it is:** caption-driven cartoon gags — colorful stick figures with big expressive faces act out 3–4 beat jokes; expression swaps are the acting; captions carry the joke.
- **Uses:** genart-film (the character sprite sheets are generated, then cut out), character-design (expression/pose system), caption-design

### storyboard-film — NO THUMBNAIL (no video exists)
- **Why:** this is a FILM template — it owns camera grammar (zooms, pans, parallax, scene sequencing in `camera.py`), not a visual style, and no video has ever been rendered from it directly. Films shot with its grammar get their look from generated art. Inventing a thumbnail would be a lie about how it renders.
- **Uses:** genart-film (its own README: "the LOOK comes from the art — call the genart-film skill")

---

## Skills for ALL templates (the pipeline — 18 skills)

These are stage skills from the studio pipeline (`skills/STUDIO.md`). They are
not owned by any one template — they wrap every production. A template's "Uses"
list above names the ones that own its signature systems; the rest are loaded
when their stage comes up.

| Skill | Stage / job |
|---|---|
| script-studio | script, hooks, storyboard — always first |
| visual-design | the visual script gate — every visual must earn its frame |
| typography-design | type system / tokens every template reads |
| animation-principles | motion language, easing and timing choices |
| motion-reel-design | the core kinetic-typography + vector animation skill |
| excalidraw-studio | the hand-drawn draw-on engine, called when a video needs it |
| genart-film | generate → remove background → animate as cutouts, whenever generated art appears |
| character-design | 2D characters, expressions, poses |
| character-3d | 3D character shots, when a video needs them |
| object-design | props and coded objects |
| vfx-looks | looks, grain, keyed assets |
| video-editing | assembly of footage, animation, overlays |
| color-grading | final look / LUT |
| caption-design | captions and karaoke |
| studio-audio | voiceover, SFX, mix and master (−16 LUFS) |
| motion-taste | the motion taste bar for any video |
| stop-scroll | hook/retention grammar for every reel's opening |
| final_cut_verification | frame-check the FINAL cut before anything is delivered |

## Skills NOT used by any template (8 skills)

Standalone systems — in the engine zip, but no template calls them:

| Skill | What it actually is |
|---|---|
| cartoon-channel | its own production system (faceless cartoon channel episodes) |
| ai-presenter | an alternative/parallel track — lip-synced AI presenter videos |
| synfig-animation | a different tool entirely (Synfig Studio), not the HyperFrames engine |
| raw_footage_topic_video | a different method — building videos from real raw footage (e.g. the GTA comparison), no templates |
| vox-explainer | a standalone explainer style; its techniques were folded into motion-reel-design |
| paint-mv | a standalone music-video style skill, not template-bound |
| product-video | a standalone product-video style skill (Shotcraft), not template-bound |
| nonstop_multipart_build | a process skill for multi-part film builds, not a video style |
