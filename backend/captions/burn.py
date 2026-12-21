"""Burn captions into video with FFmpeg directly (no MoviePy).

P0: the burn-in path is now ASS (``ffmpeg -vf ass=...``) instead of SRT
with ``force_style`` — SRT cannot express per-word colour/scale/karaoke,
which is the whole point of the 8 caption templates in
``backend/captions/ass_templates.py``. SRT is still written as a sidecar
for platforms that accept subtitle uploads; it is never the burn-in path.

Modes (``CaptionStyle.captions_mode``):
- ``"captions"`` (default): word-timed ASS burn-in with the selected
  template, at 55–70% height by default, never the bottom.
- ``"none"``: visual-first clips get NO captions at all — an explicit
  mode, not an error. The output is the (optionally trimmed) source,
  plus the watermark if one is set.

The optional EDL edit pass (``trim_silence`` / ``remove_fillers``) runs
BEFORE the burn: silence/filler cuts are applied to the media, the
transcript is re-timed onto the post-cut timeline, and the edit report is
written next to the output as ``<output>.edit_report.json``.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from backend.captions.ass_templates import (
    FONTS_DIR,
    group_words,
    pick_keyword,
    write_ass,
)
from backend.captions.edit import apply_cuts, apply_edl_to_transcript, compute_edl
from backend.captions.gradient import render_caption_block
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.srt import to_srt


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _is_production() -> bool:
    from config.settings import settings

    return settings.environment.lower() not in {"local", "development", "test"}


def allowed_roots(
    user_id: int | None = None, agent_ids: tuple[int, ...] | list[int] = ()
) -> list[Path]:
    """Media roots a path may live under.

    Caller-scoped (``user_id`` given — every user-supplied ``source_path``):
    only that user's own dirs and their agents' dirs. Shared flat dirs
    (``captions/``, ``video_pipeline/``), other tenants' dirs, the repo
    and /tmp are all rejected, in every environment.

    Unscoped (internal pipeline files whose ownership was already checked
    at job creation): the media dir, plus repo + /tmp outside production
    for local fixtures. Production drops repo/tmp.
    """
    from config.settings import settings

    media = Path(settings.media_local_dir).resolve()
    if user_id is not None:
        uid = int(user_id)
        roots = [
            media / "manual_uploads" / f"user_{uid}",
            media / "screenshots" / f"user_{uid}",
            media / f"user_{uid}",
            media / "captions" / f"user_{uid}",
            media / "video_pipeline" / f"user_{uid}",
        ]
        for agent_id in agent_ids or ():
            roots.append(media / f"agent_{int(agent_id)}")
            roots.append(media / "screenshots" / f"agent_{int(agent_id)}")
        return roots
    roots = [media]
    if not _is_production():
        roots += [repo_root(), Path(tempfile.gettempdir()).resolve()]
    return roots


def validate_media_path(
    path: str | Path,
    *,
    user_id: int | None = None,
    agent_ids: tuple[int, ...] | list[int] = (),
) -> Path:
    """Resolve a path and reject anything outside the allowed roots (no traversal).

    Pass ``user_id`` (and the caller's owned ``agent_ids``) for any
    user-supplied path; see :func:`allowed_roots`.
    """
    resolved = Path(path).expanduser().resolve()
    roots = allowed_roots(user_id=user_id, agent_ids=agent_ids)
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise ValueError(f"Path is outside the allowed media roots: {path}")
    return resolved


def _ass_color(hex_color: str) -> str:
    """RRGGBB -> ASS PrimaryColour &HBBGGRR& (ASS stores blue first)."""
    h = (hex_color or "FFFFFF").lstrip("#").upper()
    if len(h) != 6 or any(c not in "0123456789ABCDEF" for c in h):
        raise ValueError(f"Invalid caption color (expected RRGGBB hex): {hex_color!r}")
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&"


def _escape_filter_path(path: Path) -> str:
    # libavfilter option escaping: backslash, colon and single quote.
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _has_audio(path: Path) -> bool:
    """True when the file has an audio stream (for -map 0:a in filter_complex)."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return bool(result.stdout.strip())


def _style_sidecar(style: "CaptionStyle", template) -> dict:
    """Reviewable record of the style actually burned (template + override)."""
    override = style.caption_override
    return {
        "template": template.key,
        "font": template.font_name,
        "font_file": template.font_file,
        "size_ratio": template.size_ratio,
        "primary": template.primary,
        "accent": template.accent,
        "outline": template.outline,
        "outline_width": template.outline_width,
        "all_caps": template.all_caps,
        "position": template.position,
        "gradient": bool(override and override.has_gradient),
        "override": override.model_dump(mode="json") if override and not override.is_empty() else None,
    }


def _burn_gradient(src: Path, transcript: Transcript, out: Path,
                   style: "CaptionStyle", width: int, height: int) -> Path:
    """Burn captions as Pillow PNG overlays (gradient styles only).

    libass has no gradient fill, so each caption group is rendered as a
    transparent PNG (``backend/captions/gradient.py``) and composited with
    FFmpeg ``overlay`` + ``enable='between(t,start,end)'``. Same grouping
    and keyword rules as the ASS path, so the highlight word matches.
    Static per group — no per-word pop/scale or karaoke in this mode
    (documented in docs/CAPTION-STYLES.md). No ``.ass`` sidecar is written
    in this mode; the style + highlights go to ``<output>.caption_style.json``.
    """
    from backend.captions.style_override import apply_override

    template = style.resolve_template()
    secondary = style.resolve_secondary_template()
    override = style.caption_override
    words = list(transcript.words)
    if not words:
        for seg in transcript.segments:
            words.extend(seg.words)
    if not words:
        words = _words_from_segments(transcript.segments)
    groups = group_words(
        words,
        max_words=template.max_words,
        max_gap_s=template.max_gap_s,
        max_chars=template.max_chars,
        balanced=template.balanced_groups,
    )
    if not groups:
        raise ValueError(
            "Cannot burn captions: transcript has no caption cues "
            "(no speech detected in the media)"
        )
    # Wave 6 readability gate (egregious = refuse before the encode;
    # warn = recorded in the sidecar below, never silently ignored).
    readability_gate = caption_readability_for_burn(
        words, style, template, secondary)
    tmp = Path(tempfile.mkdtemp(prefix="grad-captions-"))
    try:
        inputs: list[str] = [str(src)]
        filters: list[str] = []
        highlights: list[dict] = []
        previous_keyword: str | None = None
        prev_label = "0:v"
        for i, group in enumerate(groups):
            group_text = " ".join((w.text or "") for w in group.words)
            group_tpl = template
            if secondary is not None and any(ch.isdigit() for ch in group_text):
                group_tpl = secondary
            effective = (
                apply_override(group_tpl, override)
                if override is not None and not override.is_empty()
                else group_tpl
            )
            keyword_index, rule = (None, None)
            if effective.accent_mode == "keyword":
                keyword_index, rule = pick_keyword(
                    group.words, previous_keyword=previous_keyword
                )
                if keyword_index is not None:
                    previous_keyword = group.words[keyword_index].text.strip()
                    highlights.append({
                        "word": group.words[keyword_index].text.strip(),
                        "start_s": round(group.words[keyword_index].start, 3),
                        "rule": rule,
                        "template": effective.key,
                    })
            display = [
                (w.text or "").strip().upper()
                if effective.all_caps else (w.text or "").strip()
                for w in group.words
            ]
            block = render_caption_block(
                display, effective, override,
                keyword_index=keyword_index, width=width, height=height,
            )
            png_path = tmp / f"group-{i}.png"
            png_path.write_bytes(block.png_bytes)
            inputs.append(str(png_path))
            label = f"v{i + 1}"
            filters.append(
                f"[{prev_label}][{i + 1}:v]overlay=x={block.x}:y={block.y}:"
                f"enable='between(t,{group.start:.3f},{group.end:.3f})'[{label}]"
            )
            prev_label = label
        wm = watermark_filter(style, width)
        if wm:
            filters.append(f"[{prev_label}]{wm}[vout]")
            out_label = "vout"
        else:
            out_label = prev_label
        cmd = ["ffmpeg", "-y"]
        for inp in inputs:
            cmd += ["-i", inp]
        cmd += [
            "-filter_complex", ";".join(filters),
            "-map", f"[{out_label}]",
        ]
        if _has_audio(src):
            cmd += ["-map", "0:a", "-c:a", "copy"]
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23",
            "-movflags", "+faststart", str(out)]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"ffmpeg timed out burning gradient captions into {src}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed burning gradient captions into {src} "
                f"(exit {result.returncode}): {result.stderr.strip()[-2000:]}"
            )
        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"ffmpeg produced no output for {src}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sidecar = _style_sidecar(style, template)
    sidecar["highlights"] = highlights
    sidecar["groups"] = len(groups)
    sidecar["caption_readability"] = readability_gate
    sidecar["render_path"] = "gradient_png_overlay"
    out.with_suffix(".caption_style.json").write_text(
        json.dumps(sidecar, indent=2), encoding="utf-8"
    )
    return out


def probe_duration(path: Path) -> float:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe is not installed (part of FFmpeg).")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr.strip()[-500:]}")
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"ffprobe returned no duration for {path}") from exc


def probe_dimensions(path: Path) -> tuple[int, int]:
    """Video (width, height) in px; raises if the file has no video stream."""
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe is not installed (part of FFmpeg).")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr.strip()[-500:]}")
    try:
        width_s, height_s = result.stdout.strip().split(",")
        return int(width_s), int(height_s)
    except ValueError as exc:
        raise RuntimeError(f"ffprobe returned no dimensions for {path}") from exc


def probe_width(path: Path) -> int | None:
    """Video width in px (for watermark sizing), or None if unknowable."""
    try:
        return probe_dimensions(path)[0]
    except Exception:
        return None


_WATERMARK_XY = {
    "bottom-right": "x=w-tw-24:y=h-th-24",
    "bottom-center": "x=(w-tw)/2:y=h-th-24",
    "bottom-left": "x=24:y=h-th-24",
    "top-right": "x=w-tw-24:y=24",
    "top-left": "x=24:y=24",
}


def _escape_drawtext(text: str) -> str:
    # drawtext option escaping: backslash, colon, single quote, percent.
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def watermark_filter(style: "CaptionStyle", video_width: int | None) -> str | None:
    """FFmpeg drawtext filter for the per-influencer watermark, or None.

    Default ON (style.watermark_enabled) but only when a watermark text is
    set — an empty text means no watermark. Size is 3–5% of the video
    width (DESIGN-SPECS §6b), opacity 50%.
    """
    # drawtext uses Montserrat directly (no fallback): strip
    # emoji/RTL/unsupported glyphs instead of burning tofu.
    # keep_rtl=False: Wave 11 RTL drawing is Pillow-card only.
    from backend.media_engine.providers.render_common import (
        _bundled_font, strip_unsupported_glyphs)

    text = strip_unsupported_glyphs(
        style.watermark_text or "", _bundled_font("sans", 32),
        keep_rtl=False)
    if not style.watermark_enabled or not text:
        return None
    fontfile = Path(__file__).resolve().parents[1] / "media_engine" / "providers" / "fonts" / "Montserrat.ttf"
    if not fontfile.exists():
        return None
    fontsize = max(24, int((video_width or 640) * 0.037))
    xy = _WATERMARK_XY.get(style.watermark_position or "bottom-right",
                           _WATERMARK_XY["bottom-right"])
    return (
        f"drawtext=fontfile='{fontfile}':text='{_escape_drawtext(text)}':"
        f"fontsize={fontsize}:fontcolor=white@0.5:{xy}"
    )


def _words_from_segments(segments) -> list:
    """Synthesise word timings for segment-only transcripts.

    Used when a transcript has cues but no word-level timings (e.g. the
    manual AI-video path, where each beat is one segment). Words are split
    evenly across the segment — the same approximation the old SRT path
    used per beat, just word-level so the ASS renderer has real events.
    These timings are NOT real speech timings: callers must not feed them
    to the judge's payoff check (the judge gets the original transcript).
    """
    from backend.captions.models import Word

    words: list[Word] = []
    for seg in segments:
        tokens = [t for t in (seg.text or "").split() if t]
        if not tokens:
            continue
        span = max(0.01, seg.end - seg.start)
        step = span / len(tokens)
        for i, tok in enumerate(tokens):
            words.append(Word(text=tok, start=round(seg.start + i * step, 3),
                              end=round(seg.start + (i + 1) * step, 3), probability=1.0))
    return words



def _transcript_words(transcript: Transcript) -> list:
    """Words the burn will actually draw (segment words, else
    synthesised evenly-spaced timings for segment-only transcripts)."""
    words = list(transcript.words)
    if not words:
        for seg in transcript.segments:
            words.extend(seg.words)
    if not words:
        words = _words_from_segments(transcript.segments)
    return words


def caption_cues_for_words(words, template) -> list[dict]:
    """The cues as drawn: one per caption group (the template's own
    grouping), text = the on-screen line, timing = group span."""
    groups = group_words(
        words, max_words=template.max_words,
        max_gap_s=template.max_gap_s, max_chars=template.max_chars,
        balanced=template.balanced_groups)
    return [{"text": g.text, "start": g.start, "end": g.end}
            for g in groups if g.text.strip()]


def caption_readability_for_burn(words, style: "CaptionStyle",
                                 template, secondary=None) -> dict:
    """Wave 6 gate for a burn: cues from the actual grouping, colours
    from the resolved template (primary vs outline, or vs the box on
    boxed templates; gradient endpoints checked individually, worst
    verdict wins; the secondary/finance track checked on its own
    colours). Raises CaptionReadabilityError only when egregious;
    warnings are returned for the sidecar, never dropped."""
    from backend.content_qa import enforce_caption_readability

    def _bg(tpl):
        return tpl.box_colour if tpl.boxed else tpl.outline

    cues = caption_cues_for_words(words, template)
    gates = [enforce_caption_readability(
        cues, fg=template.primary, bg=_bg(template),
        outline=template.outline_width > 0, source="caption burn-in")]
    override = style.caption_override
    if override is not None and override.has_gradient:
        # Fill-gradient endpoints sit on the outline; stroke-gradient
        # endpoints sit behind the fill — check each pair as drawn.
        pairs = []
        if override.fill_gradient.enabled:
            pairs += [(c, _bg(template)) for c in (
                override.fill_gradient.color1,
                override.fill_gradient.color2)]
        if override.stroke_gradient.enabled:
            pairs += [(template.primary, c) for c in (
                override.stroke_gradient.color1,
                override.stroke_gradient.color2)]
        for fg, bg in pairs:
            if fg and bg:
                gates.append(enforce_caption_readability(
                    cues, fg=fg, bg=bg,
                    outline=template.outline_width > 0,
                    source="caption burn-in (gradient)"))
    if secondary is not None:
        digit_cues = [c for c in cues
                      if any(ch.isdigit() for ch in c["text"])]
        if digit_cues:
            gates.append(enforce_caption_readability(
                digit_cues, fg=secondary.primary, bg=_bg(secondary),
                outline=secondary.outline_width > 0,
                source="caption burn-in (secondary track)"))
    worst = max(gates, key=lambda g: (
        {"pass": 0, "warn": 1, "hard_fail": 2}[g["verdict"]],
        len(g["warnings"])))
    if len(gates) > 1:
        worst = {**worst, "tracks_checked": len(gates),
                 "warnings": sorted({w for g in gates
                                     for w in g["warnings"]})}
    return worst


def burn_in(
    input_path: str | Path,
    transcript: Transcript,
    output_path: str | Path,
    *,
    style: CaptionStyle | None = None,
) -> Path:
    """Burn `transcript` into `input_path`, writing a captioned copy to `output_path`.

    Sidecars written next to the output: ``<output>.ass`` (the ASS actually
    burned, or absent in ``none`` mode), ``<output>.srt`` (sidecar export),
    ``<output>.edit_report.json`` (only when the EDL pass ran).
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed.")
    style = style or CaptionStyle()
    src = validate_media_path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    probe_duration(src)  # fail fast on corrupt / non-media input

    # --- EDL edit pass (silence trim + filler removal), before the burn ---
    edl_report: dict | None = None
    if style.trim_silence or style.remove_fillers:
        edl = compute_edl(
            transcript.words,
            silence_threshold_s=style.silence_threshold_s,
            remove_fillers=style.remove_fillers,
            trim_silence=style.trim_silence,
        )
        if edl["cuts"]:
            trimmed = out.with_suffix(".trimmed.mp4")
            apply_cuts(src, edl["cuts"], trimmed)
            src = trimmed
        transcript = apply_edl_to_transcript(transcript, edl)
        edl_report = {
            "cuts": edl["cuts"],
            "removed_fillers": edl["removed_fillers"],
            "retakes": edl["retakes"],
            "protected_pauses": edl["protected_pauses"],
        }
        out.with_suffix(".edit_report.json").write_text(
            json.dumps(edl_report, indent=2), encoding="utf-8"
        )

    if style.captions_mode == "none":
        # Visual-first clip: no captions at all. Watermark still applies.
        # Record the skipped readability check explicitly (wave 6).
        out.with_suffix(".caption_style.json").write_text(
            json.dumps({
                "captions_mode": "none",
                "caption_readability": {
                    "verdict": "skipped",
                    "passed": True,
                    "hard_fail": False,
                    "warnings": [],
                    "egregious_reasons": [],
                    "source": "caption burn-in",
                    "contrast_note": "captions_mode=none — no captions "
                                     "by design, nothing to read",
                },
                "render_path": "none",
            }, indent=2), encoding="utf-8")
        wm = watermark_filter(style, probe_width(src))
        if wm:
            cmd = [
                "ffmpeg", "-y", "-i", str(src),
                "-vf", wm,
                "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23",
                "-movflags", "+faststart", "-c:a", "copy", str(out),
            ]
        else:
            shutil.copyfile(src, out)
            return out
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"ffmpeg timed out burning watermark into {src}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed burning watermark into {src} "
                f"(exit {result.returncode}): {result.stderr.strip()[-2000:]}"
            )
        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"ffmpeg produced no output for {src}")
        return out

    # --- Captions mode: ASS burn-in (solid styles) or PNG overlays (gradients) ---
    if not transcript.words and not transcript.segments:
        raise ValueError(
            "Cannot burn captions: transcript has no caption cues "
            "(no speech detected in the media)"
        )
    width, height = probe_dimensions(src)
    if style.caption_override is not None and style.caption_override.has_gradient:
        # Gradient styles: libass has no gradient fill — Pillow PNG overlays.
        srt_path = out.with_suffix(".srt")
        srt_path.write_text(to_srt(transcript, max_chars=style.max_chars_per_line), encoding="utf-8")
        return _burn_gradient(src, transcript, out, style, width, height)
    template = style.resolve_template()
    speaker_mode = any(getattr(w, "speaker", None) for w in transcript.words)
    # Segment-only transcript (manual AI-video beats): synthesise
    # evenly-spaced word timings so the ASS has real events.
    words = _transcript_words(transcript)
    # P5: two-system burn (finance) — groups that carry a number get the
    # secondary template (headline card), the rest stay on the base
    # caption track. No secondary configured -> single-track, unchanged.
    secondary = style.resolve_secondary_template()
    group_template = None
    if secondary is not None:
        def group_template(group_index, group, _secondary=secondary):
            text = " ".join((w.text or "") for w in group.words)
            return _secondary if any(ch.isdigit() for ch in text) else None
    # Wave 6 readability gate on the cues as drawn (grouped lines +
    # template colours): egregious refuses before the encode, warn is
    # recorded in the style sidecar — never silently ignored.
    readability_gate = caption_readability_for_burn(
        words, style, template, secondary)
    ass_path = out.with_suffix(".ass")
    _, ass_report = write_ass(
        ass_path, words, template,
        width=width, height=height, speaker_mode=speaker_mode,
        group_template=group_template,
    )
    # Reviewable style record (template + override + highlights).
    sidecar = _style_sidecar(style, template)
    sidecar["highlights"] = ass_report.get("highlights", [])
    sidecar["groups"] = ass_report.get("groups")
    sidecar["caption_readability"] = readability_gate
    sidecar["render_path"] = "ass"
    out.with_suffix(".caption_style.json").write_text(
        json.dumps(sidecar, indent=2), encoding="utf-8"
    )
    # SRT sidecar export (platforms that accept subtitle uploads).
    srt_path = out.with_suffix(".srt")
    srt_path.write_text(to_srt(transcript, max_chars=style.max_chars_per_line), encoding="utf-8")

    vf = f"ass={_escape_filter_path(ass_path)}:fontsdir={_escape_filter_path(FONTS_DIR)}"
    wm = watermark_filter(style, width)
    if wm:
        vf = f"{vf},{wm}"
    # Explicit ultrafast/1-thread: without these libx264 defaults to
    # preset=medium + auto threads, peaking ~330MB at 720x1280 and
    # OOM-killing the 512MB free-tier web process mid-render.
    cmd = [
        "ffmpeg", "-y", "-filter_threads", "1", "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-crf", "23", "-movflags", "+faststart",
        "-c:a", "copy", str(out),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffmpeg timed out burning captions into {src}") from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed burning captions into {src} "
            f"(exit {result.returncode}): {result.stderr.strip()[-2000:]}"
        )
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg produced no output for {src}")
    return out
