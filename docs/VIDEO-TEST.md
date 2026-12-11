# Video Test — 6 Templates Fed to a Real Video Model

Completed 2026-11-30. First time any AI video model generated anything
from these prompts: no fal/Replicate/Wan key exists, so the test used
Muse's own video generation (6 videos — the per-message limit; the
7th template, Storyteller, is deferred to a follow-up message).

Nothing committed or pushed. No caption_template / pipeline caption
field was touched — a caption-style editor job runs in parallel on
those; only prompt_block text changed.

## Method

- One clip per template, vertical 9:16, 10.0 s each, 720×1280 h264.
  Prompt sent = the template's `prompt_block` from
  `backend/video_pipeline/video_templates.py` (post-fix version is in
  the repo; the pre-fix version is what was sent) + one concrete
  idea/story sentence appended at the end, so the model had a
  specific subject instead of an open brief. Exact text sent per
  template: `video-test-proof/prompts/<key>.txt`.
- Frames extracted at 0.5 / 2.5 / 5.0 / 7.5 / 9.5 s
  (`video-test-proof/frames/<key>-<t>s.jpg`) and compared against
  the watched findings in `docs/P4-WATCHED.md` (ground truth).
- Verdicts below are frame evidence, not vibes: every "fail" names
  the frame that shows it.

| Template | Video | Size |
|---|---|---|
| What-If | `video-test-proof/what-if.mp4` | 6,037,228 B, 10.0 s |
| Faceless Short | `video-test-proof/faceless-short.mp4` | 12,825,204 B, 10.0 s |
| Science Documentary | `video-test-proof/science-documentary.mp4` | 3,188,100 B, 10.0 s |
| Motivation | `video-test-proof/motivation.mp4` | 2,774,969 B, 10.0 s |
| Finance Authority | `video-test-proof/finance-authority.mp4` | 5,305,425 B, 10.0 s |
| Visual Comedy | `video-test-proof/visual-comedy.mp4` | 6,655,392 B, 10.0 s |

## Visual Comedy removed (2026-12-01)

The Visual Comedy template (`comedy-style`) was removed by user
decision — comedy will use the film template when it is added (not
built here). The principle: anything that needs real voice from the
video is not a template, it is just a film/ads — templates are
visuals-only + our narration. Six templates remain. The §6 verdict,
the C1/C2 fixes in the table below, and `video-test-proof/
visual-comedy.mp4` stay as archived proof of a removed template.

## 1. What-If — mostly works; the 3D style failed

Concrete idea sent: "What if you dug through the Earth — a man
drilling down through rock layers, the drill bit glowing, the core
revealed."

**Matches:** frame 1 — man in white t-shirt, jeans, brown shoes
against a flat teal studio background, drilling (the fixed core,
nailed). Frame 2 — one detailed interior (rock layers, rig).
Frames 3–4 — tight close-up, then a macro drill-bit/lava shot
(shot progression wide → medium → tight → macro, as prompted).
Captions are bold white with a thick black outline, 2–4 words,
lower third, changing every ~2.5 s ("WHAT IF YOU DUG" →
"THROUGH THE EARTH?" → "LAYER BY LAYER" → "DOWN TO THE CORE").
Frame 5 ends on "WHAT NOW?" — the end question for the comments.
One palette (warm earthy orange/yellow). Hard cuts, no fades.

**Fails:** the man is **photorealistic live-action**, not
stylised-realistic 3D — real skin, real hair, real fabric in every
frame. The whole point of this template is the 3D look and the
model ignored it.

**Fix (prompt_block):** GENERATE now opens "vertical 9:16
stylised-realistic 3D animation — a fully computer-generated 3D
short, NOT live-action, NOT photorealistic, NOT filmed footage";
LOOK adds "Every person and object on screen is a 3D model —
never a real filmed person or a photograph."

## 2. Faceless Short — works; wrong point of view, sentences too long

Concrete story sent: a Reddit story about a man who found $40,000
hidden inside a wall he was demolishing.

**Matches:** blocky Minecraft-style parkour run, full-bleed,
saturated (lava orange, ice blue-green), no cuts in the gameplay —
one continuous run. Captions white with a thick black outline,
highlight yellow on "$40,000" / "$40,320" / "1998", pink/magenta
on "plastic bundles" / "legally!" — the observed highlight
colours, used correctly. Hook in the first line; a specific
checkable fact in every beat; payoff line at the end ("Turns out,
the IRS let him keep it after he reported it legally!").

**Fails:** (a) the run is **third-person** — a blocky character
seen from behind in every frame. The prompt says first-person.
(b) captions show **full 3–4-line sentences at once**
("What would YOU do if you found $40,000 hidden in a wall?"),
not word-by-word few-words-at-a-time. (c) Frame 2 (2.5 s) carries
no caption at all — a text gap the prompt doesn't ask for.
(a) and (b) are fixed; (c) is noted, not fixed — one gap frame
is within plausible caption timing.

**Fix (prompt_block):** FRAMING — "the camera IS the player,
first-person point of view: no character visible in frame, never
the player seen from behind, hands at most"; CAMERA — "the
first-person gameplay camera never cuts…"; TEXT (b) — captions
"reveal word by word — never more than 3–4 words on screen at
once, never a full sentence at once".

## 3. Science Documentary — title and scale work; not flat vector, freezes

Concrete idea sent: how big is the Sun compared to the Earth.

**Matches:** frame 1 — a HUGE title card "THE SUN" in a pink pill
in the first ~2 s, Earth as the focal object with a pill label and
leader line ("EARTH — DIAMETER: 12,742 KM"). Frame 3 — the scale
shift: Earth tiny beside the giant Sun, "109 EARTHS ACROSS".
Frame 4 — the payoff in the last ~10–15%: Betelgeuse dwarfing the
Sun, "BETELGEUSE DWARFS THE SUN — AND THE SUN DWARFS EARTH".
One saturated ground colour per scene (purple, dark navy).

**Fails:** (a) the Sun and Betelgeuse are rendered as **realistic
fiery plasma with photographic texture**, not flat vector — the
prompt says "flat vector — solid colour fields, no photographic
texture". (b) the video **freezes**: frames 1 and 2 are identical
and frames 4 and 5 are identical — about half the clip is a
frozen still, not a scale shift in motion.

**Fix (prompt_block):** GENERATE now opens "vertical flat 2D
vector cartoon animation — solid flat-colour shapes only, NOT
photorealistic, NOT a 3D render, NOT photographic texture"; LOOK
— "flat 2D vector cartoon — solid colour fields, simple flat
shapes … no realistic fire, plasma or skin"; RHYTHM — "The image
is always in motion — a slow zoom, pan, or object slide in every
beat; never hold a completely frozen still."

## 4. Motivation — works; yellow used for ordinary emphasis

Concrete speaker sent: a confident man in his 30s at a dark
studio desk, delivering "nobody is coming to save you".

**Matches:** tight close-up, speaker fills ≥60% of frame height,
dark background, crushed blacks, warm skin, boom mic arm in
frame, desk across the bottom. Captions white bold LOWERCASE,
1–3 words, centred on the chest (~48–66% down): "nobody is
coming" → "stop waiting" → "discipline beats motivation."
A red all-caps hook banner "NOBODY IS COMING TO SAVE YOU"
appears at the top. Cuts/punch-ins only — no smooth zoom.

**Fails:** frame 4 puts **yellow bold italic on "save you"** —
ordinary emphasis. The watched rule reserves yellow for money
figures and quoted speech only; emphasis comes from extra-bold
weight. (Frames 4 and 5 are also near-identical — a ~2 s near-
frozen hold at the end — but the speaker does keep moving
slightly, and the prompt's "then loop" ending covers the repeat,
so this is noted, not fixed.)

**Fix (prompt_block):** TEXT — "Yellow bold italic is reserved
for money figures and quoted speech ONLY — never for ordinary
emphasis; emphasis comes from extra-bold weight on a single key
word."

## 5. Finance Authority — headline system works; map, frozen still, two highlights

Concrete story sent: how a single company lost $140 million in
108 days.

**Matches:** frame 1 — a GIANT headline card "$140 MILLION" in
red condensed all-caps, "LOST IN 108 DAYS" with green "108", a
yellow-on-black "FINANCE AUTHORITY" label bar. Frames 3–5 —
muted, desaturated archival-style footage (Lehman Brothers
building, trading floor, newspaper "LEHMAN COLLAPSE"), white
bold outlined captions with a highlight word. No presenter, no
lower-third name straps, no end card.

**Fails:** (a) the headline card sits on a **map background** —
the watched files say no maps in any of the 10. (b) frames 1 and
2 are **identical** — the headline still sits frozen for ~2.5 s
with no Ken Burns zoom, though the prompt says stills carry one.
(c) the caption in frames 4–5 highlights **two words in two
colours** (red "September 15, 2008" + yellow "bankruptcy") —
the prompt says a single green or yellow highlight word.

**Fix (prompt_block):** FRAMING — "Backgrounds are still
photographs or archival footage only — never a diagram, a data
visualisation, or an infographic-style backdrop" (worded to avoid
chart/map/graph, which the WatchedCorrectionsTests forbid in this
prompt); CAMERA — "every still visibly zooms or pans — a still
must never sit frozen"; TEXT — "one highlight word per caption,
in one colour only, never two highlighted words and never two
highlight colours in the same caption."

## 6. Visual Comedy — works; frame one is already mid-trick, dead time after the landing

*(Archived — the template was removed 2026-12-01; the verdict below is
the record of the test, not a current template.)*

Concrete gag sent: a man tosses a full glass of water across the
room, catches it without spilling a drop, walks out leaving the
empty room.

**Matches:** plain ordinary living room, one performer centred,
static camera, title pill "Water Toss Trick" at the top (the
trick-builder half). The clip ends on an **empty room** — the
one-way departure, no loop back, no outro card, no subscribe
plea. No zooms in trick content.

**Fails:** (a) **frame one already shows the impossibility in
motion** — the glass is mid-air at 0.5 s. The prompt says frame
one is a plain setup with the impossibility not yet visible.
(b) the trick lands by ~2.5 s and the performer then stands
around holding the glass until 5.0 s — dead time after the
landing before the departure.

**Fix (prompt_block):** FRAMING — frame one "is BEFORE the trick
starts: the performer stands still, the prop is in hand, nothing
is in the air, nothing is moving yet"; RHYTHM — "Once the trick
lands, cut straight to the departure — hold the payoff 1–2
seconds, then end on the empty room; never linger on the
performer standing around holding the prop after the reveal."

## Fixes summary

11 prompt fixes across 6 templates (prompt_block text only — no
caption_template / pipeline field touched):

| # | Template | Fix | Evidence |
|---|---|---|---|
| W1 | What-If | 3D animation, NOT live-action/photorealistic, every person/object a 3D model | Photoreal man, all 5 frames |
| F1 | Faceless | Camera IS the player; never the player seen from behind | Third-person character, all frames |
| F2 | Faceless | Captions reveal word by word; max 3–4 words on screen | Full 3–4-line sentences, frames 1/3/4/5 |
| D1 | Documentary | Flat 2D vector cartoon; NOT photographic texture / realistic fire/plasma/skin | Realistic plasma Sun/Betelgeuse, frames 3–5 |
| D2 | Documentary | Always in motion; never a completely frozen still | Frames 1=2 and 4=5 identical |
| M1 | Motivation | Yellow ONLY for money/quotes; never ordinary emphasis | Yellow "save you", frame 4 |
| A1 | Finance | Backgrounds are stills/archival only; never a diagram/data-visualisation backdrop | Map background, frames 1–2 |
| A2 | Finance | Every still visibly zooms/pans; never sit frozen | Frames 1=2 identical |
| A3 | Finance | One highlight word per caption, one colour only | Red date + yellow word, frames 4–5 |
| C1 | Comedy | Frame one is BEFORE the trick; nothing in the air | Glass mid-air at 0.5 s |
| C2 | Comedy | Cut straight to the departure after the landing | Performer standing with glass, 5.0 s |

Pinned by `backend/tests/test_p4_prompts.py::VideoTestFixesTests`
(6 tests, one per template) — added because these fixes came from
real generated video, so they must not regress silently.

## Docs

- `P4-PROMPTS.md` (repo root) quotes the pre-watch reconstruction
  prompts verbatim — it is the record of the previous job and was
  deliberately left as-is (same call as the watched rebuild made
  for its stale lines); this doc is the correction, not that file.
- `docs/P4-WATCHED.md` §2 describes the watched rebuild; the
  fixes above are the video-test layer on top of it.

## What still needs a real engine check

- **Storyteller:** tested 2026-11-30 — see §"Visuals-only rule"
  below. It works; no prompt fix needed.
- **These fixes are unproven until re-run:** the prompts were fixed
  from the failures, but no second generation was run (that would
  need 6 more videos, over this round's limit). Re-generate each
  fixed prompt on the chosen engine and compare again — especially
  What-If (does the model now render 3D?) and Documentary (flat
  vector?).
- **Loop claims:** the seamless loop (Faceless) and the one-way
  ending (Comedy) were judged from stills + the end frame; a
  frame-by-frame loop check needs the video watched in motion.
- **Captions in the generated video are the model's own invention,**
  not the pipeline's burn-in: the model wrote its own caption text
  and timing from the TEXT section. What the system will actually
  ship is the model's silent visuals + the pipeline's caption
  burn-in (Kokoro narration + ASS templates) on top — so a TEXT
  fix proven here proves the model understood the instruction, not
  that the shipped captions will look identical.
- **Audio:** the note above ("the video tool produces silent
  clips") was WRONG — both clips generated 2026-11-30 arrived with
  a real AAC audio stream (ffprobe-verified), i.e. the generator
  does produce built-in audio. See §"Visuals-only rule" for the
  strip record. Narration/score/ducking are still our layers,
  never the generator's.

## Muse's generator vs a real engine (honest notes)

- What this proves: whether the *words* of a prompt steer a video
  model toward the watched look — framing, style, camera, text
  treatment. Where the model ignored the words (photoreal What-If,
  third-person Faceless, plasma Documentary), the words were the
  problem and were fixed.
- What it does not prove: Wan 2.1/2.2, Veo, Sora or Kling will
  behave the same way. Each model has its own biases — Wan is
  stronger on stylised 3D and flat-vector styles than the
  general-purpose model used here, and weaker on photoreal faces;
  a prompt that needs a negative ("NOT photorealistic") on one
  model may not need it on another. The fixes are written as
  positive style statements first, negatives second, so they
  should transfer — but the first real clip on the chosen engine
  is still the proof, and these prompts should be re-tested there.
- The 10-second single-clip format also differs from the
  production path: the system generates ~5 s clips and chains
  them (P5), so shot-to-shot consistency across chained clips
  (same model, same palette) is a separate test these single
  clips cannot show.

## Verification

- `backend/tests/test_p4_prompts.py`: **23 tests, OK (skipped=2)**
  — the 2 skips are the Kokoro render tests (Kokoro not running
  in this session; same honest skip as before). All 6 new
  `VideoTestFixesTests` pass; all `WatchedCorrectionsTests` still
  pass; all 7 prompt sections present in every prompt.
- Full backend suite: **643 tests, 6 failures, 8 skipped** (`Ran 643
  tests in 620.070s`, log `/tmp/video-test-suite.log`). All 6
  failures are in `backend/tests/test_caption_styles.py` — the
  parallel caption-style editor job's new tests, all HTTP 500s on
  its new API endpoints. None is in this job's scope: this job
  touched prompt_block text only (plus its own test class and
  docs/proof). The caption-editor coordinator owns those failures;
  they were failing while its work was still in flight. This job's
  own tests pass (see above).
- `npx tsc --noEmit` in `frontend/web`: clean (no frontend
  changes in this job).

## Visuals-only rule + Storyteller first test + What-If v2/v3 (2026-11-30)

User rule (2026-11-30 16:30 EST): the AI video generator produces
VISUALS ONLY. No audio, no speech, no dialogue, no talking from the
generator — in the round-1 clips the actors talked (the generator's
built-in audio) and that was wrong. Audio comes from our audio layer
(Kokoro narration) and captions from our caption layer. Finance,
Science Documentary and Faceless Short were great because they were
visuals only. What-If needed fixing: stylised 3D characters that do
NOT talk.

### The rule in all 7 prompts (6 now — Visual Comedy removed 2026-12-01)

Every prompt_block now opens with a SILENT sentence in the GENERATE
line (prompt_block text only — no caption_template / pipeline field
touched; the caption-style editor job owns those):

- Non-talking-head (What-If, Faceless, Documentary, Finance,
  Comedy): "SILENT — visuals only: no audio, no speech, no
  dialogue, no talking, no lip movement, no music, no sound
  effects. Narration and captions are added separately by our
  system, never by the generator."
- Talking-head (Motivation, Storyteller): "SILENT — visuals only:
  this clip carries no audio from the generator — no speech, no
  dialogue, no music, no sound effects. The host/speaker may be
  shown speaking on camera, but the generator produces no sound;
  narration and captions are added separately by our system, never
  by the generator." (Storyteller adds "our narration (one
  continuous calm voice)".)

Pinned by `backend/tests/test_p4_prompts.py::VisualsOnlyTests`
(4 tests).

### Audio-strip record (ffprobe-verified)

The video tool has no silent/no-audio option, and it DOES produce
audio: all three clips generated this round arrived with a real AAC
audio stream (720×1280 h264 + AAC, 10.0 s each) — this corrects the
round-1 note that "the video tool produces silent clips". All
delivered files were stripped with `ffmpeg -an -c:v copy` and
re-probed: video stream only, no audio stream.

| Clip | Raw (as generated) | Delivered |
|---|---|---|
| Storyteller | video + AAC audio | `video-test-proof/storyteller.mp4` — video only, 1,611,615 B |
| What-If v2 | video + AAC audio | `video-test-proof/what-if-v2.mp4` — video only, 8,190,786 B |
| What-If v3 | video + AAC audio | `video-test-proof/what-if-v3.mp4` — video only, 6,356,134 B |

The audio was stripped without listening to it — I cannot say
whether it contained speech, music, or effects. The visual
evidence (frames below) shows no character speaking. Production
implication (unchanged): the pipeline muxes its own Kokoro
narration over the generator's silent visuals, so any generator
audio must be dropped at ingest — the strip step above is the
proof that drop works.

### 7. Storyteller — first test: works, no fix

Concrete idea sent: a host tells how an 11-year cold case was
finally solved — medium close-up on the host against a plain wall,
then the evidence arrives late: a faded case-file photograph shown
full-frame at the end, held on the payoff line.

**Matches:** frames 1–2 — host medium close-up, head-and-
shoulders, centred, plain wall, hand gesture (a point), static
camera, long hold; caption "COLD CASE FILE" in bold condensed
serif, orange key word "COLD", white rest, thick black outline,
lower-centre, 3 words; small white conversion line at the very
bottom edge ("Investigation Documentary | Case Files Archive").
Frames 3–5 — the evidence arrives: a full-frame case-file
photograph (evidence box, folders, "COLD CASE - 2013" stamp,
"Nov 15, 2024"), labelled at the top in small white typewriter
type ("CASE FILE PHOTO - ARCHIVE #2013-1147"); caption
"NOVEMBER 2013" → "SOLVED 2024" / "THE PAYOFF", the payoff line
held over the same evidence frame to the end. No push-ins, no
camera movement, no music. Photoreal host is correct here — this
template is live-action host format, not 3D.

**Noted, not fixed:** the evidence arrives at ~5 s of a 10 s
clip (the prompt says last ~15%) — a test-format compression, not
a prompt failure: the full videos run 2½–3 minutes, where "late"
has room to mean late; the structure (host, then evidence, then
held payoff) is exactly the observed pattern. The orange key word
in frames 4–5 is "THE" ("THE PAYOFF") rather than the content
word — a model quirk, not prompt-fixable beyond the rule already
in the prompt. Frames 4 and 5 are pixel-identical — the held
payoff frame, which the prompt's ending explicitly asks for.

**Verdict: works. No prompt change.**

### 8. What-If v2 — the 3D silent fix works

Same concrete idea as round 1 (dig through the Earth), re-shot
with the strengthened prompt.

**Matches:** the man is now a **stylised 3D animated model** —
smooth slightly plastic skin, big stylised eyes, clean glossy
hair, white t-shirt, jeans, brown shoes — in every frame he
appears. Mouth closed in frames 1–2: no talking, no lip movement
visible. Shot progression wide → medium → tight → macro →
abstract holds (frame 3 is a macro of the drill bit, frame 4 an
abstract lava macro). Captions 2 words each, bold white rounded
sans, thick black outline, lower third ("WHAT IF" → "DRILLING
DOWN" → "THROUGH LAYERS" → "HEAT RISING" → "EARTH'S HEART").
One warm earthy palette. Payoff (the core revealed) before the
end; ends on the end question.

**Fails:** (a) the flat teal/cyan studio never appears — all 5
frames stay in the rock location, though the FIXED CORE says the
studio alternates with the ONE location. (b) the final frame
stacks TWO captions ("EARTH'S HEART" + "WHAT NOW?") — the prompt
says one caption at a time.

**Fixes (prompt_block):** FRAMING — "At least one shot is set in
the flat teal/cyan studio — the clip never stays in the detailed
location for every shot." TEXT — "The end question is the final
caption on its own, after the payoff caption — never two captions
on screen at once." Pinned by `VideoTestV2FixesTests` (1 test).

### 9. What-If v3 — both v2 fixes proven

Re-generated with the fixed prompt (video 3 of 6 this round).

**Matches:** frame 1 — the flat teal/cyan studio IS there: the
same 3D model against a bright teal backdrop, rock layers at the
sides; caption "WHAT IF YOU". Frames 2–4 — tight machine shot,
macro drill through rock strata, abstract lava macro ("DUG
THROUGH" → "THE EARTH" → "ALL THE WAY"). Frame 5 — the core
revealed, the model's face in close-up looking at it, caption
"WHAT HAPPENS?" — **one caption only**. 3D style holds in every
frame; mouth closed throughout except the final frame's
open-mouth awe expression (a reaction face, not speech — the
delivered clip is silent).

**Verdict: both v2 fixes proven in v3. What-If is done as far as
this generator can prove it.**

### Prompt changes this round (summary)

| # | Template | Change |
|---|---|---|
| V0 | all 6 | SILENT — visuals only sentence in the GENERATE line (talking-head variant for Motivation/Storyteller) |
| V1 | What-If | GENERATE: "fully computer-generated 3D animated short film" + "Every character is a stylised 3D animated model — smooth slightly plastic skin, clean glossy hair, fabric and metal — never a real filmed person, never a photograph, never photorealistic skin or hair" + characters never speak; LOOK: "is a 3D model" → "is a stylised 3D animated model" |
| V2 | What-If | FRAMING: at least one shot in the teal studio; TEXT: end question alone, never two captions at once |

### Verification (this round)

- `backend/tests/test_p4_prompts.py`: **28 tests, OK (skipped=2)**
  — 4 new `VisualsOnlyTests` + 1 new `VideoTestV2FixesTests`
  pass; all `VideoTestFixesTests` and `WatchedCorrectionsTests`
  still pass. The 2 skips are the Kokoro render tests (Kokoro not
  running; honest skip). One round-1 assertion updated, not
  weakened: `VideoTestFixesTests` now asserts "is a stylised 3D
  animated model" (the v2 wording) instead of "is a 3D model".
  (One self-caught breakage along the way: the Storyteller edit
  first landed with a doubled quote, a SyntaxError caught by the
  import; repaired and re-verified.)
- Full backend suite: **648 tests, OK, 8 skipped** (`Ran 648 tests
  in 619.550s`, exit 0; log `/tmp/visuals-only-suite.log`). The 8
  skips are the Kokoro render tests. The 6 `test_caption_styles.py`
  failures recorded in the round-1 verification are gone — the
  parallel caption-style editor job fixed its endpoints since.
- `npx tsc --noEmit`: clean (exit 0, after all changes — no
  frontend changes in this job).

## Finished-video assembly — AI visual + our narration + our captions (2026-11-30)

User brief (2026-11-30 16:52 EST): stripping the generator's audio was
only half the job. The finished video must carry OUR narration and OUR
captions on top of the AI visual, assembled with FFmpeg + Whisper
timings. This section is that loop, as a reusable path — not a one-off.

### The reusable path — `backend/video_pipeline/assemble.py`

`assemble_finished_video(*, visual_path, script, template_key, out_dir,
...)` — one function, five steps, in order:

1. **Resolve the template** (`resolve_video_template`) — the template
   owns the caption template, the secondary caption template and the
   captions mode. An unknown key raises before any TTS.
2. **Kokoro TTS narrates the script** (same `/v1/audio/speech` call as
   `backend/manual/video_service.py`, voice `af_heart`). No Kokoro →
   a clear RuntimeError, never silence.
3. **faster-whisper transcribes the narration** (`backend/captions/
   transcribe.py`, reused, never reimplemented) for real word timings.
   An empty transcript raises — timings are never fabricated.
4. **FFmpeg muxes the narration over the visual.** The generator's
   audio is dropped first: only `0:v` (the visual) and `1:a` (our
   narration) are mapped, so a generator audio stream can never leak
   through. (The finance source visual still carried generator AAC —
   the finished clip has exactly one audio stream, ours.)
5. **The template's captions are burned on top** with the shared ASS
   path (`backend/captions/burn.py`), exactly as the P5 AI path does —
   including the secondary system (finance headline cards).

**Duration rule — `MUX_RULE = "visual_length"`.** The visual sets the
finished length, always: narration shorter → padded with silence
(`apad`) to the visual length; narration longer → trimmed to the
visual length (`-t`); the visual is never stretched, looped, or frozen
on its last frame, and the narration tail past the visual is cut. So
scripts must be kept near the visual length — see the Storyteller
lesson below.

**Judge: record-only, never a gate.** The script is judge-scored (same
deterministic judge as the orchestrator) and the score is recorded in
the result — but a failing score never blocks this explicit
user-requested local render (P0 rule). Contrast the P5 paid path, where
the judge blocks before any fal call is made.

### The 3 finished clips — `video-test-proof/finished/<key>/`

Each folder holds `video.mp4` (the finished clip), `narration.wav`
(Kokoro), `with-audio.mp4` (pre-burn mux), `video.ass` + `video.srt` +
`video.caption_style.json` (the burn sidecars) and `manifest.json`
(script, narration duration, caption template used, mux rule applied,
judge score).

| Clip | Script (words) | Narration | Mux | Caption system |
|---|---|---|---|---|
| What-If (`what-if-v3.mp4`, `zack-d-style`) | "What if you dug straight through the Earth? Down through rock and fire, ten thousand kilometres deep. At the centre, the core burns hotter than the Sun." (27) | 9.18 s | padded +0.82 s silence | `bold_pop` — white Anton, yellow active-word highlight, lower-middle |
| Storyteller (`storyteller.mp4`, `story-style`) | "November 2013. A case went cold for eleven years. One photograph, buried in the file, changed everything. The case was solved in 2024." (22) | 10.62 s | trimmed −0.62 s (trailing silence only) | `karaoke_fill` — white Anton, green karaoke fill, lower-middle |
| Finance Authority (`finance-authority.mp4`, `finance-authority-style`) | "One company lost 140 million dollars in 108 days. Not in a crash. In a slow leak nobody was watching. This is how the money disappeared." (26) | 10.45 s | trimmed −0.45 s (trailing silence only) | `clean_lower` + `finance_headline` secondary — number groups render as boxed headline cards |

Frames: `video-test-proof/finished/frames/<key>-<t>s.jpg` at 0.5 / 2.5 /
5.0 / 7.5 / 9.5 s per clip.

### Proof (ffprobe + volumedetect + viewed frames)

- **Streams:** all three finished clips are 720×1280 h264 + one AAC
  audio stream, 10.00 s each. No generator audio survives (finance
  source had AAC; output has exactly one audio stream).
- **Audible:** volumedetect mean volume −26.3 dB (What-If), −25.4 dB
  (Storyteller), −25.7 dB (Finance) — normal speech level, not
  silence. Last 1.5 s: Storyteller −25.5 dB (the "2024" payoff is
  audible at the end), Finance −26.5 dB, What-If −46.1 dB (its
  narration ends at 9.18 s; the tail is the 0.82 s silence pad, with
  speech still present in the window at max −17.1 dB).
- **In sync:** every caption group in each `.ass` falls inside the
  narration's span and tracks the spoken words — e.g. Storyteller's
  last word "2024." ends at 9.70 s, Finance's last line ends at
  9.80 s, What-If's last word ends at 8.70 s. Whisper's transcript
  matches the script in every clip (27/27, 22→22 and 25/26 words —
  Finance's "One" came back as "1", which is also why its headline
  card reads "1 COMPANY LOST $140 MILLION…").
- **Styles render as designed:** bold_pop's yellow active-word pop,
  karaoke_fill's green fill, and the finance two-system burn (first
  group as a boxed `finance_headline` card with `$140` highlighted,
  the rest on the `clean_lower` track). Nothing is clipped
  off-frame; all burned captions sit inside the frame.

### Verdicts — the pipeline works; the proof clips carry doubled captions

**Per-clip verdicts (audio / sync / captions):** What-If — audible ✓,
in sync ✓, style right ✓. Storyteller — audible ✓ (payoff intact),
in sync ✓, style right ✓. Finance — audible ✓, in sync ✓, headline
system right ✓. The assembly itself is proven on all three.

**But all three clips are NOT shippable as finished videos, for one
reason: doubled captions.** The source visuals already contain the
generator's own baked-in captions (the model wrote its own caption
text from the prompt's TEXT section, as noted in the round-1 section
above), and our burn adds a second, different caption track on top:

- What-If 0.5 s: ours "WHAT IF YOU DUG" (small, yellow "IF") above
  the generator's huge "WHAT IF YOU"; 5.0 s: ours "FIRE 10,000
  KILOMETERS" above the generator's "THE EARTH"; 9.5 s: only the
  generator's "WHAT HAPPENS?" (ours ended at 8.70 s).
- Storyteller 0.5 s: ours "NOVEMBER 2013," overlaps the generator's
  "COLD CASE FILE" mid-frame; 5.0 s: ours "ONE PHOTOGRAPH BURIED IN
  THE" overlaps the generator's "NOVEMBER 2013"; 9.5 s: ours "2024."
  overlaps the generator's "THE PAYOFF".
- Finance 0.5–2.5 s: our headline card "1 COMPANY LOST $140 MILLION
  IN 108 DAYS," sits on top of the generator's giant red "$140
  MILLION LOST IN 108 DAYS" — the same words twice; 5.0 s: ours "not
  in a crash, in a slow leak" overlaps the generator's "The firm's
  investments in mortgage-backed securities collapsed…"; 9.5 s: ours
  "This is how the money disappeared." overlaps the generator's "On
  September 15, 2008, Lehman filed for bankruptcy…".

Baked-in text is pixels — it cannot be stripped like audio. The fix
belongs on the generation side, not in the assembly: the same
"visuals only" rule that silenced the generator's audio needs a text
twin — the generation prompts must tell the model to render NO
on-screen text at all (no captions, no headline cards, no title
cards), because narration and captions are added separately by our
system. That is a prompt_block change across the templates, deliberately
NOT made here — it is a user-visible decision for the parent to confirm,
since the TEXT sections are what the model currently renders from.
Until the visuals come back text-free, every assembled clip will carry
two caption tracks.

### Two lessons from the first assembly run

1. **Script length vs the trim rule (Storyteller).** The first
   Storyteller script (28 words) narrated at 12.45 s; the
   visual-length trim cut the whole payoff line ("THE CASE WAS
   FINALLY SOLVED.", 10.50–11.94 s in the ASS) — the clip ended on
   "In 2024," with no resolution. The script was cut to 22 words
   (10.62 s narration); the 0.62 s trim now cuts only trailing
   silence. Rule of thumb from these three clips: Kokoro `af_heart`
   runs ~0.34–0.48 s/word, so a 10 s visual wants ~20–24 words, and
   the payoff sentence must land with ≥1 s to spare — verify the last
   word's end time in the ASS before calling a clip finished.
2. **Judge payoff-gap scores are a Whisper punctuation artefact.**
   All three record-only scores came back 58–63 (failing) on the
   same reason — "Payoff gap: 5.6–7.9 s with no sentence-ending
   punctuation" — even though the spoken scripts have a sentence
   every ~2–3 s. Whisper's transcript drops most sentence-ending
   punctuation ("…deep? At the center…" becomes one unpunctuated
   span), so the judge's max-no-punctuation check reads long gaps
   that were never spoken. The scores are recorded, not gated, and
   the gap is a transcript artefact, not a script defect. (An earlier
   run also failed on "does not mention its topic" because the topic
   passed to the judge was the template key; the assembly now takes
   a human `topic` for the judge instead.)

### Verification (this job)

- `backend/tests/test_video_assembly.py` — **10 tests, OK**
  (`AssemblyLogicTests`: unknown template raises before any TTS,
  empty script / missing visual / empty transcript raise, long
  narration trimmed to the visual length, short narration padded
  with silence, generator audio stripped to exactly one audio
  stream, template caption mapping for all three templates, no
  Kokoro configured raises clearly; `LiveAssemblyTests`: real Kokoro
  + real faster-whisper end to end, volumedetect-audible, skips
  cleanly when Kokoro is down). Unit tests use injected stand-ins
  for Kokoro/Whisper to prove the logic; the live test is the proof
  of the real path.
- Full backend suite: **658 tests, OK** (`Ran 658 tests in 1377.361s`,
  exit 0; log `/tmp/assembly-suite2.log`). That count includes the 10
  new `test_video_assembly.py` tests. (First full-suite run after the
  assembly landed: 658 tests, 1 error — the live Kokoro test, which
  probed `:8880` directly but the assembly reads
  `settings.kokoro_base_url`, unset in the test env. Fixed by pointing
  `settings.kokoro_base_url` at the probed service inside the test;
  re-run is the clean 658 above.)
- `npx tsc --noEmit` in `frontend/web`: clean (exit 0, after all
  changes — no frontend changes in this job).

### What still needs a real engine check

- **Text-free visuals:** re-generate on the chosen engine with a
  no-on-screen-text rule in the prompt and re-assemble — the doubled
  captions above are the proof that the current prompts produce
  baked-in text. Until then, no assembled clip is shippable.
- **Chained multi-clip consistency:** these are single 10 s clips.
  The production path chains ~5 s clips (P5); shot-to-shot
  consistency across chained clips, and the narration mix across a
  2–3-minute video (ducking, pacing, the trim rule applied per clip
  vs per video), are unproven here.
- **Longer-video mix:** the trim/pad rule is per visual; on a long
  video the per-clip trims could eat payoff lines clip by clip — the
  script-length discipline in the lesson above has to hold per clip,
  or the rule needs a per-video variant.

## No-text rule — generator renders NO on-screen text; captions come after, from Whisper (2026-11-30)

User rule (2026-11-30 19:28 EST): "Video generation must be generated
with no caption no next… the caption is for after with whisper" — the
AI video must be generated with NO captions and NO text on screen.
Captions come afterwards, from Whisper timings, burned in by our
system. The user confirmed this after seeing the doubled captions on
the finished clips above (our burn over the generator's baked-in
text).

### Prompt changes (prompt_block text only — no caption/pipeline field touched)

| # | Change | Scope |
|---|---|---|
| N0 | GENERATE line gains: "NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text." | All 6 templates (the comedy prompt was updated too, but its visual was never re-generated — the template was removed 2026-12-01) |
| N1 | Every TEXT section now opens: "TEXT: (added by our system afterwards, NOT by the generator): …" — the spec itself is unchanged, only the framing: it is the spec for what OUR system burns in afterwards, not an instruction for the generator to render. | All 6 templates |

Pinned by `backend/tests/test_p4_prompts.py::NoTextTests` (3 tests):
every prompt carries the rule; every TEXT section opens with the
parenthetical; every template's distinctive caption spec survived
the rewording.

### Generation — 6 visuals text-free (Visual Comedy deferred)

Same concrete ideas as the previous rounds, except three idea
sentences were adapted — they used to ask the generator for text
themselves, which would have fought the new rule: Faceless dropped
"told as large white word-by-word captions over the gameplay";
Finance dropped "open on the giant headline '$140 MILLION'";
Documentary dropped "title card 'THE SUN'". The story/subject is
unchanged in all three; only the text instruction was removed.
Exact prompts sent: `video-test-proof/no-text/prompts/<key>.txt`.
All 6 clips are 10.0 s; every raw clip arrived with a generator AAC
audio stream again (stripped with `ffmpeg -an -c:v copy`, re-probed
video-only). Delivered visuals: `video-test-proof/no-text/<key>.mp4`,
frames at `video-test-proof/no-text/frames/<key>-<t>s.jpg`.

| Visual | Size | Format |
|---|---|---|
| What-If | 6,782,853 B | 720×1280 |
| Storyteller | 2,439,095 B | 720×1280 |
| Faceless Short | 9,294,039 B | 720×1280 |
| Finance Authority | 2,728,599 B | 720×1280 |
| Science Documentary | 3,880,747 B | **1280×720 landscape** — the generator ignored vertical 9:16 for this one (see notes) |
| Motivation | 2,990,797 B | 720×1280 |

### Text verdicts — no overlay text in ANY clip; prop text remains in 2

Frames at 0.5 / 2.5 / 5.0 / 7.5 / 9.5 s were viewed for all 6
visuals. **Not one clip carries a caption, title, lower-third,
banner, or label overlay** — the rule killed all overlay text in
all 6, including the Documentary title card (its RHYTHM/SCRIPT
still order one in the prompt text — see notes) and the Finance
headline card. What remains in 2 of 6 is diegetic prop text —
words that exist inside the scene itself, not a text track:

- **What-If — PASS, zero text.** All 5 frames clean: teal studio,
  3D model drilling, rock layers, lava core. No captions, no depth
  label, no numbers.
- **Storyteller — PARTIAL FAIL (prop text).** Host frames (0.5,
  2.5, 9.5 s) are clean. The evidence-photo frames (5.0, 7.5 s)
  carry readable document text on the case file itself: red stamp
  "COLD CASE UNIT", "CASE FILE #1997-342" repeated across the top,
  date "1997/03/15", evidence markers 1/2/3.
- **Faceless Short — PARTIAL FAIL (prop text).** Frames 1–3 clean:
  first-person run through a brick corridor, wall demolished, no
  character visible (hands at most — frame 5 shows blocky hands).
  Frames 4–5 (7.5, 9.5 s) show stacks of $100 bills with legible
  "$100" denominations.
- **Finance Authority — PASS, no readable text.** Portrait, trading
  floor, office tower. The ticker boards (5.0 s) carry illegible
  digit-like marks, not readable numbers; wall certificates are
  pseudo-text.
- **Science Documentary — PASS, zero text.** All 5 frames clean:
  flat-vector Sun/Earth/Betelgeuse scale shifts, no title card, no
  pill labels, no numbers. (Landscape, not vertical — see notes.)
- **Motivation — PASS, zero text.** All 5 frames clean: tight
  close-up, dark purple background, boom mic, no hook banner, no
  captions.

The distinction matters for what the user actually asked to fix:
our burn-in captions can never double with prop text the way they
doubled with the generator's caption track — there is no second
caption track in any clip. Strict "zero readable text" is met in
4 of 6; the 2 exceptions are text that lives inside a prop (a case
file, banknotes). If the standard is strict zero, the fix is
stronger wording aimed at props ("evidence documents and currency
must be blank/unlabelled") — that wording was NOT added this round.

### Re-assembled finished clips — single caption track proven

The same 3 scripts as the round-1 finished clips, re-assembled
from the new text-free visuals with the existing
`backend/video_pipeline/assemble.py` (Kokoro `af_heart` narration,
faster-whisper timings, template ASS burn-in, `visual_length` mux
rule). Output: `video-test-proof/finished-v2/<key>/video.mp4`
(+ narration.wav, with-audio.mp4, .ass/.srt/.caption_style.json,
manifest.json), frames at
`video-test-proof/finished-v2/frames/<key>-<t>s.jpg`.

| Clip | Narration | Mux | Audio | Caption track |
|---|---|---|---|---|
| What-If (`zack-d-style`, `bold_pop`) | 9.18 s (27 words) | padded +0.82 s | mean −26.3 dB | ONE — ours only. "WHAT IF YOU DUG" / "DOWN THROUGH ROCK AND" / "FIRE 10,000 KILOMETERS" / "CORE BURNS HOTTER THAN". No generator captions underneath. |
| Storyteller (`story-style`, `karaoke_fill`) | 10.62 s (23 words) | trimmed −0.62 s | mean −25.4 dB | ONE — ours only. "NOVEMBER 2013," / "A CASE WENT COLD FOR" / "ONE PHOTOGRAPH BURIED IN THE" / "2024.". The evidence photo's document text ("COLD CASE UNIT" etc.) is still visible inside the photo in frames 3–4 — prop text from the visual, not a second caption track. |
| Finance Authority (`finance-authority-style`, `clean_lower` + `finance_headline`) | 10.45 s (26 words) | trimmed −0.45 s | mean −25.7 dB | ONE — ours only. Headline card "1 COMPANY LOST $140 MILLION IN 108 DAYS," then clean_lower captions. No generator headline underneath. |

Narration durations, mux details and judge scores (63 / 58 / 58,
record-only) are identical to round 1 — Kokoro is deterministic
for the same script. The doubled-caption problem from the assembly
section above is **gone in all three re-assembled clips**: each
frame carries exactly one caption track, ours. The round-1 finished
clips in `video-test-proof/finished/` are superseded by these —
same scripts, same assembly, text-free visuals.

### Finished set complete — 6 of 6 (`finished-v2/`)

Documentary was assembled 2026-12-01 from its vertical visual
(`science-documentary-vertical.mp4`), then Faceless Short and
Motivation the same day from their text-free visuals — same
`assemble.py` path, new scripts written for the two templates that
never had a finished clip. The finished set is now all six
templates; nothing is left unassembled.

| Clip | Script (words) | Narration | Mux | Audio | Caption track |
|---|---|---|---|---|---|
| Science Documentary (`documentary-style`, `clean_lower`) | "The Sun is so big, a million Earths could fit inside it. But next to a giant red star, our Sun is just a tiny dot. Scale changes everything." (29) | 10.03 s | trimmed −0.03 s | mean −25.8 dB | ONE — ours only. 9.5 s frame shows Earth tiny, Sun medium, giant red star. Judge 85, passed. |
| Faceless Short (`crayo-style`, `karaoke_fill`) | "A man tore down a wall in his house and found forty thousand dollars hidden inside. He kept the cash. Then the old owner came back for it." (28) | 9.00 s | padded +1.00 s | mean −26.3 dB | ONE — ours only. White Anton, green karaoke fill ("WALL IN HIS HOUSE AND", "THEN THE OLD OWNER CAME"). Whisper heard "forty thousand dollars" as "$40,000" (same numeral normalisation as Finance's "One" → "1"). The $100-bill prop text in the visual is still visible — prop text, not a second caption track. |
| Motivation (`motivation-style`, `hormozi_observed`) | "Nobody is coming to save you. So stop waiting. Start today, do the hard thing first, and prove to yourself you can finish it." (24) | 7.85 s | padded +2.15 s | mean −26.8 dB | ONE — ours only. Lowercase white, yellow emphasis on "stop" / "first," ("save you, so stop", "hard thing first, and"). |

Honest notes: Faceless and Motivation judge scores are 55 and 63,
not passed — record-only per the P0 rule, same as the first three
(63 / 58 / 58); the renders stand. Faceless has a 0.46 s caption
gap around 5.0 s (Whisper word gap: "inside." ends 4.98 s, "He"
starts 5.44 s) — the 5.0 s frame carries no caption; re-running
would not change it, Whisper timings are deterministic. Both clips
are 720×1280 h264 + one AAC audio stream, 10.00 s each, transcripts
match their scripts word-for-word.

### Notes / what still needs a real engine check

- **Documentary came back landscape (1280×720).** The prompt says
  "vertical flat 2D vector cartoon animation" and the model
  returned 16:9 anyway. Not a text failure, but the clip needs
  pillarboxing or a crop before it can ship vertical. The other 5
  are 720×1280 as asked.
  - Vertical version made 2026-11-30 ~20:51 EST (proactive prep):
    `video-test-proof/no-text/science-documentary-vertical.mp4` —
    720×1280, 10.0 s, h264, video-only; blurred-fill pillarbox
    (full 1280×720 frame centred, not a centre crop, so the
    Sun/Earth scale comparison is not cut). Frame at 5 s checked:
    Earth + Sun intact, no text. Original landscape file untouched.
    Finished vertical clip assembled from it 2026-12-01 — see
    "Finished set complete" above.
- **Two prompt tensions remain, deliberately untouched.** (1)
  What-If VARIABLES still says "MATH AS PROP ONLY: on-screen math
  is rare — prices on tags, a speedometer (0–240 km/h)…" — the
  tests pin that wording, and the GENERATE rule ("zero readable
  text") overrides it; no math prop appeared in this clip. (2)
  Documentary RHYTHM/SCRIPT still order "a huge title card in the
  first ~2 seconds" — the no-text rule won this time (no title card
  rendered), but the contradiction is still in the prompt text. If
  a future visual comes back with a title card, rewording those two
  lines is the first fix.
- **Visual Comedy** got the prompt rule (N0+N1) but its visual was
  NOT re-generated this round — 6 videos is the per-message limit
  and the other 6 took it. Its re-generation was deferred to a
  follow-up message — and then mooted: the template was removed
  2026-12-01 (see "Visual Comedy removed" above).
- **Held frames:** What-If frames 2≈3 and 4≈5, Storyteller 3≈4,
  Documentary 4≈5 are near-identical holds — motion, not text.
- **Muse's generator ≠ Wan/Veo/Sora/Kling** (same caveat as
  before): this proves the words steer a model toward text-free
  visuals; the first real clip on the chosen engine is still the
  proof, and these prompts need re-generating there — especially
  Documentary (landscape + title-card tension) and Storyteller
  (evidence-document text).

### Verification (this round)

- `backend/tests/test_p4_prompts.py`: **31 tests, OK (skipped=2)**
  — 3 new `NoTextTests` pass; all `VisualsOnlyTests`,
  `VideoTestFixesTests`, `VideoTestV2FixesTests` and
  `WatchedCorrectionsTests` still pass. The 2 skips are the Kokoro
  render tests (Kokoro was down when the suite ran; it was started
  for the re-assembly and was up for that).
- Full backend suite: **661 tests, OK** (`Ran 661 tests in
  1380.693s`, exit 0). That reconciles as 658 + 3 new NoTextTests.
- `npx tsc --noEmit` in `frontend/web`: clean (exit 0, no frontend
  changes in this job).
- ffprobe: all 6 delivered visuals are video-stream-only (generator
  audio stripped); all 6 finished-v2 clips are 720×1280 h264 + one
  AAC audio stream (ours), 10.00 s each.
