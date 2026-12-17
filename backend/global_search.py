"""Wave 4 — global search (Cmd/Ctrl+K).

Owner-scoped by explicit ``user_id`` filters on every query (the
tenant session scoping is a second layer, not the only one).
Templates are the shared catalog (no owner data), matched in Python.
LIKE wildcards in the query are escaped so ``%``/``_`` search literally.
"""
from __future__ import annotations

from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic

GROUP_LABELS = {
    "agents": "Agents",
    "pages": "Pages",
    "posts": "Posts",
    "topics": "Topics",
    "templates": "Templates",
    "comments": "Comments",
}


def _pattern(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _snippet(text: str | None, limit: int = 140) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


def _item(kind: str, item_id, title: str, subtitle: str, href: str,
          status: str | None = None) -> dict:
    return {"type": kind, "id": item_id, "title": _snippet(title, 120) or "(untitled)",
            "subtitle": _snippet(subtitle), "href": href, "status": status}


def _template_results(query: str, limit: int) -> list[dict]:
    needle = query.lower()
    seen: set[str] = set()
    out: list[dict] = []
    try:
        from backend.template_catalog import picker_families

        families = picker_families()
    except Exception:
        return out
    for family in families:
        for template in family.get("templates", []):
            tid = str(template.get("id") or "")
            if not tid or tid in seen:
                continue
            haystack = " ".join([
                tid, str(template.get("name") or ""),
                str(template.get("description") or ""),
                str(family.get("label") or ""),
            ]).lower()
            if needle not in haystack:
                continue
            seen.add(tid)
            out.append(_item(
                "template", tid,
                str(template.get("name") or tid),
                f"{family.get('label') or 'Template'} · {template.get('description') or tid}",
                "/templates",
            ))
            if len(out) >= limit:
                return out
    return out


def global_search(db: Session, *, user_id: int, query: str,
                  limit_per_group: int = 6) -> dict:
    q = " ".join(str(query or "").split())[:120]
    limit = max(1, min(20, int(limit_per_group or 6)))
    groups: dict[str, list[dict]] = {key: [] for key in GROUP_LABELS}
    if not q:
        return {"query": q, "groups": groups, "total": 0}
    pattern = _pattern(q)

    agents = (
        db.query(Agent)
        .filter(Agent.user_id == user_id)
        .filter(or_(
            Agent.name.ilike(pattern, escape="\\"),
            Agent.description.ilike(pattern, escape="\\"),
            Agent.niche.ilike(pattern, escape="\\"),
            Agent.personality.ilike(pattern, escape="\\"),
        ))
        .order_by(Agent.name).limit(limit).all()
    )
    groups["agents"] = [
        _item("agent", a.id, a.name,
              a.niche or a.description or a.personality or "Agent",
              f"/agents/{a.id}", status=a.status)
        for a in agents
    ]

    pages = (
        db.query(Page)
        .filter(Page.user_id == user_id)
        .filter(or_(
            Page.page_name.ilike(pattern, escape="\\"),
            Page.instagram_username.ilike(pattern, escape="\\"),
            Page.platform.ilike(pattern, escape="\\"),
        ))
        .order_by(Page.page_name).limit(limit).all()
    )
    groups["pages"] = [
        _item("page", p.id, p.page_name or f"Page #{p.id}",
              f"{p.platform}" + (f" · @{p.instagram_username}" if p.instagram_username else "")
              + (" · needs reconnect" if p.credential_issue_at else ""),
              "/pages",
              status="needs_reconnect" if p.credential_issue_at else "connected")
        for p in pages
    ]

    posts = (
        db.query(Post, Agent.name)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Post.content.ilike(pattern, escape="\\"))
        .order_by(Post.id.desc()).limit(limit).all()
    )
    groups["posts"] = [
        _item("post", post.id, post.content,
              f"{agent_name} · {post.post_status}"
              + (" · evergreen" if getattr(post, "evergreen", False) else ""),
              f"/studio?post={post.id}", status=post.post_status)
        for post, agent_name in posts
    ]

    topics = (
        db.query(Topic, Agent.name)
        .join(Agent, Agent.id == Topic.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Topic.title.ilike(pattern, escape="\\"))
        .order_by(Topic.id.desc()).limit(limit).all()
    )
    groups["topics"] = [
        _item("topic", topic.id, topic.title,
              f"{agent_name} · {topic.status}", "/topics", status=topic.status)
        for topic, agent_name in topics
    ]

    groups["templates"] = _template_results(q, limit)

    comments = (
        db.query(Comment, Post.id)
        .join(Post, Post.id == Comment.post_id)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(or_(
            Comment.content.ilike(pattern, escape="\\"),
            Comment.author.ilike(pattern, escape="\\"),
        ))
        .order_by(Comment.id.desc()).limit(limit).all()
    )
    groups["comments"] = [
        _item("comment", comment.id, comment.content,
              f"{comment.author or 'Unknown author'} · {comment.reply_status}",
              "/comments", status=comment.reply_status)
        for comment, _post_id in comments
    ]

    return {"query": q, "groups": groups,
            "total": sum(len(v) for v in groups.values())}
