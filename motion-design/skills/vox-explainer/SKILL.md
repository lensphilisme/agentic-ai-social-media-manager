---
name: vox-explainer
description: "Paper-collage documentary explainer pipeline: script beats with a visual spec per beat → voiceover-first master clock → collage keyframes with a style anchor → DEMONSTRATION animation (every detail gets a visual, every mechanism gets animated) → skill routing (excalidraw diagrams, generated cutouts, caption/audio/film skills) → intelligibility-gated audio → ffmpeg assembly. GOD standard: every beat passes the Child Test, every comparison is performed at true scale, every flow is visible within one second, every frame is filled, no text is ever clipped or collided, and the film is RICH — a new shot every few seconds, never one still per beat. Use when the user wants a documentary-style explainer video with a handmade paper-collage look."
version: 3.1
license: MIT
---

# Vox Explainer — Master Edition v3.0 (GOD)

Source: CK42BB/vox-explainer-skill (MIT), folded 2026-11-11 from the
okaashish repo study. **v2.0 (2026-12-03)** is a ground-up upgrade ordered
after the V1 plane explainer shipped with two failures the user caught:
a voiceover buried inaudibly under the music, and visuals that sat still
while the narration explained moving things. Both failures are now laws
with gates (see §3 and §8). The v1.0 "subtle motion only" doctrine is
REPLACED by the Demonstration Law (§3).

**v3.0 (2026-12-07)** is the GOD edition, ordered after the user's
blunt verdict on Vox V2 ("a lot of flaws, that won't even make a
child watch the video") and Muse's own 1 fps inspection of all 38
seconds. The inspection found the V2 film was still a slide deck
with motion sprinkled on it: a clipped headline ("80 ELEPHANT[S]"),
one frozen elephant standing in for eighty, "seven miles" never
shown, subtitles printed on top of the elephant and the LIFT stamp,
a wing that read as an eye, streamlines whose flow was invisible at
one-second sampling, static sticker arrows, the same lens carried
across two beats, a landing whose glide path didn't match the
plane's angle, no rollout, and 30–40% of every frame empty paper.
v3.0's answers: the **Child Test** (§3.6), the **Scale Law** (§3.7),
the **Flow Visibility Law** (§3.8), the **Composition Law** (§6.5),
the **Type Fit Law** (§6.6), the **Beat Turn Law** (§3.9), a
**Camera Law** (§3.10), and a **1 fps audit** (§10.6).

## 1. Role & Mandate

Act as the director of a documentary explainer, not a slide assembler.
The video exists to make an idea UNDERSTOOD. Every sentence the narrator
speaks must be *shown*, and every mechanism the narrator describes must
be *performed* by the visuals. A renderable file is step one; the
standard is that a viewer who muted the video could still follow the
explanation from the visuals, and a viewer who only listened could
still hear every word.

## 2. Zero-Trash Quality Gate (hard rejections)

Reject and rebuild any output showing:

1. **Buried voice.** VO inaudible, masked, or unintelligible under the
   music at any point. Loudness numbers never excuse this — see the
   intelligibility gate in §8.
2. **Dead visuals.** A visual element that sits motionless through the
   beat whose detail it illustrates. If the narration says it moves,
   flows, falls, pushes, grows, or turns — it must do that on screen.
3. **Unvisualized details.** Any concrete detail in the script (a
   number, a comparison, a part, a force, a sequence step) with no
   visual assigned to it in the beat's visual spec.
4. **Decorative motion.** Motion that does not demonstrate, emphasize,
   or connect an idea. Motion for its own sake is as much trash as a
   dead visual.
5. **Style drift.** Any keyframe that breaks the style anchor (palette,
   paper, border weight, type) — checked on a contact sheet BEFORE
   assembly, not after.
6. **Subtitle failures.** Chunks split mid-phrase, >2 lines, or keywords
   not highlighted in the accent color.
7. **Black/empty frames** anywhere except an intentional fade the
   script calls for.
8. **Clipped type.** Any headline or label touching or running off
   a frame edge. Every headline is fit-checked against the frame
   before building (§6.6).
9. **Unacted comparisons.** A number or comparison in the script
   (a weight, a height, a count, a ratio) with no PERFORMED visual
   — the compared things appear together at true relative scale,
   or the count is shown acting (§3.7). One small elephant standing
   in for eighty is a reject.
10. **Subtitle collisions.** Subtitle text overlapping any subject,
    stamp, arrow, or diagram label — the subtitle band is reserved
    (§6.5). A stamp or label that lingers over the band is a reject.
11. **Frozen flow.** A flow (air, water, current, traffic) whose
    motion is invisible in two frames 1s apart. Flow must be
    readable per second (§3.8).
12. **Empty frame.** ≥25% of the frame is dead paper in any held
    shot (§6.5).
13. **Unchanged visual across a beat turn.** The same diagram or
    still carried under new words without transformation (§3.9).
14. **Dead air at a beat's start.** A beat's first second shows only
    a headline and empty paper.
15. **One shot per beat (v3.1).** A beat illustrated by a single
    held shot, or any shot held longer than 5 seconds without a
    transformation. The viewer waits too long for the next thing
    (§3.11).
16. **Dead stretch (v3.1).** Any 4 consecutive seconds in which
    nothing new happens on screen — no new object, reveal,
    transformation, or camera payoff (§3.13).
17. **Subject-less frame (v3.1).** Any frame in which the film's
    subject has left and nothing has replaced it — a transition
    that empties the frame (clouds-only, ghost-only, blank paper)
    is a reject, however brief. The incoming subject arrives
    BEFORE the outgoing one fully leaves; dissolves overlap,
    they never gap.

## 3. The Demonstration Law (the heart of v2.0)

1. **Every detail gets a visual.** During scripting, each beat gets a
   written VISUAL SPEC before any asset is made: one row per detail —
   `detail → visual → motion`. No row, no build. A detail that cannot
   be visualized gets rewritten until it can.
2. **Every mechanism gets animated.** Mechanisms are demonstrated, not
   depicted: air FLOWS over the wing (continuously, for the whole
   beat), the plane TAKES OFF and LANDS, arrows PULSE with the force
   they name, numbers COUNT, comparisons ACT OUT their scale (the
   elephant walks in; it does not fade in).
3. **Three legal kinds of motion, no fourth:**
   - *Demonstrate* — the motion IS the explanation (flows, orbits,
     growth, cause→effect chains). The default for mechanism beats.
   - *Emphasize* — a stamp, pop, highlight, or push-in that lands on
     the exact word it serves.
   - *Connect* — subtle push-ins, parallax, page-turn transitions
     between ideas. This is where v1.0's subtle grammar lives now —
     as connective tissue, never as the whole video.
4. **A visual may hold still only while it is not the subject.** The
   moment the narration's subject is on screen, it performs. Background
   staging may rest; subjects may not.
5. **Sequence steps play as sequences.** If the explanation has steps
   (first… then… finally), the visuals perform them in order, timed to
   the words — never as one combined still.
6. **The Child Test (v3.0).** Every beat must pass this question:
   *would a child who cannot read follow this beat from the
   pictures alone?* If the beat's idea is only carried by the
   words, the beat is unfinished — add the visual that carries it.
   The test is applied to the contact sheet before assembly and to
   the 1 fps audit after (§10.6).
7. **The Scale Law (v3.0).** Comparisons are performed at TRUE
   relative scale. A weight comparison shows the heavy thing and
   the light things together sized honestly (or a scale that tips,
   or the count marching in — 80 small elephants, not one big
   one). A height is shown against a ground with a measured
   marker. Never state a number the picture contradicts.
8. **The Flow Visibility Law (v3.0).** A flow must ADVANCE visibly
   within one second: moving particles, dots, or streaks with real
   displacement per frame — never slow dash-phase drift a viewer
   cannot see move. Faster flow = denser and quicker particles,
   slower flow = sparser and slower, so speed is readable at a
   glance. A flow that only a frame-diff can detect is a frozen
   flow (§2.11).
9. **The Beat Turn Law (v3.0).** Every beat changes the visual:
   a new framing, a new object, or a transformation of the
   previous visual (zoom into the wing, the wing becoming the
   diagram, the diagram becoming the runway). The same still
   under new words is a §2.13 reject.
10. **The Camera Law (v3.0).** Every beat has a camera: a push-in,
    a pull-back, a pan following the subject, or parallax layers
    streaming past (clouds at 3 depths, ground streaming under the
    plane). A beat with a locked frame is a dead visual (§2.2).
    Camera moves are specified in the beat's visual spec with start
    and end framing, never improvised.
11. **The Scene Density Law (v3.1).** A beat is an IDEA, not a
    shot. Every beat is cut into **2–4 distinct shots**; a shot
    is a distinct framing/composition, not a slow drift of the
    same frame. **Shot length is 2–4 seconds, never more than 5**
    without a transformation inside the shot. A 30–40 second
    film has **at least 10 shots**. One still per beat — however
    well animated — is a §2.2 dead visual: the viewer waits too
    long for the next thing.
12. **The Variety Law (v3.1).** Consecutive shots must differ in
    at least TWO of: framing (wide / close / extreme close),
    scale, angle, subject, camera move, background. Two shots in
    a row that share the same composition are the same shot
    repeated — cut one or reframe it. The film's shot list must
    read as a journey (wide → close → detail → wide again),
    never as four posters in a row.
13. **The Mindblowing Bar (v3.1).** Every 3–4 seconds something
    NEW must happen on screen: a new object enters, a reveal, a
    scale jump, a transformation, a camera payoff. A stretch
    longer than 4 seconds with nothing new is a dead stretch —
    rebuild the shot list, do not defend the hold. The test is
    the 1 fps audit: any 4 consecutive frames that a child
    would call "the same picture" fail the bar. **And the bigger
    the moment, the more motion it needs (Sun-film lesson, Dec 7,
    2026): a climax held as a static field — a giant star as a
    blank red screen, a scale ladder sitting still — is a reject
    however short. The shock moments get the MOST life, not the
    least.**

## 4. The Pipeline

1. **Script in beats.** A beat is 1–3 sentences, 8–14 seconds spoken,
   one idea per beat. Each beat ships with its VISUAL SPEC (§3.1).
2. **Voiceover first.** The VO track is the master clock. Record or
   synthesize it before any visual is built; every keyframe, cut,
   animation, and caption is placed against the VO timeline — never
   the other way round. Word timings come from faster-whisper on the
   actual VO audio.
3. **Style anchor.** One reference keyframe locks the look (palette,
   paper, border weight, type). Every later keyframe is checked
   against it on a contact sheet before assembly.
4. **Build the beats.** Collage staging (§5) + demonstration
   animation (§3, §6), routing to other skills whenever they serve
   the beat better (§7).
5. **Music — OFF by default.** No music bed unless the user
   explicitly asks for one. The default film is VO only. When a bed
   IS requested: a real recorded bed under the VO, ducked whenever
   the voice speaks — mixed and GATED per §8.
6. **Assembly in ffmpeg.** Conform, concat, mix, burn subtitles (§9).
   Then the full verification loop (§10) before delivery.

## 5. Narrative Arc

- **Cold-open hook.** The strongest claim or image first — performed,
  not just stated (the plane flies in; it does not sit there).
- **Context turn.** "To understand X, go back to…" — rewind to the
  origin of the idea before explaining it.
- **Escalating explanation.** One throughline; each beat raises the
  stakes or deepens the idea, and each demonstration builds on the
  previous beat's visuals where the ideas build too.
- **Complication.** The twist, the counter-example, the thing that
  breaks the simple story — visualized as a break (the diagram fails,
  the arrow reverses, the scale tips).
- **Resolution.** Reframe the hook: the opening claim now means
  something richer — and its visual returns, changed by what we know.

## 6. Visual Grammar — mixed-media paper collage

- **Cutouts with white sticker borders** (3–6px) + soft drop shadows.
  Every element looks cut from paper and stuck on the page.
- **Aged-cream paper** as the base; halftone dots and washi tape as
  texture. The paper is the world — never a flat digital background.
- **ONE accent color** and a limited palette. The accent marks the one
  thing that matters in the frame.
- **Bold condensed editorial type** for headlines — newspaper energy,
  not tech-sans energy.
- Diagrams, arrows, and technical drawings are drawn IN the world
  (see excalidraw routing, §7) — they obey the same paper, palette,
  and border discipline as every other element.

## 6.5 Composition Law (v3.0) — fill the frame

- **No dead paper.** Every held frame is composed: the subject sits
  in the frame's active zone, supporting elements fill the rest.
  A shot where ≥25% of the frame is empty paper is a §2.12 reject.
- **Reserved zones.** The subtitle band (bottom 12% of frame) is
  reserved for subtitles ONLY — no diagram element, stamp, arrow,
  label, or subject may enter it. The headline zone (top 15%) is
  reserved for the headline ONLY, and a headline that persists
  across a whole beat must earn its stay (it names the beat's one
  idea) — otherwise it leaves after its entrance.
- **One hero per frame.** Each frame has one thing a child's eye
  lands on first. Two competing heroes (stamp + subtitle, headline
  + diagram) is a composition failure.
- **Headlines are optional (user direction, Dec 7, 2026).** The
  narration and the subtitles carry the words; a big headline is
  not required in any beat. When the user orders no headlines,
  the frames carry NO H1 text at all — the top of the frame is
  freed for the visuals, and the small in-diagram labels
  ("FASTER AIR", "7 MILES", "LIFT") stay because they belong to
  the diagrams.

## 6.6 Type Fit Law (v3.0)

- Every headline and label is measured against the frame BEFORE
  building: rendered at its final size, its width must be ≤92% of
  the frame width with margins on both sides. A headline that
  touches an edge at any size is rebuilt smaller or reworded.
- Type sits on the paper, never on a subject: no headline, label,
  or subtitle overlaps a cutout's body at any checked frame.

## 7. Skill Routing — use other skills whenever they serve the beat

This skill is a director, not a silo. Calling a stronger tool for a
beat is mandatory when the beat demands it:

- **excalidraw-studio** — any diagram that must be understood:
  cross-sections, flow paths, force arrows, cycles. Drawn ON live
  (draw-on entrance), then kept alive (flows keep flowing).
- **genart-film** — generated illustrations for anything organic or
  specific (vehicles, animals, objects, places): generate → remove
  background → collage cutout with border + shadow.
- **synfig-animation** — vector inserts that need real morphing,
  character motion, or particle life beyond the collage's grammar.
- **animation-principles** — the discipline behind every demonstration:
  anticipation, follow-through, slow-in/out, arcs, timing. Consult it
  whenever a demonstration feels mechanical.
- **caption-design** — subtitle craft beyond the defaults in §9.
- **studio-audio** — mix discipline: ducking, beds, loudness craft
  (the §8 gate still applies on top).
- **motion-reel-design** — kinetic type and headline energy when a
  beat needs typographic force.
- **final_cut_verification** — the delivery standard: the finished
  file is checked by the deliverer's own eyes and ears, never on a
  builder's report.

## 8. Audio Law & the Intelligibility Gate

The V1 failure, banked permanently: the mix measured −16 LUFS and
passed every loudness check while the voice was unintelligible under
the music. **Loudness measures energy, not understanding.** Therefore:

1. The VO is the loudest element whenever it speaks. The bed sits
   ≈18–22 dB under the voice and ducks further under speech
   (sidechain: threshold 0.03, ratio 8 — keyed so the MUSIC ducks
   under the VOICE; verify the routing direction explicitly, a
   reversed sidechain buries the voice).
   **Fan-out rule (Vox Sun, Dec 7 2026):** the VO stream feeds TWO
   consumers — the sidechain input AND the amix input — so it must go
   through an explicit `asplit=2[vo1][vo2]` (`split` is video-only and
   errors out). Reusing the bare `[vo]` label twice silently mis-wires
   the graph in ffmpeg: the VO reached the amix ~15 dB attenuated and
   the music doubled (+6 dB) in the gaps (measured VO −33.9 / gap −28.0
   instead of VO −18.9 / gap −34.0), the VO−gap gate failed at −0.84 dB,
   and faster-whisper returned ZERO segments on the final mix. With the
   explicit asplit the same recipe measures VO −19.4 / gap −36.7
   (17.2 dB separation) and transcribes 126/126. Never trust the
   one-shot mix without measuring VO vs gap windows on the mix itself,
   before loudnorm.
2. Master: −16 LUFS, true peak ≤ −1.5 dBTP, measured on the FINAL
   muxed file (AAC can raise true peak over the WAV master).
3. **THE GATE — all three, on the final file, or the video does not
   ship:**
   - faster-whisper transcription of the final mp4 returns the full
     script, substantially verbatim, all beats.
   - Mean level of VO windows exceeds music-only gap windows by
     ≥10 dB.
   - A human-standard listen pass over every beat boundary.
4. Record the gate numbers in the build's BUG_REPORT next to any
   earlier failed numbers. A claimed pass without numbers is not a
   pass.

## 9. Subtitles

- Bold white type with a heavy black outline, bottom-center.
- **One line per chunk (v3.0).** A subtitle chunk is ONE line where
  the phrase allows — split long clauses into sequential one-line
  chunks at clause boundaries, never stack two lines to save a
  split, never shrink below the floor size. Two lines are allowed
  only when a clause genuinely cannot split.
- Chunk at clause boundaries — never split a phrase across a chunk.
- Accent-color highlight on the keyword of each chunk.
- Timed from the VO's real word timings (faster-whisper), never from
  the script's estimated lengths.

## 10. Verification Loop (mandatory, before delivery)

1. **Contact sheet** of all keyframes vs the style anchor (§4.3).
2. **Frame check on the FINAL mp4:** ≥2 frames per beat, read as
   images — collage intact, subtitles synced to the spoken words,
   accent discipline kept.
3. **Motion pairs:** for every demonstration beat, two frames ~1s
   apart must show the demonstration ADVANCING (streamlines moved,
   count changed, plane progressed). A pair that matches is a dead
   visual (§2.2) — rebuild the beat.
4. **Audio gate** (§8.3) on the same final file.
5. **BUG_REPORT** written for every build: defects found, root
   causes, fixes, gate numbers. Never deliver on a builder's word —
   the deliverer re-checks the final file personally.
6. **1 fps audit (v3.0).** Every second of the final film is read
   as a frame (contact sheets): headline fit (§6.6), subtitle
   collisions (§6.5), flow visibility (§3.8 — two frames 1s apart
   must show the flow ADVANCED visibly), beat turns (§3.9), empty
   paper (§6.5), and the Child Test (§3.6) applied beat by beat.
   A flaw found in the audit is fixed and re-audited — the audit
   is the delivery gate for visuals the way §8 is the gate for
   audio.
7. **Shot-list audit (v3.1).** Before assembly, the shot list is
   checked against §3.11–3.13: shot count (≥10 for a 30–40s
   film), every shot's duration (2–4s, never >5s), and variety
   (consecutive shots differ in ≥2 of framing/scale/angle/
   subject/camera/background). After assembly, the 1 fps audit
   must show a NEW composition at least every 4 seconds — any
   4 consecutive frames a child would call "the same picture"
   fail the Mindblowing Bar and the shot list is re-cut.

**v3.1 (2026-12-07)** is the Rich Cut edition, ordered after the
user's verdict on Vox V3 GOD: "visual is tak[ing] too much time
before next one… not just 4 scenes… i need diff scene so user
feel something mindblowing." A 38-second film with 4 beats had 4
shots — one still per beat, each held 9 seconds. v3.1's answer:
the **Scene Density Law** (§3.11), the **Variety Law** (§3.12),
and the **Mindblowing Bar** (§3.13). Beats are ideas; SHOTS are
what the viewer sees — and a beat is now 2–4 shots, never one.

## 11. ffmpeg Assembly Recipes

- **Conform:** every clip trimmed to its beat, or held on its last
  frame with tpad so no beat runs short.
- **Concat:** join the conformed clips in beat order.
- **VO track:** 0.5s gaps between VO segments; VO only by default —
  no music bed unless explicitly requested. When a bed is requested,
  it is sidechain-ducked under the voice per §8.
- **Subtitles:** burn from an .ass file (bold white, black outline,
  bottom-center).
- **Encode:** H.264, CRF 18 (master). Delivery copies may be
  re-encoded smaller; the gate (§8) runs on the file actually
  delivered.

## 12. What does NOT transfer (flagged, not runnable here)

The upstream pipeline generates its images, voice and music through
paid cloud services (Atlas Cloud API at roughly $3–8 per 60s film,
Seedream 5.0 Pro, Gemini Omni Flash, xAI TTS, MiniMax Music 2.6).
None of those is installed or paid for here. What transfers is
everything above: the beat structure, the VO-first clock, the style
anchor, the collage grammar, the Demonstration Law, the routing, and
the gates. Images, voice and music come from this workspace's own
tools (generated art, local TTS, real CC0/CC-BY recordings).
