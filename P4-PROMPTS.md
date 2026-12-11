# P4 Prompts — Templates as AI-Video Prompts (Rebuild)

Completed 2026-11-29/30. The user corrected P4: a "template" is the ACTUAL
VIDEO RENDER, not only the caption — each template is now a complete
prompt to feed an AI video generator so the AI can generate a video in
that style. The 3D what-if template is built DIRECTLY from frames watched
live in the browser, frame by frame, 2026-11-29 19:35–19:39 EST. The other
six are rebuilt the same way from the research in
`docs/research/video-visuals.md` (visuals first, not script).

Tests: see Verification below. Nothing committed or pushed.

Standing rules: LangGraph is THE orchestrator; Postiz sidecar via API only;
approval gate admin-toggleable, default AUTONOMOUS; no new platform ENABLED;
English only; no music study. Built into the existing workflow, no separate
side system. No AI-video API key exists — no AI video model runs here, so
the prompt is the deliverable; local renders only prove the pipeline still
works. Never claim a video model generated a clip.

---

## 1. The observed visual system (watched live, frame by frame)

Two vertical 9:16 what-if 3D Shorts, watched in the browser 2026-11-29
19:35–19:39 EST: "What If You Dug Through The Earth" (0:35, 28M views)
and "What If You Hit Absolute Zero?" (0:33, 17M views).

- **Framing:** almost every shot is ONE subject, dead-centre, filling
  60–90% of frame height, tight headroom. Wide shots are rare. Shot
  progression: wide → medium → tight → macro → abstract.
- **Camera:** mostly locked-off/static per shot. Movement lives in the
  subject, the material change, or a slow in-shot drift — no orbit, no
  whip-pan, no handheld shake. Observed moves only: slow push-in/tilt-down,
  slow floating drift through a field, vertical track down with the subject
  while the background scrolls.
- **Cuts:** hard cuts only, no fades/dissolves/wipes. ~8 shots in 35 s
  (~4.4 s each) in video 1; ~10 shots in 33 s (~3.3 s each) in video 2.
  Transformations (freezing, shattering, melting) happen IN PLACE in the
  same framing — the cut is replaced by a material/effect change. Longest
  held shot ~7 s, where the change is a label and the subject melting, not
  a cut.
- **Render look:** stylised-realistic, NOT photoreal. Skin smooth, slightly
  plastic, soft features; hair, fabric, metal clean and glossy, not grainy.
  Lighting bright, even, high-key; flat background, almost no cast shadow;
  warm practical glow where the scene needs it. Materials are the main
  storytelling device: granular displaced dirt/rock, hi-vis fabric, painted
  machine metal, emissive lava, glossy molecules, matte frosted ice, wet
  glossy tissue. Shallow depth of field in macro shots.
- **Colour:** each video owns ONE palette — warm/earthy (browns, ochre,
  rust-red, saturated orange + yellow, one cool blue glow as contrast) or
  cold/monochrome-blue (flat bright blue, pale blue-white frost, white ice,
  pink/red tissue as the only warm accents).
- **On-screen text:** one caption at a time, 2–4 words, bold white rounded
  sans-serif, thick black outline, centred in the lower third (~15–20% up
  from the bottom), large (~1/12 of frame height), changing every 2–3 s
  with each shot/phrase. No title card, no lower-third, no end card.
  In-video labels only where the scene needs them (e.g. a depth label with
  a down-arrow).

**What the observation corrected:** the P4 reconstruction claimed short
fade/wipe/slide/circle-open transitions — wrong, hard cuts only. It put
captions lower-middle at ~60–65% from top, 5.2–6.2% of frame height —
observed is lower third ~15–20% up, ~8.3%. It said cuts every 2–4 s —
observed is 3–4 s. All three are fixed in the template, the grammar, and
`docs/research/video-visuals.md` §1 (which now records the live watch).

**20-video watch (2026-11-29 19:59–20:14 EST, first 20 Shorts in Latest
order) — confirms and extends the 2-video findings.** Fixed core, the
same in all 20: the same stylised models (same man and woman, white
t-shirts, jeans, red/brown shoes); a flat teal/cyan studio background
alternating with ONE detailed interior or exterior per video, never more
than one real location per idea; static camera, shot changes only by hard
cuts (close-up, medium, top-down, low-angle), shallow depth of field with
blurred foreground/background layers; slow, deliberate hand and body
gestures — the motion is in the hands and the subject; the caption
identical in all 20 (white bold rounded sans, black outline, centred
lower third, 2–4 words, sometimes dropping out in purely visual or
opening frames, a single word sometimes set larger). Variables, one of
each per video: the physics set (fire, snow, flight, recoil, drilling,
cutting, heating, electricity, floating, rotation, shattering, melting);
the scale trick — macro, miniature, cosmic, or human-scale comparison;
key-object geometry (torus, glass cylinder, sphere, helix ribbon, tiled
grids, receding roads and cinema rows, cross-sections and cutaways);
on-screen math rare and only ever a prop (prices on tags, a speedometer,
a phone UI, a fridge clock, a status panel) — most videos have no numbers
at all, scale is shown by comparison; length 21–31 s (53–57 s for the ones
with more cuts and locations).

---

## 2. What changed

`backend/video_pipeline/video_templates.py` — all 6 `prompt_block`s
rewritten. Each is now a complete AI-video-generation prompt with the same
seven labelled sections, in order: `GENERATE THIS VIDEO` + `FRAMING:`,
`CAMERA:`, `LOOK:`, `COLOUR:`, `RHYTHM:`, `TEXT:`, then `SCRIPT:` (the
narration guidance — the same block also feeds script generation through
`backend/prompts/loader.py:compose_system_prompt(video_template=...)`,
unchanged wiring, followed by the shared `VIDEO_SCRIPT_DELIVERY` rules).

- **Naming/copy (user's rule):** short professional names only, no creator
  names anywhere user-facing, no disclaimers about what a render is not,
  no over-wording. The What-If block lost its "HONESTY: this render has no
  3D engine" paragraph; the Motivation block lost its "the popular preset
  is the imitation" note. Names (from the parallel rename job): What-If,
  Faceless Short, Science Documentary, Motivation, Finance Authority,
  Storyteller. (Visual Comedy was renamed then too; its template was removed 2026-12-01.) Internal keys (`zack-d-style` etc.) and the
  P0 caption key `hormozi_classic` are stable internal identifiers, not
  display copy.
- **What-If grammar + pipeline, corrected to the observed frames:**
  `text_size_pct` 6.2 → 8.3; framing/cut rhythm/transitions/zoom rules
  rewritten (hard cuts only, locked-off, in-place transformations);
  `video_transition_mode` ZoomIn → `None` (the old fade/wipe claim was
  wrong). Caption template, pacing niche, BPM, hold kind unchanged.
- **Other five templates:** prompt text rebuilt as AI-video prompts from
  `video-visuals.md` §§2–6. (Visual Comedy removed 2026-12-01.) Pipeline settings unchanged (caption template,
  MoneyPrinter overrides, pacing niche, BPM, hold kind).

### Template = caption style + visual format (user correction, 2026-11-29)

A template is a caption style + a visual format. Caption styles are
shared across templates by design — several templates use the same caption
font and colour, which is normal. The VISUAL is what differs between
templates (framing, geometry, motion, render look, palette, shot rhythm).
Nothing forces a unique caption style per template.

| Caption style | Templates sharing it | What differs (visual) |
|---|---|---|
| `bold_pop` | What-If | 3D what-if |
| `karaoke_fill` | Faceless Short, Storyteller | full-bleed overlay loop vs evidence holds |
| `clean_lower` | Science Documentary, Finance Authority | flat-vector scale shifts vs headline words |
| `hormozi_classic` | Motivation | — |

Pinned by `backend/tests/test_p4_prompts.py` (`TemplateDefinitionTests`):
4 distinct caption styles across 6 templates; framing, palette, cut
rhythm and zoom rules distinct 6/6; every pair sharing a caption differs
on all five visual prompt sections (framing, camera, look, colour,
rhythm).
- **20-video fold-in (2026-11-29 20:14 EST):** the What-If prompt gained
  a `FIXED CORE` line and a `VARIABLES` section (physics set, scale trick,
  key-object geometry, math as prop only); the grammar gained the same
  models, the teal/cyan studio + one location, the angles
  (close-up/medium/top-down/low-angle), shallow depth of field, slow
  gestures, and the caption dropout rule. No other template changed.
- **Explicit template choice (2026-11-29):** `generate_ai_video` no
  longer applies any default — a missing/empty `video_template` raises
  `ValueError` (HTTP 400) before any rendering. The Studio picker always
  sends the template the user picked (it pre-selects one and shows the
  selection). `DEFAULT_VIDEO_TEMPLATE` remains only as that starting
  selection shown in the UI.
- **Caption labels (2026-11-29):** the niches API now returns
  `caption_label` in plain words alongside `caption_template_key`
  (`backend/niches/bank.py:caption_label`); the influencer form renders
  the label, never a P0 key — no `hormozi_classic` string remains in
  `InfluencerForm.tsx` (helper text and per-niche lines).
- **Pacing reconcile (2026-11-29):** the science 42.0-vs-180.0 drift
  warning came from the intentional test fixture in
  `test_pacing_table_drift_is_reported_never_overwritten`, not a real
  row — the dev pacing table already matched the bank (drift `[]`).
  `backend/niches/bank.py:reconcile_pacing_table` is the explicit,
  human-invoked repair (overwrites drifted rows with bank values,
  source `"bank-reconciled"`); never called at startup or by seeding,
  so a measured tune is never silently clobbered.
- **`docs/research/video-visuals.md` §1:** now records the live watch and
  the three corrections; the reconstructed shot list is marked superseded.
- **Tests:** `backend/tests/test_p4_prompts.py` (new) — every prompt has
  all seven labels in order; no creator names or disclaimers in any
  prompt_block; the What-If prompt carries the observed measurements; the
  What-If grammar/pipeline match the observed frames; the rebuilt prompt
  is still composed into the generation prompt; the What-If template still
  renders a real clip through the local pipeline (canned script + real
  Kokoro TTS). The other five templates render in the existing
  `test_p4_video_templates.py` per-template render tests.

## 3. The six prompts (in full)

### What-If (`zack-d-style`, default)

```
VIDEO TEMPLATE — What-If:
GENERATE THIS VIDEO: vertical 9:16 stylised-realistic 3D short about one 'what if' question. FRAMING: one subject dead-centre, filling 60–90% of frame height, tight headroom; wide shots rare. Shot progression: wide → medium → tight → macro → abstract. CAMERA: locked-off per shot — no orbit, whip-pan, or handheld shake. Movement lives in the subject, the material change, or a slow drift. Allowed moves only: slow push-in, slow tilt-down, slow floating drift, vertical track down with the subject while the background scrolls. LOOK: stylised-realistic, not photoreal — smooth, slightly plastic skin; clean glossy hair, fabric, metal; bright even high-key light; flat background, almost no cast shadow; warm practical glow where the scene needs it. Materials tell the story: granular displaced dirt and rock, hi-vis fabric, painted machine metal, emissive lava, glossy molecules, matte frosted ice, wet glossy tissue. Shallow depth of field in macro shots. COLOUR: one palette per video — warm and earthy (browns, ochre, rust-red, saturated orange and yellow, one cool blue glow as contrast) OR cold monochrome-blue (flat bright blue, pale blue-white frost, white ice, pink and red tissue as the only warm accents). RHYTHM: hard cuts only — no fades, dissolves, or wipes. About 8–10 shots in 35 seconds, 3–4 seconds each; longest hold about 7 seconds. Transformations (freezing, shattering, melting) happen in place, in the same framing — the material changes instead of a cut. TEXT: one caption at a time, 2–4 words, bold white rounded sans-serif, thick black outline, centred in the lower third about 15–20% up from the bottom, about 1/12 of frame height, changing every 2–3 seconds with each shot. No title card, no lower-third, no end card. Labels only where the scene needs one (a depth label with a down-arrow).
SCRIPT: open mid-action on the most dramatic moment — hook in the first second, no greeting, no context. Then context (1–2 sentences, only what raises the stakes), conflict (2–3 sentences: what went wrong, what is at risk), payoff before the end (final sentence: the resolution — end on it, never past it). One quotable number or concrete fact per beat. End with a question for the comments. Short sentences — captions carry 2–4 words per beat.
```

### Faceless Short (`crayo-style`)

```
VIDEO TEMPLATE — Faceless Short:
GENERATE THIS VIDEO: vertical 9:16 faceless short. FRAMING: split screen — the words as text in the top half, one looping base visual in the bottom half; or a speaker reframed centre by face tracking. CAMERA: locked-off; the motion is the looping visual and the scrolling text, not the camera. LOOK: the footage's own colour, no grade; clean, readable, one visual anchor throughout. COLOUR: white captions plus one accent (green for the spoken word), never a rainbow. RHYTHM: the faceless form has almost no cuts — the visual loops and the text scrolls; the clip form cuts on idea boundaries every 1–3 seconds. Hard cuts only. TEXT: one caption style for the whole video, never changing mid-video — full lines with the spoken word marked, sentence case, soft shadow, fade-in. No title card, no outro card; end on the payoff line over the looping visual.
SCRIPT: hook in the first line — a question, a number, or a contradiction; no greeting, no summary. One idea per sentence; each sentence is one text beat the viewer reads while the visual loops. A specific, checkable fact in every beat (a number, a name, a date) — generic lines read as unoriginal. End on a payoff line that delivers what the hook promised.
```

### Science Documentary (`documentary-style`)

```
VIDEO TEMPLATE — Science Documentary:
GENERATE THIS VIDEO: vertical flat-vector science animation. FRAMING: one focal object per frame, huge, centre-frame, on a flat-colour field with generous negative space. Scale is the argument: the same scene re-framed at bigger scales (object → planet → system). CAMERA: slow continuous zoom-outs are the scale shifts; no punch-ins, no cuts in the conventional sense. LOOK: flat vector, bold simple shapes, clean edges; no photorealism, no stock, no talking head. COLOUR: one limited flat palette — deep blue field, warm orange focal object, high figure/ground contrast; no teal-orange grade, no vignette. RHYTHM: continuous animation; one scale shift every 60–90 seconds; long holds so each diagram reads. TEXT: almost none burned in — labels and numbers only, large (about 6–8% of frame height), flat sans, white or palette accent, beside the object; a small static subtitle track at the bottom for muted viewing.
SCRIPT: open with one object or fact, huge and simple — the image is the hook, so the first sentence must name something the viewer can picture clearly. Build by scale: start close, pull back to the system it lives in, then the bigger system. One mechanism per beat, explained with a concrete picture, not an abstraction. Withhold the payoff to the final third — the middle must earn the wait. End in silence: one short closing line, then stop. Long sentences with pauses are correct here; never write 1–3-word punch beats.
```

### Motivation (`motivation-style`)

```
VIDEO TEMPLATE — Motivation:
GENERATE THIS VIDEO: vertical talking-head punch clip. FRAMING: the speaker fills at least 60% of frame height, medium shot to tight close-up, dark high-contrast background, crushed blacks, warm skin tones. CAMERA: a slow zoom drift runs under everything so the frame never freezes; jump cuts between medium and tight close-up on idea boundaries; punch-in to 110–120% every 3–4 cuts. LOOK: high contrast; the set lighting is the grade. COLOUR: dark field, warm skin — the dark background makes white captions pop. RHYTHM: a cut every 1–3 seconds on idea boundaries, never on a timer; one finished aphorism every 4 seconds. TEXT: 1–4 words per caption group (median 3), the whole group swapping at once about every 0.8–1.0 seconds, mixed-case white bold geometric sans, heavy drop shadow, no box, centred on the speaker's chest about 48–66% down the frame; emphasis by extra-bold weight only. Caption on screen from frame one. No outro card.
SCRIPT: open with a provocative statement or question — a finished, quotable idea in the first line, never a greeting. Then one complete aphorism every 4 seconds: each beat self-contained, specific, usable (a number, a rule, a contradiction), not a platitude. Twelve beats in about 50 seconds is the density to aim for. No listicle cadence, no filler sentences between ideas. End on the strongest aphorism; no outro, no CTA card.
```

### Finance Authority (`finance-authority-style`)

```
VIDEO TEMPLATE — Finance Authority:
GENERATE THIS VIDEO: vertical calm finance explainer. FRAMING: a chart, a map, a photo, or archival footage fills the frame — the data is the subject; the speaker, if any, is small or absent. CAMERA: still; one slow push to about 110% on the hook number per clip. LOOK: muted, desaturated, documentary; accurate colour, no creative grade. COLOUR: dark blues and greys, white text, one accent (gold or green) reserved for the number. RHYTHM: a cut every 4–6 seconds; charts held 5–12 seconds, long enough to read. Hard cuts only. TEXT: full-line subtitles, 5–8 words, bottom third, small (about 3.4% of frame height), sentence case, no animation — except the hook number, rendered large centre-frame.
SCRIPT: open with a scale fact — one number in the first line ('$1', '3×', '$40,000 a year') that makes the story feel enormous. Then explain a specific mechanism, not just an outcome: how the money moves, who gets paid, what breaks. One claim per beat, and every claim checkable (a number, a date, a named company). End on the consequence: what happens next, in one sentence.
```

### Storyteller (`story-style`)

```
VIDEO TEMPLATE — Storyteller:
GENERATE THIS VIDEO: vertical evidence-first story. FRAMING: the evidence fills the frame — a document page, footage, a photo, a map. CAMERA: long static holds; a slow push-in into a document so the viewer can read it; never a punch-in. LOOK: the footage's own colour, desaturated by age and source; dark, muted, archival; no grade, no glow. COLOUR: source colour, ungraded. RHYTHM: long holds, 5–15 seconds per piece of evidence; 2–4 cuts in a 60-second short, each on a new piece of evidence. Stillness is the emphasis. TEXT: captions as a quiet subtitle track at the lower-middle, minimal, never covering the evidence.
SCRIPT: open on the evidence — the first sentence names a specific document, recording, or moment (a date, a place, a name); never a greeting, never a summary of what the video will cover. Show-then-tell, three times: present one piece of evidence, let the viewer form a suspicion, then confirm or correct it. Short sentences; long pauses before the important line — write the pause in as a sentence break, not as filler. Never sensationalise: a claim that cannot be sourced to the evidence named gets cut. End on the payoff line, held — one sentence that reframes everything before it.
```


---

## 4. Verification

- `backend/tests/test_p4_prompts.py`: **10 tests OK** (7 AI-video-prompt
  tests incl. the real What-If render test + 3 template-definition tests),
  run 2026-11-29 ~20:16 EST after the 20-video fold-in, and re-run by the
  verification worker against the latest code:
  `.venv/bin/python -m unittest backend.tests.test_p4_prompts -v`
  → `Ran 10 tests in 138.756s — OK` (Kokoro up, nothing skipped).
- Full suite (verification worker, 2026-11-30 ~01:31 UTC):
  `.venv/bin/python -m unittest discover -s backend/tests`
  → `Ran 529 tests in 1201.702s — OK (skipped=3)`. 529 = 518 P4 baseline
  + 11 new.
- **Final full-suite run (2026-11-30 ~02:08 UTC, after the three
  follow-ups + the one test fix below):**
  `.venv/bin/python -m unittest discover -s backend/tests`
  → `Ran 536 tests in 670.811s — OK`, no failures, no skips. The first
  run of this final code (2026-11-30 ~01:50 UTC) had exactly 1 failure:
  `test_ai_video_without_keys_fails_with_clear_error` — it posted an
  AI-video request with no template and expected the "No AI providers
  configured" error, but the new explicit-template rule correctly returns
  the template-required 400 first. The test now passes an explicit
  `video_template: "zack-d-style"` so it reaches the provider check
  (`backend/tests/test_manual_studio.py`, `AiVideoTests` — 1 test OK in
  0.398 s). No production code changed for this; it was the test catching
  up to the intended behaviour.
- Science pacing drift — closed: dev DB `niche_pacing` science row is now
  `(180.0, 300.0, karaoke_fill, 'seed')`, matching the bank;
  `check_pacing_table_drift` returns `[]`. The 42.0-vs-180.0 warning was
  only ever the intentional fixture in
  `test_pacing_table_drift_is_reported_never_overwritten`, not a real row.
- Proof renders (verification worker, real local-pipeline renders, canned
  script + real Kokoro TTS, via `render_template_clip`):
  `p4-prompts-proof/renders/` — 7 × `.mp4` + 7 × `-frame.jpg` (540×960) (7 then; Visual Comedy removed 2026-12-01, 6 now),
  ffprobe durations: What-If 10.44 s, Faceless Short 11.87 s, Science
  Documentary 12.70 s, Motivation 9.00 s, Finance Authority 15.00 s,
  Storyteller 13.33 s. (Visual Comedy 9.00 s — archived proof; template removed 2026-12-01.) No render failed. These are
  local-pipeline renders, NOT AI-video-model output — no AI-video key
  exists.
- Live checks (demo@local): `/health` ok; `GET /templates/video` → 7
  templates with the new short names, all with `thumbnail_url` /
  `thumbnail_exists: true`; thumbnail → 200, valid 540×960 JPEG;
  unauthenticated `/templates/video`, thumbnail, `/niches`, `/auth/me` →
  all 401. Backend restarted once to pick up the rebuild; live data shows
  the new What-If grammar (`text_size_pct` 8.3, "Hard cuts only",
  "Locked-off per shot", `video_transition_mode: null`) plus the 20-video
  fold-in.
- Screenshots (Playwright, demo@local, viewed by the coordinator):
  `p4-prompts-proof/final-studio-picker.png` — all 7 templates with new (7 then; 6 now)
  short names and real-frame thumbnails ("What-If · default" first), no
  old names anywhere; `p4-prompts-proof/final-templates-page.png` —
  Templates page, all 7 with new names + thumbnails (7 then; 6 now).
  Full record: `p4-prompts-proof/PROOF.md`.

## 5. Open items / honest notes

- No AI-video API key exists: the prompts have never been fed to a video
  model here. The first real test of a prompt is running it against a
  video model (Veo / Sora / Runway / Kling) with a key, then comparing the
  output frame by frame against the observed system in §1.
- Local renders still use generated colour-base segments: the What-If
  prompt describes a 3D look the local renderer cannot produce. The prompt
  no longer carries that disclaimer (user's rule) — the limitation is
  documented here and in P4.md instead.
- The other six templates' visual systems are still reconstructions from
  published breakdowns, not watched frames. Watching one video per system
  the way the two what-if Shorts were watched is the next verification
  step.
- **20-video watch folded in (2026-11-29 20:14 EST):** the What-If prompt
  now carries the fixed core (same models, teal/cyan studio + one
  location, static camera, slow gestures, shared caption system) and the
  variables (physics set, scale trick, key-object geometry, math as prop
  only). See §1 above. The SCRIPT guidance changed with it: a number only
  when the scene needs one, since most videos have no numbers at all.
- No LLM key, no Pexels/Pixabay key, no Postiz, no new platform enabled,
  no niche + example posts yet, warm-vs-bold default still undecided.
  Nothing committed or pushed.
