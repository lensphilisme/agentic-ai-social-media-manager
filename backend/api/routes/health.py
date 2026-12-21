from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Response
from sqlalchemy import text

from backend.db.session import engine
from config.settings import settings

router = APIRouter()

# Wave 14: /health is unauthenticated and exempt from rate limits
# (platform probes), but every call used to open a DB connection
# and ping Redis (up to 2s) — a cheap request-amplification /
# connection-churn vector, and slow under load exactly when the
# probe matters. Cache the db/broker probe for a few seconds;
# warnings are still computed fresh. Keyed by engine identity +
# broker config so tests/config changes never read a stale entry.
_PROBE_TTL_S = 5.0
_probe_cache: dict = {}
_probe_lock = threading.Lock()


@router.get("/health")
def health(response: Response) -> dict:
    """Public readiness probe; never return connection strings or provider secrets."""
    cache_key = (id(engine), bool(settings.celery_always_eager),
                 settings.redis_url if not settings.celery_always_eager else None)
    now = time.monotonic()
    with _probe_lock:
        cached = _probe_cache.get(cache_key)
    if cached is not None and now - cached[0] < _PROBE_TTL_S:
        db_ok, broker_ok = cached[1], cached[2]
    else:
        db_ok = False
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            pass

        broker_ok = bool(settings.celery_always_eager)
        if not broker_ok:
            try:
                from redis import Redis
                with Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2) as client:
                    broker_ok = bool(client.ping())
            except Exception:
                pass
        with _probe_lock:
            _probe_cache.clear()
            _probe_cache[cache_key] = (now, db_ok, broker_ok)
    ready = db_ok and broker_ok
    if not ready:
        response.status_code = 503
    # Configuration warnings never fail health: e.g. Instagram video
    # cross-posting enabled but no PUBLIC_BASE_URL/RENDER_EXTERNAL_URL
    # to build signed media URLs from.
    warnings: list[str] = []
    try:
        from backend.security.signed_media import public_base_url_warning

        warning = public_base_url_warning()
        if warning:
            warnings.append(warning)
    except Exception:
        pass
    return {"status": "ok" if ready else "unavailable", "db_ok": db_ok,
            "broker_ok": broker_ok, "warnings": warnings}
