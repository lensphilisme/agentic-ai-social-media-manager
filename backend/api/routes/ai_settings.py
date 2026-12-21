"""Per-user AI provider settings (Account -> AI provider).

Mounted under /account/ai-settings inside the authenticated api_router.
Ownership comes from the verified session (tenant-scoped db); there is no
user_id in any payload, so one user can never read or change another's
settings. Keys are write-only: responses carry a masked hint at most.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from backend.errors import safe_error_message
from sqlalchemy.orm import Session

from backend import user_ai
from backend.api.schemas.ai_settings import (
    AiSettingsOut,
    AiSettingsTest,
    AiSettingsTestOut,
    AiSettingsUpdate,
)
from backend.db.session import get_db
from backend.models.operations import SecurityEvent

router = APIRouter()


def _owner_id(db: Session) -> int:
    return int(db.info["tenant_id"])


def _event(db: Session, user_id: int, kind: str) -> None:
    # Owner-only surface (/account/ai-settings); actor == owner,
    # named anyway for audit completeness (wave 8 sweep).
    db.add(SecurityEvent(user_id=user_id, event_type=kind,
                         detail=f"actor={user_id}"))
    db.commit()


def _typed_key(value) -> str | None:
    """Normalize an optional typed key; errors never echo the value."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return user_ai.validate_api_key(value)
    except ValueError as exc:
        raise HTTPException(422, safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from None


@router.get("/resilience")
def ai_resilience(request: Request, db: Session = Depends(get_db)):
    """Provider-resilience UI data for the signed-in user (Wave 36).

    Own data for everyone: the fallback chain generation will use
    (names/sources/timeouts, never keys), own daily quota state with
    reset times, and the aggregate gateway queue health + limits.
    Process-wide provider attempt metrics and cache hit rates describe
    other accounts' activity volume, so -- like gateway health
    detail -- they are admin-session only.
    """
    from backend import ai_cache, provider_resilience
    from backend.gateway import service as gateway
    from backend.models.user import User
    from backend.security.quotas import quota_snapshot

    user_id = _owner_id(db)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Account not found.")
    is_admin = (
        getattr(user, "plan", None) == "admin"
        and getattr(request.state, "auth_via", None) != "api_key"
    )
    result = {
        "chain": user_ai.describe_chain(db, user_id),
        "quota": quota_snapshot(db, user),
        "gateway": {
            "health": gateway.hook_health(db, include_detail=is_admin),
            "limits": gateway.batch_limits(),
        },
        "detail_available": is_admin,
    }
    if is_admin:
        result["providers"] = provider_resilience.metrics_snapshot()
        result["ai_cache"] = ai_cache.metrics_snapshot(db)
    return result


@router.get("", response_model=AiSettingsOut)
def get_ai_settings(db: Session = Depends(get_db)):
    return user_ai.public_setting(user_ai.get_setting(db, _owner_id(db)))


@router.put("", response_model=AiSettingsOut)
def save_ai_settings(payload: AiSettingsUpdate, db: Session = Depends(get_db)):
    user_id = _owner_id(db)
    api_key = _typed_key(payload.api_key)
    try:
        row = user_ai.save_setting(db, user_id, provider=payload.provider, api_key=api_key)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from None
    except RuntimeError:
        db.rollback()
        raise HTTPException(
            503,
            "Secure key storage is not configured on this server yet, "
            "so the key was not saved. Ask the admin to set TOKEN_ENCRYPTION_KEY.",
        ) from None
    _event(db, user_id, "ai_settings_updated")
    return user_ai.public_setting(row)


@router.delete("/key", response_model=AiSettingsOut)
def clear_ai_key(db: Session = Depends(get_db)):
    user_id = _owner_id(db)
    row = user_ai.clear_saved_key(db, user_id)
    _event(db, user_id, "ai_key_cleared")
    return user_ai.public_setting(row)


@router.delete("", response_model=AiSettingsOut)
def reset_ai_settings(db: Session = Depends(get_db)):
    """Back to the server default and forget any saved key."""
    user_id = _owner_id(db)
    row = user_ai.save_setting(db, user_id, provider="env", api_key=None)
    row = user_ai.clear_saved_key(db, user_id)
    _event(db, user_id, "ai_settings_reset")
    return user_ai.public_setting(row)


@router.post("/test", response_model=AiSettingsTestOut)
def test_ai_connection(payload: AiSettingsTest, db: Session = Depends(get_db)):
    """Real lightweight check; provider failures are a 200 with ok=false."""
    user_id = _owner_id(db)
    api_key = _typed_key(payload.api_key)
    if api_key is not None and payload.provider not in user_ai.KEY_PROVIDERS:
        raise HTTPException(
            422, "Pick Gemini, Groq, OpenAI, or Anthropic to test a pasted key."
        )
    try:
        provider, key = user_ai.resolve_test_target(
            db, user_id, provider=payload.provider, api_key=api_key
        )
    except RuntimeError as exc:
        return {"ok": False, "provider": payload.provider or "env", "detail": safe_error_message(exc, "That provider could not be reached. Check the key and try again.")}
    return user_ai.test_provider_connection(provider, key)
