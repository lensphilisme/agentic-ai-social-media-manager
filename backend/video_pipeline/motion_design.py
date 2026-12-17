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
    no playbook is ever loaded twice. (Under the current map every
    template's own skill is also a pipeline stage, so the ``template``
    group is empty for all eight — the render is governed by the 18 shared
    playbooks + STUDIO.md. The group is kept so a future template with a
    non-pipeline signature skill loads it here.)"""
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
# Script-driven autonomous render (god-level wave item 1).
#
# ``render_motion_template`` above renders the template's SHIPPED EXAMPLE
# composition — right for proofs/thumbnails, wrong for autonomous posting
# (the same example video would publish again and again, and the
# mindsetvibrations README's iron rule forbids reusing its diagram
# sequence for different content). The autonomous pipeline therefore
# builds a FRESH composition from the generated script beats:
# mindsetvibrations first (its Film/karaoke/motif API is scriptable);
# other motion templates have no script-driven builder yet and raise a
# clear error instead of silently publishing their example.
# ---------------------------------------------------------------------------

#: Motion templates with a fresh-script autonomous builder.
SCRIPT_RENDER_TEMPLATES: frozenset[str] = frozenset({"mindsetvibrations"})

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
            keyword = max(
                (w.strip(".,!?;:'\"") for w in chunk_words),
                key=lambda w: len(w) if w.isalpha() else 0,
                default="",
            )
            phrases.append({
                "words": chunk_words,
                "lines": chunk_lines,
                "keyword": keyword.upper()[:14] if len(keyword) >= 4 else "",
                "duration": round(max(2.6, len(chunk_words) * 0.34 + 0.9), 2),
            })
            if len(phrases) >= _MAX_SCRIPT_PHRASES:
                return phrases
    return phrases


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
    motif = i % 4
    if motif == 0:
        film.m_circle(f"d{i + 1}", 540, 770, 150, t0=t + 0.1,
                      label=keyword or "ONE IDEA")
    elif motif == 1:
        film.m_teal_circle(f"d{i + 1}", 540, 770, 150, t0=t + 0.1,
                           dur=max(1.0, dur - 0.4),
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


def build_motion_script_html(key: str, beats: list[str],
                             out_dir: str | Path,
                             *, title: str = "") -> dict:
    """Build a fresh composition from script ``beats`` (no HyperFrames).

    Only templates in :data:`SCRIPT_RENDER_TEMPLATES` support this;
    others raise :class:`MotionDesignError` — autonomous posting must
    never fall back to publishing a template's shipped example.
    """
    get_motion_template(key)  # unknown key raises, as everywhere else
    if key not in SCRIPT_RENDER_TEMPLATES:
        raise MotionDesignError(
            f"Motion template {key!r} has no autonomous script renderer "
            f"yet (supported: {sorted(SCRIPT_RENDER_TEMPLATES)}); it "
            "stays Studio-manual until its fresh-script builder lands."
        )
    phrases = plan_script_phrases(beats)
    if not phrases:
        raise MotionDesignError(
            f"Motion template {key!r}: script beats were empty — "
            "nothing to build."
        )
    skills_loaded = load_template_skill_playbooks(key)
    work = _stage_template_work(key, out_dir)
    (work / "autonomous_script.json").write_text(
        json.dumps({"title": (title or "Untitled")[:120],
                    "phrases": phrases}),
        encoding="utf-8",
    )
    (work / "autonomous_build.py").write_text(
        _AUTONOMOUS_BUILD_SCRIPT, encoding="utf-8")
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
        "phrases": len(phrases),
        "duration_seconds": round(
            sum(p["duration"] for p in phrases) + 0.4, 2),
        "stdout": proc.stdout.strip().splitlines()[-1]
        if proc.stdout.strip() else "",
    }


def render_motion_script(key: str, beats: list[str],
                         out_dir: str | Path,
                         *, title: str = "",
                         fps: int = HYPERFRAMES_FPS,
                         with_hyperframes: bool = True,
                         tmpdir: str | Path | None = None) -> dict:
    """Fresh-script build + HyperFrames render to MP4 (silent).

    Same contract as :func:`render_motion_template`, but the
    composition is built from ``beats`` instead of the shipped
    example. No voice-over is muxed: the karaoke timings are authored
    stand-ins, like the example build.
    """
    prereqs = check_prerequisites()
    _require_prereqs(prereqs, need_hyperframes=with_hyperframes)
    built = build_motion_script_html(key, beats, out_dir, title=title)
    result = {**built, "video_path": None, "fps": fps}
    if not with_hyperframes:
        return result
    build_dir = Path(built["index_html"]).parent
    result.update(_render_hyperframes(key, build_dir, out_dir,
                                      fps=fps, tmpdir=tmpdir))
    return result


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
