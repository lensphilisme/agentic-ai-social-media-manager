"""Beat -> 3D scene spec for the What-If (zack-d-style) code renderer.

The skill (``video_templates.py`` zack-d-style prompt_block /
visual_grammar) is a *fixed core*: the same stylised man/woman (white
t-shirts, jeans, red/brown shoes), flat teal/cyan studio alternating
with ONE location per video, subject 60-90% of frame height, hard cuts
every 3-4 s, one scale trick, transformations in place in the same
framing, silent and text-free (narration + captions are added later).

A gateway image or the PIL local-motion art cannot hold that core
(2026-12-20 Sofia What-If: procedural moon art, no characters, no
studio). This module turns each narration beat into a small JSON
scene spec that ``scene.js`` renders with vendored Three.js in
headless Chromium — deterministic from topic/beat keywords, with an
optional AI-supplied spec merged through an allowlist sanitizer
(AI-parameterized, never AI-executed: no code, only enum/clamped
fields). The spec is the cache key input, so identical beats render
once.
"""
from __future__ import annotations

import hashlib
import json
import re

SPEC_VERSION = 1

#: Templates whose visual identity is the 3D skill. Others keep the
#: gateway-image -> local-motion chain untouched.
THREEJS_TEMPLATES = frozenset({"zack-d-style"})

SETTINGS = ("teal_studio", "coast", "night_studio")
OBJECTS = ("moon", "earth", "sun", "ocean", "coin", "ice", "flame", "none")
EFFECTS = (
    "vanish", "shrink", "grow", "tide_drop", "darken", "eclipse_gone",
    "seasons", "wobble", "stabilize", "orbit", "freeze", "melt",
    "question", "present",
)
POSES = ("point_up", "look_up", "shrug", "hold", "stand", "wave")
CAMERAS = ("medium", "close", "wide", "low")
GENDERS = ("man", "woman")
SCALES = ("normal", "tiny", "giant")


def _has(text: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


def _location_for(topic: str, beat: str) -> str:
    """The ONE non-studio location for a video, from its topic."""
    text = f"{topic} {beat}".lower()
    if _has(text, "moon", "tide", "tides", "ocean", "sea", "coast",
            "beach", "eclipse", "night", "nights"):
        return "coast"
    return "teal_studio"


def build_scene_spec(*, topic: str, beat: str, template_key: str | None,
                     scene_index: int, duration_s: float = 4.0,
                     ai_spec: dict | None = None) -> dict:
    """Deterministic scene spec for one beat (AI spec may refine it).

    Keyword rules encode the Moon What-If beat sheet explicitly
    (vanish -> tides -> dark nights -> eclipses -> seasons -> wobble
    -> stabilizer -> question) and generalize to sun/earth/ocean/
    freeze/melt/money beats. Unknown beats still get the fixed core:
    character in the teal studio presenting a key object that
    transforms in place — never a blank or caption-only frame.
    """
    text = f"{topic or ''} {beat or ''}".lower()
    beat_l = (beat or "").lower()
    location = _location_for(topic or "", beat or "")
    # Skill rhythm: alternate flat teal studio with the one location.
    setting = location if scene_index % 2 == 1 else "teal_studio"
    if _has(beat_l, "night", "nights", "dark", "darkness", "black"):
        setting = "night_studio"

    obj, effect, pose, camera, scale = "moon", "present", "point_up", "medium", "normal"
    if _has(beat_l, "eclipse", "eclipses"):
        obj, effect, pose = "moon", "eclipse_gone", "look_up"
    elif _has(beat_l, "tide", "tides", "ocean", "sea", "flood", "wave", "waves"):
        obj, effect, pose, setting = "ocean", "tide_drop", "stand", "coast"
    elif _has(beat_l, "stabilizer", "stabilize", "stabilizes", "steady",
              "stable", "balance", "anchor", "holds"):
        obj, effect, pose = "earth", "stabilize", "hold"
    elif _has(beat_l, "season", "seasons", "winter", "summer", "climate"):
        obj, effect, pose, scale = "earth", "seasons", "stand", "tiny"
    elif _has(beat_l, "wobble", "wobbles", "wobbling", "tilt", "tilts",
              "axis", "spin", "spins", "rotation"):
        obj, effect, pose, scale = "earth", "wobble", "point_up", "tiny"
    elif _has(beat_l, "night", "nights", "dark", "darkness", "black"):
        obj, effect, pose = "moon", "darken", "look_up"
    elif _has(beat_l, "vanish", "vanished", "disappear", "disappeared",
              "gone", "removed", "deleted", "missing"):
        obj = "sun" if _has(text, "sun") and not _has(text, "moon") else "moon"
        effect, pose, scale = "vanish", "look_up", "tiny"
    elif _has(beat_l, "shrink", "shrinks", "smaller", "collapse", "collapses"):
        obj, effect, pose = "moon", "shrink", "point_up"
    elif _has(beat_l, "grow", "grows", "bigger", "giant", "huge", "swell"):
        obj, effect, pose, scale = "moon", "grow", "look_up", "tiny"
    elif _has(beat_l, "freeze", "freezes", "frozen", "ice", "cold"):
        obj, effect, pose = "ice", "freeze", "shrug"
    elif _has(beat_l, "melt", "melts", "fire", "burn", "burns", "heat", "hot"):
        obj, effect, pose = "ice", "melt", "shrug"
    elif _has(beat_l, "sun", "sunlight", "daylight"):
        obj, effect, pose, scale = "sun", "orbit", "look_up", "tiny"
    elif _has(beat_l, "earth", "planet", "world", "gravity", "orbit"):
        obj, effect, pose, scale = "earth", "orbit", "point_up", "tiny"
    elif _has(beat_l, "money", "dollar", "dollars", "coin", "bank", "rich"):
        obj, effect, pose = "coin", "grow", "hold"
    elif "?" in (beat or ""):
        # Closing question rhymes with the hook: same subject, reframed.
        obj = "moon" if _has(text, "moon") else "earth"
        effect, pose, camera = "question", "shrug", "close"
    elif _has(text, "sun") and not _has(text, "moon"):
        obj, effect, pose, scale = "sun", "present", "look_up", "tiny"
    elif _has(text, "earth", "planet"):
        obj, effect, pose, scale = "earth", "present", "point_up", "tiny"

    # Opening hook = scale trick: giant key object, tiny human.
    if scene_index == 0 and effect in ("vanish", "present", "grow"):
        scale, camera = "tiny", "wide"
    # Shot progression across beats: wide -> medium -> close -> medium.
    if camera == "medium" and scene_index % 4 == 3:
        camera = "close"
    if effect in ("wobble", "seasons") and scene_index % 2 == 0:
        camera = "low"

    seed_src = f"{template_key}|{topic}|{beat}|{scene_index}"
    spec = {
        "version": SPEC_VERSION,
        "template": template_key or "zack-d-style",
        "topic": (topic or "")[:160],
        "beat": (beat or "")[:280],
        "scene_index": int(scene_index),
        "setting": setting,
        "location": location,
        "character": {
            "present": True,
            # Same two models alternate, as in the skill.
            "gender": GENDERS[scene_index % 2],
            "pose": pose,
            "scale": scale,
        },
        "key_object": obj,
        "effect": effect,
        "camera": camera,
        "duration_s": round(min(6.0, max(1.5, float(duration_s))), 2),
        "seed": int(hashlib.sha256(seed_src.encode()).hexdigest()[:8], 16),
    }
    if ai_spec:
        spec = _merge_ai_spec(spec, ai_spec)
    return spec


def _merge_ai_spec(spec: dict, ai_spec: dict) -> dict:
    """Merge an AI-proposed spec through allowlists (never raw)."""
    if not isinstance(ai_spec, dict):
        return spec
    out = json.loads(json.dumps(spec))  # deep copy
    if ai_spec.get("setting") in SETTINGS:
        out["setting"] = ai_spec["setting"]
    if ai_spec.get("key_object") in OBJECTS:
        out["key_object"] = ai_spec["key_object"]
    if ai_spec.get("effect") in EFFECTS:
        out["effect"] = ai_spec["effect"]
    if ai_spec.get("camera") in CAMERAS:
        out["camera"] = ai_spec["camera"]
    char = ai_spec.get("character")
    if isinstance(char, dict):
        if char.get("gender") in GENDERS:
            out["character"]["gender"] = char["gender"]
        if char.get("pose") in POSES:
            out["character"]["pose"] = char["pose"]
        if char.get("scale") in SCALES:
            out["character"]["scale"] = char["scale"]
        if isinstance(char.get("present"), bool):
            out["character"]["present"] = char["present"]
    return out


def parse_ai_scene_spec(text: str) -> dict | None:
    """Extract a JSON object from an AI reply (fenced or bare), or None."""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def ai_scene_spec_prompt(*, topic: str, beat: str) -> str:
    """Prompt asking an AI for a scene spec (enums only, no code)."""
    return (
        "You art-direct a silent, text-free stylised 3D what-if short: "
        "same man/woman models (white t-shirts, jeans), flat teal studio "
        "or one coast location, subject 60-90% of frame, hard cuts, "
        "scale trick, transformation in place. For this beat reply with "
        "ONLY a JSON object choosing: "
        f"setting one of {list(SETTINGS)}, key_object one of {list(OBJECTS)}, "
        f"effect one of {list(EFFECTS)}, camera one of {list(CAMERAS)}, "
        f"character {{gender one of {list(GENDERS)}, pose one of {list(POSES)}, "
        f"scale one of {list(SCALES)}}}. "
        f"Topic: {topic}. Beat: {beat}"
    )


def spec_cache_key(spec: dict, *, width: int, height: int, fps: int,
                   renderer_version: str) -> str:
    """Stable cache key: spec + output geometry + renderer build."""
    canonical = json.dumps(
        {"spec": spec, "w": width, "h": height, "fps": fps,
         "renderer": renderer_version},
        sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:32]


__all__ = [
    "SPEC_VERSION", "THREEJS_TEMPLATES", "SETTINGS", "OBJECTS", "EFFECTS",
    "POSES", "CAMERAS", "GENDERS", "SCALES",
    "build_scene_spec", "parse_ai_scene_spec", "ai_scene_spec_prompt",
    "spec_cache_key", "spec_template_key",
]


def spec_template_key(spec: dict, *, width: int, height: int, fps: int,
                      renderer_version: str) -> str:
    """Scene-code TEMPLATE cache key (not unique per-video content).

    Caching focus per user clarification: skills / prompt parts /
    scene-code templates. Two beats that map to the same template
    (effect, key object, setting, camera, character pose/scale/
    gender, duration) reuse one rendered template segment across
    videos — topic, beat text and seed are deliberately excluded.
    """
    char = spec.get("character") or {}
    template = {
        "version": spec.get("version"),
        "template": spec.get("template"),
        "setting": spec.get("setting"),
        "key_object": spec.get("key_object"),
        "effect": spec.get("effect"),
        "camera": spec.get("camera"),
        "character": {k: char.get(k) for k in ("gender", "pose", "scale", "present")},
        "duration_s": spec.get("duration_s"),
        "w": width, "h": height, "fps": fps, "renderer": renderer_version,
    }
    canonical = json.dumps(template, sort_keys=True, separators=(",", ":"))
    return "tpl-" + hashlib.sha256(canonical.encode()).hexdigest()[:29]
