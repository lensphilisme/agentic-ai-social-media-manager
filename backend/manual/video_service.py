"""Manual AI video — MoneyPrinterTurbo-style script → voice → edit.

One shared path for "paste a link → video" and "type a prompt → video":
the link is first summarised by the discovery service (caller supplies
``source_text``), then:

1. script — ContentGenerationEngine, ``reel_script`` (needs an LLM key;
   the engine raises a clear RuntimeError when no provider is configured);
2. voice — unified free TTS chain (``backend/video_pipeline/tts.py``):
   Kokoro microservice when ``KOKORO_BASE_URL`` is set, else free
   in-process edge-tts; no provider = a clear error, never silence;
3. edit — a real 9:16 visual layer per script sentence (Muse gateway
   image when configured, else local motion art —
   ``backend/video_pipeline/visuals.py``; never solid colour), cut to
   the narration length, with the script beats burned in as captions
   via the Phase 1 caption burn-in (``backend/captions/burn.py``).
   The finished file must pass visual QA (``assert_visual_layer``) —
   caption-only/blank raises and nothing is stamped or queued.

No keys → a clear RuntimeError before anything is rendered. Nothing here
ever returns a fake or placeholder video.
"""
from __future__ import annotations

import shutil
import subprocess
import uuid
from pathlib import Path

from backend.captions.burn import burn_in, probe_duration
from backend.captions.models import CaptionStyle, Segment, Transcript
from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.models.ab_test import ABTest
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.orchestrator.judge import score_draft
from config.settings import settings


def _segments_for_cues(cues: list[str], duration: float) -> list[Segment]:
    """Caption segments spanning ``duration``, split by line length.

    Wave 120: equal time per cue gave a long beat the same window as
    a short hook, so its burned captions ran at 23-26 chars/sec and
    the judge blocked otherwise-readable scripts (and captions
    drifted from the narration, whose TTS time tracks text length).
    Weighting by character count keeps every cue near the narration's
    overall chars/sec. The last segment ends exactly at ``duration``.
    """
    weights = [max(1, len(line)) for line in cues]
    total = sum(weights) or 1
    segments: list[Segment] = []
    start = 0.0
    for i, (line, weight) in enumerate(zip(cues, weights)):
        end = duration if i == len(cues) - 1 else start + duration * weight / total
        segments.append(Segment(id=i, start=start, end=end, text=line))
        start = end
    return segments


def _stamp_video_post(
    *, db, agent: Agent, page_id: int, video_path: str, content: str,
    template_key: str, ab_test_id: int | None,
) -> Post:
    """Create the draft Post a rendered video is stamped onto (P3 fix a).

    The Post carries the agent, the page, the rendered media, and
    the caption ``template_key`` used for the burn; when ``ab_test_id``
    is given it is stamped too, so ``sync_ab_results_from_analytics``
    can pick the Post up once real Analytics exist for it. The Post is
    a DRAFT (``post_status="draft"``, not approved): rendering a video
    never publishes anything — publishing stays a separate, explicit
    step. Callers validate the page / test up front, before rendering.

    Durable media: renderers return an absolute path on ephemeral disk
    (``video_generate/...``), which Facebook treats as a ``file_url``,
    Instagram cannot sign, and a redeploy deletes. Ingest through the
    same helper the autonomous wire uses
    (``orchestrator.motion_video.store_rendered_video`` ->
    ``agent_<id>/motion_video/...`` -> ``/media-files/...``, owner
    resolved from the agent row) BEFORE creating the Post, so a
    missing file or a storage-cap rejection raises a clear error and
    no draft with dead media is ever created.
    """
    from backend.orchestrator.motion_video import store_rendered_video

    value = str(video_path or "").strip()
    if not value.startswith(("/media-files/", "https://")) \
            and not Path(value).is_file():
        raise RuntimeError(
            "Rendered video file is missing on the server — "
            "no draft post was created. Generate the video again."
        )
    media_url = store_rendered_video(agent, "video", template_key, value)
    post = Post(
        agent_id=agent.id,
        page_id=int(page_id),
        content=(content or "").strip() or "(AI video)",
        content_type="video",
        media_url=media_url,
        media_urls=[media_url],
        template_key=template_key,
        ab_test_id=ab_test_id,
        post_status="draft",
        approved=False,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def _resolve_video_post_target(*, db, agent: Agent, page_id: int | None,
                               ab_test_id: int | None):
    """Fail fast (before any render) when a requested Post target is bad.

    Returns the page id to stamp, or None when no Post was requested.
    Raises ValueError when the page does not belong to the agent's user,
    when an ``ab_test_id`` is given without a page to stamp it on, or
    when the named A/B test does not exist.
    """
    if page_id is None:
        if ab_test_id is not None:
            raise ValueError(
                "ab_test_id needs a page_id — a caption-template A/B test "
                "can only be stamped onto a Post, and no Post is created "
                "without a page."
            )
        return None
    page = db.get(Page, int(page_id))
    if page is None or int(page.user_id) != int(agent.user_id):
        raise ValueError(
            f"Page {page_id} not found for this influencer — no Post created."
        )
    if ab_test_id is not None and db.get(ABTest, int(ab_test_id)) is None:
        raise ValueError(f"Unknown ABTest id {ab_test_id} — no Post created.")
    return int(page_id)


def _video_post_session(db):
    """Session to use for the video Post: the caller's, or a fresh one.

    Returns (session, owns_it): the caller keeps owning a passed-in
    session; a session opened here is closed by the caller.
    """
    if db is not None:
        return db, False
    from backend.db.session import SessionLocal

    return SessionLocal(), True


def _watermark_text(agent: Agent, db, page_id: int | None) -> str:
    """Watermark = the Page's name (what viewers see), never the
    internal agent name. Custom agent watermark_text wins only when
    no target Page is known; disabled watermark stays off."""
    if not getattr(agent, "watermark_enabled", True):
        return ""
    if page_id is not None:
        try:
            session, owns = _video_post_session(db)
            try:
                page = session.get(Page, int(page_id))
                if page is not None and (page.name or "").strip():
                    return page.name.strip()
            finally:
                if owns:
                    session.close()
        except Exception:
            pass
    return (getattr(agent, "watermark_text", "") or "").strip()

def _kokoro_speak(text: str, out_path: Path) -> Path:
    """Narrate ``text`` into ``out_path`` (WAV) via the unified TTS chain.

    Name kept for back-compat (tests patch it): Kokoro when
    ``KOKORO_BASE_URL`` is set, else free in-process edge-tts, else a
    clear RuntimeError — never silence. See
    ``backend/video_pipeline/tts.py`` (``TTS_PROVIDER``).
    """
    from backend.video_pipeline.tts import speak

    return speak(text, out_path, voice="af_heart")


def _generate_moneyprinter_video(
    *, agent: Agent, narration: str, audio_path: Path, duration: float,
    topic: str, template_key: str, secondary_template_key: str | None = None,
    captions_mode: str = "captions",
    out_dir: Path, job_id: str,
    judge: dict, script: dict, page_id: int | None = None,
    ab_test_id: int | None = None, db=None, video_template: str | None = None,
    caption_override=None,
) -> dict:
    """MPT-style branch of generate_ai_video (P1, spec §6).

    The §6.5 gate applies here and BLOCKS the render: a below-threshold
    script raises instead of rendering (the classic path only reports
    ``publishable``). Footage is the per-sentence visual layer from
    ``build_visual_segments`` (gateway image or local motion art,
    labelled by ``visual_source``); the finished file must pass
    ``assert_visual_layer`` before any Post is stamped. No stock, no
    BGM unless a licensed track is configured
    (none is configured for the manual flow — narration-only mix).

    P3 fix (a): when ``page_id`` is given, the rendered video is also
    stamped onto a draft Post (template_key + ab_test_id) via
    :func:`_stamp_video_post`; without a page the render stays a local
    artefact only and no Post is created.
    """
    from backend.video_pipeline.moneyprinter import render_mpt_style_video
    from backend.video_pipeline.visuals import (
        assert_visual_layer,
        build_visual_segments,
        visual_source_summary,
    )

    # P4: a video template's pipeline settings apply here — its MPT
    # overrides and hold kind, not just its caption template.
    mpt_overrides: dict = {}
    hold_kind = "standard"
    bpm_category = None
    if video_template:
        from backend.video_pipeline.video_templates import resolve_video_template

        tpl = resolve_video_template(video_template)
        mpt_overrides = dict(tpl.pipeline.mpt_overrides)
        hold_kind = tpl.pipeline.hold_kind
        bpm_category = tpl.pipeline.bpm_category
    # Real visual layer per sentence (gateway image -> local motion
    # art -> honest fail); solid-colour base segments are gone.
    media_clips = build_visual_segments(
        narration, out_dir, topic=topic, template_key=video_template,
        db=db, user_id=getattr(agent, "user_id", None),
    )
    result = render_mpt_style_video(
        script=narration, topic=topic, category=bpm_category,
        influencer=getattr(agent, "name", None),
        media_clips=media_clips, narration_audio=audio_path,
        template_key=template_key, secondary_template_key=secondary_template_key,
        captions_mode=captions_mode,
        out_dir=out_dir, job_id=job_id,
        mpt_overrides=mpt_overrides, hold_kind=hold_kind,
        video_template=video_template,
        caption_override=caption_override,
        watermark_text=_watermark_text(agent, db, page_id),
        agent=agent,
    )
    # QA gate BEFORE stamping: caption-only/blank raises, no draft Post.
    visual_qa = assert_visual_layer(result["video_path"])
    post = None
    if page_id is not None:
        session, owns_session = _video_post_session(db)
        try:
            post = _stamp_video_post(
                db=session, agent=agent, page_id=page_id,
                video_path=result["video_path"],
                content=script.get("caption") or narration,
                template_key=template_key, ab_test_id=ab_test_id,
            )
        finally:
            if owns_session:
                session.close()
    return {
        "ok": True,
        "job_id": job_id,
        "render_style": "moneyprinter",
        "provider": "moneyprinter",
        "script": script,
        "narration": narration,
        "duration_seconds": result["duration_seconds"],
        "audio_path": str(audio_path),
        # Stamped -> durable /media-files/ path (job preview plays it);
        # unstamped -> the local artefact path, as before.
        "video_path": post.media_url if post else result["video_path"],
        "media_url": post.media_url if post else None,
        "ass_path": result["ass_path"],
        "report_path": result["report_path"],
        "report": result["report"],
        "judge": judge,
        "visual_qa": visual_qa,
        **visual_source_summary(media_clips),
        "publishable": result["publishable"] and bool(visual_qa.get("passed")),
        "disposition": result["disposition"],
        "post_id": post.id if post else None,
        "template_key": template_key,
        "video_template": video_template,
        "ab_test_id": post.ab_test_id if post else None,
    }


def _generate_ai_provider_video(
    *, agent: Agent, narration: str, audio_path: Path, duration: float,
    cues: list, segments: list, transcript: Transcript, topic: str,
    template_key: str, captions_mode: str, out_dir: Path, job_id: str,
    judge: dict, script: dict, page_id: int | None = None,
    ab_test_id: int | None = None, db=None, video_tpl=None, provider=None,
    caption_override=None,
) -> dict:
    """Hosted AI-video branch of generate_ai_video (P5, fal.ai first).

    The judge gate BLOCKS a paid generation here — a failing script raises
    before any fal call is made, so a bad script can never cost money.
    Beats are split into ~5 s clips (``plan_clips``), clip 1 is
    text-to-video and later clips are image-to-video chained from the
    previous clip's last frame, then the clips are concatenated, the
    Kokoro narration is mixed in, and the template's captions are burned
    on top (including the template's secondary caption template, e.g. the
    finance headline cards). With ``page_id`` the video is stamped onto
    a draft Post — rendering never publishes.
    """
    from backend.video_pipeline.ai_video import (
        generate_chained_video,
        mux_narration,
        plan_clips,
    )
    from config.settings import settings as _settings

    if not judge.get("passed"):
        # Keep this authored, user-actionable message inside the
        # safe_error_message contract (single line, <=240 chars) —
        # otherwise Wave 2D sanitizing replaces it with a generic
        # "Video generation failed" and the user never learns the
        # script was held by the judge (retrying cannot help).
        head = (
            f"Script failed the judge gate (score {judge.get('score')}/100) — "
            "no paid AI-video generation was started. Reasons: "
        )
        reasons = "; ".join(
            " ".join(str(r).split())
            for r in (judge.get("reasons") or ["script failed the judge gate"])
        )
        message = head + reasons
        if len(message) > 240:
            message = message[:237].rstrip() + "..."
        raise RuntimeError(message)
    beat_seconds = [max(0.1, s.end - s.start) for s in segments]
    clips = plan_clips(cues, beat_seconds, max_clips=_settings.fal_max_clips)
    chained = generate_chained_video(
        provider, template=video_tpl, clips=clips, out_dir=out_dir, job_id=job_id,
    )
    with_audio = mux_narration(
        chained["video_path"], audio_path, out_dir / "with-audio.mp4",
    )
    final_path = burn_in(
        with_audio, transcript, out_dir / "video.mp4",
        style=CaptionStyle(
            template_key=template_key, captions_mode=captions_mode,
            secondary_template_key=video_tpl.pipeline.secondary_caption_template,
            caption_override=caption_override,
            watermark_text=_watermark_text(agent, db, page_id),
        ),
    )
    post = None
    if page_id is not None:
        session, owns_session = _video_post_session(db)
        try:
            post = _stamp_video_post(
                db=session, agent=agent, page_id=page_id,
                video_path=str(final_path),
                content=script.get("caption") or narration,
                template_key=template_key, ab_test_id=ab_test_id,
            )
        finally:
            if owns_session:
                session.close()
    return {
        "ok": True,
        "job_id": job_id,
        "render_style": "ai",
        "provider": chained.get("provider") or getattr(provider, "name", "fal"),
        "model": chained["model"],
        "resolution": chained["resolution"],
        "script": script,
        "narration": narration,
        "duration_seconds": round(duration, 2),
        "audio_path": str(audio_path),
        "video_path": post.media_url if post else str(final_path),
        "media_url": post.media_url if post else None,
        "clip_count": chained["clip_count"],
        "clips": chained["clips"],
        "total_video_seconds": chained["total_seconds"],
        "estimated_cost_usd": chained["estimated_cost_usd"],
        "judge": judge,
        # Visual QA from the chained generation (ai_video already
        # hard-fails a measured caption-only combined clip).
        "visual_qa": chained.get("visual_qa"),
        "visual_layer": chained.get(
            "visual_layer",
            bool((chained.get("visual_qa") or {}).get("passed"))
            if chained.get("visual_qa") is not None else None),
        "publishable": bool(judge["passed"]) and (
            chained.get("visual_qa") is None
            or bool(chained["visual_qa"].get("passed"))),
        "post_id": post.id if post else None,
        "template_key": template_key,
        "video_template": video_tpl.key,
        "ab_test_id": post.ab_test_id if post else None,
    }


def _visual_base_video(
    *, narration: str, topic: str, video_template: str | None, db,
    user_id: int | None, audio_path: Path, duration: float, out_dir: Path,
) -> tuple[Path, list[dict]]:
    """Classic path base: per-sentence visual segments + narration.

    Replaces the old solid-colour base (the caption-only defect): the
    visual layer comes from ``build_visual_segments`` (gateway image
    -> local motion art -> honest fail), concatenated (looped if the
    narration outlasts the segments) and trimmed to exactly the
    narration length, with the narration as the audio stream.
    Returns (base_path, media_clips) for the visual-source summary.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed — AI video cannot be edited.")
    from backend.video_pipeline.visuals import build_visual_segments

    media_clips = build_visual_segments(
        narration, out_dir, topic=topic, template_key=video_template,
        db=db, user_id=user_id,
    )
    concat_list = out_dir / "visual-concat.txt"
    concat_list.write_text("".join(
        f"file '{Path(c['path']).resolve()}'\n" for c in media_clips))
    out_path = out_dir / "base.mp4"
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-i", str(audio_path),
        "-map", "0:v", "-map", "1:a",
        "-t", f"{duration:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed building the visual base (exit {result.returncode}): "
            f"{result.stderr.strip()[-2000:]}"
        )
    return out_path, media_clips


def generate_ai_video(
    *, agent: Agent, prompt: str | None = None, source_text: str | None = None,
    template_key: str | None = None, captions_mode: str | None = None,
    render_style: str = "classic", page_id: int | None = None,
    ab_test_id: int | None = None, db=None,
    video_template: str | None = None,
    provider=None, provider_name: str | None = None,
) -> dict:
    """Script → voice → edit. Raises RuntimeError with a clear message when
    the LLM key or the voice service is missing — never a fake video.

    P4 — deep video templates (``video_template``, e.g. ``"zack-d-style"``):
    the template OWNS the look — its prompt block is composed into the
    script-generation prompt (via ``ContentRequest.video_template``), its
    pipeline caption template replaces ``template_key``, and its pipeline
    render style replaces ``render_style``. ``video_template`` is REQUIRED:
    there is no silent default — a missing/empty value raises ``ValueError``
    before any rendering starts, so the caller (or the user in the Studio
    picker, which shows the selected template) must pick one. An unknown
    ``video_template`` key raises ``ValueError`` the same way. NOTE: the
    legacy classic path (``template_key`` / ``render_style="classic"`` as
    passed) is no longer reachable through this function — a caller that
    wants it must pass a template whose pipeline render_style is "classic",
    which no shipped template has; the classic code remains in this module.

    P4 proposal 4 — ``captions_mode`` (``"captions"`` | ``"none"``):
    ``None`` means "not passed" and resolves to the template's pipeline
    ``captions_mode`` (a template may set ``"none"`` for a wordless
    variant — no captions burned on any of the three render paths).
    An explicit value wins over the template, including the route's
    ``"captions"`` default.

    P0: captions burn through the shared ASS path (``template_key`` /
    ``captions_mode`` flow into :class:`CaptionStyle`); the script is
    judge-scored with the same deterministic judge as the orchestrator
    (hook, AI tells, swap-the-noun). The transcript has per-beat segments
    but no word timings, so the payoff check is skipped, never fabricated.
    A failing judge does not block the render — this is a local artefact
    the user explicitly asked to generate; ``publishable`` reports the
    gate for the publish step.

    P1 (``render_style="moneyprinter"``): the same script + voice go
    through the MPT-style path (``backend/video_pipeline/moneyprinter.py``)
    instead — §6 config defaults, semantic footage matching over
    per-sentence visual segments (gateway image / local motion art), variable
    clip durations, ducked mix, ASS burned last, post-render scoring.
    Unlike the classic path, the §6.5 script gate BLOCKS the render here:
    a below-threshold script raises (regenerate, never render).

    P3 fix (a) — caption-template stamping: pass ``page_id`` to also
    create a draft Post stamped with the ``template_key`` used for the
    burn (and ``ab_test_id`` when the render belongs to an A/B test),
    so ``sync_ab_results_from_analytics`` can pick it up once real
    Analytics exist. The Post is a draft — rendering never publishes.
    With no ``page_id`` the render stays a local artefact exactly as
    before and no Post is created. ``ab_test_id`` without ``page_id``,
    an unknown page, or an unknown test raises ValueError BEFORE any
    rendering starts. When stamped, the rendered file is first
    ingested into durable media storage and ``video_path`` /
    ``media_url`` carry the ``/media-files/...`` path (never the
    ephemeral absolute disk path); unstamped, ``video_path`` is the
    local artefact path and ``media_url`` is None. The stamped fields
    (``post_id`` / ``template_key`` / ``ab_test_id``) ride alongside. ``db`` is an optional session to create
    the Post in (the manual route passes its own); otherwise a fresh
    session is opened for the stamp only.

    P5 (``render_style="ai"``) — automated AI-video generation via a hosted
    provider (``backend/video_pipeline/ai_video.py``, fal.ai Wan 2.5
    first, now engine-agnostic via the provider registry — see
    ``docs/VIDEO-ENGINES.md``): the template's prompt_block is composed
    into the generation prompt (same composition as the prompt pack,
    truncated to the 1500-char cap with the beat text always kept), the
    script is split into ~5 s beats, one clip is generated per beat
    (clip 1 text-to-video, later clips image-to-video from the previous
    clip's last frame), the clips are concatenated, the Kokoro narration
    is mixed in, and the template's captions are burned on top.
    Differences from the local paths, by design: (a) the provider is
    constructed up front from the registry — a missing key raises
    AIProviderNotConfiguredError BEFORE the LLM/TTS work, so a no-key
    request fails in milliseconds with the exact setup step; (b) the
    judge gate BLOCKS a paid generation — a failing script raises
    before any provider call is made (the classic path only reports
    ``publishable``; the moneyprinter path has its own §6.5 gate).
    The result carries ``provider`` (the engine name, e.g. ``"fal"``),
    ``clip_count``,
    ``estimated_cost_usd`` (the engine's published per-second rates — an
    estimate only; fal bills the key owner's account) and the per-clip
    records.
    A generation never publishes: with ``page_id`` the video is stamped
    onto a draft Post, exactly like the local paths.
    """
    topic = (prompt or "").strip() or (source_text or "").strip()[:300]
    if not topic:
        raise RuntimeError("AI video needs a prompt/topic or a link summary to work from.")
    # P4: resolve the video template BEFORE the (expensive) render.
    # The choice is explicit — a missing/empty video_template raises
    # ValueError (no silent default). The template owns the caption
    # template and the render style from here on. An unknown key
    # raises ValueError here (HTTP 400 at the route).
    from backend.video_pipeline.video_templates import resolve_video_template

    video_tpl = resolve_video_template(video_template)
    # P4 proposal 4: captions_mode defaults to the template's pipeline
    # mode. None means "not passed" — the template owns the default
    # (a template may set "none" for a wordless variant). An explicit
    # value wins. The manual route now also defaults to None, so Studio
    # API calls get the template default too.
    if captions_mode is None:
        captions_mode = video_tpl.pipeline.captions_mode
    # P5, now engine-agnostic (proposal 1): an explicit render_style="ai"
    # is the user's request for hosted AI video — it wins over the
    # template's local render style. The provider comes from the
    # registry (``get_provider``): an explicit provider object wins,
    # then ``provider_name``, then the ``AI_VIDEO_PROVIDER`` setting
    # (default "fal"). It is constructed NOW, before the LLM/TTS work:
    # a missing key (or an unknown engine name) raises in milliseconds
    # with the exact setup step, and no paid call can happen without a key.
    ai_requested = render_style == "ai"
    ai_provider = None
    if ai_requested:
        if provider is not None:
            ai_provider = provider
        else:
            from backend.video_pipeline.ai_video import get_provider

            ai_provider = get_provider(provider_name)
    # The template owns the look — except an explicitly passed
    # template_key, which still wins for the caption/stamp (P3 callers
    # pass one). A missing template_key (None) means "no choice", so
    # the template's pipeline caption applies. (Proposal 2 follow-up:
    # the old default "hormozi_classic" was a sentinel with this same
    # meaning; None says it plainly, so no default anywhere still
    # resolves to the classic template.)
    if template_key is None:
        template_key = video_tpl.pipeline.caption_template
    # Caption style editor (user, 2026-11-30): the influencer's override
    # for this template (or its "default" entry) wins over the template's
    # own caption look; None = the AI/template default, whole. Resolved
    # once here and threaded into all three render branches.
    from backend.captions.style_override import (
        override_for_template,
        resolve_caption_styles,
    )

    caption_override = override_for_template(
        resolve_caption_styles(getattr(agent, "caption_styles", None) or {}),
        video_tpl.key,
    )
    if not ai_requested:
        render_style = video_tpl.pipeline.render_style
    # P3 fix (a): validate the Post target BEFORE the (expensive) render.
    target_page_id = None
    if page_id is not None or ab_test_id is not None:
        session, owns_session = _video_post_session(db)
        try:
            target_page_id = _resolve_video_post_target(
                db=session, agent=agent, page_id=page_id, ab_test_id=ab_test_id,
            )
        finally:
            if owns_session:
                session.close()
    # 1. Script (LLM key required — engine fails loudly without one).
    # P4: the template's prompt block is composed into the system prompt
    # via ContentRequest.video_template — the generation path actually
    # loads it; it is not a comment.
    engine = ContentGenerationEngine()
    req = ContentRequest(
        agent_id=agent.id,
        platform="facebook",
        content_type="reel_script",
        spec=ViralPostSpec(topic=topic),
        max_chars=600,
        video_template=video_tpl.key,
    )
    res = engine.generate(agent=agent, req=req)
    out = dict(res.output or {})
    hook = str(out.get("hook") or "").strip()
    beats = [str(b).strip() for b in (out.get("beats") or []) if str(b).strip()]
    cta = str(out.get("call_to_action") or "").strip()
    caption = str(out.get("caption") or "").strip()
    script_lines = [hook, *beats, cta]
    narration = " ".join(line for line in script_lines if line)
    if not narration:
        raise RuntimeError("The script came back empty — no video was generated.")

    job_id = uuid.uuid4().hex[:12]
    out_dir = Path(settings.media_local_dir) / "video_generate" / job_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # 2. Voice (Kokoro -> free edge-tts chain; no provider = clear error).
    audio_path = _kokoro_speak(narration, out_dir / "narration.wav")
    duration = probe_duration(audio_path)

    # 3. Edit: base video + script beats burned in as captions, one cue per beat.
    cues = [line for line in script_lines if line]
    segments = _segments_for_cues(cues, duration)
    transcript = Transcript(language="en", duration=duration, segments=segments, text=narration)
    # Judge the script with the same deterministic judge as the orchestrator.
    # No word timings exist here, so the payoff check is skipped.
    # Wave 6: caption cues as the burn will draw them (grouped lines
    # over the per-beat segments + template colours) run the judge's
    # readability check; burn_in itself hard-fails only egregious cues.
    caption_cues = None
    caption_fg, caption_bg = "#FFFFFF", "#000000"
    if captions_mode != "none":
        from backend.captions.burn import (
            _transcript_words, caption_cues_for_words)
        _tpl = CaptionStyle(
            template_key=template_key,
            caption_override=caption_override).resolve_template()
        caption_cues = caption_cues_for_words(
            _transcript_words(transcript), _tpl)
        caption_fg = _tpl.primary
        caption_bg = _tpl.box_colour if _tpl.boxed else _tpl.outline
    from backend.content_engine.language import resolve_expected_language

    _page = None
    if target_page_id:
        try:
            _session, _owns = _video_post_session(db)
            try:
                _page = _session.get(Page, int(target_page_id))
                if _page is not None:
                    _session.expunge(_page)
            finally:
                if _owns:
                    _session.close()
        except Exception:
            _page = None
    judge = score_draft(
        narration,
        guardrails=dict(agent.guardrails or {}),
        language=resolve_expected_language(None, agent, _page),
        topic=topic,
        transcript=transcript,
        captions_mode=captions_mode,
        caption_cues=caption_cues,
        caption_fg=caption_fg,
        caption_bg=caption_bg,
    )
    if render_style == "ai":
        return _generate_ai_provider_video(
            agent=agent, narration=narration, audio_path=audio_path,
            duration=duration, cues=cues, segments=segments,
            transcript=transcript, topic=topic, template_key=template_key,
            captions_mode=captions_mode, out_dir=out_dir, job_id=job_id,
            judge=judge,
            script={"hook": hook, "beats": beats, "call_to_action": cta,
                    "caption": caption},
            page_id=target_page_id, ab_test_id=ab_test_id, db=db,
            video_tpl=video_tpl, provider=ai_provider,
            caption_override=caption_override,
        )
    if render_style == "moneyprinter":
        return _generate_moneyprinter_video(
            agent=agent, narration=narration, audio_path=audio_path,
            duration=duration, topic=topic, template_key=template_key,
            secondary_template_key=video_tpl.pipeline.secondary_caption_template,
            captions_mode=captions_mode,
            out_dir=out_dir, job_id=job_id, judge=judge,
            script={"hook": hook, "beats": beats, "call_to_action": cta,
                    "caption": caption},
            page_id=target_page_id, ab_test_id=ab_test_id, db=db,
            video_template=video_tpl.key,
            caption_override=caption_override,
        )
    base_path, media_clips = _visual_base_video(
        narration=narration, topic=topic, video_template=video_tpl.key,
        db=db, user_id=getattr(agent, "user_id", None),
        audio_path=audio_path, duration=duration, out_dir=out_dir,
    )
    final_path = burn_in(
        base_path, transcript, out_dir / "video.mp4",
        style=CaptionStyle(
            template_key=template_key, captions_mode=captions_mode,
            secondary_template_key=video_tpl.pipeline.secondary_caption_template,
            caption_override=caption_override,
            watermark_text=_watermark_text(agent, db, target_page_id),
        ),
    )
    # QA gate BEFORE stamping, identical to the moneyprinter branch.
    from backend.video_pipeline.visuals import (
        assert_visual_layer,
        visual_source_summary,
    )

    visual_qa = assert_visual_layer(final_path)
    post = None
    if target_page_id is not None:
        session, owns_session = _video_post_session(db)
        try:
            post = _stamp_video_post(
                db=session, agent=agent, page_id=target_page_id,
                video_path=str(final_path),
                content=caption or narration,
                template_key=template_key, ab_test_id=ab_test_id,
            )
        finally:
            if owns_session:
                session.close()
    return {
        "ok": True,
        "job_id": job_id,
        "provider": res.provider,
        "script": {"hook": hook, "beats": beats, "call_to_action": cta, "caption": caption},
        "narration": narration,
        "duration_seconds": round(duration, 2),
        "audio_path": str(audio_path),
        "video_path": post.media_url if post else str(final_path),
        "media_url": post.media_url if post else None,
        "judge": judge,
        "visual_qa": visual_qa,
        **visual_source_summary(media_clips),
        "publishable": bool(judge["passed"]) and bool(visual_qa.get("passed")),
        "post_id": post.id if post else None,
        "template_key": template_key,
        "video_template": video_tpl.key,
        "ab_test_id": post.ab_test_id if post else None,
    }
