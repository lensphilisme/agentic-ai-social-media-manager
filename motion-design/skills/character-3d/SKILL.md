---
name: character-3d
description: "Use when the user asks for '3D character', 'animate a character', 'mascot animation', '3D avatar for the video', or 'character rig'."
version: 1.0
license: MIT
---

# Character 3D

3D character animation for the studio: rigged characters performing shots in Blender, delivered as PNG sequences or video into the edit timeline.

## Related skills

- **script-studio** — the script and shot list that drive each performance.
- **studio-audio** — the finished narration audio that drives ARKit blendshape lip-sync.
- **video-editing** — the edit timeline that receives the rendered sequences.
- **motion-reel-design** — character accents (mascots, 3D props) inside kinetic-typography reels.
- **vfx-looks** — complementary 3D/VFX passes and looks.
- **ai-presenter** — for a photoreal talking-head presenter instead of a stylized 3D character.

## When to use

- User wants a 3D character, mascot, or avatar performing in a video.
- A rigged character must speak: lip-sync driven from the narration audio.
- Motion-capture movement is needed on a custom character.

## Core rules

- **Measure-first mocap.** Run a foot-skate check on candidate motion-capture clips BEFORE picking them — reject any clip where the feet slide. Numbers first, taste second.
- **ARKit blendshape lip-sync.** Drive the face rig with ARKit blendshapes generated from the narration audio. Self-checks on every pass:
  - p/b/m phonemes must fully close the lips.
  - Vowels open correctly.
  - No jaw jitter on silence.
  - Blinks don't fight the dialogue.
- **Rig → mocap → lip-sync loop.** Rig the character, apply mocap, do the lip-sync pass, render a check, fix, repeat — until the shot holds up at full speed.
- **Blender as the back-end.** All character work builds and renders in Blender. Export PNG sequences (with alpha where needed) or ProRes/video for the edit timeline.
- **Character consistency across shots.** Same rig, same proportions, same materials in every shot. Keep a character sheet (turnaround views + palette + proportions) and check it before each render — the character must be recognizable as the same person or creature in shot 1 and shot 40.

## Do

- Foot-skate check before committing to a clip.
- Lip self-checks on plosives every pass.
- Keep a character sheet per character and check it before each render.

## Do Not

- Ship sliding feet.
- Skip the lip pass.
- Change proportions between shots.

## Verify loop

Render-check every shot at full speed: feet planted, lips closing on p/b/m, character matches the sheet. Fix in the loop, never in the edit.

## References

- Blender-based pipeline; mocap and ARKit blendshape practice.
