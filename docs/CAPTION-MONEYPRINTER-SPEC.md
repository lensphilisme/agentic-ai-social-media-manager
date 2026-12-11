# Caption + MoneyPrinterTurbo Customization Spec

**Status:** SPEC ONLY — no code. A future coder must be able to implement from this
document alone.
**Date:** 2026-11-29. **Research basis:** `docs/research/captions-editing.md`
(read it first — this spec cites it as [R§n]).
**Scope:** (A) our caption engine `backend/captions/` + `backend/video_pipeline/`;
(B) MoneyPrinterTurbo's pipeline in `vendor/MoneyPrinterTurbo` (customize via config /
wrapper / fork-patch — never edit vendor code in place without recording the patch).
**Non-goals:** no new platforms, no publishing changes, no judge changes.

> **Coordinator's final pass (2026-11-29):** this spec was written by the captions
> research agent from `docs/research/captions-editing.md` and reviewed, not
> rewritten, here. Two things to know before implementing:
> 1. **Hormozi conflict — unresolved by design.** This spec's Hormozi template
> (Montserrat Black, ALL CAPS, one `#FFD93D` keyword, karaoke) is pinned by 4
> independent breakdowns — but the shorts study measured the same creator as
> mixed-case white, emphasis by extra-bold weight only, *no* karaoke, *no* colour
> changes, and calls the all-caps yellow look the copy, not the source. Both may
> be right at different times (editors and style changed; exact font unconfirmed).
> Implement BOTH as `hormozi_classic` and `hormozi_current` and A/B them; never
> hard-code one as "the Hormozi style". See `docs/VIRAL-PLAYBOOK.md` §0.
> 2. **Verification status.** No video was watched directly; timelines are
> reconstructions from published breakdowns. Retention/view-lift numbers and
> cuts-per-minute benchmarks are vendor/guide-cited, not independently verified.
> Creole/Spanish caption conventions were not covered by any source — open item.
> The Autoclip adoption claim (~70% of this spec already implemented in
> `vendor/autoclip/captions.py`) was verified by reading that file, not by
> running it.

---

## 0. Design principles (normative)

1. **One style per video, one style per influencer by default.** Viewers learn where
   to look. The influencer record picks a caption template; the engine does not
   re-pick per clip. [R§1.2]
2. **Captions are a second input channel, not a transcript dump.** If the caption
   track reads like a subtitle file, it has failed. Every template below is word-timed.
3. **Never ship the generic defaults.** MPT sentence-mode size-60 YaHei subtitles and
   our SRT line-by-line burn are both explicitly banned as defaults after this spec
   lands. They remain available as `classic_line` / `clean_lower` for accessibility
   and professional content only.
4. **Timing is the product.** A caption 2 frames late reads as broken; a caption on
   the phoneme reads as professional. All timing tolerances in this spec are
   requirements, not aspirations.
5. **Every automated emphasis decision is reviewable.** Keyword highlight, emoji,
   B-roll pick and zoom trigger must be recorded in the job output (word, reason,
   timestamp) so a human or the judge can override it. Silent auto-decisions are a bug.
6. **Licensing is a hard gate, not a preference.** Only own / licensed / public-domain
   footage and music. Pexels/Pixabay/Mixkit-free/Coverr only from the free tier, with
   the per-clip licence checks in §7. MPT's bundled YouTube-ripped default music must
   be deleted, not used.

---

## 1. Caption engine — data model changes

### 1.1 Replace `CaptionStyle` (backend/captions/models.py)

The current model (`font_size`, `color`, `position: bottom|top`,
`max_chars_per_line`) cannot express any viral style. Replace with:

```python
class CaptionTemplate(BaseModel):
    key: str            # e.g. "hormozi", "karaoke_fill", "bold_pop", "clean_lower", "boxed", "single_word"
    label: str
    font_file: str      # bundled file, e.g. "Montserrat-Black.ttf"; NEVER a system font name alone
    font_name: str      # ASS/PIL font name matching font_file
    size_ratio: float   # font size as fraction of frame HEIGHT (scales across canvases)
    primary: str        # hex RRGGBB, base word fill
    accent: str | None  # hex, active/keyword word fill; None = no highlight
    accent_mode: str    # "active_word" | "keyword" | "karaoke_fill" | "none"
    outline: str        # hex stroke color
    outline_width: float  # in px at 1920h reference; scale linearly with height
    shadow: float       # px at 1920h reference; 0 = none
    bold: bool = True
    all_caps: bool = True
    position: str       # "lower_middle" | "center" | "bottom" | "top" | "custom"
    margin_v_ratio: float  # distance from bottom edge as fraction of height (lower_middle ≈ 0.30-0.35)
    max_words: int
    max_chars: int = 42
    max_gap_s: float = 0.4   # pause that forces a group break
    animation: str      # "none" | "pop" | "karaoke" | "scale"
    scale_percent: int = 118  # active-word scale for "scale"/"pop"
    pop_duration_s: float = 0.18
    boxed: bool = False
    box_colour: str = "#000000"
    box_alpha: int = 40      # 0-255 ASS alpha; 0 = opaque
    emoji: bool = False      # allow emoji tokens in this template (default False)
    line_spacing: float = 1.0
```

**Rules:**
- `size_ratio` is the source of truth for size; `font_size` in px is derived as
  `round(height * size_ratio)` at render time. Never store a px size as the template
  value (it breaks on 720p / 4K / 1:1 canvases).
- `margin_v_ratio` replaces `position: bottom|top`. `position` is a preset name that
  sets a default `margin_v_ratio`; the ratio is what renders.
- Keep the existing watermark fields on a separate `Watermark` model; do not mix
  watermark into the caption template.
- Backwards compatibility: `CaptionStyle(font_size=24, color="FFFFFF",
  position="bottom")` must keep working by mapping to template `classic_line`
  (size_ratio 24/1920 is wrong for vertical — map explicitly: classic_line at
  1080×1920 = 54 px; document the mapping in code, do not silently preserve 24 px).

### 1.2 Word grouping (replace srt.py `group_words` logic for burn-in)

Grouping order (Autoclip's rule, adopted verbatim — vendor/autoclip captions.py):
1. Break after a word ending a sentence (`. ! ?` — and `…`).
2. Break on a gap `> max_gap_s` (default 0.4 s) between words.
3. Break when the group reaches `max_words`.
4. Never split a word; a single long word is its own group.
5. Never let a group span two sentences, even if it is under the word cap.
6. Minimum display: each word must be visible ≥0.3 s (BBC guidance via [R§1.7]).
   If Whisper gives a word a shorter span, extend its display to the next word's
   start (hold), never shrink the previous word.

### 1.3 Rendering — move burn-in from SRT to ASS

- `burn.py` must generate an **ASS** file (via pysubs2, as Autoclip does) and burn
  with `ffmpeg -vf ass=<file>` instead of `subtitles=<srt>:force_style=...`.
  SRT cannot express per-word color/scale/karaoke — this is the single blocking
  change for every template below. Keep `to_srt`/`to_vtt` as sidecar exports only
  (platforms that accept subtitle uploads); they are never the burn-in path.
- ASS style fields to set per template: Fontname, Fontsize (derived), PrimaryColour,
  SecondaryColour (= accent, drives `\kf` fill), OutlineColour, BackColour (box),
  Bold, Outline (scaled), Shadow (scaled), BorderStyle (3 if boxed else 1),
  Alignment (8=top, 2=bottom — ASS has no "lower_middle"; emulate with MarginV),
  MarginV (`height * margin_v_ratio`), MarginL/R (`height * 0.03`), WrapStyle 0,
  ScaledBorderAndShadow yes, PlayResX/Y = actual canvas.
- **Karaoke (`\kf`):** durations in centiseconds per word; roll the inter-word gap
  (<0.5 s) into the preceding word's duration so the sweep stays locked to audio.
- **Scale/pop:** one Dialogue event per word; each event renders the full group with
  the active word wrapped in `{\c<accent>\fscx<scale>\fscy<scale>}` and `{\r}` reset.
  Hold the last word's event until the group end so the caption never blinks out
  early. Pop animation duration 0.18 s, overshoot cap 1.35× (MPT's spring constants,
  adopted).
- **Timing tolerance:** every event's start must equal the word's start ±0.04 s
  (±1 frame at 24 fps). Log any word whose start was adjusted by more than that.
- **Fonts to bundle** (all OFL, in `backend/media_engine/providers/fonts/` alongside
  the existing Montserrat): Montserrat-Black (900), Anton, Bebas Neue, Poppins-Bold,
  Inter-Variable, TikTok Sans (OFL, github.com/tiktok/TikTokSans). Verify each file
  covers the influencer's languages — Haitian Creole (à è ò, etc.) and Spanish (ñ á
  é í ó ú ¡ ¿) must render; test with a pangram before enabling a font for an
  influencer. **Open item:** no source found for Creole/Spanish caption conventions;
  default to the same templates with a font-coverage check, and flag for research.

---

## 2. Caption templates — exact params (1080×1920 reference)

All sizes below are given as `size_ratio` (×1920 = px). Position is `margin_v_ratio`
from the bottom unless stated. Stroke/shadow scale linearly with height.

### T1 `hormozi` — DEFAULT for business / finance / motivation / fitness
| Param | Value |
|---|---|
| Font | Montserrat Black (fallback Anton) |
| Case | ALL CAPS |
| size_ratio | 0.052 (≈100 px) |
| Primary | `#FFFFFF` |
| Accent | `#FFD93D` (yellow); green `#39FF14` variant `hormozi_green` for money content |
| Accent mode | `keyword` — exactly ONE word per group, the noun/verb carrying meaning |
| Outline | `#000000`, width 5.0 (≈10 px at 1920h) |
| Shadow | 0 (stroke does the work); optional light shadow 1.0 |
| Bold | true |
| Position | lower_middle; margin_v_ratio 0.35 (≈Y 1250 px, 65% from top) |
| max_words | 3 (1–3 per beat) |
| Animation | `pop`, scale 105, duration 0.18 s |
| Emoji | false |
| Line spacing | 1.0; letter spacing 0 to −2% where the renderer supports it |
| Notes | Never two highlighted words in one group. Never highlight adjectives/filler. |

### T2 `bold_pop` — DEFAULT for comedy / entertainment / Gen Z
| Param | Value |
|---|---|
| Font | Anton |
| Case | ALL CAPS |
| size_ratio | 0.062 (≈119 px) |
| Primary | `#FFFFFF` |
| Accent | `#FFE500` |
| Accent mode | `active_word` (every spoken word lights up in turn) |
| Outline | `#000000`, width 5.0 |
| Shadow | 0 |
| Position | lower_middle; margin_v_ratio 0.24 |
| max_words | 4 |
| Animation | `scale`, scale_percent 118 |
| Emoji | false (emoji is a separate overlay pass, §4) |

### T3 `karaoke_fill` — DEFAULT for tutorials / stories / clips >30 s
| Param | Value |
|---|---|
| Font | Anton |
| Case | ALL CAPS |
| size_ratio | 0.058 (≈111 px) |
| Primary | `#FFFFFF` |
| Accent | `#31E981` (green fill); yellow `#FFE500` variant allowed |
| Accent mode | `karaoke_fill` (`\kf` sweep) |
| Outline | `#000000`, width 4.0 |
| Shadow | 0 |
| Position | lower_middle; margin_v_ratio 0.24 |
| max_words | 5 |
| Animation | `karaoke` |
| Notes | Whole line visible; viewer can read ahead. Inactive words stay full white (not grey) in this variant; grey-unplayed (`#888888`) variant `karaoke_dim` for music/lyric content. |

### T4 `single_word` — hooks only (first 3–5 s, or rap/motivation peaks)
| Param | Value |
|---|---|
| Font | Anton |
| Case | ALL CAPS |
| size_ratio | 0.075 (≈144 px) |
| Primary | `#FFFFFF` |
| Accent | `#FFE500` |
| Accent mode | `active_word` |
| Outline | `#000000`, width 5.0 |
| Position | center; margin_v_ratio 0.50 |
| max_words | 1 |
| Animation | `scale`, scale_percent 115, 100 ms hold |
| Notes | NEVER for a full clip. Engine must auto-switch to T1/T2 after the hook (see §5.2). |

### T5 `clean_lower` — professional / talks / LinkedIn / finance-authority
| Param | Value |
|---|---|
| Font | Inter |
| Case | sentence case (all_caps false) |
| size_ratio | 0.034 (≈65 px) |
| Primary | `#FFFFFF` |
| Accent | none |
| Outline | `#000000`, width 2.0 |
| Shadow | 1.0 |
| Bold | false |
| Position | bottom; margin_v_ratio 0.10 |
| max_words | 8 |
| Animation | `none` |

### T6 `boxed` — bright footage / explainer / news-style
| Param | Value |
|---|---|
| Font | Anton |
| Case | ALL CAPS |
| size_ratio | 0.052 (≈100 px) |
| Primary | `#FFFFFF` |
| Accent | `#FF4D4D` |
| Accent mode | `active_word` |
| Outline | width 0 |
| Boxed | true; box `#000000`, alpha 30 |
| Position | lower_middle; margin_v_ratio 0.24 |
| max_words | 4 |
| Animation | `scale`, scale_percent 112 |
| Notes | Keep the box narrow — never cover faces/products. Prefer T6 automatically when median frame luminance is high (see §5.3). |

### T7 `classic_line` — accessibility / legacy (NOT a default)
Sentence-mode SRT-style burn: Inter or system sans, size_ratio 0.028, white, thin
outline 1.5, bottom, max 42 chars, max 2.5 s/cue, no animation. Kept for
accessibility-first exports and backwards compatibility.

### T8 `two_speaker` — podcast / interview (modifier, not a standalone template)
Applies T1 or T3 per speaker: speaker A white, speaker B italic yellow
(`#FFD93D`, italic on). Speaker identity comes from diarization if available,
else from the transcript's speaker labels. Color assignment is fixed for the whole
clip. Requires speaker-labeled words; if unavailable, fall back to T1 and log it.

**Template selection rule (engine):** influencer record stores `caption_template`
(default T1). Category overrides: comedy→T2, tutorial/story>30 s→T3,
professional→T5, bright footage→T6 (auto-detect, §5.3). Hook uses T4 for the first
3–5 s only, then the influencer's template. One template per video otherwise.

---

## 3. Keyword highlight — decision rules (engine-executable)

The keyword is the highest-leverage automated decision in the pipeline. Rules,
in priority order, evaluated per caption group:

1. **Numbers and money** — any token containing a digit (`$10k`, `40,000`, `3x`,
   `50%`) is the keyword. (Numbers are the most-highlighted tokens in every guide.)
2. **Named entities** — product names, person names, brand names (from the
   influencer's entity list + NER on the transcript). One per group max.
3. **Action verbs / emotional peaks** — verbs in the influencer's emphasis lexicon
   (per-influencer list, seeded: `stop, start, free, secret, never, always, win,
   lose, money, now, first, last, only`) and words with Whisper probability <0.7
   that are content words (uncertain words are often emphatic — verify, don't drop).
4. **Fallback:** the longest content word in the group (noun/verb, not adjective,
   article, or filler). If the group is all filler, highlight nothing.
5. **Hard constraints:** max ONE highlighted word per group; never highlight the
   same word twice in adjacent groups; never highlight `um/uh/like/you know` (those
   words should have been removed — §5.1); never highlight a word the engine is not
   confident was transcribed correctly (Whisper prob <0.5 → no highlight, flag for
   review).
6. **Record:** every highlight decision as `{word, start_s, rule_fired, template}`
   in the job output. The judge checks: ≤1 highlight per group, no filler highlighted.

**Emoji rules (only when template allows or influencer opts in):**
- Max 3 emojis per 60 s clip; only on words carrying feeling (emotion/food/money
  lexicon per influencer); emoji appears with its caption group and disappears with
  it; never replaces a word; never on finance-authority content (T5) or news (T6).
- Emoji is a still image that scales in (0.18 s pop), positioned immediately after
  the word it illustrates. Auto-placement must be listed for review; a wrong emoji
  is worse than none.

---

## 4. Edit decisions the engine must make (video_pipeline)

### 4.1 Silence + filler removal (NEW — highest ROI, pure-transcript work)
- **Silence trim:** cut inter-word gaps >0.5 s in short-form output (0.7 s for
  finance-authority). Do NOT cut to zero: leave 0.12 s of room tone / breath.
  Implementation: from Whisper word timings; cut video+audio together at the same
  timestamps; log each cut `{start, end, duration}`.
- **Filler removal:** delete tokens in the filler set (`um, uh, er, ah, you know,
  like` [discourse use only — do not delete lexical "like"], `I mean, basically,
  actually` [only when sentence-initial and followed by a pause]) from audio+video.
  English only in v1 (Descript's filler detection is English-only; match that scope
  honestly). Review list required: every removed filler is listed; a human can
  restore any of them.
- **Retakes / false starts:** detect a repeated phrase start within 3 s
  ("I think— I think the real…") and keep only the last (cleanest) take. v1: flag
  candidates for review; auto-remove only exact-duplicate 2–4 word repeats.
- **Protected pauses:** never trim a pause that (a) precedes a punchline/number
  (next word is a keyword per §3), (b) follows a completed sentence that is the
  clip's payoff line, or (c) is inside a story/emotional segment (category
  story/emotional). "A beat before a punchline gives the point room to land."
- **Jump-cut smoothing:** after a filler/silence cut, alternate punch-in (§4.3) so
  the jump reads as an intentional angle change. No morph/AI smoothing in v1.

### 4.2 Moment scoring — extend `moments.py` toward OpusClip's model
Keep the existing heuristic/LLM methods and their honest labeling. Add, in order:
1. **Hook score (0–25):** first 3 s contain a question, a number, a contradiction,
   or a second-person address ("you"); penalize greetings ("hey guys", "welcome back",
   "in this video") and setup.
2. **Flow score (0–25):** window opens on a sentence start and closes on a sentence
   end (already enforced by boundary snapping); contains a setup → payoff arc
   (question early + answer/claim late); penalize mid-thought starts/ends.
3. **Value score (0–25):** concrete nouns/numbers density; emotional valence words;
   quotability (a self-contained statement 8–20 words long that survives without
   context).
4. **Trend score (0–25):** topic-keyword overlap with the influencer's niche + current
   trend terms (from the trends feed, when available; 0 when no trend data — never
   fake it).
5. **Audio signals (when audio features exist):** pace shift (words/min changes
   >20% around the key moment), pitch-range widening, laughter/applause, well-timed
   pause before the key line. v1: pace + pause only (computable from Whisper words);
   pitch/laughter are v2 (need audio analysis).
6. **Total 0–100, calibrated like OpusClip's 0–99.** Use ONLY as a ranking signal
   for the review queue. Never present it as a view prediction. Record sub-scores
   and reasons per clip. Threshold: review clips in score order; do not auto-drop
   below-threshold clips until the judge has calibration data from real posts.
- **Boundary refinement (adopt Autoclip boundaries.py verbatim):** sentence snap
  (search ±12 words, prefer earlier start), duration clamp to the configured range
  (default 20–90 s for long→short; 15–60 s candidate windows stay), silence
  alignment (search radius 0.75 s; start 0.12 s into the silence; hold 0.28 s after
  the last word; 0.04 s margin; fallback pad 0.25 s lead / 0.35 s tail).

### 4.3 Zooms / punch-ins (NEW — FFmpeg `zoompan`/`scale+crop` keyframes)
- **Trigger rules (in priority order):**
  1. On a jump cut created by filler/silence removal → alternate 100% / 112%.
  2. On a keyword per §3 that is a number or a punchline word → punch to 120–130%
     for 1–3 s, centred on the face (eyes), return to 100% on the next cut.
  3. On a new idea / new sentence starting a list item → slow push 100% → 108–118%
     over the sentence.
  4. If a single static shot runs >20 s with no other visual change → slow push
     100% → 120% across the shot.
  5. Final sentence (takeaway/payoff) → slow zoom-out, finishing on the last word.
- **Limits:** max 2–3 zooms per 30 s; never on consecutive sentences; never across a
  cut; never zoom toward frame centre (aim at the detected face / eyes; fall back to
  upper-third centre if no face); never exceed 120% on 1080p source (150% absolute
  max; 4K source allows 200%).
- **Captions do not move with the zoom.** Render order: zoom the video first, burn
  captions after, on the final canvas.
- **Record** each zoom `{start_s, end_s, from_pct, to_pct, trigger, word}`.

### 4.4 B-roll insertion (NEW — long→short and faceless)
- **Trigger rules (engine-executable):** cut to B-roll when (a) the narration
  introduces a new concrete entity (noun: object/place/person/tool/document/screen)
  not shown in the current shot; (b) a jump cut needs covering; (c) the same shot
  has run >4 s in a short (or >40 s in long-form) with no visual change;
  (d) the narration gives a number/process worth showing (chart, screenshot, demo).
  **Do NOT cut away** when the speaker is making an argument, expressing an opinion,
  or delivering the payoff line — those stay on the face.
- **Hold durations:** talking-head short 2–4 s, return before the sentence ends;
  standard cutaway 2–5 s; simple object 1.5–3 s; impact insert 0.5–1.5 s;
  establishing 2–6 s; emotional 4–8 s; photo 3–8 s; screenshot 4–10 s;
  chart/map 5–12 s. Past 6 s in a short, it stops being B-roll — it must earn the
  time on its own terms.
- **Cut points:** land on a breath pause or word break; never mid-word. Vary shot
  distance (never close-up → close-up). Match A-roll resolution/frame rate/color.
- **Sourcing (in priority order):** (1) influencer's own footage library;
  (2) Pexels / Pixabay / Coverr / Mixkit-free via API with per-clip licence check
  (§7); (3) AI-generated B-roll only when no real footage matches AND the
  influencer opts in (label AI-generated in the job record). Never use a clip whose
  licence is Restricted, editorial-only, or NC. Never reuse the same B-roll clip
  twice in one video. Never use recognizable people/brands in a misleading or
  endorsing way.
- **Audio under B-roll:** narration continues; B-roll's own audio muted; whoosh
  400–500 ms starting 10–20 ms before the cut (only for fast/energy cuts — §4.5).
- **Record** each insert `{start_s, end_s, trigger_entity, source, licence, clip_id}`.

### 4.5 Sound design (NEW — FFmpeg audio graph)
- **Mix targets:** dialogue −14 LUFS integrated, peak ≤ −1.5 dBTP; music bed
  18–20 dB below dialogue; SFX −18 to −12 dB.
- **Ducking (mandatory when music is present):** sidechain compression
  (`sidechaincompress=threshold=0.02:ratio=8:attack=100:release=500`) or volume
  automation: music 100% → 20% under speech (fade in 0.5 s before speech, fade out
  1.0 s after), never to 0%. Cut 2–4 kHz on the music bed for speech clarity.
  Static `bgm_volume=0.2` (MPT's current behavior) is NOT ducking and is not
  acceptable as the final mix.
- **Music selection:** instrumental only under voice; BPM by category — calm 60–80,
  standard 90–110, upbeat 120–140; educational 70–90 lo-fi/piano; entertainment
  110–130 electronic. Music runs 5–10 s longer than the video.
- **SFX map:** whoosh on fast B-roll/zoom transitions (400–500 ms, start 10–20 ms
  before the visual); pop on caption emphasis/keyword (<200 ms); click on UI
  (<100 ms); riser 1–3 s before a reveal; single hit/boom or silence on the hook
  opening. Max 2–3 SFX per 30 s. Every SFX is recorded with timestamp + reason.
- **Silence:** the hook may open on silence; a beat before a punchline is protected
  (§4.1). Never add music under the first 0.5 s if the hook is a cold open line.
- **Voice processing (TTS + recorded):** HPF 80 Hz; cut ~500 Hz; boost 2–5 kHz;
  light compression 3:1. Target −14 LUFS for the final mix.

### 4.6 Reframing (extend `clip.py`)
- **v1 (build first):** face detection (OpenCV Haar/DNN or MediaPipe — pick one,
  record the choice) → crop window follows the face centroid with smoothing
  (no jitter: window moves at most X px/frame, ease toward target); if no face,
  centre crop. If two faces and the speaker changes (audio diarization or
  transcript speaker labels), pan smoothly to the active speaker; never jump-cut
  the crop window.
- **v2:** object/action tracking (largest moving subject), split-screen layout for
  two-speaker content, "widen when referenced" rule: if the transcript references
  a visible object/screen while the crop is tight on the face, widen the crop or
  cut to B-roll of that object (§4.4) instead of cropping it out.
- **Invariants:** output 1080×1920; face's eyes in the upper third; never crop the
  mouth out of frame; captions live in the middle 70% vertical and must not cover
  the mouth; keep clear of the right-hand button rail and bottom 15% UI zone.
- **Record** the reframe mode (`centre` | `face_track` | `speaker_switch` |
  `split`) per clip.

### 4.7 Pacing targets (engine config per category)
| Category | Visual change every | Silence trim | B-roll cadence | Zoom cadence |
|---|---|---|---|---|
| Finance / business authority | 4–6 s | >0.7 s | every ~12–15 s, charts | 1 per clip, on the number |
| Education / explainer | 3–5 s | >0.5 s | every ~8–10 s | on each new concept |
| Motivation (Hormozi) | 1–3 s jump cuts | all | minimal / none | every 3–4 cuts, 110–120% |
| Comedy | 1–2 s | all (keep pre-punchline beat) | reaction shots | punchline 130% |
| News / commentary | 3–5 s | >0.5 s | evidence 4–10 s | sparingly |
| Fitness / tutorial | 3–5 s | >0.5 s | form close-ups | on the key cue |
| Story / emotional | 8–15 s | keep working pauses | emotional 4–8 s | slow push-in only |
Store as `PACING_PRESETS` keyed by influencer category; the influencer record picks
one. These are starting values, not platform law — the judge tunes them from real
retention data.

### 4.8 Color grade (NEW, light-touch)
- One fixed grade per influencer, applied as an FFmpeg filter chain after reframe,
  before captions: contrast + saturation lift (mild S-curve via `curves` or `eq`),
  optional teal/orange split at LOW intensity (shadows toward teal 5%, highlights
  toward orange 2–3%). Never grade skin into sunburn; never tint blacks visibly.
- Skip grading entirely for documentary/product content (accurate color matters).
- Keep MPT's BT.709 tagging. Grade intensity is a per-influencer setting, default
  off until the influencer's look is chosen.

---

## 5. Pipeline order (normative — the order matters)

For **long → short** (`backend/video_pipeline/service.py`):
1. Ingest (own/licensed gate unchanged).
2. Transcribe (word timings; keep Whisper probabilities).
3. **Clean transcript:** filler detection + gap measurement (§4.1) → produce an
   edit decision list (EDL) BEFORE cutting. Human/judge can review the EDL.
4. Score moments (§4.2) on the cleaned transcript.
5. Refine boundaries (sentence snap → duration clamp → silence align).
6. Cut + reframe (§4.6) with the EDL applied (silence/filler cuts).
7. B-roll inserts (§4.4) from the EDL + entity triggers.
8. Zooms (§4.3) from keyword/jump-cut triggers.
9. Grade (§4.8).
10. Captions (§1–§3) burned LAST, on the final canvas, with the template.
11. Sound mix (§4.5): duck music, SFX, loudness normalize to −14 LUFS.
12. Output the clip + a machine-readable `edit_report.json` (every decision in
    §§3–4.6 with timestamps and reasons) + the virality sub-scores.

For **faceless / MPT** (see §6): script → voice → visuals → captions → sound,
same order, same report.

**Render-order invariant:** captions are ALWAYS burned last. Zooms, reframes and
grades never move captions.

---

## 6. MoneyPrinterTurbo customization (vendor — config + wrapper first)

MPT pipeline today: topic → LLM script → TTS → footage (Pexels/Pixabay/Coverr/AI)
→ subtitles (edge timestamps or Whisper) → MoviePy assembly (max 5 s clips,
transitions, clip speed, cover fit) → BGM → 1080×1920 output.
Defaults that must change (config.example.toml values → new values):

| Setting | MPT default | New default | Why |
|---|---|---|---|
| `subtitle_display_mode` | `sentence` | `word_by_word` | Sentence mode is the generic tell |
| `subtitle_animation` | `none` | `pop_spring` | 0.18 s spring, 1.35× overshoot cap (already in code) |
| `font_name` | MicrosoftYaHeiBold.ttc | Montserrat-Black / Anton (per influencer) | YaHei is a CJK UI font; wrong voice for Latin short-form |
| `font_size` | 60 | 100 (≈0.052 × 1920) | Hormozi size; matches T1 |
| `stroke_width` | 1.5 | 5.0 (≈10 px) | Thin stroke vanishes after compression |
| `text_fore_color` | `#FFFFFF` | `#FFFFFF` (keep) + keyword accent `#FFD93D` | Keyword highlight is missing entirely — needs a code change, not just config (see below) |
| `subtitle_position` | `bottom` | `two_thirds_bottom` / custom 65% | Bottom is platform UI |
| `subtitle_background_enabled` | false | false (keep); true only for T6-equivalent bright footage | — |
| `bgm_volume` | 0.2 | 0.2 base + sidechain ducking | Static 0.2 is not ducking (§4.5) |
| `voice_rate` | 1.0 | 1.0 base, ±5% per-sentence variation | Flat rate is the AI-narrator tell |
| `video_transition_mode` | unset/random | hard cuts only; ZoomIn for emphasis | Fades/slides between unrelated stock = slideshow |
| `max_clip_duration` | 5 | variable 2–5 s by content (chart up to 12 s) | Fixed 5 s intervals are the other generic tell |
| `video_concat_mode` | random | sequential-by-script-order, unique clips only | Random order breaks the argument |

**Code changes needed in MPT (record as fork patches, do not hand-edit vendor/):**
1. **Keyword highlight in subtitles** — MPT's subtitle renderer has no accent
   concept. Add: per-word color override (active/keyword word in accent color)
   using the same per-word event technique as Autoclip (§1.3). Keyword selection
   uses §3 rules on the script text (script words are known before TTS, so
   selection is exact, not transcribed).
2. **Semantic footage matching** — replace keyword-only stock search with
   entity/action matching per script sentence (nouns + verbs → search terms;
   prefer clips whose tags match ≥2 entities). Keep
   `_prioritize_unique_source_clips` on. Log the match reason per clip.
3. **Variable clip duration** — clip length from the sentence it covers
   (sentence duration + 0.5 s), clamped to the §4.4 hold table, instead of a fixed
   `max_clip_duration`.
4. **TTS prosody** — script generator must emit `[pause: Xs]` tags (Edge TTS
   supports them) before punchlines/numbers and after the hook; per-sentence rate
   variation 0.95–1.05×; one consistent voice per influencer (prefer Kokoro /
   ElevenLabs / Chatterbox-cloned over Edge default; record the voice id per
   influencer).
5. **Script prompt** — hook in the first line (question/number/contradiction, no
   greeting); one quotable sentence per 15–20 s; payoff line at the end; no
   "Firstly… Secondly… In conclusion" listicle cadence. The script is scored by
   §4.2's hook/flow/value checks before rendering; below-threshold scripts are
   regenerated, not rendered.
6. **Music ducking + BPM selection** — sidechain duck under narration; BPM by
   category (§4.5); instrumental only. Delete MPT's bundled YouTube-ripped default
   music; source beds from Pixabay Music / licensed libraries only.
7. **Post-render scoring** — run §4.2 scoring over the finished video's transcript
   + audio features; attach scores to the task record; below-threshold outputs go
   to review, not to publish.

---

## 7. Licensing checklist (engine must enforce)

- [ ] Footage: own library, or Pexels / Pixabay / Coverr / Mixkit-free only.
  Mixkit: check the per-clip badge — Restricted = personal/non-commercial only, never use.
- [ ] Never sell/redistribute a clip unaltered; never use footage as a trademark.
- [ ] No identifiable person used in an offensive/misleading way or implying endorsement.
- [ ] Pixabay: no commercial use of clips showing recognizable trademarks.
- [ ] Wikimedia Commons: per-clip licence (CC BY / BY-SA / NC) — NC never for monetized posts.
- [ ] Music/SFX: Pixabay Music, Mixkit, YouTube Audio Library, or paid licensed libraries only. No YouTube-ripped tracks.
- [ ] AI-generated B-roll: only with influencer opt-in; record as AI-generated.
- [ ] Every clip/asset in `edit_report.json` carries `{source, licence, clip_id}`.

---

## 8. Testing / acceptance (what "done" means per item)

- **T1–T7 render tests:** for each template, render a 10 s fixture (bundled test
  video + fixed transcript) at 1080×1920, 720×1280 and 1080×1080; assert: font
  size = height × size_ratio ±2 px; active-word color present in the ASS; no event
  starts >0.04 s from its word start; caption never overlaps the face band in the
  fixture (face at known coordinates); no caption wider than 80% of frame.
- **Grouping tests:** punctuation break, 0.4 s gap break, word-cap break, no
  cross-sentence groups, min 0.3 s/word display.
- **Filler/silence tests:** fixture with known `um`s and 1.2 s gaps → EDL lists
  exactly those; protected pre-punchline pause survives.
- **Zoom tests:** fixture with a number keyword → zoom event exists, 120–130%,
  starts on the word, ends before the next cut; captions unmoved (ASS MarginV
  identical with zoom on/off).
- **Reframe tests:** two-speaker fixture → crop window switches speaker; no
  window jump >X px/frame (X set by implementer, recorded in the test).
- **Scoring tests:** hand-built windows (strong hook vs greeting open; complete vs
  mid-thought) score in the expected order; sub-scores recorded.
- **MPT tests:** config override produces word-by-word + pop + 100 px + 65%
  position in the rendered task; keyword accent present in the subtitle events;
  no two identical stock clips in one video.
- **Visual QA (human):** watch 3 clips per template on a phone, sound off. Pass =
  readable at arm's length, one place for the eye to land per beat, no UI overlap.

---

## 9. Prioritized build order

| # | Item | Why this order | Depends on |
|---|---|---|---|
| P0-1 | ASS burn-in (§1.3) + `CaptionTemplate` model (§1.1) | Blocks every template | pysubs2 (already in Autoclip) |
| P0-2 | T1 `hormozi` + T3 `karaoke_fill` + T5 `clean_lower` | Covers 80% of influencer content | P0-1 |
| P0-3 | Word grouping (§1.2) + timing tolerance | Correctness of P0-2 | P0-1 |
| P0-4 | Keyword highlight rules (§3) | The highest-leverage visual signal | P0-2 |
| P1-1 | Filler + silence EDL (§4.1) | Cheapest big win; pure transcript | transcribe word timings (have) |
| P1-2 | Boundary refinement (§4.2, Autoclip rules) | Fixes mid-thought clips | P1-1 |
| P1-3 | Moment sub-scores hook/flow/value/trend (§4.2) | Ranking signal for review queue | P1-2 |
| P1-4 | T2 `bold_pop`, T6 `boxed`, T4 `single_word` (hook-only) | Remaining templates | P0-2 |
| P1-5 | Face-track reframe (§4.6 v1) | Centre crop is a visible defect | OpenCV/MediaPipe choice |
| P2-1 | Punch-ins (§4.3) | Needs face position from P1-5 | P1-5, §3 |
| P2-2 | B-roll insertion (§4.4) + licence gate (§7) | Needs entity triggers + stock APIs | P1-1, Pexels/Pixabay keys |
| P2-3 | Sound mix: ducking + SFX + −14 LUFS (§4.5) | Needs EDL timing from P1-1 | P1-1 |
| P2-4 | T8 two-speaker + emoji pass (§3) | Needs diarization or speaker labels | P0-2 |
| P2-5 | Grade (§4.8) + pacing presets (§4.7) | Polish; tune from real data | P1-3 (judge feedback) |
| P3-1 | MPT config defaults (§6 table) | One-line changes, big effect | — (do early if MPT is used before P0 lands) |
| P3-2 | MPT keyword highlight + semantic footage + variable duration (§6.1–6.3) | Fork patches; record them | P0-4, §3 |
| P3-3 | MPT prosody + script prompt + post-render scoring (§6.4–6.7) | Needs §4.2 scorer | P1-3 |
| P3-4 | Audio signals for scoring (pitch/laughter), object tracking reframe v2 | v2; needs audio analysis | P1-3, P1-5 |

**Suggested first milestone:** P0-1 → P0-4 + P1-1, then re-run the full test suite
and render 3 clips per template for phone QA before touching P1-2 onward.

---

## 10. Open items / unknowns

- Creole/Spanish caption conventions and font coverage (see §1.3). Test pangrams;
  research needed.
- Pitch/laughter audio features for scoring (v2) — library choice open.
- Face-detection library for reframe (OpenCV vs MediaPipe) — pick at implementation,
  record the choice and why.
- MPT fork strategy: config-only first, or fork now? Recommend config-only (P3-1)
  immediately, fork patches (P3-2/3-3) only after P0 lands, so the patch surface is
  small and reviewable.
- Whether the judge should auto-reject below-threshold moment scores, or only rank
  them — needs calibration data from real posts; default to rank-only.
