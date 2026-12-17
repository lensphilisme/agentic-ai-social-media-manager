"""Long video -> captioned shorts: orchestration (no publishing).

Steps: ingest -> transcribe (Phase 1 faster-whisper) -> score moments
(LLM if a key exists, heuristic otherwise) -> cut + reframe + burn captions.
Returns the clip paths plus the scoring method, so the caller (and the
judge) can see how each moment was chosen. Clips are stored under
<media_local_dir>/video_pipeline/<job-id>/ for review.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from backend.captions.models import CaptionStyle
from backend.captions.transcribe import transcribe_file
from backend.video_pipeline import ingest as ingest_mod
from backend.video_pipeline.clip import clip_with_captions
from backend.video_pipeline.moments import score_moments
from config.settings import settings


def _out_dir(job_id: str, user_id: int | None = None) -> Path:
    # Owner-namespaced so /media-files previews can prove ownership from
    # the path (check_media_owner); legacy un-namespaced dirs stay denied.
    base = Path(settings.media_local_dir) / "video_pipeline"
    out = base / f"user_{user_id}" / job_id if user_id else base / job_id
    out.mkdir(parents=True, exist_ok=True)
    return out


def long_to_shorts(
    *,
    source_url: str | None = None,
    source_path: str | None = None,
    own_or_licensed: bool = False,
    topic: str | None = None,
    top_n: int = 3,
    job_id: str | None = None,
    template_key: str = "hormozi_observed",
    captions_mode: str = "captions",
    trim_silence: bool = True,
    remove_fillers: bool = True,
    user_id: int | None = None,
    agent_id: int | None = None,
) -> dict:
    """Run the full pipeline. Exactly one of source_url / source_path is required.

    P0 defaults: clips are burned with the Hormozi-observed ASS template and
    the EDL edit pass (silence trim + filler removal) ON — the cheapest big
    win for shorts. ``captions_mode="none"`` produces visual-first clips
    with no captions at all.
    """
    if bool(source_url) == bool(source_path):
        raise RuntimeError("Provide exactly one of source_url or source_path")
    if source_url and not own_or_licensed:
        raise RuntimeError(
            "Refusing to ingest a URL without own_or_licensed=True — only the "
            "influencer's own uploads, licensed, or public-domain material."
        )
    agent_ids: list[int] = []
    if agent_id is not None and user_id is not None:
        from backend.db.session import SessionLocal
        from backend.models.agent import Agent

        with SessionLocal() as db:
            agent = db.get(Agent, agent_id)
            if not agent or agent.user_id != user_id:
                raise RuntimeError("Agent not found")
        agent_ids = [agent_id]
    job_id = job_id or uuid.uuid4().hex[:12]
    out_dir = _out_dir(job_id, user_id)
    if source_url:
        src = ingest_mod.download(source_url, own_or_licensed=True,
                                  user_id=user_id)
    else:
        # Caller-scoped: source_path must live in the user's own dirs.
        src = ingest_mod.ingest_local(  # type: ignore[arg-type]
            source_path, user_id=user_id, agent_ids=agent_ids)
    transcript = transcribe_file(src)
    if not transcript.segments:
        return {
            "ok": True,
            "job_id": job_id,
            "source": str(src),
            "clips": [],
            "method": "none",
            "note": "No speech detected in the video — nothing to clip.",
        }
    scored = score_moments(transcript, topic=topic, top_n=top_n)
    style = CaptionStyle(
        template_key=template_key,
        captions_mode=captions_mode,
        trim_silence=trim_silence,
        remove_fillers=remove_fillers,
    )
    clips: list[dict] = []
    for i, moment in enumerate(scored["moments"]):
        clip_path = out_dir / f"clip-{i + 1}.mp4"
        try:
            made = clip_with_captions(
                src,
                transcript,
                clip_path,
                start=float(moment["start"]),
                end=float(moment["end"]),
                style=style,
            )
        except Exception as exc:
            clips.append(
                {
                    "index": i + 1,
                    "start": moment["start"],
                    "end": moment["end"],
                    "score": moment["score"],
                    "method": moment["method"],
                    "error": str(exc),
                }
            )
            continue
        clips.append(
            {
                "index": i + 1,
                "start": moment["start"],
                "end": moment["end"],
                "score": moment["score"],
                "method": moment["method"],
                "reason": moment.get("reason", ""),
                "template": template_key,
                "captions_mode": captions_mode,
                "path": str(made),
            }
        )
    return {
        "ok": True,
        "job_id": job_id,
        "source": str(src),
        "method": scored["method"],
        "note": scored.get("note"),
        "clips": clips,
    }
