# Video Visuals — Frame-by-Frame Visual Analysis

**Date:** 2026-11-29 · **Research-only for this doc; the templates built from it
live in `backend/video_pipeline/video_templates.py`.**
**Scope:** VISUALS only — framing, on-screen text, cuts, zooms, colour. Script
structure is covered in `docs/research/faceless-youtube.md` and
`docs/VIRAL-PLAYBOOK.md`; this doc deliberately does not re-analyse scripts.

## Method and evidence limits — read this first

**Update 2026-11-29 19:35–19:39 EST: two vertical 9:16 what-if Shorts were
watched live in the browser, frame by frame** ("What If You Dug Through The
Earth", 0:35, 28M views; "What If You Hit Absolute Zero?", 0:33, 17M views).
The §1 shot list below is now OBSERVED, not reconstructed — and it corrects
two claims from the reconstruction: cuts are hard cuts only (no
fades/wipes/slides), and captions sit lower (~15–20% up from the bottom,
~1/12 of frame height).

**Update 2026-11-29 21:57–22:18 EST: 10 videos per system were watched live
for §§2–7 as well** (60 videos total, visuals only — no stories or scripts),
each recorded in its own file under `docs/research/`:
`watched-visuals-02-faceless.md` (Faceless Short),
`watched-visuals-03-documentary.md` (Science Documentary),
`watched-visuals-04-motivation.md` (Motivation),
`watched-visuals-05-finance.md` (Finance Authority),
`watched-visuals-06-storyteller.md` (Storyteller),
`watched-visuals-07-comedy.md` (Visual Comedy). §§2–7 below are now
OBSERVED, rewritten from those files — nothing in §§2–7 remains a
reconstruction. Every section keeps a "Corrections to the old
reconstruction" note naming what the watch overturned. The reconstructed
shot lists and measurement tables are superseded and kept only where a
section says so (long-form chapter shape in §1).

**Observed vs reconstructed, per system:**

| System | What was directly observed | What is reconstructed |
|---|---|---|
| Zack D. Films | **WATCHED LIVE 2026-11-29, frame by frame** — two 9:16 Shorts (0:35, 28M views; 0:33, 17M views), then 20 more in Latest order 19:59–20:14 EST. Shot counts, cut rhythm, framing, camera moves, text size/position, palettes — all measured from the watched frames (see §1 "Observed"). | Channel stats (29.7M subs) and the long-form chapter shape — from published sources, not observed |
| Crayo.ai | **WATCHED LIVE 2026-11-29 21:57–22:12 EST** — 10 faceless Reddit-story / fake-text Shorts (see `watched-visuals-02-faceless.md`). Full-bleed gameplay + overlaid text, three text treatments, no gameplay cuts, seamless loop 9/10. | Nothing in §2 remains reconstructed |
| Kurzgesagt / documentary | **WATCHED LIVE 2026-11-29 21:57–22:14 EST** — 10 Shorts in full, in Latest feed order (see `watched-visuals-03-documentary.md`). Title card in first ~2 s, 2–4 diagram/scale beats, payoff in last ~10–15%, burned-in type as graphic object. | Nothing in §3 remains reconstructed |
| Hormozi / motivation | **WATCHED LIVE 2026-11-29 21:57–22:13 EST** — 10 Shorts in Latest order, each through at least once (see `watched-visuals-04-motivation.md`). White bold lowercase default captions, yellow reserved for money/quotes, no zoom drift, punch-ins and jump cuts only. | Nothing in §4 remains reconstructed |
| Finance authority | **WATCHED LIVE 2026-11-29 21:57–22:16 EST** — 10 Shorts, 5 MagnatesMedia + 5 ColdFusion (see `watched-visuals-05-finance.md`). No charts, maps or presenter; numbers as giant headlines or spoken only; two text systems. | Nothing in §5 remains reconstructed |
| True-crime storyteller | **WATCHED LIVE 2026-11-29 21:57–22:18 EST** — 10 Shorts (see `watched-visuals-06-storyteller.md`). Official host system as the base; the "JCS" Shorts are re-uploader clips, not one system — JCS has no Shorts tab. No push-ins, no silence, no music. | Nothing in §6 remains reconstructed |
| Wordless visual / comedy | **WATCHED LIVE 2026-11-29 21:57–22:06 EST** — 10 Shorts, 5 Zach King + 5 Khaby Lame (see `watched-visuals-07-comedy.md`). Plain ordinary opening frame, static camera, one-way reveal/departure — no seamless loop in 9/10. | Nothing in §7 remains reconstructed |

**Measurements that ARE grounded:** caption text size/position as % of frame
height come from the watched frames (§1: ~1/12 of frame height, ~15–20% up
from the bottom; §4: 1–4 words/group, swap every ~0.8–1.0 s, position
48–66% height, ~100% face time) and from the caption spec
(`docs/CAPTION-MONEYPRINTER-SPEC.md` §2, which pins size_ratio and
margin_v_ratio per template); Crayo font/case/highlight/animation values
come from Crayo's own gallery page. Cuts-per-minute and B-roll % are working
ranges from practitioner guides, labelled as such everywhere they appear —
never presented as measured frame counts. Where a watched file gives a count
(9 of 10, 3 of 5, 2–4 beats per video), the count is from the 10 videos
watched, not a population claim.

**Sources (public, accessed 2026-11-29):**

- Crayo caption styles gallery — https://crayo.ai/caption-styles (32 styles,
  fetched 2026-11-29; every style's font, case, highlight, animation and
  grouping as published)
- Crayo Classic caption style — https://crayo.ai/caption-styles/classic
  (SF Pro Display Bold, sentence case, layered black shadow, line fade-in)
- Crayo podcast clipping — https://crayo.ai/use-cases/podcast-clipping
  (AutoClip moments, AI Reframe speaker tracking, animated captions + title)
- Crayo review (2026) — https://www.topai-tools.org/tools/crayo-ai
  (faceless formats: Reddit stories, fake texts, split-screen gameplay)
- Crayo review / flagging risk — https://creatortribune.com/crayo-ai-review/
  (shared gameplay library, default-voice sameness, unoriginal-content risk)
- Zack D. Films AI generator SKILL.md —
  https://github.com/anil-matcha/zack-d-films-ai-video-generator/blob/HEAD/SKILL.md
  (clay/plasticine 3D, subsurface scattering, ambient occlusion, cross-sections,
  cuts every 2–4 s, zoom-ins on key beats, screen shakes between scenes)
- Taletok, "How to Make Videos Like Zack D Films With AI in 2026" —
  https://taletok.io/blog/how-to-make-zack-d-films-style-videos-with-ai/
  (hook mid-story, 500-char scripts ≈ 25–40 s, payoff before the end)
- GetZiztu, "Zack D Films Style Videos" —
  https://getziztu.com/reel-factory/zack-d-films-style
  (macro close-ups, slow push per shot, hard cuts, bright clean light, glowing
  rim, calm narrator ≈170 wpm, big white caption lines, ending question)
- PandaStudio, "The Hormozi caption style, measured frame by frame" —
  https://www.writepanda.ai/blog/hormozi-style-shorts-editing/ (via
  `docs/research/tiktok-shorts.md` §2: 1–4 words/group, median 3, swap every
  ~0.8–1.0 s, mixed-case white, position 48–66% height, ~100% face time)
- `docs/research/faceless-youtube.md` §§1.5, 5, 7 (Kurzgesagt, B-roll shares,
  cut rates), `docs/research/tiktok-shorts.md` §§2–3, 6, 9,
  `docs/research/captions-editing.md` §§1–2,
  `docs/CAPTION-MONEYPRINTER-SPEC.md` §2 (template params).
- **Watched 2026-11-29 21:57–22:18 EST (60 videos, §§2–7 source of record):**
  `docs/research/watched-visuals-02-faceless.md` through
  `watched-visuals-07-comedy.md` — video lists, links, view counts and the
  corrections to the old reconstructions, per system.

---

## 1. Zack D. Films style — glossy 3D what-if

**Channel:** Zack D. Films, ~29.7M subs, ~83.3B total views (2026-11-16).
Long-form what-if ~10 min, 19 chapters (~30 s each); Shorts ~25–40 s.
**What a frame looks like:** a polished, stylised 3D scene — smooth
clay/plasticine materials with subsurface scattering, crisp ambient occlusion,
vibrant rim light, cinematic depth of field. The camera is usually CLOSE: an
extreme macro of a texture/liquid/organ, or a medium 3D shot of a character in
a clean, bright, near-empty space. Backgrounds are soft gradients, not busy
sets — the subject fills 60–80% of frame width. Cross-section / x-ray cutaway
shots make invisible processes visible (inside the body, inside a machine).
Colour: saturated, warm key light + cool rim, high contrast, clean whites.

**Observed — watched live, frame by frame, 2026-11-29 19:35–19:39 EST.**

| Video | Shots | Rhythm |
|---|---|---|
| "What If You Dug Through The Earth" (0:35, 28M views) | ~8 | ~4.4 s each |
| "What If You Hit Absolute Zero?" (0:33, 17M views) | ~10 | ~3.3 s each |

- Framing: almost every shot is ONE subject, dead-centre, filling 60–90%
  of frame height, tight headroom. Wide shots are rare. Shot progression:
  wide → medium → tight → macro → abstract.
- Camera: mostly locked-off/static per shot. Movement lives in the subject,
  the material change, or a slow in-shot drift — no orbit, no whip-pan, no
  handheld shake. Observed moves only: slow push-in/tilt-down, slow floating
  drift through a field, vertical track down with the subject while the
  background scrolls.
- Cuts: hard cuts only, no fades/dissolves/wipes. Transformations (freezing,
  shattering, melting) happen IN PLACE in the same framing — the cut is
  replaced by a material/effect change. Longest held shot ~7 s, where the
  change is a label and the subject melting, not a cut.
- Render look: stylised-realistic, NOT photoreal. Skin smooth, slightly
  plastic, soft features; hair, fabric, metal clean and glossy, not grainy.
  Lighting bright, even, high-key; flat background, almost no cast shadow;
  warm practical glow where the scene needs it. Materials are the main
  storytelling device: granular displaced dirt/rock, hi-vis fabric, painted
  machine metal, emissive lava, glossy molecules, matte frosted ice, wet
  glossy tissue. Shallow depth of field in macro shots.
- Colour: each video owns ONE palette — warm/earthy (browns, ochre,
  rust-red, saturated orange + yellow, one cool blue glow as contrast) or
  cold/monochrome-blue (flat bright blue, pale blue-white frost, white ice,
  pink/red tissue as the only warm accents).
- On-screen text: one caption at a time, 2–4 words, bold white rounded
  sans-serif, thick black outline, centred in the lower third (~15–20% up
  from the bottom), large (~1/12 of frame height), changing every 2–3 s
  with each shot/phrase. No title card, no lower-third, no end card.
  In-video labels only where the scene needs them (e.g. a depth label with
  a down-arrow).

**Corrections to the reconstruction below:** the old "short fade/wipe/
slide/circle-open transitions" claim was wrong — hard cuts only. Caption
position/size were lower-middle ~60–65% / 5.2–6.2% in the reconstruction —
observed is lower third ~15–20% up / ~8.3%. Cut rhythm was "every 2–4 s" —
observed is 3–4 s. The reconstructed shot list that follows is superseded
by the observed list above and kept for the long-form chapter shape only.

**20-video watch — 2026-11-29 19:59–20:14 EST (first 20 Shorts in Latest
order, watched one after another). Confirms and extends the 2-video
findings above.**

What stays the same in all 20 (the core):
- Same stylised human models in every video (same man and woman, often
  white t-shirts, jeans, red/brown shoes). Same look, every time.
- A flat teal/cyan studio background alternating with ONE detailed
  interior or exterior per video. Never more than one real location per
  idea.
- Static camera, shot changes only by hard cuts — close-up, medium,
  top-down, low-angle. Shallow depth of field, blurred
  foreground/background layers.
- Slow, deliberate hand and body gestures — not fast camera moves. The
  motion is in the hands and the subject.
- THE CAPTION IS IDENTICAL IN ALL 20: white bold rounded sans-serif, black
  outline, centred lower third, 2–4 words per frame, changing every few
  seconds. It sometimes drops out entirely in purely visual or opening
  frames, and a single word is sometimes set larger. This confirms the
  template rule: captions are shared across templates; the visual is the
  differentiator.

What changes (the variables, one of each per video):
- The physics set: fire, snow, flight, recoil, drilling, cutting,
  heating, electricity, floating, rotation, shattering, melting.
- THE SCALE TRICK — the key device for making an idea visible: macro (a
  flea made huge, tweezers placing a tiny horseshoe), miniature (a tiny
  chef inside a microwave), cosmic (a DNA helix flying past planets), or
  human-scale comparison (a small batter against a stadium crowd, a giant
  foreground leg against a small background guard).
- Geometry of the key object: torus (bagel), glass cylinder (revolving
  door), sphere (lamp), helix ribbon (DNA), tiled grids, receding roads
  and cinema rows, cross-sections and cutaways.
- On-screen math is RARE and only ever a prop: prices on tags, a
  speedometer (0–240 km/h), a phone UI (time, missed calls), a fridge
  clock, a status panel. Most videos have no numbers at all — scale is
  shown by comparison, not by figures.
- Length: 21–31 s for most; ~53–57 s for the ones with more cuts and
  locations (car, dog, theatre).

**Shot list (reconstructed from the replication guides, ≈ timestamps for a
~35 s Short — superseded by the observed list above):**

| ≈ time | Frame |
|---|---|
| 0:00–0:02 | Hook frame: subject ALREADY in motion (a hand lifting, liquid pouring, a body mid-action). Macro close-up, subject centre-frame, ~70% of frame width. First caption line already on screen. |
| 0:02–0:06 | Cut to a second angle of the same subject (wide establishing → close-up detail is the 2-shots-per-beat rule). Slow push-in across the shot (100% → ~108%). |
| 0:06–0:12 | New scene, hard cut. Cross-section view: the inside of the thing, glowing edges, tiny scale reference (a pod, a cell, a person) for scale. Caption highlights the number. |
| 0:12–0:20 | Conflict beats: one new 3D angle every 2–4 s; each cut lands on a new sentence. Zoom-in (punch to ~115–120%) on the impact beat — the twist or the number. |
| 0:20–0:30 | Payoff scene: the resolution rendered as a single clear image (the thing working, the outcome visible). Camera holds, slow drift only. |
| 0:30–0:35 | Closing frame: same subject as the hook, reframed — the end rhymes with the start (loop-friendly). On-screen question for the comments. |

**Measurements (OBSERVED from the two watched Shorts, except where noted):**

- Text: one caption at a time, 2–4 words, bold white rounded sans, thick
  black outline, centred in the lower third ~15–20% up from the bottom,
  ~1/12 of frame height (~8.3%, ≈160 px at 1920h), changing every 2–3 s.
- Cuts: hard cuts only; ~8 shots in 35 s (~4.4 s each), ~10 shots in 33 s
  (~3.3 s each). Transformations happen in place instead of a cut.
- Visual mix: ~100% custom 3D animation, 0% stock, 0% stills. Every second
  is a rendered scene; there is no talking head and no B-roll in the stock
  sense.
- Camera: locked-off per shot. Observed moves only: slow push-in/tilt-down,
  slow floating drift, vertical track down with the subject. No orbit,
  whip-pan, or handheld shake.
- Colour: one palette per video (warm/earthy OR cold monochrome-blue, see
  Observed above); blacks stay clean, never crushed to mud.
- Captions: one caption at a time (maps to P0 `bold_pop`: Anton, active-word
  accent, scale 118%).
- Sound: calm narration, quiet score ducked under the voice (pace not
  measured from the watched frames).
- Anti-pattern (observed in the wild): a what-if script over generic stock
  footage reads as AI slop — the audience expects the distinctive 3D look,
  and the swap-the-noun test fails instantly.

**What our pipeline can and cannot do:** we have no 3D renderer and no
Veo/MuAPI key, so our `zack-d-style` template reproduces the EDITING grammar
(cut every 2–4 s, punch-in on the number, kinetic captions, payoff before the
end, loop-rhyme closing) over generated base segments — it does NOT produce
clay 3D frames. The template's prompt block says so plainly to the LLM: write
for a 3D-animated look the editor cannot render, and the render uses colour
segments as stand-ins. Never claim a render is 3D animation when it is not.

---

## 2. Crayo.ai style — faceless short, template-driven

**OBSERVED — watched live 2026-11-29 21:57–22:12 EST, 10 faceless
Reddit-story / fake-text Shorts** (see
`docs/research/watched-visuals-02-faceless.md` for the video list, links and
view counts). Visuals only — no stories or scripts. This section replaces
the §2 reconstruction.

**What a frame looks like:** vertical 9:16, full-bleed gameplay, text
overlaid on top — never a side-by-side split, never a presenter, never a
camera cut in the gameplay. Gameplay is the background; text is the
foreground. Two flat layers only (gameplay + text), no depth, no 3D text, no
animated characters. Text is always high-contrast and centred or in the
upper third, sized to be readable on a phone without pausing. Minecraft
parkour in 9 of 10: blocky, saturated, low-resolution / heavily compressed,
with lava, ice, sandstone and grass as the recurring palettes.

**What stays the same in all 10:**

- One continuous first-person forward run: the camera always moves forward,
  jumps, climbs or falls; it never pans to a new scene, never zooms as a
  camera move, and there are no wipes, fades or transitions.
- No cuts in the gameplay at all (except #8, where the real-life footage is
  segmented) — the motion is the continuous forward run plus the text layer
  changing.
- The Short loops seamlessly — the end returns to the start with no end card
  in 9 of 10.
- Exactly three text treatments recur, and every video uses one of them (or a
  card-then-captions hybrid, #4 and #7): (a) a static Reddit-post screenshot
  on a white card; (b) large word-by-word captions, white with a thick black
  outline; (c) a fake-chat screenshot, bubbles popping in and scrolling up.

**What changes:**

- Text mode and highlight: Reddit card (#1, #4, #7) vs. captions (#3, #4,
  #6, #7) vs. chat (#2, #5, #8, #9, #10). Caption highlight is yellow in #3
  and #4, pink/magenta in #6, yellow-on-a-dark-bar in #7, absent in #1, #2,
  #5, #8, #9, #10.
- Caption placement: dead centre (#3, #6) vs. lower third / lower-middle
  (#4, #7) vs. a chat card in the upper third (#2, #5, #8, #9, #10).
- Motion in the text layer: static card (#1), slow pan/zoom on a static
  screenshot (#5), bubble pop-in + upward scroll (#2, #10), phrase-by-phrase
  caption swap (#3, #4, #6, #7), rapid hard swap of whole chat cards (#8,
  #9).
- Gameplay palette and terrain: lava orange (#4, #6, #7), ice blue/green
  (#3), sandstone/desert (#2, #7), grass/sky (#5, #9), and the single
  real-life daylight playground in #8. Resolution varies widely — #6 and #10
  very blurry/pixelated, #1 and #3 comparatively sharp.
- Length: 0:17 (#9) to 2:52 (#4). Small watermarks only in some (CapCut in
  #5, an owl avatar in #2).

**Measurements (observed):**

- Text: one of three treatments per video (see above); one style for the
  whole video, never changing mid-video except the card-then-captions
  hybrid. Highlight colour varies (yellow, pink/magenta, yellow-on-dark-bar,
  none) — not one fixed accent. Placement varies (centre vs. lower third vs.
  upper-third chat card).
- Cuts: none in the gameplay — the "cuts every 1–3 s" claim does not apply
  to this faceless format; the text layer changes instead.
- Visual mix: ~100% continuous gameplay run + overlaid text, 0% stills, 0%
  motion graphics beyond the text.
- Zooms: none as a camera move; the only zoom observed is a slow pan/zoom
  on a static screenshot, inside the text layer.
- Colour: the gameplay's own saturated palette; white text with a thick
  black outline; highlight yellow / pink-magenta / yellow-on-dark-bar / none.
- Captions: maps to P0 `karaoke_fill` (line visible, spoken word marked).
  Our `crayo-style` template uses `karaoke_fill`.
- Sound: AI voiceover (one consistent voice per video) — the template
  requires a specific script (numbers, names, a real payoff).

**Corrections to the old reconstruction:**

1. Split screen → full-bleed overlay. Two layers, not two panes. The old
   "split screen — top half text / bottom half gameplay" description was
   WRONG.
2. No cuts in the gameplay at all (except the real-life outlier #8) — the
   "AutoClip cuts every 1–3 s" claim does not apply to this faceless format.
3. Caption highlight colour varies (yellow, pink/magenta, yellow-on-dark-bar,
   none) — not one fixed accent. Placement varies too.
4. The gameplay loop is seamless in 9 of 10 — the loop-friendly ending is
   real and observed, not assumed.

**What our pipeline can and cannot do:** we reproduce the caption grammar
(line-visible + spoken-word mark, one style per video) and the overlay
structure (text beats over a continuous base run). We do NOT have shared
gameplay footage and do not pretend our colour segments are gameplay.

---

## 3. Documentary / Kurzgesagt style — flat-vector science

**OBSERVED — watched live 2026-11-29 21:57–22:14 EST, 10 Shorts in full, in
the channel's Latest feed order** (3 sponsored non-Kurzgesagt Shorts in the
feed were skipped, not counted), sampled at ~0%, 25–30%, 50–60%, 85–97% of
each video (see `docs/research/watched-visuals-03-documentary.md`). All 10
are 1:09–1:22 long. Visuals only — no science or scripts. This section
replaces the §3 reconstruction.

**What a frame looks like:** 100% custom flat vector animation — solid
colour fields, no gradients except in title type and glow halos, no
photographic texture, no outlines or thin dark outlines only on figures;
faces are simple (dot eyes, small mouths, pink cheeks). One idea per frame,
centred: a single focal object (planet, packet, brain, fridge, figure) at
35–70% of frame width, surrounded by 30–80% flat negative space. Figures
are routinely cropped at the shoulders, waist or frame edge.

**What stays the same in all 10:**

- The "cut" is a scale shift, not an edit: person → organ → cell →
  molecule, object → planet → system, or the reverse (Earth → leaf →
  candle; fridge → tiny dot in a void). Zooming, panning and objects sliding
  in replace hard cuts in 8 of 10 videos.
- Burned-in type is a graphic object, not a caption: huge bold rounded
  sans-serif, usually in a coloured pill, ribbon, cloud or speech bubble
  with a drop shadow, placed at the top or centre and sized at 15–90% of
  frame width. A small grey grant pill ("This short was made possible
  through a grant by the Gates Foundation") appears at the top of the food
  videos (#1, #5, #9).
- Diagrams are drawn, not photographed: flat maps (world, choropleth),
  cross-sections with parts exposed (fridge coil, bladder, bone), magnifier
  circles, curved rotation arrows, dimension lines ("1 m", "6 Watt"),
  counters ("100,591,304", "18,000 Children") and pill labels with leader
  lines/pointer tails.
- Colour logic: one saturated ground colour per scene (pink, yellow, dark
  navy, purple, cyan), with a single complementary accent (magenta on cyan,
  yellow on purple, pink on dark navy). Figure-vs-ground contrast is always
  high; data is often encoded by colour alone (choropleth map, red vs green
  halves).
- YouTube auto-captions (white bold, black outline, bottom centre, up to two
  lines) are present on every video and are visually separate from the
  burned-in graphics.
- Pacing: a huge title card in the first ~2 seconds, 2–4 diagram/scale beats
  in the middle, and a single payoff image in the last ~10–15% — usually the
  opening object returned at a new scale, shrunk to a dot, or replaced by an
  oversized object (food packets, unicorn, medicine box).

**What changes:**

- Palette per topic: space videos dark navy/cyan/magenta (#2, #7); food
  videos bright yellow/pink/blue (#1, #3, #5); body/brain videos dark
  purple/navy with hot pink/teal (#6, #8, #9, #10); #4 alone swings from
  high-key cyan to dark purple to magenta-pink.
- Amount of burned-in text: #1, #3 and #5 are text- and number-heavy
  (tables, counters, pill lists); #4, #7 and #10 carry almost no burned-in
  text after the title, letting the image and scale do the work; #8 has no
  diagrams at all, only scale and mirroring.
- Framing extremes: #3 and #9 fill the frame edge-to-edge with a face, a map
  or cells (no negative space), while #2, #4, #6 and #8 leave up to ~80% of
  the frame empty around a tiny central object.
- Payoff type: return-to-planet (#2), shrink-to-a-dot (#4), oversized
  product stack (#3, #5, #9), whimsical full-frame creature (#8), bookend
  return to the opening figure (#10).
- Source material: #1, #3 and #5 visibly reuse the same flat food-packet,
  table and map artwork — cut-downs of longer videos — whereas #2, #4, #6,
  #7, #8, #9 and #10 read as self-contained Shorts with a single visual arc.

**Measurements (observed):**

- Text: burned-in type is a graphic object (15–90% of frame width), in a
  pill / ribbon / cloud / speech bubble. Amount varies by video:
  text-heavy (#1, #3, #5) vs. near-wordless after the title (#4, #7, #10).
  The old "text on screen is rare" claim only holds for the second group.
  The separate auto-caption track is white bold, black outline, bottom
  centre, up to two lines.
- Cuts: scale shifts, not edits — 2–4 diagram/scale beats per 70–82 s
  Short. The old "0–1 scale shifts in a 60 s Short" estimate was too low.
- Visual mix: 100% custom animation, 0% stock, 0% stills.
- Zooms: zooming and panning ARE the edit (the scale shift); no punch-ins.
- Colour: one saturated ground colour per scene + one complementary accent;
  no teal/orange grade, no vignette.
- Captions: none burned in as a caption track on the real channel — the
  burned-in type IS the graphic. Our `documentary-style` template maps to
  P0 `clean_lower` (small, static, sentence case, bottom) as the least
  intrusive muted-viewing track; the prompt block tells the LLM the
  burned-in type is a graphic object and the subtitle track is separate.
- Sound: calm narration, long sentences with pauses; music near-silent or
  absent.
- Pacing: title card in the first ~2 s; payoff in the last ~10–15% (at
  ~85–97% of the video), often the opening object at a new scale — not
  withheld to a final third in the long-form sense.

**Corrections to the old reconstruction:**

1. Confirmed: scale shift as the "cut" — zoom chains, not edits (8 of 10).
   The "0–1 scale shifts in a 60 s Short" estimate was too low: these 70–82 s
   Shorts run 2–4 diagram/scale beats each.
2. Burned-in type is NOT rare: in the text-heavy videos (#1, #3, #5) pills,
   counters and lists dominate the frame. The old claim "text on screen is
   rare and diagrammatic" only holds for #4, #7, #10. The template must allow
   both modes (text-heavy diagram vs. near-wordless scale).
3. The title card is huge and in the first ~2 seconds in every video —
   15–90% of frame width, top or centre, often in a pill/cloud/ribbon. The
   old shot list had "no caption, no title card" for the hook — wrong for
   Shorts.
4. YouTube auto-captions are a separate layer on every video (white bold,
   black outline, bottom centre) — distinct from the burned-in graphics.
5. The payoff is in the last ~10–15%, and is often the opening object at a
   new scale — not withheld to a final third in the long-form sense; in a
   70–82 s Short the payoff lands at ~85–97%.

---

## 4. Motivation / Hormozi style — talking-head punch

**OBSERVED — watched live 2026-11-29 21:57–22:13 EST, 10 Shorts in Latest
order**, each through at least once (several looped), pausing at multiple
timestamps (see `docs/research/watched-visuals-04-motivation.md`). Visuals
only — no advice or scripts. This section replaces the §4 reconstruction.
The PandaStudio frame-by-frame measurement cited in the old §4 (1–4
words/group, swap every ~0.8–1.0 s, position 48–66% height, ~100% face time)
is confirmed by the watch and kept below.

**What a frame looks like:** 9:16 vertical, one speaker centred and
dominating the frame, face-to-camera, white tank top (except #3's plaid
shirt), dark background, high contrast with warm skin tones, a wooden desk
or stage table across the bottom in the seated/stage clips.

**What stays the same in every video:**

- Captions centred in the lower-middle of the frame, white sans-serif with a
  black drop shadow/stroke, 1–4 words per screen, swapping about every
  second.
- Zero B-roll — 100% face time (plus hands, a mic, or a second person in the
  stage clips). The punch comes from the speaker's face, hands and caption
  swaps, not from cutaway footage.
- Studio clips build to one late payoff (final ~10–15 seconds), then loop.

**What changes:**

- Framing: tight close-up (#1, #4, #8, #10), medium desk shot (#2, #5, #7),
  static medium table shot (#6), full-body stage (#3), split-screen Q&A
  (#3, #9).
- Camera: a single punch-in in most studio clips, tight↔medium jump cuts in
  #1 and #8, no zoom at all in #6, speaker-change cuts in #3 and #9. No
  smooth zoom drift observed anywhere — cuts and punch-ins only.
- Captions: white bold (#1, #4), bold-only emphasis (#5, #8, #10 — key word
  bolder, e.g. "price" in "the high price"), yellow bold italic for money
  figures and quoted phrases (#2, #3, #6, #7, #9 — e.g. "$1.5M", "$39 a
  month", "lawn care"), white italic quotes (#8), a red all-caps hook banner
  (#6: "WHICH BUSINESS SHOULD I START TO REACH $100K A MONTH?"), sparse /
  intermittent captions in #4 (sampled frames with no caption; caption
  confirmed at 0:03).
- Set/props: boom mic prominent in the desk clips (#2, #5, #7, #8, #10),
  absent in #1, #4, #6; cap vs. long hair down; nose strip in the desk
  clips; background shifts from near-black studio to purple stage (#3) to
  light-blue/teal stage (#9).
- Length and rhythm: 0:16 to 1:21; #10 loops the same payoff every 16 seconds
  instead of building to one ending; #9's payoff is driven by dialogue cuts.

**Measurements (observed, confirming the measured study):**

- Text: 1–4 words/group (median 3), swap ~0.8–1.0 s, white bold LOWERCASE
  by default, position 48–66% height, heavy drop shadow, no stroke/box.
  Yellow bold italic is reserved for money figures and quoted speech.
  Emphasis by extra-bold weight alone is a real, common variant. Captions
  are NOT continuous in every video — #4 has gaps with no caption on screen.
  (The popular all-caps yellow-keyword "Hormozi preset" is the imitation,
  not the source — the spec ships BOTH as `hormozi_classic` and
  `hormozi_current`; our `motivation-style` template uses
  `hormozi_classic`, and the prompt block states the yellow =
  numbers/quotes rule, not yellow = every keyword.)
- Cuts: every 1–3 s on idea boundaries (~5–10 cuts per 15 s); cuts on
  meaning, never on a timer.
- Visual mix: ~100% face time, 0% B-roll, 0% stills.
- Zooms: punch-in 110–120% every 3–4 cuts; NO smooth zoom drift — movement
  is punch-ins and jump cuts. Some clips have no zoom at all.
- Colour: dark background, crushed blacks, warm skin — the dark field makes
  white captions pop. High contrast, no grade beyond the set lighting.
- Captions: `hormozi_classic` in our pipeline; the `hormozi_current`
  variant exists for A/B.
- Sound: voice is the product — fast, confident, one idea per sentence;
  no music bed competing with the voice.

**Corrections to the old reconstruction:**

1. The popular all-caps yellow-keyword "Hormozi preset" is confirmed as the
   imitation, not the source: the observed default is white bold LOWERCASE,
   1–4 words, lower-middle over chest/mic, black shadow. Yellow is reserved
   for money figures and quoted speech (yellow bold italic, often in quotes).
   The template keeps the keyword-highlight rule but must state the yellow =
   numbers/quotes rule, not yellow = every keyword.
2. Emphasis by weight alone is a real, common variant (bold key word in an
   otherwise regular group) — the prompt should allow weight emphasis.
3. No smooth zoom drift observed — the old "slow zoom drift runs under
   everything" claim is wrong. Movement is punch-ins and jump cuts.
4. Captions are NOT continuous in every video — #4 has gaps with no caption
   on screen. Captions may drop out.
5. Split-screen Q&A is a real variant (#3, #9) — two-person framing with
   speaker-change cuts, not B-roll.

---

## 5. Finance authority style — calm, stills, headlines

**OBSERVED — watched live 2026-11-29 21:57–22:16 EST, 10 Shorts — 5
MagnatesMedia, 5 ColdFusion** — one after another, pausing at several
timestamps each (see `docs/research/watched-visuals-05-finance.md`).
Lengths are approximate: YouTube Shorts shows no duration, so each length is
the seek position when the video looped back to its opening frame. Visuals
only — no finance content or scripts. This section replaces the §5
reconstruction.

**KEY FINDING — no charts, no maps, no presenter.** None of the 10 videos
contains a moving chart, a graph line, a map, or a presenter speaking to
camera. Numbers are mostly spoken in narration, or shown as giant headline
words. The shared system is instead: vertical 9:16 full-bleed
stills/archival footage, bold condensed type, one saturated accent colour,
and calm 3–6-second holds. The old §5 "chart, map, number rendered large…
70% graphics/maps" description is WRONG for these Shorts.

**What a frame looks like:** a calm, composed frame — full-bleed stills and
archival footage — with the number rendered large as a headline. The speaker
never appears on camera; there is no data visualisation. Colour: muted,
desaturated, documentary — black, white, grey, warm browns, archival colour
— with exactly one saturated accent reserved for the key word or number.

**What stays the same in all 10:**

- Vertical 9:16, full-bleed image; no presenter ever speaks to camera; no
  animated chart, line graph, bar chart, or map appears in any of the 10.
- Numbers are a headline or a spoken line, never a data visualisation: they
  appear huge and centred (Magnates: "$140 million", "108 DAYS", "99%",
  "15 years", "68000"; ColdFusion: "$1 Billion" in a title box), or not at
  all on screen (most ColdFusion percentages).
- Type is bold, condensed, all-caps, centred or lower-third, in 1–3 words per
  line, changing with each narration phrase.
- Motion is calm: still photos with a slow zoom, or archival footage playing
  at natural speed. Nothing whips, spins, or animates a diagram.
- Cuts are tied to the narration, roughly every 3–6 seconds, each shot held
  long enough to read; the calmest holds are 20+ seconds (#9 DeepSeek
  interview).
- Palette is muted/desaturated documentary tones — black, white, grey, warm
  browns, archival colour — with exactly one saturated accent reserved for
  the key word or number.
- No on-screen speaker, no lower-third name straps.

**What changes:**

- Accent colour and type treatment by channel: Magnates uses red and gold
  (#1–3) or magenta (#5), with giant headline cards and yellow-on-black label
  bars; ColdFusion uses bright green or yellow as a single highlighted word
  inside white bold captions with a black outline.
- Subtitles: Magnates is inconsistent — #1–3 have no burned-in subtitles at
  all (headline cards instead), #4 uses white bold outlined subtitles, #5
  uses black text on white pills. ColdFusion is consistent — white bold
  outlined captions with a green/yellow highlight word in all five.
- Framing: Magnates builds headline cards around a cut-out portrait or
  product; ColdFusion reuses archival/news footage, letterboxed with a
  blurred fill, sometimes in a red border with a channel bug, and uses plain
  white cards for abstract ideas.
- Numbers: Magnates makes the number the whole frame; ColdFusion usually
  leaves the number in the narration and keeps the caption to words.
- Pacing: Magnates cuts a little faster (3–5 seconds, many cards); ColdFusion
  holds longer, especially on interview and launch-event clips.

**Measurements (observed):**

- Text: bold condensed all-caps, 1–3 words per line, centred or lower-third,
  changing with each narration phrase. Two systems, both real: giant
  headline cards (often no subtitles at all) or consistent white bold
  outlined captions with one green/yellow highlight word.
- Cuts: every 3–6 s, tied to the narration; holds 3–6 s typically, up to
  20+ s on interview.
- Visual mix: ~100% stills/archival footage + type; 0% face time in the
  faceless end of the niche.
- Zooms: slow Ken Burns zoom on stills, or native footage motion — NOT
  punch-ins on numbers.
- Colour: muted documentary palette; accurate colour matters — NO creative
  grade (the spec §4.8 rule: skip grading for documentary/product content).
- Captions: `clean_lower` (the pipeline's small subtitle track); the prompt
  block describes the two observed text systems honestly and does not claim
  a single caption rule.
- Sound: measured, one-idea-per-sentence narration; music 70–90 BPM lo-fi/
  piano, 18–20 dB under the voice, ducked.
- Failure mode: a generic listicle with interchangeable items and stock
  handshakes — the July 2025 "inauthentic content" target. The prompt block
  requires a specific mechanism (not just an outcome) and a number in the
  first line.

**Corrections to the old reconstruction:**

1. No charts/maps/graphs in Shorts — drop the "chart fills the frame; the
   line moves" and "one graphic per claim" language. The visual is
   stills/archival + type.
2. Numbers are headlines, not diagrams: giant centred condensed caps, or
   spoken only. The "number is the largest element after the subject" rule
   survives only in the Magnates headline-card form.
3. Caption system differs by channel: ColdFusion's consistent white-bold +
   green/yellow highlight word is the repeatable caption rule; Magnates'
   headline cards are a separate, card-based mode with no subtitles.
4. The "1 per clip, on the number (slow push to 110%)" zoom rule is wrong —
   motion is slow Ken Burns zoom on stills or native footage motion, not
   punch-ins on numbers.
5. Holds are 3–6 s typically, up to 20+ s on interview — longer than the old
   "charts held 5–12 s" framing suggests for the format as a whole.

---

## 6. True-crime storyteller style — evidence, calm, long holds

**OBSERVED — watched live 2026-11-29 21:57–22:18 EST, 10 true-crime
storyteller Shorts in the YouTube Shorts player**, pausing/sampling at
several timestamps each, lengths/views confirmed on the watch page (see
`docs/research/watched-visuals-06-storyteller.md`). Visuals only — no crime
or script summary. This section replaces the §6 reconstruction.

**PROVENANCE FINDING — read first.** The MrBallen channel (@MrBallen, 11.4M
subs) has an official Shorts tab. The JCS channel (@JCS - Criminal
Psychology, 5.64M subs) does NOT: it shows only Home/Videos, with 25 long
videos and no Shorts tab. The five "JCS" Shorts below are therefore
clips/re-edits of JCS footage and narration posted by other uploaders
(@corrigun, @Vested-c6v, @crimovant, @edakiki) — and their captioning, layout
and grading are the re-uploaders', not JCS's own. The MrBallen five are a
single, consistent official system; the JCS five are NOT one system at all —
three different re-uploader treatments (no captions, huge captions, stacked
title-card slideshow) plus one AI dramatisation, all built from the same kind
of interrogation footage. The template's visual base is the MrBallen host
system; the interrogation footage is the evidence variant.

**What a frame looks like:** the EVIDENCE fills the frame — a photo, a
newspaper, a mugshot, an interrogation room — shown full-frame or in the
middle band, ungraded and source-coloured (flat CCTV grey, faded snapshot
colour, black-and-white print). Dark/muted source material against a bright,
natural host (MrBallen) or flat CCTV light (JCS footage).

**What stays the same across all 10:**

- Vertical 9:16, one calm voice, no music and no sound effects in any
  segment.
- Long holds, not fast cutting: MrBallen is essentially one 2½–3-minute
  take; the JCS clips are one 27–42-second CCTV shot, or a slideshow of
  10–15-second stills.
- A static camera: no pans, tilts, push-ins or punch-ins observed in any of
  the 10. Emphasis comes from holding a frame, a lean-in or hand gesture, or
  a hard cut to a photo/document — never from camera movement.
- Burned-in captions low in the frame (except #6, which has none, and #8,
  which uses one big graphic title instead).

**The MrBallen system (the consistent official one — the template base):**

- Host medium close-up, head-and-shoulders, centred, filling most of the
  frame; plain wall or a full-frame still photograph as backdrop (the
  backdrop changes once or twice per video and does the scene-setting).
- Locked-off static camera; movement is only the host's hands and head
  (lean-in / pointing as the emphasis beat).
- Captions: bold condensed serif, white with the key word in orange, thick
  black outline, lower-centre, 2–4 words per beat; brief moments with no
  caption. Plus a smaller plain white sans-serif line at the very bottom edge
  for conversions (e.g. "(150 miles ≈ 241 km)").
- Evidence photo labelled at top in small white typewriter type, e.g.
  "(REAL PHOTO OF TIMOTHY MOLNAR)" / "(REAL PHOTO OF THE BORDER
  CHECKPOINT)".
- Evidence timing varies: late (#1, #2, #5 — last ~15% in two beats: scene,
  then document), bookending (#3 — photo → host → photo), or never as a
  separate insert (#4 — the backdrop does it).
- Length 2:26–2:59 — near-3-minute monologues, not 60-second Shorts.

**The JCS-footage variants (re-uploader treatments, not one system):**

- #6: one overhead CCTV shot, no cut, no text at all, flat CCTV colour,
  moiré/scanlines visible (footage of a screen).
- #7: one static CCTV medium shot, no cut; huge yellow/white centre-frame
  captions over the subject's face and chest; raw interrogation audio.
- #8: AI dramatisation, not real footage — dark teal cinematic grade, 3–4
  shots held 10–20 s, one big graphic title ("THE WORD I", white with "I" in
  bright blue), loops back to the opening hallway shot.
- #9/#10: fixed three-band stack — title card on top (persistent), evidence
  in the middle band (held ~10–15 s each), white captions in a permanent
  black band below; ends on a long mugshot hold.

**Measurements (observed):**

- Text: bold condensed serif captions on the host system (white, key word
  orange, thick black outline, lower-centre, 2–4 words/beat). Caption style
  is NOT one system across the set: the re-uploader clips show none, huge
  yellow centre-frame, or white-in-black-band.
- Cuts: essentially one take (host, 2½–3 min) or one CCTV shot (27–42 s) or
  stills held 10–15 s. Stillness is the pattern interrupt.
- Visual mix: ~100% primary source (host take, footage, documents, photos),
  0% stock.
- Zooms: none — no push-ins, no punch-ins, no pans, no tilts.
- Colour: source colour, ungraded; dark, muted, archival.
- Sound: one calm voice, continuous; no music, no sound effects. The
  stillness is visual, not audible.
- Pacing niche: `history` (payoff interval 180 s) — the template deliberately
  does NOT apply the 3–4 s short-form payoff rule; a story that rushes its
  evidence reads as slop.

**Corrections to the old reconstruction:**

1. "Slow push into a document so the viewer can read it" — NOT observed.
   No push-ins anywhere. The document is held still, full-frame.
2. "Silence before the payoff line" — NOT observed. The voice is continuous
   in all 10; the stillness is visual, not audible. No music anywhere.
3. The template's visual base should be the MrBallen host system (the only
   consistent official one), with the interrogation-footage/CCTV look as the
   evidence variant — and the JCS re-uploader provenance must be stated, not
   presented as JCS's own Shorts system.
4. Caption style is NOT one system: MrBallen's orange/white serif is the
   official one; the JCS clips show none, huge yellow centre-frame, or
   white-in-black-band — three different re-uploader choices.

---

## 7. Wordless visual / comedy style — the sight is the payload

> Note (2026-12-01): the `comedy-style` video template built from this
> section was removed by user decision — comedy will use the film
> template when it is added; anything that needs real voice from the
> video is a film/ads, not a template. The observations below stay as
> research; they no longer feed a template.

**OBSERVED — watched live 2026-11-29 21:57–22:06 EST, 10 Shorts, 5 Zach
King + 5 Khaby Lame**, each paused at ~0%, 30%, 60%, 90% (see
`docs/research/watched-visuals-07-comedy.md`). Visuals only — no scripts or
jokes. This section replaces the §7 reconstruction.

**What a frame looks like:** vertical 9:16, very short (0:09–0:34; Zach King
all 0:13–0:17, Khaby 0:09–0:34), one performer or one small group, centred
in the frame. The opening frame is a plain, legible, ordinary setup — a room,
a lot, a pitch, a table — readable in one glance; the change is then carried
by the body, an object, or a cut, not by explanation.

**What stays the same in all 10:**

- Opening frame is a plain, legible, ordinary setup, readable in one glance.
- Camera overwhelmingly static: 8 of 10 change only by hard cuts between
  static shots, or by in-frame movement in a single static shot. Only
  sustained camera move in the set: the slow pull-back reveal in the cafe
  video (#4). Only panning: the borrowed match footage in #6.
- No heavy grade or stylised look: the scene's own light does the work —
  bright daylight exteriors, fluorescent gyms, warm bedrooms, flat
  competition light. Colour changes come from a change of location or set,
  not a filter.
- Almost no burned-in text: Zach King has a title pill in 3 of 5 (#1, #4,
  #5) and none in 2; Khaby has no burned-in title in any of the 5 — only
  in-scene graphics (a scoreboard, timers, brand backdrops, a crest).
- **No seamless loop: 9 of 10 do not loop.** Only #3 (microwave) comes close,
  returning to its opening composition, and #10 returns to a mid-video ladder
  shot rather than its first frame. The usual shape is a one-way reveal or a
  departure (empty room, collapsed boxes, crumbs), not a cycle. The loop-rhyme
  claim in the old §7 reconstruction is WRONG for this set.

**What changes:**

- Construction: Zach King builds the trick (multiple setups,
  miniature/scale sets, wall-mounted sets, object swaps by cut, title pills,
  3–5 shots per 13–17 seconds). Khaby mostly borrows a clip or holds one
  static shot and lets a single visual change carry it (1–3 shots, up to 34
  seconds, no titles).
- First-frame state: in 7 of 10 the impossibility is NOT yet visible in the
  first frame (#1, #2, #3, #5, #6, #7, #8); in 3 it is already in motion (#4
  sideways gravity; #9 the line already formed; #10 the painter already
  posed).
- How the change arrives: by cut (#1, #2, #3, #5, #6, #7, #9), by a camera
  pull-back (#4), by a timer/digits changing in a locked-off frame (#8), or
  by the performer moving inside one unchanging frame (#10).
- Light and colour shift most in the Zach King set (daylight lot → dim
  interior; dark microwave → pink miniature; painted studio backdrop) and in
  Khaby's borrowed-versus-staged cuts (overcast match → bright staged pitch;
  warm gym → cooler room), while the single-shot Khaby videos (#7, #10) keep
  one light and one palette from first frame to last.

**Measurements (observed):**

- Text: almost none. A short title-as-premise in a pill at the top is part
  of the Zach King half (3 of 5); the Khaby half carries genuinely no
  burned-in text. The removed `comedy-style` template mapped to P0
  `bold_pop` for captioned comedy (reaction shots, punchline captions) —
  but its prompt block told the LLM: if the moment is visual, write NO
  on-screen words and the render used `captions_mode="none"`.
- Cuts: ~1 per trick (~1 per 3 s); Zach King-style illusion ~0 cuts — the
  frame's content changes instead of the edit. 3–5 shots per 13–17 s
  (trick-builder half), 1–3 shots per video (reaction half).
- Visual mix: 100% found/performed footage, 0% stock, 0% graphics.
- Zooms: none in trick content — scale changes by cut (miniature set in #3),
  not by zoom. The ZoomIn transition override was removed from
  `comedy-style` for this reason (before the template itself was removed
  2026-12-01).
- Colour: the scene's own light; no grade.
- Sound: music/effects only, or deliberate silence (Khaby: the borrowed clip
  is noisy, his half is silent — the drop to silence is the pattern
  interrupt). Silence must be deliberate, never a missing track.
- Loop: one-way reveal/departure, not a cycle — the end frame does NOT rhyme
  with the first. The old two-copy loop test is dropped for this template.

**Corrections to the old reconstruction:**

1. Loop rhyme is NOT the norm — one-way reveal/departure is. The template's
   "end rhymes with the start" rule was dropped when it was rebuilt.
2. The ZoomIn transition override in `comedy-style` is contradicted: no zooms
   observed in trick content (one slow pull-back only). It was removed in
   the rebuild.
3. Title pills exist in the Zach King half (3 of 5) — a short title-as-premise
   at top is part of the format, not "no text except the title-as-premise"
   as an exception. Khaby half: genuinely no burned-in text.
4. Scale change happens by cut (miniature set in #3), not by zoom.

## 8. What the templates take from each system (mapping)

| Template key | System | Caption (P0) | Cut rhythm | B-roll / visuals | Pacing niche |
|---|---|---|---|---|---|
| `zack-d-style` | §1 Zack D. | `bold_pop` | 3–4 s (observed) | 100% custom 3D (stand-in: colour segments) | `what-if` |
| `crayo-style` | §2 Crayo | `karaoke_fill` | 0 cuts in gameplay — one continuous run | full-bleed gameplay + overlaid text (stand-in) | `education` |
| `documentary-style` | §3 Kurzgesagt | `clean_lower` | scale shifts, 2–4 beats per video | 100% custom animation (stand-in) | `documentary` |
| `motivation-style` | §4 Hormozi | `hormozi_classic` | 1–3 s, idea boundaries | 0% B-roll, 100% face (stand-in) | `motivation` |
| `finance-authority-style` | §5 MagnatesMedia etc. | `clean_lower` | 3–6 s, interview holds 20+ s | stills + archival footage + type (stand-in) | `finance` |
| `story-style` | §6 MrBallen host system | `karaoke_fill` | one 2½–3-min take / stills 10–15 s | 100% primary source (stand-in) | `history` |

**Loop/ending honesty (observed, per system):** faceless loops seamlessly
(9 of 10); What-If ends on the payoff with the closing frame rhyming with
the hook; documentary ends on the payoff image in the last 10–15%;
motivation builds to one late payoff, then loops; finance ends on the
consequence; storyteller ends on the payoff line held (or a long mugshot
hold). Visual Comedy does NOT loop — one-way reveal/departure, 9 of 10.

**Stand-in honesty (applies to every template):** our renderer has no 3D
engine, no stock footage (no Pexels key), no real faces, no gameplay library.
Every template renders over per-sentence generated colour-base segments
(labelled `generated_base` in the edit report). The templates reproduce the
EDITING grammar (cut rhythm, caption style/position, zoom rules, colour
discipline, loop ending) — not the footage. A render that claims otherwise is
a misrepresentation, and the judge's swap-the-noun test still applies to the
script.

## 9. Deep dives added

- `data/viral-bank/deep-dives/video-visuals-01-zack-d.md` — Zack D. visual
  system (reconstructed shot list, sources cited).
- `data/viral-bank/deep-dives/video-visuals-02-crayo.md` — Crayo visual
  system (caption gallery observed directly; faceless formats from Crayo's
  own descriptions + independent reviews).
- `data/viral-bank/deep-dives/video-visuals-03-documentary.md` — Kurzgesagt
  visual system (reconstructed).
