# STUDIO — the AI video-studio pipeline map

Fifteen skills, one pipeline. This file is the map: run the skills in this
order, hand each stage's outputs to the next, and route user requests to the
right skill. The skills: the 14 in this bank plus `motion-reel-design` (the
core kinetic-typography animation skill, built earlier).

## Pipeline order

| # | Skill | Consumes | Produces |
|---|-------|----------|----------|
| 1 | **script-studio** | user idea / brief | `hooks.md`, `script.json`, `staging-table.md` (APPROVED), `storyboard.md` |
| 1b | **visual-design** | staging table | `VISUAL_SCRIPT.md` (APPROVED design contract: every visual earns its frame) — the design-thinking gate before any build code |
| 2 | **excalidraw-studio** | staging table + visual script | MONSTER v2.0: storyboards, 8-head human rigs, CAD object assemblies, cinematic directing (EWS/MS/CU), programmatic animation, whiteboard SVG/PNG sequences, hand-drawn overlays |
| 3 | **typography-design** | script + staging table | token file (faces, colors, timing, safe zones) — every later step reads this |
| 4a | **animation-principles** | token file, visual script | motion-language spec, easing/timing choices per genre — read before any keyframes |
| 4 | **motion-reel-design** | script.json, token file, storyboard, visual script, motion-language spec | animated MP4 (kinetic-typography render) |
| 5a | **character-3d** | shots needing 3D performance | PNG sequences / video of the character, into the edit |
| 5b | **character-design** | shots needing 2D performance | rigged SVG character + expression/pose/walk-cycle keyframes, into the animation |
| 5d | **object-design** | shots needing props/objects | SVG prop kits (modular parts, pivot points, material cues), into the animation |
| 5c | **vfx-looks** | footage or renders needing a look | look-graded passes, keyed RGBA assets |
| 6 | **video-editing** | footage, animation, overlays | `edl.json`, base assembly → final assembly |
| 7 | **color-grading** | final assembly | `.cube` LUT, graded master |
| 8 | **caption-design** | word timings, token file | `.ass` files, burned-in captioned export |
| 9 | **studio-audio** | narration, music bed, cue list | mixed + mastered audio (−16 LUFS), `CREDITS.txt` |
| 10 | **ai-presenter** | finished narration, `persona.json` | lip-synced presenter video (alternative/parallel track) |
| 11 | **publishing** | master render | per-platform exports, copy, scheduled posts, per-video results file |

**Audio timing note:** studio-audio sits at stage 9 for the final mix, but its
voiceover recording + word timings happen EARLY — right after script approval
(stage 1). Word timings are the spine that video-editing, caption-design, and
ai-presenter's master clock all position against. Record the narration early;
mix it late.

**Handoff contracts (files that flow between stages):**
`hooks.md` → `script.json` → `staging-table.md` → `storyboard.md` →
`.excalidraw` scenes → token file → animation MP4 → `edl.json` →
`.cube` LUT → `.ass` → final mix → platform exports → results file.
A later session reads the files, not the chat history.

## Which skill for which request

| User says | Skill |
|-----------|-------|
| "write the script", "hook ideas", "make this go viral", "storyboard" | script-studio |
| "what should the visuals be", "turn this script into visuals", "design looks decorative" | visual-design |
| "animation principles", "which ease", "bounce rules", "motion feels off" | animation-principles |
| "storyboard this", "whiteboard animation", "sketch the scenes", "diagram for the video" | excalidraw-studio |
| "pick fonts", "type system", "text doesn't read well" | typography-design |
| "animate this script", "kinetic typography reel", "rebuild the video" | motion-reel-design |
| "3D character", "mascot animation", "character rig" | character-3d |
| "2D character", "make the character walk", "expressions", "looks blobby" | character-design |
| "design an object", "make a prop", "this prop looks fake", "pivot point" | object-design |
| "glitch effect", "film grain", "key out the green screen" | vfx-looks |
| "edit this video", "cut the footage", "add overlays" | video-editing |
| "grade this footage", "cinematic look", "apply a LUT" | color-grading |
| "add captions", "karaoke captions", "burn in subtitles" | caption-design |
| "add music", "sound effects", "mix the audio", "voiceover" | studio-audio |
| "AI talking head", "AI presenter", "lip sync the avatar" | ai-presenter |
| "publish this", "post to TikTok", "schedule the reel", "how did it perform" | publishing |
| "swap the people in this video" | multi_character_video_swap (existing, outside the pipeline) |

## Rules of the studio

- **Stage gates are real.** No animation before the staging table is approved.
  No keyframes before type is locked. No polish before the base cut holds up.
  No post without user confirmation.
- **Design gates are real too.** No build code before `VISUAL_SCRIPT.md` is
  approved (every visual earns its frame — visual-design). No keyframes
  before the motion-language spec is written (animation-principles).
  Frame verification is done against the visual script, not against "it renders."
- **Files, not memory.** Every stage writes its deliverables to disk so work
  survives session boundaries.
- **One source of truth per concern:** script.json for structure, the token
  file for type/color, word timings for sync, persona.json for presenter
  identity, CREDITS.txt for audio licensing.
- **Verify loops compound.** Each skill's verify loop feeds the next stage —
  a failure caught in stills costs minutes; caught in the final render costs
  an afternoon.
- **Iron laws (user, 2026-10-31) — every template, both Excalidraw engines,
  every bank style, every video:**
  1. *Engine economics:* burn tokens building the engine once so each future
     video costs almost nothing — engine carries the style, each video is a
     design spec with unique visuals.
  2. *Frame-design first, no guessing:* fixed 1080×1920 viewport, design px
     by px; SKETCH (FRAMES.md keyframe stills) then ANIMATE; every visual
     described completely, the builder never guesses.
  3. *Every visual earns its frame; motifs are vocabulary, not a sequence.*
  4. *Steal the design, never the identity:* no other account's
     watermark/brand on our videos, ever.
