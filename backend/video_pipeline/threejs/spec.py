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
import unicodedata

SPEC_VERSION = 1

#: Templates whose visual identity is the 3D skill. Others keep the
#: gateway-image -> local-motion chain untouched.
THREEJS_TEMPLATES = frozenset({"zack-d-style"})

SETTINGS = ("teal_studio", "coast", "night_studio",
            "space", "garden", "city")  # wave 20 locations
OBJECTS = ("moon", "earth", "sun", "ocean", "coin", "ice", "flame",
           "tree", "rocket", "clock", "magnet",
           "car", "house", "heart", "none")  # wave 16 +4, wave 20 +3
EFFECTS = (
    "vanish", "shrink", "grow", "tide_drop", "darken", "eclipse_gone",
    "seasons", "wobble", "stabilize", "orbit", "freeze", "melt",
    "question", "present", "burst", "drop", "duplicate", "float_up",
    "flip",
)  # wave 16 +4 effects, wave 20 +flip
POSES = ("point_up", "look_up", "shrug", "hold", "stand", "wave",
         "celebrate", "think", "push")  # wave 16 +3 poses
CAMERAS = ("medium", "close", "wide", "low")
GENDERS = ("man", "woman")
SCALES = ("normal", "tiny", "giant")


# Wave 39: ES/HT narration beats matched NOTHING (10/10 corpus beats
# fell back to earth/present) because every keyword is English, while
# caption_language ES/HT videos narrate in that language. Map the
# core what-if vocabulary to English before matching; accents are
# folded first so "solèy"/"soley" both land.
_ES_HT_WORDS = {
    # objects
    "luna": "moon", "lalin": "moon", "sol": "sun", "sooley": "sun",
    "soley": "sun", "tierra": "earth", "late": "earth", "oceano": "ocean",
    "mar": "sea", "lanme": "ocean", "dinero": "money", "lajan": "money",
    "moneda": "coin", "pyes": "coin", "arbol": "tree", "pyebwa": "tree",
    "planta": "plant", "plant": "plant", "casa": "house", "kay": "house",
    "ciudad": "city", "vil": "city", "coche": "car", "machin": "car",
    "corazon": "heart", "ke": "heart", "tiempo": "time",
    "reloj": "clock", "revey": "clock",
    "fuego": "fire", "dife": "fire", "hielo": "ice", "glas": "ice",
    "iman": "magnet", "cohete": "rocket", "gravedad": "gravity",
    "gravite": "gravity", "banco": "bank", "bank": "bank",
    "lluvia": "rain", "lapli": "rain", "noche": "night", "nwit": "night",
    "noches": "nights", "oscuras": "dark", "oscuro": "dark",
    "fenwa": "dark",
    # effects / verbs
    "desaparece": "vanish", "desapareciera": "vanish",
    "disparet": "vanish", "desaparecen": "vanish", "mareas": "tides", "mare": "tide",
    "detienen": "stop", "estaciones": "seasons", "sezon": "seasons",
    "fret": "cold", "mouri": "die", "mueren": "die", "muere": "die",
    "limye": "sunlight", "luz": "sunlight", "jele": "freeze",
    "congela": "freeze", "congelan": "freeze", "derrite": "melt",
    "fonn": "melt", "crece": "grow", "grandi": "grow",
    "cae": "fall", "tonbe": "fall", "vuela": "fly", "vole": "fly",
    "siviv": "survive", "sobrevivir": "survive", "sobrevivimos": "survive",
}


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", (text or "").lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"[a-zà-ÿ']+",
                  lambda m: _ES_HT_WORDS.get(m.group(0), m.group(0)), folded)


def _has(text: str, *words: str) -> bool:
    """Keyword match with English morphology (Wave 20).

    "vanishes" / "bursts" / "coins" / "oceans" / "melts" used to miss
    their base forms, so the hook beat rendered a generic moon
    presenting. A listed word matches itself plus -s/-es/-ed/-ing
    (and -e dropping: vanish->vanishing, melt->melting)."""
    for w in words:
        if " " in w:
            if re.search(rf"\b{re.escape(w)}\b", text):
                return True
            continue
        if w == "time":  # "ten times faster" is not a clock topic
            if re.search(r"\btime\b", text):
                return True
            continue
        stem = w[:-1] if w.endswith("e") else w
        if re.search(rf"\b{re.escape(stem)}(?:e|es|s|ed|d|ing)?\b",
                     text):
            return True
    return False


# Topic -> key object carry (Wave 20): beats that name no object
# ("Traffic stops", "Roots lift the sidewalk", "Cars stick
# together") used to fall back to a moon. The video's topic object
# is the subject; carry it through every beat.
_TOPIC_OBJECTS = (
    ("clock", ("time", "clock", "hour")),
    ("coin", ("money", "coin", "dollar", "rich", "bank", "price",
              "rent", "savings")),
    ("tree", ("tree", "plant", "seed", "forest", "garden")),
    ("magnet", ("magnet", "magnetic")),
    ("ice", ("ice", "freeze", "frozen", "winter")),
    ("flame", ("fire", "flame", "burn")),
    ("rocket", ("rocket", "space", "astronaut", "mars")),
    ("car", ("car", "traffic", "road", "drive")),
    ("house", ("house", "home", "rent", "city", "town")),
    ("heart", ("heart", "love", "body", "blood")),
    ("ocean", ("ocean", "sea", "tide", "beach", "coast", "flood")),
    ("sun", ("sun", "daylight", "solar")),
    ("earth", ("earth", "planet", "gravity", "world", "season")),
    ("moon", ("moon", "eclipse", "night")),
)


def _beat_object(beat: str) -> str | None:
    """Object explicitly named in the beat, if any."""
    text = _normalize(beat or "")
    found = []
    for obj, _words in _TOPIC_OBJECTS:
        match = re.search(rf"\b{obj}s?\b", text)
        if match:
            found.append((match.start(), obj))
    return min(found)[1] if found else None


def _topic_object(topic: str) -> str:
    text = _normalize(topic or "")
    for obj, words in _TOPIC_OBJECTS:
        if _has(text, *words):
            return obj
    return "earth"


def _location_for(topic: str, beat: str) -> str:
    """The ONE non-studio location for a video, from its topic.

    Wave 20: only coast existed, so money/time/gravity videos were
    teal-studio on every beat. Space/garden/city join coast; the
    skill rhythm (alternate studio with the one location) is kept.
    """
    text = _normalize(topic or "")
    if _has(text, "moon", "tide", "ocean", "sea", "coast", "beach",
            "eclipse", "flood", "ice", "melt"):
        return "coast"
    if _has(text, "sun", "planet", "rocket",
            "space", "mars", "orbit", "star", "galaxy"):
        return "space"
    if _has(text, "tree", "plant", "seed", "forest", "garden",
            "flower", "grow"):
        return "garden"
    if _has(text, "money", "city", "car", "traffic", "house",
            "home", "rent", "price", "bank", "time", "clock"):
        return "city"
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
    text = _normalize(f"{topic or ''} {beat or ''}")
    beat_l = _normalize(beat or "")
    location = _location_for(topic or "", beat or "")
    # Skill rhythm: alternate flat teal studio with the one location.
    setting = location if scene_index % 2 == 1 else "teal_studio"
    if _has(beat_l, "nights", "dark", "darkness", "black"):
        setting = "night_studio"

    topic_obj = _beat_object(beat or "") or _topic_object(topic or "")
    obj, effect, pose, camera, scale = topic_obj, "present", "point_up", "medium", "normal"
    if "?" in (beat or "") and scene_index > 0 and not _has(
            beat_l, "explode", "burst", "vanish", "disappear", "double",
            "fall", "grow", "melt", "freeze", "flip", "shrink",
            "eclipse", "launch", "die"):
        obj, effect, pose, camera = topic_obj, "question", "shrug", "close"
    elif _has(beat_l, "tide", "tides", "ocean", "sea", "river",
              "rivers", "coast") and _has(
            beat_l, "collapse", "drop", "flood", "overflow",
            "tide", "tides", "empty", "empties", "dry", "dries",
            "retreat", "retreats", "stop", "stops"):
        obj, effect, pose, setting = "ocean", "tide_drop", "stand", "coast"
    elif _has(beat_l, "double", "doubles", "twice", "duplicate",
              "duplicates") and not _has(
            beat_l, "heart", "speed", "fast", "beat", "beats", "rate"):
        obj = "coin" if _has(text, "money", "coin", "dollar") else topic_obj
        effect, pose = "duplicate", "celebrate"
    elif _has(beat_l, "heat", "hot", "warm", "warms") and topic_obj == "ice":
        obj, effect, pose = "ice", "melt", "shrug"
    elif _has(beat_l, "freeze", "freezes", "frozen") and topic_obj != "clock":
        obj, effect, pose = "ice", "freeze", "shrug"
    elif _has(beat_l, "flip", "flips", "flipped", "upside down", "reverse",
            "reversed", "inverted"):
        obj, effect, pose = topic_obj, "flip", "look_up"
    elif _has(beat_l, "melt", "melts", "melting", "thaw", "thaws") \
            and not _has(beat_l, "freeze", "freezes", "frozen"):
        # Melt before freeze: "All ice melts" rendered freeze because
        # the freeze branch matched the word "ice" first (Wave 20).
        obj, effect, pose = "ice", "melt", "shrug"
    elif _has(beat_l, "die", "dies", "dying", "dead", "wither",
              "withers", "shrink", "shrinks", "collapse", "collapses") \
            and not _has(beat_l, "wobble", "axis", "tilt", "spin"):
        obj = ("tree" if _has(text, "tree", "plant") else topic_obj)
        effect, pose = "shrink", "shrug"
    elif _has(beat_l, "float", "floats", "floating", "rise", "rises",
              "rising", "lift", "lifts", "hover", "hovers", "fly",
              "flies", "flying"):
        obj = ("car" if _has(beat_l, "car", "cars") else
               "ocean" if _has(beat_l, "ocean", "sea", "water") else
               topic_obj)
        effect, pose = "float_up", "look_up"
    elif _has(beat_l, "rain", "rains", "raining", "pour", "pours"):
        if _has(text, "money", "coin"):
            obj, effect, pose = "coin", "drop", "look_up"
        elif topic_obj == "clock":
            obj, effect, pose = "clock", "freeze", "think"
        else:
            obj, effect, pose = topic_obj, "present", "look_up"
    elif _has(beat_l, "car", "cars", "traffic", "road", "drive",
              "drives"):
        obj, effect, pose = "car", "present", "stand"
    elif _has(re.sub(r"\b(?:way|go|goes|going|come|comes|back) home\b",
                     "", beat_l),
              "house", "home", "rent", "city", "town", "building"):
        obj, effect, pose = "house", "present", "stand"
    elif _has(beat_l, "heart", "love", "blood", "beat", "beats",
              "beating"):
        obj, effect, pose = "heart", "present", "hold"
    elif _has(beat_l, "explode", "explodes", "exploded", "exploding", "explosion", "burst", "pop", "pops"):
        obj = "sun" if _has(text, "sun") else "moon"
        effect, pose, scale = "burst", "celebrate", "tiny"
    elif _has(beat_l, "rocket", "launch", "launches", "spaceship", "astronaut"):
        obj, effect, pose, scale = "rocket", "float_up", "point_up", "tiny"
    elif _has(beat_l, "clock", "time stops", "time froze", "time freezes",
              "time slows", "time speeds", "every hour", "one hour",
              "noon", "midnight") or (
            topic_obj == "clock" and _has(beat_l, "stop", "stops",
                                          "freeze", "hangs", "still")):
        obj, pose = "clock", "think"
        effect = ("freeze" if _has(beat_l, "freeze", "freezes", "frozen",
                                    "stop", "stops", "still", "hangs")
                  else "present")
    elif _has(beat_l, "magnet", "magnetic", "attract", "attracts"):
        obj, effect, pose = "magnet", "present", "push"
    elif _has(beat_l, "tree", "trees", "plant", "plants", "seed", "seeds"):
        obj, effect, pose, scale = "tree", "grow", "look_up", "tiny"
    elif _has(beat_l, "flame", "flames", "fire", "burn", "burns", "burning") \
            and not _has(beat_l, "ice", "melt", "melts", "energy",
                         "calories", "fat"):
        obj, effect, pose = "flame", "grow", "look_up"
    elif _has(beat_l, "fall", "falls", "falling", "drop", "drops", "crash", "crashes"):
        obj, effect, pose = topic_obj, "drop", "look_up"
    elif _has(beat_l, "double", "doubles", "twice", "copy", "copies", "duplicate") \
            and not _has(beat_l, "heart", "speed", "fast", "beat",
                         "beats", "rate", "energy"):
        obj = "coin" if _has(text, "money", "coin", "dollar") else topic_obj
        effect, pose = "duplicate", "celebrate"
    elif _has(beat_l, "eclipse", "eclipses"):
        obj, effect, pose = "moon", "eclipse_gone", "look_up"
    elif _has(beat_l, "tide", "tides", "ocean", "sea", "wave", "waves"):
        obj, effect, pose, setting = "ocean", "tide_drop", "stand", "coast"
    elif _has(beat_l, "stabilizer", "stabilize", "stabilizes", "steady",
              "stable", "balance", "anchor", "holds"):
        obj, effect, pose = "earth", "stabilize", "hold"
    elif _has(beat_l, "season", "seasons", "winter", "summer", "climate"):
        obj, effect, pose, scale = "earth", "seasons", "stand", "tiny"
    elif _has(beat_l, "wobble", "wobbles", "wobbling", "tilt", "tilts",
              "axis", "spin", "spins", "rotation"):
        obj = "earth" if _has(beat_l, "axis", "tilt", "earth") else topic_obj
        effect, pose, scale = "wobble", "point_up", "tiny"
    elif _has(beat_l, "nights", "dark", "darkness", "black"):
        obj, effect, pose = "moon", "darken", "look_up"
    elif _has(beat_l, "vanish", "vanished", "disappear", "disappeared",
              "gone", "removed", "deleted", "missing"):
        obj = topic_obj
        # Hook pose points AT the vanishing object (Wave 106 frame
        # check: look_up left both arms hanging, no gesture).
        effect, pose, scale = "vanish", "point_up", "tiny"
    elif _has(beat_l, "smaller"):
        obj, effect, pose = topic_obj, "shrink", "point_up"
    elif _has(beat_l, "grow", "grows", "bigger", "giant", "huge", "swell"):
        obj, effect, pose, scale = topic_obj, "grow", "look_up", "tiny"
    elif _has(beat_l, "freeze", "freezes", "frozen", "cold"):
        obj, effect, pose = "ice", "freeze", "shrug"
    elif _has(beat_l, "fire", "burn", "burns", "heat", "hot") \
            and not _has(beat_l, "energy", "calories", "fat"):
        obj, effect, pose = "flame", "grow", "look_up"
    elif _has(beat_l, "sun", "sunlight", "daylight"):
        obj, effect, pose, scale = "sun", "orbit", "look_up", "tiny"
    elif _has(beat_l, "earth", "planet", "world", "gravity", "orbit"):
        obj, effect, pose, scale = "earth", "orbit", "point_up", "tiny"
    elif _has(beat_l, "money", "dollar", "dollars", "coin", "bank", "rich"):
        obj, pose = "coin", "hold"
        effect = ("shrink" if _has(beat_l, "nothing", "worthless", "close",
                                    "closes", "empty", "useless")
                  else "grow")
    elif "?" in (beat or ""):
        # Closing question rhymes with the hook: same subject, reframed.
        # Closing question rhymes with the hook: the topic object.
        obj = topic_obj
        effect, pose, camera = "question", "shrug", "close"
    elif topic_obj in ("sun", "earth", "moon", "rocket", "tree"):
        obj, effect, pose, scale = topic_obj, "present", "look_up", "tiny"
    else:
        obj, effect, pose = topic_obj, "present", "point_up"

    # Opening hook = scale trick: giant key object, tiny human.
    if scene_index == 0 and effect in ("vanish", "present", "grow"):
        scale, camera = "tiny", "wide"
    # Shot progression across beats: wide -> medium -> close -> medium.
    # Eclipse keeps medium: close cropped the sun/moon pair at the
    # frame edge (Wave 106 frame check).
    if camera == "medium" and scene_index % 4 == 3 \
            and effect != "eclipse_gone":
        camera = "close"
    # Closing question rhymes with the hook in the flat teal studio,
    # not the location (Wave 106: it landed on the coast).
    if effect == "question":
        setting = "teal_studio"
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
    # Coherence (Wave 39): an AI spec pairing tide_drop with a coin
    # crashed scene.js (no water) and killed the whole 3D batch.
    _coherent = {"tide_drop": "ocean", "eclipse_gone": "moon",
                 "darken": "moon", "melt": "ice"}
    if out["effect"] in _coherent:
        out["key_object"] = _coherent[out["effect"]]
    if out["effect"] == "freeze" and out["key_object"] not in ("ice", "clock"):
        out["key_object"] = "ice"
    if out["effect"] in ("wobble", "stabilize", "seasons") \
            and out["key_object"] not in ("earth", "moon"):
        out["key_object"] = "earth"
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
        "or one location (coast/space/garden/city), subject "
        "60-90% of frame, hard cuts, "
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
