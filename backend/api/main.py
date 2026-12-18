from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.router import api_router
from backend.api.routes.auth import router as auth_router
from backend.api.routes.health import router as health_router
from backend.api.routes.cron import router as cron_router
from backend.api.routes.gateway import internal_router as gateway_internal_router
from config.settings import settings
from backend.security.rate_limit import FixedWindowRateLimiter
from backend.db.migrate import run_migrations
import asyncio


@asynccontextmanager
async def _lifespan(_: FastAPI):
    from backend.security.production import validate_production
    validate_production()
    if settings.auto_migrate:
        run_migrations()
    # P4 niche bank: startup-time consistency check — bank vs P3 seeds
    # (+ pacing table when a DB session is available). Drift is logged
    # as a warning only; nothing is overwritten at startup.
    try:
        from backend.db.session import SessionLocal
        from backend.niches.bank import log_bank_consistency

        with SessionLocal() as _db:
            log_bank_consistency(_db)
    except Exception:
        import logging

        logging.getLogger(__name__).warning(
            "niche bank startup check skipped (no DB session)", exc_info=True
        )
    task = None
    if settings.dev_background_ticks:
        from backend.dev.background import run_orchestrator_loop

        task = asyncio.create_task(run_orchestrator_loop())
    yield
    if task:
        task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Agentic AI Social Media Manager", version="0.1.0", lifespan=_lifespan)
    app.include_router(api_router)
    app.include_router(auth_router, prefix="/auth", tags=["auth"])
    app.include_router(health_router, tags=["health"])
    # Outside api_router: no user session; X-Cron-Secret is its auth.
    app.include_router(cron_router, tags=["cron"])
    # Outside api_router: pending-count is public (count only);
    # claim/respond/fail authenticate with X-Cron-Secret.
    app.include_router(gateway_internal_router, tags=["gateway"])

    origins = [o.strip() for o in (settings.cors_allow_origins or "").split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    shared_limits = settings.environment.lower() not in {"local", "development", "test"} and not settings.celery_always_eager
    limit_store = settings.redis_url if shared_limits else None
    # Each limiter gets its own namespace, which is part of the Redis
    # key: read/write/gateway/login/verify/cron counters for the same
    # client must never alias (in-memory instances were already
    # separate, but Redis keys collided on "global:<client>").
    limiter = FixedWindowRateLimiter(max_per_minute=settings.rate_limit_per_minute, redis_url=limit_store, namespace="write")
    # Reads get a much larger budget: one server-rendered page fans out
    # dozens of GETs (templates page ~49 thumbnails), so the 120/min
    # write budget made normal browsing 429 — and look like a logout.
    read_limiter = FixedWindowRateLimiter(max_per_minute=max(600, settings.rate_limit_per_minute), redis_url=limit_store, namespace="read")
    login_limiter = FixedWindowRateLimiter(max_per_minute=10, redis_url=limit_store, namespace="login")
    # Per-gateway-client bound, also split read/write: a burst of GETs
    # through the proxy must not exhaust the budget a POST needs.
    gateway_read_limiter = FixedWindowRateLimiter(max_per_minute=max(600, settings.rate_limit_per_minute), redis_url=limit_store, namespace="gateway-read")
    gateway_write_limiter = FixedWindowRateLimiter(max_per_minute=max(600, settings.rate_limit_per_minute), redis_url=limit_store, namespace="gateway-write")
    verification_limiter = FixedWindowRateLimiter(max_per_minute=8, redis_url=limit_store, namespace="verify")
    # Cron tick: 1 call/5min legit; cap secret-guessing without blocking it.
    cron_limiter = FixedWindowRateLimiter(max_per_minute=30, redis_url=limit_store, namespace="cron")

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        client_host = request.client.host if request.client else "unknown"
        if request.url.path == "/health":
            return await call_next(request)
        from backend.security.gateway import verified_client
        identity = verified_client(request)
        # The cron tick authenticates with its own shared secret
        # (X-Cron-Secret); an external free cron cannot sign gateway HMAC.
        is_cron_tick = request.url.path == "/internal/cron/tick"
        is_gateway_internal = request.url.path.startswith("/internal/gateway/")
        # Instagram fetches cross-post media from a short-lived signed URL;
        # the HMAC signature (verified in the route) is its credential.
        is_signed_media = (
            request.method in {"GET", "HEAD"}
            and request.url.path.startswith("/media-files/")
            and bool(request.query_params.get("sig"))
            and bool(request.query_params.get("expires"))
        )
        if settings.proxy_shared_secret and identity is None and not is_cron_tick and not is_gateway_internal and not is_signed_media:
            return JSONResponse({'detail': 'Verified gateway required'}, status_code=403)
        client_host = identity or client_host
        try:
            if (is_cron_tick or request.url.path == "/internal/gateway/pending-count") and not await asyncio.to_thread(cron_limiter.allow, f"cron:{client_host}"):
                return JSONResponse({"detail": "Too many cron tick attempts"}, status_code=429)
            gateway_limiter = gateway_read_limiter if request.method in {"GET", "HEAD"} else gateway_write_limiter
            if not await asyncio.to_thread(gateway_limiter.allow, f"gateway:{client_host}"):
                return JSONResponse({"detail": "Too many requests from this gateway client"}, status_code=429)
            if request.url.path == "/auth/login" and not await asyncio.to_thread(login_limiter.allow, f"login:{client_host}"):
                return JSONResponse({"detail": "Too many sign-in attempts"}, status_code=429)
        except Exception:
            return JSONResponse({"detail": "Rate limit service unavailable"}, status_code=503)
        from backend.security.auth import request_token, require_user
        if request_token(request):
            try:
                user = await asyncio.to_thread(require_user, request)
                client_host = f'account:{user.id}'
            except HTTPException:
                pass
        # A global per-client bucket also bounds requests to arbitrary path IDs.
        # GET/HEAD draw from the read budget; writes keep the strict one.
        active_limiter = read_limiter if request.method in {"GET", "HEAD"} else limiter
        try:
            if not await asyncio.to_thread(active_limiter.allow, f"global:{client_host}"):
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
            if request.method == 'POST' and (request.url.path == '/account/password' or request.url.path.startswith('/account/totp/')):
                if not await asyncio.to_thread(verification_limiter.allow, f"verify:{client_host}"):
                    return JSONResponse({'detail': 'Too many verification attempts. Try again shortly.'}, status_code=429)
        except Exception:
            return JSONResponse({"detail": "Rate limit service unavailable"}, status_code=503)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            # Bound both declared and chunked payloads before JSON/base64 decoding.
            max_bytes = 16 * 1024 * 1024
            chunks = []
            size = 0
            try:
                async with asyncio.timeout(30):
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > max_bytes:
                            return JSONResponse({"detail": "Request body exceeds 16 MiB"}, status_code=413)
                        chunks.append(chunk)
            except TimeoutError:
                return JSONResponse({'detail': 'Request upload timed out'}, status_code=408)
            request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        response.headers['Cache-Control'] = 'no-store'
        return response

    Path(settings.media_local_dir).mkdir(parents=True, exist_ok=True)
    return app


app = create_app()
