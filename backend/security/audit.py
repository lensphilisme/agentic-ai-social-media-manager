"""Security-event audit rows (wave 14).

One helper so every sensitive mutation records WHO did it the same
way: the row belongs to the workspace owner (tenant scope, so the
owner's activity feed shows it) and ``detail`` names the actor —
in a team workspace an editor's action must not look like the
owner's. Caller commits, so the audit row lands atomically with
the change it describes; if the change rolls back, so does the row.

Detail strings carry ids/roles only — never tokens, secrets, URLs
with credentials, or other user content.
"""
from __future__ import annotations

from sqlalchemy import insert
from sqlalchemy.orm import Session

from backend.models.operations import SecurityEvent


def record_security_event(db: Session, *, owner_id: int, actor_id: int,
                          event_type: str, detail: str = "") -> None:
    text = f"{detail} actor={int(actor_id)}".strip()
    # Core insert, not ORM add: the tenant flush guard rejects any
    # row whose user_id is not the session tenant, but an audit row
    # legitimately belongs to the workspace owner when the actor is
    # someone else (invite acceptance is cross-tenant by design).
    # This helper is trusted internal code — owner_id always comes
    # from the resolved workspace, never from client input — and
    # the insert still runs in the caller's transaction, so it
    # commits/rolls back atomically with the audited change.
    db.execute(insert(SecurityEvent).values(
        user_id=int(owner_id),
        event_type=event_type[:64],
        detail=text[:255]))
