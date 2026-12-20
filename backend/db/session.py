from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from fastapi import Request

from config.settings import settings


def normalize_database_url(url: str) -> str:
    """Pin the psycopg (v3) driver for bare Postgres URLs.

    Neon/Render dashboards hand out ``postgresql://`` (or legacy
    ``postgres://``); SQLAlchemy's default DBAPI for that scheme is
    psycopg2, which is not installed (requirements ship psycopg[binary]
    only), so a copy-pasted DATABASE_URL would fail engine creation.
    URLs that already name a driver, and non-Postgres URLs, pass through.
    """
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


db_url = normalize_database_url(settings.database_url)
connect_args = {}
if db_url.startswith("sqlite"):
    # Allow SQLite usage in local no-docker dev mode (uvicorn reload uses threads).
    connect_args = {"check_same_thread": False}

engine = create_engine(db_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, class_=Session)


def get_db(request: Request) -> Generator[Session, None, None]:
    from backend.security.auth import require_user
    from backend.security.tenant import scope_session

    user = require_user(request)
    # Team workspaces: X-Workspace-Owner-Id scopes the session to the
    # workspace owner after the role guard has authorised the actor
    # (backend/security/roles.py). No header = own workspace, as before.
    from backend.security.roles import resolve_workspace

    owner_id, _role = resolve_workspace(request)
    db = SessionLocal()
    scope_session(db, owner_id)
    try:
        yield db
    finally:
        db.close()
