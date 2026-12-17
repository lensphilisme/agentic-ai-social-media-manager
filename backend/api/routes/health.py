from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import text

from backend.db.session import engine
from config.settings import settings

router = APIRouter()


@router.get("/health")
def health(response: Response) -> dict:
    """Public readiness probe; never return connection strings or provider secrets."""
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
