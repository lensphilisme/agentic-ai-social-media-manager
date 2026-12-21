"""Reserve quota before paid work, including scheduled automation.

Reservations count attempts because a timed-out provider may still charge.
The account row serializes reservations across worker and API processes.
"""
from datetime import datetime, timezone, timedelta
import re
import threading
from contextlib import contextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import Depends, HTTPException, Request
from backend.models.user import User
from backend.models.operations import (
    GenerationReservation, GenerationUsage, GenerationLease)
from config.settings import settings
from backend.security.auth import require_user


def _user_zone(user):
    """(zone, display name); a corrupt stored timezone falls back to
    UTC instead of 500ing every generation (Wave 18)."""
    name = getattr(user, "timezone", None) or "UTC"
    try:
        return ZoneInfo(name), name
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return timezone.utc, "UTC"


def _user_day(user, now: datetime | None = None) -> str:
    """Account-local quota day."""
    zone, _name = _user_zone(user)
    return (now or datetime.now(timezone.utc)).astimezone(zone).date().isoformat()


_DAILY_QUOTA_DETAIL = re.compile(
    r"^Daily (text|image) generation quota exhausted\b")


def daily_quota_exhausted_kind(exc: BaseException | None) -> str | None:
    """``"text"``/``"image"`` when ``exc`` is this module's daily-quota
    refusal, else None (Wave 85).

    Strict on purpose: only the authored 429 ``reserve_generation``
    raises counts, walking the cause/context chain so wrappers
    (motion/gateway render errors) still classify. A provider key
    running out of quota and the generation-concurrency "busy" 429
    are NOT the owner's daily quota and must never mark the owner
    exhausted for a scheduler tick.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if getattr(current, "status_code", None) == 429:
            detail = getattr(current, "detail", None)
            if isinstance(detail, str):
                match = _DAILY_QUOTA_DETAIL.match(detail.strip())
                if match:
                    return match.group(1)
        current = current.__cause__ or current.__context__
    return None


def quota_status(*, kind: str, used: int, limit: int, user,
                 now: datetime | None = None) -> dict:
    """UI-ready quota state for one kind (Wave 36).

    remaining / pct / state / resets_at / retry_after_s, computed in
    the account timezone with the same day boundary reserve_generation
    enforces -- the UI previously had to guess the reset from a raw
    used/limit pair (and a corrupt timezone printed as-is in copy).
    """
    zone, zone_name = _user_zone(user)
    moment = (now or datetime.now(timezone.utc)).astimezone(zone)
    reset = (moment + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    used = max(0, int(used or 0))
    limit = max(0, int(limit or 0))
    remaining = max(0, limit - used)
    state = ("exhausted" if remaining == 0
             else "warning" if limit and used >= limit * 0.8 else "ok")
    return {
        "kind": kind,
        "used": used,
        "limit": limit,
        "remaining": remaining,
        "pct_used": round(100.0 * used / limit, 1) if limit else 100.0,
        "state": state,
        "day": moment.date().isoformat(),
        "timezone": zone_name,
        "resets_at": reset.isoformat(),
        # Wave 59: subtract in UTC — same-tzinfo subtraction ignores
        # the offset change, so retry_after was 1h long on the
        # spring-forward day and 1h short on fall-back (NY).
        "retry_after_s": max(1, int((reset.astimezone(timezone.utc)
                                     - moment.astimezone(timezone.utc)
                                     ).total_seconds()))
        if state == "exhausted" else None,
        "message": (
            f"Daily {kind} generation quota exhausted "
            f"({used}/{limit} used). It resets at midnight "
            f"{zone_name} — try again after that, or ask an admin "
            "to raise the limit."
            if state == "exhausted" else
            f"{remaining} of {limit} daily {kind} generations left; "
            f"resets at midnight {zone_name}."),
    }


def quota_snapshot(db, user, *, now: datetime | None = None) -> dict:
    """Both kinds + concurrency cap for the signed-in user's UI."""
    day = _user_day(user, now)
    usage = {row.kind: row.count for row in db.query(GenerationUsage)
             .filter_by(user_id=user.id, day=day)}
    return {
        "text": quota_status(kind="text", used=usage.get("text", 0),
                             limit=user.daily_text_limit, user=user, now=now),
        "image": quota_status(kind="image", used=usage.get("image", 0),
                              limit=user.daily_image_limit, user=user, now=now),
        "generations_at_once": max(1, int(settings.generation_concurrency)),
    }


@contextmanager
def generation_slot(user_id: int):
    import threading

    from backend.db.session import SessionLocal
    with SessionLocal() as db:
        locked = db.query(User).filter(User.id == user_id).update({User.daily_text_limit: User.daily_text_limit}, synchronize_session=False)
        if not locked:
            db.rollback()
            raise HTTPException(404, 'Generation account not found')
        now = datetime.now(timezone.utc)
        db.query(GenerationLease).filter(GenerationLease.user_id == user_id, GenerationLease.expires_at <= now).delete(synchronize_session=False)
        active = db.query(GenerationLease).filter(GenerationLease.user_id == user_id, GenerationLease.expires_at > now).count()
        if active >= max(1, settings.generation_concurrency):
            db.rollback()
            raise HTTPException(429, 'Generation is busy; wait for your current operations to finish, then try again.', headers={'Retry-After': '60'})
        lease = GenerationLease(user_id=user_id, expires_at=now + timedelta(minutes=12))
        db.add(lease)
        db.commit()
        lease_id = lease.id
    # Wave 18 heartbeat: work outliving the 12-minute lease silently
    # freed its concurrency slot while still running, so the cap could
    # be exceeded by exactly the slowest (most expensive) operations.
    stop = threading.Event()

    def _heartbeat():
        while not stop.wait(240):
            try:
                with SessionLocal() as db:
                    db.query(GenerationLease).filter(
                        GenerationLease.id == lease_id).update(
                        {GenerationLease.expires_at:
                         datetime.now(timezone.utc) + timedelta(minutes=12)},
                        synchronize_session=False)
                    db.commit()
            except Exception:
                pass  # heartbeat failure must not kill the generation

    thread = threading.Thread(target=_heartbeat, daemon=True,
                              name="generation-lease-heartbeat")
    thread.start()
    try:
        yield
    finally:
        stop.set()
        with SessionLocal() as db:
            db.query(GenerationLease).filter(GenerationLease.id == lease_id).delete(synchronize_session=False)
            db.commit()


def check_generation_concurrency(active: int) -> None:
    """Reject enqueueing more background generation than the per-user cap.

    ``active`` is the caller's count of that user's pending/running jobs
    (AI-video, captions, long-to-shorts, gateway media). The lease-based
    generation_slot only covers synchronous work held in-request; queued
    work needs this count check at enqueue time instead.

    Wave 63: the count is only meaningful under
    ``reserve_generation_slot`` — without it, concurrent enqueues all
    observe ``active < cap`` and overshoot the cap.
    """
    if isinstance(active, bool) or not isinstance(active, int) or active < 0:
        active = 0
    if active >= max(1, settings.generation_concurrency):
        raise HTTPException(429, 'Generation is busy; wait for your current operations to finish, then try again.', headers={'Retry-After': '60'})


# Wave 63 enqueue-slot locks, keyed (user_id, kind). The registry holds
# [lock, refcount]; entries are dropped when the last user releases so
# it cannot grow with every user ever seen.
_slot_locks: dict = {}
_slot_locks_guard = threading.Lock()


def _generation_slot_key(user_id: int, kind: str) -> tuple[int, int]:
    """Stable Postgres advisory-lock key (namespace, signed int32)."""
    import hashlib

    digest = hashlib.sha256(f"{user_id}:{kind}".encode()).digest()
    return 727004, int.from_bytes(digest[:4], "big", signed=True)


@contextmanager
def reserve_generation_slot(user_id: int, kind: str):
    """Serialize one user's count+check+reserve+insert for queued work.

    Callers wrap exactly that sequence (dispatch/apply_async stays
    OUTSIDE — eager dispatch would run the work under the lock):

        with reserve_generation_slot(owner_id, "captions"):
            active = count_pending(...)
            check_generation_concurrency(active)   # 429 before reserve
            token = reserve_generation(owner_id, "text")
            job = insert_and_commit(...)

    ``kind`` names the counted job table ("captions", "gateway_media",
    "ai_video", "long_to_shorts") — the cap is enforced per table
    today, so the lock is scoped the same way and unrelated kinds
    never block each other. Not re-entrant for the same (user, kind).

    Mechanism: an in-process lock first (waiters queue without holding
    a pooled DB connection), then — on Postgres, the production DB —
    a session advisory lock keyed (user, kind) on a dedicated
    connection, so API/worker processes serialize against each other
    too. SQLite here is single-process local dev: a held write
    transaction would block the insert itself (it runs on another
    connection/session in most routes), so no DB lock is held and the
    in-process lock is the mechanism; multi-process SQLite is not a
    supported deployment. If the advisory lock cannot be taken the
    error propagates (fail closed, before any quota is reserved).

    Lock ordering: this lock is always outermost. Inside it callers
    may take the quota account-row lock (reserve/refund_generation)
    and gateway enqueue's global advisory lock; nothing takes those
    and then this one, so no cycle exists.
    """
    key = (user_id, kind)
    with _slot_locks_guard:
        entry = _slot_locks.get(key)
        if entry is None:
            entry = _slot_locks[key] = [threading.Lock(), 0]
        entry[1] += 1
    entry[0].acquire()
    conn = None
    try:
        from backend.db.session import SessionLocal

        with SessionLocal() as db:
            bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            from sqlalchemy import text

            conn = bind.connect()
            try:
                ns, slot_key = _generation_slot_key(user_id, kind)
                conn.execute(
                    text("SELECT pg_advisory_lock(:ns, :key)"),
                    {"ns": ns, "key": slot_key})
                conn.commit()  # end txn; the session lock persists
            except Exception:
                conn.invalidate()
                conn = None
                raise
        yield
    finally:
        if conn is not None:
            try:
                from sqlalchemy import text

                ns, slot_key = _generation_slot_key(user_id, kind)
                conn.execute(
                    text("SELECT pg_advisory_unlock(:ns, :key)"),
                    {"ns": ns, "key": slot_key})
                conn.commit()
                conn.close()
            except Exception:
                # Never return a possibly-still-locked connection to
                # the pool; invalidating drops it and Postgres
                # releases the session lock with the connection.
                try:
                    conn.invalidate()
                except Exception:
                    pass
        entry[0].release()
        with _slot_locks_guard:
            entry[1] -= 1
            if entry[1] <= 0 and _slot_locks.get(key) is entry:
                del _slot_locks[key]


def reserve_generation(user_id: int, kind: str, amount: int = 1) -> str | None:
    """Charge the daily quota; return the reservation's refund token.

    Wave 61: the token (a generation_reservations row inserted in
    the same transaction) makes the matching refund exactly-once.
    Callers that may refund should keep it and pass it to
    refund_generation; callers that ignore it keep the old
    behaviour. Returns None only if the reservation row could not
    be written (e.g. pre-migration DB) — the charge still stands
    and a tokenless refund remains available."""

    from backend.db.session import SessionLocal
    # amount must be a real int: 1.5 / True / "1" previously slipped
    # the range check and under-charged the daily quota (Wave 5 fuzz).
    if (kind not in {'text', 'image'} or isinstance(amount, bool)
            or not isinstance(amount, int) or not 1 <= amount <= 100):
        raise ValueError('Invalid generation reservation')
    with SessionLocal() as db:
        db.query(User).filter(User.id == user_id).update({User.daily_text_limit: User.daily_text_limit}, synchronize_session=False)
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, 'Generation account not found')
        day = _user_day(user)
        row = db.query(GenerationUsage).filter_by(user_id=user_id, day=day, kind=kind).first()
        limit = user.daily_text_limit if kind == 'text' else user.daily_image_limit
        limit = max(0, int(limit or 0))
        if (row.count if row else 0) + amount > limit:
            used = row.count if row else 0
            status = quota_status(kind=kind, used=used, limit=limit, user=user)
            # Wave 59: release the account-row lock before emitting —
            # the webhook write runs on its own session and must not
            # queue behind (or deadlock against) this transaction.
            db.rollback()
            # Wave 8 webhook (deduped per kind/day/level): quota exhausted.
            from backend.external_access import emit_event_best_effort

            emit_event_best_effort(
                user_id=user_id, event_type="quota",
                event_id=f"quota:{kind}:{day}:exhausted",
                data={"kind": kind, "used": used,
                      "limit": limit, "level": "exhausted", "day": day})
            raise HTTPException(
                429, status["message"],
                headers={"Retry-After": str(status["retry_after_s"])})
        if row:
            row.count += amount
        else:
            row = GenerationUsage(user_id=user_id, day=day, kind=kind, count=amount)
            db.add(row)
        # Wave 61 refund token, same transaction as the charge.
        # Savepointed best-effort: a DB that has not run the
        # migration yet must not lose generation entirely — it
        # degrades to the pre-token (tokenless refund) behaviour.
        token = None
        try:
            with db.begin_nested():
                reservation = GenerationReservation(
                    user_id=user_id, day=day, kind=kind, amount=amount)
                db.add(reservation)
                db.flush()
                token = reservation.token
                # Prune rows whose quota day has long reset (also
                # bounds legacy markers); refund window is
                # today/yesterday, so 3 days is generous.
                db.query(GenerationReservation).filter(
                    GenerationReservation.created_at
                    < datetime.now(timezone.utc) - timedelta(days=3)
                ).delete(synchronize_session=False)
        except Exception:
            token = None
        db.commit()
        # Wave 8 webhook: warn once per kind/day when crossing 80%.
        if limit and row.count >= limit * 0.8:
            from backend.external_access import emit_event_best_effort

            emit_event_best_effort(
                user_id=user_id, event_type="quota",
                event_id=f"quota:{kind}:{day}:warning",
                data={"kind": kind, "used": row.count, "limit": limit,
                      "level": "warning", "day": day})
        return token


def guard_legacy_generation(request: Request, user: User = Depends(require_user)):
    """Protect synchronous clients that have not switched to /jobs yet."""
    if request.method != 'POST':
        yield
        return
    path = request.url.path
    kind = None
    if path.startswith('/vision/') or path == '/video/understand':
        kind = 'text'
    elif path in {'/images/generate', '/video/veo/generate', '/stability/remove-background', '/stability/replace-background-and-relight/start'}:
        kind = 'image'
    # Team workspace: quota + concurrency slot belong to the workspace
    # owner, not the editor acting in it.
    from backend.security.roles import effective_owner_id

    owner_id = effective_owner_id(request, user.id)
    with generation_slot(owner_id):
        if kind:
            reserve_generation(owner_id, kind)
        yield


def refund_generation(user_id: int, kind: str, amount: int = 1,
                      day: str | None = None,
                      token: str | None = None) -> bool:
    """Give back a reservation whose work never ran (crashed/stale job).

    Best-effort and floored at zero: a refund must never fail the
    recovery path that calls it, nor mint quota. Returns True when
    a unit was actually given back.

    Wave 61 exactly-once: with ``token`` (from reserve_generation)
    the reservation row is CAS-consumed, so a second refund of the
    same token — or an unknown/mismatched token — is a no-op and
    can never steal another reservation. Tokenless refunds
    (stale-job recovery; callers predating tokens) consume the
    oldest matching unrefunded reservation; if none exists the
    reservation predates tokens, so one legacy refund per
    user/kind/day is allowed and recorded as a marker row — a
    second tokenless legacy refund is a no-op. (Two distinct
    pre-token reservations needing refunds on the same day: only
    the first is honoured — conservative, never mints quota, and
    the window closes once in-flight legacy work drains.)

    Wave 18 cross-midnight: a reservation made before midnight and
    refunded after it used to decrement the NEW day's counter.
    Token refunds decrement the reservation's own day; tokenless
    refunds look at today, then yesterday (account-local), unless
    ``day`` is explicit.
    """
    if (kind not in {'text', 'image'} or isinstance(amount, bool)
            or not isinstance(amount, int) or not 1 <= amount <= 100):
        return False  # a malformed refund must never move the counter
    if token is not None and not (isinstance(token, str) and 0 < len(token) <= 64):
        return False
    try:
        from backend.db.session import SessionLocal
        with SessionLocal() as db:
            # Serialize against reserve_generation's account-row lock.
            db.query(User).filter(User.id == user_id).update(
                {User.daily_text_limit: User.daily_text_limit},
                synchronize_session=False)
            user = db.get(User, user_id)
            if not user:
                db.rollback()
                return False
            now = datetime.now(timezone.utc)

            def _give_back(refund_day: str, refund_amount: int) -> None:
                row = db.query(GenerationUsage).filter_by(
                    user_id=user_id, day=refund_day, kind=kind).first()
                if row and row.count > 0:
                    row.count = max(0, row.count - refund_amount)

            if token is not None:
                claimed = db.query(GenerationReservation).filter(
                    GenerationReservation.token == token,
                    GenerationReservation.user_id == user_id,
                    GenerationReservation.kind == kind,
                    GenerationReservation.refunded_at.is_(None),
                ).update({GenerationReservation.refunded_at: now},
                         synchronize_session=False)
                if not claimed:
                    db.rollback()
                    return False  # already refunded / unknown: no-op
                reservation = db.get(GenerationReservation, token)
                _give_back(reservation.day, reservation.amount)
                db.commit()
                return True

            if day is not None:
                days = [day]
            else:
                today = _user_day(user)
                from datetime import date as _date

                yesterday = (_date.fromisoformat(today)
                             - timedelta(days=1)).isoformat()
                days = [today, yesterday]
            # Oldest matching unrefunded reservation first (FIFO:
            # stale-job recovery refunds the stalest charge).
            reservation = (
                db.query(GenerationReservation)
                .filter(GenerationReservation.user_id == user_id,
                        GenerationReservation.day.in_(days),
                        GenerationReservation.kind == kind,
                        GenerationReservation.amount == amount,
                        GenerationReservation.refunded_at.is_(None))
                .order_by(GenerationReservation.created_at,
                          GenerationReservation.token)
                .first())
            if reservation is not None:
                claimed = db.query(GenerationReservation).filter(
                    GenerationReservation.token == reservation.token,
                    GenerationReservation.refunded_at.is_(None),
                ).update({GenerationReservation.refunded_at: now},
                         synchronize_session=False)
                if claimed:
                    _give_back(reservation.day, amount)
                    db.commit()
                    return True
            # No reservation row: pre-token (legacy) charge. Allow
            # one refund per user/kind/day, recorded as a marker so
            # a repeat is a no-op instead of stealing another unit.
            for candidate in days:
                row = db.query(GenerationUsage).filter_by(
                    user_id=user_id, day=candidate, kind=kind).first()
                if not row or row.count <= 0:
                    continue
                marker_token = f"legacy:{user_id}:{kind}:{candidate}"
                if db.get(GenerationReservation, marker_token) is not None:
                    continue  # legacy refund already used that day
                db.add(GenerationReservation(
                    token=marker_token, user_id=user_id, day=candidate,
                    kind=kind, amount=amount, source="legacy",
                    refunded_at=now))
                _give_back(candidate, amount)
                db.commit()
                return True
            db.rollback()
            return False
    except Exception:
        return False
