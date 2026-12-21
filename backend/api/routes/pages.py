from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.api.schemas.page import (
    BulkConnectResponse,
    FacebookConnectFromUserTokenRequest,
    FacebookDiscoverRequest,
    FacebookDiscoverResponse,
    FacebookDiscoveredPage,
    FacebookOAuthCompleteRequest,
    FacebookOAuthCompleteResponse,
    FacebookOAuthConnectRequest,
    FacebookOAuthDiscoveredPage,
    FacebookOAuthStartRequest,
    FacebookOAuthStartResponse,
    FacebookOAuthStatusResponse,
    PageBulkSettingsRequest, PageBulkSettingsResponse,
    PageBulkSettingsResult, PageConnectRequest, PageLanguageRequest,
    PageResponse,
)
from backend.db.session import get_db
from backend.errors import safe_error_message
from backend.validation import unwrap_query_default
from backend.integrations.facebook import oauth as facebook_oauth
from backend.integrations.facebook.graph import list_managed_pages
from backend.models.page import Page
from backend.models.operations import SecurityEvent
from backend.security.crypto import encrypt_token as _encrypt_token

router = APIRouter()


def encrypt_token(value: str) -> str:
    try:
        return _encrypt_token(value)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Page token encryption is not configured correctly") from exc


def _require_tenant(db: Session, user_id: int) -> None:
    if db.info.get("tenant_id") != user_id:
        raise HTTPException(403, "Page owner must match the signed-in account")


def _lock_connections(db: Session, user_id: int) -> None:
    from backend.models.user import User
    _require_tenant(db, user_id)
    db.query(User).filter(User.id == user_id).update({User.id: User.id}, synchronize_session=False)


# Sentinel distinguishing "caller knows nothing about Instagram" (manual
# token flow: leave any stored Instagram link untouched) from "discovery
# says there is no linked Instagram account" (Facebook Login flow: clear
# the stored link on reconnect).
_UNSET: Any = object()


def _actor_id(request, fallback: int) -> int:
    """Acting user for audit detail (admin != owner in a team
    workspace); direct internal callers pass no request and the
    actor is then the workspace owner."""
    if request is None:
        return fallback
    from backend.security.auth import require_user

    return require_user(request).id


def _store_connection(
    db: Session,
    user_id: int,
    page_id: str,
    token: str,
    name: str | None,
    instagram_id: str | None | Any = _UNSET,
    instagram_username: str | None | Any = _UNSET,
    facebook_user_id: str | None | Any = _UNSET,
    actor_id: int | None = None,
) -> Page:
    page = db.query(Page).filter_by(user_id=user_id, platform="facebook", page_id=page_id).one_or_none()
    encrypted = encrypt_token(token)
    if page is None:
        page = Page(user_id=user_id, platform="facebook", page_id=page_id, access_token=encrypted, page_name=name)
        db.add(page)
    else:
        page.access_token = encrypted
        page.credential_issue_at = None
        if name is not None:
            page.page_name = name
    if instagram_id is not _UNSET:
        page.instagram_id = instagram_id
    if instagram_username is not _UNSET:
        page.instagram_username = instagram_username
    # Only the Facebook Login flow passes this (app-scoped id from our own
    # Meta app). Manual token flows leave any stored id untouched: a pasted
    # token may belong to another app, whose ids must not be matched
    # against our data-deletion requests.
    if facebook_user_id is not _UNSET:
        page.facebook_user_id = facebook_user_id
    db.flush()  # assign page.id for the audit detail
    # Name the actor: an admin reconnecting the owner's Page must
    # not be indistinguishable from the owner doing it (wave 8
    # audit sweep; page_disconnected already did this).
    db.add(SecurityEvent(
        user_id=user_id, event_type='page_credentials_updated',
        detail=f"page={page.id} "
               f"actor={actor_id if actor_id is not None else user_id}"))
    db.flush()
    return page


def connection_status(page: Page) -> str:
    """connected | needs_reconnect | disconnected (wave 34).

    Disconnect deletes the token and stamps credential_issue_at, so the
    empty token wins: that Page was disconnected on purpose, Facebook did
    not reject anything."""
    if not (getattr(page, "access_token", "") or "").strip():
        return "disconnected"
    if getattr(page, "credential_issue_at", None):
        return "needs_reconnect"
    return "connected"


def instagram_status(page: Page) -> str:
    """linked | linked_paused | not_recorded | disconnected.

    not_recorded is deliberately not "none": manual-token connects never
    asked Facebook about Instagram, so an empty link proves nothing."""
    status = connection_status(page)
    linked = bool(getattr(page, "instagram_id", None)
                  or getattr(page, "instagram_username", None))
    if status == "disconnected":
        return "disconnected"
    if linked and status == "needs_reconnect":
        return "linked_paused"
    if linked:
        return "linked"
    return "not_recorded"


def _page_data(page: Page) -> PageResponse:
    return PageResponse(
        id=page.id,
        user_id=page.user_id,
        platform=page.platform,
        page_id=page.page_id,
        page_name=page.page_name,
        instagram_id=getattr(page, "instagram_id", None),
        instagram_username=getattr(page, "instagram_username", None),
        credential_issue_at=getattr(page, "credential_issue_at", None),
        caption_language=getattr(page, "caption_language", None),
        token_stored=bool((getattr(page, "access_token", "") or "").strip()),
        connection_status=connection_status(page),
        instagram_status=instagram_status(page),
    )


@router.post("/connect", response_model=PageResponse)
def connect_page(payload: PageConnectRequest, request: Request = None,
                 db: Session = Depends(get_db)) -> PageResponse:
    if payload.platform != "facebook":
        raise HTTPException(422, "Connect a Facebook Page")
    _lock_connections(db, payload.user_id)
    page = _store_connection(
        db, payload.user_id, payload.page_id, payload.access_token,
        payload.page_name, actor_id=_actor_id(request, payload.user_id))
    result = _page_data(page)
    db.commit()
    return result


@router.get("", response_model=list[PageResponse])
def list_pages(user_id: int, db: Session = Depends(get_db),
               limit: int = Query(500, ge=1, le=1000),
               offset: int = Query(0, ge=0, le=100000)) -> list[PageResponse]:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    pages = (db.query(Page).filter(Page.user_id == user_id)
             .order_by(Page.id.asc()).offset(offset).limit(limit).all())
    return [_page_data(p) for p in pages]


@router.post("/facebook/discover", response_model=FacebookDiscoverResponse)
def discover_facebook_pages(payload: FacebookDiscoverRequest) -> FacebookDiscoverResponse:
    """
    Discover managed Facebook Pages via Graph API using a user access token.

    This does NOT store the token; it only returns page ids/names for selection in the UI.
    """
    try:
        pages = list_managed_pages(user_access_token=payload.user_access_token)
    except RuntimeError as exc:
        raise HTTPException(400, safe_error_message(
            exc, "Facebook Pages could not be loaded. Check the connection and try again.")) from None

    return FacebookDiscoverResponse(
        pages=[FacebookDiscoveredPage(page_id=p.page_id, page_name=p.name) for p in pages],
    )


@router.post("/facebook/discover-groups", status_code=410)
def discover_facebook_groups():
    raise HTTPException(410, "Meta retired the Groups API. Connect a Facebook Page instead.")


@router.post("/facebook/connect-from-user-token", response_model=BulkConnectResponse)
def connect_facebook_pages_from_user_token(
    payload: FacebookConnectFromUserTokenRequest, request: Request = None,
    db: Session = Depends(get_db)
) -> BulkConnectResponse:
    """
    Connect one or more Facebook Pages from a single user access token.

    Backend fetches Page access tokens via Graph API and stores them (encrypted).
    """
    try:
        discovered = list_managed_pages(user_access_token=payload.user_access_token)
    except RuntimeError as exc:
        raise HTTPException(400, safe_error_message(
            exc, "Facebook Pages could not be loaded. Check the connection and try again.")) from None

    _lock_connections(db, payload.user_id)
    selected = {page_id.strip() for page_id in payload.page_ids} if payload.page_ids is not None else None
    pages = [
        _page_data(_store_connection(
            db, payload.user_id, page.page_id, page.page_access_token,
            page.name, actor_id=_actor_id(request, payload.user_id)))
        for page in discovered
        if page.page_access_token and (selected is None or page.page_id in selected)
    ]
    connected_ids = {page.page_id for page in pages}
    # A selected Page Facebook did not return (or returned tokenless) is
    # reported, never silently dropped (wave 34).
    skipped = sorted(selected - connected_ids) if selected is not None else sorted(
        page.page_id for page in discovered if not page.page_access_token)
    db.commit()
    return BulkConnectResponse(pages=pages, skipped_page_ids=skipped)


@router.post("/facebook/connect-groups-from-user-token", status_code=410)
def connect_facebook_groups_from_user_token():
    raise HTTPException(410, "Meta retired the Groups API. Connect a Facebook Page instead.")


# ---------------------------------------------------------------------------
# Facebook Login OAuth. All four endpoints are authenticated like the rest
# of the API (Depends(get_db) requires a session and scopes the tenant);
# there is no unauthenticated callback route — the frontend callback page
# posts the code/state back to /facebook/oauth/complete. Page tokens never
# reach the browser: complete parks them server-side behind an opaque
# handle and connect trades the handle for the selected Pages.
# ---------------------------------------------------------------------------


def _require_oauth_configured() -> None:
    if not facebook_oauth.is_configured():
        raise HTTPException(503, "Facebook Login is not configured")


@router.get("/facebook/oauth/status", response_model=FacebookOAuthStatusResponse)
def facebook_oauth_status(db: Session = Depends(get_db)) -> FacebookOAuthStatusResponse:
    return FacebookOAuthStatusResponse(configured=facebook_oauth.is_configured())


@router.post("/facebook/oauth/start", response_model=FacebookOAuthStartResponse)
def facebook_oauth_start(
    payload: FacebookOAuthStartRequest, db: Session = Depends(get_db)
) -> FacebookOAuthStartResponse:
    _require_oauth_configured()
    _require_tenant(db, payload.user_id)
    return FacebookOAuthStartResponse(
        authorization_url=facebook_oauth.authorization_url(payload.user_id)
    )


@router.post("/facebook/oauth/complete", response_model=FacebookOAuthCompleteResponse)
def facebook_oauth_complete(
    payload: FacebookOAuthCompleteRequest, db: Session = Depends(get_db)
) -> FacebookOAuthCompleteResponse:
    _require_oauth_configured()
    _require_tenant(db, payload.user_id)
    try:
        facebook_oauth.verify_state(payload.state, payload.user_id)
    except facebook_oauth.InvalidOAuthState as exc:
        raise HTTPException(400, safe_error_message(
            exc, "Facebook Login session is invalid or expired. Start again.")) from None
    try:
        completed = facebook_oauth.complete_login_with_user_id(payload.code)
        discovered = completed.pages
    except facebook_oauth.FacebookOAuthError as exc:
        raise HTTPException(400, safe_error_message(
            exc, "Facebook Login could not be completed. Try again.")) from None
    connected_ids = {
        row[0]
        for row in db.query(Page.page_id)
        .filter(
            Page.user_id == payload.user_id,
            Page.platform == "facebook",
            Page.page_id.in_([page.page_id for page in discovered] or [""]),
        )
        .all()
    }
    handle = facebook_oauth.pending_connections.put(
        payload.user_id, discovered, facebook_user_id=completed.facebook_user_id
    )
    return FacebookOAuthCompleteResponse(
        handle=handle,
        pages=[
            FacebookOAuthDiscoveredPage(
                page_id=page.page_id,
                page_name=page.name,
                instagram_id=page.instagram_id,
                instagram_username=page.instagram_username,
                already_connected=page.page_id in connected_ids,
            )
            for page in discovered
        ],
    )


@router.post("/facebook/oauth/connect", response_model=BulkConnectResponse)
def facebook_oauth_connect(
    payload: FacebookOAuthConnectRequest, request: Request = None,
    db: Session = Depends(get_db)
) -> BulkConnectResponse:
    _require_oauth_configured()
    _lock_connections(db, payload.user_id)
    # Fail before burning the single-use handle if token storage is broken,
    # so the user can retry the same selection once it is fixed.
    encrypt_token("facebook-oauth-preflight")
    try:
        selected, facebook_user_id = facebook_oauth.pending_connections.consume(
            payload.handle, payload.user_id, payload.page_ids
        )
    except facebook_oauth.UnknownConnectionHandle as exc:
        raise HTTPException(404, safe_error_message(
            exc, "That Facebook connection selection expired. Start again.")) from None
    pages = [
        _page_data(
            _store_connection(
                db,
                payload.user_id,
                page.page_id,
                page.page_access_token,
                page.name,
                instagram_id=page.instagram_id,
                instagram_username=page.instagram_username,
                facebook_user_id=facebook_user_id,
                actor_id=_actor_id(request, payload.user_id),
            )
        )
        for page in selected
        if page.page_access_token
    ]
    connected_ids = {page.page_id for page in pages}
    requested = ({page_id.strip() for page_id in payload.page_ids}
                 if payload.page_ids is not None
                 else {page.page_id for page in selected})
    skipped = sorted(requested - connected_ids)
    db.commit()
    return BulkConnectResponse(pages=pages, skipped_page_ids=skipped)


@router.get("/health")
def list_page_health(user_id: int, db: Session = Depends(get_db)) -> dict:
    """Page health scores for the owner's Pages (Wave 6).

    Computed from token state, recent delivery failures, cadence vs the
    active agents' configured frequency, and measured engagement only.
    A Page without enough measured data returns score=null /
    status="insufficient_data" — never a fabricated number.
    """
    from backend.analytics.page_health import page_health

    # The user_id query param is legacy; the tenant-scoped session is
    # the authority. A mismatch is another workspace's health — 404,
    # never a silent empty list that trusts the caller's param (and
    # never the other workspace's rows). Unscoped sessions (internal
    # callers/tests) keep the explicit user_id behaviour.
    tenant_id = db.info.get("tenant_id")
    if tenant_id is not None and int(user_id) != int(tenant_id):
        raise HTTPException(status_code=404, detail="Page not found")
    pages = (db.query(Page).filter(Page.user_id == user_id)
             .order_by(Page.id).limit(100).all())
    return {"pages": [page_health(db, page) for page in pages]}


@router.post("/bulk-settings", response_model=PageBulkSettingsResponse)
def bulk_page_settings(payload: PageBulkSettingsRequest,
                       request: Request = None,
                       db: Session = Depends(get_db)) -> PageBulkSettingsResponse:
    """Apply settings to many Pages at once (wave 34).

    caption_language is per-Page. Story/Instagram defaults live on agents,
    so those flags update every distinct agent feeding a selected Page —
    including an agent that also feeds an unselected Page (the UI warns;
    agents_updated says how many actually changed). Foreign/missing ids
    are per-item failures, never a batch abort and never a leak.
    """
    sent = payload.model_fields_set
    if not (sent & {"caption_language", "story_enabled",
                    "story_share_all_posts", "instagram_crosspost_enabled"}):
        raise HTTPException(422, "Choose at least one setting to apply")
    language = None
    if "caption_language" in sent and payload.caption_language is not None:
        from backend.content_engine.language import validate_language
        try:
            language = validate_language(payload.caption_language)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    tenant_id = db.info.get("tenant_id")
    # Dedupe, keep caller order for the results list.
    wanted = list(dict.fromkeys(int(i) for i in payload.page_ids))
    rows = {page.id: page for page in db.query(Page)
            .filter(Page.id.in_(wanted)).all()}
    results: list[PageBulkSettingsResult] = []
    ok_pages: list[Page] = []
    for page_id in wanted:
        page = rows.get(page_id)
        if page is None or (tenant_id is not None and page.user_id != tenant_id):
            results.append(PageBulkSettingsResult(
                page_id=page_id, ok=False, detail="Page not found"))
        elif page.platform != "facebook":
            results.append(PageBulkSettingsResult(
                page_id=page_id, ok=False,
                detail="Only Facebook Pages have these settings"))
        else:
            ok_pages.append(page)
            results.append(PageBulkSettingsResult(page_id=page_id, ok=True))

    for page in ok_pages:
        if "caption_language" in sent and page.caption_language != language:
            page.caption_language = language

    agents_updated = 0
    agent_fields = [f for f in ("story_enabled", "story_share_all_posts",
                                "instagram_crosspost_enabled")
                    if f in sent and getattr(payload, f) is not None]
    if agent_fields and ok_pages:
        from backend.models.agent import Agent
        from backend.models.agent_page import agent_pages
        ok_ids = [page.id for page in ok_pages]
        agent_ids = {row[0] for row in db.query(Agent.id)
                     .filter(Agent.page_id.in_(ok_ids)).all()}
        agent_ids |= {row[0] for row in db.query(agent_pages.c.agent_id)
                      .filter(agent_pages.c.page_id.in_(ok_ids)).all()}
        for agent in (db.query(Agent).filter(Agent.id.in_(agent_ids)).all()
                      if agent_ids else []):
            touched = False
            for field in agent_fields:
                value = bool(getattr(payload, field))
                if bool(getattr(agent, field, False)) != value:
                    setattr(agent, field, value)
                    touched = True
            # Story sharing without Stories enabled does nothing; turning
            # share-all on turns Stories on too instead of a dead setting.
            if (payload.story_share_all_posts and not agent.story_enabled
                    and "story_enabled" not in sent):
                agent.story_enabled = True
                touched = True
            if touched:
                agents_updated += 1

    if ok_pages:
        actor = _actor_id(request, ok_pages[0].user_id)
        applied = ",".join(sorted(sent - {"page_ids"}))
        for page in ok_pages:
            db.add(SecurityEvent(
                user_id=page.user_id, event_type="page_bulk_settings",
                detail=f"page={page.id} actor={actor} fields={applied} "
                       f"language={page.caption_language or 'inherit'}"))
    db.commit()
    return PageBulkSettingsResponse(
        results=results, updated=len(ok_pages),
        agents_updated=agents_updated)


@router.get("/{page_internal_id}/health")
def get_page_health(page_internal_id: int, db: Session = Depends(get_db)) -> dict:
    from backend.analytics.page_health import page_health

    page = db.get(Page, page_internal_id)
    tenant_id = db.info.get("tenant_id")
    if not page or (tenant_id is not None and page.user_id != tenant_id):
        raise HTTPException(status_code=404, detail="Page not found")
    return page_health(db, page)


@router.get("/{page_internal_id}", response_model=PageResponse)
def get_page(page_internal_id: int, db: Session = Depends(get_db)) -> PageResponse:
    page = db.get(Page, page_internal_id)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    return _page_data(page)


@router.patch("/{page_internal_id}/language", response_model=PageResponse)
def set_page_language(page_internal_id: int, payload: PageLanguageRequest,
                      request: Request = None,
                      db: Session = Depends(get_db)) -> PageResponse:
    """Set/clear the per-Page caption-language override (null = inherit agent)."""
    page = db.get(Page, page_internal_id)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    previous = page.caption_language
    if payload.caption_language is None:
        page.caption_language = None
    else:
        from backend.content_engine.language import validate_language
        try:
            page.caption_language = validate_language(payload.caption_language)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if page.caption_language != previous:
        # Audit real changes only (no-op writes no row), naming the
        # actor: an admin editing the owner's Page language is
        # distinguishable from the owner (wave 8 audit sweep).
        db.add(SecurityEvent(
            user_id=page.user_id, event_type="page_language_updated",
            detail=f"page={page.id} "
                   f"actor={_actor_id(request, page.user_id)} "
                   f"language={page.caption_language or 'inherit'}"))
    db.commit()
    db.refresh(page)
    return _page_data(page)


@router.delete("/{page_internal_id}")
def disconnect_page(page_internal_id: int, request: Request = None,
                    db: Session = Depends(get_db)) -> dict:
    """Disconnect a Page, matching the privacy/data-deletion promise.

    The stored access token (and linked Instagram ids) are deleted, agents
    feeding this Page are paused, and queued/scheduled posts for it are
    cancelled so nothing publishes after disconnect. The Page row itself
    stays (posts/agents reference it) with no credential; reconnecting
    restores the token. Another user's Page is a 404.
    """
    from datetime import datetime, timezone

    from backend.models.agent import Agent
    from backend.models.agent_page import agent_pages
    from backend.models.post import Post

    page = db.get(Page, page_internal_id)
    tenant_id = db.info.get("tenant_id")
    if not page or (tenant_id is not None and page.user_id != tenant_id):
        raise HTTPException(status_code=404, detail="Page not found")
    owner_id = page.user_id
    page.access_token = ""
    page.instagram_id = None
    page.instagram_username = None
    page.facebook_user_id = None
    page.credential_issue_at = datetime.now(timezone.utc)

    agent_ids = {
        row[0]
        for row in db.query(Agent.id).filter(Agent.page_id == page.id).all()
    } | {
        row[0]
        for row in db.query(agent_pages.c.agent_id)
        .filter(agent_pages.c.page_id == page.id)
        .all()
    }
    paused = 0
    if agent_ids:
        paused = (
            db.query(Agent)
            .filter(Agent.id.in_(agent_ids), Agent.status == "active")
            .update({Agent.status: "paused"}, synchronize_session="fetch")
        )
    cancelled = (
        db.query(Post)
        .filter(Post.page_id == page.id, Post.post_status.in_(["queued", "scheduled"]))
        .update(
            {
                Post.post_status: "canceled",
                Post.approved: False,
                Post.error_message: "Page disconnected; post cancelled.",
            },
            synchronize_session=False,
        )
    )
    # Name the actor: an admin disconnecting the owner's Page must not
    # be indistinguishable from the owner doing it (Wave 7 audit).
    # Direct internal callers pass no request; actor is then the owner.
    actor_id = owner_id
    if request is not None:
        from backend.security.auth import require_user

        actor_id = require_user(request).id
    db.add(SecurityEvent(
        user_id=owner_id, event_type="page_disconnected",
        detail=f"page={page.id} actor={actor_id}"))
    db.commit()
    return {
        "ok": True,
        "disconnected": page.id,
        "agents_paused": int(paused or 0),
        "posts_cancelled": int(cancelled or 0),
    }
