"""Wave 3D workspace features: hashtag/SEO suggestions, the viral-bank
browser, onboarding progress, and export/import.

Ownership rule for everything here: callers pass the signed-in user and
every query is filtered to that user (the tenant-scoped session in
``backend/security/tenant.py`` is the second line of defence). Exports
never include page access tokens or AI keys; imports never create pages
or restore tokens, and imported agents always start paused.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.models.user_workspace import CaptionStylePreset, OnboardingState

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
VIRAL_BANK_PATH = REPO_ROOT / "data" / "viral-bank" / "bank.json"

# ---------------------------------------------------------------------------
# Hashtag / SEO suggestions
# ---------------------------------------------------------------------------

#: Suggested hashtag counts per platform (this app's guidance, shown in the
#: Studio caption editor) plus the caption character limit that matters
#: when inserting tags. ``ideal`` is the count the UI nudges toward.
PLATFORM_GUIDANCE: dict[str, dict] = {
    "facebook": {
        "label": "Facebook", "min_hashtags": 2, "ideal_hashtags": 3,
        "max_hashtags": 5, "caption_limit": 63206,
        "note": "2–5 focused hashtags work best on Facebook; more reads as spam.",
    },
    "instagram": {
        "label": "Instagram", "min_hashtags": 5, "ideal_hashtags": 8,
        "max_hashtags": 15, "caption_limit": 2200,
        "note": "5–15 specific hashtags on Instagram; mix niche and topic tags.",
    },
    "tiktok": {
        "label": "TikTok", "min_hashtags": 3, "ideal_hashtags": 5,
        "max_hashtags": 6, "caption_limit": 2200,
        "note": "3–6 hashtags on TikTok, led by the search phrase viewers type.",
    },
    "x": {
        "label": "X", "min_hashtags": 1, "ideal_hashtags": 2,
        "max_hashtags": 2, "caption_limit": 280,
        "note": "1–2 hashtags on X; every character counts toward 280.",
    },
    "youtube": {
        "label": "YouTube", "min_hashtags": 3, "ideal_hashtags": 4,
        "max_hashtags": 5, "caption_limit": 5000,
        "note": "3–5 hashtags in the YouTube description; put search phrases in the title.",
    },
    "linkedin": {
        "label": "LinkedIn", "min_hashtags": 3, "ideal_hashtags": 4,
        "max_hashtags": 5, "caption_limit": 3000,
        "note": "3–5 professional hashtags on LinkedIn.",
    },
    "threads": {
        "label": "Threads", "min_hashtags": 1, "ideal_hashtags": 2,
        "max_hashtags": 3, "caption_limit": 500,
        "note": "1–3 hashtags on Threads; one clear topic tag is often enough.",
    },
}

_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "than", "that",
    "this", "these", "those", "with", "without", "from", "into", "onto",
    "for", "of", "on", "in", "at", "to", "by", "is", "are", "was", "were",
    "be", "been", "it", "its", "you", "your", "yours", "we", "our", "i",
    "my", "me", "how", "why", "what", "when", "where", "who", "will",
    "can", "could", "should", "would", "not", "no", "yes", "so", "as",
    "do", "does", "did", "have", "has", "had", "get", "got", "one",
    "all", "any", "more", "most", "very", "just", "about", "over",
    "after", "before", "out", "up", "down", "off", "again", "here",
    "there", "them", "they", "their", "he", "she", "his", "her", "him",
}

_TAG_RE = re.compile(r"#([\w]+)", re.UNICODE)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9']+")


def normalise_tag(raw: object) -> str | None:
    """One clean ``#CamelCase`` hashtag, or None when nothing usable."""
    text = str(raw or "").strip().lstrip("#")
    words = _WORD_RE.findall(text.replace("_", " ").replace("-", " "))
    if not words:
        return None
    tag = "".join(w[:1].upper() + w[1:] for w in words)
    tag = re.sub(r"[^A-Za-z0-9]", "", tag)
    if len(tag) < 2 or len(tag) > 50:
        return None
    return f"#{tag}"


def caption_hashtags(caption: str) -> list[str]:
    return [f"#{m}" for m in _TAG_RE.findall(caption or "")]


def _keywords(text: str, *, limit: int = 12) -> list[str]:
    counts: Counter[str] = Counter()
    for word in _WORD_RE.findall((text or "").lower()):
        word = word.strip("'")
        if len(word) >= 3 and word not in _STOPWORDS:
            counts[word] += 1
    return [w for w, _ in counts.most_common(limit)]


def _seo_phrases(caption: str, niche_name: str, *, limit: int = 6) -> list[str]:
    """Search-style phrases from the caption's keyword bigrams + niche."""
    words = [w for w in _WORD_RE.findall((caption or "").lower())
             if len(w) >= 3 and w not in _STOPWORDS]
    phrases: list[str] = []
    seen: set[str] = set()
    for a, b in zip(words, words[1:]):
        phrase = f"{a} {b}"
        if phrase not in seen:
            seen.add(phrase)
            phrases.append(phrase)
    if niche_name:
        for phrase in (niche_name.lower(), f"{niche_name.lower()} tips"):
            if phrase not in seen:
                phrases.append(phrase)
    return phrases[:limit]


def _niche_context(agent: Agent | None, niche_id: str | None) -> dict:
    """Resolve the niche-bank row for the agent/request, if any."""
    wanted = (niche_id or "").strip().lower()
    if not wanted and agent is not None:
        wanted = (getattr(agent, "niche", "") or "").strip().lower()
    row = None
    if wanted:
        try:
            from backend.niches.bank import get_niche, search_bank

            row = get_niche(wanted)
            if row is None:
                matches = search_bank(wanted)
                row = matches[0] if matches else None
        except Exception:  # bank unavailable -> suggestions still work
            log.exception("niche bank lookup failed")
            row = None
    return {"id": wanted, "row": row}


def _bank_suggestions(agent: Agent | None, niche: dict, caption: str) -> list[dict]:
    """Hashtag candidates from the agent bank, niche bank, and caption."""
    out: list[dict] = []

    def add(raw: object, source: str, why: str) -> None:
        tag = normalise_tag(raw)
        if tag:
            out.append({"tag": tag, "source": source, "why": why})

    if agent is not None:
        for raw in (agent.permanent_hashtags or []):
            add(raw, "agent", "Always used by this agent")
        for raw in (agent.hashtag_bank or []):
            add(raw, "agent-bank", "From this agent's hashtag bank")

    row = niche.get("row")
    if row:
        add(row.get("name"), "niche-bank", f"Your niche: {row.get('name')}")
        add(str(row.get("id") or "").replace("-", " "), "niche-bank", "Niche bank tag")
        for word in _keywords(str(row.get("description") or ""), limit=5):
            add(word, "niche-bank", "From the niche bank description")
        for fmt in (row.get("formats") or [])[:2]:
            add(str(fmt).replace("-", " "), "niche-bank", "Format that fits this niche")
    elif niche.get("id"):
        add(niche["id"].replace("-", " "), "niche", "Your chosen niche")

    for word in _keywords(caption, limit=6):
        add(word, "caption", "Keyword from your caption")
    return out


def _ai_suggestions(agent: Agent, caption: str, platform: str,
                    niche: dict, guidance: dict) -> dict:
    """One AI call for hashtags + SEO phrases. Raises on provider failure."""
    from backend.content_engine.engine import ContentGenerationEngine

    niche_name = ""
    if niche.get("row"):
        niche_name = str(niche["row"].get("name") or "")
    elif niche.get("id"):
        niche_name = niche["id"]
    system = (
        "You suggest social-media hashtags and SEO search phrases. "
        "Reply with JSON only: {\"hashtags\": [\"#Tag\", ...], "
        "\"seo_keywords\": [\"search phrase\", ...], \"tip\": \"one short sentence\"}. "
        "Never claim a tag is trending or invent view counts."
    )
    user = (
        f"Platform: {guidance['label']}. Suggested hashtag count: "
        f"{guidance['min_hashtags']}–{guidance['max_hashtags']}.\n"
        f"Niche: {niche_name or 'not set'}. Agent: {agent.name}. "
        f"Tone: {agent.tone or 'not set'}.\n"
        f"Caption:\n{caption[:1500] or '(no caption yet — suggest from the niche)'}\n"
        "Give up to 12 specific, relevant hashtags (no generic spam like "
        "#viral #fyp unless truly relevant) and up to 6 SEO search phrases "
        "a viewer would type to find this post."
    )
    output = ContentGenerationEngine(user_id=agent.user_id).generate_json(
        agent=agent, system_prompt=system, user_prompt=user,
        # Same caption+niche+platform -> same suggestions; cacheable.
        cache_purpose="hashtag_suggestions",
        # Skill injection: hashtag/SEO guidance governs the call.
        purpose="hashtags")
    return output if isinstance(output, dict) else {}


def suggest_hashtags(*, agent: Agent | None, caption: str, platform: str,
                     niche_id: str | None = None, use_ai: bool = True,
                     limit: int = 18) -> dict:
    """AI + niche-bank hashtag/SEO suggestions for one caption.

    Bank/caption suggestions always return, even with no AI provider
    configured; an AI failure degrades to a plain note, never an error
    that blocks the editor. Tags already in the caption are excluded.
    """
    platform_key = (platform or "facebook").strip().lower()
    if platform_key not in PLATFORM_GUIDANCE:
        raise ValueError(
            f"Unknown platform {platform!r}. Choose one of: "
            + ", ".join(sorted(PLATFORM_GUIDANCE)))
    guidance = PLATFORM_GUIDANCE[platform_key]
    caption = caption or ""
    existing = {t.lower() for t in caption_hashtags(caption)}
    niche = _niche_context(agent, niche_id)
    niche_name = str((niche.get("row") or {}).get("name") or niche.get("id") or "")

    candidates = _bank_suggestions(agent, niche, caption)
    seo = _seo_phrases(caption, niche_name)
    tip = ""
    ai_used = False
    ai_note = None
    if use_ai:
        if agent is None:
            ai_note = "Pick an agent to add AI suggestions; bank suggestions are shown."
        else:
            try:
                ai = _ai_suggestions(agent, caption, platform_key, niche, guidance)
                ai_used = True
                for raw in (ai.get("hashtags") or []):
                    tag = normalise_tag(raw)
                    if tag:
                        candidates.append({"tag": tag, "source": "ai",
                                           "why": "AI suggestion for this caption"})
                for raw in (ai.get("seo_keywords") or []):
                    phrase = " ".join(str(raw or "").split())[:80]
                    if phrase and phrase.lower() not in {s.lower() for s in seo}:
                        seo.append(phrase)
                tip = " ".join(str(ai.get("tip") or "").split())[:240]
            except Exception as exc:  # degrade to bank suggestions, plainly
                log.warning("AI hashtag suggestions unavailable: %s",
                            type(exc).__name__)
                ai_note = ("AI suggestions are unavailable right now — "
                           "niche-bank and caption suggestions are shown.")

    seen: set[str] = set()
    suggestions: list[dict] = []
    for cand in candidates:
        key = cand["tag"].lower()
        if key in seen or key in existing:
            continue
        seen.add(key)
        suggestions.append(cand)
        if len(suggestions) >= max(1, min(limit, 30)):
            break

    return {
        "platform": platform_key,
        "guidance": guidance,
        "current_hashtag_count": len(existing),
        "caption_length": len(caption),
        "suggestions": suggestions,
        "seo_keywords": seo[:8],
        "tip": tip,
        "ai_used": ai_used,
        "ai_note": ai_note,
        "niche": niche_name or None,
    }


# ---------------------------------------------------------------------------
# Viral / competitor bank
# ---------------------------------------------------------------------------

_bank_cache: dict = {"key": None, "rows": []}


def load_viral_bank(path: Path | None = None) -> list[dict]:
    """Load (and cache by mtime/size) ``data/viral-bank/bank.json``."""
    bank_path = Path(path) if path is not None else VIRAL_BANK_PATH
    try:
        stat = bank_path.stat()
    except FileNotFoundError as exc:
        raise ValueError("The viral bank file is missing on this server.") from exc
    key = (str(bank_path), stat.st_mtime_ns, stat.st_size)
    if _bank_cache["key"] == key:
        return _bank_cache["rows"]
    try:
        rows = json.loads(bank_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("The viral bank file could not be read.") from exc
    if not isinstance(rows, list):
        raise ValueError("The viral bank file is not a list of entries.")
    rows = [r for r in rows if isinstance(r, dict)]
    _bank_cache.update({"key": key, "rows": rows})
    return rows


def viral_entry_id(row: dict) -> str:
    """Stable id for a bank row (the file has no ids of its own)."""
    basis = "|".join(str(row.get(k) or "") for k in
                     ("platform", "creator", "title", "url"))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _safe_url(raw: object) -> str | None:
    url = str(raw or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else None


def viral_entry_public(row: dict) -> dict:
    creator = str(row.get("creator") or "unknown")
    platform = str(row.get("platform") or "")
    url = _safe_url(row.get("url"))
    return {
        "id": viral_entry_id(row),
        "platform": platform,
        "category": str(row.get("category") or ""),
        "format": str(row.get("format") or ""),
        "creator": creator,
        "title": str(row.get("title") or ""),
        "url": url,
        "hook": row.get("hook"),
        "caption_style": row.get("caption_style"),
        "edit_tags": [str(t) for t in (row.get("edit_tags") or [])][:8],
        "why_it_worked": str(row.get("why_it_worked") or ""),
        "view_count": row.get("view_count"),
        "like_count": row.get("like_count"),
        "outcome": row.get("outcome"),
        "credit": f"Inspired by {creator} on {platform}" + (f": {url}" if url else ""),
    }


def search_viral_bank(*, q: str = "", platform: str = "", category: str = "",
                      format: str = "", limit: int = 24, offset: int = 0,
                      rows: list[dict] | None = None) -> dict:
    bank = rows if rows is not None else load_viral_bank()
    query = (q or "").strip().lower()
    terms = [t for t in re.split(r"\s+", query) if t]

    def matches(row: dict) -> bool:
        if platform and str(row.get("platform") or "").lower() != platform.lower():
            return False
        if category and str(row.get("category") or "").lower() != category.lower():
            return False
        if format and str(row.get("format") or "").lower() != format.lower():
            return False
        if not terms:
            return True
        haystack = " ".join([
            str(row.get("creator") or ""), str(row.get("title") or ""),
            str(row.get("category") or ""), str(row.get("format") or ""),
            str(row.get("platform") or ""), str(row.get("why_it_worked") or ""),
            str(row.get("hook") or ""),
            " ".join(str(t) for t in (row.get("edit_tags") or [])),
        ]).lower()
        return all(t in haystack for t in terms)

    found = [r for r in bank if matches(r)]

    def rank(row: dict):
        title = str(row.get("title") or "").lower()
        creator = str(row.get("creator") or "").lower()
        exact = 0 if query and (query in title or query in creator) else 1
        views = row.get("view_count")
        return (exact, -(views if isinstance(views, (int, float)) else -1))

    found.sort(key=rank)
    limit = max(1, min(int(limit), 60))
    offset = max(0, int(offset))
    facets = {
        field: [{"value": value, "count": count}
                for value, count in Counter(
                    str(r.get(field) or "") for r in bank if r.get(field)
                ).most_common()]
        for field in ("platform", "category", "format")
    }
    return {
        "total": len(found),
        "bank_total": len(bank),
        "limit": limit,
        "offset": offset,
        "items": [viral_entry_public(r) for r in found[offset:offset + limit]],
        "facets": facets,
    }


def find_viral_entry(entry_id: str, *, rows: list[dict] | None = None) -> dict | None:
    bank = rows if rows is not None else load_viral_bank()
    for row in bank:
        if viral_entry_id(row) == entry_id:
            return row
    return None


def inspiration_topic_title(row: dict) -> str:
    """A draft-topic brief that learns the pattern without copying the post.

    The original title/hook/wording are never carried over; the creator
    credit and source URL are preserved in the brief itself.
    """
    public = viral_entry_public(row)
    tags = ", ".join(public["edit_tags"][:3]) or public["format"] or "the format"
    why = " ".join(public["why_it_worked"].split())[:280]
    title = (
        f"Original {public['category'] or 'content'} {public['format'] or 'post'} "
        f"idea using {tags} — make your own version for your niche, in your "
        f"own words and footage. Pattern to learn from: {why} "
        f"Inspiration credit: {public['creator']} on {public['platform']}"
        + (f" — {public['url']}" if public["url"] else "")
        + ". Do not copy the original title, wording, or footage."
    )
    return title[:1200]


def create_inspiration_topic(db: Session, *, agent: Agent, row: dict) -> tuple[Topic, bool]:
    """Create (or return the existing) draft topic for a bank entry."""
    title = inspiration_topic_title(row)
    url = _safe_url(row.get("url"))
    existing = (
        db.query(Topic)
        .filter(Topic.agent_id == agent.id, Topic.title == title)
        .first()
    )
    if existing is not None:
        return existing, False
    topic = Topic(agent_id=agent.id, source_id=None, title=title, url=url,
                  published_at=None, status="new")
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic, True


# ---------------------------------------------------------------------------
# Onboarding checklist
# ---------------------------------------------------------------------------

ONBOARDING_STEPS = [
    {"key": "connect_page", "label": "Connect a page",
     "description": "Connect Facebook and pick the Pages your agents will run.",
     "href": "/pages/connect", "action": "Connect a Page"},
    {"key": "create_agent", "label": "Create an agent",
     "description": "Pick a topic area and personality, and how often it should post.",
     "href": "/agents/new", "action": "Create an agent"},
    {"key": "pick_templates", "label": "Pick post styles",
     "description": "Choose which post styles your agent may use, in the agent or influencer editor.",
     "href": "/agents", "action": "Open an agent"},
    {"key": "configure_ai", "label": "Set up AI writing",
     "description": "Connect the AI service that writes your posts before you switch an agent on.",
     "href": "/account?tab=ai", "action": "Set up AI writing"},
    {"key": "first_post", "label": "Make your first post",
     "description": "Make a draft in the Studio, review it, and publish or schedule it.",
     "href": "/studio?tab=manual", "action": "Open the Studio"},
    {"key": "enable_schedule", "label": "Switch on automatic posting",
     "description": "Activate an agent so it posts on its own schedule. Start in review mode if you want to approve each post first.",
     "href": "/agents", "action": "Activate an agent"},
]


def compute_onboarding(db: Session, user: User) -> dict:
    pages = db.query(Page).filter(Page.user_id == user.id, Page.credential_issue_at.is_(None)).count()
    agents = db.query(Agent).filter(Agent.user_id == user.id).all()
    posts = (
        db.query(Post).join(Agent, Post.agent_id == Agent.id)
        .filter(Agent.user_id == user.id).count()
    )
    # template_mix is hardcoded by the wizard ({text_only: 100}) and
    # quote_template_mix is derived — neither proves a human picked
    # anything. Only explicit preferred_templates / caption styles count.
    templates_picked = any(
        (a.preferred_templates or []) or (a.caption_styles or {})
        for a in agents
    )
    from backend.user_ai import provider_configured
    ai_configured = provider_configured(db, user.id)
    done = {
        "connect_page": pages > 0,
        "create_agent": len(agents) > 0,
        "pick_templates": templates_picked,
        "configure_ai": ai_configured,
        "first_post": posts > 0,
        "enable_schedule": any((a.status or "") == "active" for a in agents),
    }
    steps = [{**step, "done": bool(done[step["key"]])} for step in ONBOARDING_STEPS]
    completed = [s["key"] for s in steps if s["done"]]
    return {"steps": steps, "completed_steps": completed,
            "completed_count": len(completed), "total_steps": len(steps),
            "all_done": len(completed) == len(steps)}


def onboarding_payload(db: Session, user: User, *, persist: bool = True) -> dict:
    """Live progress + persisted dismissal/snapshot for one user."""
    progress = compute_onboarding(db, user)
    state = (
        db.query(OnboardingState)
        .filter(OnboardingState.user_id == user.id)
        .first()
    )
    if state is None:
        state = OnboardingState(user_id=user.id, completed_steps=[],
                                dismissed=False)
        db.add(state)
    if list(state.completed_steps or []) != progress["completed_steps"]:
        state.completed_steps = progress["completed_steps"]
    if persist:
        db.commit()
        db.refresh(state)
    return {
        **progress,
        "dismissed": bool(state.dismissed),
        "dismissed_at": state.dismissed_at.isoformat() if state.dismissed_at else None,
        "updated_at": state.updated_at.isoformat() if state.updated_at else None,
    }


def set_onboarding_dismissed(db: Session, user: User, dismissed: bool) -> dict:
    state = (
        db.query(OnboardingState)
        .filter(OnboardingState.user_id == user.id)
        .first()
    )
    if state is None:
        state = OnboardingState(user_id=user.id, completed_steps=[])
        db.add(state)
    state.dismissed = bool(dismissed)
    state.dismissed_at = datetime.now(timezone.utc) if dismissed else None
    db.commit()
    return onboarding_payload(db, user)


# ---------------------------------------------------------------------------
# Export / import
# ---------------------------------------------------------------------------

EXPORT_SCHEMA_VERSION = 1
EXPORT_POST_LIMIT = 5000
EXPORT_COMMENT_LIMIT = 5000
# Media bytes travel base64-in-JSON. 3 MiB raw -> ~4 MiB encoded, so a
# full export still fits the Backup panel's 5 MB import limit and the
# API's 16 MiB request cap. Larger libraries: the manifest lists every
# omitted file with its sha256; the bytes themselves belong in the
# database backup (docs/BACKUP_RESTORE.md), not this file.
EXPORT_MEDIA_LIMIT = 200
EXPORT_MEDIA_MAX_TOTAL_BYTES = 3 * 1024 * 1024
IMPORT_AGENT_LIMIT = 100
IMPORT_PRESET_LIMIT = 100
IMPORT_POST_LIMIT = 5000
IMPORT_COMMENT_LIMIT = 5000
IMPORT_MEDIA_LIMIT = 200
IMPORT_MEDIA_MAX_TOTAL_BYTES = 3 * 1024 * 1024

_AGENT_EXPORT_FIELDS = (
    "name", "description", "niche", "persona", "preferred_templates",
    "template_colors", "caption_styles", "watermark_enabled",
    "watermark_text", "watermark_position", "personality", "tone",
    "writing_style", "instructions", "posting_frequency", "content_mix",
    "content_types", "posting_schedule", "hashtags_strategy",
    "permanent_hashtags", "hashtag_bank", "hashtags_per_post",
    "engagement_style", "auto_reply_enabled", "max_replies_per_hour",
    "autolike_enabled", "like_comments_enabled", "max_likes_per_hour",
    "pin_enabled", "pin_min_like_count", "pin_top_n", "guardrails",
    "template_mix", "quote_template_mix", "story_enabled",
    "instagram_crosspost_enabled", "story_share_all_posts",
    "story_delay_seconds", "story_template", "recent_headlines_days",
    "status",
)


def _iso(value) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


def _export_media(db: Session, user: User, agents: list[Agent],
                  media_offset: int | None = None) -> tuple[list[dict], dict]:
    """Manifest + (capped) bytes for durable media the user owns.

    Ownership: the blob's recorded owner, or an ``agent_<id>/`` key for
    one of the user's agents (older blobs may have no owner recorded).
    Bytes are included oldest-first until the export cap; everything
    past it is listed with sha256 and an omission reason, never
    silently dropped.

    Wave 10 chunked export (``media_offset`` given): greedily pack
    entries starting at that index (oldest-first) until the same cap,
    then stop — ``info["chunk"]["next_offset"]`` is where the next
    part starts, so importing every part in order restores every file
    that fits in one part exactly once. A single file larger than the
    cap can never fit a part: it is listed as omitted (sha256 kept)
    and skipped over so it cannot block the parts behind it.
    """
    from sqlalchemy import or_

    from backend.models.media_blob import MediaBlob

    conditions = [MediaBlob.owner_user_id == user.id,
                  MediaBlob.key.like(f"user\\_{user.id}/%", escape="\\")]
    for agent in agents:
        conditions.append(
            MediaBlob.key.like(f"agent\\_{agent.id}/%", escape="\\"))
        conditions.append(
            MediaBlob.key.like(f"screenshots/agent\\_{agent.id}/%", escape="\\"))
    base_query = (
        db.query(MediaBlob.id, MediaBlob.key, MediaBlob.content_type,
                 MediaBlob.size_bytes, MediaBlob.sha256)
        .filter(or_(*conditions)).order_by(MediaBlob.id))
    chunk = None
    if media_offset is None:
        rows = base_query.limit(EXPORT_MEDIA_LIMIT + 1).all()
        truncated = len(rows) > EXPORT_MEDIA_LIMIT
        rows = rows[:EXPORT_MEDIA_LIMIT]
    else:
        from sqlalchemy import func

        total_entries = int(db.query(func.count(MediaBlob.id))
                            .filter(or_(*conditions)).scalar() or 0)
        # Scan bound per part; packing stops at the byte cap long
        # before this for real media, tiny files just take more parts.
        rows = (base_query.offset(media_offset)
                .limit(EXPORT_MEDIA_LIMIT).all())
        truncated = False
        chunk = {"offset": media_offset, "next_offset": None,
                 "total_entries": total_entries}
    entries: list[dict] = []
    included_bytes = omitted = 0
    for index, (blob_id, key, content_type, size, sha) in enumerate(rows):
        entry = {"key": key, "content_type": content_type,
                 "size_bytes": int(size), "sha256": sha,
                 "data_b64": None, "omitted_reason": None}
        if chunk is not None and int(size) > EXPORT_MEDIA_MAX_TOTAL_BYTES:
            entry["omitted_reason"] = (
                "single file larger than the "
                f"{EXPORT_MEDIA_MAX_TOTAL_BYTES // (1024 * 1024)} MiB "
                "backup-part cap; restore these bytes from the "
                "database backup")
            omitted += 1
        elif included_bytes + int(size) > EXPORT_MEDIA_MAX_TOTAL_BYTES:
            if chunk is not None:
                # First file that does not fit this part starts the
                # next one; it is not listed here (its bytes travel
                # in that part), so parts never duplicate or drop it.
                chunk["next_offset"] = media_offset + index
                break
            entry["omitted_reason"] = (
                "export media cap "
                f"({EXPORT_MEDIA_MAX_TOTAL_BYTES // (1024 * 1024)} MiB); "
                "restore these bytes from the database backup")
            omitted += 1
        else:
            data = db.query(MediaBlob.data).filter(
                MediaBlob.id == blob_id).scalar()
            data = bytes(data or b"")
            if hashlib.sha256(data).hexdigest() != sha:
                entry["omitted_reason"] = "stored bytes failed sha256 check"
                omitted += 1
            else:
                entry["data_b64"] = base64.b64encode(data).decode("ascii")
                included_bytes += len(data)
        entries.append(entry)
    if chunk is not None and chunk["next_offset"] is None:
        consumed = media_offset + len(entries)
        if consumed < chunk["total_entries"]:
            chunk["next_offset"] = consumed
    info = {"truncated": truncated,
            "included_bytes": included_bytes, "omitted": omitted}
    if chunk is not None:
        info["chunk"] = chunk
    return entries, info


def _export_comments(db: Session, user: User) -> tuple[list[dict], bool]:
    from backend.models.comment import Comment

    rows = (
        db.query(Comment).join(Post, Comment.post_id == Post.id)
        .join(Agent, Post.agent_id == Agent.id)
        .filter(Agent.user_id == user.id)
        .order_by(Comment.id).limit(EXPORT_COMMENT_LIMIT + 1).all()
    )
    truncated = len(rows) > EXPORT_COMMENT_LIMIT
    return ([
        {"id": c.id, "post_id": c.post_id, "comment_id": c.comment_id,
         "parent_comment_id": c.parent_comment_id, "author": c.author,
         "content": c.content, "sentiment": c.sentiment,
         "category": c.category, "sentiment_label": c.sentiment_label,
         "classification_confidence": c.classification_confidence,
         "reply_status": c.reply_status, "like_count": c.like_count,
         "pinned": bool(c.pinned), "suggested_reply": c.suggested_reply,
         "approved_reply": c.approved_reply,
         "platform_reply_id": c.platform_reply_id,
         "replied_at": _iso(c.replied_at), "created_at": _iso(c.created_at)}
        for c in rows[:EXPORT_COMMENT_LIMIT]
    ], truncated)



def export_workspace(db: Session, user: User, *,
                     media_offset: int | None = None) -> dict:
    """Everything the user owns that is safe to carry away. No tokens/keys."""
    from backend.page_selection import selected_pages
    from backend.user_ai import get_setting

    pages = (db.query(Page).filter(Page.user_id == user.id)
             .order_by(Page.id).all())
    agents = (db.query(Agent).filter(Agent.user_id == user.id)
              .order_by(Agent.id).all())
    posts = (
        db.query(Post).join(Agent, Post.agent_id == Agent.id)
        .filter(Agent.user_id == user.id)
        .order_by(Post.id).limit(EXPORT_POST_LIMIT + 1).all()
    )
    truncated = len(posts) > EXPORT_POST_LIMIT
    posts = posts[:EXPORT_POST_LIMIT]
    page_by_id = {p.id: p for p in pages}
    agent_names = {a.id: a.name for a in agents}
    presets = (db.query(CaptionStylePreset)
               .filter(CaptionStylePreset.user_id == user.id)
               .order_by(CaptionStylePreset.id).all())
    ai_setting = get_setting(db, user.id)
    onboarding = onboarding_payload(db, user)
    media, media_info = _export_media(db, user, agents,
                                      media_offset=media_offset)
    comments, comments_truncated = _export_comments(db, user)

    return {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "kind": "agentic-ai-social-media-manager/export",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "agents": [
            {
                "id": agent.id,
                **{field: getattr(agent, field, None)
                   for field in _AGENT_EXPORT_FIELDS},
                "page_ids": [int(p.id) for p in selected_pages(db, agent)],
                # Portable page references: import re-links by platform id
                # to pages this account has connected. Tokens never export.
                "page_refs": [
                    {"platform": p.platform, "page_id": p.page_id,
                     "page_name": p.page_name}
                    for p in selected_pages(db, agent)
                ],
            }
            for agent in agents
        ],
        "pages": [
            {
                "id": page.id, "platform": page.platform,
                "page_id": page.page_id, "page_name": page.page_name,
                "instagram_id": page.instagram_id,
                "instagram_username": page.instagram_username,
                "created_at": _iso(page.created_at),
            }
            for page in pages
        ],
        "posts": [
            {
                "id": post.id, "agent_id": post.agent_id,
                "agent_name": agent_names.get(post.agent_id),
                "page_id": post.page_id,
                "page_ref": (
                    {"platform": page_by_id[post.page_id].platform,
                     "page_id": page_by_id[post.page_id].page_id}
                    if post.page_id in page_by_id else None
                ),
                "content": post.content, "content_type": post.content_type,
                "content_json": post.content_json,
                "media_url": post.media_url, "media_urls": post.media_urls,
                "post_status": post.post_status, "approved": bool(post.approved),
                "platform_post_id": post.platform_post_id,
                "instagram_media_id": post.instagram_media_id,
                "instagram_status": post.instagram_status,
                "scheduled_time": _iso(post.scheduled_time),
                "published_time": _iso(post.published_time),
                "template_key": post.template_key,
                "generation_key": post.generation_key,
                "error_message": post.error_message,
            }
            for post in posts
        ],
        "posts_truncated": truncated,
        "comments": comments,
        "comments_truncated": comments_truncated,
        "media": media,
        "media_truncated": media_info["truncated"],
        # Wave 10: present only for a chunked (in-parts) export.
        **({"media_chunk": media_info["chunk"]}
           if "chunk" in media_info else {}),
        "manifest": {
            "agents": len(agents), "pages": len(pages),
            "posts": len(posts), "comments": len(comments),
            "media_entries": len(media),
            "media_bytes_included": media_info["included_bytes"],
            "media_omitted": media_info["omitted"],
            "note": ("Counts for restore verification. Page tokens and "
                     "AI keys are never exported; reconnect pages and "
                     "re-save keys after a restore."),
        },
        "settings": {
            "timezone": user.timezone,
            "daily_text_limit": user.daily_text_limit,
            "daily_image_limit": user.daily_image_limit,
            # Provider name only — a saved API key never exports.
            "ai_provider": ai_setting.provider if ai_setting else "env",
            "onboarding": {
                "dismissed": onboarding["dismissed"],
                "completed_steps": onboarding["completed_steps"],
            },
            "caption_presets": [
                {"name": p.name, "override": p.override or {}} for p in presets
            ],
        },
    }


def _validate_import_agent(raw: object, *, user: User, pages: list[Page],
                           existing_names: set[str],
                           duplicate_policy: str) -> tuple[Agent | None, str | None]:
    """Build one importable Agent (paused) or return a plain error."""
    from pydantic import ValidationError

    from backend.api.schemas.agent import AgentCreateRequest
    from backend.captions.style_override import resolve_caption_styles
    from backend.page_selection import set_agent_pages
    from backend.template_catalog import unknown_template_ids

    if not isinstance(raw, dict):
        return None, "Agent entry is not an object."
    if len(json.dumps(raw, default=str)) > 128_000:
        return None, "Agent entry is too large to import."
    name = str(raw.get("name") or "").strip()
    if not name:
        return None, "Agent entry has no name."
    if duplicate_policy == "skip" and name.lower() in existing_names:
        return None, f"Skipped “{name}”: an agent with that name already exists."

    # Re-link pages by portable ref first, then by internal id when the
    # export came from this same account. Only owned pages can match.
    owned_by_ref = {(p.platform, str(p.page_id)): p for p in pages}
    owned_by_id = {p.id: p for p in pages}
    matched: list[Page] = []
    for ref in (raw.get("page_refs") or []):
        if isinstance(ref, dict):
            page = owned_by_ref.get((str(ref.get("platform") or ""),
                                     str(ref.get("page_id") or "")))
            if page is not None and page not in matched:
                matched.append(page)
    if not matched:
        for pid in (raw.get("page_ids") or []):
            if isinstance(pid, int) and pid in owned_by_id:
                matched.append(owned_by_id[pid])
    if not matched:
        return None, (f"Skipped “{name}”: none of its pages are connected "
                      "to this account. Connect the Page first, then import again.")

    preferred = [str(t) for t in (raw.get("preferred_templates") or [])]
    unknown = unknown_template_ids(preferred)
    if unknown:
        return None, f"Skipped “{name}”: unknown templates {', '.join(unknown[:5])}."
    caption_styles = raw.get("caption_styles") or {}
    if not isinstance(caption_styles, dict):
        return None, f"Skipped “{name}”: caption_styles must be an object."
    try:
        resolve_caption_styles(caption_styles)
    except ValueError as exc:
        return None, f"Skipped “{name}”: invalid caption style ({exc})."
    persona = raw.get("persona") or {}
    template_colors = raw.get("template_colors") or {}
    if not isinstance(persona, dict) or not isinstance(template_colors, dict):
        return None, f"Skipped “{name}”: persona/template_colors must be objects."
    if len(json.dumps(persona, default=str)) > 32_000:
        return None, f"Skipped “{name}”: persona is too large."

    create_fields = {
        field: raw[field] for field in _AGENT_EXPORT_FIELDS
        if field in raw and field not in {
            "persona", "template_colors", "caption_styles",
            "watermark_enabled", "watermark_text", "watermark_position",
            "status",
        } and raw[field] is not None
    }
    try:
        payload = AgentCreateRequest(
            user_id=user.id, page_ids=[p.id for p in matched], **create_fields)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        return None, f"Skipped “{name}”: {first.get('msg', 'invalid agent settings')}."
    schedule = dict(payload.posting_schedule or {})
    if "timezone" not in schedule:
        schedule["timezone_mode"] = "account"
    agent = Agent(
        user_id=user.id, page_id=int(matched[0].id), name=payload.name,
        description=payload.description, niche=(payload.niche or "").strip(),
        persona=persona, preferred_templates=preferred,
        template_colors=template_colors, caption_styles=caption_styles,
        watermark_enabled=bool(raw.get("watermark_enabled", True)),
        watermark_text=str(raw.get("watermark_text") or "")[:255],
        watermark_position=(str(raw.get("watermark_position") or "bottom-right")
                            if str(raw.get("watermark_position") or "")
                            in {"bottom-right", "bottom-left", "top-right",
                                "top-left"} else "bottom-right"),
        personality=payload.personality, tone=payload.tone,
        writing_style=payload.writing_style, instructions=payload.instructions,
        posting_frequency=payload.posting_frequency,
        content_mix=payload.content_mix or payload.content_types,
        content_types=payload.content_types, posting_schedule=schedule,
        hashtags_strategy=payload.hashtags_strategy,
        permanent_hashtags=payload.permanent_hashtags,
        hashtag_bank=payload.hashtag_bank,
        hashtags_per_post=payload.hashtags_per_post,
        engagement_style=payload.engagement_style,
        auto_reply_enabled=payload.auto_reply_enabled,
        max_replies_per_hour=payload.max_replies_per_hour,
        autolike_enabled=payload.autolike_enabled,
        like_comments_enabled=payload.like_comments_enabled,
        max_likes_per_hour=payload.max_likes_per_hour,
        pin_enabled=payload.pin_enabled,
        pin_min_like_count=payload.pin_min_like_count,
        pin_top_n=payload.pin_top_n,
        guardrails={"preview_mode": False, **(payload.guardrails or {})},
        template_mix=payload.template_mix,
        quote_template_mix=payload.quote_template_mix,
        story_enabled=payload.story_enabled,
        instagram_crosspost_enabled=payload.instagram_crosspost_enabled,
        story_share_all_posts=payload.story_share_all_posts,
        story_delay_seconds=payload.story_delay_seconds,
        story_template=payload.story_template,
        recent_headlines_days=payload.recent_headlines_days,
        # Imported agents never start running on their own.
        status="paused",
    )
    if "instagram_crosspost_enabled" in raw:
        # Preserve the explicit not-yet-chosen state (NULL = cross-post
        # stays OFF until the user opts in); the create schema defaults
        # new agents to ON, which an import must not silently do.
        value = raw.get("instagram_crosspost_enabled")
        # Applied after the insert flush in import_workspace: the column's
        # Python-side default (True) would otherwise replace an explicit
        # None on INSERT.
        agent._import_instagram_crosspost = value if isinstance(value, bool) else None
    set_agent_pages(agent, matched)
    return agent, None


def _parse_iso(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _remap_media_key(key: str, *, user: User,
                     agent_map: dict[int, Agent]) -> str | None:
    """Rewrite an exported media key into the importer's namespace.

    Keys embed the exporting account's user/agent ids; restoring them
    verbatim would make the owner gate deny them (or, worse, match a
    different account's agent in this database). Agent keys whose
    agent was not imported/existing cannot be proven owned -> None.
    """
    match = re.match(r"((?:manual_uploads|screenshots|captions|"
                     r"video_pipeline)/)user_\d+/(.*)$", key)
    if match:
        return f"{match.group(1)}user_{user.id}/{match.group(2)}"
    match = re.match(r"user_\d+/(.*)$", key)
    if match:
        return f"user_{user.id}/{match.group(1)}"
    match = re.match(r"(screenshots/)?agent_(\d+)/(.*)$", key)
    if match:
        agent = agent_map.get(int(match.group(2)))
        if agent is None:
            return None
        return f"{match.group(1) or ''}agent_{agent.id}/{match.group(3)}"
    # Owner recorded on the blob row is the serving gate for these
    # (gateway/..., channel_assets/...); key itself carries no account.
    return key


def _import_media(db: Session, user: User, raw_media: object,
                  agent_map: dict[int, Agent],
                  warnings: list[str]) -> tuple[int, int, dict[str, str], int, int]:
    """Restore exported media bytes. Never overwrites different bytes
    already stored under the (remapped) key, enforces the same
    per-file/total/owner caps as DbMediaStorage, verifies sha256."""
    from sqlalchemy import func

    from backend.media_engine.storage.base import sanitize_key
    from backend.models.media_blob import MediaBlob
    from config.settings import settings as app_settings

    if raw_media is None:
        return 0, 0, {}, 0, 0
    if not isinstance(raw_media, list):
        warnings.append("Media section was not a list; no media restored.")
        return 0, 0, {}, 0, 0
    if len(raw_media) > IMPORT_MEDIA_LIMIT:
        warnings.append(
            f"Media section has more than {IMPORT_MEDIA_LIMIT} entries; "
            "only the first ones were considered.")
        raw_media = raw_media[:IMPORT_MEDIA_LIMIT]
    total = int(db.query(func.coalesce(func.sum(MediaBlob.size_bytes), 0))
                .scalar() or 0)
    owner_total = int(
        db.query(func.coalesce(func.sum(MediaBlob.size_bytes), 0))
        .filter(MediaBlob.owner_user_id == user.id).scalar() or 0)
    restored = skipped = decoded_total = deduped = omitted = 0
    key_map: dict[str, str] = {}
    for raw in raw_media:
        if not isinstance(raw, dict) or not raw.get("data_b64"):
            skipped += 1  # manifest-only entry (omitted at export)
            omitted += 1
            continue
        key = sanitize_key(str(raw.get("key") or ""))
        if not key or key.startswith("/") or "\\" in str(raw.get("key")):
            skipped += 1
            warnings.append("Skipped a media entry with an unsafe key.")
            continue
        new_key = _remap_media_key(key, user=user, agent_map=agent_map)
        if new_key is None:
            skipped += 1
            warnings.append(
                f"Skipped media {key}: its agent was not imported, so "
                "ownership cannot be proven in this account.")
            continue
        try:
            data = base64.b64decode(str(raw["data_b64"]), validate=True)
        except (binascii.Error, ValueError):
            skipped += 1
            warnings.append(f"Skipped media {key}: invalid base64 data.")
            continue
        decoded_total += len(data)
        if decoded_total > IMPORT_MEDIA_MAX_TOTAL_BYTES:
            skipped += 1
            warnings.append(
                f"Skipped media {key}: import media cap "
                f"({IMPORT_MEDIA_MAX_TOTAL_BYTES // (1024 * 1024)} MiB) reached.")
            continue
        digest = hashlib.sha256(data).hexdigest()
        if raw.get("sha256") and str(raw["sha256"]) != digest:
            skipped += 1
            warnings.append(f"Skipped media {key}: sha256 mismatch.")
            continue
        if len(data) > int(app_settings.media_db_max_file_bytes):
            skipped += 1
            warnings.append(
                f"Skipped media {key}: larger than the per-file media cap.")
            continue
        existing = (db.query(MediaBlob.sha256)
                    .filter(MediaBlob.key == new_key).scalar())
        if existing is not None:
            if existing == digest:
                key_map[key] = new_key
                restored += 1  # idempotent re-import
                deduped += 1
            else:
                skipped += 1
                warnings.append(
                    f"Skipped media {key}: different bytes already exist "
                    f"at {new_key}; import never overwrites stored media.")
            continue
        if total + len(data) > int(app_settings.media_db_max_total_bytes):
            skipped += 1
            warnings.append(
                f"Skipped media {key}: database media storage is full "
                "(MEDIA_DB_MAX_TOTAL_BYTES).")
            continue
        if owner_total + len(data) > int(app_settings.media_db_max_owner_bytes):
            skipped += 1
            warnings.append(
                f"Skipped media {key}: per-account media limit reached "
                "(MEDIA_DB_MAX_OWNER_BYTES).")
            continue
        db.add(MediaBlob(
            key=new_key, owner_user_id=user.id,
            content_type=str(raw.get("content_type")
                             or "application/octet-stream")[:255],
            size_bytes=len(data), sha256=digest, data=data))
        db.flush()
        total += len(data)
        owner_total += len(data)
        key_map[key] = new_key
        restored += 1
    return restored, skipped, key_map, deduped, omitted


def _rewrite_media_url(url: object, key_map: dict[str, str]) -> str | None:
    if not isinstance(url, str) or not url:
        return None
    prefix = "/media-files/"
    if url.startswith(prefix) and url[len(prefix):] in key_map:
        return prefix + key_map[url[len(prefix):]]
    return url[:2000]


def _import_posts(db: Session, user: User, data: dict,
                  agent_map: dict[int, Agent], pages: list[Page],
                  key_map: dict[str, str],
                  warnings: list[str]) -> tuple[int, int, int, int, int, int]:
    """Opt-in post/comment restore (backup drill path).

    Safety: published posts restore as published (platform id kept,
    deduped so re-import cannot double-post); anything that was
    scheduled/queued/in-flight restores as an unapproved draft, so a
    restore can never fire the old queue at Meta. Comments that were
    pending restore as ``review`` — never auto-replied after restore.
    Returns (posts_created, posts_skipped, comments_created,
    comments_skipped, posts_deduped, comments_deduped) — deduped is
    the already-present subset of skipped, for the restore summary.
    """
    from backend.models.comment import Comment

    raw_posts = data.get("posts") or []
    if not isinstance(raw_posts, list):
        warnings.append("Posts section was not a list; no posts restored.")
        return 0, 0, 0, 0, 0, 0
    if len(raw_posts) > IMPORT_POST_LIMIT:
        warnings.append(f"Only the first {IMPORT_POST_LIMIT} posts restored.")
        raw_posts = raw_posts[:IMPORT_POST_LIMIT]
    agents_by_name = {
        a.name.strip().lower(): a
        for a in db.query(Agent).filter(Agent.user_id == user.id).all()}
    pages_by_ref = {(p.platform, str(p.page_id)): p for p in pages}
    own_agent_ids = [a.id for a in agents_by_name.values()]
    own_posts = (db.query(Post)
                 .filter(Post.agent_id.in_(own_agent_ids)).all()
                 if own_agent_ids else [])
    # Maps to the existing row (not just its id) so a deduped post
    # still resolves for comment restore/dedupe on re-import.
    existing_platform = {post.platform_post_id: post for post in own_posts
                         if post.platform_post_id}
    existing_gen = {
        key: agent_id for key, agent_id in
        db.query(Post.generation_key, Post.agent_id)
        .filter(Post.generation_key.isnot(None)).all()}
    # Drafts carry neither platform id nor generation key; dedupe a
    # re-import on (agent, content, times) so restoring twice is a
    # no-op instead of doubling the draft pile.
    def _fp_time(value):
        parsed = _parse_iso(value) if isinstance(value, str) else value
        if parsed is None:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()

    existing_fingerprints = {
        (post.agent_id, post.content, _fp_time(post.scheduled_time),
         _fp_time(post.published_time)): post
        for post in own_posts}
    created = skipped = demoted = deduped = 0
    post_map: dict[int, Post] = {}
    for raw in raw_posts:
        if not isinstance(raw, dict):
            skipped += 1
            continue
        agent = None
        if isinstance(raw.get("agent_id"), int):
            agent = agent_map.get(raw["agent_id"])
        if agent is None and raw.get("agent_name"):
            agent = agents_by_name.get(str(raw["agent_name"]).strip().lower())
        content = raw.get("content")
        if agent is None or not isinstance(content, str) or not content:
            skipped += 1
            continue
        platform_id = (str(raw["platform_post_id"])[:128]
                       if raw.get("platform_post_id") else None)
        gen_key = (str(raw["generation_key"])[:128]
                   if raw.get("generation_key") else None)
        if platform_id and platform_id in existing_platform:
            skipped += 1
            deduped += 1
            if isinstance(raw.get("id"), int):
                post_map[raw["id"]] = existing_platform[platform_id]
            continue
        if gen_key and existing_gen.get(gen_key) in own_agent_ids:
            skipped += 1
            deduped += 1
            twin = next((post for post in own_posts
                         if post.generation_key == gen_key), None)
            if twin is not None and isinstance(raw.get("id"), int):
                post_map[raw["id"]] = twin
            continue
        if gen_key and gen_key in existing_gen:
            gen_key = None  # another account's slot key; don't collide
        fingerprint = (agent.id, content[:100_000],
                       _fp_time(raw.get("scheduled_time")),
                       _fp_time(raw.get("published_time")))
        if fingerprint in existing_fingerprints:
            skipped += 1
            deduped += 1
            if isinstance(raw.get("id"), int):
                post_map[raw["id"]] = existing_fingerprints[fingerprint]
            continue
        page = agent_page = None
        ref = raw.get("page_ref")
        if isinstance(ref, dict):
            page = pages_by_ref.get((str(ref.get("platform") or ""),
                                     str(ref.get("page_id") or "")))
        if page is None:
            page = next((p for p in pages if p.id == agent.page_id), None)
        if page is None:
            skipped += 1
            continue
        status = str(raw.get("post_status") or "draft")
        if status == "published":
            restored_status, approved = "published", True
        elif status in {"draft", "failed"}:
            restored_status, approved = status, False
        else:  # scheduled/queued/publishing/generating/unknown
            restored_status, approved = "draft", False
            demoted += 1
        media_urls = raw.get("media_urls")
        post = Post(
            agent_id=agent.id, page_id=page.id, content=content[:100_000],
            media_url=_rewrite_media_url(raw.get("media_url"), key_map),
            media_urls=[u for u in (_rewrite_media_url(u, key_map)
                                    for u in media_urls[:20])
                        if u] if isinstance(media_urls, list) else [],
            generation_key=gen_key,
            content_type=str(raw.get("content_type") or "text")[:50],
            content_json=raw.get("content_json")
            if isinstance(raw.get("content_json"), dict) else None,
            platform_post_id=platform_id,
            instagram_media_id=(str(raw["instagram_media_id"])[:128]
                                if raw.get("instagram_media_id") else None),
            instagram_status=(str(raw["instagram_status"])[:32]
                              if raw.get("instagram_status") else None),
            post_status=restored_status, approved=approved,
            error_message=(str(raw["error_message"])[:2000]
                           if raw.get("error_message") else None),
            scheduled_time=_parse_iso(raw.get("scheduled_time")),
            published_time=_parse_iso(raw.get("published_time")),
            template_key=(str(raw["template_key"])[:128]
                          if raw.get("template_key") else None),
        )
        db.add(post)
        db.flush()
        created += 1
        if isinstance(raw.get("id"), int):
            post_map[raw["id"]] = post
        if platform_id:
            existing_platform[platform_id] = post
        if gen_key:
            existing_gen[gen_key] = agent.id
        existing_fingerprints[fingerprint] = post
    if demoted:
        warnings.append(
            f"{demoted} scheduled/in-flight post(s) restored as "
            "unapproved drafts; reschedule them deliberately.")

    raw_comments = data.get("comments") or []
    c_created = c_skipped = c_deduped = 0
    if isinstance(raw_comments, list):
        for raw in raw_comments[:IMPORT_COMMENT_LIMIT]:
            if not isinstance(raw, dict):
                c_skipped += 1
                continue
            post = post_map.get(raw.get("post_id"))
            comment_id = str(raw.get("comment_id") or "")[:128]
            if post is None or not comment_id \
                    or not isinstance(raw.get("content"), str):
                c_skipped += 1
                continue
            exists = (db.query(Comment.id)
                      .filter(Comment.post_id == post.id,
                              Comment.comment_id == comment_id).first())
            if exists:
                c_skipped += 1
                c_deduped += 1
                continue
            status = str(raw.get("reply_status") or "review")
            if status not in {"replied", "skipped"}:
                status = "review"  # never auto-reply a restored comment
            db.add(Comment(
                post_id=post.id, comment_id=comment_id,
                parent_comment_id=(str(raw["parent_comment_id"])[:128]
                                   if raw.get("parent_comment_id") else None),
                author=(str(raw["author"])[:255]
                        if raw.get("author") else None),
                content=raw["content"][:20_000],
                sentiment=(str(raw["sentiment"])[:50]
                           if raw.get("sentiment") else None),
                category=(str(raw["category"])[:50]
                          if raw.get("category") else None),
                sentiment_label=(str(raw["sentiment_label"])[:50]
                                 if raw.get("sentiment_label") else None),
                classification_confidence=raw.get("classification_confidence")
                if isinstance(raw.get("classification_confidence"),
                              (int, float)) else None,
                reply_status=status,
                like_count=int(raw["like_count"])
                if isinstance(raw.get("like_count"), int) else 0,
                pinned=bool(raw.get("pinned")),
                suggested_reply=(str(raw["suggested_reply"])[:5000]
                                 if raw.get("suggested_reply") else None),
                approved_reply=(str(raw["approved_reply"])[:5000]
                                if raw.get("approved_reply") else None),
                platform_reply_id=(str(raw["platform_reply_id"])[:128]
                                   if raw.get("platform_reply_id") else None),
                replied_at=_parse_iso(raw.get("replied_at")),
            ))
            c_created += 1
    return created, skipped, c_created, c_skipped, deduped, c_deduped


def import_workspace(db: Session, user: User, payload: object, *,
                     duplicate_policy: str = "skip",
                     restore_posts: bool = False) -> dict:
    """Import agents + settings (+ media) from an export payload.

    Pages are never created (no tokens travel in an export). Media
    bytes in the file restore into the importer's namespace (see
    ``_import_media``). Posts/comments restore only with
    ``restore_posts=True`` (backup/restore drill), demoted so nothing
    can re-publish or auto-reply on its own. Invalid agents are
    skipped with a named reason; valid ones import in one
    transaction, always paused.
    """
    if duplicate_policy not in {"skip", "create"}:
        raise ValueError("duplicate_policy must be 'skip' or 'create'.")
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        data = payload
    if not isinstance(data, dict):
        raise ValueError("Import file must be a JSON object from an export.")
    if data.get("schema_version") != EXPORT_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported export version {data.get('schema_version')!r}; "
            f"expected {EXPORT_SCHEMA_VERSION}.")
    raw_agents = data.get("agents") or []
    settings_in = data.get("settings") or {}
    if not isinstance(raw_agents, list) or len(raw_agents) > IMPORT_AGENT_LIMIT:
        raise ValueError(f"Import file must contain at most {IMPORT_AGENT_LIMIT} agents.")
    if not isinstance(settings_in, dict):
        raise ValueError("Import settings must be an object.")

    pages = db.query(Page).filter(Page.user_id == user.id).all()
    existing_names = {
        a.name.strip().lower()
        for a in db.query(Agent).filter(Agent.user_id == user.id).all()
    }
    errors: list[str] = []
    warnings: list[str] = []
    created: list[Agent] = []
    # Exported agent id -> agent in this account (newly created, or the
    # pre-existing same-name agent a duplicate was skipped for). Media
    # key remapping and post restore resolve through this map.
    agent_map: dict[int, Agent] = {}
    existing_by_name = {
        a.name.strip().lower(): a
        for a in db.query(Agent).filter(Agent.user_id == user.id).all()}
    for raw in raw_agents:
        agent, error = _validate_import_agent(
            raw, user=user, pages=pages, existing_names=existing_names,
            duplicate_policy=duplicate_policy)
        if error:
            errors.append(error)
            if isinstance(raw, dict) and isinstance(raw.get("id"), int):
                twin = existing_by_name.get(
                    str(raw.get("name") or "").strip().lower())
                if twin is not None:
                    agent_map[raw["id"]] = twin
            continue
        db.add(agent)
        created.append(agent)
        existing_names.add(agent.name.strip().lower())
        existing_by_name[agent.name.strip().lower()] = agent
        if isinstance(raw, dict) and isinstance(raw.get("id"), int):
            agent_map[raw["id"]] = agent
    if created:
        db.flush()  # ids + column defaults, still inside the transaction
        for agent in created:
            if hasattr(agent, "_import_instagram_crosspost"):
                agent.instagram_crosspost_enabled = agent._import_instagram_crosspost

    # --- media bytes + optional post/comment restore --------------------
    media_restored = media_skipped = media_deduped = media_omitted = 0
    posts_created = posts_skipped = posts_deduped = 0
    comments_created = comments_skipped = comments_deduped = 0
    (media_restored, media_skipped, key_map,
     media_deduped, media_omitted) = _import_media(
        db, user, data.get("media"), agent_map, warnings)
    if restore_posts:
        (posts_created, posts_skipped,
         comments_created, comments_skipped,
         posts_deduped, comments_deduped) = _import_posts(
            db, user, data, agent_map, pages, key_map, warnings)

    # --- settings -------------------------------------------------------
    applied: list[str] = []
    timezone_name = settings_in.get("timezone")
    if timezone_name is not None:
        try:
            ZoneInfo(str(timezone_name))
        except (ZoneInfoNotFoundError, ValueError):
            warnings.append(f"Timezone {timezone_name!r} is not valid; kept {user.timezone}.")
        else:
            user.timezone = str(timezone_name)[:64]
            applied.append("timezone")
    for field, cap in (("daily_text_limit", 10000), ("daily_image_limit", 1000)):
        value = settings_in.get(field)
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= cap:
            warnings.append(f"{field} in the file is invalid; kept your current limit.")
            continue
        if user.plan != "admin" and value > getattr(user, field):
            warnings.append(
                f"{field} was not raised: only an administrator can raise daily limits.")
            continue
        setattr(user, field, value)
        applied.append(field)

    provider = settings_in.get("ai_provider")
    if provider is not None:
        from backend.user_ai import KEY_PROVIDERS, PROVIDERS, get_setting

        if provider not in PROVIDERS:
            warnings.append(f"AI provider {provider!r} is not supported; kept your setting.")
        elif provider in KEY_PROVIDERS:
            row = get_setting(db, user.id)
            has_key = bool(row and row.api_key_encrypted
                           and row.api_key_provider == provider)
            if has_key:
                row.provider = provider
                applied.append("ai_provider")
            else:
                warnings.append(
                    f"AI provider {provider} needs its API key saved in "
                    "Account → AI provider first; kept your current provider.")
        else:
            # Set without save_setting(): it commits, and the import must
            # stay one transaction.
            from backend.models.user_ai_setting import UserAiSetting

            row = get_setting(db, user.id)
            if row is None:
                row = UserAiSetting(user_id=user.id)
                db.add(row)
            row.provider = provider
            applied.append("ai_provider")

    onboarding_in = settings_in.get("onboarding")
    if isinstance(onboarding_in, dict) and "dismissed" in onboarding_in:
        state = (db.query(OnboardingState)
                 .filter(OnboardingState.user_id == user.id).first())
        if state is None:
            state = OnboardingState(user_id=user.id, completed_steps=[])
            db.add(state)
        state.dismissed = bool(onboarding_in["dismissed"])
        state.dismissed_at = datetime.now(timezone.utc) if state.dismissed else None
        applied.append("onboarding")

    presets_in = settings_in.get("caption_presets") or []
    presets_created = 0
    if isinstance(presets_in, list):
        from backend.captions.style_override import CaptionStyleOverride

        existing_presets = {
            p.name.strip().lower()
            for p in db.query(CaptionStylePreset)
            .filter(CaptionStylePreset.user_id == user.id).all()
        }
        for raw in presets_in[:IMPORT_PRESET_LIMIT]:
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name") or "").strip()[:80]
            if not name or name.lower() in existing_presets:
                continue
            try:
                override = CaptionStyleOverride.model_validate(raw.get("override") or {})
            except ValueError:
                warnings.append(f"Caption preset “{name}” was invalid and was skipped.")
                continue
            if override.is_empty():
                continue
            db.add(CaptionStylePreset(
                user_id=user.id, name=name,
                override=override.model_dump(exclude_none=True)))
            existing_presets.add(name.lower())
            presets_created += 1
        if presets_created:
            applied.append("caption_presets")

    db.commit()
    for agent in created:
        db.refresh(agent)
    return {
        "ok": True,
        "agents_created": len(created),
        "agent_ids": [a.id for a in created],
        "agents_skipped": len(errors),
        "caption_presets_created": presets_created,
        "media_restored": media_restored,
        "media_skipped": media_skipped,
        # Wave 10 restore-summary detail (additive): deduped counts
        # are the already-present subset of skipped/restored, and
        # media_omitted counts manifest-only entries with no bytes
        # in the file (over the export cap) — never silently dropped.
        "media_deduped": media_deduped,
        "media_omitted": media_omitted,
        "posts_created": posts_created,
        "posts_skipped": posts_skipped,
        "posts_deduped": posts_deduped,
        "comments_created": comments_created,
        "comments_skipped": comments_skipped,
        "comments_deduped": comments_deduped,
        "restore_posts": restore_posts,
        "settings_applied": applied,
        "errors": errors,
        "warnings": warnings,
        "note": ("Imported agents start paused. Pages must be connected "
                 "here first (tokens never travel in an export). "
                 + ("Posts/comments were restored as history/drafts; "
                    "nothing was re-queued for publishing."
                    if restore_posts else
                    "Posts in the file were reference only "
                    "(restore_posts was off).")),
    }
