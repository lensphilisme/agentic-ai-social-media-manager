from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy import delete

from backend.db.session import SessionLocal
from backend.models.auth_session import AuthSession
from backend.models.user import User
from backend.security.auth import COOKIE_NAME, check_origin, hash_password, request_token, require_user, token_digest, verify_password
from config.settings import settings
from backend.security.mfa import check_code
from backend.models.operations import SecurityEvent

router = APIRouter()
_DUMMY_HASH = hash_password("constant-time-dummy-password")


class LoginRequest(StrictBaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=1024)
    code: str = Field(default='', max_length=64)


def _public_user(user: User) -> dict:
    return {"id": user.id, "email": user.email, "is_admin": user.plan == "admin", "timezone": user.timezone, "daily_text_limit": user.daily_text_limit, "daily_image_limit": user.daily_image_limit}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict:
    check_origin(request)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == payload.email.strip().lower()).one_or_none()
        if user:
            # Wave 19: per-account failure throttle. The IP login
            # limiter alone lets a distributed attacker guess against
            # one account (incl. 6-digit TOTP) without bound. Count
            # recent recorded failures; at the cap, refuse before
            # verifying. Trade-off: an attacker who knows the email
            # can pause the owner's sign-in for the window — bounded
            # (15 min) and preferable to unbounded guessing.
            from sqlalchemy import func as _func

            recent_failures = (db.query(_func.count(SecurityEvent.id))
                               .filter(SecurityEvent.user_id == user.id,
                                       SecurityEvent.event_type.in_(
                                           ("login_failed", "mfa_failed")),
                                       SecurityEvent.created_at >=
                                       datetime.now(timezone.utc)
                                       - timedelta(minutes=15))
                               .scalar() or 0)
            if recent_failures >= 30:
                raise HTTPException(
                    429, "Too many failed sign-in attempts for this "
                         "account. Wait 15 minutes and try again.",
                    headers={"Retry-After": "900"})
        valid = verify_password(payload.password, user.password if user else _DUMMY_HASH)
        if not user or not valid:
            if user:
                # Actor is unknown (unauthenticated attempt against this
                # account) — never attribute it to the account owner.
                db.add(SecurityEvent(user_id=user.id, event_type='login_failed', detail='actor=unauthenticated'))
                db.commit()
            raise HTTPException(401, "Invalid email or password")
        verified_password = user.password
        db.query(User).filter(User.id == user.id).update({User.password: User.password}, synchronize_session=False)
        db.refresh(user)
        if user.password != verified_password:
            raise HTTPException(401, 'Account credentials changed. Sign in again.')
        if user.totp_secret and not check_code(db, user, payload.code):
            db.add(SecurityEvent(user_id=user.id, event_type='mfa_failed', detail='actor=unauthenticated'))
            db.commit()
            raise HTTPException(401, 'Authenticator or recovery code required')
        now = datetime.now(timezone.utc)
        # Prune only this user's expired rows (was: every user's, on
        # every login — a full-table delete any sign-in could trigger).
        db.execute(delete(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.expires_at <= now))
        # Cap live sessions per account (wave 19): unbounded logins
        # accumulated unbounded valid credentials. Keep the newest 19
        # existing + the one being created; oldest are signed out.
        live_hashes = [row[0] for row in db.query(AuthSession.token_hash)
                       .filter(AuthSession.user_id == user.id,
                               AuthSession.expires_at > now)
                       .order_by(AuthSession.created_at.desc(),
                                 AuthSession.token_hash.desc()).all()]
        if len(live_hashes) >= 20:
            db.execute(delete(AuthSession).where(
                AuthSession.token_hash.in_(live_hashes[19:])))
        token = secrets.token_urlsafe(32)
        hours = max(1, min(settings.auth_session_hours, 168))
        db.add(AuthSession(token_hash=token_digest(token), user_id=user.id, label=request.headers.get('user-agent', '')[:255], expires_at=now + timedelta(hours=hours)))
        db.add(SecurityEvent(user_id=user.id, event_type='login_succeeded', detail=f'actor={user.id}'))
        db.commit()
        secure = settings.auth_cookie_secure if settings.auth_cookie_secure is not None else settings.environment.lower() not in {"local", "development", "test"}
        response.set_cookie(
            key=COOKIE_NAME,
            value=token,
            max_age=hours * 3600,
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
        )
        response.headers["Cache-Control"] = "no-store"
        return {"user": _public_user(user)}


@router.get("/me")
def me(request: Request, response: Response, user: User = Depends(require_user)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return _public_user(user)


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(require_user)) -> dict:
    if getattr(request.state, "auth_via", None) == "api_key":
        # An API key is not a session: "logging out" revoked nothing
        # while reporting success. Revoke the key in account settings.
        raise HTTPException(400, "API keys cannot sign out; revoke the key in account settings")
    with SessionLocal() as db:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(request_token(request) or "")))
        db.add(SecurityEvent(user_id=user.id, event_type='session_signed_out', detail=f'actor={user.id}'))
        db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}
