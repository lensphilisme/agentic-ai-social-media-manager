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
from backend.api.routes.data_deletion import router as data_deletion_router
from backend.api.routes.gateway import internal_router as gateway_internal_router
from backend.api.routes.private_media import router as private_media_router
from config.settings import settings
from backend.security.rate_limit import (
    FixedWindowRateLimiter, write_bucket_keys)
from backend.db.migrate import run_migrations
import asyncio


@asynccontextmanager
async def _lifespan(_: FastAPI):
    from backend.security.log_redaction import install_log_redaction
    install_log_redaction()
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
    from backend.security.log_redaction import install_log_redaction
    install_log_redaction()
    app = FastAPI(title="Agentic AI Social Media Manager", version="0.1.0", lifespan=_lifespan)

    # Wave 10 fuzz: out-of-range client values (ids beyond int64, dates
    # like 9999-12-31 plus a week, over-long strings on Postgres) used
    # to surface as bare 500s from the DB driver / date arithmetic.
    # They are input errors: answer a clean plain 422 everywhere
    # instead of bounding every id/date parameter by hand.
    @app.exception_handler(OverflowError)
    async def _overflow_handler(_request: Request, _exc: OverflowError):
        return JSONResponse(
            {"detail": "That value is out of range. Check the ids, dates and numbers and try again."},
            status_code=422)

    from sqlalchemy.exc import DataError

    @app.exception_handler(DataError)
    async def _data_error_handler(_request: Request, _exc: DataError):
        return JSONResponse(
            {"detail": "That value could not be stored. Check lengths and formats and try again."},
            status_code=422)

    # Wave 10 fuzz: bodies containing NaN/Infinity literals (Python's
    # json accepts them) fail validation, but the error detail embeds
    # the non-finite float and FastAPI's default 422 response then
    # fails JSON serialization -> bare 500. Sanitize non-finite floats
    # (and exception objects in ctx) out of the error detail.
    import math

    from fastapi.exceptions import RequestValidationError

    # Wave 68: the recursive sanitizer above RecursionError'd into a
    # bare 500 on a 5000-deep body (the error detail embeds the whole
    # input), and even when it survived, the 422 echoed the abusive
    # input verbatim (10MB caption in -> 10MB error out; a submitted
    # password reflected back). Error detail now carries type/loc/msg
    # plus at most a short scalar input — never containers, never
    # long strings, never non-finite floats.
    def _safe_detail(errors):
        safe = []
        for err in errors[:20]:
            if not isinstance(err, dict):
                continue
            item = {}
            for key in ("type", "msg"):
                if isinstance(err.get(key), str):
                    item[key] = err[key][:300]
            loc = err.get("loc")
            if isinstance(loc, (list, tuple)):
                item["loc"] = [part if isinstance(part, int)
                               else str(part)[:100] for part in loc[:10]]
            value = err.get("input")
            if isinstance(value, bool) or value is None:
                item["input"] = value
            elif isinstance(value, (int, float)):
                item["input"] = (value if isinstance(value, int)
                                 or math.isfinite(value) else str(value))
            elif isinstance(value, str) and len(value) <= 200:
                item["input"] = value
            ctx = err.get("ctx")
            if isinstance(ctx, dict) and ctx:
                item["ctx"] = {str(k)[:50]: str(v)[:200]
                               for k, v in list(ctx.items())[:5]}
            safe.append(item)
        return safe

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            {"detail": _safe_detail(exc.errors())}, status_code=422)

    # Wave 68: a body nested past the JSON parser's / validator's
    # recursion limit is an input error, not a server error.
    @app.exception_handler(RecursionError)
    async def _recursion_handler(_request: Request, _exc: RecursionError):
        return JSONResponse(
            {"detail": "That request is nested too deeply."},
            status_code=422)

    # Wave 14: unhandled errors used to fall through to Starlette's
    # plain-text "Internal Server Error" — the one response shape the
    # frontend's error parser cannot read, and without the security
    # headers the middleware adds (it never sees the response).
    # Answer the same {"detail": ...} JSON as every other error,
    # with no exception text (paths/provider bodies/secrets), and
    # log the traceback server-side only.
    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception):
        import logging

        logging.getLogger(__name__).exception(
            "unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            {"detail": "Something went wrong on the server. Try again in a moment."},
            status_code=500,
            headers={
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "same-origin",
                "Cache-Control": "no-store",
            })
    app.include_router(api_router)
    app.include_router(auth_router, prefix="/auth", tags=["auth"])
    app.include_router(health_router, tags=["health"])
    # Outside api_router: no user session; X-Cron-Secret is its auth.
    app.include_router(cron_router, tags=["cron"])
    # Outside api_router: pending-count is public (count only);
    # claim/respond/fail authenticate with X-Cron-Secret.
    app.include_router(gateway_internal_router, tags=["gateway"])
    # Outside api_router: Meta's data-deletion callback has no user
    # session; the signed_request HMAC is its credential, and the status
    # URL is keyed by the unguessable confirmation code.
    app.include_router(data_deletion_router, tags=["facebook"])
    # Outside api_router (Wave 67): a signed media URL is a bearer
    # credential for Meta's fetcher, which has no user session — the
    # router-level require_user rejected it before the handler's
    # signed-URL check could run, breaking IG cross-post fetches.
    # The handler does its own auth: valid signature for that exact
    # key, or a session whose workspace owns the file.
    app.include_router(private_media_router, prefix="/media-files",
                       tags=["private media"])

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
    # Meta data-deletion (Wave 7): its OWN buckets. It previously drew
    # from cron_limiter under the same "cron:<client>" key, so a burst
    # of forged callbacks from one client could exhaust the budget and
    # 429 the legitimate cron tick (and vice versa). Callback: Meta
    # sends at most a trickle; 30/min caps signed_request guessing.
    # Status: confirmation codes are 192-bit capability URLs, but
    # polling/enumeration still gets a tighter bound than generic reads.
    data_deletion_limiter = FixedWindowRateLimiter(max_per_minute=30, redis_url=limit_store, namespace="data-deletion")
    data_deletion_status_limiter = FixedWindowRateLimiter(max_per_minute=60, redis_url=limit_store, namespace="data-deletion-status")

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        _early_headers = {
            'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'same-origin',
            'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
            'Cache-Control': 'no-store',
        }

        def _early(detail: str, status_code: int) -> JSONResponse:
            return JSONResponse({'detail': detail}, status_code=status_code,
                                headers=dict(_early_headers))

        def _too_many(detail: str) -> JSONResponse:
            # Fixed-window limiters reset on the minute boundary:
            # tell well-behaved clients exactly when to retry
            # instead of leaving them to guess/back off blindly.
            import time as _time

            retry_after = max(1, 60 - int(_time.time()) % 60)
            return JSONResponse(
                {"detail": detail}, status_code=429,
                headers={**_early_headers, "Retry-After": str(retry_after)})

        client_host = request.client.host if request.client else "unknown"
        if request.url.path == "/health":
            return await call_next(request)
        from backend.security.gateway import v2_precheck, verified_client, wants_v2
        # Wave 22 HMAC v2: the signature binds sha256(body), so a v2
        # write's body must be read (same 16 MiB / 30 s bound as the
        # later payload guard, which then reuses request._body)
        # before verification. The cheap precheck keeps stale/
        # malformed v2 headers from forcing that read pre-auth;
        # bodyless methods sign the empty hash and skip it.
        _gateway_body: bytes | None = None
        if settings.proxy_shared_secret and wants_v2(request):
            if request.method in {"GET", "HEAD"}:
                _gateway_body = b""
            elif v2_precheck(request):
                _declared = request.headers.get("content-length") or ""
                if _declared.isdigit() and int(_declared) > 16 * 1024 * 1024:
                    return _early("Request body exceeds 16 MiB", 413)
                _chunks, _size = [], 0
                try:
                    async with asyncio.timeout(30):
                        async for _chunk in request.stream():
                            _size += len(_chunk)
                            if _size > 16 * 1024 * 1024:
                                return _early("Request body exceeds 16 MiB", 413)
                            _chunks.append(_chunk)
                except TimeoutError:
                    return _early('Request upload timed out', 408)
                _gateway_body = b"".join(_chunks)
                request._body = _gateway_body
        identity = verified_client(request, _gateway_body)
        # The cron tick authenticates with its own shared secret
        # (X-Cron-Secret); an external free cron cannot sign gateway HMAC.
        is_cron_tick = request.url.path == "/internal/cron/tick"
        is_gateway_internal = request.url.path.startswith("/internal/gateway/")
        # Meta's data-deletion callback/status: authenticated by the
        # signed_request HMAC / confirmation code, not the gateway.
        is_data_deletion = request.url.path in {
            "/facebook/data-deletion-callback",
        } or request.url.path.startswith("/facebook/data-deletion-status/")
        # Instagram fetches cross-post media from a short-lived signed URL;
        # the HMAC signature (verified in the route) is its credential.
        is_signed_media = (
            request.method in {"GET", "HEAD"}
            and request.url.path.startswith("/media-files/")
            and bool(request.query_params.get("sig"))
            and bool(request.query_params.get("expires"))
        )
        # Wave 8: external automation presents a scoped API key directly
        # to the backend (no frontend gateway to sign for it). The key is
        # validated + rate-limited in require_user; a forged agk_ prefix
        # only earns a 401 there.
        # Wave 19: match request_token's parsing (case-insensitive
        # scheme, any whitespace) so a valid key presented as
        # "bearer  agk_..." is not gateway-blocked, and a forged
        # prefix still only earns a 401 in require_user.
        from backend.security.auth import request_token as _request_token

        _presented = _request_token(request) or ""
        is_api_key = _presented.startswith("agk_")
        if settings.proxy_shared_secret and identity is None and not is_cron_tick and not is_gateway_internal and not is_signed_media and not is_data_deletion and not is_api_key:
            return _early('Verified gateway required', 403)
        client_host = identity or client_host
        try:
            if (is_cron_tick or request.url.path == "/internal/gateway/pending-count") and not await asyncio.to_thread(cron_limiter.allow, f"cron:{client_host}"):
                return _too_many("Too many cron tick attempts")
            if request.url.path == "/facebook/data-deletion-callback" and not await asyncio.to_thread(data_deletion_limiter.allow, f"data-deletion:{client_host}"):
                return _too_many("Too many data deletion attempts")
            if request.url.path.startswith("/facebook/data-deletion-status/") and not await asyncio.to_thread(data_deletion_status_limiter.allow, f"data-deletion-status:{client_host}"):
                return _too_many("Too many data deletion status attempts")
            gateway_limiter = gateway_read_limiter if request.method in {"GET", "HEAD"} else gateway_write_limiter
            if not await asyncio.to_thread(gateway_limiter.allow, f"gateway:{client_host}"):
                return _too_many("Too many requests from this gateway client")
            if request.url.path == "/auth/login" and not await asyncio.to_thread(login_limiter.allow, f"login:{client_host}"):
                return _too_many("Too many sign-in attempts")
        except Exception:
            return _early("Rate limit service unavailable", 503)
        from backend.security.auth import request_token, require_user
        actor_id = None
        workspace_owner_id = None
        if request_token(request):
            try:
                user = await asyncio.to_thread(require_user, request)
                actor_id = user.id
                client_host = f'account:{user.id}'
            except HTTPException:
                pass
        if actor_id is not None and request.method not in {"GET", "HEAD"}:
            # Wave 8: the write bucket is per-WORKSPACE (team members
            # share the owner's write budget) with a per-actor
            # sub-limit — see write_bucket_keys. The owner is only
            # trusted after the membership check inside
            # effective_owner_id: a non-member (or malformed header)
            # must never burn the named workspace's bucket, so on
            # any resolution failure we fall back to the actor's own
            # bucket and let the router guard return its 400/403.
            from backend.security.roles import effective_owner_id

            try:
                workspace_owner_id = await asyncio.to_thread(
                    effective_owner_id, request, actor_id)
            except Exception:
                workspace_owner_id = None
        # A global per-client bucket also bounds requests to arbitrary path IDs.
        # GET/HEAD draw from the read budget; writes keep the strict one.
        try:
            if request.method in {"GET", "HEAD"}:
                allowed = await asyncio.to_thread(
                    read_limiter.allow, f"global:{client_host}")
            else:
                allowed = await asyncio.to_thread(
                    limiter.allow_all,
                    write_bucket_keys(
                        actor_id=actor_id,
                        workspace_owner_id=workspace_owner_id,
                        client_key=client_host))
            if not allowed:
                return _too_many("Rate limit exceeded")
            if request.method == 'POST' and (request.url.path == '/account/password' or request.url.path.startswith('/account/totp/')):
                if not await asyncio.to_thread(verification_limiter.allow, f"verify:{client_host}"):
                    return _too_many('Too many verification attempts. Try again shortly.')
        except Exception:
            return _early("Rate limit service unavailable", 503)
        if request.method not in {"GET", "HEAD", "OPTIONS"} \
                and not hasattr(request, "_body"):
            # Bound both declared and chunked payloads before JSON/base64
            # decoding. (A v2 gateway request already read+bound its
            # body above; request._body is set and reused as-is.)
            max_bytes = 16 * 1024 * 1024
            chunks = []
            size = 0
            try:
                async with asyncio.timeout(30):
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > max_bytes:
                            return _early("Request body exceeds 16 MiB", 413)
                        chunks.append(chunk)
            except TimeoutError:
                return _early('Request upload timed out', 408)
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
