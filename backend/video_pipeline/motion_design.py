"""Local motion-design render family (vendored studio system).

The user's own motion-design engine (Oct–Nov 2026), vendored at
``motion-design/`` (see ``docs/MOTION-DESIGN.md``): 12 templates —
11 HTML+GSAP templates that build 1080x1920 compositions from a
script + word timings and render them to MP4 with HyperFrames, plus
``raw_footage_topic_video``, a footage-assembly pipeline template
(ffmpeg EDL, no comp) — a LOCAL render family, distinct from the
AI-video prompt registry in ``video_templates.py`` (that registry is prompts
for an external video model; these templates render locally with no model
and no key).

Layout (vendored, original zip layout preserved):
``motion-design/templates/<key>/`` — one dir per template
(``template.py`` engine + ``README.md`` grammar + ``script_example.py``);
the ``sermon-minimal`` and ``mono-line`` dirs stay on disk as archived
source for the merged mindsetvibrations template (user decision
2026-12-03) — they are not templates any more;
``motion-design/template-map/`` — the user's TEMPLATE_MAP.md
(authoritative per-template skill map, Dec 2026) + its 10 real-frame
thumbnails + contact sheet; ``motion-design/engine/_shared/`` — shared
fonts + gsap.min.js;
``motion-design/engine/test-reel/`` — the HyperFrames scaffold project;
``motion-design/skills/`` — 26 playbook skills + ``STUDIO.md`` + the
``route-3d-motifs`` motifs entry (27 indexed entries);
``motion-design/design-bank/`` — technique bank docs + 61 reel notes;
``motion-design/tools/`` — toolchain scripts (``transcribe.py``,
``loudnorm.sh``, ``setup.sh`` — see docs before running ``setup.sh``).

Known layout quirk: the shipped ``script_example.py`` files pass
``assets_dir="../../_shared"``, but in the vendored layout the shared dir
lives at ``motion-design/engine/_shared/`` — there is no ``_shared/`` at
the package root. The render path below works around it by staging a work
copy with ``_shared/`` (fonts + gsap.min.js) copied to ``out_dir/_shared``
so the shipped ``../../_shared`` resolves — the vendored files are never
edited.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MOTION_DESIGN_ROOT = REPO_ROOT / "motion-design"
TEMPLATES_DIR = MOTION_DESIGN_ROOT / "templates"
SKILLS_DIR = MOTION_DESIGN_ROOT / "skills"
ENGINE_DIR = MOTION_DESIGN_ROOT / "engine"
ENGINE_SHARED_DIR = ENGINE_DIR / "_shared"
TOOLS_DIR = MOTION_DESIGN_ROOT / "tools"

HYPERFRAMES_SPEC = "hyperframes@0.8.217"
HYPERFRAMES_FPS = 30

# Thumbnails: real frames from each template's own render, same convention
# as the AI-video templates (backend/video_pipeline/thumbnails/<key>.jpg,
# 540x960 JPEG). Keys do not collide with the video-template keys.
MOTION_THUMBNAILS_DIR = REPO_ROOT / "backend" / "video_pipeline" / "thumbnails"


def motion_thumbnail_path(key: str) -> Path:
    """Committed thumbnail for a motion template: a real frame from its
    own render (see docs/MOTION-DESIGN.md, "Thumbnails")."""
    return MOTION_THUMBNAILS_DIR / f"{key}.jpg"


# ---------------------------------------------------------------------------
# Per-template skills — the user's TEMPLATE_MAP.md is AUTHORITATIVE.
#
# Vendored at ``motion-design/template-map/TEMPLATE_MAP.md`` (Dec 2026):
# per-template "Uses" lists made from each template's own README/code
# ("nothing here is guessed from the thumbnail"), plus the 18-stage
# pipeline that wraps every production. Where the map conflicts with the
# earlier (2026-12-03 ~00:58 EST) derived mapping, the map wins.
#
# SHARED WORKFLOW: the 18 pipeline skills below (roles from the map's
# table) wrap EVERY production — they are loaded when their stage comes
# up, so they live once in SHARED_WORKFLOW_SKILLS and are loaded for
# every render. A template's "Uses" list names the skills that own its
# signature systems; the rest are pipeline stages. The two lists MAY
# OVERLAP — a template's signature skill is often also a pipeline stage
# (e.g. mindsetvibrations' caption-design is both its signature and the
# captions stage). ``load_template_skill_playbooks`` dedupes by skill key
# so nothing loads twice; ``skills_for_template`` still returns the
# template's full own list (overlap included) so the API shows what the
# template uses.
#
# DRAW-ON FAMILY: excalidraw-studio is the hand-drawn draw-on engine in
# the shared pipeline ("called when a video needs it"). The user directs
# it to the draw-on family — colored-pencil and mindsetvibrations
# (draw-on line-art on black, or paper) — so it is ALSO listed in those
# two templates' own skills, in addition to the pipeline entry.
# mindsetvibrations absorbed its two siblings (user decision
# 2026-12-03, simplified 2026-12-03: no mode machinery — one merged
# template, the best of all three folded in): sermon-minimal's karaoke
# engine and mono-line's quiet poetic stillness live on as strengths
# of mindsetvibrations, not as modes. Their dirs stay on disk as
# archived source, not templates.
#
# ``wired`` marks the ONE skill that is code in this system: genart-film
# (``prepare_cutout`` / ``stage_visuals`` below — the AI-visual supply
# chain). Every other skill is a REFERENCE PLAYBOOK: the template's
# authoring follows its rules (its grammar, easing, type system, audio
# targets), but no code in this repo implements the playbook itself.
# The render path loads the playbooks into the build context
# (``load_template_skill_playbooks``) so a render is governed by them
# and fails loudly when one is missing — a mapping that only lives in
# a doc is not wired.
# ---------------------------------------------------------------------------

# The 18-stage studio pipeline (map table order). Stage skills wrap every
# production; they are loaded when their stage comes up.
SHARED_WORKFLOW_SKILLS: list[dict] = [
    {"skill": "script-studio",
     "role": "Script, hooks, storyboard — always first"},
    {"skill": "visual-design",
     "role": "The visual script gate — every visual must earn its frame"},
    {"skill": "typography-design",
     "role": "Type system / tokens every template reads"},
    {"skill": "animation-principles",
     "role": "Motion language, easing and timing choices"},
    {"skill": "motion-reel-design",
     "role": "The core kinetic-typography + vector animation skill"},
    {"skill": "excalidraw-studio",
     "role": "The hand-drawn draw-on engine, called when a video needs it"},
    {"skill": "genart-film",
     "role": "Generate → remove background → animate as cutouts, whenever generated art appears"},
    {"skill": "character-design",
     "role": "2D characters, expressions, poses"},
    {"skill": "character-3d",
     "role": "3D character shots, when a video needs them"},
    {"skill": "object-design",
     "role": "Props and coded objects"},
    {"skill": "vfx-looks",
     "role": "Looks, grain, keyed assets"},
    {"skill": "video-editing",
     "role": "Assembly of footage, animation, overlays"},
    {"skill": "color-grading",
     "role": "Final look / LUT"},
    {"skill": "caption-design",
     "role": "Captions and karaoke"},
    {"skill": "studio-audio",
     "role": "Voiceover, SFX, mix and master (−16 LUFS)"},
    {"skill": "motion-taste",
     "role": "The motion taste bar for any video"},
    {"skill": "stop-scroll",
     "role": "Hook/retention grammar for every reel's opening"},
    {"skill": "final_cut_verification",
     "role": "Frame-check the FINAL cut before anything is delivered"},
]

TEMPLATE_SKILLS: dict[str, list[dict]] = {
    # Map order per template; excalidraw-studio appended for the
    # draw-on family (see header comment).
    # mindsetvibrations is the MERGED line-art template (user decision
    # 2026-12-03): its own skills are the UNION of the three siblings'
    # map Uses — mindsetvibrations (motion-reel-design, visual-design)
    # + sermon-minimal (caption-design, animation-principles) — mono-line
    # added nothing new (visual-design, motion-reel-design) — plus
    # excalidraw-studio from the draw-on family.
    "big-number": [
        {"skill": "motion-reel-design", "role": "Count-up number + line graph drawing under it — data-punch kinetic type"},
        {"skill": "typography-design", "role": "Giant numeral auto-fit, 239px Poppins Bold"},
    ],
    "mindsetvibrations": [
        {"skill": "motion-reel-design", "role": "Vector mode: gold line-diagrams drawn live on black"},
        {"skill": "visual-design", "role": "Mandatory visual script + FRAMES.md keyframes"},
        {"skill": "caption-design", "role": "Word-timed karaoke captions, 1–2 takeaways ignite (from sermon-minimal)"},
        {"skill": "animation-principles", "role": "Easing/timing for draw-ons across ~50% deliberate stillness (from sermon-minimal)"},
        {"skill": "excalidraw-studio", "role": "Hand-drawn draw-on engine for the template's drawn strokes"},
    ],
    "neuronvisuals": [
        {"skill": "animation-principles", "role": "Motion language for the mannequin acting and the counter proof"},
        {"skill": "visual-design", "role": "FRAMES.md gate, metaphor ladder, thesis object"},
        {"skill": "character-design", "role": "Clay-mannequin rig: 28 poses + motion primitives (the SVG figures)"},
    ],
    "she-explained": [
        {"skill": "caption-design", "role": "Phrase-chunk captions, 1 keyword per chunk"},
        {"skill": "studio-audio", "role": "Fast female VO + music bed rules"},
        {"skill": "animation-principles", "role": "Motion language for neon line-art + stat badges"},
        {"skill": "visual-design", "role": "Thesis object, escalation, negation gate"},
    ],
    "colored-pencil": [
        {"skill": "genart-film", "role": "Generated illustrations, cutout mode (bg removed)", "wired": True},
        {"skill": "caption-design", "role": "Verbatim one-line captions, optional karaoke ignition"},
        {"skill": "excalidraw-studio", "role": "Hand-drawn draw-on engine for the template's drawn strokes"},
    ],
    "stick-toon": [
        {"skill": "genart-film", "role": "Sprite sheet → rembg cutout → peg-registered cells", "wired": True},
        {"skill": "character-design", "role": "Expression/pose system — expression swaps are the acting"},
        {"skill": "caption-design", "role": "Captions carry the joke (3–4 beat gags)"},
    ],
    "explode-view": [
        {"skill": "object-design", "role": "Coded iso parts: baked shading, separable layers"},
        {"skill": "motion-reel-design", "role": "Layers separate on one axis with numbered callouts, then re-stack"},
    ],
    "storyboard-film": [
        {"skill": "genart-film", "role": "Supplies the LOOK: all art layers generated", "wired": True},
    ],
    "paint-mv": [
        {"skill": "paint-mv", "role": "Beat-grid music-video pipeline: BPM grid, lyric-aligned storyboard, watercolor + ink frames, boiling lines, brush wipes"},
        {"skill": "script-studio", "role": "Beat-grid analysis, lyric alignment, storyboard from the lyrics"},
        {"skill": "caption-design", "role": "Karaoke bar under each lyric line"},
    ],
    "product-video": [
        {"skill": "product-video", "role": "Shotcraft grammar: real screenshots as footage, design spec from the product, one shot = one effect, then HOLD"},
        {"skill": "typography-design", "role": "Design-spec tokens (fonts, sizes, colors) extracted from the product's own pages"},
    ],
    "vox-explainer": [
        {"skill": "vox-explainer", "role": "Paper-collage explainer pipeline: script beats → VO-first master clock → style-anchored keyframes → subtle animation → assembly"},
        {"skill": "script-studio", "role": "Script in beats: one idea per beat, 8–14 s spoken"},
        {"skill": "studio-audio", "role": "VO-first master clock, −16 LUFS master"},
        {"skill": "caption-design", "role": "VO-timed subtitles, accent keyword per chunk"},
        {"skill": "genart-film", "role": "Generated collage keyframes staged as cutouts via beat(img=...)", "wired": True},
    ],
    "raw_footage_topic_video": [
        {"skill": "raw_footage_topic_video", "role": "Comparison method: source each side separately, watch and match moments, EDL is the video"},
        {"skill": "video-editing", "role": "ffmpeg cut + fixed side-by-side assembly, one audio track, verify the finished cut"},
    ],
}

# Skills that no motion template uses (4 remain of the map's 8 — the
# other four became templates in the template-map round). They stay in
# the index (list_motion_skills) as reference playbooks — they are not
# attached to any template, and that is honest, not a gap to pad over.
# NOTE: route-3d-motifs is neither used by a template nor an orphan — it
# is a motifs-library entry in the skills index (see
# motion-design/skills/route-3d-motifs/SKILL.md), so it appears in
# neither this tuple nor the per-template lists.
UNUSED_MOTION_SKILLS = (
    "ai-presenter",
    "cartoon-channel",
    "nonstop_multipart_build",
    "synfig-animation",
)

# Visual supply chain (genart-film flow): AI-generated images become
# bg-removed cutouts via rembg/u2net before a motion template animates
# them; AI video clips are staged as-is. See docs/MOTION-DESIGN.md.
CUTOUT_SESSION_NAME = "u2net"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm"}


class MotionDesignError(RuntimeError):
    """Base error for the motion-design family."""


class MotionTemplateNotFoundError(MotionDesignError, ValueError):
    """Unknown motion template key."""


class MotionDesignPrereqError(MotionDesignError):
    """A prerequisite for building/rendering is missing."""


@dataclass(frozen=True)
class MotionTemplate:
    """One vendored motion template."""

    key: str
    name: str
    kind: str  # "template" | "film"
    description: str
    path: str  # repo-relative
    has_template_py: bool
    has_readme: bool
    has_script_example: bool
    skills: list = field(default_factory=list)
    # The template's OWN skills (specific playbooks, per the template map).
    # The shared workflow skills (the 18-stage pipeline) apply to every
    # render and are exposed once per API response, not copied here —
    # although the two lists may overlap (a signature skill that is also
    # a pipeline stage), the render loader dedupes by skill key.

    def to_dict(self) -> dict:
        data = asdict(self)
        data["thumbnail_url"] = f"/templates/motion/{self.key}/thumbnail"
        data["thumbnail_exists"] = motion_thumbnail_path(self.key).is_file()
        # Autonomous render status (wave 3 + wave 4 completion): the
        # picker badges read this, never a hardcoded key list. The
        # SCRIPT_*/GATEWAY_*/POOL_* registries are defined later in
        # this module; resolved at call time. Without per-user pool
        # counts a pool template reports not-autonomous with its
        # upload reason — the picker route re-annotates with the
        # signed-in user's real pool counts.
        status = autonomous_status(self.key)
        data["autonomous_render"] = status["autonomous"]
        data["autonomous_mode"] = status["mode"]
        data["autonomous_exclusion"] = status["note"]
        data["pool_kind"] = status["pool_kind"]
        data["pool_min_items"] = status["pool_min_items"]
        return data


def _resolve_skill_entries(entries: list[dict]) -> list[dict]:
    """Resolve raw mapping entries to API entries (display name + role +
    wired flag). Fails fast when a skill directory or its SKILL.md is
    missing — a render must never silently run ungoverned."""
    known = {s["key"]: s["name"] for s in list_motion_skills()}
    out: list[dict] = []
    for entry in entries:
        skill = entry["skill"]
        skill_md = SKILLS_DIR / skill / "SKILL.md"
        if skill not in known or not skill_md.is_file():
            raise MotionDesignError(
                f"Motion skill {skill!r} is missing — expected a directory "
                f"with SKILL.md under motion-design/skills/ (listed for a "
                "template but not vendored)"
            )
        out.append({
            "key": skill,
            "name": known[skill],
            "role": entry["role"],
            "wired": bool(entry.get("wired", False)),
        })
    return out


def shared_workflow_skills() -> list[dict]:
    """The shared workflow: the 18-stage pipeline skills that wrap every
    render, resolved once here — never copied onto each template (the
    render loader dedupes a template's own list against these)."""
    return _resolve_skill_entries(SHARED_WORKFLOW_SKILLS)


def skills_for_template(key: str) -> list[dict]:
    """A template's OWN skills (its specific playbooks — the shared
    workflow skills are not in this list; the render path loads them
    separately for every render). Fails fast on an unknown template or
    a missing skill file.

    NOTE: validates against TEMPLATE_SKILLS, never via
    ``get_motion_template`` — the inventory calls this function, so
    resolving through the inventory would recurse forever.
    """
    if key not in TEMPLATE_SKILLS:
        known = ", ".join(sorted(TEMPLATE_SKILLS))
        raise MotionTemplateNotFoundError(
            f"Unknown motion template {key!r} — known: {known}")
    return _resolve_skill_entries(TEMPLATE_SKILLS[key])


def load_template_skill_playbooks(key: str) -> dict:
    """Load the skill playbooks governing a template's render into the
    build context: the shared workflow skills + the template's own
    skills + STUDIO.md (the master playbook). Returns
    ``{"shared": [...], "template": [...], "studio": {...}}`` with each
    entry carrying its repo-relative path and character count — the
    caller keeps the texts in memory as the render's governing context.
    Every file must exist; a missing playbook raises instead of letting
    a render run ungoverned. The vendored template code already embodies
    these rules; this makes the governance explicit and fail-loud.

    Dedupe: a template's own list may overlap the shared pipeline (its
    signature skill is often also a pipeline stage), so the ``template``
    group carries only the template's skills NOT already in ``shared`` —
    no playbook is ever loaded twice. Templates with a signature
    playbook outside the pipeline (paint-mv, product-video,
    vox-explainer, raw_footage_topic_video) load it in the ``template``
    group; the rest are governed by the 18 shared playbooks + STUDIO.md."""
    get_motion_template(key)  # unknown key raises
    studio_md = SKILLS_DIR / "STUDIO.md"
    if not studio_md.is_file():
        raise MotionDesignError(
            "Motion master playbook missing: motion-design/skills/STUDIO.md"
        )

    def _read(skill: str) -> dict:
        path = SKILLS_DIR / skill / "SKILL.md"
        if not path.is_file():
            raise MotionDesignError(
                f"Motion skill playbook missing for template {key!r}: "
                f"motion-design/skills/{skill}/SKILL.md"
            )
        return {
            "key": skill,
            "path": f"motion-design/skills/{skill}/SKILL.md",
            "chars": len(path.read_text(encoding="utf-8", errors="replace")),
        }

    shared = [_read(e["skill"]) for e in SHARED_WORKFLOW_SKILLS]
    shared_keys = {e["key"] for e in shared}
    template = [_read(e["skill"]) for e in TEMPLATE_SKILLS.get(key, [])
                if e["skill"] not in shared_keys]
    return {
        "shared": shared,
        "template": template,
        "studio": {
            "key": "STUDIO.md",
            "path": "motion-design/skills/STUDIO.md",
            "chars": len(studio_md.read_text(encoding="utf-8",
                                             errors="replace")),
        },
    }


def _parse_readme(readme_path: Path) -> tuple[str, str]:
    """Name + one-line description from a template README.

    Name: first ``# ...`` heading, with the ``— reusable video template``
    suffix stripped. Description: the first non-empty paragraph after the
    heading, markdown bold/italics stripped, newlines collapsed.
    """
    text = readme_path.read_text(encoding="utf-8", errors="replace")
    name = readme_path.parent.name
    description = ""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            # Name is the heading up to the first " — " descriptor
            # ("colored-pencil — reusable video template" ->
            # "colored-pencil"; "mindsetvibrations — VECTOR SCENE BUILDER
            # (v3, ...)" -> "mindsetvibrations"). User-facing names stay
            # short; descriptors belong in the description, not the name.
            name = line[2:].split(" — ")[0].strip()
            # Description: first non-empty paragraph after the heading.
            # Skip backticked command lines (some READMEs open with one).
            para: list[str] = []
            for following in lines[i + 1:]:
                stripped = following.strip()
                if not stripped:
                    if para:
                        break
                    continue
                if stripped.startswith("#"):
                    break
                if stripped.startswith("`"):
                    continue
                para.append(stripped)
            if para:
                description = " ".join(para)
                description = re.sub(r"\*\*([^*]+)\*\*", r"\1", description)
                description = re.sub(r"\*([^*]+)\*", r"\1", description)
                description = re.sub(r"\s+", " ", description).strip()
            break
    return name, description


def _inventory() -> list[MotionTemplate]:
    # Mapping-driven: TEMPLATE_SKILLS is the source of truth for what
    # counts as a template. A directory under templates/ with no mapping
    # entry is not inventoried (it is not a template yet — e.g. a new
    # template dir staged before its TEMPLATE_SKILLS patch lands).
    # This is also what excludes the archived route-3d / route_3d dirs
    # and the sermon-minimal / mono-line archived dirs: they have no
    # mapping entry, so GET /templates/motion never lists them and
    # get_motion_template("sermon-minimal") 404s, while the dirs stay on
    # disk (route-3d as motif source, sermon-minimal / mono-line as
    # archived source for the merged mindsetvibrations template).
    if not TEMPLATES_DIR.is_dir():
        return []
    out: list[MotionTemplate] = []
    for key in sorted(TEMPLATE_SKILLS):
        entry = TEMPLATES_DIR / key
        if not entry.is_dir():
            raise MotionDesignError(
                f"Motion template {key!r} is mapped in TEMPLATE_SKILLS "
                f"but has no directory under motion-design/templates/"
            )
        readme = entry / "README.md"
        has_readme = readme.is_file()
        has_template_py = (entry / "template.py").is_file()
        has_script_example = (entry / "script_example.py").is_file()
        if has_readme:
            name, description = _parse_readme(readme)
        else:
            name, description = key, ""
        kind = "film" if key == "storyboard-film" else "template"
        out.append(MotionTemplate(
            key=key,
            name=name,
            kind=kind,
            description=description,
            path=f"motion-design/templates/{key}",
            has_template_py=has_template_py,
            has_readme=has_readme,
            has_script_example=has_script_example,
            skills=skills_for_template(key),
        ))
    return out


def list_motion_templates() -> list[dict]:
    """Inventory of the vendored motion templates (metadata only)."""
    return [tpl.to_dict() for tpl in _inventory()]


def get_motion_template(key: str) -> MotionTemplate:
    """Resolve one template by key; ValueError when unknown."""
    for tpl in _inventory():
        if tpl.key == key:
            return tpl
    known = ", ".join(t.key for t in _inventory())
    raise MotionTemplateNotFoundError(
        f"Unknown motion template {key!r} — known: {known}"
    )


def list_motion_skills() -> list[dict]:
    """Index of the vendored studio skills (26 playbooks + STUDIO.md +
    the route-3d-motifs motifs entry = 27 indexed entries)."""
    if not SKILLS_DIR.is_dir():
        return []
    out: list[dict] = []
    for entry in sorted(SKILLS_DIR.iterdir()):
        if not entry.is_dir():
            continue
        skill_md = entry / "SKILL.md"
        name = entry.name
        description = ""
        if skill_md.is_file():
            for line in skill_md.read_text(encoding="utf-8",
                                           errors="replace").splitlines():
                if line.startswith("# "):
                    name = line[2:].strip()
                    continue
                if line.strip() and not line.startswith(("#", "-", "*",
                                                         "`", ">")):
                    description = re.sub(r"\*\*([^*]+)\*\*", r"\1",
                                         line.strip())
                    break
        out.append({
            "key": entry.name,
            "name": name,
            "description": description,
            "path": f"motion-design/skills/{entry.name}",
            "has_skill_md": skill_md.is_file(),
        })
    return out


def _which_or_none(cmd: str) -> str | None:
    return shutil.which(cmd)


def check_prerequisites() -> dict:
    """What the render path needs, and whether it is present here.

    ffmpeg + node/npx are required to render; HyperFrames itself is fetched
    on demand via npx (``hyperframes@0.8.217``) so it is reported as
    "via npx", not checked on disk. Kokoro is the narration service the
    proof uses — reported, not required for a silent build.
    """
    ffmpeg = _which_or_none("ffmpeg")
    node = _which_or_none("node")
    npx = _which_or_none("npx")

    def _version(cmd: str | None, args: list[str]) -> str | None:
        if not cmd:
            return None
        try:
            out = subprocess.run([cmd, *args], capture_output=True,
                                 text=True, timeout=10)
            first = (out.stdout or out.stderr).splitlines()
            return first[0].strip() if first else None
        except (OSError, subprocess.SubprocessError):
            return None

    kokoro_url = os.environ.get("KOKORO_BASE_URL") or \
        "http://127.0.0.1:8880"
    try:
        from config.settings import settings as _settings
        if getattr(_settings, "kokoro_base_url", None):
            kokoro_url = _settings.kokoro_base_url
    except Exception:
        pass
    kokoro_up = False
    try:
        with urllib.request.urlopen(f"{kokoro_url.rstrip('/')}/health",
                                    timeout=3) as resp:
            kokoro_up = resp.status == 200
    except Exception:
        kokoro_up = False

    return {
        "ffmpeg": {"present": bool(ffmpeg), "path": ffmpeg,
                   "version": _version(ffmpeg, ["-version"])},
        "node": {"present": bool(node), "path": node,
                 "version": _version(node, ["--version"])},
        "npx": {"present": bool(npx), "path": npx,
                "version": _version(npx, ["--version"])},
        "hyperframes": {"spec": HYPERFRAMES_SPEC, "via": "npx",
                        "present": bool(npx)},
        "kokoro": {"url": kokoro_url, "up": kokoro_up},
    }


def _require_prereqs(prereqs: dict, *, need_hyperframes: bool) -> None:
    missing = []
    if not prereqs["ffmpeg"]["present"]:
        missing.append("ffmpeg (8.1.2 — see motion-design/tools/TOOLS.md)")
    if need_hyperframes and not prereqs["npx"]["present"]:
        missing.append("node/npx (HyperFrames renders via npx)")
    if missing:
        raise MotionDesignPrereqError(
            "Motion-design render prerequisites missing: "
            + "; ".join(missing)
        )


def _stage_template_work(key: str, out_dir: str | Path) -> Path:
    """Stage a writable work copy of a template + ``_shared/``.

    The vendored tree is never written to; the shipped scripts expect
    ``../../_shared`` relative to the template dir, which resolves to
    ``out_dir/_shared`` in this layout.
    """
    out = Path(out_dir)
    work = out / "work" / key
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(TEMPLATES_DIR / key, work,
                    ignore=shutil.ignore_patterns("__pycache__"))
    shared_dest = out / "_shared"
    if shared_dest.exists():
        shutil.rmtree(shared_dest)
    shutil.copytree(ENGINE_SHARED_DIR, shared_dest)
    return work


def _render_hyperframes(key: str, build_dir: Path, out_dir: str | Path,
                        *, fps: int,
                        tmpdir: str | Path | None = None) -> dict:
    """Render ``build_dir/index.html`` to ``out.mp4`` via HyperFrames."""
    work_tmp = Path(tmpdir) if tmpdir else (Path(out_dir) / ".tmp")
    work_tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(work_tmp))
    video_path = build_dir / "out.mp4"
    proc = subprocess.run(
        ["npx", "--yes", HYPERFRAMES_SPEC, "render", "-f", str(fps),
         "--format", "mp4", "-c", "index.html", "-o", "out.mp4"],
        cwd=str(build_dir), capture_output=True, text=True,
        timeout=3600, env=env,
    )
    if proc.returncode != 0 or not video_path.is_file():
        raise MotionDesignError(
            f"HyperFrames render failed for motion template {key!r} "
            f"(exit {proc.returncode}):\n"
            f"{(proc.stderr or proc.stdout)[-3000:]}"
        )
    return {
        "video_path": str(video_path),
        "hyperframes_stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def build_motion_template_html(key: str, out_dir: str | Path) -> dict:
    """Run a template's shipped example build: produces ``index.html``.

    Stages a work copy of the template under ``out_dir/work/<key>/`` (so
    the vendored tree is never written to) with ``_shared/`` (fonts +
    gsap.min.js) copied alongside it — the shipped ``script_example.py``
    expects ``../../_shared`` relative to the template dir. Runs
    ``script_example.py`` there; its ``example_build/index.html`` is the
    build output. No HyperFrames, no audio — silent HTML+GSAP only.
    """
    tpl = get_motion_template(key)
    if not tpl.has_script_example:
        raise MotionDesignError(
            f"Motion template {key!r} has no script_example.py — "
            "there is no shippable example build to run "
            "(storyboard-film is a camera-grammar film template, "
            "not a standalone render)."
        )
    # The render is governed by its skills: load the shared workflow
    # playbooks + this template's own playbooks into the build context
    # before any build code runs. A missing playbook fails the build
    # loudly here, never a silent ungoverned render.
    skills_loaded = load_template_skill_playbooks(key)
    work = _stage_template_work(key, out_dir)
    proc = subprocess.run(
        [sys.executable, "script_example.py"],
        cwd=str(work), capture_output=True, text=True, timeout=600,
        # Never write __pycache__ into the staged copy (or, via the
        # vendored tree, anywhere at all) — it is excluded tool state.
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            f"Motion template {key!r} example build failed "
            f"(exit {proc.returncode}):\n{proc.stderr[-2000:]}"
        )
    index_html = work / "example_build" / "index.html"
    if not index_html.is_file():
        raise MotionDesignError(
            f"Motion template {key!r} build produced no index.html "
            f"(expected {index_html})"
        )
    return {
        "key": key,
        "index_html": str(index_html),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def render_motion_template(key: str, out_dir: str | Path,
                           *, fps: int = HYPERFRAMES_FPS,
                           with_hyperframes: bool = True,
                           tmpdir: str | Path | None = None,
                           visuals: dict | None = None) -> dict:
    """Build a template's example and render it to MP4 with HyperFrames.

    With ``with_hyperframes=False`` this is build-only (returns the
    ``index.html`` path, ``video_path`` None). With it on, runs
    ``npx hyperframes@0.8.217 render`` in the build dir — HyperFrames is
    fetched on demand via npx, so the first render downloads it (report
    that, it is a network install). ``tmpdir`` defaults to
    ``out_dir/.tmp`` — never /tmp (512 MB tmpfs on this VM).
    ``visuals`` (optional, see :func:`stage_visuals`) stages AI-supplied
    visuals into ``example_build/assets/`` after the build, so a template
    script can reference them by name; the shipped example scripts do not
    consume staged visuals yet.
    """
    prereqs = check_prerequisites()
    _require_prereqs(prereqs, need_hyperframes=with_hyperframes)
    built = build_motion_template_html(key, out_dir)
    build_dir = Path(built["index_html"]).parent
    result = {**built, "video_path": None, "fps": fps, "staged_visuals": {}}
    if visuals:
        result["staged_visuals"] = stage_visuals(
            visuals, build_dir / "assets")
    if not with_hyperframes:
        return result
    result.update(_render_hyperframes(key, build_dir, out_dir,
                                      fps=fps, tmpdir=tmpdir))
    return result


# ---------------------------------------------------------------------------
# Script-driven autonomous render (god-level wave item 1 + wave 3).
#
# ``render_motion_template`` above renders the template's SHIPPED EXAMPLE
# composition — right for proofs/thumbnails, wrong for autonomous posting
# (the same example video would publish again and again, and the
# mindsetvibrations README's iron rule forbids reusing its diagram
# sequence for different content). The autonomous pipeline therefore
# builds a FRESH composition from the generated script beats for every
# template in SCRIPT_RENDER_TEMPLATES; templates whose assets cannot
# be supplied autonomously raise a clear error instead of silently
# publishing their example (see SCRIPT_EXCLUDED_TEMPLATES below).
# ---------------------------------------------------------------------------

#: Motion templates with a fresh-script autonomous builder.
SCRIPT_RENDER_TEMPLATES: frozenset[str] = frozenset({
    "mindsetvibrations",
    "big-number",
    "explode-view",
    "neuronvisuals",
    "paint-mv",
    "she-explained",
    "stick-toon",
    "vox-explainer",
})

_MAX_SCRIPT_PHRASES = 8
_KARAOKE_LINE_CHARS = 32  # mv1 maxw 880px at 48px Poppins, with margin


def _karaoke_lines(words: list[str]) -> list[list[int]]:
    """Greedy word-wrap into [start, end] index ranges, ≤32 chars/line."""
    lines: list[list[int]] = []
    start = 0
    length = 0
    for i, word in enumerate(words):
        add = len(word) if i == start else len(word) + 1
        if i > start and length + add > _KARAOKE_LINE_CHARS:
            lines.append([start, i - 1])
            start, length = i, len(word)
        else:
            length += add
    lines.append([start, len(words) - 1])
    return lines


def plan_script_phrases(beats: list[str]) -> list[dict]:
    """Split script beats into karaoke phrases the template can draw.

    The mv1 caption system supports at most 2 lines per phrase, so a
    beat wraps into consecutive phrases of ≤2 lines. Each phrase gets
    an estimated duration from its word count (no VO timings exist for
    the silent autonomous render — timings are authored stand-ins,
    exactly like the shipped example). Pure function: no I/O.
    """
    phrases: list[dict] = []
    for beat in beats or []:
        words = str(beat or "").split()
        while words:
            # Longest prefix that wraps into ≤2 karaoke lines, then
            # balance the two lines so no orphan word dangles alone.
            take = 0
            for n in range(1, len(words) + 1):
                if len(_karaoke_lines(words[:n])) <= 2:
                    take = n
                else:
                    break
            # Never strand a 1-2 word orphan phrase ("childhood." alone
            # on screen for 2.6s — frame QA 2026-12-17): shrink this
            # chunk so the remainder is a real phrase too.
            remainder = len(words) - take
            if 0 < remainder < 3 and take > 4:
                take -= 3 - remainder
            chunk_words, words = words[:take], words[take:]
            if len(chunk_words) > 1 and len(" ".join(chunk_words)) > _KARAOKE_LINE_CHARS:
                split = min(
                    range(1, len(chunk_words)),
                    key=lambda i: max(
                        len(" ".join(chunk_words[:i])),
                        len(" ".join(chunk_words[i:])),
                    ),
                )
                balanced = [[0, split - 1], [split, len(chunk_words) - 1]]
                widths = [
                    len(" ".join(chunk_words[a:b + 1])) for a, b in balanced
                ]
                # Balancing must never break the caption width limit;
                # the greedy wrap is the fallback.
                chunk_lines = (
                    balanced if max(widths) <= _KARAOKE_LINE_CHARS
                    else _karaoke_lines(chunk_words)
                )
            else:
                chunk_lines = [[0, len(chunk_words) - 1]]
            phrases.append({
                "words": chunk_words,
                "lines": chunk_lines,
                "keyword": _keyword_of(" ".join(chunk_words)),
                "duration": round(max(2.6, len(chunk_words) * 0.34 + 0.9), 2),
            })
            if len(phrases) >= _MAX_SCRIPT_PHRASES:
                return phrases
    return phrases



def motion_caption_cues(beats: list[str]) -> list[dict]:
    """On-screen caption cues for a motion script: one per karaoke
    phrase, text = the drawn lines, duration = the phrase slot the
    template holds it for (authored timing, no VO)."""
    cues, t = [], 0.0
    for phrase in plan_script_phrases(beats):
        lines = [" ".join(phrase["words"][a:b + 1])
                 for a, b in phrase["lines"]]
        cues.append({"text": "\n".join(lines), "start": round(t, 2),
                     "end": round(t + phrase["duration"], 2)})
        t += phrase["duration"]
    return cues


def motion_caption_readability(beats: list[str], *, enforce: bool = False) -> dict:
    """Wave 6 readability gate for motion captions. Contrast is NOT
    measured (each template owns its colours; faking white-on-black
    would be a lie) — recorded as unmeasured in the gate dict.
    ``enforce=True`` raises MotionDesignError on egregious cues."""
    from backend.content_qa import (
        CaptionReadabilityError,
        caption_readability_gate,
        enforce_caption_readability,
    )

    cues = motion_caption_cues(beats)
    if not enforce:
        return caption_readability_gate(
            cues, measure_contrast=False, source="motion render")
    try:
        return enforce_caption_readability(
            cues, measure_contrast=False, source="motion render")
    except CaptionReadabilityError as exc:
        raise MotionDesignError(str(exc)) from exc


_AUTONOMOUS_BUILD_SCRIPT = '''#!/usr/bin/env python3
"""Generated fresh-script build (autonomous motion pipeline).

Reads autonomous_script.json ({title, phrases}) staged beside this
file and builds a NEW mindsetvibrations composition from those beats:
one diagram scene + karaoke phrase per beat, motifs rotating. This is
never the shipped example composition.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
import motifs  # noqa: F401  (attaches diagram builders to Film)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

with open(os.path.join(HERE, "autonomous_script.json"), encoding="utf-8") as fh:
    spec = json.load(fh)
phrases = spec["phrases"]
total = sum(p["duration"] for p in phrases) + 0.4
film = Film(spec.get("title") or "Untitled", total,
            assets_dir=os.path.join(HERE, "assets"),
            engine="vector", seed=7)

t = 0.0
for i, phrase in enumerate(phrases):
    dur = phrase["duration"]
    keyword = phrase.get("keyword") or ""
    film.scene(f"b{i + 1}", t, t + dur)
    # Frame QA round 3: flat #060809 + line diagram read as
    # caption-only/blank to the visual gate (93-97% dominant) and
    # autonomous renders were held. A dim panel + glow behind the
    # diagram is the visual layer; diagram/karaoke unchanged.
    try:
        film._cur["parts"].append(
            '<rect x="90" y="400" width="900" height="800" rx="56" '
            'fill="#101A20"/>'
            '<circle cx="540" cy="800" r="330" fill="#12333A" '
            'opacity="0.55"/>'
            '<circle cx="540" cy="800" r="210" fill="#1B4A52" '
            'opacity="0.45"/>')
    except Exception:
        pass
    motif = i % 4
    if motif == 0:
        # Default stroke draw is ~3.6s for r=150: on a short phrase
        # the circle never closed and the label never appeared
        # (frame QA 2026-12-17). Cap the draw so both land.
        film.m_circle(f"d{i + 1}", 540, 770, 150, t0=t + 0.1,
                      dur=max(1.2, dur - 1.4),
                      label=keyword or "ONE IDEA")
    elif motif == 1:
        film.m_teal_circle(f"d{i + 1}", 540, 770, 150, t0=t + 0.1,
                           dur=max(1.2, dur - 1.4),
                           label=keyword or "EVERY TIME")
    elif motif == 2:
        film.m_infinity(f"d{i + 1}", 540, 800, 400, 170, t0=t + 0.1,
                        dur=min(2.0, max(1.0, dur - 0.6)),
                        orbit_hold=max(0.5, dur - 2.2))
    else:
        film.m_tally(f"d{i + 1}", x_num=170, x0=240, x1=820, x_x=870,
                     y0=735, n=4, spacing=88, t0=t + 0.2,
                     header=keyword or "COUNT IT")
    film.end_scene()
    words = [(w, t + 0.15 + n * 0.34) for n, w in enumerate(phrase["words"])]
    film.karaoke(f"k{i + 1}", words,
                 keywords=[keyword] if keyword else [],
                 style="mv1", breaks=phrase["lines"], hold=0.5)
    t += dur

film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf",
              "ZillaSlab-Bold.ttf", "Caprasimo-Regular.ttf",
              "OpenSans-BoldItalic.ttf"]:
    src = os.path.join(HERE, "assets", asset)
    if os.path.isfile(src):
        shutil.copy(src, OUT)
print(f"autonomous build: {len(phrases)} phrases, {total:.1f}s")
'''



# ---------------------------------------------------------------------------
# Fresh-script builders for the other motion templates (god-level wave 3).
#
# Same contract as mindsetvibrations: a staged autonomous_script.json
# {title, phrases, beats, plan} + a generated build script driving that
# template's OWN Film/motif API with the AI beats — never the shipped
# example content or diagram sequence. Templates whose grammar needs
# assets the autonomous pipeline cannot supply (real footage, real
# product screenshots, generated illustration/art plates) stay excluded
# with the reason recorded in SCRIPT_EXCLUDED_TEMPLATES and raise a
# clear error — no placeholder/example reuse, ever.
# ---------------------------------------------------------------------------

#: Wave 4 completion — the last four motion templates get honest
#: autonomous paths, each from a real supply, never a fake:
#:
#: - ``colored-pencil`` / ``storyboard-film``: gateway-art templates.
#:   One Muse gateway image per beat/shot (cap 6), requested with the
#:   agent owner's ``user_id`` so gateway rows carry owner/quota.
#:   Storyboard panels are burned with an "AI storyboard" label.
#:   If the gateway is down the render fails honestly — placeholder
#:   or shipped example art is never substituted.
#: - ``product-video`` / ``raw_footage_topic_video``: pool templates.
#:   They render ONLY from the user's own uploaded media pools
#:   (``backend/media_pools.py``): product screenshots for
#:   product-video, real footage clips for the raw comparison.
#:   AI art never stands in for a product or for footage. Below the
#:   pool minimum the template is excluded from autonomous rotation
#:   with the upload reason below (picker badge + scheduler skip).
GATEWAY_ART_TEMPLATES: frozenset[str] = frozenset({
    "colored-pencil",
    "storyboard-film",
})

#: Pool template key -> media-pool kind it consumes.
POOL_TEMPLATES: dict[str, str] = {
    "product-video": "product",
    "raw_footage_topic_video": "footage",
}

#: Minimum pool items before a pool template may enter rotation.
#: Product can honestly build hero/closeup/feature/lockup from one
#: real screenshot (different crops of the same real page); the raw
#: comparison grammar needs two distinct clips, one per side.
POOL_MIN_ITEMS: dict[str, int] = {"product": 1, "footage": 2}

#: Per-video gateway image budget (one image per beat/shot).
GATEWAY_ART_MAX_IMAGES = 6


def gateway_art_image_count(template_key: str, beats: list[str]) -> int:
    """Gateway images a render of ``template_key`` will actually spend.

    Quota policy (wave 4 integration): a gateway-art render reserves
    image quota for the ACTUAL number of images it will request —
    one per cleaned beat, capped at ``GATEWAY_ART_MAX_IMAGES`` — not
    the flat 1 unit other renders reserve. Reserving 1 while spending
    up to 6 let colored-pencil/storyboard renders drain 6x their
    charged budget. Non-gateway templates spend no gateway images
    here (their flat 1-unit render reservation stands). Minimum 1
    for gateway-art so a degenerate beat list still reserves before
    the builder fails honestly on empty beats.
    """
    if template_key not in GATEWAY_ART_TEMPLATES:
        return 0
    return max(1, min(len(_clean_beats(beats)), GATEWAY_ART_MAX_IMAGES))

#: Templates excluded from autonomous rotation *until their pool is
#: filled*, with the honest reason shown in the picker. Kept under
#: the wave-3 name: these are the templates a plain script cannot
#: supply. Gateway-art templates left this dict in wave 4.
SCRIPT_EXCLUDED_TEMPLATES: dict[str, str] = {
    "product-video": (
        "needs your own uploaded product screenshots in the product "
        "media pool (Templates page); AI art never stands in for "
        "your product, and the shipped Domino captures must not "
        "stand in for another product"
    ),
    "raw_footage_topic_video": (
        "needs at least 2 of your own uploaded clips in the footage "
        "media pool (Templates page), one per side of the "
        "comparison; AI art never stands in for real footage"
    ),
}

#: Every motion template with an autonomous builder (12 of 12).
#: Pool templates are in this set but only enter a given user's
#: rotation when their pool meets POOL_MIN_ITEMS.
AUTONOMOUS_TEMPLATES: frozenset[str] = frozenset(
    set(SCRIPT_RENDER_TEMPLATES)
    | set(GATEWAY_ART_TEMPLATES)
    | set(POOL_TEMPLATES)
)


def autonomous_status(key: str,
                      pool_counts: dict | None = None) -> dict:
    """Autonomous eligibility for one template (picker + scheduler).

    ``pool_counts`` maps pool kind -> item count for the user whose
    rotation/picker is being decided; ``None`` means unknown, which
    treats pool templates as not-yet-eligible (never assume uploads
    exist). Returns mode: script | gateway-art | pool | studio.
    """
    counts = pool_counts or {}
    if key in SCRIPT_RENDER_TEMPLATES:
        return {"autonomous": True, "mode": "script",
                "pool_kind": None, "pool_count": None,
                "pool_min_items": None, "note": None}
    if key in GATEWAY_ART_TEMPLATES:
        return {"autonomous": True, "mode": "gateway-art",
                "pool_kind": None, "pool_count": None,
                "pool_min_items": None, "note": None}
    if key in POOL_TEMPLATES:
        kind = POOL_TEMPLATES[key]
        minimum = POOL_MIN_ITEMS[kind]
        count = counts.get(kind)
        ready = count is not None and int(count) >= minimum
        return {"autonomous": ready, "mode": "pool",
                "pool_kind": kind,
                "pool_count": None if count is None else int(count),
                "pool_min_items": minimum,
                "note": None if ready else
                SCRIPT_EXCLUDED_TEMPLATES[key]}
    return {"autonomous": False, "mode": "studio",
            "pool_kind": None, "pool_count": None,
            "pool_min_items": None,
            "note": "no autonomous builder yet"}

#: User rule: music OFF by default for these two. The autonomous render
#: is silent for every template today; the plan records music=False
#: explicitly so a future audio mux must opt in, never inherit a bed.
MUSIC_OFF_TEMPLATES: frozenset[str] = frozenset({"paint-mv", "vox-explainer"})


def _clean_beats(beats: list[str]) -> list[str]:
    return [
        re.sub(r"\s+", " ", str(b or "")).strip()
        for b in (beats or [])
        if str(b or "").strip()
    ]


def _phrase_text(phrase: dict) -> str:
    return " ".join(phrase["words"])


def _phrase_lines(phrase: dict) -> list[str]:
    return [
        " ".join(phrase["words"][a:b + 1]) for a, b in phrase["lines"]
    ]


def _keyword_of(text: str) -> str:
    """Display keyword for a phrase: longest real word that fits a
    label (4-14 chars), preferring non-adverbs. Never truncates —
    a 15-char word cut to 14 reads as a misspelling on screen
    (frame QA 2026-12-17: "NEUROPLASTICIT" label, "EMBARRASSINGLY."
    twist). Falls back to a long word only when nothing else fits."""
    words = [w.strip(".,!?;:'\"()") for w in str(text or "").split()]
    alpha = [w for w in words if w.isalpha() and len(w) >= 4]
    fitting = [w for w in alpha if len(w) <= 14]
    non_adverb = [w for w in fitting if not w.lower().endswith("ly")]
    pool = non_adverb or fitting or alpha
    if not pool:
        return ""
    best = max(pool, key=len)
    return best.upper() if len(best) <= 14 else ""


def _short_label(text: str, limit: int) -> str:
    label = re.sub(r"\s+", " ", str(text or "")).strip().upper()
    if len(label) <= limit:
        return label
    cut = label[:limit].rsplit(" ", 1)[0].strip()
    return cut or label[:limit]


_NUMBER_RE = re.compile(
    r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*"
    r"(%|percent|million|billion|thousand|[kKmM]\b|x\b)?"
)
_NUMBER_MULTIPLIERS = {
    "thousand": 1_000, "k": 1_000,
    "million": 1_000_000, "m": 1_000_000,
    "billion": 1_000_000_000,
}


def _stat_from_beats(beats: list[str]) -> dict | None:
    """The first honest number actually stated in the beats, or None.

    Never invents a stat: only numerals present in the script count,
    with their stated unit (%, k, million, x). Non-integer values are
    skipped (the giant numeral counts in whole units; rounding 3.5 to
    4 would falsify it). Years are skipped — a date is not a stat.
    """
    best: dict | None = None
    for beat in beats:
        for match in _NUMBER_RE.finditer(beat):
            raw, unit = match.group(1), (match.group(2) or "").lower()
            try:
                value = float(raw.replace(",", ""))
            except ValueError:
                continue
            if value != int(value) or value <= 0:
                continue
            if not unit and 1900 <= value <= 2099 and len(raw) == 4:
                continue  # a year, not a statistic
            multiplier = _NUMBER_MULTIPLIERS.get(unit, 1)
            # The FIRST stated stat is the script's own emphasis (the
            # hook number), not whichever later number is biggest.
            following = [
                w.strip(".,!?;:'\"()") for w in beat[match.end():].split()
            ]
            noun = next(
                (w.upper()[:14] for w in following
                 if w.isalpha() and len(w) >= 3
                 and w.lower() not in ("of", "the", "a", "an", "who",
                                       "that", "in", "on", "per")),
                "",
            )
            return {
                "target": int(value) * multiplier,
                "unit": "%" if unit in ("%", "percent") else unit,
                "beat": beat,
                "noun": noun,
            }
    return best


def _plan_big_number(phrases: list[dict], beats: list[str],
                     title: str) -> dict:
    """big-number grammar: one giant count-up + graph + label.

    With a number stated in the beats, that number is the target and
    the line draws the count-up itself, 0 -> target (frame QA
    2026-12-17: word-count bars read as a declining trend under a
    rising number — derived, but misleading). Without one, the count
    is the number of
    ideas in the script itself and the line graph counts them up.
    Beat phrases caption underneath so the script is on screen.
    """
    stat = _stat_from_beats(beats)
    captions = [
        {"lines": _phrase_lines(p), "keyword": p["keyword"]}
        for p in phrases
    ]
    duration = round(min(14.0, 5.0 + len(phrases) * 1.5), 2)
    if stat:
        keyword = stat.get("noun") or _keyword_of(stat["beat"]) \
            or _keyword_of(title)
        label = keyword or "THE NUMBER"
        if stat["unit"] == "%":
            label = _short_label(f"{label} %", 18)
        return {
            "target": stat["target"], "label": _short_label(label, 18),
            "graph": "line",
            "values": [0, stat["target"]],
            "graph_labels": ["0", f"{stat['target']:,}{stat['unit']}"],
            "source": "beat-stat", "duration": duration,
            "captions": captions,
        }
    keyword = _keyword_of(title) or (phrases[0]["keyword"] if phrases else "")
    return {
        "target": len(phrases),
        "label": _short_label(keyword or "KEY IDEAS", 18),
        "graph": "line",
        # line_graph needs >=2 points; a one-idea script counts 0 -> 1.
        "values": [0, 1] if len(phrases) == 1
        else list(range(1, len(phrases) + 1)),
        "source": "beat-count", "duration": duration,
        "captions": captions,
    }


def _plan_explode_view(phrases: list[dict], beats: list[str],
                       title: str) -> dict:
    """explode-view grammar: assembled stack -> layers separate ->
    numbered callouts -> re-stack. Each script phrase is one layer of
    the idea (generic iso solids, not the example's brake caliper);
    callouts carry the phrase keyword, captions carry the phrase."""
    layers = [
        {
            "name": _short_label(p["keyword"] or _phrase_text(p), 16)
            or f"LAYER {i + 1}",
            "lines": _phrase_lines(p),
        }
        for i, p in enumerate(phrases[:6])
    ]
    heading = _short_label(title, 18) or _keyword_of(beats[0] if beats else "")
    return {
        "title": heading or "THE IDEA",
        "subtitle": f"EXPLODED VIEW · {len(layers)} LAYERS",
        "layers": layers,
        "duration": round(9.0 + len(layers) * 0.7, 2),
    }


def _plan_neuronvisuals(phrases: list[dict], beats: list[str],
                        title: str) -> dict:
    """neuronvisuals grammar: clay figure acting in the figure zone,
    text only in the top band. Phrases land as a thought cascade, a
    BEATS ticker counts them, the figure gestures per phrase, and the
    last keyword is the twist. Duration stays under the engine's 18s
    hard ceiling."""
    # Frame QA 2026-12-17: 58-char lines at size 17 were unreadable
    # and truncated with "…" (words silently dropped). Wrap each
    # phrase into <=36-char cascade lines at a readable size instead;
    # cap the stack at 10 lines so the bubble stays in the top band.
    chosen = []
    entries = []  # {text, phrase} — wrapped lines, phrase = slot index
    for phrase in phrases[:6]:
        wrapped = []
        current = ""
        for word in _phrase_text(phrase).split():
            candidate = f"{current} {word}".strip()
            if len(candidate) <= 36 or not current:
                current = candidate
            else:
                wrapped.append(current)
                current = word
        if current:
            wrapped.append(current)
        if len(entries) + len(wrapped) > 10 and chosen:
            break
        entries.extend({"text": line, "phrase": len(chosen)}
                       for line in wrapped)
        chosen.append(phrase)
    slot = 2.0 if len(chosen) <= 5 else 1.8
    return {
        "lines": [e["text"] for e in entries],
        "entries": entries,
        "keywords": [p["keyword"] for p in chosen],
        "slot": slot,
        "twist": chosen[-1]["keyword"] if chosen else "",
        "duration": round(1.0 + len(chosen) * slot + 1.6, 2),
    }


def _line_units(phrases: list[dict], cap: int) -> list[dict]:
    """Flatten phrases to karaoke lines (each <=32 chars) — the unit
    paint-mv lyric shots, she-explained caption chunks, stick-toon
    captions and vox subtitles can actually set without overflowing."""
    units: list[dict] = []
    for p in phrases:
        for line in _phrase_lines(p):
            keyword = p["keyword"]
            if keyword and keyword.lower() not in line.lower():
                keyword = _keyword_of(line)
            units.append({"text": line, "keyword": keyword})
            if len(units) >= cap:
                return units
    return units


def _plan_paint_mv(phrases: list[dict], beats: list[str],
                   title: str) -> dict:
    """paint-mv grammar: one lyric line = one shot on the BPM grid,
    chapters with a brush wipe between. Music OFF by default (user
    rule) — the beat grid is the timeline skeleton, no track muxed."""
    units = _line_units(phrases, cap=8)
    slot = 3.0  # 5 beats at BPM 100; every cut lands on the grid
    return {
        "lines": units, "slot": slot, "bpm": 100, "music": False,
        "duration": round(len(units) * slot, 2),
    }


def _plan_she_explained(phrases: list[dict], beats: list[str],
                        title: str) -> dict:
    """she-explained grammar: phrase-chunk captions at top (exactly
    one keyword each), neon scenes below. Scenes rotate the motif
    vocabulary (cross-section, icon grid, thesis rings); a stat badge
    appears only when the beat itself states a number."""
    chosen = phrases[:6]
    scenes = []
    for p in chosen:
        stat = _stat_from_beats([_phrase_text(p)])
        badge = ""
        if stat:
            # A bare "21" badge means nothing; carry its noun/unit.
            suffix = stat["unit"] or (
                f" {stat['noun']}" if stat.get("noun") else "")
            badge = f"{stat['target']:,}{suffix}" if suffix else ""
        scenes.append({
            "keyword": p["keyword"],
            "words": len(p["words"]),
            "badge": badge,
            "negation": bool(re.search(
                r"\b(not|never|no|n't)\b", _phrase_text(p), re.I)),
        })
    # Frame QA 2026-12-17: 32-char chunks wrapped with orphan words
    # ("every" alone on line 2) at CAP_FS=72, and fixed 0.3s word
    # spacing left caption-less gaps between chunks. Chunk to <=22
    # chars (one line at CAP_FS=72/MAXW=860) and give each chunk a slot its word timings
    # are spread across, so a caption is always on screen.
    captions = []
    for phrase in chosen:
        local = []
        current = ""
        for word in phrase["words"]:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= 25 or not current:
                current = candidate
            else:
                local.append(current)
                current = word
        if current:
            local.append(current)
        # No one-word caption chunk ("twice." alone): fold it into
        # the previous chunk of the same phrase (wraps to 2 lines).
        if len(local) > 1 and len(local[-1].split()) == 1:
            local[-2] = f"{local[-2]} {local[-1]}"
            local.pop()
        captions.extend(local)
    caption_units = []
    for text in captions[:16]:
        keyword = _keyword_of(text)
        caption_units.append({
            "text": text, "keyword": keyword,
            "slot": round(max(1.35, len(text.split()) * 0.4), 2),
        })
    return {
        "captions": caption_units, "scenes": scenes,
        "slot": caption_units[0]["slot"] if caption_units else 2.4,
        "duration": round(
            sum(c["slot"] for c in caption_units) + 0.6, 2),
    }


def _plan_stick_toon(phrases: list[dict], beats: list[str],
                     title: str) -> dict:
    """stick-toon grammar: caption-driven gag beats, expression swaps
    are the acting. Dave (the template's own character — the README
    allows reusing him) acts out each caption line; washes/props are
    generic coded motifs, never the example's bed/alarm/mug gag."""
    units = _line_units(phrases, cap=6)
    slot = 3.0  # 6 beats at 120bpm
    return {
        "captions": units, "slot": slot,
        "duration": round(len(units) * slot, 2),
    }


def _plan_vox_explainer(phrases: list[dict], beats: list[str],
                        title: str) -> dict:
    """vox-explainer grammar: one idea per beat, 8-14s spoken window
    (engine asserts 8-16s), headline + VO-timed subtitles. Phrases
    group into up to 3 beats; subtitle timings are authored stand-ins
    (no VO in the silent autonomous render). Music OFF by default."""
    groups: list[list[dict]] = []
    if len(phrases) <= 2:
        groups = [[p] for p in phrases]
    else:
        per = -(-len(phrases) // 3)  # ceil
        groups = [phrases[i:i + per] for i in range(0, len(phrases), per)]
    vox_beats = []
    for group in groups:
        headline = group[0]["keyword"] or _keyword_of(title) or "THE IDEA"
        vox_beats.append({
            "headline": _short_label(headline, 14),
            "subtitles": _line_units(group, cap=8),
            "duration": round(max(
                8.0, min(14.0, sum(p["duration"] for p in group) + 3.0)
            ), 2),
        })
    return {
        "beats": vox_beats, "music": False,
        "duration": round(sum(b["duration"] for b in vox_beats), 2),
    }


_SCRIPT_PLANNERS = {
    "big-number": _plan_big_number,
    "explode-view": _plan_explode_view,
    "neuronvisuals": _plan_neuronvisuals,
    "paint-mv": _plan_paint_mv,
    "she-explained": _plan_she_explained,
    "stick-toon": _plan_stick_toon,
    "vox-explainer": _plan_vox_explainer,
}


def plan_autonomous_script(key: str, beats: list[str],
                           title: str = "") -> dict:
    """The staged autonomous_script.json spec for one template.

    Pure function (no I/O): phrases from plan_script_phrases, plus the
    per-template plan where the grammar needs different units.
    Excluded/unknown keys raise with the recorded reason.
    """
    get_motion_template(key)  # unknown key raises, as everywhere else
    if key in GATEWAY_ART_TEMPLATES:
        raise MotionDesignError(
            f"Motion template {key!r} is a gateway-art template, not "
            "a script template: build it via build_motion_script_html"
            "(user_id=...) so its art is generated per beat."
        )
    if key in POOL_TEMPLATES:
        raise MotionDesignError(
            f"Motion template {key!r} is a media-pool template, not "
            f"a script template: it {SCRIPT_EXCLUDED_TEMPLATES[key]}. "
            "Build it via build_motion_script_html(pool_media=[...]) "
            "with the user's own uploads."
        )
    if key not in SCRIPT_RENDER_TEMPLATES:
        raise MotionDesignError(
            f"Motion template {key!r} has no autonomous script renderer "
            f"yet (supported: {sorted(SCRIPT_RENDER_TEMPLATES)}); it "
            "stays Studio-manual until its fresh-script builder lands."
        )
    clean = _clean_beats(beats)
    phrases = plan_script_phrases(clean)
    if not phrases:
        raise MotionDesignError(
            f"Motion template {key!r}: script beats were empty — "
            "nothing to build."
        )
    plan = (
        _SCRIPT_PLANNERS[key](phrases, clean, title or "")
        if key in _SCRIPT_PLANNERS else {}
    )
    spec = {
        "title": (title or "Untitled")[:120],
        "phrases": phrases,
        "beats": clean,
        "plan": plan,
        # Wave 6: readability verdict staged with the script so the
        # build record shows it; build_motion_script_html enforces.
        "caption_readability": motion_caption_readability(clean),
        "duration": plan.get(
            "duration", round(sum(p["duration"] for p in phrases) + 0.4, 2)),
    }
    if key in MUSIC_OFF_TEMPLATES:
        spec["music"] = False
    return spec


# Generated per-template build scripts. Each reads autonomous_script.json
# staged beside it and drives that template's own API. Shared layout:
# staged work copy at out/work/<key>/, shared fonts/gsap at out/_shared/
# (../../_shared from the work dir), build output example_build/.
_BUILD_PREAMBLE = '''#!/usr/bin/env python3
"""Generated fresh-script build (autonomous motion pipeline)."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
SHARED = os.path.normpath(os.path.join(HERE, "..", "..", "_shared"))
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(HERE, "autonomous_script.json"), encoding="utf-8") as fh:
    spec = json.load(fh)
plan = spec["plan"]


def copy_assets(names, src_dir=None):
    for asset in names:
        src = os.path.join(src_dir or SHARED, asset)
        if os.path.isfile(src):
            shutil.copy(src, OUT)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;")


def caption_svg_js(captions, t_start, slot, y=1740, size=40, fill="#FFFFFF"):
    """One beat phrase at a time under the hero visual (fade in/out)."""
    svg, js = "", []
    for i, cap in enumerate(captions):
        lines = cap["lines"] if isinstance(cap, dict) else cap
        t0 = t_start + i * slot
        tspans = "".join(
            f'<tspan x="540" dy="{0 if j == 0 else size + 14}">'
            f'{esc(line)}</tspan>'
            for j, line in enumerate(lines))
        svg += (f'<text id="cap{i}" x="540" y="{y}" text-anchor="middle" '
                f'font-family="Poppins, sans-serif" font-size="{size}" '
                f'fill="{fill}" opacity="0">{tspans}</text>')
        js.append(f'tl.to("#cap{i}", {{opacity: 1, duration: 0.4}}, {t0:.2f});')
        js.append(f'tl.to("#cap{i}", {{opacity: 0, duration: 0.4}}, '
                  f'{t0 + slot - 0.4:.2f});')
    return svg, js

'''

_BIG_NUMBER_BUILD = _BUILD_PREAMBLE + '''
from template import Film
from motifs import label, giant_numeral, count_up, line_graph, bar_set

dur = plan["duration"]
film = Film(spec.get("title") or "Untitled", dur)
t0, t_land = 1.2, dur - 2.2
s1, j1 = label("a", plan["label"], 540, 560, t_in=0.3)
s2, j2 = giant_numeral("a", plan["target"], 540, 1020, t_in=0.3)
if plan["graph"] == "line":
    values = plan["values"]
    s3, j3, _ep = line_graph(
        "a", values, t0, t_land - t0,
        months=plan.get("graph_labels") or ["1", str(values[-1])])
else:
    s3, j3 = bar_set("a", plan["values"], t0, t0 + 0.4,
                     months=["START", "END"])
captions = plan["captions"]
slot = max(1.2, (dur - 0.6) / max(1, len(captions)))
s4, j4 = caption_svg_js(captions, 0.4, slot, y=1760, size=38,
                        fill="#3A3A3A")
# Frame QA round 3: white canvas + numeral alone read as caption-only
# flat colour to the visual gate (91% dominant) and autonomous renders
# were held. A tinted data panel + grid behind number/graph is the
# visual layer; typography unchanged.
panel = (
    '<rect x="70" y="380" width="940" height="1020" rx="48" '
    'fill="#E8EEF7"/>'
    '<rect x="70" y="380" width="940" height="14" rx="7" fill="#2563EB"/>'
    + "".join(
        f'<line x1="130" y1="{y}" x2="950" y2="{y}" stroke="#C7D5EA" '
        f'stroke-width="2"/>' for y in range(520, 1380, 140)))
film.close_scene("s1", panel + s1 + s2 + s3 + s4)
film.fade("s1", 0.0, 0.4, 1)
for stmt in j1 + j2 + j3 + j4:
    film.js(stmt)
cjs, _times, _vals = count_up("anum", plan["target"], t0, t_land - t0,
                              steps=36)
for stmt in cjs:
    film.js(stmt)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"])
print(f"autonomous build: big-number target={plan['target']} "
      f"source={plan['source']} {dur:.1f}s")
'''

_EXPLODE_BUILD = _BUILD_PREAMBLE + '''
from template import Film
import motifs

layers = plan["layers"]
n = len(layers)
dur = plan["duration"]
film = Film(spec.get("title") or "Untitled", dur, assets_dir=SHARED, seed=7)
palettes = [motifs.CAST, motifs.STEEL, motifs.RUBBER, motifs.FRICTION]
top_y, bot_y = 580, 1380
svg = ""
for i, layer in enumerate(layers):
    ey = top_y if n == 1 else top_y + i * (bot_y - top_y) / (n - 1)
    ay = 960 + (i - (n - 1) / 2) * 58
    side = "right" if i % 2 == 0 else "left"
    anchor = (170, 0) if side == "right" else (-170, 0)
    film.add_layer(i + 1, layer["name"], ey, ay, side, anchor,
                   prefix=f"l{i + 1}")
    if i % 2 == 0:
        part = motifs.iso_box(340 - i * 18, 210, 64,
                              palette=palettes[i % len(palettes)],
                              gid=f"p{i}")
    else:
        part = motifs.iso_cylinder(120 - i * 6, 58,
                                   palette=palettes[i % len(palettes)],
                                   gid=f"p{i}")
    svg += film.layer_svg(f"l{i + 1}", part)
svg += film.axis_line(y0=480, y1=1460)
for layer in film.layers:
    svg += film.callout_svg(layer)
svg += film.title_block(plan["title"], plan["subtitle"])
slot = max(1.0, (dur - 3.4) / max(1, n))
s_cap, j_cap = caption_svg_js(layers, 2.6, slot, y=1720, size=38,
                              fill="#E8E4DA")
svg += s_cap
film.close_scene("s1", svg)
film.assemble(cx=540, t=0.0)
film.fade("s1", 0.0, 0.5, 1)
film.show_title(t=0.6)
film.explode(t0=2.2, dur=1.4, stagger=0.09, ease="expo.out")
film.callouts(t0=3.9, leader_dur=0.5, chip_stagger=0.15)
implode_t = dur - 2.6
film.implode(t0=implode_t, dur=1.0, stagger=0.06, ease="expo.inOut")
film.restack_flash(540, 960, t=implode_t + 1.35, fid="fl")
for stmt in j_cap:
    film.js(stmt)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"])
print(f"autonomous build: explode-view {n} layers {dur:.1f}s")
'''

_NEURON_BUILD = _BUILD_PREAMBLE + '''
from template import Film
import motifs  # noqa: F401  (attaches scene devices to Film)
import props  # noqa: F401  (attaches floor builder)

lines = plan["lines"]
slot = plan["slot"]
dur = plan["duration"]
film = Film(spec.get("title") or "Untitled", dur, assets_dir=SHARED, seed=7)
film.stage()
svg = film.floor("fla", variant="bokeh", y=1440, seed=7)
svg += film.figure("hero", 540, 1440, H=518, pose="stand")
svg += film.fx.dust("dua", 100, 980, 800, 1400, n=24, t0=0.0,
                    dur=max(1.0, dur - 0.6), seed=7)
film.scene("A", svg, t0=0.0)
n_phrases = len(plan["keywords"])
events = [(0.4 + i * slot, i + 1) for i in range(n_phrases)]
film.m_ticker("nv", "BEATS", [(0.4, 0)] + events, 880, 680)
film.m_thought_cascade(
    "th", 140, 350,
    [(0.5 + e["phrase"] * slot, e["text"]) for e in plan["entries"]],
    bubble_w=700, size=27, lh=40, max_lines=len(lines), t0=0.4)
poses = ["talk_a", "talk_b", "proclaim", "pump", "wave", "point_up"]
for i in range(n_phrases):
    film.pose("hero", poses[i % len(poses)], 0.5 + i * slot, dur=0.35)
film.pose("hero", "stand", 0.5 + n_phrases * slot, dur=0.35)
film.idle("hero", 0.0, dur - 0.6, phase=0.3)
if plan.get("twist"):
    # Below the cascade bubble (bottom ~743), above the figure head.
    film.twist(plan["twist"] + ".", dur - 1.5, y=800)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Silkscreen-Regular.ttf"])
print(f"autonomous build: neuronvisuals {n_phrases} beats {dur:.1f}s")
'''

_PAINT_BUILD = _BUILD_PREAMBLE + '''
import math
from template import Film

# Music OFF by default (user rule): no track is muxed; the BPM grid is
# only the timeline skeleton every cut lands on.
assert spec.get("music") is False
lines = plan["lines"]
slot = plan["slot"]
dur = plan["duration"]
film = Film(spec.get("title") or "Untitled", dur, bpm=plan["bpm"],
            first_beat=0.0, seed=7)
palettes = [
    ("#F3E6C8", "#7A9BB5", "#9DB98A"),
    ("#EBD8BE", "#C96F4A", "#D9B45B"),
    ("#E8E4D8", "#6E7B8A", "#B5654D"),
    ("#F0E2CE", "#8AA8A0", "#C98A5A"),
]


def draw_points(shape):
    if shape == 0:  # open arc / horizon
        return [(180 + i * 36, 980 - 340 * math.sin(math.pi * i / 20))
                for i in range(21)]
    if shape == 1:  # wave
        return [(140 + i * 40, 880 + 110 * math.sin(i * 0.55))
                for i in range(21)]
    if shape == 2:  # rising steps
        pts = []
        for i in range(6):
            x, y = 200 + i * 120, 1120 - i * 90
            pts += [(x, y), (x + 120, y)]
        return pts
    if shape == 3:  # spiral inward
        return [(540 + (300 - i * 11) * math.cos(i * 0.42),
                 860 + (300 - i * 11) * math.sin(i * 0.42))
                for i in range(26)]
    if shape == 4:  # zigzag ridge
        return [(160 + i * 76, 760 if i % 2 else 1020) for i in range(11)]
    # concentric-ish loop
    return [(540 + 300 * math.cos(2 * math.pi * i / 24),
             860 + 300 * math.sin(2 * math.pi * i / 24))
            for i in range(25)]


half = (len(lines) + 1) // 2
for chapter in range(2):
    start = 0 if chapter == 0 else half
    end = half if chapter == 0 else len(lines)
    if start >= end:
        continue
    paper, wash_a, wash_b = palettes[chapter % len(palettes)]
    t_in = 0.0 if chapter == 0 else start * slot - 0.6
    film.chapter(f"ch{chapter + 1}", paper=paper, t_in=t_in,
                 t_out=end * slot,
                 washes=[(540, 700, 380, 260, wash_a),
                         (300, 1300, 300, 200, wash_b)])
    if chapter == 1:
        film.wipe(start * slot)
    for i in range(start, end):
        keyword = lines[i]["keyword"].lower() or None
        film.shot(f"s{i + 1}", lines[i]["text"],
                  t0=i * slot + 0.1, t1=(i + 1) * slot,
                  draw=draw_points(i % 6),
                  wash=(540, 840, 320, 210,
                        wash_a if i % 2 == 0 else wash_b),
                  keyword=keyword)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"])
print(f"autonomous build: paint-mv {len(lines)} lines {dur:.1f}s music=off")
'''

_SHE_BUILD = _BUILD_PREAMBLE + '''
import math
from template import Film, PINK_CORE, PINK_HALO, BLUE_CORE, BLUE_HALO, GOLD, WHITE
import motifs  # noqa: F401  (attaches motif builders to Film)

captions = plan["captions"]
scenes = plan["scenes"]
slot = plan["slot"]
dur = plan["duration"]

# Authored word timings (silent render): caption chunks on the slot grid.
words = []
cursor = 0.1
for cap in captions:
    cap_words = cap["text"].split()
    step = cap["slot"] / max(1, len(cap_words))
    for j, word in enumerate(cap_words):
        s = cursor + j * step
        words.append({"w": word, "s": round(s, 2),
                      "e": round(s + step * 0.92, 2)})
    cursor += cap["slot"]
words_path = os.path.join(HERE, "autonomous_words.json")
with open(words_path, "w", encoding="utf-8") as fh:
    json.dump(words, fh)

film = Film(spec.get("title") or "Untitled", dur, words_json=words_path,
            assets_dir=HERE, seed=7)
idx = 0
for i, cap in enumerate(captions):
    count = len(cap["text"].split())
    keyword = cap["keyword"].lower()
    if keyword not in [w.strip(".,!?;:'\\"").lower()
                       for w in cap["text"].split()]:
        keyword = max(cap["text"].split(), key=len).strip(".,!?;:'\\"")
    film.caption(f"c{i + 1}", idx, idx + count - 1, cap["text"],
                 keyword=keyword)
    idx += count


def rings(f, p):
    svg = ""
    for k, r in enumerate((70, 130, 190)):
        svg += f.neon_circle(f"{p}r{k}", 0, 0, r,
                             PINK_CORE if k % 2 == 0 else GOLD,
                             PINK_HALO if k % 2 == 0 else GOLD, w=3.5)
    for k in range(8):
        a = 2 * math.pi * k / 8
        svg += f.glow_dot(230 * math.cos(a), 230 * math.sin(a), r=5,
                          core=WHITE, halo=PINK_HALO, gid=f"{p}d{k}")
    return svg


scene_slot = dur / max(1, len(scenes))
for i, scene in enumerate(scenes):
    t_in, t_out = i * scene_slot, (i + 1) * scene_slot
    p = f"s{i + 1}"
    if scene["negation"]:
        icon = film.neon_circle(f"{p}ic", 540, 950, 130,
                                PINK_CORE, PINK_HALO, w=4)
        svg = film.m_negation(p, icon, 540, 950, t_in=t_in + 0.2,
                              t_dim=max(t_in + 0.8, t_out - 0.8),
                              label=scene["keyword"] or "NOT THIS",
                              label_y=1300)
    elif i % 3 == 0:
        svg = film.m_cross_section(
            p, 540, 990, 240, t_in=t_in + 0.2,
            dur=max(1.0, scene_slot - 0.4),
            detail="bulb" if i % 2 == 0 else "vessel",
            label=scene["keyword"] or None, label_at=t_in + 0.6)
    elif i % 3 == 1:
        n = max(3, min(9, scene["words"]))
        svg = film.m_icon_grid(
            p, [(PINK_CORE, PINK_HALO, n, scene["keyword"] or "IDEAS"),
                (BLUE_CORE, BLUE_HALO, max(2, n - 2), "")],
            t_in=t_in + 0.2, stagger=0.05)
    else:
        svg = film.m_thesis_object(
            p, rings(film, p), 540, 1040, t_in=t_in + 0.2,
            t_end=t_out - 0.2, spin=10.0,
            particles=(6, t_in + 0.8, 90, 140))
        if scene["keyword"]:
            svg += film.m_gold_label(f"{p}g", 540, 1420,
                                     scene["keyword"], t_in + 0.5)
    if scene["badge"]:
        svg += film.m_stat_badge(f"{p}b", 540, 1400, scene["badge"],
                                 t_in + 0.7)
    film.close_scene(p, svg)
    film.cut(p, t_in, 1)
    film.cut(p, min(dur, t_out + 0.05), 0)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js"])
copy_assets(["Inter-Regular.ttf", "Inter-Bold.ttf"], src_dir=HERE)
print(f"autonomous build: she-explained {len(captions)} captions "
      f"{dur:.1f}s")
'''

_STICK_BUILD = _BUILD_PREAMBLE + '''
import motifs
from template import Film

captions = plan["captions"]
slot = plan["slot"]
dur = plan["duration"]
film = Film(title=spec.get("title") or "Untitled", duration=dur,
            assets_dir=SHARED, sprites_dir=os.path.join(HERE, "assets"),
            seed=7, bpm=120)
# Floor colours are deep enough for white caption text + the fixed
# yellow punch word (#FFD93D) to stay readable — frame QA 2026-12-17
# found yellow-on-mustard illegible.
washes = [
    ("#7BDFF2", "#2E7FA8"), ("#F7B267", "#C25E2E"),
    ("#B8A9E8", "#6E5AA8"), ("#9BE8C3", "#2F8F66"),
    ("#F2A7C3", "#B44E7E"), ("#FFE29A", "#A8741A"),
]
for i in range(len(captions)):
    top, floor = washes[i % len(washes)]
    decor = ""
    if i % 3 == 0:
        decor = motifs.m_sun(170, 300, 85, pid=f"sun{i}")
    elif i % 3 == 1:
        decor = motifs.m_stars(80, 140, 920, 420, n=22, seed=7 + i,
                               pid=f"stars{i}")
    else:
        decor = motifs.m_ring_lines(880, 360, 90, pid=f"ring{i}")
    film.close_scene(f"sc{i + 1}",
                     motifs.m_wash(top, floor, 560, pid=f"wash{i}") + decor)
    film.fade(f"sc{i + 1}", i * slot, i * slot + 0.4, 1)
    if i + 1 < len(captions):
        film.fade(f"sc{i + 1}", (i + 1) * slot - 0.2,
                  (i + 1) * slot + 0.2, 0)

film.character("dave", x=540, y=1330, h=680, default="happy")
expressions = ["happy", "determined", "happy", "shocked", "happy",
               "determined"]
for i, cap in enumerate(captions):
    t = i * slot
    film.express("dave", expressions[i % len(expressions)], t + 0.3,
                 pop=True)
    if i % 3 == 0:
        film.hop("dave", t + 0.9, height=130)
    elif i % 3 == 1:
        film.move("dave", t + 0.6, 0.6, 460 if i % 2 else 620, 1330)
    else:
        film.shake("dave", t + 0.9, dur=0.45, amp=20)
    punch = (cap["keyword"].lower(),) if cap["keyword"] else ()
    # Tight caption window: 0.4/0.2 margins left a 0.6s caption-less
    # gap at every beat boundary (frame QA 2026-12-17).
    film.caption(f"c{i + 1}", t + 0.15, t + slot - 0.05, cap["text"],
                 punch=punch)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Poppins-Bold.ttf"])
print(f"autonomous build: stick-toon {len(captions)} captions {dur:.1f}s")
'''

_VOX_BUILD = _BUILD_PREAMBLE + '''
from template import Film

# Music OFF by default (user rule): no bed is muxed; subtitles carry
# the beat timing in the silent autonomous render.
assert spec.get("music") is False
vox_beats = plan["beats"]
dur = plan["duration"]

# Authored word timings (silent render): subtitle chunks distributed
# evenly inside each beat window, last word ending before the cut.
words, chunks = [], []
t_cursor = 0.0
for beat in vox_beats:
    subs = beat["subtitles"]
    span = beat["duration"]
    for i, sub in enumerate(subs):
        # Spread words across the whole subtitle slot: fixed 0.3s
        # spacing left subtitle-less gaps (frame QA 2026-12-17).
        slot = (span - 1.0) / max(1, len(subs))
        start = t_cursor + 0.3 + i * slot
        a = len(words)
        sub_words = sub["text"].split()
        # Leave 0.5s tail: the template holds a subtitle 0.4s past
        # its last word, so ending at the slot edge overlaps the
        # next chunk (double-text garble, frame QA 2026-12-17).
        step = max(0.1, slot - 0.5) / max(1, len(sub_words))
        for j, word in enumerate(sub_words):
            s = start + j * step
            words.append({"w": word, "s": round(s, 2),
                          "e": round(s + step * 0.92, 2)})
        chunks.append((a, len(words) - 1, sub))
    t_cursor += span
words_path = os.path.join(HERE, "autonomous_words.json")
with open(words_path, "w", encoding="utf-8") as fh:
    json.dump(words, fh)

accents = ["#C94F2E", "#2E6E8E", "#7A4E9E", "#3E7A4E"]
accent = accents[len(spec.get("title") or "") % len(accents)]
film = Film(spec.get("title") or "Untitled", dur, words_json=words_path,
            assets_dir=SHARED, accent=accent)
t_cursor = 0.0
for i, beat in enumerate(vox_beats):
    film.beat(f"b{i + 1}", beat["headline"], t_in=t_cursor,
              t_out=t_cursor + beat["duration"], tape=i)
    # Frame QA 2026-12-17: img=None renders empty torn-paper
    # rectangles — a placeholder, not a visual. Overlay a coded
    # collage card carrying the beat's actual idea (keyword + the
    # beat's own words) so the frame has content without art supply.
    idea = " ".join(sub["text"] for sub in beat["subtitles"])
    if len(idea) > 110:
        idea = idea[:109].rsplit(" ", 1)[0] + "…"
    rot = -2 if i % 2 == 0 else 2
    film._html.append(
        f'<div class="scene" id="card{i + 1}" style="opacity:0">'
        f'<div style="position:absolute;left:190px;top:620px;width:700px;'
        f'background:#FFFDF6;padding:56px 48px;transform:rotate({rot}deg);'
        f'box-shadow:0 14px 36px rgba(34,28,21,0.35);text-align:center;'
        f'font-family:Poppins,sans-serif">'
        f'<div style="font-size:34px;font-weight:700;letter-spacing:6px;'
        f'color:{accent}">IDEA {i + 1}</div>'
        f'<div style="font-size:84px;font-weight:700;line-height:1.05;'
        f'color:#221C15;margin:18px 0">{esc(beat["headline"])}</div>'
        f'<div style="height:10px;background:{accent};margin:10px 120px">'
        f'</div>'
        f'<div style="font-size:40px;line-height:1.35;color:#4A3F33;'
        f'margin-top:22px">{esc(idea)}</div>'
        f'</div></div>')
    film.js(f'tl.to("#card{i + 1}", {{opacity: 1, duration: 0.5}}, '
            f'{t_cursor + 0.4:.2f});')
    film.js(f'tl.to("#card{i + 1}", {{opacity: 0, duration: 0.4}}, '
            f'{t_cursor + beat["duration"] - 0.5:.2f});')
    t_cursor += beat["duration"]
for i, (a, b, sub) in enumerate(chunks):
    keywords = [sub["keyword"].lower()] if sub["keyword"] else []
    film.subtitle(f"s{i + 1}", a, b, sub["text"], keywords=keywords)
film.build(os.path.join(OUT, "index.html"))
copy_assets(["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"])
print(f"autonomous build: vox-explainer {len(vox_beats)} beats "
      f"{dur:.1f}s music=off")
'''

_AUTONOMOUS_BUILD_SCRIPTS: dict[str, str] = {
    "big-number": _BIG_NUMBER_BUILD,
    "explode-view": _EXPLODE_BUILD,
    "neuronvisuals": _NEURON_BUILD,
    "paint-mv": _PAINT_BUILD,
    "she-explained": _SHE_BUILD,
    "stick-toon": _STICK_BUILD,
    "vox-explainer": _VOX_BUILD,
}


def build_motion_script_html(key: str, beats: list[str],
                             out_dir: str | Path,
                             *, title: str = "",
                             user_id: int | None = None,
                             image_supplier=None,
                             pool_media: list | None = None,
                             pool_labels: list | None = None) -> dict:
    """Build a fresh composition from script ``beats`` (no HyperFrames).

    Dispatches by supply mode (wave 4): script templates build from
    beats alone; gateway-art templates (colored-pencil,
    storyboard-film) generate one illustration/panel per beat via
    the Muse gateway under ``user_id`` (``image_supplier`` injectable
    for tests/proofs); pool templates (product-video,
    raw_footage_topic_video) build only from ``pool_media`` — the
    user's own uploaded files — and raise the upload reason when
    the pool is short. Autonomous posting must never fall back to
    publishing a template's shipped example or fake AI art.
    """
    # Wave 6 readability gate BEFORE any gateway-art spend or staging:
    # egregious cues refuse the build, warnings ride the result dict.
    readability_gate = motion_caption_readability(beats, enforce=True)
    if key == "colored-pencil":
        return {**build_colored_pencil_gateway_html(
            beats, out_dir, title=title,
            image_supplier=image_supplier, user_id=user_id),
            "caption_readability": readability_gate}
    if key == "storyboard-film":
        return {**build_storyboard_gateway_html(
            beats, out_dir, title=title,
            image_supplier=image_supplier, user_id=user_id),
            "caption_readability": readability_gate}
    if key == "product-video":
        return {**build_product_pool_html(
            beats, out_dir, title=title,
            pool_media=pool_media, pool_labels=pool_labels),
            "caption_readability": readability_gate}
    if key == "raw_footage_topic_video":
        return {**build_raw_footage_pool_video(
            beats, out_dir, title=title,
            pool_media=pool_media, pool_labels=pool_labels),
            "caption_readability": readability_gate}
    # plan_autonomous_script validates the key (unknown raises),
    # refuses excluded templates with their recorded reason, and
    # rejects empty beats — before any staging or quota-adjacent work.
    spec = plan_autonomous_script(key, beats, title=title)
    phrases = spec["phrases"]
    skills_loaded = load_template_skill_playbooks(key)
    work = _stage_template_work(key, out_dir)
    (work / "autonomous_script.json").write_text(
        json.dumps(spec), encoding="utf-8")
    build_script = (
        _AUTONOMOUS_BUILD_SCRIPT if key == "mindsetvibrations"
        else _AUTONOMOUS_BUILD_SCRIPTS[key]
    )
    (work / "autonomous_build.py").write_text(
        build_script, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "autonomous_build.py"],
        cwd=str(work), capture_output=True, text=True, timeout=600,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            f"Motion template {key!r} autonomous build failed "
            f"(exit {proc.returncode}):\n{proc.stderr[-2000:]}"
        )
    index_html = work / "example_build" / "index.html"
    if not index_html.is_file():
        raise MotionDesignError(
            f"Motion template {key!r} autonomous build produced no "
            f"index.html (expected {index_html})"
        )
    return {
        "key": key,
        "index_html": str(index_html),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "caption_readability": readability_gate,
        "phrases": len(phrases),
        "duration_seconds": spec["duration"],
        "music": spec.get("music"),
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def render_motion_script(key: str, beats: list[str],
                         out_dir: str | Path,
                         *, title: str = "",
                         fps: int = HYPERFRAMES_FPS,
                         with_hyperframes: bool = True,
                         tmpdir: str | Path | None = None,
                         user_id: int | None = None,
                         image_supplier=None,
                         pool_media: list | None = None,
                         pool_labels: list | None = None) -> dict:
    """Fresh build + HyperFrames render to MP4 (silent).

    Same contract as :func:`render_motion_template`, but the
    composition is built from ``beats`` (plus gateway art or the
    user's pool media, per template) instead of the shipped
    example. No voice-over is muxed: the karaoke timings are authored
    stand-ins, like the example build. raw_footage_topic_video is an
    ffmpeg assembly, not a HyperFrames comp: its build already
    returns ``video_path`` and no HyperFrames pass runs.
    """
    prereqs = check_prerequisites()
    _require_prereqs(
        prereqs,
        need_hyperframes=with_hyperframes
        and key != "raw_footage_topic_video")
    built = build_motion_script_html(
        key, beats, out_dir, title=title, user_id=user_id,
        image_supplier=image_supplier, pool_media=pool_media,
        pool_labels=pool_labels)
    if built.get("video_path"):
        return {**built, "fps": fps}
    result = {**built, "video_path": None, "fps": fps}
    if not with_hyperframes:
        return result
    build_dir = Path(built["index_html"]).parent
    result.update(_render_hyperframes(key, build_dir, out_dir,
                                      fps=fps, tmpdir=tmpdir))
    return result

# ---------------------------------------------------------------------------
# Gateway-art templates: colored-pencil + storyboard-film (wave 4).
#
# Promoted from the 2026-12-17 colored-pencil prototype. Promotion
# checklist, closed: (1) user_id is wired through the autonomous
# motion path (motion_video._render_motion_template passes
# agent.user_id) so gateway rows carry their owner/quota; (2) local
# proof render with fixture art frame-checked px-by-px in
# ~/workspace/agentic-template-qa/wave4/colored-pencil/ (the gateway
# itself is the same image kind the video pipeline already uses
# live); (3) per-video image budget decided: one gateway image per
# beat/shot, cap GATEWAY_ART_MAX_IMAGES (6).
#
# Art supply is the Muse gateway's image kind (backend.gateway.
# service: enqueue kind="image" -> wait_for_result -> media_url).
# Any supply failure raises MotionDesignError — placeholder/example
# art is NEVER substituted.
# ---------------------------------------------------------------------------

COLORED_PENCIL_STYLE = (
    "Colored pencil and crayon illustration on warm cream paper "
    "(#F6EEDC), hand-drawn storybook style, dusty blue, terracotta, "
    "sage and mustard pencils, dark warm brown outlines, soft paper "
    "texture, one clear scene, generous empty paper around the "
    "drawing, vertical composition, absolutely no text, no letters, "
    "no words, no watermark."
)


def colored_pencil_illustration_prompt(beat: str, title: str = "") -> str:
    """One style-anchored illustration prompt per beat.

    Skill injection: the colored-pencil template skill (compact
    playbook excerpts) rides in the prompt itself, so whichever AI
    receives it -- Muse gateway image today, any image provider
    tomorrow -- is governed by the template playbooks. The gateway
    enqueue dedupes by marker instead of injecting twice.
    """
    from backend.skill_injection import inject_into_prompt

    topic = f" The video is titled {title!r}." if title else ""
    prompt, _block = inject_into_prompt(
        f"{COLORED_PENCIL_STYLE}{topic} "
        f"Draw exactly this moment: {beat}",
        template_id="colored-pencil", compact=True)
    return prompt


def gateway_image_supplier(*, user_id: int | None = None,
                           timeout_s: float | None = None,
                           purpose: str = "colored-pencil"):
    """Image supplier backed by the Muse gateway image kind.

    Returns ``supplier(prompt, dest_path) -> Path``. ``user_id`` is
    the agent owner's id so the gateway row carries owner/quota.
    Raises MotionDesignError when the gateway is unreachable, times
    out, or returns media that cannot be materialised as a local
    file — the caller must fail the render, never substitute
    placeholder art. ``/media-files/`` results are read through the
    media storage factory first (durable DB blobs in production are
    not on local disk), then local disk as a fallback.
    """
    def supply(prompt: str, dest: Path) -> Path:
        try:
            from backend.db.session import SessionLocal
            from backend.gateway import service as gateway
        except Exception as exc:  # pragma: no cover - import guard
            raise MotionDesignError(
                f"{purpose} art supply unavailable: gateway "
                f"import failed ({exc})") from exc
        db = SessionLocal()
        try:
            row = gateway.enqueue(
                db, kind="image",
                prompt={"prompt": prompt},
                params={"aspect_ratio": "9:16", "purpose": purpose},
                user_id=user_id)
            done = gateway.wait_for_result(
                db, request_id=row.id, timeout_s=timeout_s)
        except Exception as exc:
            raise MotionDesignError(
                f"{purpose} art supply unavailable: gateway "
                f"image request failed ({exc})") from exc
        finally:
            db.close()
        media_url = (getattr(done, "media_url", None) or "").strip()
        if not media_url:
            raise MotionDesignError(
                f"{purpose} art supply unavailable: gateway "
                "returned no media_url")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if media_url.startswith("/media-files/"):
            key = media_url[len("/media-files/"):]
            data = None
            try:
                from backend.media_engine.storage import get_media_storage

                found = get_media_storage().get_bytes(key=key)
                if found is not None:
                    data = found[0]
            except Exception:
                data = None
            if data:
                dest.write_bytes(data)
            else:
                from config.settings import settings

                root = Path(settings.media_local_dir).resolve()
                src = (root / key).resolve()
                if root not in src.parents or not src.is_file():
                    raise MotionDesignError(
                        f"{purpose} art supply unavailable: gateway "
                        f"media {media_url!r} is not in media storage "
                        "or on local disk")
                shutil.copyfile(src, dest)
        elif media_url.startswith(("http://", "https://")):
            try:
                with urllib.request.urlopen(media_url, timeout=120) as resp:
                    dest.write_bytes(resp.read())
            except Exception as exc:
                raise MotionDesignError(
                    f"{purpose} art supply unavailable: could not "
                    f"download gateway media ({exc})") from exc
        else:
            raise MotionDesignError(
                f"{purpose} art supply unavailable: gateway "
                f"media_url {media_url!r} is not fetchable")
        return dest

    return supply


_COLORED_PENCIL_BUILD = '''#!/usr/bin/env python3
"""Generated colored-pencil build (gateway art)."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(HERE, "autonomous_script.json"), encoding="utf-8") as fh:
    spec = json.load(fh)
plan = spec["plan"]
words_path = os.path.join(HERE, "autonomous_words.json")
with open(words_path, "w", encoding="utf-8") as fh:
    json.dump(plan["words"], fh)
film = Film(spec["title"], plan["duration"], words_json=words_path,
            assets_dir=HERE, paper_color="#F6EEDC")
for i, cap in enumerate(plan["captions"]):
    film.caption(f"c{i + 1}", cap["a"], cap["b"], cap["text"])
for i, scene in enumerate(plan["scenes"]):
    film.scene(f"s{i + 1}", scene["img"], mode="full",
               t_in=scene["t_in"], t_out=scene["t_out"],
               kb="in" if i % 2 == 0 else "out")
film.build(os.path.join(OUT, "index.html"))
shutil.copy(os.path.join(HERE, "..", "..", "_shared", "gsap.min.js"), OUT)
shutil.copy(os.path.join(HERE, "Virgil.ttf"), OUT)
for scene in plan["scenes"]:
    shutil.copy(os.path.join(HERE, scene["img"]), OUT)
print(f"autonomous build: colored-pencil {len(plan['scenes'])} scenes "
      f"{plan['duration']:.1f}s art=gateway-image")
'''


def build_colored_pencil_gateway_html(beats: list[str],
                                      out_dir: str | Path,
                                      *, title: str = "",
                                      image_supplier=None,
                                      user_id: int | None = None) -> dict:
    """Fresh colored-pencil composition with generated illustrations.

    ``image_supplier(prompt, dest_path) -> Path`` supplies one
    illustration per beat; the default is the Muse gateway image kind
    (:func:`gateway_image_supplier`). Any supply failure raises
    MotionDesignError — placeholder/example art is never substituted.
    Autonomous since wave 4: the scheduler path passes the agent
    owner's ``user_id``; one gateway image per beat, capped at
    GATEWAY_ART_MAX_IMAGES.
    """
    clean = _clean_beats(beats)[:GATEWAY_ART_MAX_IMAGES]
    if not clean:
        raise MotionDesignError(
            "Motion template 'colored-pencil': script beats were "
            "empty — nothing to build.")
    supplier = image_supplier or gateway_image_supplier(user_id=user_id)
    short_title = _short_label(title or "A Small Story", 22).title()
    slot = 4.2
    scenes, captions, words, prompts = [], [], [], []
    art_dir = Path(out_dir) / "colored-pencil-art"
    art_dir.mkdir(parents=True, exist_ok=True)
    for i, beat in enumerate(clean):
        prompt = colored_pencil_illustration_prompt(beat, short_title)
        prompts.append(prompt)
        dest = art_dir / f"beat{i + 1}.png"
        try:
            supplied = Path(supplier(prompt, dest))
        except MotionDesignError:
            raise
        except Exception as exc:
            raise MotionDesignError(
                f"colored-pencil art supply failed for beat {i + 1} "
                f"({exc}); refusing to substitute placeholder art"
            ) from exc
        if not supplied.is_file() or supplied.stat().st_size == 0:
            raise MotionDesignError(
                f"colored-pencil art supply returned no file for "
                f"beat {i + 1}; refusing to substitute placeholder art")
        try:
            from PIL import Image

            with Image.open(supplied) as img:
                img.verify()
            with Image.open(supplied) as img:
                width, height = img.size
        except Exception as exc:
            raise MotionDesignError(
                f"colored-pencil art for beat {i + 1} is not a "
                f"readable image ({exc})") from exc
        if min(width, height) < 256:
            raise MotionDesignError(
                f"colored-pencil art for beat {i + 1} is too small "
                f"({width}x{height}); refusing to upscale a thumbnail")
        t_in = max(0.0, i * slot - (0.6 if i else 0.0))
        scenes.append({"img": f"beat{i + 1}.png", "t_in": round(t_in, 2),
                       "t_out": round((i + 1) * slot, 2),
                       "source": str(supplied)})
        # One-line captions (template law: never wrapped) from the
        # beat's <=32-char karaoke lines, timed inside the slot.
        units = _line_units(plan_script_phrases([beat]), cap=3)
        for j, unit in enumerate(units):
            start = i * slot + 0.3 + j * (slot - 0.8) / max(1, len(units))
            a = len(words)
            for k, word in enumerate(unit["text"].split()):
                s = start + k * 0.32
                words.append({"w": word, "s": round(s, 2),
                              "e": round(s + 0.28, 2)})
            captions.append({"a": a, "b": len(words) - 1,
                             "text": unit["text"]})
    duration = round(len(clean) * slot + 0.4, 2)
    spec = {"title": short_title, "beats": clean,
            "plan": {"scenes": scenes, "captions": captions,
                     "words": words, "duration": duration}}
    skills_loaded = load_template_skill_playbooks("colored-pencil")
    work = _stage_template_work("colored-pencil", out_dir)
    for scene in scenes:
        shutil.copyfile(scene["source"], work / scene["img"])
    (work / "autonomous_script.json").write_text(
        json.dumps(spec), encoding="utf-8")
    (work / "autonomous_build.py").write_text(
        _COLORED_PENCIL_BUILD, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "autonomous_build.py"],
        cwd=str(work), capture_output=True, text=True, timeout=600,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            "Motion template 'colored-pencil' gateway-art build "
            f"failed (exit {proc.returncode}):\n{proc.stderr[-2000:]}")
    index_html = work / "example_build" / "index.html"
    if not index_html.is_file():
        raise MotionDesignError(
            "Motion template 'colored-pencil' gateway-art build "
            f"produced no index.html (expected {index_html})")
    return {
        "key": "colored-pencil",
        "index_html": str(index_html),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "scenes": len(scenes),
        "duration_seconds": duration,
        "art_source": "gateway-image" if image_supplier is None
        else "injected-supplier",
        "prompts": prompts,
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def load_motion_words_json(path: str | Path) -> list[dict]:
    """Load a ``[{"w", "s", "e"}]`` word-timing file (studio format)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise MotionDesignError(
            f"Word timings {path} must be a non-empty list of "
            "{'w','s','e'} objects"
        )
    for i, word in enumerate(data):
        if not all(k in word for k in ("w", "s", "e")):
            raise MotionDesignError(
                f"Word timings {path}: entry {i} missing w/s/e: {word!r}"
            )
    return data


# ---------------------------------------------------------------------------
# Visual supply chain: AI visual -> bg removal -> cutout -> motion template
# (genart-film flow). The motion templates are the render/animation layer;
# AI generation is the visual supply layer. Templates never fetch visuals
# themselves — visuals are prepared here and staged into the build dir,
# where a template script references them by name.
# ---------------------------------------------------------------------------

def _require_rembg():
    """Import rembg lazily (it is a heavy optional dep); clear error when
    absent. Always the u2net session — plain ``remove()`` defaults to
    bria-rmbg (~1 GB) and OOM-kills small machines (studio rule)."""
    try:
        from rembg import new_session, remove  # noqa: F401
    except ImportError as exc:
        raise MotionDesignPrereqError(
            "rembg is not installed — the cutout step needs it "
            "(pip install rembg==2.0.86; see motion-design/tools/TOOLS.md)"
        ) from exc
    return new_session, remove


def prepare_cutout(image_path: str | Path, out_path: str | Path,
                   *, session=None) -> dict:
    """Remove the background of an AI-generated image (rembg/u2net).

    Writes an RGBA PNG with a transparent background. First use downloads
    the u2net model (~170 MB) to the rembg cache — that is a network fetch,
    not a silent local op. ``session`` may be a shared
    ``rembg.new_session("u2net")`` to avoid reloading the model per image.
    """
    src = Path(image_path)
    if not src.is_file():
        raise MotionDesignError(f"Cutout source not found: {src}")
    if src.suffix.lower() not in IMAGE_EXTS:
        raise MotionDesignError(
            f"Cutout source {src} is not an image ({src.suffix}); "
            f"expected one of {sorted(IMAGE_EXTS)}"
        )
    new_session, remove = _require_rembg()
    own_session = session is None
    session = session or new_session(CUTOUT_SESSION_NAME)
    try:
        result = remove(src.read_bytes(), session=session)
    finally:
        if own_session:
            try:
                session.close()
            except Exception:
                pass
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(result)
    from PIL import Image
    with Image.open(out) as img:
        width, height = img.size
        alpha = img.getchannel("A") if img.mode == "RGBA" else None
        transparent_px = 0
        if alpha is not None:
            transparent_px = sum(1 for v in alpha.getdata() if v == 0)
    return {
        "cutout_path": str(out),
        "source": str(src),
        "size": [width, height],
        "transparent_pixels": transparent_px,
    }


def _probe_video(path: Path) -> dict:
    """ffprobe a staged video input (duration + codec); clear error when
    ffprobe/ffmpeg is missing or the file is not a video."""
    ffmpeg = _which_or_none("ffprobe") or _which_or_none("ffmpeg")
    if not ffmpeg:
        raise MotionDesignPrereqError(
            "ffprobe/ffmpeg is missing — cannot validate video input "
            f"{path} (ffmpeg 8.1.2, see motion-design/tools/TOOLS.md)"
        )
    probe = _which_or_none("ffprobe")
    if not probe:
        raise MotionDesignPrereqError("ffprobe is missing (ffmpeg present)")
    proc = subprocess.run(
        [probe, "-v", "error", "-show_entries",
         "stream=codec_type,codec_name:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            f"Video input {path} failed ffprobe: {proc.stderr.strip()[-500:]}"
        )
    info = json.loads(proc.stdout or "{}")
    has_video = any(s.get("codec_type") == "video"
                    for s in info.get("streams", []))
    if not has_video:
        raise MotionDesignError(f"Video input {path} has no video stream")
    duration = float(info.get("format", {}).get("duration") or 0)
    return {"duration": duration, "streams": len(info.get("streams", []))}


def stage_visuals(visuals: dict, assets_dir: str | Path) -> dict:
    """Stage AI-supplied visuals into a template build's assets dir.

    ``visuals`` maps an asset name to ``{"path": ..., "kind": ...}`` where
    kind is ``"cutout"`` (AI image -> rembg/u2net RGBA PNG), ``"image"``
    (copied as-is) or ``"video"`` (ffprobe-validated, copied as-is).
    Returns ``{name: {"path": <staged repo-relative-or-absolute path>,
    "kind": kind, ...}}``. Staged files land in ``assets_dir`` so a
    template script can reference them by name; the shipped example
    scripts do not consume staged visuals yet (their visuals are baked
    in) — custom template scripts do.
    """
    assets = Path(assets_dir)
    assets.mkdir(parents=True, exist_ok=True)
    staged: dict[str, dict] = {}
    session = None
    try:
        for name, spec in visuals.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                raise MotionDesignError(
                    f"Visual asset name {name!r} must be a plain filename "
                    "(letters, digits, _ . - only)"
                )
            src = Path(spec["path"])
            kind = spec.get("kind", "image")
            if not src.is_file():
                raise MotionDesignError(
                    f"Visual {name!r}: source not found: {src}")
            if kind == "cutout":
                if session is None:
                    new_session, _ = _require_rembg()
                    session = new_session(CUTOUT_SESSION_NAME)
                staged[name] = {
                    **prepare_cutout(src, assets / f"{name}.png",
                                    session=session),
                    "kind": "cutout",
                }
            elif kind == "image":
                if src.suffix.lower() not in IMAGE_EXTS:
                    raise MotionDesignError(
                        f"Visual {name!r}: {src.suffix} is not an image")
                dest = assets / f"{name}{src.suffix.lower()}"
                shutil.copyfile(src, dest)
                staged[name] = {"path": str(dest), "kind": "image",
                                "source": str(src)}
            elif kind == "video":
                if src.suffix.lower() not in VIDEO_EXTS:
                    raise MotionDesignError(
                        f"Visual {name!r}: {src.suffix} is not a video")
                info = _probe_video(src)
                dest = assets / f"{name}{src.suffix.lower()}"
                shutil.copyfile(src, dest)
                staged[name] = {"path": str(dest), "kind": "video",
                                "source": str(src), **info}
            else:
                raise MotionDesignError(
                    f"Visual {name!r}: unknown kind {kind!r} "
                    "(expected 'cutout', 'image' or 'video')"
                )
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
    return staged


# ---------------------------------------------------------------------------
# Wave 4 builders: storyboard-film (gateway panels), product-video and
# raw_footage_topic_video (user media pools). Same honesty contract as
# colored-pencil: real supply or a clear MotionDesignError — never the
# shipped example, never AI art standing in for a product or footage.
# ---------------------------------------------------------------------------

STORYBOARD_STYLE = (
    "Cinematic storyboard panel, painterly film still, one clear "
    "scene, strong composition, vertical composition, absolutely no "
    "text, no letters, no words, no watermark, no captions."
)

#: Camera verbs rotate per shot (storyboard-film grammar: one verb
#: per shot, slow deliberate moves, 4-6s each).
_STORYBOARD_VERBS = ("zoom_in", "pan", "zoom_out", "hold",
                     "parallax", "zoom_in")


def storyboard_panel_prompt(beat: str, title: str = "") -> str:
    """One style-anchored storyboard panel prompt per beat/shot.

    Skill injection: the storyboard-film template skill (compact
    playbook excerpts) rides in the prompt itself, for any AI that
    receives it; gateway enqueue dedupes by marker.
    """
    from backend.skill_injection import inject_into_prompt

    topic = f" The film is titled {title!r}." if title else ""
    prompt, _block = inject_into_prompt(
        f"{STORYBOARD_STYLE}{topic} Shot: {beat}",
        template_id="storyboard-film", compact=True)
    return prompt


def _supply_gateway_art(supplier, prompt: str, dest: Path, *,
                        template_key: str, index: int) -> Path:
    """Run one art supply + validate the image (shared contract)."""
    try:
        supplied = Path(supplier(prompt, dest))
    except MotionDesignError:
        raise
    except Exception as exc:
        raise MotionDesignError(
            f"{template_key} art supply failed for beat {index + 1} "
            f"({exc}); refusing to substitute placeholder art"
        ) from exc
    if not supplied.is_file() or supplied.stat().st_size == 0:
        raise MotionDesignError(
            f"{template_key} art supply returned no file for beat "
            f"{index + 1}; refusing to substitute placeholder art")
    try:
        from PIL import Image

        with Image.open(supplied) as img:
            img.verify()
        with Image.open(supplied) as img:
            width, height = img.size
    except Exception as exc:
        raise MotionDesignError(
            f"{template_key} art for beat {index + 1} is not a "
            f"readable image ({exc})") from exc
    if min(width, height) < 256:
        raise MotionDesignError(
            f"{template_key} art for beat {index + 1} is too small "
            f"({width}x{height}); refusing to upscale a thumbnail")
    return supplied


def _overlay_font(size: int):
    from PIL import ImageFont

    for candidate in (
        REPO_ROOT / "backend" / "media_engine" / "fonts"
        / "Montserrat.ttf",
        ENGINE_SHARED_DIR / "Poppins-Bold.ttf",
        ENGINE_SHARED_DIR / "Poppins-Regular.ttf",
    ):
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size)
            except Exception:
                continue
    return ImageFont.load_default()


def _label_storyboard_panel(src: Path, dest: Path, beat: str) -> Path:
    """Cover-crop a panel to 1080x1920 and burn the honest labels:
    an "AI STORYBOARD" pill (top) + the beat caption band (bottom).
    Burned into the pixels so the label survives any re-encode and
    is visible in every frame — these are AI panels, not footage.
    """
    from PIL import Image, ImageDraw

    with Image.open(src) as img:
        img = img.convert("RGB")
        scale = max(1080 / img.width, 1920 / img.height)
        img = img.resize(
            (max(1080, round(img.width * scale)),
             max(1920, round(img.height * scale))),
            Image.LANCZOS)
        left = (img.width - 1080) // 2
        top = (img.height - 1920) // 2
        img = img.crop((left, top, left + 1080, top + 1920))
    draw = ImageDraw.Draw(img, "RGBA")
    # AI storyboard pill + caption, inset inside the zoom-safe area:
    # camera verbs scale to 1.22 / pan 70px, which crops ~100px
    # horizontally and ~175px vertically (wave-4 frame QA: edge
    # labels were cropped out on zoom shots).
    pill_font = _overlay_font(44)
    label = "AI STORYBOARD"
    tw = draw.textlength(label, font=pill_font)
    draw.rounded_rectangle(
        [120, 200, 120 + tw + 64, 200 + 84], radius=42,
        fill=(10, 10, 14, 215))
    draw.text((152, 218), label, font=pill_font, fill=(244, 212, 117))
    # Beat caption band, above the zoom-crop zone.
    cap_font = _overlay_font(50)
    # Wave 11: beat copy may be Arabic/Hebrew — measure/draw per-run
    # with system Noto fonts when present, strip honestly otherwise.
    from backend.media_engine.providers.render_common import (
        draw_text_mixed, strip_unsupported_glyphs, text_length_mixed)

    beat = strip_unsupported_glyphs(beat or "", cap_font)
    words, lines, line = beat.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if text_length_mixed(draw, trial, font=cap_font) > 940 and line:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    lines = lines[:3]
    band_h = 64 + len(lines) * 66
    band_bottom = 1920 - 200
    draw.rectangle([90, band_bottom - band_h, 990, band_bottom],
                   fill=(10, 10, 14, 195))
    y = band_bottom - band_h + 30
    for text in lines:
        tw = text_length_mixed(draw, text, font=cap_font)
        draw_text_mixed(draw, ((1080 - tw) / 2, y), text, font=cap_font,
                        fill=(244, 240, 229))
        y += 66
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "PNG")
    return dest


_STORYBOARD_BUILD = '''#!/usr/bin/env python3
"""Generated storyboard-film build (gateway panels, AI-labeled)."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film, Shot

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(HERE, "autonomous_script.json"), encoding="utf-8") as fh:
    spec = json.load(fh)
plan = spec["plan"]
film = Film(title=spec["title"], duration=plan["duration"], bg="#0A0A0E")
for shot in plan["shots"]:
    film.add_shot(Shot(
        start=shot["start"], dur=shot["dur"],
        art={"bg": shot["img"]},
        camera=(shot["verb"], shot.get("kw") or {}),
        cam_init=shot.get("cam_init") or {},
        why=shot["why"],
    ))
film.write(os.path.join(OUT, "index.html"))
# Vendored Film bakes layer opacity 0 for every shot after the
# first and never tweens it back (only the shot div cross-dissolves)
# — shots 2+ would render black (wave-4 frame QA). The shot div
# already controls visibility, so layers must be opaque inside it.
_html_path = os.path.join(OUT, "index.html")
with open(_html_path, encoding="utf-8") as fh:
    _html = fh.read()
for _layer in ("bg", "mid", "fg"):
    _html = _html.replace(
        f'class="layer-{_layer}" data-layer="{_layer}" '
        'style="position:absolute;inset:0;opacity:0;"',
        f'class="layer-{_layer}" data-layer="{_layer}" '
        'style="position:absolute;inset:0;opacity:1;"')
with open(_html_path, "w", encoding="utf-8") as fh:
    fh.write(_html)
# Film references ../_shared/gsap.min.js from example_build/.
shared = os.path.join(HERE, "_shared")
os.makedirs(shared, exist_ok=True)
shutil.copy(os.path.join(HERE, "..", "..", "_shared", "gsap.min.js"), shared)
for shot in plan["shots"]:
    shutil.copy(os.path.join(HERE, shot["img"]), OUT)
print(f"autonomous build: storyboard-film {len(plan['shots'])} shots "
      f"{plan['duration']:.1f}s art=gateway-image label=AI-STORYBOARD")
'''


def build_storyboard_gateway_html(beats: list[str],
                                  out_dir: str | Path,
                                  *, title: str = "",
                                  image_supplier=None,
                                  user_id: int | None = None) -> dict:
    """Fresh storyboard-film composition from gateway panels.

    One AI panel per beat (cap GATEWAY_ART_MAX_IMAGES), each burned
    with an "AI STORYBOARD" label + beat caption, sequenced with the
    template's camera grammar (one verb per shot, 4.6s shots).
    Supply failure raises — no placeholder panels, ever.
    """
    clean = _clean_beats(beats)[:GATEWAY_ART_MAX_IMAGES]
    if not clean:
        raise MotionDesignError(
            "Motion template 'storyboard-film': script beats were "
            "empty — nothing to build.")
    supplier = image_supplier or gateway_image_supplier(
        user_id=user_id, purpose="storyboard-film")
    short_title = _short_label(title or "Storyboard", 30).title()
    slot = 4.6
    art_dir = Path(out_dir) / "storyboard-art"
    art_dir.mkdir(parents=True, exist_ok=True)
    shots, prompts = [], []
    for i, beat in enumerate(clean):
        prompt = storyboard_panel_prompt(beat, short_title)
        prompts.append(prompt)
        supplied = _supply_gateway_art(
            supplier, prompt, art_dir / f"raw{i + 1}.png",
            template_key="storyboard-film", index=i)
        panel = _label_storyboard_panel(
            supplied, art_dir / f"panel{i + 1}.png", beat)
        verb = _STORYBOARD_VERBS[i % len(_STORYBOARD_VERBS)]
        kw: dict = {}
        cam_init: dict = {}
        if verb == "zoom_in":
            kw = {"mag": 1.22}
        elif verb == "zoom_out":
            kw = {"mag": 1.22}
            cam_init = {"scale": 1.22}
        elif verb == "pan":
            kw = {"dx": 70}
        elif verb == "parallax":
            kw = {"dx": 70}
        shots.append({
            "img": f"panel{i + 1}.png", "source": str(panel),
            "start": round(i * slot, 2), "dur": slot,
            "verb": verb, "kw": kw, "cam_init": cam_init,
            "why": beat[:120],
        })
    duration = round(len(clean) * slot + 0.4, 2)
    spec = {"title": short_title, "beats": clean,
            "plan": {"shots": shots, "duration": duration}}
    skills_loaded = load_template_skill_playbooks("storyboard-film")
    work = _stage_template_work("storyboard-film", out_dir)
    for shot in shots:
        shutil.copyfile(shot["source"], work / shot["img"])
    (work / "autonomous_script.json").write_text(
        json.dumps(spec), encoding="utf-8")
    (work / "autonomous_build.py").write_text(
        _STORYBOARD_BUILD, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "autonomous_build.py"],
        cwd=str(work), capture_output=True, text=True, timeout=600,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            "Motion template 'storyboard-film' gateway-panel build "
            f"failed (exit {proc.returncode}):\n{proc.stderr[-2000:]}")
    index_html = work / "example_build" / "index.html"
    if not index_html.is_file():
        raise MotionDesignError(
            "Motion template 'storyboard-film' gateway-panel build "
            f"produced no index.html (expected {index_html})")
    return {
        "key": "storyboard-film",
        "index_html": str(index_html),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "scenes": len(shots),
        "duration_seconds": duration,
        "art_source": "gateway-image" if image_supplier is None
        else "injected-supplier",
        "ai_label": "AI STORYBOARD",
        "prompts": prompts,
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def _pool_shortfall(key: str, have: int) -> MotionDesignError:
    kind = POOL_TEMPLATES[key]
    minimum = POOL_MIN_ITEMS[kind]
    noun = "product screenshot" if kind == "product" else "footage clip"
    return MotionDesignError(
        f"Motion template {key!r} needs at least {minimum} "
        f"{noun}{'s' if minimum != 1 else ''} in your {kind} media "
        f"pool (you have {have}) — upload your own media on the "
        "Templates page. It stays out of autonomous rotation until "
        "then; AI art is never substituted.")


def _validate_pool_images(key: str, pool_media) -> list[Path]:
    paths = [Path(p) for p in (pool_media or [])]
    if len(paths) < POOL_MIN_ITEMS[POOL_TEMPLATES[key]]:
        raise _pool_shortfall(key, len(paths))
    for path in paths:
        if not path.is_file() or path.stat().st_size == 0:
            raise MotionDesignError(
                f"Motion template {key!r}: pool media {path.name!r} "
                "is missing on disk — re-upload it; refusing to "
                "substitute AI art.")
        try:
            from PIL import Image

            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                width, height = img.size
        except Exception as exc:
            raise MotionDesignError(
                f"Motion template {key!r}: pool media "
                f"{path.name!r} is not a readable image ({exc})"
            ) from exc
        if min(width, height) < 256:
            raise MotionDesignError(
                f"Motion template {key!r}: pool media "
                f"{path.name!r} is too small ({width}x{height}) "
                "for a 1080x1920 promo.")
    return paths


def _product_spec_from_image(path: Path) -> dict:
    """Design tokens measured from the user's own screenshot.

    Dominant dark -> felt/card, most saturated -> brass accent,
    lightest -> cream. Falls back to the template defaults per token
    when a bucket is empty — tokens grow from the product, never
    from a generic palette (product-video rule 2).
    """
    spec: dict = {}
    try:
        from PIL import Image

        with Image.open(path) as img:
            small = img.convert("RGB").resize((96, 96))
            palette = small.quantize(colors=8).convert("RGB")
            px = palette.load()
            colors = [tuple(px[x, y])
                      for y in range(0, 96, 7)
                      for x in range(0, 96, 7)]
            colors = list(dict.fromkeys(colors))
        if not colors:
            return spec

        def lum(c):
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

        def sat(c):
            return max(c) - min(c)

        def hx(c):
            return "#%02X%02X%02X" % c

        dark = min(colors, key=lum)
        light = max(colors, key=lum)
        accent = max(colors, key=sat)
        if lum(dark) < 110:
            spec["felt"] = hx(dark)
            spec["card"] = hx(tuple(max(0, v - 14) for v in dark))
        if lum(light) > 170:
            spec["cream"] = hx(light)
        if sat(accent) > 60:
            spec["brass"] = hx(accent)
            spec["gold"] = hx(accent)
    except Exception:
        return {}
    return spec


_PRODUCT_BUILD = '''#!/usr/bin/env python3
"""Generated product-video build (user product pool)."""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(HERE, "autonomous_script.json"), encoding="utf-8") as fh:
    spec = json.load(fh)
plan = spec["plan"]
film = Film(spec["title"], plan["duration"], spec=plan.get("spec") or None)
imgs = plan["images"]
film.hero("s1", imgs[0], t0=0.0, t1=4.0,
          title=plan["hero_title"], sub=plan["hero_sub"])
film.closeup("s2", imgs[1 % len(imgs)], t0=4.0, t1=7.5,
             title=plan["closeup_title"])
film.feature("s3", imgs[2 % len(imgs)], plan["feature_headline"],
             t0=7.5, t1=11.0, sub=plan["feature_sub"])
film.lockup("s4", plan["brand"], plan["tagline"], t0=11.0, t1=13.5)
film.build(os.path.join(OUT, "index.html"))
shared = os.path.normpath(os.path.join(HERE, "..", "..", "_shared"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"]:
    shutil.copy(os.path.join(shared, asset), OUT)
for img in imgs:
    shutil.copy(os.path.join(HERE, img), OUT)
print(f"autonomous build: product-video {len(imgs)} pool images "
      f"{plan['duration']:.1f}s source=user-product-pool")
'''


def build_product_pool_html(beats: list[str], out_dir: str | Path,
                            *, title: str = "",
                            pool_media: list | None = None,
                            pool_labels: list | None = None) -> dict:
    """Fresh product-video composition from the user's screenshots.

    Shotcraft grammar (hero -> closeup -> feature -> lockup, one
    effect per shot then HOLD) over the user's OWN uploaded product
    media only. Copy comes from the script beats; design tokens are
    measured from the first screenshot. Short/empty pool raises the
    upload reason — the shipped Domino captures are never reused.
    """
    paths = _validate_pool_images("product-video", pool_media)
    clean = _clean_beats(beats)
    if not clean:
        raise MotionDesignError(
            "Motion template 'product-video': script beats were "
            "empty — nothing to build.")
    brand = _short_label(title or "Your Product", 22) or "YOUR PRODUCT"
    labels = [str(x) for x in (pool_labels or [])]
    spec = _product_spec_from_image(paths[0])
    plan = {
        "duration": 13.5,
        "spec": spec,
        "images": [f"product{i + 1}{p.suffix.lower() or '.png'}"
                   for i, p in enumerate(paths)],
        "hero_title": brand,
        "hero_sub": _short_label(clean[0], 34),
        "closeup_title": _short_label(
            clean[1] if len(clean) > 1 else clean[0], 28),
        "feature_headline": _short_label(
            clean[2] if len(clean) > 2 else clean[-1], 26),
        "feature_sub": _short_label(clean[-1], 34),
        "brand": brand,
        "tagline": _short_label(clean[-1], 40),
    }
    spec_doc = {"title": brand.title(), "beats": clean, "plan": plan}
    skills_loaded = load_template_skill_playbooks("product-video")
    work = _stage_template_work("product-video", out_dir)
    for name, path in zip(plan["images"], paths):
        shutil.copyfile(path, work / name)
    (work / "autonomous_script.json").write_text(
        json.dumps(spec_doc), encoding="utf-8")
    (work / "autonomous_build.py").write_text(
        _PRODUCT_BUILD, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "autonomous_build.py"],
        cwd=str(work), capture_output=True, text=True, timeout=600,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if proc.returncode != 0:
        raise MotionDesignError(
            "Motion template 'product-video' pool build failed "
            f"(exit {proc.returncode}):\n{proc.stderr[-2000:]}")
    index_html = work / "example_build" / "index.html"
    if not index_html.is_file():
        raise MotionDesignError(
            "Motion template 'product-video' pool build produced "
            f"no index.html (expected {index_html})")
    return {
        "key": "product-video",
        "index_html": str(index_html),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "scenes": 4,
        "duration_seconds": plan["duration"],
        "media_source": "user-product-pool",
        "pool_media": [p.name for p in paths],
        "pool_labels": labels,
        "design_spec": spec,
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def _drawtext_safe(text: str, limit: int = 42) -> str:
    cleaned = re.sub(r"[':\\%]", " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return _short_label(cleaned, limit)


def build_raw_footage_pool_video(beats: list[str],
                                 out_dir: str | Path,
                                 *, title: str = "",
                                 pool_media: list | None = None,
                                 pool_labels: list | None = None) -> dict:
    """Raw-footage comparison assembled from the user's own clips.

    The EDL is built from the first two pool clips (least-recently
    used first, chosen by the caller): up to 3 matched pairs, same
    order both sides, fixed side-by-side layout with side labels —
    the template's grammar. Assembly is one ffmpeg pass at
    ultrafast/1-thread (free-tier memory lesson) with NO audio:
    neither side's audio is mixed in, and the choice is named in
    the result. Short/empty pool raises the upload reason.
    """
    paths = [Path(p) for p in (pool_media or [])]
    if len(paths) < POOL_MIN_ITEMS["footage"]:
        raise _pool_shortfall("raw_footage_topic_video", len(paths))
    clean = _clean_beats(beats)
    labels = [str(x) for x in (pool_labels or [])]
    sides = []
    for i, path in enumerate(paths[:2]):
        if not path.is_file() or path.stat().st_size == 0:
            raise MotionDesignError(
                f"Motion template 'raw_footage_topic_video': pool "
                f"clip {path.name!r} is missing on disk — "
                "re-upload it; refusing to substitute AI art.")
        info = _probe_video(path)
        if info["duration"] < 2.0:
            raise MotionDesignError(
                f"Motion template 'raw_footage_topic_video': pool "
                f"clip {path.name!r} is only "
                f"{info['duration']:.1f}s — clips need at least 2s.")
        label = (labels[i] if i < len(labels) and labels[i]
                 else path.stem)
        sides.append({"path": path, "duration": info["duration"],
                      "label": _drawtext_safe(label, 26) or f"SIDE {i+1}"})
    shortest = min(s["duration"] for s in sides)
    pairs = 3 if shortest >= 9 else (2 if shortest >= 5 else 1)
    pair_dur = round(min(4.0, shortest / pairs - 0.1), 2)
    if pair_dur < 1.5:
        pair_dur = round(shortest / pairs, 2)
    edl = []
    for i in range(pairs):
        start = round(i * (shortest / pairs), 2)
        edl.append({
            "id": i + 1, "start": start, "duration": pair_dur,
            "moment": _drawtext_safe(
                clean[i] if i < len(clean)
                else f"Matched moment {i + 1}", 40),
        })
    skills_loaded = load_template_skill_playbooks(
        "raw_footage_topic_video")
    work = _stage_template_work("raw_footage_topic_video", out_dir)
    build_dir = work / "example_build"
    build_dir.mkdir(parents=True, exist_ok=True)
    font = str((Path(out_dir) / "_shared" / "Poppins-Bold.ttf")
               .resolve())
    title_text = _drawtext_safe(title or "Two sides", 40) or "TWO SIDES"
    filters = []
    for i, pair in enumerate(edl):
        for side_idx, tag in enumerate(("a", "b")):
            filters.append(
                f"[{side_idx}]trim=start={pair['start']}:"
                f"duration={pair['duration']},setpts=PTS-STARTPTS,"
                "fps=30,scale=540:960:force_original_aspect_ratio="
                "increase,crop=540:960,setsar=1,"
                f"drawtext=fontfile={font}:"
                f"text='{sides[side_idx]['label']}':fontsize=34:"
                "fontcolor=white:borderw=2:bordercolor=black:"
                f"x=(w-text_w)/2:y=28[v{i}{tag}]")
        filters.append(
            f"[v{i}a][v{i}b]hstack=inputs=2,"
            "pad=1080:1920:0:360:black,"
            f"drawtext=fontfile={font}:text='{title_text}':"
            "fontsize=46:fontcolor=white:borderw=2:"
            "bordercolor=black:x=(w-text_w)/2:y=170,"
            f"drawtext=fontfile={font}:"
            f"text='PAIR {i + 1} - {pair['moment']}':fontsize=36:"
            "fontcolor=#F4D375:borderw=2:bordercolor=black:"
            "x=(w-text_w)/2:y=1400,"
            f"drawtext=fontfile={font}:"
            f"text='{sides[0]['label']} - {sides[1]['label']}':"
            "fontsize=26:fontcolor=white:borderw=1:"
            "bordercolor=black:x=(w-text_w)/2:y=1760"
            f"[p{i}]")
    filters.append(
        "".join(f"[p{i}]" for i in range(pairs))
        + f"concat=n={pairs}:v=1:a=0[vout]")
    out_mp4 = build_dir / "out.mp4"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(sides[0]["path"]), "-i", str(sides[1]["path"]),
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
        "-movflags", "+faststart", str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=900)
    if proc.returncode != 0 or not out_mp4.is_file():
        raise MotionDesignError(
            "Motion template 'raw_footage_topic_video' ffmpeg "
            f"assembly failed (exit {proc.returncode}): "
            f"{(proc.stderr or '')[-1200:]}")
    duration = round(pair_dur * pairs, 2)
    review = build_dir / "index.html"
    review.write_text(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        f"<title>{title_text} — raw footage review</title></head>"
        "<body style=\"background:#111;color:#eee;font-family:"
        "sans-serif;padding:24px\">"
        f"<h1>{title_text}</h1>"
        "<video src=\"out.mp4\" controls loop "
        "style=\"width:540px\"></video>"
        "<p>Sources: your own uploaded footage pool — "
        f"A: {sides[0]['label']} ({sides[0]['path'].name}), "
        f"B: {sides[1]['label']} ({sides[1]['path'].name}). "
        "Audio: none (neither side mixed in).</p>"
        f"<p>EDL pairs: {json.dumps(edl)}</p>"
        "</body></html>", encoding="utf-8")
    return {
        "key": "raw_footage_topic_video",
        "index_html": str(review),
        "work_dir": str(work),
        "skills_loaded": skills_loaded,
        "scenes": pairs,
        "duration_seconds": duration,
        "video_path": str(out_mp4),
        "media_source": "user-footage-pool",
        "pool_media": [s["path"].name for s in sides],
        "pool_labels": [s["label"] for s in sides],
        "edl": edl,
        "audio": None,
        "stdout": (f"autonomous build: raw_footage {pairs} pairs "
                   f"{duration:.1f}s source=user-footage-pool"),
    }
