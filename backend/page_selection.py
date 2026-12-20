"""Single source of truth for which Pages an agent may act on.

An agent (a.k.a. influencer — same record) feeds the Pages the user
selected for it, stored in the ``agent_pages`` many-to-many table.
``Agent.page_id`` is the legacy "primary page" (always the first
selected page); agents created before multi-page selection may have an
empty M2M, in which case the primary page is the selection.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.page import Page


def selected_pages(db: Session, agent: Agent, primary_map: dict | None = None) -> list[Page]:
    """The agent's selected pages, primary first.

    Falls back to the primary page when the M2M is empty (legacy
    single-page agents). The primary is always included even if an old
    M2M row set somehow lacks it.
    """
    pages = list(getattr(agent, "pages", None) or [])
    by_id = {int(p.id): p for p in pages}
    if agent.page_id and int(agent.page_id) not in by_id:
        # primary_map lets list endpoints batch this fallback (N+1 fix);
        # when supplied it is authoritative (missing = page gone).
        primary = (primary_map.get(int(agent.page_id)) if primary_map is not None
                   else db.get(Page, agent.page_id))
        if primary is not None:
            by_id[int(primary.id)] = primary
    ordered = sorted(by_id.values(), key=lambda p: int(p.id))
    # Primary first, the rest in id order (M2M has no order column).
    ordered.sort(key=lambda p: 0 if int(p.id) == int(agent.page_id or 0) else 1)
    return ordered


def selected_page_ids(db: Session, agent: Agent) -> set[int]:
    return {int(p.id) for p in selected_pages(db, agent)}


def agent_can_use_page(db: Session, agent: Agent, page_id: int) -> bool:
    return int(page_id) in selected_page_ids(db, agent)


def validate_agent_pages(db: Session, page_ids: list[int], user_id: int) -> list[Page]:
    """Resolve + validate a requested page selection for an agent.

    Order is preserved (first selected = primary). Every page must
    exist, belong to the user, and be a Facebook Page (publishing is
    Facebook-only today; a linked Instagram account rides on its Page).
    """
    wanted = list(dict.fromkeys(int(pid) for pid in page_ids))
    if not wanted:
        raise HTTPException(status_code=400, detail="Select at least one connected Facebook Page")
    pages = db.query(Page).filter(Page.id.in_(wanted)).all()
    by_id = {int(p.id): p for p in pages}
    missing = [pid for pid in wanted if pid not in by_id]
    if missing:
        raise HTTPException(status_code=400, detail=f"Pages not found: {missing}")
    foreign = [pid for pid in wanted if by_id[pid].user_id != user_id]
    if foreign:
        raise HTTPException(status_code=403, detail=f"Pages do not belong to user: {foreign}")
    non_facebook = [pid for pid in wanted if by_id[pid].platform != "facebook"]
    if non_facebook:
        raise HTTPException(
            status_code=400,
            detail=f"Choose connected Facebook Pages (Instagram rides on its Page): {non_facebook}",
        )
    return [by_id[pid] for pid in wanted]


def set_agent_pages(agent: Agent, pages: list[Page]) -> None:
    """Store the selection; first page becomes the legacy primary."""
    agent.pages = list(pages)
    agent.page_id = int(pages[0].id)
