"""Wave 13B: one-click clone for agents / influencers.

Cloning used to mean re-walking the whole 5-6 step wizard and re-typing
every setting (the agent wizard's "start from" select copies most fields
but drops persona, caption styles, watermark, topics and keywords, and
the influencer wizard had nothing at all). A clone copies the full
configuration in one request:

- every Agent column (voice, niche, persona, templates, caption styles,
  watermark, mix, schedule, hashtags, guardrails, engagement, stories),
- the selected Pages (same order, same primary),
- topic sources (seed/RSS config; health counters reset) and
  agent-wide keyword actions (post-scoped ones stay with their post).

History is NOT copied: posts, comments, runs, topics already ingested
and the recent-headlines cache belong to the original. The clone always
starts paused so nothing posts twice until the owner starts it, and its
name gets a unique " copy" / " copy 2" suffix.
"""
from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.keyword_action import KeywordAction
from backend.models.topic_source import TopicSource

# Columns that are identity/history, never configuration.
_SKIP_COLUMNS = {"id", "created_at", "recent_headlines"}


def _unique_copy_name(db: Session, user_id: int, base: str) -> str:
    existing = {
        str(name)
        for (name,) in db.query(Agent.name).filter(Agent.user_id == user_id).all()
    }
    stem = (base or "Agent").strip() or "Agent"
    candidate = f"{stem} copy"
    suffix = 2
    while candidate in existing:
        candidate = f"{stem} copy {suffix}"
        suffix += 1
    # Agent.name is String(255); keep the suffix visible if truncating.
    if len(candidate) > 255:
        tail = candidate[len(stem):]
        candidate = stem[: 255 - len(tail)] + tail
    return candidate


def clone_agent(db: Session, source: Agent) -> Agent:
    """Insert a paused copy of ``source`` (same owner) and return it.

    Caller is responsible for ownership checks; this only copies.
    """
    values = {}
    for column in Agent.__table__.columns:
        if column.name in _SKIP_COLUMNS:
            continue
        values[column.name] = copy.deepcopy(getattr(source, column.name))
    values["name"] = _unique_copy_name(db, int(source.user_id), str(source.name or ""))
    values["status"] = "paused"
    values["recent_headlines"] = []
    clone = Agent(**values)
    # Same Pages, same order (first = primary). Fall back to the legacy
    # primary page when the M2M was never populated.
    pages = list(getattr(source, "pages", None) or [])
    if pages:
        clone.pages = list(pages)
    db.add(clone)
    db.flush()  # assign clone.id for the config rows below

    for src in db.query(TopicSource).filter(TopicSource.agent_id == source.id).all():
        db.add(TopicSource(
            agent_id=clone.id,
            kind=src.kind,
            config=copy.deepcopy(src.config or {}),
            enabled=bool(src.enabled),
            # Health counters describe the original's fetch history.
            last_success_at=None,
            last_error=None,
            consecutive_failures=0,
            next_retry_at=None,
        ))
    for kw in (
        db.query(KeywordAction)
        .filter(KeywordAction.agent_id == source.id, KeywordAction.post_id.is_(None))
        .all()
    ):
        db.add(KeywordAction(
            agent_id=clone.id,
            keyword=kw.keyword,
            action=kw.action,
            reply_text=kw.reply_text,
            dm_text=kw.dm_text,
            post_id=None,
            active=bool(kw.active),
        ))
    db.commit()
    db.refresh(clone)
    return clone
