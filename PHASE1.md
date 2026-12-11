# Phase 1 — Captions + Orchestrator v2

**Status:** implemented and verified end-to-end (2026-11-28). Facebook-only; no new
platforms, no Postiz / MoneyPrinterTurbo integration yet — this phase is the
foundation those repos plug into in Phase 2 (see "Plug-in points" below).

## What was built

### 1. Caption engine — `backend/captions/`
- `models.py` — Pydantic `Word` / `Segment` / `Transcript` / `CaptionStyle`.
- `transcribe.py` — faster-whisper wrapper, model loaded lazily (never at import
  time), settings-driven model/device/compute_type, word-level timestamps.
  A `transcriber` callable can be injected **only for tests**; production always
  calls real faster-whisper and raises a clear error if it is not installed.
- `srt.py` — pure functions: segments → SRT / WebVTT, word grouping
  (max ~42 chars / ~2.5 s per cue), correct `HH:MM:SS,mmm` formatting.
- `burn.py` — FFmpeg burn-in (`ffmpeg -vf subtitles=...:force_style=... -c:a copy`).
  No MoviePy: MoviePy is a heavy Python layer over the same FFmpeg binary,
  slower to render, and its v1→v2 API changed — one direct FFmpeg call is the
  whole job and its stderr is easy to debug. Validates the input path (no
  traversal outside the media dir / repo / temp), checks duration with ffprobe
  first, and surfaces ffmpeg failures with the stderr tail.
- `service.py` — `CaptionJob` lifecycle: create from a local path, a public
  http(s) URL (validated, ~200 MB cap), or an upload; transcribe; burn in.
  Files live under `<media_local_dir>/captions/`.

### 2. Self-judge — `backend/orchestrator/judge.py`
Deterministic rubric scorer, **no LLM required**. `score_draft(text, guardrails, topic)`
returns `{score 0-100, passed (threshold 60), reasons, checks}`.
Checks: non-empty + min length, hook strength (short first line / question /
strong opener), no repeated paragraphs, length bounds, guardrails via
`backend.security.guardrails.validate_post` (forbidden words/phrases/domains),
hashtag spam (>8 = hard fail), placeholder text (`[Generating]`, lorem, …).
Hard fails (guardrails, hashtag spam, placeholders, empty) fail the draft
regardless of score. **The judge gate always applies, in both modes** — a
failing draft is held and never publishes. An LLM judge is a later plug-in:
see the `LLM_JUDGE_HOOK` comment in `judge.py`.

### 3. Orchestrator v2 — `backend/orchestrator/graph_v2.py` (LangGraph, new file)
`backend/agents/workflow.py` was **not touched**. Pipeline:
`research → draft → judge → human_gate → publish → engage → analyze`,
compiled with a `MemorySaver` checkpointer, and every run persisted to the
`orchestrator_runs` table (`thread_id = v2-{agent_id}-{uuid}`).
- **research:** claims the next topic via `backend.topics.service.claim_next_topic`;
  falls back to the agent description and records the fallback (never invents
  a topic silently).
- **draft:** uses `ContentGenerationEngine` when possible. If it fails and no
  `draft_text` override was supplied, the error is recorded and the run stops —
  fabricated content is never published. `draft_text` exists **only** for
  dry-run/testing.
- **judge:** `judge.py`; a failing draft stops the graph before publish (held).
- **human_gate — ADMIN-TOGGLEABLE, default AUTONOMOUS.** See below.
- **publish (Phase 1):** creates a `Post` row with `approved=True`,
  `post_status='scheduled'`. **No platform call is made** — publishing to
  Facebook is Phase 2.
- **engage:** runs the comment pipeline, guarded; skipped entirely while the
  agent has no published posts (nothing to fetch yet). Never fails the run.
- **analyze:** reuses DB counts (posts, avg engagement score/points), records
  insights, does not mutate `content_mix` yet. (Post has no `created_at`, so
  insights use all-time counts and say so.)

### 4. Human-approval gate — toggleable, default autonomous
The user's vision is a self-running influencer with humans only monitoring, so
**nothing in Phase 1 requires human approval by default**. The gate is a setting:
- Global: `config/settings.py` → `require_human_approval: bool = False`
  (env var `REQUIRE_HUMAN_APPROVAL`).
- Per-agent override: `agent.guardrails["require_human_approval"]` (bool, when
  present, wins over the global flag).
- Runtime admin toggle: `GET /orchestrator/settings` / `POST /orchestrator/settings`
  (admin only). The value is persisted to `<media_local_dir>/orchestrator_settings.json`
  and survives restarts; the env var is the default when no runtime value exists.
- Resolution order: explicit `require_approval` argument to `run_cycle_v2` >
  `auto_approve=True` (test/dev escape hatch for one run) > per-agent guardrails >
  global flag.
- Behaviour: approval OFF → the gate is skipped, the step log records
  `human_gate: skipped (autonomous mode)`, and a judge-passing draft proceeds to
  publish. Approval ON → the graph pauses with LangGraph `interrupt()` and only
  resumes on an explicit approve/reject. `POST /orchestrator/runs/{id}/approve`
  or `/reject` on a run that is **not** awaiting approval returns **409**
  (`run is not awaiting approval — autonomous mode`).
- The judge gate is **not** toggleable: a failing draft never publishes in either mode.

### 5. DB models
- `backend/models/caption_job.py` — `CaptionJob` (pending/running/done/failed,
  transcript JSON, SRT/output paths, error).
- `backend/models/orchestrator_run.py` — `OrchestratorRun` (thread_id unique,
  status pending/awaiting_approval/approved/rejected/published/held/failed/done,
  judge_score, state_json).
- Both registered in `backend/models/__init__.py` and `backend/db/migrate.py`
  (SQLite `create_all` + Postgres `CREATE TABLE IF NOT EXISTS`).

### 6. Celery — `backend/workers/caption_tasks.py`
`captions.transcribe` and `captions.burn_in`, registered in `celery_app.py`
(imports + routed to the `content` queue).

## API endpoints

All routes are tenant-scoped (`require_user`); caption jobs and runs belonging
to another user return 404. Orchestrator settings are admin-only.

### Captions (`/captions`)
| Method | Endpoint | Body | Returns |
|---|---|---|---|
| POST | `/captions/transcribe` | `{source_path \| media_url, agent_id?, model?}` | `{job_id, status}` |
| POST | `/captions/upload` | multipart `file` | `{job_id, status}` |
| GET | `/captions` | — | `{items: [...]}` (mine) |
| GET | `/captions/{job_id}` | — | job + `transcript` + `srt` text |
| POST | `/captions/{job_id}/burn-in` | `{style?}` | `{job_id, status, output_path}` (409 if not transcribed yet) |

```bash
# login first (cookie jar), then:
curl -s -b cookies.txt -X POST localhost:8000/captions/transcribe \
  -H 'Content-Type: application/json' \
  -d '{"source_path": "media/captions/input.mp4"}'
curl -s -b cookies.txt localhost:8000/captions/1
curl -s -b cookies.txt -X POST localhost:8000/captions/1/burn-in \
  -H 'Content-Type: application/json' -d '{"style": {"font_size": 28}}'
curl -s -b cookies.txt -F 'file=@clip.mp4' localhost:8000/captions/upload
```

### Orchestrator v2 (`/orchestrator`)
| Method | Endpoint | Body | Returns |
|---|---|---|---|
| POST | `/orchestrator/run-v2` | `{agent_id, draft_text?, auto_approve?, require_approval?}` | `{thread_id, run_id, status, state}` |
| GET | `/orchestrator/runs` | — | `{items: [...]}` (mine) |
| GET | `/orchestrator/runs/{thread_id}` | — | run + state |
| POST | `/orchestrator/runs/{thread_id}/approve` | `{decision: "approved"}` (optional) | `{thread_id, run_id, status}` (409 if not awaiting approval) |
| POST | `/orchestrator/runs/{thread_id}/reject` | `{decision: "rejected"}` (optional) | same |
| GET | `/orchestrator/settings` | — (admin) | `{require_human_approval}` |
| POST | `/orchestrator/settings` | `{require_human_approval}` (admin) | `{require_human_approval}` |

```bash
curl -s -b cookies.txt -X POST localhost:8000/orchestrator/run-v2 \
  -H 'Content-Type: application/json' -d '{"agent_id": 1, "draft_text": "Did you know...?"}'
curl -s -b cookies.txt -X POST localhost:8000/orchestrator/settings \
  -H 'Content-Type: application/json' -d '{"require_human_approval": true}'
```

## Environment variables (new)
| Var | Default | Notes |
|---|---|---|
| `WHISPER_MODEL` | `tiny` | faster-whisper model (`tiny`/`base`/`small`/`medium`/`large-v3`) |
| `WHISPER_DEVICE` | `cpu` | `cpu` or `cuda` |
| `WHISPER_COMPUTE_TYPE` | `int8` | e.g. `int8`, `float16` on GPU |
| `CAPTION_MAX_CHARS` | `42` | max chars per caption cue |
| `REQUIRE_HUMAN_APPROVAL` | `false` | global human-gate default; per-agent guardrails override it |

## File map
```
config/settings.py                  # + require_human_approval, whisper_* settings
backend/requirements.txt            # + faster-whisper>=1.0, av==15.1.0 (see note below)
backend/captions/                   # NEW: models, transcribe, srt, burn, service
backend/models/caption_job.py       # NEW
backend/models/orchestrator_run.py  # NEW
backend/models/__init__.py         # register both models
backend/db/migrate.py               # register both models + Postgres DDL
backend/orchestrator/judge.py       # NEW: deterministic rubric scorer
backend/orchestrator/approval.py    # NEW: gate-setting resolution + persistence
backend/orchestrator/graph_v2.py    # NEW: LangGraph v2 (workflow.py untouched)
backend/workers/caption_tasks.py    # NEW: captions.transcribe / captions.burn_in
backend/workers/celery_app.py       # register caption tasks, route captions.* -> content queue
backend/api/routes/captions.py      # NEW: /captions endpoints
backend/api/routes/orchestrator.py  # + run-v2 / runs / approve / reject / settings
backend/api/router.py               # mount /captions
backend/tests/test_captions.py      # NEW: 19 tests incl. real tiny-model smoke test
backend/tests/test_orchestrator_v2.py # NEW: 18 tests incl. judge + gate behaviour
phase1-proof/                       # live verification artefacts (see below)
```

## Tests
```bash
.venv/bin/python -m unittest backend.tests.test_captions backend.tests.test_orchestrator_v2 -v
.venv/bin/python -m unittest discover -s backend/tests -v
```
Phase 1 tests: 37, all passing. Coverage: SRT formatting incl. edge timestamps,
VTT output, word grouping (chars + duration), stub-transcriber transcription,
job failure recording, FFmpeg burn-in (incl. traversal rejection), one real
tiny-model smoke test (2 s tone WAV → Transcript, empty words allowed — a tone
is not speech), captions API (auth 401, cross-tenant 404, burn-in 409),
judge pass/fail cases, graph dry-run (autonomous → published/scheduled),
approval ON (pause → approve publishes, reject holds), judge failing held in
both modes, resume-when-not-awaiting-approval error, no-provider draft failure,
settings toggle.

**Known dependency quirk:** faster-whisper 1.2.1 calls `av.open(metadata_errors=...)`,
which PyAV 19 removed (TypeError at transcribe time). PyAV 14.x has no wheel in
this environment and needs FFmpeg 7 dev headers to build from source.
`av==15.1.0` is pinned in `requirements.txt` and verified working.

## Live verification (2026-11-28/29)
- Backend restarted after the changes; `/health` returns `{"status":"ok","db_ok":true,"broker_ok":true}`.
  Frontend was never stopped (still 200 on `/login`).
- Migrations ran against the dev SQLite DB; `caption_jobs` and `orchestrator_runs`
  tables exist. `/captions` returns 401 without auth.
- Proof artefacts in `phase1-proof/`:
  - **Tone test** (`input.mp4`, 3 s testsrc + sine tone): transcribed via the
    API/Celery eager path — faster-whisper tiny returned language `en`,
    duration 3.02 s, **zero words** (a tone is not speech, as expected).
    Burn-in on an empty transcript fails cleanly with
    `Cannot burn captions: transcript has no caption cues (no speech detected)`
    — an empty SRT makes libass fail filter initialisation, so `burn.py`
    now fails fast instead of surfacing a cryptic ffmpeg error.
  - **Real-speech test** (`speech-input.mp4`, 4 s testsrc + the user's own
    BoilerTune voiceover `vo_s1.mp3`): transcribed via the API to
    **"Every tune tells a story, but most analyzers never say a word."**
    (12 words, 2 SRT cues) and burned in via the API to `speech-captioned.mp4`.
    A frame grab (`speech-captioned-frame.png`) visibly shows the caption
    "Every tune tells a story, but most" burned into the video.
- **Orchestrator live:** autonomous run (default) with a passing draft →
  `published`, Post row created (`scheduled`, approved). Then the admin toggle
  was flipped ON via `POST /orchestrator/settings` → next run paused
  `awaiting_approval` → `POST /runs/{thread}/approve` → `published`. The flag
  was flipped back to `false` afterwards (`GET /orchestrator/settings`
  confirms `false`). Two scheduled Post rows exist in the dev DB.
- Full suite re-run after all fixes: **125 tests, OK** (37 new Phase 1 tests
  + 88 pre-existing).

## Intentionally NOT done (Phase 2)
- No platform publishing in v2 (Post rows are `scheduled`; no Facebook call).
- No LLM judge (deterministic rubric only; hook marked in `judge.py`).
- No long→short clipping, no template video engine, no new platforms.
- No frontend work for the gate toggle (backend only; the dashboard can toggle
  it later via `POST /orchestrator/settings` and per-agent guardrails).

## Plug-in points for Phase 2 (open-source repos from OPEN-SOURCE-BLUEPRINT.md)
- **MoneyPrinterTurbo** (subtitle styles + script→voice→edit orchestration):
  attach to `backend/captions/` (its subtitle engine) and add a `video_generate`
  node to `graph_v2.py` beside `draft`.
- **Autoclip / AI-Youtube-Shorts-Generator** (long→short pipeline): new Celery
  job type in `backend/workers/caption_tasks.py` (transcribe → LLM moment
  scoring → 9:16 reframe → captioned clips), reusing `transcribe.py` +
  `burn.py`.
- **Postiz adapters** (multi-platform publishing): a publisher interface behind
  `publish_node` in `graph_v2.py` — today it writes a Post row; Phase 2 it
  dispatches to per-platform adapters (Postiz sidecar first, then native).
- **Remotion / Satori templates**: new template nodes feeding `draft`/`publish`
  via the existing `media_engine`.
