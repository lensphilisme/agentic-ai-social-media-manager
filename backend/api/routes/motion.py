"""Motion-design render family API (read-only list/detail).

The vendored studio system at ``motion-design/`` — a LOCAL render family
(HTML+GSAP templates rendered by HyperFrames), separate from the AI-video
prompt registry (``GET /templates/video``). No render is triggered here;
``backend/video_pipeline/motion_design.py`` owns build/render.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from backend.errors import safe_error_message

from backend.security.auth import require_user
from backend.video_pipeline.motion_design import (
    MotionTemplateNotFoundError,
    check_prerequisites,
    get_motion_template,
    list_motion_skills,
    list_motion_templates,
    motion_thumbnail_path,
    shared_workflow_skills,
)

router = APIRouter()


@router.get("/motion")
def list_motion_templates_route(request: Request) -> dict:
    """List the vendored motion templates + skills + prerequisites.

    Each template carries its OWN skills; the shared workflow skills
    (the map's 18-stage pipeline, loaded for every render)
    are listed once here, not copied onto each template.
    """
    require_user(request)
    return {
        "templates": list_motion_templates(),
        "shared_workflow_skills": shared_workflow_skills(),
        "skills": list_motion_skills(),
        "prerequisites": check_prerequisites(),
    }


@router.get("/motion/{key}/thumbnail")
def motion_template_thumbnail(key: str, request: Request) -> Response:
    """Serve a motion template's thumbnail: a real frame from its own
    render (see backend/video_pipeline/thumbnails/).

    404 when the template is unknown or its thumbnail has not been
    rendered yet — never a placeholder image.
    """
    require_user(request)
    try:
        get_motion_template(key)
    except MotionTemplateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    path = motion_thumbnail_path(key)
    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"No thumbnail rendered yet for motion template {key!r} — "
            "see docs/MOTION-DESIGN.md, \"Thumbnails\"",
        )
    return Response(content=path.read_bytes(), media_type="image/jpeg")


@router.get("/motion/{key}")
def get_motion_template_route(key: str, request: Request) -> dict:
    """One motion template by key (404 when unknown)."""
    require_user(request)
    try:
        tpl = get_motion_template(key)
    except MotionTemplateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    return {"template": tpl.to_dict(),
            "shared_workflow_skills": shared_workflow_skills()}
