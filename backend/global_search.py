"""Wave 4 — global search (Cmd/Ctrl+K).

Owner-scoped by explicit ``user_id`` filters on every query (the
tenant session scoping is a second layer, not the only one).
Templates are the shared catalog (no owner data), matched in Python.
LIKE wildcards in the query are escaped so ``%``/``_`` search literally.
"""
from __future__ import annotations

from sqlalchemy import func, or_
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


# Wave 46: pre-lowered template haystacks, rebuilt only when the
# catalog cache hands back a new families object (TTL rebuild / reset).
# Search runs per keystroke; re-lowering ~330 name+description strings
# (after a full catalog deep copy) was the template group's whole cost.
_template_index: dict = {"families_id": None, "rows": []}


def _template_rows() -> list[tuple[str, str, str, str]]:
    """(tid, name, subtitle, haystack) per template, catalog order."""
    from backend.template_catalog import picker_families_readonly

    families = picker_families_readonly()
    if _template_index["families_id"] == id(families):
        return _template_index["rows"]
    rows = []
    seen: set[str] = set()
    for family in families:
        for template in family.get("templates", []):
            tid = str(template.get("id") or "")
            if not tid or tid in seen:
                continue
            seen.add(tid)
            name = str(template.get("name") or tid)
            subtitle = (f"{family.get('label') or 'Template'} · "
                        f"{template.get('description') or tid}")
            haystack = " ".join([
                tid, name, str(template.get("description") or ""),
                str(family.get("label") or ""),
            ]).lower()
            rows.append((tid, name, subtitle, haystack))
    _template_index.update(families_id=id(families), rows=rows)
    return rows


def _template_results(query: str, limit: int) -> list[dict]:
    needle = query.lower()
    out: list[dict] = []
    try:
        rows = _template_rows()
    except Exception:
        return out
    for tid, name, subtitle, haystack in rows:
        if needle not in haystack:
            continue
        out.append(_item("template", tid, name, subtitle, "/templates"))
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

    # Wave 44: every group is column-only — full Agent/Post/Comment
    # rows (instructions, content_json, suggested replies) were
    # transferred to render six snippets per group. Wave 46: long text
    # columns are substr-capped in SQL (snippets render <=140 chars);
    # matching still runs against the full column.
    agents = (
        db.query(Agent.id, Agent.name, Agent.niche,
                 func.substr(Agent.description, 1, 320),
                 func.substr(Agent.personality, 1, 320), Agent.status)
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
        _item("agent", a_id, name,
              niche or description or personality or "Agent",
              f"/agents/{a_id}", status=status)
        for a_id, name, niche, description, personality, status in agents
    ]

    pages = (
        db.query(Page.id, Page.page_name, Page.instagram_username,
                 Page.platform, Page.credential_issue_at)
        .filter(Page.user_id == user_id)
        .filter(or_(
            Page.page_name.ilike(pattern, escape="\\"),
            Page.instagram_username.ilike(pattern, escape="\\"),
            Page.platform.ilike(pattern, escape="\\"),
        ))
        .order_by(Page.page_name).limit(limit).all()
    )
    groups["pages"] = [
        _item("page", p_id, page_name or f"Page #{p_id}",
              f"{platform}" + (f" · @{ig_user}" if ig_user else "")
              + (" · needs reconnect" if credential_issue else ""),
              "/pages",
              status="needs_reconnect" if credential_issue else "connected")
        for p_id, page_name, ig_user, platform, credential_issue in pages
    ]

    posts = (
        db.query(Post.id, func.substr(Post.content, 1, 320),
                 Post.post_status, Post.evergreen,
                 Agent.name)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Post.content.ilike(pattern, escape="\\"))
        .order_by(Post.id.desc()).limit(limit).all()
    )
    groups["posts"] = [
        _item("post", post_id, content,
              f"{agent_name} · {post_status}"
              + (" · evergreen" if evergreen else ""),
              f"/studio?post={post_id}", status=post_status)
        for post_id, content, post_status, evergreen, agent_name in posts
    ]

    topics = (
        db.query(Topic.id, Topic.title, Topic.status, Agent.name)
        .join(Agent, Agent.id == Topic.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Topic.title.ilike(pattern, escape="\\"))
        .order_by(Topic.id.desc()).limit(limit).all()
    )
    groups["topics"] = [
        _item("topic", topic_id, title,
              f"{agent_name} · {status}", "/topics", status=status)
        for topic_id, title, status, agent_name in topics
    ]

    groups["templates"] = _template_results(q, limit)

    comments = (
        db.query(Comment.id, func.substr(Comment.content, 1, 320),
                 Comment.author,
                 Comment.reply_status)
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
        _item("comment", comment_id, content,
              f"{author or 'Unknown author'} · {reply_status}",
              "/comments", status=reply_status)
        for comment_id, content, author, reply_status in comments
    ]

    return {"query": q, "groups": groups,
            "total": sum(len(v) for v in groups.values())}
