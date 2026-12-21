from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Root settings shared by backend services (API + workers).

    Keep secrets in environment variables (or a secrets manager in production).
    """

    # Local dev ergonomics:
    # - Prefer an explicit ENV_FILE if set
    # - Otherwise, use .env when present (Docker/prod-like)
    # - Otherwise, fall back to .env.nodocker for the no-docker workflow
    _env_file = os.getenv("ENV_FILE")
    if _env_file:
        _env_files: tuple[str, ...] = (_env_file,)
    else:
        if Path(".env").exists():
            _env_files = (".env",)
        elif Path(".env.nodocker").exists():
            _env_files = (".env.nodocker",)
        else:
            _env_files = (".env",)

    model_config = SettingsConfigDict(env_file=_env_files, extra="ignore")

    # Core
    environment: str = "local"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    # Backend's public origin, used to build signed media URLs Instagram
    # can fetch. On Render set PUBLIC_BASE_URL=https://agentic-ai-backend-nffo.onrender.com
    # (see docs/DEPLOYMENT.md). When unset, RENDER_EXTERNAL_URL (injected by
    # Render automatically) is used as a fallback.
    public_base_url: str | None = None
    render_external_url: str | None = None  # RENDER_EXTERNAL_URL, set by Render

    def resolved_public_base_url(self) -> str | None:
        """PUBLIC_BASE_URL -> RENDER_EXTERNAL_URL fallback chain.

        Returns a validated http(s) origin without a trailing slash, or
        None when neither is usable. Read dynamically so tests/operators
        patching either attribute see the effect immediately.
        """
        from urllib.parse import urlsplit

        for value in (self.public_base_url, self.render_external_url):
            candidate = (value or "").strip().rstrip("/")
            if candidate and urlsplit(candidate).scheme in {"http", "https"} and urlsplit(candidate).netloc:
                return candidate
        return None

    # Storage
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/agentic"
    redis_url: str = "redis://localhost:6379/0"
    # No-Docker dev mode options
    celery_always_eager: bool = False  # if true, Celery runs tasks in-process (no Redis required)
    dev_background_ticks: bool = False  # if true, API runs a background orchestrator loop (no Celery beat/worker needed)
    dev_orchestrator_interval_seconds: int = 120

    # Security
    token_encryption_key: str | None = None  # Required Fernet key for page tokens.
    allow_legacy_plaintext_tokens: bool = False  # Temporary, explicit migration compatibility only.
    auth_session_hours: int = 12
    auth_cookie_secure: bool | None = None  # Auto-enabled outside local/development/test.
    rate_limit_per_minute: int = 120
    # Mirror of the FRONTEND's TRUSTED_CLIENT_IP_HEADER (same env name).
    # The backend never reads this header itself -- the Next.js proxy
    # turns it into the HMAC-signed gateway identity -- but production
    # validation checks the configured name here so a typo or a
    # sensitive/client-controlled header fails startup loudly instead
    # of silently collapsing every client into one rate-limit bucket.
    # Set it (on BOTH frontend and backend) only when the HTTPS edge
    # overwrites that header on every request and direct access to
    # Next.js is blocked; otherwise leave unset. See docs/DEPLOYMENT.md.
    trusted_client_ip_header: str | None = None
    cors_allow_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    auto_migrate: bool = True
    proxy_shared_secret: str | None = None
    # Wave 22 HMAC v2 compat window: the frontend signer emits
    # body-bound v2 signatures; the backend also accepts legacy v1
    # (no body binding) while this is False, so frontend/backend can
    # deploy in any order. Set GATEWAY_HMAC_REQUIRE_V2=true once the
    # v2 frontend is live everywhere to reject v1 outright.
    gateway_hmac_require_v2: bool = False
    # Wave 22: hard bound on one outbound DNS resolution
    # (backend/security/http.py public_destination). getaddrinfo has
    # no native timeout; a hung resolver must not pin a download
    # worker. Clamped to 0.1..30 s at use.
    dns_timeout_s: float = 5.0
    # Shared secret for POST /internal/cron/tick (free external cron drives
    # autonomous agents when no Celery worker/beat runs). Unset = endpoint
    # disabled (503). Use a long random value (>= 32 chars).
    cron_secret: str | None = None
    generation_concurrency: int = 2
    # Free-cron tick bounds (backend/api/routes/cron.py). Publish-due
    # always runs first and is never gated by the generation phase, so
    # a due post does not wait behind a slow (up to
    # muse_gateway_timeout_s) generation. The budget bounds when new
    # optional work may START; one in-flight generation can overrun it.
    # The slot cap bounds how many scheduled-post generations one tick
    # starts across all agents/pages; the rest defer to the next tick.
    cron_tick_budget_s: int = 240
    cron_tick_max_generation_slots: int = 2
    # Publish-due runs first, in its own thread, with this deadline:
    # the tick waits at most this long for it before moving on
    # (publishing continues in the background; post claims are CAS
    # so a later tick cannot double-send).
    cron_publish_deadline_s: int = 120

    # AI Providers
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    groq_api_key: str | None = None  # Groq free tier; per-user keys live in Account -> AI provider
    ai_provider: str = "openai"  # openai|anthropic|gemini|groq|muse (live gateway to the user's personal agent)
    # Live Muse gateway (AI_PROVIDER=muse): model calls queue in the DB
    # and the user's personal agent answers them. Latency is
    # seconds-to-minutes per call; on timeout the provider falls
    # through to Gemini/OpenAI/Anthropic when a key is configured.
    muse_gateway_timeout_s: int = 240
    muse_gateway_max_pending: int = 20
    # Fairness inside the global cap: one account (text generation
    # rows carry user_id too) may hold at most this many active
    # pending/processing requests, so one user cannot fill the queue.
    muse_gateway_max_pending_per_user: int = 8
    muse_gateway_max_prompt_chars: int = 60000
    # Serialized params_json cap at enqueue (prompt has its own cap).
    muse_gateway_max_params_bytes: int = 16384
    # Per OpenAI model selection guidance, start with gpt-5.4 for complex reasoning/coding/agentic workflows.
    # If your account doesn't have access, the OpenAIProvider will automatically fall back to smaller models.
    openai_text_model: str = "gpt-5.4"
    openai_image_model: str = "gpt-image-1"
    anthropic_text_model: str = "claude-3-5-sonnet-latest"
    gemini_text_model: str = "gemini-3-flash-preview"
    groq_text_model: str = "llama-3.3-70b-versatile"
    # Vision tasks also use generateContent; default to the same text model unless overridden.
    gemini_vision_model: str = "gemini-3-flash-preview"
    # Video understanding tasks also use generateContent; default to the same text model unless overridden.
    gemini_video_model: str = "gemini-3-flash-preview"

    # Gemini native image generation ("Nano Banana")
    gemini_image_model: str = "gemini-3.1-flash-image-preview"

    # Imagen (high-fidelity text-to-image) models via Gemini API
    gemini_imagen_model: str = "imagen-4.0-generate-001"
    gemini_imagen_ultra_model: str = "imagen-4.0-ultra-generate-001"
    gemini_imagen_fast_model: str = "imagen-4.0-fast-generate-001"

    # Veo video generation (Gemini API long-running operations)
    gemini_veo_model: str = "veo-3.1-generate-preview"
    gemini_veo_fast_model: str = "veo-3.1-fast-generate-preview"

    # Optional comma-separated fallbacks (tried in order) if the selected model is unavailable.
    # Example: "gpt-5.4,gpt-5.1,gpt-5-mini,gpt-4.1-mini"
    openai_text_model_fallbacks: str = "gpt-5.4,gpt-5.1,gpt-5-mini,gpt-4.1-mini"
    # Example: "gpt-image-1,gpt-image-1-mini,dall-e-3"
    openai_image_model_fallbacks: str = "gpt-image-1,gpt-image-1-mini,dall-e-3"

    # Media storage. auto (default): s3 when S3 creds are fully configured,
    # else db (Postgres bytea) in production on Postgres, else local disk.
    # Explicit: MEDIA_STORAGE=db|local|s3. "db" is the free-tier durable
    # default on Render+Neon: the web service disk is ephemeral, Neon is not.
    media_storage: str = "auto"  # auto|db|local|s3
    media_local_dir: str = "media"
    # DB blob caps (MEDIA_STORAGE=db). Neon free is ~0.5 GB total including
    # app data, so defaults leave headroom: 32 MiB/file, 350 MiB all media,
    # 175 MiB per owner. Writes past a cap fail with a clear error; nothing
    # is silently dropped or evicted.
    media_db_max_file_bytes: int = 32 * 1024 * 1024
    media_db_max_total_bytes: int = 350 * 1024 * 1024
    media_db_max_owner_bytes: int = 175 * 1024 * 1024

    # S3-compatible settings (optional; required if media_storage=s3)
    s3_endpoint_url: str | None = None
    s3_region: str | None = None
    s3_bucket: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    # Optional: a public base URL for objects (e.g. CloudFront). If not set, we use the S3 URL when possible.
    s3_public_base_url: str | None = None

    # Stable Diffusion (optional; Automatic1111 API)
    stable_diffusion_api_url: str | None = None  # e.g. http://localhost:7860

    # StabilityAI Platform REST v2beta (optional)
    stability_api_key: str | None = None
    stability_default_service: str = "core"  # core|ultra|sd3
    stability_output_format: str = "png"  # png|jpeg|webp
    stability_sd3_model: str = "sd3.5-large"
    stability_sd3_mode: str = "text-to-image"  # text-to-image|image-to-image
    stability_client_id: str | None = None
    stability_client_user_id: str | None = None
    stability_client_version: str | None = None

    # Module 9: Multi-agent orchestrator
    orchestrator_enabled: bool = True

    # Phase 1: human approval gate (admin-toggleable, DEFAULT AUTONOMOUS).
    # False = the influencer runs itself; a human only monitors. True = every
    # judge-passing draft pauses at the human gate until approved/rejected.
    # Per-agent override: agent.guardrails["require_human_approval"].
    # Env var: REQUIRE_HUMAN_APPROVAL. The admin API can override the global
    # value at runtime (persisted to media/orchestrator_settings.json).
    require_human_approval: bool = False

    # Phase 1: caption engine (faster-whisper). Safe CPU defaults; the tiny
    # model keeps local transcription usable without a GPU.
    whisper_model: str = "tiny"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    caption_max_chars: int = 42

    # Phase 2 (multi-influencer model): AI image generation is OPTIONAL and
    # OFF by default. It is used only when needed, only for post types other
    # than quote-with-text (quotes are ALWAYS template PNGs — see
    # backend/media_engine/ai_image.py), and only when an image-provider key
    # is configured (OpenAI / Gemini / Stability). No key -> clear error,
    # never a fake image.
    ai_image_enabled: bool = False

    # Facebook MCP integration (Module 1)
    # Defaults assume the repo is checked out alongside this project root.
    facebook_mcp_server_path: str = "facebook-mcp-server/server.py"
    facebook_mcp_python: str = "python"
    facebook_graph_api_version: str = "v23.0"

    # Facebook Login OAuth (Meta app). Env: META_APP_ID / META_APP_SECRET /
    # META_OAUTH_REDIRECT_URI. Both id and secret must be set or the OAuth
    # endpoints report "not configured" (503) and only the manual
    # token-paste connection flow is available. The secret is server-only:
    # never expose it to the frontend (no NEXT_PUBLIC_ prefix). The redirect
    # URI must match a "Valid OAuth Redirect URI" in the Meta app dashboard
    # character for character. See docs/DEPLOYMENT.md.
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    meta_oauth_redirect_uri: str = (
        "https://agentic-ai-social-media-manager.vercel.app/pages/connect/callback"
    )

    # Phase 2 wiring (open-source blueprint). EVERYTHING new here is DISABLED
    # by default: the core must work before any new platform is enabled, and
    # no publisher runs without its credentials configured.
    # Postiz sidecar (AGPL — called over HTTP only, never imported/copied).
    postiz_enabled: bool = False
    postiz_base_url: str | None = None  # e.g. http://127.0.0.1:4007
    postiz_api_key: str | None = None
    # X / Twitter (Tweepy). Posting historically needs a paid X API tier.
    x_api_key: str | None = None
    x_api_secret: str | None = None
    x_access_token: str | None = None
    x_access_token_secret: str | None = None
    # YouTube Data API v3 (official google-api-python-client). Path to an
    # OAuth client-secrets JSON; tokens are stored beside it by the wrapper.
    youtube_credentials_file: str | None = None
    # TikTok research only (unofficial TikTokApi — trends/scraping, NEVER posting).
    tiktok_ms_token: str | None = None
    # P5: automated AI-video generation (fal.ai first). Env only — no key
    # anywhere in code. No key -> a clear 400, never a fake video, and
    # nothing is charged (fal bills the key owner's account per output
    # second; this code only calls the API on an explicit generation).
    fal_api_key: str | None = None  # FAL_API_KEY (create one in the fal.ai dashboard)
    fal_model: str = "fal-ai/wan-25-preview/text-to-video"  # Wan 2.5 T2V
    fal_image_model: str = "fal-ai/wan-25-preview/image-to-video"  # Wan 2.5 I2V (chaining)
    fal_resolution: str = "480p"  # 480p ($0.05/s) | 720p ($0.10/s) | 1080p ($0.15/s)
    fal_max_clips: int = 24  # safety cap on chained clips per generation (~2 min)
    fal_poll_timeout_s: int = 900  # max wait per clip (fal takes 1-3 min)
    fal_poll_interval_s: float = 10.0
    # P1 (proposal 1): which AI-video engine to use — the provider
    # registry in backend/video_pipeline/ai_video.py ("fal" first,
    # "fake" is test-only). Nothing here is fal-locked: a new engine
    # registers under its own name and is selected with this one
    # setting. Unknown name / missing key = a clear error, never a
    # silent fallback.
    ai_video_provider: str = "fal"  # AI_VIDEO_PROVIDER

    # Kokoro TTS microservice (separate service, services/kokoro-tts/).
    kokoro_base_url: str | None = None  # e.g. http://127.0.0.1:8880
    # Unified free TTS chain (backend/video_pipeline/tts.py):
    # auto = Kokoro when KOKORO_BASE_URL is set, else free in-process
    # edge-tts (no key, no extra service — the prod default path since
    # Kokoro is unset there); kokoro/edge pin one provider; none
    # disables narration with a clear error.
    tts_provider: str = "auto"  # TTS_PROVIDER: auto|kokoro|edge|none
    tts_timeout_s: float = 120.0  # per-attempt TTS timeout (seconds)
    # Remotion video templates (optional Node render service, custom licence).
    remotion_enabled: bool = False
    remotion_service_url: str | None = None
    # Avatar / talking-head (LivePortrait / SadTalker / OpenVoice / Coqui).
    # GPU-gated: OFF on this CPU-only box. Do not enable without a GPU.
    avatar_enabled: bool = False
    # Long->short video pipeline (local CPU: transcribe + reframe + captions).
    # LLM moment scoring needs an LLM key (settings.openai_api_key); without
    # one it falls back to a transparent transcript heuristic and says so.
    video_pipeline_enabled: bool = True


settings = Settings()
