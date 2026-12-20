"""Unified template catalog for the agent/influencer template picker.

One picker, every registry (2026-12-14 audit item 2): the Agent Builder
used to hardcode 9 legacy quote templates + 3 story styles while the real
bank (22 image templates, 6 video, 12 motion, carousel family) lived
elsewhere. This module is the single source the picker UI, validation,
and legacy-compat derivation all read from.

Families:
- ``quote``    — phase2 quote_image templates (excl. carousel slides)
                 + legacy quote renderer ids (``quote_1_*`` .. ``quote_9_*``,
                 ``twitter_light``/``twitter_dark`` cards).
- ``carousel`` — carousel cover/body/end slide templates.
- ``video``    — deep video templates (``backend/video_pipeline``).
- ``motion``   — motion-design templates (HyperFrames family).
- ``story``    — phase2 story-form templates + legacy story snapshot
                 styles (``twitter_dark``/``twitter_light``/``text_only``).

Selections are stored in ``agent.preferred_templates`` (plain ids; ids are
unique across registries). Legacy fields stay in sync via
:func:`derive_compat`: legacy quote ids selected -> ``quote_template_mix``
weights for the quote renderer; first story id selected ->
``story_template`` for the story snapshot renderer.
"""
from __future__ import annotations

from backend.media_engine.providers.phase2_templates import TEMPLATES
from backend.media_engine.quote_templates import QUOTE_TEMPLATES

LEGACY_QUOTE_LABELS: dict[str, str] = {
    "quote_1_black_serif_big": "Black serif (big)",
    "quote_2_white_minimal_left": "White minimal (left)",
    "quote_3_photo_bold_center": "Photo dark (center bold)",
    "quote_4_photo_bottom_center": "Photo dark (bottom)",
    "quote_5_paper_angle": "Paper angle",
    "quote_6_sunset_serif": "Sunset serif",
    "quote_7_handdrawn": "Handwritten",
    "quote_8_black_center": "Black center",
    "quote_9_white_center": "White center",
    "twitter_light": "Twitter card (light)",
    "twitter_dark": "Twitter card (dark)",
}

LEGACY_STORY_LABELS: dict[str, str] = {
    "twitter_dark": "Dark card",
    "twitter_light": "Light card",
    "text_only": "Text only",
}

# Story snapshot styles the story renderer accepts: legacy card styles
# plus the phase2 story-form templates.
STORY_TEMPLATE_IDS: tuple[str, ...] = (
    "twitter_dark",
    "twitter_light",
    "text_only",
    "story_9_16",
    "story_headline",
)

CAROUSEL_IDS: tuple[str, ...] = ("carousel_cover", "carousel_body", "carousel_end")


def _humanize(key: str) -> str:
    return " ".join(
        w.upper() if len(w) <= 2 else w[:1].upper() + w[1:]
        for w in key.replace("_", "-").split("-")
        if w
    )


def _auto(mode: str, note: str | None = None) -> dict:
    """Picker badge fields (every family, not just motion): whether
    the template renders autonomously today, how, and any honest
    caveat the badge tooltip must carry."""
    return {
        "autonomous": True,
        "autonomous_mode": mode,
        "autonomous_note": note,
        "pool_kind": None,
        "pool_count": None,
        "pool_min_items": None,
    }


def _phase2_item(tid: str) -> dict:
    spec = TEMPLATES[tid]
    return {
        "id": tid,
        "name": spec["name"],
        "description": spec.get("description", ""),
        "preview_path": f"/templates/{tid}/preview",
        **_auto("render", "renders autonomously from the draft copy"),
    }


def _legacy_item(tid: str, label: str, description: str) -> dict:
    return {
        "id": tid,
        "name": label,
        "description": description,
        "preview_path": f"/templates/legacy/{tid}/preview",
        **_auto("render", "renders autonomously from the draft copy"),
    }


def picker_families(pool_counts: dict | None = None) -> list[dict]:
    """Grouped catalog for the picker UI, previews included."""
    from backend.video_pipeline.motion_design import list_motion_templates
    from backend.video_pipeline.video_templates import list_video_templates

    quote = [
        _phase2_item(tid)
        for tid, spec in TEMPLATES.items()
        if spec.get("form") == "quote_image" and tid not in CAROUSEL_IDS
    ]
    quote += [
        _legacy_item(tid, LEGACY_QUOTE_LABELS[tid], "Classic quote renderer style.")
        for tid in QUOTE_TEMPLATES
    ]

    carousel = [
        {**_phase2_item(tid),
         "autonomous_note": "one slide role of the autonomous carousel set "
                            "(cover/body/end render together)"}
        for tid in CAROUSEL_IDS if tid in TEMPLATES
    ]

    video = [
        {
            "id": t["key"],
            "name": t.get("name") or _humanize(t["key"]),
            "description": t.get("description", ""),
            "preview_path": f"/templates/video/{t['key']}/thumbnail",
            **_auto(
                "script",
                "renders autonomously: template skill script, "
                "narration, captions and a visual layer per beat",
            ),
        }
        for t in list_video_templates()
    ]

    from backend.video_pipeline.motion_design import autonomous_status

    motion = []
    for t in list_motion_templates():
        # Wave 3+4: autonomous status mirrors the backend supply
        # registries (script / gateway-art / pool) so picker badges
        # are data-driven, never a hardcoded key list in the
        # frontend. Pool templates annotate with THIS user's pool
        # counts: ready -> Auto-renders; short -> upload reason.
        status = autonomous_status(t["key"], pool_counts)
        motion.append({
            "id": t["key"],
            "name": _humanize(t["key"]),
            "description": t.get("description", ""),
            "preview_path": f"/templates/motion/{t['key']}/thumbnail",
            "autonomous": bool(status["autonomous"]),
            "autonomous_mode": status["mode"],
            # Honest badge caveat: autonomous motion renders are
            # silent today (authored caption timing, no VO/music/SFX
            # mux) even where the playbook grammar calls for sound.
            "autonomous_note": status["note"] or (
                "silent render: authored caption timing, "
                "no voiceover or music yet"
            ),
            "pool_kind": status["pool_kind"],
            "pool_count": status["pool_count"],
            "pool_min_items": status["pool_min_items"],
        })

    story = [
        _phase2_item(tid)
        for tid, spec in TEMPLATES.items()
        if spec.get("form") == "story"
    ]
    story += [
        _legacy_item(tid, label, "Story snapshot card style.")
        for tid, label in LEGACY_STORY_LABELS.items()
    ]

    return [
        {"id": "quote", "label": "Quote / Image", "templates": quote},
        {"id": "carousel", "label": "Carousel", "templates": carousel},
        {"id": "video", "label": "Video", "templates": video},
        {"id": "motion", "label": "Motion", "templates": motion},
        {"id": "story", "label": "Story", "templates": story},
    ]


def all_template_ids() -> set[str]:
    """Every selectable template id across all registries."""
    ids: set[str] = set(TEMPLATES) | set(QUOTE_TEMPLATES) | set(LEGACY_STORY_LABELS)
    try:
        from backend.video_pipeline.motion_design import list_motion_templates
        from backend.video_pipeline.video_templates import list_video_templates

        ids |= {t["key"] for t in list_video_templates()}
        ids |= {t["key"] for t in list_motion_templates()}
    except Exception:  # registries are local data; never block validation
        pass
    return ids


def motion_template_ids() -> set[str]:
    """Ids in the motion-design family (HyperFrames templates)."""
    try:
        from backend.video_pipeline.motion_design import list_motion_templates

        return {t["key"] for t in list_motion_templates()}
    except Exception:  # registries are local data; never block selection
        return set()


def video_template_ids() -> set[str]:
    """Ids in the deep video-template family."""
    try:
        from backend.video_pipeline.video_templates import list_video_templates

        return {t["key"] for t in list_video_templates()}
    except Exception:
        return set()


def template_family(template_id: str) -> str | None:
    """Picker family for one id: ``"motion"`` / ``"video"`` / ``None``.

    Only the two video-producing families are resolved here — the
    autonomous motion/video pipeline (``backend/orchestrator/
    motion_video.py``) is the caller; quote/carousel/story ids return
    ``None`` because the scheduler's existing paths own them.
    """
    tid = str(template_id or "")
    if tid in motion_template_ids():
        return "motion"
    if tid in video_template_ids():
        return "video"
    return None


def unknown_template_ids(selected: list[str]) -> list[str]:
    from backend.wave4 import parse_user_style_id

    known = all_template_ids()
    # user_style:<id>:<base> ids are validated structurally here; ownership
    # is enforced when the style is listed/rendered (another user's style
    # resolves to the plain base template, never their colours).
    return [t for t in selected if t not in known and parse_user_style_id(str(t)) is None]


def derive_compat(selected: list[str]) -> tuple[dict, str | None]:
    """Map a picker selection onto the legacy renderer fields.

    Returns ``(quote_template_mix, story_template)``. The quote mix only
    carries legacy renderer ids (weight 1 when selected, 0 otherwise) —
    phase2 quote templates are picked via ``preferred_templates`` by the
    adapt step, not the legacy quote renderer. ``story_template`` is the
    first selected story style, or ``None`` when none was selected (the
    caller keeps the existing/default value).
    """
    chosen = [str(t) for t in (selected or [])]
    quote_mix = {tid: (1 if tid in chosen else 0) for tid in QUOTE_TEMPLATES}
    story = next((t for t in chosen if t in STORY_TEMPLATE_IDS), None)
    return quote_mix, story
