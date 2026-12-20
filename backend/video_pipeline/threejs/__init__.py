"""Three.js code renderer for the What-If (zack-d-style) skill.

Beat -> JSON scene spec (``spec.py``, deterministic + optional
AI-parameterized) -> vendored Three.js scene (``scene.js``: same
stylised man/woman, teal studio + one location, scale trick,
in-place transformation, silent, no text) in headless Chromium
(``render.py``) -> silent MP4 segments for the existing assembly.
Fallback is always gateway image -> local motion art; disable with
``THREEJS_VISUALS=0``.
"""
from backend.video_pipeline.threejs.render import (
    chromium_available,
    render_segments,
    render_still,
    renderer_version,
    threejs_enabled,
)
from backend.video_pipeline.threejs.router import (
    ROUTE_GATEWAY,
    ROUTE_THREEJS,
    complexity_score,
    route_beat,
)
from backend.video_pipeline.threejs.spec import (
    THREEJS_TEMPLATES,
    ai_scene_spec_prompt,
    build_scene_spec,
    parse_ai_scene_spec,
    spec_cache_key,
    spec_template_key,
)

__all__ = [
    "THREEJS_TEMPLATES", "build_scene_spec", "parse_ai_scene_spec",
    "ai_scene_spec_prompt", "spec_cache_key", "spec_template_key",
    "ROUTE_THREEJS", "ROUTE_GATEWAY", "complexity_score", "route_beat",
    "threejs_enabled", "chromium_available", "renderer_version",
    "render_segments", "render_still",
]
