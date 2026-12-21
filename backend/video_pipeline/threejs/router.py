"""Per-beat visual router: Three.js code render vs gateway generation.

User clarification (2026-12-20): the router decides per beat what is
better — simple / geometric / studio scenes go to the Three.js 3D
code render (cheap, $0, no tokens, holds the skill's fixed core);
complicated / organic / photoreal scenes go to gateway video/image
with the full skill prompt. Complexity is scored (deterministic
heuristic, optionally blended with an AI/judge score), and every
decision is logged with its reason and a cost/token estimate.
Local motion art is never a routed choice — last fallback only.

Caching focus (same clarification): skills, prompt parts and
scene-code templates — not unique per-video content. The render
cache is therefore keyed by scene-template signature
(effect/object/setting/camera/pose/scale/gender/duration), so a
reused template render serves any video; the gateway skill prompt
part is cached via ``ai_cache.get_skill_prompt`` (visuals.py).
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

ROUTE_THREEJS = "threejs"
ROUTE_GATEWAY = "gateway"

#: Above this complexity a beat is gateway work, not code render.
COMPLEXITY_THRESHOLD = 0.55

# Organic / photoreal / many-entity signals the low-poly code
# renderer cannot hold — gateway generation with the skill prompt.
_COMPLEX_SIGNALS: tuple[tuple[str, float], ...] = (
    ("photoreal", 0.45), ("realistic skin", 0.45), ("crowd", 0.4),
    ("thousands of people", 0.45), ("city", 0.3), ("forest", 0.35),
    ("jungle", 0.35), ("animal", 0.35), ("dog", 0.3), ("cat", 0.3),
    ("horse", 0.35), ("bird", 0.3), ("fish", 0.3), ("whale", 0.35),
    ("explosion", 0.4), ("smoke", 0.3), ("fire", 0.25), ("flames", 0.3),
    ("splash", 0.3), ("waterfall", 0.35), ("underwater", 0.35),
    ("face", 0.2), ("emotion", 0.25), ("crying", 0.3), ("hands", 0.15),
    ("intricate", 0.35), ("detailed", 0.25), ("organic", 0.35),
    ("texture", 0.25), ("historical", 0.3), ("ancient", 0.25),
    ("battle", 0.4), ("war", 0.35), ("hospital", 0.3), ("kitchen", 0.25),
    ("restaurant", 0.3), ("market", 0.3), ("traffic", 0.35),
    ("rain", 0.2), ("snowstorm", 0.3), ("lightning", 0.3),
    ("galaxy", 0.25), ("nebula", 0.35), ("dna", 0.2), ("cells", 0.3),
    ("microscopic", 0.3), ("inside the body", 0.4), ("brain", 0.3),
    ("heart", 0.25), ("blood", 0.3),
)

# Geometric / studio signals the code renderer does well and cheaply.
_SIMPLE_SIGNALS: tuple[tuple[str, float], ...] = (
    ("moon", 0.18), ("earth", 0.18), ("planet", 0.15), ("sun", 0.15),
    ("orbit", 0.18), ("tilt", 0.18), ("axis", 0.15), ("wobble", 0.15),
    ("tide", 0.15), ("tides", 0.15), ("eclipse", 0.18), ("vanish", 0.15),
    ("disappear", 0.12), ("shrink", 0.12), ("grow", 0.1), ("sphere", 0.15),
    ("studio", 0.2), ("scale", 0.12), ("gravity", 0.12), ("season", 0.12),
    ("seasons", 0.12), ("night", 0.08), ("dark", 0.08), ("coin", 0.12),
    ("ice", 0.1), ("freeze", 0.1), ("stabilizer", 0.18),
    ("rocket", 0.15), ("clock", 0.15), ("magnet", 0.15),
    ("tree", 0.1), ("flame", 0.1), ("launch", 0.1),
    ("duplicate", 0.12), ("double", 0.1), ("fall", 0.08),
    ("float", 0.1), ("spin", 0.1), ("rotate", 0.1),
    ("car", 0.1), ("house", 0.1), ("heart", 0.1), ("flip", 0.12),
    ("garden", 0.08), ("space", 0.1),
)

_KNOWN_OBJECTS = {"moon", "earth", "sun", "ocean", "coin", "ice",
                  "flame", "tree", "rocket", "clock", "magnet",
                  "car", "house", "heart"}
_KNOWN_EFFECTS = {
    "vanish", "shrink", "grow", "tide_drop", "darken", "eclipse_gone",
    "seasons", "wobble", "stabilize", "orbit", "freeze", "melt",
    "question", "present", "burst", "drop", "duplicate", "float_up",
    "flip",
}


def complexity_score(*, topic: str, beat: str, spec: dict | None = None,
                     ai_complexity: float | None = None) -> tuple[float, list[str]]:
    """0 (trivial geometry) .. 1 (organic/photoreal) + reasons.

    ``ai_complexity`` is an optional AI/judge score in [0, 1]; when
    supplied it dominates (70/30 blend with the heuristic) so a
    judge that actually saw the beat outranks keyword guessing.
    """
    text = f"{topic or ''} {beat or ''}".lower()
    score = 0.32  # a generic what-if beat is mostly studio geometry
    reasons: list[str] = []
    for word, weight in _COMPLEX_SIGNALS:
        m = re.search(rf"\b{re.escape(word)}\b", text)
        if m:
            # Wave 16 calibration: "no crowd, just the moon" is a
            # studio beat — a negated complex signal does not count.
            before = text[:m.start()].split()[-3:]
            if any(w in ("no", "not", "without", "never", "nobody",
                         "nothing") for w in before):
                reasons.append(f"negated complex signal {word!r} (ignored)")
                continue
            score += weight
            reasons.append(f"complex signal {word!r} (+{weight:.2f})")
    for word, weight in _SIMPLE_SIGNALS:
        if re.search(rf"\b{re.escape(word)}\b", text):
            score -= weight
            reasons.append(f"geometric signal {word!r} (-{weight:.2f})")
    if spec:
        if spec.get("key_object") in _KNOWN_OBJECTS:
            score -= 0.12
            reasons.append(f"known 3D key object {spec['key_object']!r} (-0.12)")
        else:
            score += 0.18
            reasons.append(f"no 3D key object for {spec.get('key_object')!r} (+0.18)")
        if spec.get("effect") in _KNOWN_EFFECTS:
            score -= 0.08
            reasons.append(f"known in-place effect {spec['effect']!r} (-0.08)")
        if spec.get("setting") in ("teal_studio", "night_studio",
                                   "space", "garden", "city"):
            score -= 0.08
            reasons.append(f"studio setting {spec['setting']!r} (-0.08)")
    words = len((beat or "").split())
    if words > 22:
        score += 0.1
        reasons.append(f"long beat ({words} words) (+0.10)")
    score = min(1.0, max(0.0, score))
    if ai_complexity is not None:
        ai = min(1.0, max(0.0, float(ai_complexity)))
        reasons.append(f"AI/judge complexity {ai:.2f} (70% weight)")
        score = 0.7 * ai + 0.3 * score
    return round(score, 3), reasons


def route_beat(*, topic: str, beat: str, spec: dict | None = None,
               ai_complexity: float | None = None,
               skill_prompt_chars: int = 5323,
               duration_s: float = 4.0) -> dict:
    """Route one beat; log + return the decision with cost estimate.

    Cost/token estimate: Three.js is $0 and 0 tokens (local render,
    ~duration_s of CPU); the Muse gateway is $0 cash but spends
    quota — estimated prompt tokens are the full skill prompt plus
    the beat (~4 chars/token). Estimates are for routing/logging,
    never billing.
    """
    score, reasons = complexity_score(topic=topic, beat=beat, spec=spec,
                                      ai_complexity=ai_complexity)
    route = ROUTE_GATEWAY if score >= COMPLEXITY_THRESHOLD else ROUTE_THREEJS
    gateway_tokens = int((skill_prompt_chars + len(beat or "")) / 4)
    decision = {
        "route": route,
        "complexity": score,
        "threshold": COMPLEXITY_THRESHOLD,
        "reasons": reasons,
        "reason": (
            f"complexity {score:.2f} {'>=' if route == ROUTE_GATEWAY else '<'} "
            f"{COMPLEXITY_THRESHOLD}: "
            + ("complicated/organic/photoreal -> gateway video/image "
               "with full skill prompt" if route == ROUTE_GATEWAY else
               "simple/geometric/studio -> Three.js 3D code render (cheap)")),
        "cost_estimate": {
            "threejs": {"usd": 0.0, "tokens": 0,
                        "render_seconds_est": round(float(duration_s) * 1.4, 1)},
            "gateway": {"usd": 0.0, "tokens_est": gateway_tokens,
                        "quota": "1 gateway image/video request"},
            "chosen_usd": 0.0,
            "chosen_tokens_est": gateway_tokens if route == ROUTE_GATEWAY else 0,
        },
    }
    logger.info(
        "visual router beat=%r route=%s complexity=%.2f cost_usd=0 "
        "tokens_est=%s reason=%s", (beat or "")[:70], route, score,
        decision["cost_estimate"]["chosen_tokens_est"], decision["reason"])
    return decision


__all__ = ["ROUTE_THREEJS", "ROUTE_GATEWAY", "COMPLEXITY_THRESHOLD",
           "complexity_score", "route_beat"]
