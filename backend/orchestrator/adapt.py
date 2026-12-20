"""Phase 2 — content adaptation: one approved draft -> one asset per channel.

The influencer writes once; the adapt step turns the draft into one asset
per selected page, each in that channel's own form. A form a channel does
not accept is never produced for it — the matrix below is the rule, and
``adapt_draft`` is a pure function so it can be tested without a DB.

Forms:
- ``text`` — a plain text post (Facebook feed, X, Threads, LinkedIn).
- ``quote_image`` — the draft rendered as a template PNG (image-first
  channels: Instagram photo posts, TikTok photo mode, X/Threads image posts).
- ``story`` — a 9:16 story variant (Facebook/Instagram stories).

The AI picks the template per post from the influencer's preferred
templates (``agent.preferred_templates``); an empty preference list falls
back to the per-form defaults. Quote-with-text posts are ALWAYS template
PNGs — AI image generation is never used for them (see
``backend/media_engine/ai_image.py``).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Channel -> forms it accepts. A channel never receives a form it does not
# list here. Unknown platforms fall back to ["text", "quote_image"].
CHANNEL_FORM_MATRIX: dict[str, list[str]] = {
    "facebook": ["text", "quote_image", "story"],
    "instagram": ["quote_image", "story"],
    "tiktok": ["quote_image", "story"],
    "x": ["text", "quote_image"],
    "twitter": ["text", "quote_image"],
    "threads": ["text", "quote_image"],
    "youtube": ["text", "quote_image"],
    "linkedin": ["text", "quote_image"],
    "bluesky": ["text", "quote_image"],
}

# Forms a screenshot-repost may take (P2). A repost is an image-post /
# story form ONLY — never a text post. A text-only channel never receives
# one; see adapt_screenshot_repost.
SCREENSHOT_REPOST_FORMS: tuple[str, ...] = ("quote_image", "story")

# Default template per form when the influencer has no preference.
DEFAULT_TEMPLATE: dict[str, str] = {
    "quote_image": "quote",
    "story": "story_9_16",
    "text": "",
}

# Which template ids belong to which form (see phase2_templates.TEMPLATES
# + template_catalog legacy ids). Carousel slides are their own form.
TEMPLATE_FORMS: dict[str, str] = {
    "quote": "quote_image",
    "x_post": "quote_image",
    "x_post_light": "quote_image",
    "x_post_square": "quote_image",
    "bold_type": "quote_image",
    "minimal": "quote_image",
    "minimal_dark": "quote_image",
    "minimal_white": "quote_image",
    "serif_quote": "quote_image",
    "portrait_quote": "quote_image",
    "news_headline": "quote_image",
    "gradient_bar": "quote_image",
    "gradient_top_bar": "quote_image",
    "stat_card": "quote_image",
    "question_card": "quote_image",
    "question_binary": "quote_image",
    # Carousel slides are the carousel family (picker catalog), NOT
    # standalone quote images: selecting a slide template must never
    # hijack the feed quote render. adapt_carousel builds the set.
    "carousel_cover": "carousel",
    "carousel_body": "carousel",
    "carousel_end": "carousel",
    "mono_type": "quote_image",
    "story_9_16": "story",
    "story_headline": "story",
    # Legacy picker ids (template_catalog): same forms as their
    # phase2 counterparts, so a legacy selection is honoured by the
    # adapt step instead of silently falling back to the default.
    "quote_1_black_serif_big": "quote_image",
    "quote_2_white_minimal_left": "quote_image",
    "quote_3_photo_bold_center": "quote_image",
    "quote_4_photo_bottom_center": "quote_image",
    "quote_5_paper_angle": "quote_image",
    "quote_6_sunset_serif": "quote_image",
    "quote_7_handdrawn": "quote_image",
    "quote_8_black_center": "quote_image",
    "quote_9_white_center": "quote_image",
    "twitter_light": "quote_image",
    "twitter_dark": "quote_image",
    "text_only": "story",
}


@dataclass
class AdaptedAssetSpec:
    platform: str
    page_id: int
    form: str
    template_id: str
    text: str
    # Long-form series info (None when the draft is a single post).
    series_id: str | None = None
    series_part: int | None = None
    series_total: int | None = None
    # Source of the asset: "draft" (orchestrator draft) or "screenshot"
    # (screenshot-repost — the image is a captured post, not a template
    # render). source_url is the captured post's public URL, if any.
    source: str = "draft"
    source_url: str | None = None
    # P2 carousel info (None when the asset is not a carousel slide).
    carousel_role: str | None = None
    carousel_index: int | None = None
    carousel_total: int | None = None
    carousel_keyword: str | None = None


def forms_for_platform(platform: str) -> list[str]:
    """Forms a channel accepts. Unknown platforms get text + quote_image."""
    return list(CHANNEL_FORM_MATRIX.get((platform or "").lower(), ["text", "quote_image"]))


def pick_template(*, form: str, preferred_templates: list[str] | None, seed: str = "") -> str:
    """Pick a template for a form from the influencer's preferences.

    All preferred templates matching the form rotate deterministically
    by seed (draft text), so multi-select actually varies per post.
    Otherwise the per-form default. Text posts need no template.
    """
    if form == "text":
        return ""
    matches = []
    for template_id in (preferred_templates or []):
        template_id = str(template_id)
        base = template_id.split(":", 2)[2] if template_id.startswith("user_style:") and template_id.count(":") >= 2 else template_id
        if TEMPLATE_FORMS.get(base) == form and template_id not in matches:
            matches.append(template_id)
    if matches:
        if len(matches) == 1 or not seed:
            return matches[0]
        import hashlib
        return matches[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(matches)]
    return DEFAULT_TEMPLATE.get(form, "")


def adapt_draft(
    *,
    draft_text: str,
    pages: list[dict],
    preferred_templates: list[str] | None = None,
    series_id: str | None = None,
    series_part: int | None = None,
    series_total: int | None = None,
) -> list[AdaptedAssetSpec]:
    """Build one asset spec per selected page, each in its channel's form.

    ``pages`` is a list of ``{"id": int, "platform": str}`` dicts (the
    influencer's selected pages). A page whose platform accepts no form
    produces nothing. The same draft text goes to every channel — the form
    and template differ, the message does not.
    """
    text = (draft_text or "").strip()
    if not text:
        return []
    specs: list[AdaptedAssetSpec] = []
    for page in pages:
        platform = str(page.get("platform") or "").lower()
        page_id = int(page.get("id") or 0)
        if page_id <= 0:
            continue
        for form in forms_for_platform(platform):
            specs.append(
                AdaptedAssetSpec(
                    platform=platform,
                    page_id=page_id,
                    form=form,
                    template_id=pick_template(form=form, preferred_templates=preferred_templates, seed=text),
                    text=text,
                    series_id=series_id,
                    series_part=series_part,
                    series_total=series_total,
                )
            )
    return specs


def adapt_carousel(
    *,
    carousel,
    pages: list[dict],
    preferred_templates: list[str] | None = None,
) -> list[AdaptedAssetSpec]:
    """Adapt a P2 carousel into one multi-image asset per selected page.

    A carousel is a multi-image ``quote_image`` form — never a text post.
    Every selected page gets one spec per slide, each in the slide's own
    carousel template (cover/body/end), in slide order. ``carousel`` is a
    ``backend.orchestrator.carousel.Carousel`` (or anything with
    ``.slides`` of objects/dicts carrying role/template_id/heading/body
    and ``.keyword``). Pages whose platform does not accept
    ``quote_image`` get nothing.
    """
    slides = list(getattr(carousel, "slides", None) or [])
    if not slides:
        return []
    keyword = getattr(carousel, "keyword", None)
    specs: list[AdaptedAssetSpec] = []
    for page in pages:
        platform = str(page.get("platform") or "").lower()
        page_id = int(page.get("id") or 0)
        if page_id <= 0 or "quote_image" not in forms_for_platform(platform):
            continue
        for slide in slides:
            if isinstance(slide, dict):
                role = str(slide.get("role") or "body")
                template_id = str(slide.get("template_id") or "carousel_body")
                heading = str(slide.get("heading") or "")
                body = str(slide.get("body") or "")
                index = int(slide.get("index") or 0)
            else:
                role = str(getattr(slide, "role", "body") or "body")
                template_id = str(getattr(slide, "template_id", "carousel_body") or "carousel_body")
                heading = str(getattr(slide, "heading", "") or "")
                body = str(getattr(slide, "body", "") or "")
                index = int(getattr(slide, "index", 0) or 0)
            specs.append(AdaptedAssetSpec(
                platform=platform, page_id=page_id, form="quote_image",
                template_id=template_id,
                text=f"{heading}\n\n{body}".strip(),
                carousel_role=role, carousel_index=index,
                carousel_total=len(slides),
                carousel_keyword=str(keyword) if keyword else None,
            ))
    return specs


def adapt_screenshot_repost(
    *,
    caption: str,
    credit_line: str,
    pages: list[dict],
    source_url: str | None = None,
) -> list[AdaptedAssetSpec]:
    """Adapt a screenshot-repost (caption + credit line) per channel.

    The repost is an image-post/story form ONLY — never a text post, so
    a text-only channel never receives it. Each spec carries
    ``source="screenshot"`` and the captured post's ``source_url``; the
    rendered media is the captured screenshot PNG (callers attach it),
    not a template render — ``template_id`` is "" for these specs.
    """
    text = f"{(caption or '').strip()}\n\n{(credit_line or '').strip()}".strip()
    if not (caption or "").strip():
        return []  # a repost without the influencer's own caption is not a repost
    if not text:
        return []
    specs: list[AdaptedAssetSpec] = []
    for page in pages:
        platform = str(page.get("platform") or "").lower()
        page_id = int(page.get("id") or 0)
        if page_id <= 0:
            continue
        for form in forms_for_platform(platform):
            if form not in SCREENSHOT_REPOST_FORMS:
                continue
            specs.append(
                AdaptedAssetSpec(
                    platform=platform,
                    page_id=page_id,
                    form=form,
                    template_id="",
                    text=text,
                    source="screenshot",
                    source_url=source_url,
                )
            )
    return specs


def adapt_series_parts(
    *,
    parts: list[dict],
    series_id: str,
    pages: list[dict],
    preferred_templates: list[str] | None = None,
) -> list[AdaptedAssetSpec]:
    """Adapt every part of a long-form series (part n of m) per channel."""
    specs: list[AdaptedAssetSpec] = []
    total = len(parts)
    for part in parts:
        text = str(part.get("text") or "").strip()
        if not text:
            continue
        index = int(part.get("index") or 0)
        label = f"Part {index} of {total}"
        specs.extend(
            adapt_draft(
                draft_text=f"{label}\n\n{text}",
                pages=pages,
                preferred_templates=preferred_templates,
                series_id=series_id,
                series_part=index,
                series_total=total,
            )
        )
    return specs
