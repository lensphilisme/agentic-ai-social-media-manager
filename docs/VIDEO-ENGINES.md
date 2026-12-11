# AI-video engines — the provider registry (proposal 1)

The system is **not locked to fal.ai**. Video generation goes through a
small provider registry in `backend/video_pipeline/ai_video.py`; the
engine is one setting, and a new engine is one class plus one line.

## Choosing the engine

| Setting | Default | Meaning |
|---|---|---|
| `AI_VIDEO_PROVIDER` | `"fal"` | Engine name from the registry (`list_providers()`). |

Set it in the environment (`.env` / `.env.nodocker`), restart the
backend. The Studio background job (`POST /manual/ai-video/jobs`)
also accepts a per-job `"provider"`; omitting it uses this setting.
The synchronous route (`POST /manual/ai-video`, `render_style="ai"`)
always uses this setting.

**Never a silent fallback.** An unknown name raises `ValueError`
naming the known engines (HTTP 400 at the route). A real engine whose
key is missing raises `AIProviderNotConfiguredError` naming the key
and where to get it — before any HTTP call, before any LLM/TTS work,
and before any paid generation. Nothing in this codebase falls back
to another engine or to a local render on failure.

## Engines shipped

| Name | Engine | Config | Cost |
|---|---|---|---|
| `fal` | fal.ai Wan 2.5 (`fal-ai/wan-25-preview`, text-to-video + image-to-video chaining) | `FAL_API_KEY` (required), `FAL_MODEL`, `FAL_IMAGE_MODEL`, `FAL_RESOLUTION` (`480p`/`720p`/`1080p`), `FAL_MAX_CLIPS` (24), `FAL_POLL_TIMEOUT_S`, `FAL_POLL_INTERVAL_S` | fal's published per-second rates ($0.05/s 480p, $0.10/s 720p, $0.15/s 1080p at build time — verify on fal.ai/pricing; the code only estimates, fal bills the key owner's account) |
| `fake` | **Test-only.** Renders a short solid-colour 1080×1920 clip per beat with local FFmpeg — no network, no key, $0.00. | None. | $0.00 |

`fake` exists so the whole flow (enqueue → Celery task → judge gate
→ chaining → narration → caption burn-in → draft Post) can be proven
end to end without a key. Its clip records carry `provider="fake"`
and `video_url=None` — it must never be presented as a real
generation. Do not point production at it.

## The engine contract — what a provider must implement

A provider is any object with these three methods and four
attributes. `generate_chained_video` (the beat → clip → concat step)
is the only caller, plus the registry.

**Methods**

1. `generate_clip(*, prompt: str, out_path: str | Path, duration_s: float = 5.0, image_data_uri: str | None = None) -> dict`
   - Generate one clip and write it to `out_path`.
   - `image_data_uri=None` → text-to-video (first clip of a chain).
     A `data:image/...` URI → image-to-video from that frame (later
     clips — the chaining step passes the previous clip's last frame).
   - Returns a clip record: `{"path": str, "video_url": str | None,
     "request_id": str, "kind": "text-to-video" | "image-to-video",
     "seconds": float, "estimated_cost_usd": float}`.
   - `duration_s` is 5 or 10 (Wan's tiers; the fake engine matches
     them). Any other value raises `ValueError`.
   - Every failure raises a clear error (`AIProviderError` or a
     subclass) naming what failed — never an empty file, never a
     fake video passed off as real.
2. The provider's constructor validates its own config (key present,
   resolution known) and raises `AIProviderNotConfiguredError` when
   its key is missing — the route constructs the provider before the
   LLM/TTS work, so a missing key fails in milliseconds.
3. (No third method is required of the engine itself — prompt
   composition (`compose_generation_prompt`, 1500-char cap) and clip
   planning (`plan_clips`, ~5 s beats, 24-clip cap) live outside the
   provider so every engine shares them.)

**Attributes** (read by `generate_chained_video` for the result record)

- `name: str` — the registry name, e.g. `"fal"`.
- `t2v_endpoint: str` — the text-to-video model/endpoint id.
- `i2v_endpoint: str` — the image-to-video model/endpoint id.
- `resolution: str` — e.g. `"480p"`.

## Adding a new engine — concrete steps

Say the next engine is Replicate (or Veo, or a local model):

1. Add its config keys to `config/settings.py` (env only, e.g.
   `REPLICATE_API_KEY: str | None = None`), following the `fal_*`
   block.
2. In `backend/video_pipeline/ai_video.py`, add a class
   (e.g. `ReplicateProvider`) implementing the contract above:
   constructor validates the key and raises
   `AIProviderNotConfiguredError` naming it when missing;
   `generate_clip` submits, polls, downloads to `out_path`, and
   returns the clip record with a real per-second cost estimate.
   Reuse `_UrllibTransport` for JSON-over-HTTP or inject your own
   transport for tests.
3. Register it in `_PROVIDER_FACTORIES`:
   ` _PROVIDER_FACTORIES["replicate"] = ReplicateProvider`
   (or call `register_provider("replicate", ReplicateProvider)` from
   an import-time hook — the dict is the single source of truth).
4. Add tests in `backend/tests/test_p1_background_jobs.py` (or a new
   module): no-key raises before any HTTP call, a mocked transport
   happy path, a failure naming the provider's error, and a chained
   run through `generate_chained_video` with the new engine.
5. Set `AI_VIDEO_PROVIDER=replicate` (or pass `"provider":
   "replicate"` on one background job) and verify one short
   generation end to end before using it for long videos.
6. Document it: add a row to the table above with its config keys
   and published rates.

No other file names an engine: `backend/manual/video_service.py`
calls `get_provider()`, the background task passes the job's stored
provider name through, and the Studio only sends an optional
`provider` string. The judge gate, chaining, narration, burn-in,
and draft-Post stamping are engine-independent and need no change
for a new engine.

## Background jobs (proposal 1)

`POST /manual/ai-video/jobs` enqueues an `AiVideoJob` row
(`pending|running|done|failed`, mirroring `CaptionJob`) and a Celery
task `ai_video.run` (`backend/workers/ai_video_tasks.py`, queue
`content`, 30-min soft time limit — a 12-clip video takes 15–30 min
on a hosted queue). The task runs the **same** `generate_ai_video`
as the synchronous route (judge gate first, then provider → chain →
narrate → burn-in → draft Post). `GET /manual/ai-video/jobs/{id}`
returns `status`, `progress` (10 started / 50 rendering / 100 done),
`video_path`, `post_id`, `estimated_cost_usd`, and `error` on
failure. In no-Docker dev (`CELERY_ALWAYS_EAGER=true`) the task runs
inline on enqueue, so the 202 already carries the finished job; in
real Celery mode the Studio polls the status endpoint. The
synchronous `POST /manual/ai-video` stays as the fallback for short
clips.
