# Proposed updates — audit 2026-11-30

**Status: ALL FOUR BUILT 2026-11-30 (user: "Build all", 2026-11-30 04:42 EST).**
Proof: `proposals-proof/` (`p1-background-jobs.md`, `p2-caption-default.md`,
`p3-screenshot.md`, `p4-wordless.md`). Full suite: see the coordinator's
final report (log `/tmp/proposals-full-suite.log`). Nothing committed or
pushed. Proposal 3 is a **documented limitation**, not a fix — see §3.

Proposals only; nothing here is built. Sources: `docs/P5.md`,
`docs/UX-ONE-WALKTHROUGH.md` (+ studio/editors/dashboards),
`docs/UX-WIZARDS.md`, `docs/P4.md` §5, plus a code skim.
Live app not checked — frontend was down at audit time and servers
were not started (backend answered `/health`).

| # | Proposal | What it is | Why it matters | Size |
|---|---|---|---|---|
| 1 | Background-job AI-video render | Studio `/manual/ai-video` with `render_style="ai"` enqueues a job and the UI polls status, instead of holding one synchronous request for the whole generation. Reuse the existing Celery app (`backend/workers/celery_app.py`, already has caption tasks) and the existing job-status pattern. | A 12-clip video takes 15–30 min wall-clock on fal's queue (P5 honest note); the synchronous Studio request will hit browser HTTP timeouts long before it finishes, so long videos are effectively unusable today. | Medium |
| 2 | Align the global caption default to `hormozi_observed` | Change the pacing-table / `CaptionStyle` global default from `hormozi_classic` (all-caps, yellow-everywhere) to the watched `hormozi_observed` (white bold lowercase, yellow only for money/quotes). P5 already moved the Motivation template; this moves the default every other template inherits. | The watched films are the ground truth and the current global default contradicts them, so every template that doesn't override the default burns captions the wrong way. **Needs explicit user confirmation first** — it changes the look of all default-caption output, not just one template. | Small |
| 3 | Verify public-URL screenshot capture end-to-end, live | Run one real capture of a public post URL through the screenshot-repost path and record the result. If it works, close the item; if it fails, record the exact error, then decide fix vs documented limitation. | Screenshot reposts are a first-class viral pattern in the user's design, but the capture path has never been proven live. New evidence from this audit: the VM *does* reach the public internet (`curl` to example.com and facebook.com both returned 200), so the old "VM browser cannot reach the public internet" premise looks wrong at the network layer — the unproven part is the actual capture path (DNS-pinned `safe_get` + headless Chromium with JS disabled), which may already work. | Small |
| 4 | Wire the comedy wordless variant (`captions_mode="none"`) | The comedy template's grammar documents a wordless variant, but today `captions_mode='none'` exists only as prose in `caption_notes` — no grammar field carries it and nothing in the template → render flow sets it. Add it as a real per-template (or per-render) option so the wordless variant actually renders wordless. | P4 §5 open item, still unwired: the watched visual grammar says "almost no burned-in text is the default" for this template, yet the render always burns captions. One template, but it is the template whose whole point is visual-first comedy. | Small |

## Sequencing note

#1 should wait until the first live fal.ai clip proves the render path
(one 5 s clip at 480p ≈ $0.25 — needs the user's fal key + credits;
P5 §"What needs a key"). Building the job queue before the synchronous
path has ever produced a real clip would be queueing an unproven
pipeline. #2 is blocked on the user's say-so, not on code.

**Update 2026-11-30:** the user approved all four anyway ("Build all"),
so #1 was built before any live clip — but with a `FakeProvider`
(test-only, local FFmpeg, $0.00), so the queue is proven end to end
without a real engine call. The first real clip still needs the user's
engine choice + key + credits (see "What was built" §1).

## What was built

### 1. Background-job AI-video render — DONE (engine-agnostic)
- **Provider registry** (`backend/video_pipeline/ai_video.py`):
  `get_provider(name)` / `register_provider(name, factory)` /
  `list_providers()`; engine chosen by `AI_VIDEO_PROVIDER` (default
  `"fal"`). `FalProvider` unchanged; new test-only `FakeProvider`
  (local FFmpeg solid-colour clip, no network, $0.00). Unknown name or
  missing key raises clearly — never a silent fallback.
  **Adding an engine is one provider class + env config** — the
  contract (3 methods) and 6 concrete steps, with Replicate as the
  worked example, are in `docs/VIDEO-ENGINES.md`. This is the user's
  standing rule: the engine is not chosen yet, so nothing is fal-locked.
- **Background job**: new `AiVideoJob` model (`ai_video_jobs`,
  pending|running|done|failed, progress 10/50/100, mirroring
  `CaptionJob`), Celery task `ai_video.run` (`backend/workers/
  ai_video_tasks.py`), routes `POST /manual/ai-video/jobs` (202) +
  `GET /manual/ai-video/jobs/{job_id}`. The job runs the same
  `generate_ai_video` as sync (judge gate first, then provider →
  chaining → narration → burn-in → draft-Post stamp). Sync stays as
  the fallback for short clips. Studio has a "Generate in background"
  checkbox (checked by default) + polling job box (ManualStudio.tsx).
- **Route caveat from proposal 4 fixed here:** `AiVideoRequest.
  captions_mode` now defaults to `None`, so Studio calls resolve the
  mode from the template — comedy renders wordless via sync and
  background paths.
- **Honest notes:** no real AI video was generated (no key, no engine
  chosen); the job is proven with the fake provider only. No LLM key
  exists in this environment either, so the live browser check could
  only prove enqueue → status → failure, not a finished video in the
  browser. Progress is coarse (10/50/100). Proof:
  `proposals-proof/p1-background-jobs.md`.

### 2. Align the global caption default to `hormozi_observed` — DONE
- `CaptionStyle` default, `GLOBAL_DEFAULTS`, pacing SEED rows, and
  the `NichePacing` column default now say `hormozi_observed`
  (worker #2, test `test_global_caption_default_is_hormozi_observed`).
- **Follow-up (coordinator, same round):** the remaining default
  entry points are aligned too — `long_to_shorts`,
  `render_mpt_style_video`, and `mpt_video_params` now default to
  `hormozi_observed`; the niche bank's seed-mirror rows (motivation /
  finance / general) follow in both `bank.json` and `bank.csv`; the
  dev DB's seeded pacing rows for those three niches were updated
  (backup `agentic_dev.db.pre-p2-followup-20261130`). The researched
  rows (listicle / tech / fitness) deliberately keep
  `hormozi_classic` in the bank, the seeds, and the DB.
- The manual AI-video path had no real style default — its
  `"hormozi_classic"` was a sentinel meaning "no choice, use the
  template's caption". The sentinel is now `None` (in
  `AiVideoRequest`, `AiVideoJobRequest`, `generate_ai_video`, and the
  background task), so no default anywhere still resolves to classic
  unless explicitly chosen. Pinned by
  `backend/tests/test_proposal2_defaults.py` (5 tests, including a
  mocked moneyprinter render proving None resolves to the template's
  caption and an explicit classic still wins).
- Real local render proof (worker #2): lowercase white bold, only
  `$40,000` yellow. Proof: `proposals-proof/p2-caption-default.md`.

### 3. Verify public-URL screenshot capture end-to-end, live — DOCUMENTED LIMITATION
- **Not closed: no capture succeeded.** Instagram, Facebook, X, and
  the `example.com` control all fail identically with
  `net::ERR_TUNNEL_CONNECTION_FAILED` before any page loads. curl
  from this VM returns 200 for all of them — egress goes through the
  VM's authenticated proxy, which curl can use but Chromium cannot
  (explicit proxy+auth on Playwright launch, on the context, and on
  the raw binary all fail the same way). No small safe in-repo fix
  exists. Closing this needs a host where Chromium egress works, or
  a VM proxy-policy change — not a code change.
- **Premise corrections:** there is no `safe_get` and no DNS pinning
  in this path (validation only checks scheme + literal private IPs),
  and JavaScript is NOT disabled — Playwright launches default
  headless Chromium (JS on). X's old "policy-blocked" did not
  reproduce at the network layer (curl 200); it fails exactly like
  everything else in Chromium.
- **Flagged, not fixed (out of scope):** `derive_source()`
  mis-derives Instagram `/p/<id>/` URLs as handle `p` ("via @p on
  Instagram"); matters once capture works.
- No code changed; 51 screenshot tests OK. Proof:
  `proposals-proof/p3-screenshot.md` (every URL, verbatim error,
  proxy diagnostics).

### 4. Wire the comedy wordless variant (`captions_mode="none"`) — DONE
- `PipelineSettings.captions_mode` (new per-template field, default
  `"captions"`); comedy-style set to `"none"`; invalid values fail
  validation. `generate_ai_video` resolves `None` to the template's
  mode (explicit values win); the moneyprinter path — comedy's only
  local path — passes the mode through (`render_mpt_style_video`
  accepts `captions_mode`, records it in the edit report).
- Real local render proof: 9.0 s comedy clip, frames at 25/50/75%
  show no burned text, no `.ass` sidecar. Tests:
  `backend/tests/test_proposal4_wordless.py` (7 tests).
- Note: the route fix that lets Studio use the template default
  landed in §1 above. Proof: `proposals-proof/p4-wordless.md`.

## Already done by concurrent work — not proposals

- **Engagement tabbing (Queue / Create / Bulk)** — `EngagementTabs.tsx`
  already exists and the page uses it; the UX-ONE-WALKTHROUGH "next
  candidate" is closed.
- **Collapse the Learning-loop pacing dump** — fixed in the same round
  (2026-11-30): pacing renders as 34 collapsed groups, mobile tab
  4,777px → 2,765px. See `docs/UX-ONE-WALKTHROUGH.md` §"Fix the
  leftovers".
- **Paginate Sessions & activity + prune demo probe data** — fixed in
  the same round (2026-11-30): 20 sessions per page, current session
  pinned; 122 old sessions and all probe records pruned. See
  `docs/UX-ONE-WALKTHROUGH.md` §"Fix the leftovers". (The "revoke all
  other sessions" action in the original proposal was not built —
  per-session revoke already exists.)
- **PostWorkspace dead anchor** — the empty state now links to
  `/studio?tab=ai`, not the dead `/studio#generate`.

## Considered and left out

- `ActivityClient` building `/studio?post=<id>#saved` — the `#saved`
  fragment is dead weight but the link works; cosmetic, not worth a job.
- Stale "split-screen loop" line in `P4-PROMPTS.md` §2 — that doc is the
  record of a previous job and was deliberately left as-is; the
  correction lives in `P4-WATCHED.md`.
- Science Documentary's mostly-empty navy thumbnail — that is the real
  frame from its test render, not a layout bug.
- Creole/Spanish viral-pattern research and music research — explicitly
  cut by the user (2026-11-29), not unfinished work.
- Stock footage / a real 3D renderer — needs paid keys (Pexels/Pixabay,
  Veo/MuAPI); out of scope until the user asks for it.

## Could not check

- The live app (frontend was down, `localhost:3000` unreachable; servers
  deliberately not started). Nothing above depends on a live check
  except #3, which *is* the live check — now done: capture fails in
  Chromium on this VM (proxy), documented in §3 above.
- Real-phone safe-area behaviour for the `scroll-padding-bottom` fix
  (headless safe-area is 0) — needs a phone, not a proposal.
- Whether the first live fal.ai clip works — needs the user's engine
  choice + key + credits; nothing was generated or charged.
- A finished background-job video in the browser — needs an LLM key
  (or a stubbed engine in a staging backend); proven with the fake
  provider in tests + API only.
