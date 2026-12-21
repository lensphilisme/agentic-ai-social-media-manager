"""P2 — screenshot-repost feature (shared service).

One code path for every screenshot-repost flow: the Manual Studio route
(``POST /manual/screenshot-repost``), the influencer endpoint
(``POST /influencers/{id}/screenshot``), and the autonomous orchestrator
(``graph_v2`` screenshot mode). Rules enforced here, not just documented:

- **Public-URL-only capture.** URL validation is the strict one from
  ``backend/orchestrator/screenshots.py`` (no file:// via the API, no
  private hosts). Login-walled pages are refused with a clear error.
  Capture is element-aware (post element first, viewport fallback) at
  1080x1350 so the handle + timestamp stay in the frame — NEVER cropped
  out. Handle/timestamp visibility is best-effort (no OCR); the UI shows
  the preview so the user confirms before posting.
- **Caption-must-add.** The repost ALWAYS needs the influencer's own
  caption: empty is rejected (400), and the caption is 1-2 sentences —
  a reaction, a reframing, or a genuine question — that adds something
  the screenshot doesn't already say. It must not repeat the screenshot
  text (the judge scores the caption; the screenshot text itself is not
  OCR'd, so repetition against the image is a UI/human check).
- **Credit line required.** "via @handle on <Platform>" — author +
  platform. The handle/platform are derived from the URL when possible
  (``derive_source``); otherwise the caller must supply ``handle``.
  The judge hard-fails any repost draft with no credit line
  (``score_draft(..., require_credit=True)``).
- **Frequency guard: max ~1 screenshot-repost in 5 posts per influencer.**
  The 2nd repost inside a 5-post window is refused with a clear message
  naming how many original posts to write first.
- **Image/story form only.** A screenshot-repost is never a text post —
  see ``adapt_screenshot_repost`` in ``backend/orchestrator/adapt.py``.

Marker: a repost Post carries ``content_type="screenshot_repost"`` and
its ChannelAsset rows carry ``source="screenshot"`` + ``source_url``.
The guard counts a post as a repost on either marker, so reposts made
through the older Phase 2 endpoint (assets only) count too.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from backend.models.channel_asset import ChannelAsset
from backend.validation import validate_scheduled_time
from backend.models.post import Post
from backend.orchestrator.judge import CREDIT_LINE_RE, score_draft
from backend.orchestrator.screenshots import capture_post_screenshot, validate_screenshot_url

# Screenshot-repost cadence: at most one repost in any window of this
# many recent posts per influencer (playbook §12 / facebook-x.md §3).
SCREENSHOT_WINDOW = 5
# Post content_type marking a screenshot-repost (see module docstring).
SCREENSHOT_CONTENT_TYPE = "screenshot_repost"

# Host suffix -> platform display name. Unknown hosts get platform None
# (the credit line then names the author only).
_SOURCE_PLATFORMS: dict[str, str] = {
    "x.com": "X",
    "twitter.com": "X",
    "facebook.com": "Facebook",
    "instagram.com": "Instagram",
    "reddit.com": "Reddit",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "tiktok.com": "TikTok",
    "threads.net": "Threads",
    "linkedin.com": "LinkedIn",
    "bsky.app": "Bluesky",
}

# Sentence split: a sentence ends on . ! ? followed by whitespace and a
# capital (or end of text). A decimal such as "3.8" does not split — the
# period is followed by a digit, not a capital.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(\[])")


class ScreenshotFrequencyBlocked(ValueError):
    """Raised when the 1-in-5 screenshot-repost guard refuses a repost."""

    def __init__(self, posts_needed: int):
        noun = "post" if posts_needed == 1 else "posts"
        super().__init__(
            "Screenshot reposts are capped at 1 in 5 posts — post "
            f"{posts_needed} more original {noun} first"
        )
        self.posts_needed = posts_needed


def derive_source(url: str) -> dict:
    """Derive {platform, handle} from a public post URL (best-effort).

    Handle patterns: x.com/<handle>/status/<id>, instagram.com/<handle>/,
    reddit.com/user/<handle>/... (or /u/<handle>/), facebook.com/<handle>/
    posts/..., tiktok.com/@<handle>/video/..., threads.net/@<handle>/...,
    youtube.com/@<handle>/... . Returns handle=None / platform=None when
    the URL does not carry them — callers must then require a supplied
    handle instead of guessing one.
    """
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    platform = None
    for suffix, name in _SOURCE_PLATFORMS.items():
        if host == suffix or host.endswith("." + suffix):
            platform = name
            break
    segments = [s for s in (parsed.path or "").split("/") if s]
    handle = None
    if segments:
        first = segments[0]
        if first.lower() in {"user", "u"} and len(segments) > 1:
            handle = segments[1]
        elif first.startswith("@"):
            handle = first[1:]
        elif platform in {"X", "Facebook", "Instagram", "TikTok", "Threads", "YouTube", "Reddit"}:
            # First path segment is the author on these platforms
            # (x.com/<handle>/status/…, instagram.com/<handle>/…,
            # facebook.com/<handle>/posts/…, tiktok.com/@<handle>/…,
            # reddit.com/r/<sub>/… is NOT an author — excluded below).
            if first.lower() == "r":
                handle = None
            elif platform == "Reddit" and first.lower() not in {"user", "u"}:
                handle = None
            else:
                handle = first
        if handle:
            handle = handle.lstrip("@")
    return {"platform": platform, "handle": handle or None}


def credit_line_for(url: str, handle: str | None = None) -> str:
    """Build the required credit line: "via @handle on <Platform>".

    The handle comes from the URL when derivable, else from the caller's
    supplied ``handle``. Raises ValueError when no handle is available
    either way — the caller must ask the user for it, never invent one.
    When the platform is unknown the line names the author only.
    """
    source = derive_source(url)
    author = (handle or "").strip().lstrip("@") or source["handle"]
    if not author:
        raise ValueError(
            "Could not determine the source author from the URL — "
            "supply the author's handle (e.g. handle='NASA') so the "
            "repost can credit them"
        )
    if source["platform"]:
        return f"via @{author} on {source['platform']}"
    return f"via @{author}"


def has_credit_line(text: str) -> bool:
    """True when ``text`` carries a "via @handle" credit line."""
    return bool(CREDIT_LINE_RE.search(text or ""))


def sentence_count(text: str) -> int:
    """Number of sentences in ``text`` (decimal-safe split)."""
    stripped = (text or "").strip()
    if not stripped:
        return 0
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(stripped) if p.strip()]
    return max(1, len(parts))


def validate_repost_caption(caption: str) -> str:
    """Validate a screenshot-repost caption. Returns the cleaned caption.

    Empty captions are rejected (a repost without the influencer's own
    words is just re-uploading), and the caption is capped at 1-2
    sentences — the reaction / reframing / question move from
    facebook-x.md §3. Raises ValueError with a clear message.
    """
    text = (caption or "").strip()
    if not text:
        raise ValueError(
            "A screenshot repost needs the influencer's own caption — "
            "an empty caption is not a repost, it is just re-uploading"
        )
    count = sentence_count(text)
    if count > 2:
        raise ValueError(
            f"Screenshot-repost captions are 1-2 sentences (got {count}) — "
            "one reaction, reframing, or genuine question that adds "
            "something the screenshot doesn't already say"
        )
    return text


def build_repost_text(caption: str, credit_line: str) -> str:
    """Full post text: the influencer's caption + the credit line."""
    return f"{caption.strip()}\n\n{credit_line.strip()}"


def judge_repost_caption(full_text: str, *, guardrails: dict | None = None, topic: str | None = None, language: str | None = None) -> dict:
    """Judge-score a screenshot-repost draft (caption + credit line).

    Same deterministic judge as every AI draft (hook, AI tells,
    swap-the-noun) plus the P2 credit requirement: no credit line is a
    hard fail. A failing caption is held, never published.
    """
    return score_draft(
        full_text or "",
        guardrails=guardrails or {},
        topic=topic,
        require_credit=True,
        language=language,
    )


# ---------------------------------------------------------------------------
# Frequency guard
# ---------------------------------------------------------------------------

def recent_repost_positions(
    db: Session, agent_id: int, window: int = SCREENSHOT_WINDOW,
    exclude_post_ids: set[int] | None = None,
) -> list[int]:
    """Positions (0 = newest) of screenshot-reposts in the agent's recent posts.

    A post counts as a repost when its content_type is
    "screenshot_repost" or a ChannelAsset with source="screenshot"
    points at it (the Phase 2 endpoint marked assets only).
    ``exclude_post_ids`` skips posts the caller already knows about —
    the orchestrator excludes the Post its own publish node just
    created, so a run never blocks itself.
    """
    posts = (
        db.query(Post)
        .filter(Post.agent_id == agent_id)
        .order_by(Post.id.desc())
        .limit(window)
        .all()
    )
    if not posts:
        return []
    excluded = set(exclude_post_ids or set())
    asset_post_ids = {
        row[0]
        for row in db.query(ChannelAsset.post_id)
        .filter(ChannelAsset.agent_id == agent_id, ChannelAsset.source == "screenshot")
        .all()
        if row[0] is not None
    }
    return [
        i
        for i, post in enumerate(posts)
        if post.id not in excluded
        and (post.content_type == SCREENSHOT_CONTENT_TYPE or post.id in asset_post_ids)
    ]


def check_frequency_guard(
    db: Session, agent_id: int, window: int = SCREENSHOT_WINDOW,
    exclude_post_ids: set[int] | None = None,
) -> None:
    """Enforce max ~1 screenshot-repost in ``window`` posts per influencer.

    Raises ScreenshotFrequencyBlocked naming how many original posts the
    influencer must write first. The newest repost at position ``i``
    (0 = newest) leaves the window after ``window - i`` original posts.
    """
    positions = recent_repost_positions(db, agent_id, window=window, exclude_post_ids=exclude_post_ids)
    if positions:
        raise ScreenshotFrequencyBlocked(posts_needed=window - min(positions))


# ---------------------------------------------------------------------------
# Creation (shared by the manual route, the influencer endpoint, the graph)
# ---------------------------------------------------------------------------

def image_targets_for_pages(pages: list) -> list[tuple]:
    """(page, form) pairs for pages accepting image posts/stories.

    A screenshot-repost is an image-post/story form ONLY — never a text
    post. ``quote_image`` is preferred; a channel that only accepts
    ``story`` gets the story form. Pages accepting neither are skipped.
    """
    from backend.orchestrator.adapt import forms_for_platform

    targets = []
    for page in pages:
        forms = forms_for_platform(str(getattr(page, "platform", "") or ""))
        if "quote_image" in forms:
            targets.append((page, "quote_image"))
        elif "story" in forms:
            targets.append((page, "story"))
    return targets


def create_screenshot_repost(
    db: Session,
    *,
    agent,
    pages: list,
    caption: str,
    credit_line: str,
    source_url: str,
    media_url: str,
    scheduled_time: datetime | None = None,
    publish_now: bool = False,
    default_scheduled: bool = False,
) -> list[Post]:
    """Create the Post + ChannelAsset rows for a screenshot-repost.

    ``pages`` are the influencer's selected pages; only image/story
    channels receive the repost. ``media_url`` is the captured screenshot
    preview URL (``/media-files/...``). Scheduling reuses the existing
    scheduled-Post mechanism: publish-now queues + dispatches, a future
    scheduled_time schedules, otherwise the posts are drafts — unless
    ``default_scheduled`` (the influencer endpoint's legacy behaviour:
    approved + scheduled with no time). Returns the created Posts.
    """
    from backend.security.guardrails import validate_post

    text = build_repost_text(caption, credit_line)
    issues = validate_post(text=text, guardrails=dict(getattr(agent, "guardrails", None) or {}))
    if issues:
        raise ValueError(f"Guardrail violation: {', '.join(issues)}")
    if scheduled_time is not None and not publish_now:
        scheduled_time = validate_scheduled_time(scheduled_time)
    if publish_now and scheduled_time is not None:
        raise ValueError("Choose either publish now or a scheduled time, not both")

    targets = image_targets_for_pages(pages)
    if not targets:
        raise ValueError("No selected channel accepts image posts or stories")
    approved = bool(publish_now or scheduled_time is not None or default_scheduled)
    if publish_now:
        status = "queued"
    elif scheduled_time is not None or default_scheduled:
        status = "scheduled"
    else:
        status = "draft"
    created: list[Post] = []
    for page, form in targets:
        post = Post(
            agent_id=agent.id,
            page_id=int(page.id),
            content=text,
            media_url=media_url,
            media_urls=[media_url],
            content_type=SCREENSHOT_CONTENT_TYPE,
            scheduled_time=None if publish_now else scheduled_time,
            post_status=status,
            approved=approved,
            approved_at=datetime.now(timezone.utc) if approved else None,
        )
        db.add(post)
        db.flush()
        asset = ChannelAsset(
            user_id=agent.user_id,
            agent_id=agent.id,
            post_id=post.id,
            platform=str(getattr(page, "platform", "") or ""),
            page_id=int(page.id),
            form=form,
            template_id=None,
            media_path=media_url,
            text=text,
            source="screenshot",
            source_url=source_url,
            status="scheduled",
        )
        db.add(asset)
        created.append(post)
    db.commit()
    for post in created:
        db.refresh(post)
    if publish_now:
        from backend.publishing import dispatch_post

        for post in created:
            dispatch_post(post.id)
            db.refresh(post)
    return created


def capture_and_store(
    *,
    url: str,
    user_id: int,
) -> tuple[str, dict]:
    """Capture a post screenshot and store it as local media.

    Returns ``(preview_url, report)`` — the ``/media-files/...`` URL the
    frontend shows as the preview, and the capture report (method,
    selector, honesty note). Raises ValueError for invalid URLs and
    RuntimeError when the capture fails or the page needs login.
    """
    from backend.media_engine.storage import get_media_storage

    validate_screenshot_url(url, allow_file=False)
    tmp_path = Path(f"/tmp/screenshot-repost-{uuid.uuid4().hex[:8]}.png")
    try:
        path, report = capture_post_screenshot(url=url, output_path=tmp_path)
        png_bytes = path.read_bytes()
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    storage = get_media_storage()
    preview_url = storage.put_png(
        key=f"screenshots/user_{user_id}/{uuid.uuid4().hex[:12]}.png",
        png_bytes=png_bytes,
    )
    return preview_url, report
