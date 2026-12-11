# P4 Watched — Six Templates Rebuilt from Watched Footage

> Update (2026-12-01): the Visual Comedy template was removed by user
> decision — comedy will use the film template when it is added;
> anything that needs real voice from the video is a film/ads, not a
> template. Five rebuilt templates remain. The comedy watched file
> (`docs/research/watched-visuals-07-comedy.md`) stays as research, and
> the comedy proof renders in `p4-watched-proof/` stay as archived proof.

Completed 2026-11-30. The six non-What-If templates were rebuilt as
AI-video prompts from videos watched live, the same way the What-If
template was built from watched frames in P4-PROMPTS.md. The What-If
template (`zack-d-style`) is UNTOUCHED — its prompt_block, grammar and
pipeline are exactly as the 2-video + 20-video watches left them.

Nothing committed or pushed. No AI-video API key exists — no AI video
model generated anything here; local renders only prove the pipeline.

## 1. Source material

60 videos watched live 2026-11-29 21:57–22:18 EST, 10 per system,
visuals only (no stories or scripts), each recorded in its own file:

| Template | Watched file | Watched |
|---|---|---|
| Faceless Short | `docs/research/watched-visuals-02-faceless.md` | 10 Reddit-story / fake-text Shorts, 21:57–22:12 EST |
| Science Documentary | `docs/research/watched-visuals-03-documentary.md` | 10 Shorts in full, Latest order, 21:57–22:14 EST |
| Motivation | `docs/research/watched-visuals-04-motivation.md` | 10 Shorts in Latest order, 21:57–22:13 EST |
| Finance Authority | `docs/research/watched-visuals-05-finance.md` | 10 Shorts (5 + 5), 21:57–22:16 EST |
| Storyteller | `docs/research/watched-visuals-06-storyteller.md` | 10 Shorts, 21:57–22:18 EST |

Each watched file ends with a "Corrections to the old reconstruction"
section — those corrections are the core of this job. Nothing was
invented beyond the watched files; where a watched file says a claim
is wrong, it was removed rather than softened.

## 2. What changed per template

`backend/video_pipeline/video_templates.py` — for each of the 6, the
`prompt_block` was rewritten as a complete AI-video-generation prompt
with the same 7 labelled sections in order as the What-If prompt
(GENERATE THIS VIDEO + FRAMING:, CAMERA:, LOOK:, COLOUR:, RHYTHM:,
TEXT:, SCRIPT:), and the `visual_grammar` fields were updated where
the watch contradicted them. Names, internal keys, caption mappings,
pacing niches, BPM categories and hold kinds are unchanged.

- **Faceless Short** — no split screen: full-bleed gameplay fills the
  whole frame and the story text is an overlay on top (two flat
  layers, never two panes). No cuts in the gameplay — one continuous
  first-person forward run; the text layer changes instead
  (phrase-by-phrase caption swaps, chat bubbles popping in and
  scrolling up, hard swaps of whole chat cards). Three text treatments
  (Reddit screenshot card / large word-by-word captions / fake chat),
  highlight yellow, pink/magenta, yellow-on-dark-bar, or none. The
  seamless loop (9 of 10) stays — it is observed here.
- **Science Documentary** — huge title card in the first ~2 seconds
  in every video; the cut is a scale shift (2–4 diagram/scale beats
  per 70–82 s video); burned-in type is a graphic object (huge bold
  rounded sans in a coloured pill, ribbon, cloud or speech bubble,
  15–90% of frame width); BOTH modes are real — text- and
  number-heavy diagrams AND near-wordless scale after the title.
  Payoff in the last ~10–15% (opening object returned at a new scale,
  shrunk to a dot, or replaced by an oversized object) — not withheld
  to a final third. Removed: "almost no on-screen text", "text is
  rare", "no caption, no title card", "End in silence".
- **Motivation** — default caption is white bold LOWERCASE; yellow
  bold italic is reserved for money figures and quoted speech;
  emphasis by extra-bold weight is common; captions can gap (some
  frames carry none); split-screen Q&A is a real variant. NO smooth
  zoom drift anywhere — cuts and punch-ins only (punch-in to
  110–120% every 3–4 cuts is observed). Removed "slow zoom drift
  runs under everything" from prompt, framing and zoom_rules.
- **Finance Authority** — NO charts, maps, graphs or presenter in
  any of the 10. Numbers are giant headline words ("$140 million",
  "108 DAYS", "99%") or spoken only; the visual is full-bleed stills
  and archival footage plus type; motion is a slow Ken Burns zoom on
  stills or native footage motion; holds 3–6 s, up to 20+ s on
  interview. Two text systems, honestly described: giant headline
  cards (often no subtitles) vs. consistent white bold outlined
  captions with one green/yellow highlight word. The caption
  template stays `clean_lower` (pipeline) — the prompt's TEXT section
  describes both observed systems instead of claiming one rule.
- **Storyteller** — base is the consistent official host system
  (medium close-up, head-and-shoulders, centred; plain wall or
  full-frame still photograph as backdrop; bold condensed serif
  captions, white with the key word in orange, thick black outline,
  lower-centre, 2–4 words per beat). The interrogation/CCTV footage
  is the evidence variant. The "JCS" Shorts are re-uploader clips,
  not one system — JCS has no Shorts tab (provenance stated in
  `video-visuals.md` §6 and the watched file, not in user-facing
  copy, which names no creator). No push-ins, no silence, no music
  anywhere — the voice is continuous; the stillness is visual, not
  audible. Removed: "slow push-in into a document", "silence before
  the payoff line", "long pauses before the important line".
- **Visual Comedy** — NO seamless loop in 9 of 10: one-way reveal or
  departure (empty room, collapsed boxes, crumbs), the end does not
  return to the first frame. *(Template removed 2026-12-01 — research
  kept; the rebuild findings below are the record of what changed.)* Frame one is a plain, legible, ordinary
  setup in 7 of 10 — the impossibility is NOT yet visible. Static
  camera (only sustained move: one slow pull-back reveal); scale
  changes by cut, never by zoom; title pills in the trick-builder
  half (3 of 5), no burned-in title in the reaction half. Removed:
  "end frame rhymes with the first frame so the clip loops
  seamlessly", "frame one is the impossibility, already in motion".

### Pipeline changes

- **Visual Comedy:** `video_transition_mode` ZoomIn → `None`
  (watched: no zooms in trick content). *(Template removed 2026-12-01.)*
- **Motivation:** `video_transition_mode` ZoomIn → `None` as well.
  The watch observes punch-ins to 110–120% every 3–4 cuts — but a
  punch-in is an instant reframing by cut, and the local ZoomIn
  effect is a slow zoompan (100% → 110%) on emphasis segments, i.e.
  the exact smooth zoom the watch found nowhere ("no smooth zoom
  drift observed anywhere"). Hard cuts already express the observed
  punch-ins, so the override is gone rather than kept on a loose
  reading of "punch on emphasis". If a future local-pipeline
  punch-in is ever an instant cut to a tighter framing, it can map
  to the observed rule — the current slow zoompan cannot.
- No other pipeline setting changed (caption template, pacing niche,
  BPM, hold kind, `max_clip_duration`, `bgm_volume` all as before).

### Descriptions changed (one line each)

- Faceless Short: "Faceless short: full-bleed gameplay underneath,
  story text overlaid on top, one text style throughout."
- Science Documentary: "Flat-vector science: one focal object per
  frame, scale shifts instead of cuts, big graphic type."
- Finance Authority: "Calm finance explainer: the number is the
  hook, stills and archival footage, held long enough to read."
- Visual Comedy: "The sight is the payload: plain setup, one cut
  per trick, one-way reveal." *(Template removed 2026-12-01.)*
- Motivation and Storyteller descriptions were NOT contradicted by
  the watch and are unchanged.

## 3. `docs/research/video-visuals.md`

§§2–7 rewritten from the watched files and marked OBSERVED (date/time
+ video count each); each section keeps a "Corrections to the old
reconstruction" note. The method table at the top (§§2–7 rows) now
says WATCHED LIVE with the counts, and the sources list points at the
watched files. §8 mapping table updated where it contradicted the
watch: faceless cut rhythm (0 cuts — one continuous run), documentary
scale shifts (2–4 beats per video), finance visuals (stills +
archival + type, no charts/maps), storyteller base (host system),
comedy loop (one-way reveal, no loop), What-If cut rhythm (3–4 s,
observed) — the comedy row in §8 was removed with the template
(2026-12-01). A "Loop/ending honesty" note records the per-system ending
(faceless loops, comedy does not). §1 is untouched except the method
table (which now also notes the 20-video watch). Nothing in §§2–7
remains reconstruction.

## 4. Verification

- `backend/tests/test_p4_prompts.py`: **17 tests OK in 345.298s**
  (was 10) — 7 new `WatchedCorrectionsTests` pin the corrections
  (6 now — the comedy correction test was removed with the template
  2026-12-01):
  no "split screen" in faceless prompt/grammar + full-bleed present;
  documentary title card in the first ~2 s + payoff in the last
  10–15% + both text modes + old claims gone; no "zoom drift" in
  motivation + lowercase/money/quotes + ZoomIn override gone;
  no chart/map/graph (word-boundary) in finance + headline + Ken
  Burns + two text systems; no "push-in" / "silence before the
  payoff" in storyteller + host system present; no "loops
  seamlessly" / "rhymes with the first" in comedy + plain setup +
  ZoomIn override gone (that test is gone with the template); all 6
  changed templates render through the local pipeline (canned script +
  real Kokoro TTS, thumbnail extracted) — 5 now. What-If tests
  untouched and passing. Full record: `p4-watched-proof/PROOF.md`.
- Full suite: **543 tests OK in 1046.932s** (536 P4 baseline + 7
  new), zero failures, zero skips — run on a free machine after the
  last edit. Full record: `p4-watched-proof/PROOF.md`.
- `npx tsc --noEmit` in `frontend/web`: clean.
- Live checks (demo@local): `/health` ok; `GET /templates/video`
  returns all 7 with the new names/descriptions and
  `video_transition_mode: null` on every template (7 then; 6 now — the
  Visual Comedy template was removed 2026-12-01); unauthenticated
  `/templates/video` → 401. Backend restarted once to pick up the
  rebuild (and again after a VM restart — see §5).
- Proof renders (`p4-watched-proof/renders/`, canned script + real
  Kokoro TTS, fresh 540×960 frame jpgs): Faceless Short 11.87 s,
  Science Documentary 12.70 s, Motivation 9.00 s, Finance Authority
  15.00 s, Storyteller 13.33 s, Visual Comedy 9.00 s (archived proof —
  template removed 2026-12-01). Served thumbnails in
  `backend/video_pipeline/thumbnails/` refreshed for the 6 changed
  templates. These are local-pipeline renders, NOT AI-video-model
  output — no AI-video key exists.
- Studio picker screenshot (Playwright, demo@local):
  `p4-watched-proof/final-studio-picker.png` — all 7 names with the
  new descriptions and real-frame thumbnails (7 then; 6 now), viewed
  directly.

## 5. Open items / honest notes

- No AI-video API key exists: the prompts have never been fed to a
  video model here. The first real test of a prompt is running it
  against a video model (Veo / Sora / Runway / Kling) with a key,
  then comparing the output frame by frame against the watched
  system in `video-visuals.md` §§2–7.
- Local renders still use generated colour-base segments: the prompts
  describe looks the local renderer cannot produce (gameplay,
  flat-vector animation, real faces, archival footage). The prompts
  carry no disclaimer about that (user's rule) — the limitation is
  documented here instead.
- **VM restart mid-job (2026-11-30 ~03:41 EST):** the VM restarted
  while this job was running — `/tmp` was wiped and all three
  services went down. Nothing in the repo was lost (workspace
  persists); the proof renders, test results and code edits all
  survived. All three services were restarted from their own venvs
  (Kokoro from `services/kokoro-tts/venv`): backend :8000, frontend
  :3000, Kokoro :8880 — all healthy again, and the live checks above
  were re-run against the post-restart backend.
- **Studio picker screenshot needed `localhost`, not `127.0.0.1`:**
  the Next 16 dev server blocks cross-origin dev resources from
  `127.0.0.1` (HMR websocket), and under `127.0.0.1` the pages never
  became interactive in headless Chromium (login form submitted
  natively, Studio mode clicks did nothing, no React renderer
  registered, no JS errors). Under `localhost:3000` the same pages
  work normally. This is a dev-server origin quirk, not a product
  bug — but Playwright probes should use `localhost:3000` from now
  on. The API login + cookie injection was used to establish the
  session because the login page would not submit under 127.0.0.1.
- **Stale line in P4-PROMPTS.md §2:** the caption table there still
  says Faceless Short is a "split-screen loop" — that was true of the
  reconstruction and is now wrong. P4-PROMPTS.md is the record of
  the previous job, so it was left as-is; this doc is the correction.
- **Ambiguities the watched files leave open:** the Motivation
  caption default (white bold lowercase) vs. the pipeline's
  `hormozi_classic` caption template (keyword highlight) — the
  prompt now states the observed rule (yellow = money/quotes), but
  the local burn still uses the P0 template; the finance caption
  template stays `clean_lower` while the prompt describes two
  systems — the local burn can only express one. Both are honest
  prompt-vs-pipeline gaps, flagged here rather than papered over.
  The documentary `text_size_pct` (3.4) still describes the small
  subtitle track, while the dominant burned-in type is huge (15–90%
  of frame width) — the grammar notes say so explicitly.
- Nothing committed or pushed.
