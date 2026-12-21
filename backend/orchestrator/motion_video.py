"""Autonomous motion/video execution (god-level wave item 1).

Motion and deep-video templates selected in the template picker
(``agent.preferred_templates``) used to be Studio-manual only: the
scheduler ignored them, so selecting e.g. ``mindsetvibrations`` never
produced a post on its own. This module is the missing wire:

    render -> draft -> self-judge -> approval gate -> queue -> publish

The scheduler (``backend/workers/tasks.py:ensure_scheduled_queue``,
driven by the cron tick and agent cycles) owns slots, topics, the
per-tick generation-slot cap and the tick deadline; this module owns
everything motion/video-specific:

- **Selection**: a slot becomes a motion/video slot when the
  deterministic per-slot rotation over the agent's picker selection
  lands on a motion/video template id. Selecting only
  ``mindsetvibrations`` makes every slot a motion slot; selecting it
  alongside nine quote templates makes roughly one slot in ten a
  motion slot. No selection, no motion/video — existing behaviour for
  every other agent is unchanged.
- **Render**: video templates reuse the Studio pipeline
  (``backend/manual/video_service.py:generate_ai_video`` — script,
  voice, edit, its own judge). Motion templates build a FRESH
  composition from a generated script
  (``motion_design.render_motion_script``); the shipped example
  composition is never published. Since wave 4 every motion
  template has a supply: script templates from beats alone,
  colored-pencil/storyboard-film from gateway art under the owner's
  user_id, product-video/raw_footage from the owner's uploaded
  media pools. Pool templates below their pool minimum are
  EXCLUDED from the autonomous rotation (logged once per template
  per process, never retry-failed every tick): an agent that
  selected only pool-short motion falls back to normal text/quote
  content instead of failure spam, and the picker shows the
  upload reason + CTA. A direct render call for one fails clearly
  with the same reason. AI art never stands in for a product or
  for footage.
- **Durable media**: a rendered file is ingested through the media
  storage factory (``agent_<id>/motion_video/...`` ->
  ``/media-files/...``) before it can be queued, so the post never
  carries an ephemeral absolute disk path (``motion_autonomous/`` /
  ``video_generate/``) that publish/Instagram cannot read after a
  redeploy. Ingest failure = render failure, nothing queued.
- **Self-judge always**: the script is judged with the same
  deterministic judge as the orchestrator. A failing script is never
  queued — for motion it is not even rendered.
- **Approval gate**: ``effective_require_human_approval`` (per-agent
  override, else the admin global toggle, default autonomous). ON ->
  the post waits as an unapproved draft; OFF -> it is scheduled
  approved and publish-due sends it at its slot.
- **Quota charged once**: one ``image`` reservation per render
  attempt, mirroring the Studio AI-video job route; the script's
  ``text`` reservation happens inside the content engine, exactly as
  for every other generated post. A judge-held motion script charges
  no image quota because nothing renders.
- **Tick budget**: at most ``MAX_RENDERS_PER_TICK`` renders start per
  generation phase (and never more than the cron tick's generation
  slot cap, which the scheduler already enforces), and a render never
  starts when the tick deadline is closer than
  ``MIN_RENDER_WINDOW_S`` — the slot defers to a later tick instead.
  Publish-due runs before/after generation in its own thread, so a
  long render never blocks due posts.
- **Failure**: a render/judge failure leaves no draft and no queue
  entry. The scheduler's reservation row is marked ``failed`` with a
  clear ``error_message`` (which the notifications centre surfaces as
  a publish-failure notification), an ``AgentActionLog`` row records
  the outcome, the topic is released for a later retry, and the
  failure is logged. Nothing is silently dropped and nothing
  half-rendered is queued.

The renderer is injectable (``renderer=``) so tests run the whole
wire with a fake renderer — no HyperFrames, TTS or LLM required.
"""
from __future__ import annotations

import hashlib
import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

#: Renders started per generation phase. One render can take minutes
#: (HyperFrames / TTS + ffmpeg), so a tick starts at most one; the
#: cron tick's generation-slot cap (``cron_tick_max_generation_slots``)
#: bounds the tick as a whole on top of this.
MAX_RENDERS_PER_TICK = 1

#: Do not start a render with less than this much tick budget left;
#: defer the slot to a later tick instead of overrunning into the
#: next publish phase.
MIN_RENDER_WINDOW_S = 45.0


@dataclass
class RenderOutcome:
    """Result of one motion/video slot attempt."""

    status: str  # rendered | judge_failed | render_failed
    family: str  # motion | video
    template_key: str
    video_path: str | None = None
    caption: str = ""
    script_text: str = ""
    judge: dict = field(default_factory=dict)
    error: str | None = None
    # Wave 85: "text"/"image" when the attempt was refused by the
    # owner's daily generation quota (script text quota, render
    # image quota, gateway art). The scheduler marks that owner
    # quota-exhausted for the tick from this structured signal --
    # never by parsing the error string, and never for provider-key
    # quota or concurrency-busy 429s.
    quota_kind: str | None = None


# Renderer contract: (agent, topic, family, template_key, db) ->
# RenderOutcome. The default renderer below is the production one;
# tests inject a fake with the same signature.
Renderer = Callable[..., RenderOutcome]


_FAMILY_IDS_CACHE: tuple[set[str], set[str]] | None = None


def _family_ids() -> tuple[set[str], set[str]]:
    # Registries are local static data; the motion inventory reads the
    # filesystem, so resolve once per process instead of per slot.
    global _FAMILY_IDS_CACHE
    if _FAMILY_IDS_CACHE is None:
        from backend.template_catalog import (
            motion_template_ids,
            video_template_ids,
        )

        _FAMILY_IDS_CACHE = (motion_template_ids(), video_template_ids())
    return _FAMILY_IDS_CACHE


_UNSUPPORTED_LOGGED: set[str] = set()


def supported_motion_ids(pool_counts: dict | None = None) -> frozenset[str]:
    """Motion templates eligible for autonomous rotation.

    Script + gateway-art templates always; pool templates
    (product-video, raw_footage_topic_video) only when the agent
    owner's media pool meets its minimum — ``pool_counts`` is
    ``{"product": n, "footage": n}`` for that owner. Unknown counts
    (None) keep pool templates OUT: never assume uploads exist.
    """
    try:
        from backend.video_pipeline.motion_design import (
            GATEWAY_ART_TEMPLATES,
            POOL_MIN_ITEMS,
            POOL_TEMPLATES,
            SCRIPT_RENDER_TEMPLATES,
        )

        eligible = set(SCRIPT_RENDER_TEMPLATES) | set(GATEWAY_ART_TEMPLATES)
        counts = pool_counts or {}
        for key, kind in POOL_TEMPLATES.items():
            if int(counts.get(kind) or 0) >= POOL_MIN_ITEMS[kind]:
                eligible.add(key)
        return frozenset(eligible)
    except Exception:  # registry is local data; never widen on failure
        return frozenset({"mindsetvibrations"})


def pool_counts_for(db, user_id) -> dict:
    """Owner pool counts for rotation; {} on any failure (pool
    templates stay out rather than failing the tick)."""
    try:
        from backend.media_pools import pool_counts

        return pool_counts(db, int(user_id))
    except Exception:
        logger.warning("media pool count lookup failed", exc_info=True)
        return {}


def unsupported_motion_selected(preferred_templates,
                                pool_counts: dict | None = None) -> list[str]:
    """Selected motion ids not eligible for autonomous rotation.

    That is pool templates whose owner's pool is below its minimum
    (upload more media to enable them) — every motion template has
    a builder since wave 4, so nothing is Studio-only any more.
    """
    motion_ids, _video_ids = _family_ids()
    supported = supported_motion_ids(pool_counts)
    out: list[str] = []
    for tid in preferred_templates or []:
        tid = str(tid)
        if tid in motion_ids and tid not in supported and tid not in out:
            out.append(tid)
            if tid not in _UNSUPPORTED_LOGGED:
                _UNSUPPORTED_LOGGED.add(tid)
                logger.info(
                    "Motion template %s excluded from autonomous "
                    "rotation: its media pool is below the minimum "
                    "(upload product/footage media to enable it)",
                    tid,
                )
    return out


def selected_motion_video(preferred_templates,
                          pool_counts: dict | None = None
                          ) -> list[tuple[str, str]]:
    """Autonomously-runnable picker-selected (family, key) pairs.

    Pool templates below their pool minimum are excluded (logged
    once per template per process) so autonomous selection never
    picks and retry-fails them every tick; video templates and
    eligible motion stay in the rotation.
    """
    motion_ids, video_ids = _family_ids()
    supported = supported_motion_ids(pool_counts)
    picked: list[tuple[str, str]] = []
    for tid in preferred_templates or []:
        tid = str(tid)
        pair = None
        if tid in motion_ids:
            if tid not in supported:
                if tid not in _UNSUPPORTED_LOGGED:
                    _UNSUPPORTED_LOGGED.add(tid)
                    logger.info(
                        "Motion template %s excluded from autonomous "
                        "rotation: its media pool is below the "
                        "minimum (upload media to enable it)", tid,
                    )
                continue
            pair = ("motion", tid)
        elif tid in video_ids:
            pair = ("video", tid)
        if pair and pair not in picked:
            picked.append(pair)
    # mindsetvibrations is the first motion template with an
    # autonomous script renderer; when selected it leads the rotation.
    picked.sort(key=lambda p: 0 if p[1] == "mindsetvibrations" else 1)
    return picked


def choose_template_for_slot(
    preferred_templates, *, agent_id: int, page_id: int, slot_iso: str,
    pool_counts: dict | None = None,
) -> tuple[str, str] | None:
    """Deterministic rotation: is this slot a motion/video slot?

    The rotation runs over the agent's eligible picker selection
    (deduped, order preserved, unsupported motion excluded): the
    slot's hash picks one eligible template, and the slot is a
    motion/video slot only when that pick is a motion/video
    template. Share of motion/video slots therefore matches their
    share of the eligible selection, with no randomness — the same
    slot always decides the same way across ticks/retries. Selecting
    only unsupported motion leaves no motion/video pick, so every
    slot falls back to normal content (no failure spam).
    """
    unsupported = set(unsupported_motion_selected(
        preferred_templates, pool_counts))
    selected = [str(t) for t in (preferred_templates or [])]
    selected = [t for t in dict.fromkeys(selected) if t not in unsupported]
    if not selected:
        return None
    motion_video = dict(
        (key, family) for family, key in
        selected_motion_video(selected, pool_counts)
    )
    if not motion_video:
        return None
    digest = hashlib.sha256(
        f"{agent_id}:{page_id}:{slot_iso}".encode()
    ).hexdigest()
    picked = selected[int(digest, 16) % len(selected)]
    family = motion_video.get(picked)
    return (family, picked) if family else None


def render_deferred_reason(
    *, renders_used: int, deadline_monotonic: float | None,
    now_monotonic: float | None = None,
    max_renders: int | None = None,
) -> str | None:
    """Why a render must not start now, or None when it may.

    Enforces the render cap and the tick-deadline window; the caller
    defers the slot (no reservation, no topic claim) so a later tick
    retries it and publish-due is never held up. ``max_renders`` is
    the caller's remaining per-tick render budget (the cron tick
    threads one budget through scheduler + agent cycles); it defaults
    to ``MAX_RENDERS_PER_TICK`` and never exceeds it.
    """
    cap = MAX_RENDERS_PER_TICK if max_renders is None else max(
        0, min(int(max_renders), MAX_RENDERS_PER_TICK))
    if renders_used >= cap:
        return "render_cap"
    if deadline_monotonic is not None:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        if deadline_monotonic - now < MIN_RENDER_WINDOW_S:
            return "deadline_window"
    return None


def approval_required(agent) -> bool:
    """Approval gate for this agent (admin toggle, default autonomous)."""
    from backend.orchestrator.approval import effective_require_human_approval

    return effective_require_human_approval(
        dict(getattr(agent, "guardrails", None) or {})
    )


def _reserve_render_quota(agent, amount: int = 1) -> None:
    """Charge the image-quota units a render attempt costs.

    Mirrors the Studio AI-video job route (reserve at enqueue). The
    script's text quota is reserved inside the content engine.
    Gateway-art templates (colored-pencil/storyboard-film) pass the
    actual capped image count they will spend (see
    ``motion_design.gateway_art_image_count``) instead of the flat 1.
    """
    from backend.security.quotas import reserve_generation

    reserve_generation(agent.user_id, "image", max(1, int(amount)))



def _visual_qa_or_repair(result: dict, *, template_key: str, topic: str,
                         db=None, agent=None) -> tuple[str, dict]:
    """QA the rendered file's visual layer; repair caption-only renders.

    The Studio pipeline's local render historically produced narration
    + captions over flat colour (no visual) and text-only judging
    passed it. Here the finished file is frame-sampled
    (``visuals.analyze_video_visuals``): a caption-only/blank render is
    re-rendered once through ``render_template_clip`` (gateway scene
    image -> local motion art, same narration audio + script) and the
    repaired file replaces it. If repair is impossible or still fails
    QA, raise — the slot is held, nothing caption-only is ever queued.
    Returns (video_path, visual_qa).
    """
    from backend.video_pipeline.visuals import (
        CaptionOnlyVideoError,
        analyze_video_visuals,
        assert_visual_layer,
    )

    video_path = str(result.get("video_path") or "")
    if not Path(video_path).is_file():
        # Not a local file (stamped/remote, or missing): no verdict is
        # invented here — durable ingest (store_rendered_video) fails
        # loudly on a missing file, and the publish gate frame-samples
        # resolvable media before anything goes out.
        return video_path, {"passed": True, "visual_layer": None,
                            "skipped": "video file not local",
                            "frames": [], "reasons": []}
    qa = analyze_video_visuals(video_path)
    if qa["passed"]:
        return video_path, qa
    logger.warning(
        "Autonomous %s render is caption-only/blank (%s); "
        "re-rendering with a visual layer", template_key, qa["reasons"])
    narration = str(result.get("narration") or "").strip()
    audio_path = str(result.get("audio_path") or "")
    if not narration or not audio_path or not Path(audio_path).is_file():
        raise CaptionOnlyVideoError(
            "Rendered video has no visual layer and cannot be repaired "
            "(narration/audio unavailable) — not queued. "
            + "; ".join(qa["reasons"]))
    from backend.video_pipeline.video_templates import render_template_clip

    repaired = render_template_clip(
        key=template_key, script=narration, topic=topic,
        narration_audio=audio_path, db=db,
        user_id=getattr(agent, "user_id", None), agent=agent,
    )
    repaired_path = str(repaired["video_path"])
    repaired_qa = assert_visual_layer(repaired_path)
    return repaired_path, repaired_qa


def _render_video_template(agent, topic: str, template_key: str, db) -> RenderOutcome:
    """Deep video template via the Studio pipeline (script->voice->edit)."""
    from backend.manual.video_service import generate_ai_video

    _reserve_render_quota(agent)
    result = generate_ai_video(
        agent=agent, prompt=topic, page_id=None, db=db,
        video_template=template_key,
    )
    judge = dict(result.get("judge") or {})
    script = result.get("script") or {}
    caption = (
        str(script.get("caption") or "").strip()
        or str(result.get("narration") or "").strip()
    )
    if not result.get("publishable", judge.get("passed")):
        # The classic render path renders even when the judge fails;
        # the autonomous wire never queues a judge-held script.
        return RenderOutcome(
            status="judge_failed", family="video",
            template_key=template_key, caption=caption,
            script_text=str(result.get("narration") or ""),
            judge=judge,
            error="Script failed the self-judge gate — not queued.",
        )
    if not result.get("video_path"):
        raise RuntimeError("Video render returned no video file.")
    # Visual QA gate (+ one repair re-render): caption-only video is
    # never queued for publishing, whatever the script judge said.
    video_path, visual_qa = _visual_qa_or_repair(
        result, template_key=template_key, topic=topic, db=db, agent=agent)
    judge = {**judge, "visual_qa": visual_qa,
             "visual_layer": visual_qa.get("visual_layer")}
    if not visual_qa.get("passed"):
        return RenderOutcome(
            status="judge_failed", family="video",
            template_key=template_key, caption=caption,
            script_text=str(result.get("narration") or ""),
            judge=judge,
            error="Finished video has no visual layer (caption-only) "
                  "— not queued.",
        )
    return RenderOutcome(
        status="rendered", family="video", template_key=template_key,
        video_path=video_path, caption=caption,
        script_text=str(result.get("narration") or ""), judge=judge,
    )


def _render_motion_template(agent, topic: str, template_key: str, db) -> RenderOutcome:
    """Motion template: fresh script -> judge -> render.

    Supply by template (wave 4): script templates from beats alone;
    colored-pencil/storyboard-film from gateway art requested under
    the agent owner's user_id; product-video/raw_footage from the
    owner's uploaded media pools. Pool shortfall fails BEFORE any
    script/quota work with the upload reason — publishing the
    shipped example or fake AI art is never the fallback.
    """
    from backend.video_pipeline.motion_design import (
        AUTONOMOUS_TEMPLATES,
        POOL_MIN_ITEMS,
        POOL_TEMPLATES,
        MotionDesignError,
        render_motion_script,
    )

    if template_key not in AUTONOMOUS_TEMPLATES:
        raise MotionDesignError(
            f"Motion template {template_key!r} has no autonomous "
            "builder yet. Studio-manual only."
        )

    pool_items: list = []
    pool_kind = POOL_TEMPLATES.get(template_key)
    if pool_kind:
        from backend.media_pools import pick_pool_items

        # Product: up to 3 screenshots (hero/closeup/feature).
        # Footage: up to 6 clips = 3 comparison pairs sequenced
        # across beats (Wave 57); 2 still suffice (one pair reused
        # at advancing offsets).
        want = 3 if pool_kind == "product" else 6
        try:
            pool_items = pick_pool_items(
                db, user_id=agent.user_id, kind=pool_kind,
                limit=want) if db is not None else []
        except Exception:
            pool_items = []
        if len(pool_items) < POOL_MIN_ITEMS[pool_kind]:
            from backend.video_pipeline.motion_design import (
                _pool_shortfall,
            )

            raise _pool_shortfall(template_key, len(pool_items))

    from backend.content_engine.engine import ContentGenerationEngine
    from backend.content_engine.models import ContentRequest, ViralPostSpec
    from backend.orchestrator.judge import derive_topic_noun, score_draft

    engine = ContentGenerationEngine()
    response = engine.generate(
        agent=agent,
        req=ContentRequest(
            agent_id=agent.id,
            platform="facebook",
            content_type="reel_script",
            spec=ViralPostSpec(
                topic=topic,
                tone=[x for x in [agent.tone or "engaging",
                                  agent.writing_style or "", "short"] if x],
            ),
            max_chars=600,
            # Skill injection: the motion template's own playbooks
            # govern this script (previously a generic reel_script
            # with no template skill at all).
            template_id=template_key,
        ),
    )
    out = dict(response.output or {})
    hook = str(out.get("hook") or "").strip()
    beats = [str(b).strip() for b in (out.get("beats") or []) if str(b).strip()]
    cta = str(out.get("call_to_action") or "").strip()
    caption = str(out.get("caption") or "").strip()
    script_lines = [line for line in [hook, *beats, cta] if line]
    narration = " ".join(script_lines)
    if not narration:
        raise RuntimeError("The motion script came back empty — no render started.")

    # Self-judge BEFORE rendering: a held script costs no render and
    # no image quota, and is never queued. Wave 6: the karaoke cues
    # the template will draw go to the judge, so caption readability
    # deducts (soft) instead of never being measured; the render
    # itself hard-fails only egregious cues (motion_design gate).
    from backend.video_pipeline.motion_design import motion_caption_cues

    from backend.content_engine.language import resolve_expected_language

    judge = score_draft(
        narration,
        guardrails=dict(agent.guardrails or {}),
        language=resolve_expected_language(None, agent),
        topic=topic,
        topic_noun=derive_topic_noun(topic),
        caption_cues=motion_caption_cues(script_lines),
        # Template owns its caption colours — contrast unmeasured,
        # never faked as white-on-black.
        caption_fg=None,  # type: ignore[arg-type]
        caption_bg=None,  # type: ignore[arg-type]
    )
    if not judge.get("passed"):
        return RenderOutcome(
            status="judge_failed", family="motion",
            template_key=template_key, caption=caption or narration,
            script_text=narration, judge=judge,
            error="Script failed the self-judge gate — not rendered or queued.",
        )

    from backend.video_pipeline.motion_design import gateway_art_image_count

    _reserve_render_quota(
        agent, amount=gateway_art_image_count(template_key, script_lines) or 1)
    from config.settings import settings

    out_dir = (
        Path(settings.media_local_dir) / "motion_autonomous"
        / f"{agent.id}-{uuid.uuid4().hex[:12]}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    pool_media = None
    pool_labels = None
    if pool_items:
        from backend.media_pools import materialize_pool_items

        pool_media = materialize_pool_items(
            pool_items, out_dir / "pool")
        pool_labels = [
            item.label or item.filename for item in pool_items]
    result = render_motion_script(
        template_key, script_lines, out_dir, title=hook or topic,
        user_id=getattr(agent, "user_id", None),
        pool_media=pool_media, pool_labels=pool_labels,
    )
    if pool_items and result.get("video_path"):
        # Rotate the pool: used items go to the back of the queue.
        try:
            from backend.media_pools import mark_pool_items_used

            mark_pool_items_used(db, pool_items)
        except Exception:
            logger.warning("pool use marking failed", exc_info=True)
    if not result.get("video_path"):
        raise RuntimeError("Motion render returned no video file.")
    from backend.video_pipeline.visuals import analyze_video_visuals

    if Path(str(result["video_path"])).is_file():
        visual_qa = analyze_video_visuals(str(result["video_path"]))
    else:
        visual_qa = {"passed": True, "visual_layer": None,
                     "skipped": "video file not local",
                     "frames": [], "reasons": []}
    judge = {**judge, "visual_qa": visual_qa,
             "visual_layer": visual_qa.get("visual_layer"),
             # Wave 6 gate verdict from the render (warn rides along
             # into the queued draft's judge record, never dropped).
             "caption_readability_gate": result.get("caption_readability")}
    if not visual_qa.get("passed"):
        return RenderOutcome(
            status="judge_failed", family="motion",
            template_key=template_key, caption=caption or narration,
            script_text=narration, judge=judge,
            error="Finished motion video has no visual layer "
                  "(caption-only/blank) — not queued.",
        )
    return RenderOutcome(
        status="rendered", family="motion", template_key=template_key,
        video_path=str(result["video_path"]),
        caption=caption or narration, script_text=narration, judge=judge,
    )


def default_renderer(agent, topic: str, family: str, template_key: str, db) -> RenderOutcome:
    if family == "video":
        return _render_video_template(agent, topic, template_key, db)
    return _render_motion_template(agent, topic, template_key, db)


def store_rendered_video(agent, family: str, template_key: str,
                         video_path: str) -> str:
    """Ingest a rendered file into durable media storage.

    Renderers write to ephemeral disk (``motion_autonomous/``,
    ``video_generate/``) and return absolute paths; a post carrying
    that path is unpublishable (Facebook/Instagram read
    ``/media-files/...`` through the owner-checked store, and the
    file dies on redeploy). Store the bytes through the storage
    factory under the agent's own prefix and return the
    ``/media-files/...`` URL. Already-stored/remote URLs pass
    through; a missing file or a storage-cap rejection raises so
    the slot fails clearly instead of queueing dead media.
    """
    value = str(video_path or "").strip()
    if value.startswith("/media-files/") or value.startswith("https://"):
        return value
    path = Path(value)
    if not path.is_file():
        raise RuntimeError(
            "Rendered video file is missing on the server — "
            "nothing was queued. The next tick will render again."
        )
    import mimetypes
    import re

    from backend.media_engine.storage import get_media_storage

    suffix = path.suffix.lower() if path.suffix.lower() in {
        ".mp4", ".mov", ".webm"} else ".mp4"
    safe_template = re.sub(r"[^A-Za-z0-9_-]+", "-", template_key)[:48]
    key = (
        f"agent_{int(agent.id)}/motion_video/"
        f"{family}-{safe_template}-{uuid.uuid4().hex[:12]}{suffix}"
    )
    return get_media_storage().put_bytes(
        key=key,
        data=path.read_bytes(),
        content_type=mimetypes.guess_type(path.name)[0] or "video/mp4",
    )


def render_slot(
    *, db, agent, topic: str, family: str, template_key: str,
    renderer: Renderer | None = None,
) -> RenderOutcome:
    """Run one motion/video slot attempt; never raises for render/judge.

    Failures come back as ``render_failed``/``judge_failed`` outcomes
    with a clear error, an action-log row and a log line — the caller
    marks the reservation failed (the notifications centre surfaces
    it) and releases the topic. No draft or queue entry is created
    here at all; the caller finalizes the reservation row only on
    ``rendered``.
    """
    render = renderer or default_renderer
    try:
        outcome = render(agent, topic, family, template_key, db)
        if outcome.status == "rendered":
            # Durable ingest at the wire boundary: whatever renderer
            # produced the file, only a stored /media-files/ URL may
            # reach the queue (see store_rendered_video).
            outcome.video_path = store_rendered_video(
                agent, family, template_key, outcome.video_path or "")
    except Exception as exc:
        from backend.errors import safe_error_message
        from backend.security.quotas import daily_quota_exhausted_kind

        outcome = RenderOutcome(
            status="render_failed", family=family,
            template_key=template_key,
            quota_kind=daily_quota_exhausted_kind(exc),
            error=safe_error_message(
                exc,
                f"{family} template {template_key} render failed. "
                "Check provider/render configuration before the next tick.",
            ),
        )
        logger.exception(
            "Autonomous %s render failed for agent %s template %s",
            family, agent.id, template_key,
        )
    if outcome.status != "rendered":
        logger.warning(
            "Autonomous %s slot held for agent %s template %s: %s (%s)",
            family, agent.id, template_key, outcome.status, outcome.error,
        )
        try:
            from backend.models.agent_action_log import AgentActionLog

            db.add(AgentActionLog(
                agent_id=agent.id,
                action_type=(
                    "motion_video_judge_held"
                    if outcome.status == "judge_failed"
                    else "motion_video_render_failed"
                ),
                target_id=template_key,
                detail={
                    "actor": f"agent:{agent.id}",
                    "family": family,
                    "template_key": template_key,
                    "judge_score": outcome.judge.get("score"),
                    "error": outcome.error,
                    "quota_kind": outcome.quota_kind,
                },
            ))
            db.commit()
        except Exception:
            db.rollback()
            logger.warning(
                "Could not log %s outcome for agent %s", outcome.status, agent.id
            )
    return outcome
