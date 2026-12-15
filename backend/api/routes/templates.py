"""Template bank API — 22 templates (Phase 2 originals + bank expansion).

Lists the templates with full registry metadata (family, engines, sizes,
fonts, palette, preview text, carousel membership) and renders a live
preview PNG per template (Pillow, local, no keys). The frontend Templates
page uses these previews; the same template ids exist in the Satori route
for the browser-side renderer.

Preview query params (all optional): ``text``, ``background``, ``text_color``,
``accent``, ``watermark`` (handle text), ``watermark_enabled`` (true/false),
``watermark_position``. ``GET /templates/carousel/set`` renders a whole
carousel (cover + body slides + end) as a JSON list of preview URLs.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from backend.media_engine.providers.phase2_templates import (
    TEMPLATES,
    render_carousel_set,
    render_template,
)
from backend.security.auth import require_user
from backend.video_pipeline.video_templates import (
    get_video_template,
    list_video_templates,
    thumbnail_path,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# P4 — deep video templates (visual systems, not quote templates).
# Defined BEFORE the /{template_id}/preview route so "/video" is never
# captured as a template id.
# ---------------------------------------------------------------------------

@router.get("/video")
def list_video_templates_route(request: Request) -> dict:
    """List the deep video templates with their visual grammar, pipeline
    settings and thumbnail URLs. Thumbnails are real frames from each
    template's proof render (see backend/video_pipeline/thumbnails/)."""
    require_user(request)
    return {"templates": list_video_templates()}


@router.get("/video/{key}/thumbnail")
def video_template_thumbnail(key: str, request: Request) -> Response:
    """Serve a template's thumbnail: a real frame from its proof render.

    404 when the template is unknown or its thumbnail has not been
    rendered yet — never a placeholder image.
    """
    require_user(request)
    try:
        get_video_template(key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    path = thumbnail_path(key)
    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"No thumbnail rendered yet for video template {key!r} — "
            "run scripts/render_video_template_proofs.py",
        )
    return Response(content=path.read_bytes(), media_type="image/jpeg")


def _entry(tid: str, spec: dict) -> dict:
    carousel_set = (
        ["carousel_cover", "carousel_body", "carousel_end"]
        if spec.get("is_carousel_family")
        else None
    )
    return {
        "id": tid,
        "name": spec["name"],
        "size": list(spec["size"]),
        "form": spec["form"],
        "description": spec["description"],
        "family": spec.get("family"),
        "fonts": spec.get("fonts", []),
        "palette": spec.get("palette", {}),
        "preview_text": spec.get("preview_text", "Hello, world."),
        "engines": spec.get("engines", ["pillow"]),
        "is_carousel_family": bool(spec.get("is_carousel_family")),
        "carousel_set": carousel_set,
        "slide_role": spec.get("slide_role"),
        "spec_ref": spec.get("spec_ref"),
        "preview_url": f"/api/templates/{tid}/preview",
    }


@router.get("/picker")
def template_picker(request: Request) -> dict:
    """Unified picker catalog: every family, human names, preview paths.

    Quote/Image, Carousel, Video, Motion, Story — the Agent Builder,
    agent editor and influencer wizards all render this one catalog.
    """
    require_user(request)
    from backend.template_catalog import picker_families

    return {"families": picker_families()}


@router.get("/legacy/{template_id}/preview")
def legacy_template_preview(template_id: str, request: Request) -> Response:
    """Preview PNG for a legacy quote/story renderer style.

    Legacy ids (``quote_1_*`` .. ``quote_9_*``, ``twitter_light``,
    ``twitter_dark``, ``text_only``) predate the phase2 registry and have
    no registry preview; render the same sample the picker shows for
    every other family.
    """
    require_user(request)
    from backend.media_engine.providers.renderer import PillowRenderer
    from backend.template_catalog import LEGACY_QUOTE_LABELS, LEGACY_STORY_LABELS

    if template_id not in LEGACY_QUOTE_LABELS and template_id not in LEGACY_STORY_LABELS:
        raise HTTPException(status_code=404, detail=f"Unknown legacy template {template_id!r}")
    renderer = PillowRenderer()
    sample = "Every tune tells a story, but most analyzers never say a word."
    if template_id in {"twitter_light", "twitter_dark", "text_only"}:
        result = renderer.render_twitter_style(
            text=sample,
            title=None,
            display_name="Influencer",
            handle="@influencer",
            verified=True,
            template=template_id,
            size=(1080, 1350),
        )
    else:
        result = renderer.render_quote_image(
            text=sample, attribution=None, size=(1080, 1350), template=template_id
        )
    return Response(content=result.png_bytes, media_type="image/png")


@router.get("")
def list_templates(request: Request) -> dict:
    require_user(request)
    return {"templates": [_entry(tid, spec) for tid, spec in TEMPLATES.items()]}


@router.get("/carousel/set")
def carousel_set(request: Request, title: str | None = None, items: str | None = None,
                 cta: str | None = None, style: str | None = None,
                 keyword: str | None = None, hook_formula: str = "numbered") -> dict:
    """Render a carousel set: cover + one body slide per item + end slide.

    ``items`` is a ``|``-separated list of body-slide headings. Returns the
    slide ids, roles and sizes; each slide previews via its own preview URL.

    P2 extension: pass ``style`` (general|educational|tutorial) to build
    the full slide set (cover, second-hook, stake, body per idea, proof,
    summary, end) via ``backend/orchestrator/carousel.py`` — ``items`` may
    then be ``Heading: body`` pairs — with the keyword CTA on the end
    slide. Without ``style`` the original cover+body+end behaviour is
    unchanged.
    """
    require_user(request)
    if style:
        from backend.media_engine.providers.phase2_templates import render_carousel_full_set
        from backend.orchestrator.carousel import build_carousel

        item_list = [i.strip() for i in (items or "One idea per slide").split("|") if i.strip()]
        ideas = []
        for item in item_list:
            if ":" in item:
                heading, body = item.split(":", 1)
                ideas.append({"heading": heading.strip(), "body": body.strip()})
            else:
                ideas.append({"heading": item, "body": ""})
        try:
            carousel = build_carousel(
                topic=(title or "Carousel title").strip(), ideas=ideas,
                keyword=keyword, style=style, hook_formula=hook_formula,
            )
            results = render_carousel_full_set(
                slides=[{"role": s.role, "heading": s.heading, "body": s.body}
                        for s in carousel.slides]
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "slides": [
                {
                    "id": slide.template_id,
                    "role": slide.role,
                    "size": list(TEMPLATES[slide.template_id]["size"]),
                    "bytes": len(result.png_bytes),
                    "word_count": slide.word_count,
                    "preview_url": f"/api/templates/{slide.template_id}/preview",
                }
                for slide, result in zip(carousel.slides, results)
            ],
            "keyword": carousel.keyword,
            "hook_formula": carousel.hook_formula,
            "cover_hook": carousel.cover_hook,
            "total_slides": carousel.total_slides,
        }
    item_list = [i.strip() for i in (items or "One idea per slide").split("|") if i.strip()]
    try:
        results = render_carousel_set(
            title=(title or "Carousel title").strip(),
            items=item_list,
            cta=(cta or "Save this for later.").strip(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    roles = ["cover"] + ["body"] * len(item_list) + ["end"]
    ids = ["carousel_cover"] + ["carousel_body"] * len(item_list) + ["carousel_end"]
    return {
        "slides": [
            {
                "id": slide_id,
                "role": role,
                "size": list(TEMPLATES[slide_id]["size"]),
                "bytes": len(result.png_bytes),
                "preview_url": f"/api/templates/{slide_id}/preview",
            }
            for slide_id, role, result in zip(ids, roles, results)
        ]
    }


@router.get("/{template_id}/preview")
def preview_template(template_id: str, request: Request, text: str | None = None,
                     background: str | None = None, text_color: str | None = None,
                     accent: str | None = None, watermark: str | None = None,
                     watermark_enabled: bool | None = None,
                     watermark_position: str | None = None) -> Response:
    require_user(request)
    spec = TEMPLATES.get(template_id)
    sample = (spec or {}).get("preview_text", "Hello, world.")
    kwargs: dict = {
        "display_name": "Influencer",
        "handle": "@influencer",
    }
    if background:
        kwargs["background"] = background
    if text_color:
        kwargs["text_color"] = text_color
    if accent:
        kwargs["accent"] = accent
    if watermark:
        kwargs["watermark_text"] = watermark
    if watermark_enabled is not None:
        kwargs["watermark_enabled"] = watermark_enabled
    if watermark_position:
        kwargs["watermark_position"] = watermark_position
    try:
        result = render_template(
            template_id,
            text=(text or "").strip() or sample,
            **kwargs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=result.png_bytes, media_type="image/png")
