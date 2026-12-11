# Video Skills — Claude Skills Linked to the Video System

**Date:** 2026-11-29 (P4, worker C). **Status:** linked and verified.

The user asked for the necessary Claude skills to be grabbed and linked to
the system, each with a picture as a thumbnail to pick from, for the P4
video-template work ("template" = templates the LLM uses to create video —
pixel-by-pixel VISUAL analysis, e.g. how Zack D. videos work).

**Honest headline first: the skill catalog has no faceless-video,
Crayo-style, or short-form-video skill.** `muse.skill_search` was run with
multiple queries from different angles (video creation, faceless short-form
video, Crayo-style / AI short video, video editing, captions/subtitles,
short-form viral hooks / B-roll) plus a regex sweep over the whole catalog
(`video|caption|short|faceless|creator|viral|reel|tiktok|youtube|podcast|audio`).
No skill in the catalog teaches faceless-short production, caption-burn
editing, or Crayo-style templating. The system's video knowledge therefore
still comes from its own research (`docs/research/video-visuals.md`,
`docs/research/captions-editing.md`) and its own pipeline code — the skills
below are adjacent playbooks whose rules the system already follows or now
composes into its prompts. Nothing here claims a skill wrote the templates.

**"Thumbnail to pick from" note:** Claude skills are text playbooks
(`SKILL.md` + references), not visual template cards — they have no
thumbnail image to show in a picker. The video templates themselves DO have
thumbnails (real frames, `GET /templates/video/<key>/thumbnail`, shown in
the Templates page and Studio picker). Do not present a skill as having a
thumbnail; the picker thumbnails belong to the 6 video templates, not to
the skills.

Standing rules: LangGraph is THE orchestrator; Postiz sidecar via API only;
approval gate admin-toggleable, default AUTONOMOUS; no new platform ENABLED;
English only; no music study.

---

## Linked skills

### 1. social-publishing — WIRED (prompt line) + reference

- **Path:** `/opt/muse/skills/social-publishing/SKILL.md`
  (+ `references/planning.md`)
- **What it covers:** planning and publishing social posts in the account's
  own voice — format choice (short vertical video, carousel, single image,
  text post), adapting each version to its destination (aspect ratio, crop,
  caption length, hashtags), fact-carefulness ("use facts from what they've
  told you... Check each against what the user or their account says before
  you share a draft"), approval covering only the exact version seen, and
  publish-then-read-back verification ("wait for media processing to finish
  and read the post back after publication", "never retry a publish
  automatically").
- **How the system uses it:**
  - **Wired:** `backend/prompts/loader.py` `VIDEO_SCRIPT_DELIVERY` — the
    line "Every number, name and date must be specific and checkable — never
    invent a statistic, a date, or a named source" is composed into every
    video-template prompt by `compose_system_prompt(video_template=...)`,
    after that template's own `prompt_block`. Guarded by
    `backend/tests/test_p4_video_skills.py` (present for all 7 templates then — 6 now,
    absent without a video template). The finance-authority and story
    templates already carried the same rule in their own blocks ("every
    claim must be checkable", "if a claim cannot be sourced to the evidence
    named, cut it"); the shared line extends it to the other five.
  - **Reference-only:** the planning rules ("compare posts of the same
    format and a similar age", "base each idea on what clearly worked") are
    the discipline behind the learning loop's A/B selection
    (`backend/orchestrator/ab_select.py` compares variants within the same
    niche + kind, with minimum samples and a margin) — the code was written
    from the P3 spec, not from the skill; the skill is the general playbook
    behind it. The publish/verify rules apply to the video publish step
    (Postiz sidecar / Post record / Studio review) as operating guidance for
    the agent, not as code the pipeline reads.
- **What it does NOT cover:** video editing grammar (cuts, zooms, caption
  placement, B-roll rules) — that lives in the 6 templates; caption-burn
  styling; short-form pacing; anything about Crayo/Zack D. visuals. Its
  Runway/Krea/vidIQ connector mentions are not used (no keys, Facebook-only,
  no generated-video service). It does not authorise publishing: the
  approval gate (admin-toggleable, default autonomous) still governs.

### 2. spoken-audio — WIRED (prompt line, partial)

- **Path:** `/opt/muse/skills/spoken-audio/SKILL.md`
- **What it covers:** making spoken audio from text — "write natural
  speech", "Keep Markdown, citation markers and attachment syntax out of
  the spoken text, and write numbers, times and abbreviations as they
  should sound", one voice per message, check the render before delivering.
- **How the system uses it:**
  - **Wired:** the plain-text half is in `VIDEO_SCRIPT_DELIVERY`
    (same loader wiring as §1): "Write plain spoken text only: no Markdown,
    no stage directions, no emoji, no citation markers, no links. The script
    is read aloud exactly as written and burned in as captions." The video
    script goes straight to Kokoro TTS exactly as written, so this rule is
    load-bearing, not decorative. Same test guards it.
  - **Deliberately NOT imported:** "write numbers, times and abbreviations
    as they should sound" (numbers as words). The same script is ALSO the
    caption track, where digits ("3.8 cm", "$2,400", "1984") read better
    than words, and Kokoro reads digits correctly — proven by all 7 P4
    proof renders (7 then; 6 now), whose canned scripts use digits throughout. Importing
    the words-half would make captions worse. Recorded here so nobody
    "fixes" it later without knowing why.
- **What it does NOT cover:** the system's TTS is Kokoro on :8880, not the
  skill's `/opt/hatch/bin/tts` binary; the skill covers voice notes and
  word-for-word readings, not video narration pipelines, caption timing, or
  multi-sentence script structure. It does not cover music, voices/casting,
  or publishing.

### 3. generate_podcast — WIRED (prompt line, partial) + reference

- **Path:** `/opt/muse/skills/generate_podcast/SKILL.md`
  (+ `references/script.md`)
- **What it covers:** researching, scripting and producing narrated audio —
  its `script.md` "Write it to be spoken" section: script goes straight to
  synthesis and is read exactly as written; leave out stage directions,
  markup, emoji, citation numbers, math symbols; write complete sentences;
  review the script as a listener and check every claim, name, number and
  date.
- **How the system uses it:**
  - **Wired:** the same plain-text line in `VIDEO_SCRIPT_DELIVERY` as §2 —
    the two skills agree on it, and both are cited in the loader constant's
    comment. Same test guards it.
  - **Deliberately NOT imported:** numbers-as-words (same caption conflict
    as §2); the "one point per segment / host handoffs / recap close"
    episode shape (video templates have their own structures — hook →
    conflict → payoff, evidence show-then-tell, etc.); the ~180 wpm
    long-form pacing (shorts run 9–15 s; pacing lives in the templates'
    `pacing_niche` + BPM rows).
- **What it does NOT cover:** everything about podcast production and
  publication — multi-host casting and voice IDs, RSS feeds, Spotify saves,
  cover art, scheduling, the publishing-status gate. None of that is used:
  this system publishes short video to Facebook via Postiz, never a podcast
  feed. Do not cite this skill as authorising any podcast or audio
  publishing from this system.

### 4. social-content-performance — REFERENCE-ONLY

- **Path:** `/opt/muse/skills/social-content-performance/SKILL.md`
- **What it covers:** analysing how owned social content performed —
  "Compare each post with the account's own baseline for the same format
  rather than with industry averages", "This data can't predict earnings,
  views or followers", compare like with like (format, age, audience),
  "Review the complete eligible set before calling a post the best".
- **How the system uses it:** as the operating discipline for the learning
  loop — P3 sub-scores (`backend/orchestrator/subscores.py`) carry the label
  "ranking signal, not a prediction" on every result, row and API response,
  and A/B selection (`backend/orchestrator/ab_select.py`) compares variants
  within the same niche + kind with minimum samples and a margin before
  naming a winner. The skill did not write that code (the P3 spec did); it
  is recorded here because its rules and the loop's rules are the same rules,
  so a future change to either should be checked against the other.
  Reference-only: no code path reads this skill, and no prompt line cites
  it — the publish gate stays the judge threshold (60), never a sub-score.
- **What it does NOT cover:** video creation or editing; caption or template
  choice at generation time (it analyses AFTER publication, it does not
  write scripts); competitor analysis (a different skill); any prediction
  of views. It must never be quoted as evidence that a template or score
  predicts performance.

---

## Skills considered and rejected

- **transcribe-recordings** (`/opt/muse/skills/transcribe-recordings/SKILL.md`) — transcribes user-supplied recordings with faster-whisper in 60 s chunks (2 s overlap, disputed-boundary review). The system never transcribes a recording: its narration is its own TTS of a known LLM script, and Whisper supplies only word timings for caption grouping (`backend/captions/transcribe.py`, `group_words` in `ass_templates.py`). Chunk-joining rules do not apply to 9–15 s clips, and there is no recording to verify.
- **image-search** (`/opt/muse/skills/image-search/SKILL.md`) — finds public image URLs. There is no B-roll/stock ingest step in the video pipeline: renders use per-sentence generated colour-base segments (`generated_base`) until a Pexels/Pixabay key exists, and the templates' B-roll rules explicitly say "no stock B-roll" / "never shared gameplay footage". Linking it would imply a footage step that does not exist. Revisit if a stock key is ever added.
- **godot_build_verify** (`~/workspace/custom-skills/godot_build_verify/SKILL.md`) — builds and verifies Godot game video from GLB assets. Different medium (game renders, not social shorts); nothing in the video pipeline uses Godot or GLB assets.
- **smb-product-shots** (`/opt/muse/skills/smb-product-shots/SKILL.md`) — polishes product photos for shop listings. Product photography, not video; no product-shot step exists in this system.
- **translation** (`/opt/muse/skills/translation/SKILL.md`) — translating text/video. English-only scope (P4 scope cut); the system has no translation step.
- **music-discovery** (`/opt/muse/skills/music-discovery/SKILL.md`) — finding music. Music study is explicitly out of scope; BGM is a fixed ducked bed (`bgm_volume` 0.2), never selected per video.
- **wide-research** — general web research skill, not a video skill; the video research was done directly against published breakdowns and Crayo's own style pages (`docs/research/video-visuals.md`) and is labelled observed-vs-reconstructed there.

## Wiring summary (what is real, what is not)

| Skill | Status | Real wiring |
|---|---|---|
| social-publishing | Wired (fact line) + reference | `VIDEO_SCRIPT_DELIVERY` in `backend/prompts/loader.py`, composed by `compose_system_prompt(video_template=...)`; tested in `test_p4_video_skills.py` |
| spoken-audio | Wired (plain-text line, partial) | Same loader constant + test; numbers-as-words half explicitly NOT imported |
| generate_podcast | Wired (plain-text line, partial) + reference | Same loader constant + test; episode shape / pacing / publishing NOT imported |
| social-content-performance | Reference-only | None — discipline behind sub-scores + A/B; no code or prompt cites it |

Files changed by worker C for the skills wiring (additive only, no template
prompt block touched): `backend/prompts/loader.py` (+`VIDEO_SCRIPT_DELIVERY`
constant, appended after the template block), `backend/tests/test_p4_video_skills.py`
(new, 4 tests). No video template, niche, approval-gate, platform, or
orchestrator code was changed.

---

## Motion-design skills (vendored studio system, 2026-12-01)

The user's motion-design engine (`motion-design/`, see
`docs/MOTION-DESIGN.md`) ships **26 playbook skills + `STUDIO.md`**,
plus the `route-3d-motifs` motifs entry — **27 indexed entries**. Unlike the skills above (searched
in the Claude catalog), these are the user's own studio playbooks, vendored
with the system. They are indexed by `backend/video_pipeline/
motion_design.py: list_motion_skills()` and listed read-only at
`GET /templates/motion`.

| Skill | What it is for |
|---|---|
| `motion-reel-design` | Master design skill: modes, kinetic typography, motion grammar — the core animation skill |
| `genart-film` | Generate → remove background → composite → animate as cutouts (the AI-visual supply chain, wired as `prepare_cutout`/`stage_visuals`) |
| `excalidraw-studio` | Storyboards, human rigs, CAD assemblies, whiteboard SVG/PNG sequences, hand-drawn overlays |
| `caption-design` | Caption systems from word timings (the motion engine's karaoke, not the ASS burn-in) |
| `typography-design` | Type systems: faces, colors, timing, safe zones (token file) |
| `animation-principles` | Motion-language spec, easing/timing per genre — read before any keyframes |
| `motion-taste` | Taste rules for what reads as good motion |
| `color-grading` | `.cube` LUTs, graded masters |
| `visual-design` | `VISUAL_SCRIPT.md` design contract — every visual earns its frame |
| `object-design` | SVG prop kits: modular parts, pivot points, material cues |
| `character-design` | Rigged SVG character + expressions/poses/walk cycles |
| `character-3d` | 3D character performance (PNG sequences / video into the edit) |
| `script-studio` | Hooks, `script.json`, staging table, storyboard |
| `stop-scroll` | Opening-frame / hook design for the feed |
| `studio-audio` | Mix + master (−16 LUFS), `CREDITS.txt` |
| `vfx-looks` | Look-graded passes, keyed RGBA assets |
| `video-editing` | `edl.json`, base assembly → final assembly |
| `vox-explainer` | Voiceover-led explainer construction |
| `paint-mv` | Painted-look music-video techniques |
| `product-video` | Product-video construction |
| `cartoon-channel` | Cartoon-channel format system |
| `ai-presenter` | Lip-synced presenter video (alternative track) |
| `synfig-animation` | Synfig vector-animation workflow |
| `raw_footage_topic_video` | Long raw-footage topic videos (yt-dlp sourcing rules) |
| `final_cut_verification` | Frame-verification pass on the final MP4 |
| `nonstop_multipart_build` | Multi-part builds without stopping |

**Pipeline order** (`motion-design/skills/STUDIO.md`): script-studio →
visual-design → excalidraw-studio → typography-design →
animation-principles → motion-reel-design → character/object/vfx →
video-editing → color-grading → caption-design → studio-audio →
ai-presenter → publishing. Word timings are the master clock every later
stage positions against; record the narration early, mix it late.

**Status:** per-template wired to the user's template map
(2026-12-03; map vendored at `motion-design/template-map/
TEMPLATE_MAP.md`, authoritative). Every template carries its own skills
in `TEMPLATE_SKILLS` (`backend/video_pipeline/motion_design.py:
skills_for_template()`), the shared workflow is the map's **18-stage
pipeline** (loaded for every render by
`load_template_skill_playbooks()` in the build path, deduped by skill
key against each template's own list), and `GET /templates/motion`
returns each template's own skills plus `shared_workflow_skills` once
at the top. The one wired skill is `genart-film` — its flow is code
(`prepare_cutout`, `stage_visuals`), proven with a real cutout in
`motion-design-proof/cutout/`. The rest are reference playbooks whose
rules the vendored template code embodies; the render path loads them
into the build context and fails loudly if one is missing. Skills are
deliberately NOT shown on the Templates page cards (user decision
2026-12-03). **4 skills have no template link** — the map's orphans
minus the 4 that became templates,
see `docs/MOTION-DESIGN.md` §9 for the list and why (incl. the Synfig
note: no Synfig binary on this machine). `route-3d` / `route_3d` were
deleted as templates (2026-12-03); their motif vocabulary lives on as
the `route-3d-motifs` skills-index entry. 12 templates (12 − 2 route-3d
− 2 line-art merge + 4 new — `sermon-minimal` / `mono-line` are now merged
into `mindsetvibrations`).
