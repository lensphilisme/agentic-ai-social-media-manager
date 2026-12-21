"""Wave 4 service layer: template styles/preferences, ideas board, weekly report.

Pure-ish helpers + DB functions; routes in ``backend/api/routes/templates.py``,
``ideas.py`` and ``analytics.py`` stay thin. Ownership is always explicit
(``user_id`` filter) on top of the tenant-scoped session.
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session, load_only

from backend.media_engine.providers.phase2_templates import TEMPLATES
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.wave4 import ContentIdea, TemplatePreference, UserTemplateStyle

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
WATERMARK_POSITIONS = ("bottom-right", "bottom-left", "bottom-center", "top-right", "top-left")
IDEA_SOURCE_TYPES = ("text", "link", "voice_note", "rss", "viral")
IDEA_STATUSES = ("active", "archived", "converted")


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    aware = _aware(value)
    return aware.isoformat() if aware else None


# ---------------------------------------------------------------------------
# Template styles
# ---------------------------------------------------------------------------

def style_picker_id(style: UserTemplateStyle) -> str:
    return f"user_style:{style.id}:{style.base_template_id}"


def parse_user_style_id(template_id: str) -> tuple[int, str] | None:
    """``user_style:<id>:<base>`` -> (id, base); None for anything else."""
    parts = str(template_id or "").split(":", 2)
    if len(parts) != 3 or parts[0] != "user_style" or not parts[1].isdigit():
        return None
    if parts[2] not in TEMPLATES:
        return None
    return int(parts[1]), parts[2]


def validate_style(raw: dict | None) -> dict:
    """Validate/normalise style overrides; raises ValueError with a plain message."""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ValueError("Style must be an object of colour/watermark settings.")
    out: dict = {}
    for key in ("background", "text_color", "accent"):
        value = raw.get(key) or (raw.get("text") if key == "text_color" else None)
        if value in (None, ""):
            continue
        value = str(value).strip()
        if not _HEX.match(value):
            raise ValueError(f"{key.replace('_', ' ')} must be a hex colour like #0B0F0E.")
        out[key] = value.upper()
    if raw.get("watermark_text") not in (None, ""):
        out["watermark_text"] = str(raw["watermark_text"]).strip()[:80]
    if raw.get("watermark_enabled") is not None:
        # Strict bool (wave 12): bool(1)/bool("false") both meant True.
        if not isinstance(raw["watermark_enabled"], bool):
            raise ValueError("watermark_enabled must be true or false.")
        out["watermark_enabled"] = raw["watermark_enabled"]
    if raw.get("watermark_position") not in (None, ""):
        pos = str(raw["watermark_position"]).strip()
        if pos not in WATERMARK_POSITIONS:
            raise ValueError("Watermark position must be one of: " + ", ".join(WATERMARK_POSITIONS) + ".")
        out["watermark_position"] = pos
    if raw.get("preview_text") not in (None, ""):
        out["preview_text"] = str(raw["preview_text"]).strip()[:500]
    unknown = set(raw) - {"background", "text", "text_color", "accent", "watermark_text",
                          "watermark_enabled", "watermark_position", "preview_text"}
    if unknown:
        raise ValueError(f"Unknown style setting(s): {', '.join(sorted(unknown))}.")
    return out


def registry_allows_user_style(base_template_id: str) -> bool:
    """Only the phase2 registry renders per-style colours/watermark."""
    return base_template_id in TEMPLATES


def default_style_for(base_template_id: str) -> dict:
    spec = TEMPLATES[base_template_id]
    palette = spec.get("palette") or {}
    return validate_style({
        "background": palette.get("background"),
        "text_color": palette.get("text"),
        "accent": palette.get("accent"),
        "preview_text": spec.get("preview_text"),
    })


def style_public(style: UserTemplateStyle) -> dict:
    spec = TEMPLATES.get(style.base_template_id) or {}
    return {
        "id": style.id,
        "picker_id": style_picker_id(style),
        "name": style.name,
        "base_template_id": style.base_template_id,
        "base_name": spec.get("name", style.base_template_id),
        "form": spec.get("form"),
        "style": dict(style.style or {}),
        "preview_path": f"/templates/styles/{style.id}/preview",
        "created_at": _iso(style.created_at),
        "updated_at": _iso(style.updated_at),
    }


def _unique_style_name(db: Session, user_id: int, wanted: str) -> str:
    wanted = (wanted or "").strip()[:80] or "My style"
    existing = {s.name.lower() for s in db.query(UserTemplateStyle)
                .filter(UserTemplateStyle.user_id == user_id).all()}
    if wanted.lower() not in existing:
        return wanted
    for n in range(2, 100):
        candidate = f"{wanted[:76]} {n}"
        if candidate.lower() not in existing:
            return candidate
    raise ValueError("Too many styles with that name — pick a different name.")


def create_style(db: Session, *, user_id: int, name: str, base_template_id: str,
                 style: dict | None) -> UserTemplateStyle:
    if not registry_allows_user_style(base_template_id):
        raise ValueError(
            "User styles can only be saved from quote/story/carousel templates "
            "(the registry that renders custom colours). Video, motion and legacy "
            "templates keep their built-in look.")
    row = UserTemplateStyle(
        user_id=user_id,
        name=_unique_style_name(db, user_id, name),
        base_template_id=base_template_id,
        style=validate_style(style) or default_style_for(base_template_id),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def duplicate_style(db: Session, *, user_id: int, base_template_id: str | None = None,
                    style_id: int | None = None, name: str | None = None) -> UserTemplateStyle:
    """Duplicate a built-in template's look, or one of the user's own styles."""
    if style_id is not None:
        source = owned_style(db, user_id=user_id, style_id=style_id)
        if source is None:
            raise LookupError("Style not found")
        return create_style(db, user_id=user_id, name=name or f"{source.name} copy",
                            base_template_id=source.base_template_id, style=dict(source.style or {}))
    if not base_template_id or not registry_allows_user_style(base_template_id):
        raise ValueError(
            "Only quote/story/carousel templates can be duplicated into a user style.")
    spec = TEMPLATES[base_template_id]
    return create_style(db, user_id=user_id, name=name or f"{spec['name']} copy",
                        base_template_id=base_template_id, style=default_style_for(base_template_id))


def owned_style(db: Session, *, user_id: int, style_id: int) -> UserTemplateStyle | None:
    return (db.query(UserTemplateStyle)
            .filter(UserTemplateStyle.id == style_id, UserTemplateStyle.user_id == user_id)
            .first())


def list_styles(db: Session, *, user_id: int) -> list[UserTemplateStyle]:
    return (db.query(UserTemplateStyle).filter(UserTemplateStyle.user_id == user_id)
            .order_by(UserTemplateStyle.updated_at.desc(), UserTemplateStyle.id.desc()).all())


def render_kwargs_for_style(style: UserTemplateStyle) -> dict:
    data = validate_style(dict(style.style or {}))
    kwargs = {k: data[k] for k in ("background", "text_color", "accent") if k in data}
    if "watermark_text" in data:
        kwargs["watermark_text"] = data["watermark_text"]
    if "watermark_enabled" in data:
        kwargs["watermark_enabled"] = data["watermark_enabled"]
    if "watermark_position" in data:
        kwargs["watermark_position"] = data["watermark_position"]
    return kwargs


def resolve_render_style(db: Session, *, user_id: int, template_id: str) -> tuple[str, dict]:
    """(base_template_id, colour kwargs) for a picker id at render time.

    A user_style id owned by someone else resolves to its base template
    with no colours — never another tenant's look, never a crash.
    """
    parsed = parse_user_style_id(template_id)
    if parsed is None:
        return template_id, {}
    style_id, base = parsed
    row = owned_style(db, user_id=user_id, style_id=style_id)
    if row is None or row.base_template_id != base:
        return base, {}
    return base, render_kwargs_for_style(row)


# ---------------------------------------------------------------------------
# Favourites / recently used
# ---------------------------------------------------------------------------

def preferences_public(db: Session, *, user_id: int) -> dict:
    rows = (db.query(TemplatePreference).filter(TemplatePreference.user_id == user_id).all())
    favorites = [r.template_key for r in rows if r.is_favorite]
    recent = sorted((r for r in rows if r.last_used_at is not None),
                    key=lambda r: _aware(r.last_used_at), reverse=True)[:12]
    return {
        "favorites": favorites,
        "recent": [{"template_key": r.template_key, "use_count": r.use_count,
                    "last_used_at": _iso(r.last_used_at)} for r in recent],
    }


def set_preference(db: Session, *, user_id: int, template_key: str,
                   favorite: bool | None = None, used: bool = False) -> TemplatePreference:
    key = str(template_key or "").strip()[:192]
    if not key:
        raise ValueError("template_key is required.")
    # Favourites/recents may reference any picker family, but a user_style
    # key must be the caller's own style.
    parsed = parse_user_style_id(key)
    if key.startswith("user_style:") and (parsed is None or owned_style(db, user_id=user_id, style_id=parsed[0]) is None):
        raise LookupError("Style not found")
    row = (db.query(TemplatePreference)
           .filter(TemplatePreference.user_id == user_id,
                   TemplatePreference.template_key == key).first())
    if row is None:
        row = TemplatePreference(user_id=user_id, template_key=key)
        db.add(row)
    if favorite is not None:
        row.is_favorite = bool(favorite)
    if used:
        row.use_count = int(row.use_count or 0) + 1
        row.last_used_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Content ideas board
# ---------------------------------------------------------------------------

def _clean_tags(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = re.split(r"[,\n]", raw)
    out: list[str] = []
    for tag in raw:
        tag = str(tag).strip().lstrip("#")[:48]
        if tag and tag.lower() not in {t.lower() for t in out}:
            out.append(tag)
    return out[:12]


def _clean_url(value: str | None) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Link must be a full http(s) URL.")
    return value[:2000]


def idea_public(idea: ContentIdea) -> dict:
    return {
        "id": idea.id, "agent_id": idea.agent_id, "title": idea.title,
        "body": idea.body or "", "source_type": idea.source_type,
        "source_url": idea.source_url, "transcript": idea.transcript or "",
        "tags": list(idea.tags or []), "niche": idea.niche or "",
        "status": idea.status, "converted_kind": idea.converted_kind,
        "converted_id": idea.converted_id,
        "archived_at": _iso(idea.archived_at),
        "created_at": _iso(idea.created_at), "updated_at": _iso(idea.updated_at),
    }


def owned_agent(db: Session, *, user_id: int, agent_id: int) -> Agent | None:
    return db.query(Agent).filter(Agent.id == agent_id, Agent.user_id == user_id).first()


def create_idea(db: Session, *, user_id: int, title: str, body: str = "",
                source_type: str = "text", source_url: str | None = None,
                transcript: str = "", tags=None, niche: str = "",
                agent_id: int | None = None) -> ContentIdea:
    title = (title or "").strip()
    if not title:
        # Link/voice captures may arrive title-less: derive, never invent content.
        title = (body or transcript or source_url or "").strip().splitlines()[0][:120] if (body or transcript or source_url) else ""
    if not title:
        raise ValueError("Give the idea a title, text, link, or transcript.")
    if source_type not in IDEA_SOURCE_TYPES:
        raise ValueError("source_type must be one of: " + ", ".join(IDEA_SOURCE_TYPES) + ".")
    url = _clean_url(source_url)
    if source_type == "link" and not url:
        raise ValueError("A link idea needs its URL.")
    if agent_id is not None and owned_agent(db, user_id=user_id, agent_id=agent_id) is None:
        raise LookupError("Agent not found")
    row = ContentIdea(
        user_id=user_id, agent_id=agent_id, title=title[:300],
        body=(body or "").strip()[:10000], source_type=source_type, source_url=url,
        transcript=(transcript or "").strip()[:20000], tags=_clean_tags(tags),
        niche=(niche or "").strip()[:128], status="active")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def owned_idea(db: Session, *, user_id: int, idea_id: int) -> ContentIdea | None:
    return (db.query(ContentIdea)
            .filter(ContentIdea.id == idea_id, ContentIdea.user_id == user_id).first())


def list_ideas(db: Session, *, user_id: int, status: str = "active",
               tag: str = "", niche: str = "", q: str = "", limit: int = 100) -> list[ContentIdea]:
    query = db.query(ContentIdea).filter(ContentIdea.user_id == user_id)
    if status and status != "all":
        if status not in IDEA_STATUSES:
            raise ValueError("status must be active, archived, converted, or all.")
        query = query.filter(ContentIdea.status == status)
    rows = query.order_by(ContentIdea.updated_at.desc(), ContentIdea.id.desc()).limit(500).all()
    if tag:
        rows = [r for r in rows if tag.lower() in {t.lower() for t in (r.tags or [])}]
    if niche:
        rows = [r for r in rows if (r.niche or "").lower() == niche.lower()]
    if q:
        needle = q.lower()
        rows = [r for r in rows if needle in " ".join(
            [r.title or "", r.body or "", r.transcript or "", r.niche or "",
             " ".join(r.tags or [])]).lower()]
    return rows[:max(1, min(int(limit), 200))]


def update_idea(db: Session, *, user_id: int, idea: ContentIdea, fields: dict) -> ContentIdea:
    if "agent_id" in fields and fields["agent_id"] is not None:
        if owned_agent(db, user_id=user_id, agent_id=int(fields["agent_id"])) is None:
            raise LookupError("Agent not found")
    for key in ("title", "body", "transcript", "niche"):
        if key in fields and fields[key] is not None:
            value = str(fields[key]).strip()
            if key == "title" and not value:
                raise ValueError("Title cannot be empty.")
            setattr(idea, key, value[:300 if key == "title" else 20000])
    if "tags" in fields and fields["tags"] is not None:
        idea.tags = _clean_tags(fields["tags"])
    if "source_url" in fields:
        idea.source_url = _clean_url(fields["source_url"])
    if "agent_id" in fields:
        idea.agent_id = fields["agent_id"]
    if "status" in fields and fields["status"] is not None:
        status = str(fields["status"])
        if status not in ("active", "archived"):
            raise ValueError("Status can be set to active or archived here; converting sets converted.")
        idea.status = status
        idea.archived_at = datetime.now(timezone.utc) if status == "archived" else None
    db.commit()
    db.refresh(idea)
    return idea


def _idea_text(idea: ContentIdea) -> str:
    parts = [idea.title.strip()]
    body = (idea.body or idea.transcript or "").strip()
    if body and body.lower() != idea.title.strip().lower():
        parts.append(body)
    if idea.source_url:
        parts.append(idea.source_url)
    if idea.tags:
        parts.append(" ".join(f"#{t.replace(' ', '')}" for t in idea.tags))
    return "\n\n".join(parts)[:10000]


def _carousel_slides(idea: ContentIdea) -> list[dict]:
    source = (idea.body or idea.transcript or "").strip()
    chunks = [c.strip(" -*•\t") for c in re.split(r"\n\s*\n|\n(?=[-*•])", source) if c.strip()]
    if len(chunks) < 2:
        chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+", source) if len(c.strip()) > 12]
    slides = [{"role": "cover", "heading": idea.title[:120], "body": ""}]
    for chunk in chunks[:6]:
        heading, _, rest = chunk.partition(":")
        if rest and len(heading) <= 80:
            slides.append({"role": "body", "heading": heading.strip(), "body": rest.strip()[:500]})
        else:
            slides.append({"role": "body", "heading": chunk[:80], "body": chunk[80:580].strip()})
    if len(slides) == 1:
        slides.append({"role": "body", "heading": idea.title[:80],
                       "body": "Add the key points here before publishing."})
    slides.append({"role": "end", "heading": "Save this for later.", "body": ""})
    return slides


def convert_idea(db: Session, *, user_id: int, idea: ContentIdea, kind: str,
                 agent_id: int | None = None) -> dict:
    """Convert to a draft post, carousel draft, or topic. Marks the idea converted."""
    if kind not in ("draft_post", "carousel", "topic"):
        raise ValueError("kind must be draft_post, carousel, or topic.")
    target_agent_id = agent_id if agent_id is not None else idea.agent_id
    if target_agent_id is None:
        raise ValueError("Pick an agent to convert this idea for.")
    agent = owned_agent(db, user_id=user_id, agent_id=int(target_agent_id))
    if agent is None:
        raise LookupError("Agent not found")

    if kind == "topic":
        title = idea.title.strip()
        brief = _idea_text(idea)
        topic_title = title if len(brief) <= len(title) + 2 else f"{title} — {brief[len(title):].strip()[:400]}"
        topic = Topic(agent_id=agent.id, source_id=None, title=topic_title[:1000],
                      url=idea.source_url, status="new")
        db.add(topic)
        db.flush()
        converted_id, href = topic.id, "/topics"
        result = {"topic": {"id": topic.id, "agent_id": agent.id, "title": topic.title,
                            "url": topic.url, "status": topic.status}}
    else:
        page = db.query(Page).filter(Page.id == agent.page_id, Page.user_id == user_id).first()
        if page is None:
            raise LookupError("Agent's page not found")
        from backend.manual.service import create_posts_for_pages

        if kind == "carousel":
            slides = _carousel_slides(idea)
            content_json = {"kind": "carousel", "topic": idea.title[:300], "style": "general",
                            "keyword": None, "hook_formula": "numbered",
                            "caption": _idea_text(idea), "slides": slides,
                            "source_idea_id": idea.id, "needs_render": True}
            posts = create_posts_for_pages(
                db, agent=agent, pages=[page], content=_idea_text(idea),
                content_type="carousel", content_json=content_json)
            result = {"post_id": posts[0].id, "slides": slides,
                      "note": "Carousel draft saved in Studio — open it there to render slides and publish."}
        else:
            posts = create_posts_for_pages(
                db, agent=agent, pages=[page], content=_idea_text(idea),
                content_type="text_post",
                content_json={"kind": "idea_draft", "source_idea_id": idea.id,
                              "source_type": idea.source_type, "source_url": idea.source_url})
            result = {"post_id": posts[0].id,
                      "note": "Draft post saved in Studio — review it before publishing."}
        converted_id, href = posts[0].id, "/studio"

    idea.status = "converted"
    idea.converted_kind = kind
    idea.converted_id = converted_id
    idea.agent_id = agent.id
    db.commit()
    db.refresh(idea)
    return {"ok": True, "kind": kind, "converted_id": converted_id, "href": href,
            "idea": idea_public(idea), **result}


# ---------------------------------------------------------------------------
# Weekly report (in-app only; no email)
# ---------------------------------------------------------------------------

def _zone(name: str | None):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def _count(value) -> int:
    """Measured count from a possibly legacy row: NULL/bool/negative/
    non-numeric are not measurements and read as 0 (wave 86 — the
    weekly report summed raw int() values, so a legacy -4 dragged a
    total down and a NULL crashed it, unlike every queries.py path)."""
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def week_window(*, timezone_name: str | None, week_start: str | None = None,
                now: datetime | None = None) -> tuple[datetime, datetime, object]:
    """[Monday 00:00 local, next Monday) as aware UTC, plus the zone."""
    zone = _zone(timezone_name)
    try:
        if week_start:
            day = datetime.strptime(week_start.strip()[:10], "%Y-%m-%d").date()
            monday = day - timedelta(days=day.weekday())
        else:
            local_now = (_aware(now) or datetime.now(timezone.utc)).astimezone(zone)
            monday = local_now.date() - timedelta(days=local_now.weekday())
        start_local = datetime.combine(monday, time.min, tzinfo=zone)
        end_local = start_local + timedelta(days=7)
        return (start_local.astimezone(timezone.utc),
                end_local.astimezone(timezone.utc), zone)
    except (ValueError, OverflowError):
        # Wave 109: week_start=9999-12-31 (next Monday unrepresentable)
        # or 0001-01-01 in a UTC+ zone overflowed instead of raising
        # the ValueError the route turns into a clean 400.
        raise ValueError("week_start must look like 2026-12-14.") from None


def _instagram_block(db: Session, published: list, *, before: datetime) -> dict:
    """Real Instagram numbers only from stored snapshots taken before the
    week ends (latest per post); no snapshot -> the unmeasured block with
    no numeric engagement fields, never zeros. See instagram_insights."""
    from backend.analytics.instagram_insights import summarize_snapshots
    from backend.models.instagram_metric import InstagramMetric

    crossposted = [p for p in published
                   if getattr(p, "instagram_media_id", None)
                   and (getattr(p, "instagram_status", None) in (None, "published"))]
    latest: dict[int, InstagramMetric] = {}
    if crossposted:
        # Wave 44: latest snapshot per post in SQL (window), not every
        # historical snapshot transferred and deduped in Python.
        ranked = (
            select(InstagramMetric.id.label("id"),
                   func.row_number().over(
                       partition_by=InstagramMetric.post_id,
                       order_by=(InstagramMetric.timestamp.desc(),
                                 InstagramMetric.id.desc()),
                   ).label("rn"))
            .where(InstagramMetric.post_id.in_([p.id for p in crossposted]),
                   InstagramMetric.timestamp < before)
            .subquery()
        )
        rows = (db.query(InstagramMetric)
                .join(ranked, ranked.c.id == InstagramMetric.id)
                .filter(ranked.c.rn == 1)
                .all())
        latest = {int(row.post_id): row for row in rows}
    return summarize_snapshots(crossposted=len(crossposted),
                               latest_rows=list(latest.values()))


def weekly_report(db: Session, *, user_id: int, timezone_name: str | None = "UTC",
                  week_start: str | None = None, agent_id: int | None = None,
                  page_id: int | None = None, now: datetime | None = None) -> dict:
    if agent_id is not None and owned_agent(db, user_id=user_id, agent_id=agent_id) is None:
        raise LookupError("Agent not found")
    if page_id is not None and db.query(Page).filter(
            Page.id == page_id, Page.user_id == user_id).first() is None:
        raise LookupError("Page not found")
    start, end, zone = week_window(timezone_name=timezone_name, week_start=week_start, now=now)
    try:
        next_end = end + timedelta(days=7)
    except OverflowError:
        # Wave 109: a week ending in the last days of 9999 has no
        # representable next-week bound; clamp so the queue query
        # still covers everything that can exist.
        next_end = datetime.max.replace(tzinfo=timezone.utc)

    def scoped(query):
        query = query.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == user_id)
        if agent_id is not None:
            query = query.filter(Post.agent_id == agent_id)
        if page_id is not None:
            query = query.filter(Post.page_id == page_id)
        return query

    # Fetch one past the cap so truncation is disclosed, never silent:
    # totals over a capped set must not read as complete-week totals.
    # Wave 44: column-only — the report needs ids/times/snippet/IG
    # state, never content_json/media_urls for up to 1,000 rows.
    published_rows = (scoped(db.query(Post).options(load_only(
                     Post.id, Post.agent_id, Post.page_id, Post.content,
                     Post.content_type, Post.published_time,
                     Post.instagram_media_id, Post.instagram_status)))
                 .filter(Post.post_status == "published", Post.published_time.isnot(None),
                         Post.published_time >= start, Post.published_time < end)
                 .order_by(Post.published_time.asc()).limit(1001).all())
    posts_truncated = len(published_rows) > 1000
    published = published_rows[:1000]
    latest: dict[int, Analytics] = {}
    if published:
        # Wave 44: latest snapshot per post in SQL; the collector
        # writes one row per tick, so history grew without bound.
        ranked = (
            select(Analytics.id.label("id"),
                   func.row_number().over(
                       partition_by=Analytics.post_id,
                       order_by=(Analytics.timestamp.desc(), Analytics.id.desc()),
                   ).label("rn"))
            # Wave 86: as-of week end, exactly like the Instagram block
            # and follower samples. Unbounded, a past week's report
            # silently rewrote itself with snapshots taken weeks later
            # (probe: in-week likes=10 reported as 999 after a later
            # snapshot), so the same week never reported the same
            # numbers twice.
            .where(Analytics.post_id.in_([p.id for p in published]),
                   Analytics.timestamp < end)
            .subquery()
        )
        rows = (db.query(Analytics)
                .join(ranked, ranked.c.id == Analytics.id)
                .filter(ranked.c.rn == 1)
                .all())
        latest = {int(row.post_id): row for row in rows}

    def metrics(post: Post) -> dict:
        row = latest.get(post.id)
        if row is None:
            # Unmeasured: zeros are shape only, labelled measured=False.
            # The post's stored engagement_points is NOT used — without a
            # snapshot it is a stale/default value, not a measurement.
            return {"likes": 0, "comments": 0, "shares": 0, "impressions": 0,
                    "engagement_points": 0, "measured": False}
        return {"likes": _count(row.likes), "comments": _count(row.comments),
                "shares": _count(row.shares), "impressions": _count(row.impressions),
                "engagement_points": _count(row.engagement_points), "measured": True}

    # Totals and the top post come from measured posts only, so the
    # average's numerator and denominator describe the same posts.
    measured_posts = [p for p in published if p.id in latest]
    totals = {k: sum(metrics(p)[k] for p in measured_posts)
              for k in ("likes", "comments", "shares", "impressions", "engagement_points")}
    measured = len(measured_posts)
    ranked = sorted(measured_posts, key=lambda p: (metrics(p)["engagement_points"],
                                                   _aware(p.published_time) or start), reverse=True)
    top_post = None
    if ranked:
        post = ranked[0]
        names = db.query(
            select(Agent.name).where(Agent.id == post.agent_id).scalar_subquery(),
            select(Page.page_name).where(Page.id == post.page_id).scalar_subquery(),
        ).first()
        snippet = " ".join((post.content or "").split())[:200]
        top_post = {"post_id": post.id, "snippet": snippet, "content_type": post.content_type,
                    "agent_name": names[0] if names else None,
                    "page_name": names[1] if names else None,
                    "published_time": _iso(post.published_time), **metrics(post)}

    # Follower delta per owned page: last sample before week end minus last
    # sample before week start. No baseline -> delta None (honest, not 0).
    pages_query = (db.query(Page.id, Page.page_name, Page.platform)
                   .filter(Page.user_id == user_id))
    if page_id is not None:
        pages_query = pages_query.filter(Page.id == page_id)
    follower_pages = []
    page_rows = pages_query.order_by(Page.id).limit(51).all()
    pages_truncated = len(page_rows) > 50
    page_rows = page_rows[:50]
    # Wave 44: was 2 sample queries per Page (<=100). Two window
    # queries total: latest sample before week end, latest before
    # week start, per Page.
    def _latest_samples(before: datetime) -> dict[int, PageMetric]:
        if not page_rows:
            return {}
        ranked = (
            select(PageMetric.id.label("id"),
                   func.row_number().over(
                       partition_by=PageMetric.page_id,
                       order_by=(PageMetric.timestamp.desc(),
                                 PageMetric.id.desc()),
                   ).label("rn"))
            .where(PageMetric.page_id.in_([r.id for r in page_rows]),
                   PageMetric.timestamp < before)
            .subquery()
        )
        rows = (db.query(PageMetric)
                .join(ranked, ranked.c.id == PageMetric.id)
                .filter(ranked.c.rn == 1)
                .all())
        return {int(r.page_id): r for r in rows}

    current_samples = _latest_samples(end)
    baseline_samples = _latest_samples(start)
    for page in page_rows:
        current_row = current_samples.get(int(page.id))
        baseline_row = baseline_samples.get(int(page.id))

        def value(row, field):
            raw = getattr(row, field) if row is not None else None
            # Bool/negative legacy counts are malformed, not a level
            # (wave 86: they produced a follower delta from garbage).
            if raw is None or isinstance(raw, bool):
                return None
            try:
                raw = int(raw)
            except (TypeError, ValueError):
                return None
            return raw if raw >= 0 else None

        # Same field on both sides (followers preferred, else fans) —
        # never followers-now minus fans-then.
        field = ("followers_count"
                 if value(current_row, "followers_count") is not None
                 and value(baseline_row, "followers_count") is not None
                 else "fan_count")
        current, baseline = value(current_row, field), value(baseline_row, field)
        # A delta needs a sample taken during the week that is newer than
        # the baseline. One pre-week sample alone is not a 0 change.
        current_at = _aware(current_row.timestamp) if current_row is not None else None
        baseline_at = _aware(baseline_row.timestamp) if baseline_row is not None else None
        if current is None:
            delta, delta_reason = None, "no follower sample yet"
        elif baseline is None or baseline_at is None:
            delta, delta_reason = None, "no baseline sample before this week"
        elif current_at is None or current_at < start or current_at <= baseline_at:
            delta, delta_reason = None, "no follower sample taken during this week"
        else:
            delta, delta_reason = current - baseline, None
        follower_pages.append({
            "page_id": page.id, "page_name": page.page_name, "platform": page.platform,
            "followers": current, "delta": delta, "delta_reason": delta_reason,
            "metric": field,
            "sampled_at": _iso(current_row.timestamp) if current_row is not None else None,
            "baseline_at": _iso(baseline_row.timestamp) if baseline_row is not None else None,
        })
    deltas = [p["delta"] for p in follower_pages if p["delta"] is not None]

    # Wave 44: names joined + column-only (was db.get(Agent)+db.get(Page)
    # per queued post, full Post rows incl. content_json).
    queue = (scoped(db.query(Post.id, Post.content_type, Post.content,
                             Post.scheduled_time, Agent.name, Page.page_name)
                    .outerjoin(Page, Page.id == Post.page_id))
             .filter(Post.post_status.in_(("scheduled", "queued")),
                     Post.scheduled_time.isnot(None),
                     Post.scheduled_time >= end, Post.scheduled_time < next_end)
             .order_by(Post.scheduled_time.asc()).limit(100).all())
    queue_items = [{
        "post_id": post_id, "content_type": content_type,
        "snippet": " ".join((content or "").split())[:140],
        "scheduled_time": _iso(scheduled_time),
        "agent_name": agent_name,
        "page_name": page_name,
    } for post_id, content_type, content, scheduled_time, agent_name, page_name in queue]
    # Wave 86: next_week_scheduled was len(queue_items), so a queue
    # over the 100-item display cap silently reported "100 scheduled"
    # as the true total. Count for real; flag the truncated list.
    queue_total = (scoped(db.query(Post))
                   .filter(Post.post_status.in_(("scheduled", "queued")),
                           Post.scheduled_time.isnot(None),
                           Post.scheduled_time >= end,
                           Post.scheduled_time < next_end)
                   .count())
    drafts = (scoped(db.query(Post)).filter(Post.post_status == "draft").count())

    local_start, local_end = start.astimezone(zone), (end - timedelta(days=1)).astimezone(zone)
    report = {
        "week_start": local_start.date().isoformat(),
        "week_end": local_end.date().isoformat(),
        "timezone": str(timezone_name or "UTC"),
        "posts_published": len(published),
        "posts_measured": measured,
        "engagement": totals,
        "avg_engagement_points": (totals["engagement_points"] / measured) if measured else None,
        "top_post": top_post,
        "followers": {"pages": follower_pages,
                      "pages_measured": len(deltas),
                      "total_delta": sum(deltas) if deltas else None},
        # Instagram: real totals only for posts with a stored insights
        # snapshot (permission granted + collector ran); otherwise the
        # unmeasured block — labelled, never zero-filled.
        "instagram": _instagram_block(db, published, before=end),
        "next_week_queue": queue_items,
        "next_week_scheduled": queue_total,
        "queue_truncated": queue_total > len(queue_items),
        "drafts_waiting": drafts,
        "posts_truncated": posts_truncated,
        "pages_truncated": pages_truncated,
    }
    report["copy_text"] = weekly_copy_text(report)
    return report


def weekly_copy_text(report: dict) -> str:
    eng = report["engagement"]
    lines = [
        f"Weekly report — {report['week_start']} to {report['week_end']} ({report['timezone']})",
        f"Posts published: {report['posts_published']} ({report['posts_measured']} measured)",
        (f"Engagement (measured posts only): {eng['likes']} likes · {eng['comments']} comments · "
         f"{eng['shares']} shares · {eng['impressions']} impressions · "
         f"{eng['engagement_points']} points")
        if report["posts_measured"] else
        "Engagement: not measured yet for this week's posts — no numbers to report.",
    ]
    top = report.get("top_post")
    if top:
        lines.append(f"Top post: {top['snippet']} ({top['engagement_points']} points)")
    elif report["posts_published"]:
        lines.append("Top post: none measured yet, so no top post is claimed.")
    else:
        lines.append("Top post: none published this week.")
    ig = report.get("instagram") or {}
    if ig.get("posts_crossposted") and ig.get("measured"):
        totals = ig.get("totals") or {}
        covered = ig.get("totals_measured_posts") or {}
        parts = [f"{totals[m]} {m}" for m in ("reach", "likes", "comments", "shares", "saved")
                 if totals.get(m) is not None]
        lines.append(
            f"Instagram: {ig['posts_crossposted']} post(s) cross-posted, "
            f"{ig.get('posts_measured', 0)} measured"
            + (f" — {' · '.join(parts)} (measured posts only)" if parts
               else " — Meta returned no metric values for them")
            + (f"; the other {ig['posts_crossposted'] - ig['posts_measured']} "
               "remain unmeasured (needs the instagram_manage_insights permission)."
               if ig.get("posts_measured", 0) < ig["posts_crossposted"] else "."))
    elif ig.get("posts_crossposted"):
        lines.append(
            f"Instagram: {ig['posts_crossposted']} post(s) cross-posted; Instagram "
            "engagement is not measured yet (needs the instagram_manage_insights "
            "permission, Meta App Review), so no Instagram numbers are reported.")
    delta = report["followers"]["total_delta"]
    lines.append(f"Followers: {'+' if delta and delta > 0 else ''}{delta} this week"
                 if delta is not None else "Followers: no baseline sample yet, so no delta to report.")
    if report.get("posts_truncated") or report.get("pages_truncated"):
        lines.append("Note: totals cover the first 1,000 published posts / 50 Pages only (report cap reached).")
    lines.append(f"Next week: {report['next_week_scheduled']} scheduled, "
                 f"{report['drafts_waiting']} draft(s) waiting.")
    if report.get("queue_truncated"):
        lines.append(f"Note: only the first {len(report['next_week_queue'])} "
                     "scheduled post(s) are listed below.")
    for item in report["next_week_queue"][:10]:
        when = (item["scheduled_time"] or "")[:16].replace("T", " ")
        lines.append(f"- {when} UTC · {item['snippet']}")
    return "\n".join(lines)
