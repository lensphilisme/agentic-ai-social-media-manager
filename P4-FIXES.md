# P4 fixes — form overlap + template naming (user correction, 2026-11-29 19:34 EST)

Two fixes, both done. Nothing committed or pushed. Prompt blocks are NOT
rebuilt as AI-video prompts here — that is the next job.

## Fix 1 — "Create influencer" button overlapped the custom-niche textarea

**Cause:** the button lived in a bottom-sticky bar at the end of the form
(`sticky bottom-20 z-10 … bg-[#101924] … md:bottom-3`). While scrolling,
that opaque bar stuck to the viewport bottom and floated over whatever form
content was beneath it.

**Change** (`frontend/web/src/components/InfluencerForm.tsx` only): the sticky
wrapper is gone. The button now sits in normal document flow at the end of
the form, below the last section, in a plain
`<div className="flex flex-wrap gap-3 pt-1">`, with a comment explaining it
must never be sticky/fixed again. Textarea, button, and all form logic
unchanged.

**Verified:** fresh headless Playwright run signed in as demo@local at
1280×900 and 390×844, screenshotted at the custom-niche scroll position and
at the bottom of the form. No overlap at either width; the button sits
cleanly below the Preferred templates section.

## Fix 2 — template names and copy (user: "just give template a name and dont over word stuff")

All 7 video templates got short, professional, neutral display names. No
creator names anywhere user-facing, no disclaimers about what a render is
not, one short line per template. Internal keys are unchanged
(`zack-d-style` etc.), so the API, thumbnails, caption mappings, prompt
blocks, and pipeline settings are untouched.

| Key (stable) | Before | After |
|---|---|---|
| `zack-d-style` | Zack D. Style — 3D What-If | **What-If** |
| `crayo-style` | Crayo Style — Faceless Short | **Faceless Short** |
| `documentary-style` | Documentary Style — Kurzgesagt Science | **Science Documentary** |
| `motivation-style` | Motivation Style — Hormozi Talking Head | **Motivation** |
| `finance-authority-style` | Finance Authority Style — Charts & Numbers | **Finance Authority** |
| `story-style` | Story Style — True-Crime Storyteller | **Storyteller** |
| `comedy-style` | Comedy Style — Wordless Visual / Reaction | **Visual Comedy** |

New one-line descriptions (from the live registry):
- What-If — "Big what-if question, close-ups and cutaways, a cut every 2–4 seconds, payoff before the end."
- Faceless Short — "Faceless short: one caption style throughout, text over a looping visual, hard cuts only."
- Science Documentary — "Flat-vector science documentary: one focal object per frame, scale shifts instead of cuts, almost no on-screen text."
- Motivation — "Talking-head punch: a cut on every idea, a finished payoff every few seconds, captions from frame one."
- Finance Authority — "Calm finance explainer: the number is the hook, a chart or map per claim, held long enough to read."
- Storyteller — "Evidence first: the document or footage fills the frame, long holds, calm narration."
- Visual Comedy — "The sight is the payload: frame one is impossible or in motion, one cut per trick."

> Update (2026-12-01): the Visual Comedy template was removed — comedy
> will use the film template when it is added. The table and
> descriptions above are the as-of-rename record.

**Files changed (4):**
1. `backend/video_pipeline/video_templates.py` — names, descriptions,
   `system` (now just `video-visuals.md §1`–`§7`), creator/disclaimer wording
   in `visual_grammar` prose fields. Prompt blocks, pipeline settings, keys,
   thumbnails, caption mappings untouched.
2. `frontend/web/src/app/(panel)/templates/page.tsx` — video cards now show
   only thumbnail + name (+ "· default") + one description line; the
   caption/pacing pill, the `{key} · {system}` line, and the 5-row grammar
   detail list are gone. Intro trimmed to two short sentences.
3. `frontend/web/src/app/(panel)/studio/ManualStudio.tsx` — picker intro now
   "Each template is a visual system — framing, captions, cut rhythm,
   colour. Pick by looking."; fallback no longer names a default style.
4. `backend/tests/test_p4_video_templates.py` — new `UserFacingCopyTests`
   (5 tests): no banned creator name and no disclaimer in any registry prose
   string, in the `list_video_templates()` API payload, or line-by-line in
   both frontend files; names ≤30 chars, descriptions one line ≤160 chars;
   keys, prompt blocks, pipeline settings, caption mappings and thumbnails
   unchanged.

**Copy cut includes:** "…it is NOT 3D animation", "No shared gameplay, no
default-voice sameness", "The calmest template in the bank", "The measured
style, not the imitation preset", "No hype, no stock handshakes", "The
no-captions variant is a first-class output of this template", all `system`
attributions naming creators/channels, and the Templates/Studio intro lines
naming the old styles. Full quoted list is in the Fix 2 worker report.

**Deliberately left alone:** prompt blocks still name creators and still
carry the "no 3D engine" honesty note — that is the next job (AI-video
prompts), not this one. Same for the module docstring and
`docs/research/video-visuals.md` (internal research, source attribution
belongs there). The P0 caption key `hormozi_classic` remains as an internal
identifier only — it is a caption mapping, never display copy.

## Verification (coordinator's own)

- Live registry check: all 7 new names + one-line descriptions, keys stable (7 then; 6 now).
- Fresh Playwright probes (demo@local) on the Templates page and the Studio
  picker: all 7 new names present (7 then; 6 now), all banned strings absent
  (Zack, Crayo, Kurzgesagt, Hormozi, MrBallen, JCS, "NOT 3D", "not 3D",
  "no 3D engine", "no stock footage", "no faces", "reproduces the editing
  grammar"), 7 thumbnails rendered on each page. All three screenshots
  viewed by the coordinator.
- `npx tsc --noEmit` in `frontend/web`: clean.
- Backend /health ok; frontend /login 200; Kokoro ok. (All three services
  were found down mid-job and restarted; Kokoro died once more under load
  during the parallel test runs and was restarted — its own venv,
  `services/kokoro-tts/venv`, not the repo `.venv`.)
- Targeted P4 tests: `backend.tests.test_p4_video_templates` +
  `backend.tests.test_p4_niches` → **41 tests OK (skipped=4)** on a clean
  rerun. The render test alone (`RenderTests.
  test_each_template_renders_with_its_pipeline`, all 7 templates (7 then; 6 now), real
  Kokoro) → **OK in 795.7s** on a free machine.
- Full suite: see below.

## Test note — the contended run

One targeted run finished `FAILED (errors=2, skipped=3)` in 442s. That run
executed the render tests while a second full suite was running in parallel
against the same single-worker Kokoro and the same dev DB. On a free
machine the same modules pass clean (41 OK) and the render test passes
(1 OK). The 2 errors were contention flakes, not regressions from the
rename — but the flake is recorded here, not hidden.

## Full suite

- Command: `.venv/bin/python -m unittest discover -s backend/tests`
- Result: **533 tests OK (skipped=1) in 1281.6s** — run by the coordinator on a
  free machine after the fixes. Baseline before these fixes: 518 OK. The
  count is higher than 518 + 5 new copy tests because Kokoro was up this
  time, so render tests that previously skipped actually ran (skipped=1
  vs 4 before) and their subTests count.
- `npx tsc --noEmit`: clean (run by both workers and re-run by the
  coordinator).

## Proof

- `p4-fixes-proof/form-fixed.png` (+ `form-fixed-desktop-niche-view.png`,
  `form-fixed-desktop-bottom.png`, `form-fixed-narrow-niche-view.png`,
  `form-fixed-narrow-bottom.png`) — fixed form, no overlap.
- `p4-fixes-proof/templates-renamed.png` — Templates page, 7 new names.
- `p4-fixes-proof/studio-picker-renamed.png` — Studio picker, 7 new names.
- `p4-fixes-proof/verify_fixes.py` + `verify-fixes.log` — the probe script
  and its output.
