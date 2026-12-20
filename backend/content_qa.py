"""Central content-quality QA gates (shared by every content path).

One place for the deterministic "is this actually content?" checks that
carousel, video and motion-template paths all need, so a title-only
slide, a blank frame or a caption-only video fails the same way
everywhere instead of each path inventing its own gate (or none).

API (all pure; image inputs may be a path, ``bytes`` or a PIL Image;
every check returns a plain dict so callers can store/serialise it):

- ``check_slide_bodies(slides)`` — structured slides (dicts or objects
  with ``role``/``heading``/``body``): title-only, empty, body==heading
  and stub-body slides fail. Cover/end/cta roles are exempt from the
  body requirement (a cover is a hook, an end slide is one ask) but an
  entirely empty slide always fails.
- ``frame_stats(image)`` / ``is_blank_frame(image)`` /
  ``check_frames(frames)`` — PIL pixel stats: luminance mean/stdev,
  non-background fraction (pixels far from the dominant background
  colour), and a blank/near-blank verdict.
- ``frame_diff(a, b)`` — mean absolute difference + changed-pixel
  fraction between two frames (did the animation actually move?).
- ``check_caption_only_video(frames, has_visual_track=None)`` — fails
  when the only non-background content lives in the caption band, or
  when the caller states there is no visual track at all. A video that
  is captions on a blank field is not a video.
- ``estimate_text_overflow(text, box_width_px=..., font_size_px=...,
  max_lines=...)`` — greedy word-wrap width estimate for a text box;
  reports wrapped lines and whether they overflow the box.
- ``run_content_qa(slides=None, frames=None, has_visual_track=None,
  texts=None)`` — aggregator: ``{passed, hard_fails, checks}``.

The self-judge (``backend.orchestrator.judge.score_carousel``) wires
``check_slide_bodies`` in as a hard fail. Other paths should call the
frame/text checks on their rendered output before publishing and treat
``passed == False`` as a hard fail, never a warning to publish through.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

# A body shorter than this is a stub, not content ("Save this." is an
# end-slide ask, not a body). Both bounds must pass: chars AND words.
MIN_BODY_CHARS = 12
MIN_BODY_WORDS = 3
# Roles that legitimately carry no body: cover = hook only, end/cta =
# one ask. Every other role must carry a real body.
BODY_EXEMPT_ROLES = frozenset({"cover", "end", "cta"})

# Blank-frame thresholds, on a downscaled copy. A frame is blank when
# almost nothing differs from the background AND luminance barely
# varies. Calibrated so a title card (small text on a field, ~1-3%
# non-background) is NOT blank, while an empty/fade frame is.
BLANK_NONBG_MAX = 0.002        # <=0.2% of pixels off-background
BLANK_STDEV_MAX = 4.0          # luminance stdev (0-255 scale)
NEAR_BLANK_NONBG_MAX = 0.01    # <=1% off-background = near-blank
_BG_DISTANCE = 24              # per-pixel distance from bg to count
_STATS_MAX_WIDTH = 270         # downscale width for pixel stats

# Caption band: bottom fraction of a vertical frame where burned-in
# captions/subtitles live. Content ONLY inside this band = caption-only.
DEFAULT_CAPTION_BAND = (0.62, 1.0)
# Non-background fraction outside the caption band below this counts as
# "no visual content" (a hairline/divider can reach ~0.1%).
VISUAL_NONBG_MIN = 0.003


def _norm_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _slide_fields(slide) -> dict:
    if isinstance(slide, dict):
        heading = str(slide.get("heading") or slide.get("title") or "")
        body = str(slide.get("body") or "")
        # Some producers pack "heading\n\nbody" into one text field.
        if not body and "\n\n" in heading:
            heading, body = heading.split("\n\n", 1)
        role = str(slide.get("role") or "body")
    else:
        heading = str(getattr(slide, "heading", "") or "")
        body = str(getattr(slide, "body", "") or "")
        role = str(getattr(slide, "role", "body") or "body")
    return {"role": role.strip().lower(),
            "heading": heading.strip(), "body": body.strip()}


def check_slide_bodies(slides, *, min_body_chars: int = MIN_BODY_CHARS,
                       min_body_words: int = MIN_BODY_WORDS,
                       exempt_roles=BODY_EXEMPT_ROLES) -> dict:
    """Fail title-only / empty / stub-body slides.

    Returns ``{passed, reasons, bad_slides, slide_count}`` where
    ``bad_slides`` lists ``{index, role, heading, problem}`` per failure
    (index is 1-based, matching how a human counts slides).
    """
    norm = [_slide_fields(s) for s in (slides or [])]
    bad: list[dict] = []
    if not norm:
        return {"passed": False, "reasons": ["No slides at all."],
                "bad_slides": [], "slide_count": 0}
    for i, slide in enumerate(norm, start=1):
        heading, body, role = slide["heading"], slide["body"], slide["role"]
        problem = None
        if not heading and not body:
            problem = "empty slide (no heading, no body)"
        elif role in exempt_roles:
            problem = None  # hook / one-ask slides carry no body by design
        elif not body:
            problem = "title-only slide (heading with no body)"
        elif _norm_text(body) == _norm_text(heading):
            problem = "body repeats the heading (no added content)"
        elif len(body) < min_body_chars or len(body.split()) < min_body_words:
            problem = (f"stub body ({len(body)} chars, "
                       f"{len(body.split())} words; minimum "
                       f"{min_body_chars} chars / {min_body_words} words)")
        if problem:
            bad.append({"index": i, "role": role,
                        "heading": heading[:60], "problem": problem})
    reasons = [
        f"Slide {b['index']} ({b['role']}) {b['heading']!r}: {b['problem']}."
        for b in bad
    ]
    return {"passed": not bad, "reasons": reasons,
            "bad_slides": bad, "slide_count": len(norm)}


def _load_image(image):
    """PIL Image (RGB) from a path, bytes, or PIL Image."""
    from PIL import Image

    if isinstance(image, Image.Image):
        img = image
    elif isinstance(image, (bytes, bytearray)):
        img = Image.open(io.BytesIO(bytes(image)))
    elif isinstance(image, (str, Path)):
        img = Image.open(image)
    else:
        raise TypeError(
            f"frame must be a path, bytes or PIL Image, got {type(image)}")
    img = img.convert("RGB")
    if img.width > _STATS_MAX_WIDTH:
        img = img.resize(
            (_STATS_MAX_WIDTH,
             max(1, round(img.height * _STATS_MAX_WIDTH / img.width))))
    return img


def _background_rgb(img) -> tuple[int, int, int]:
    """Dominant colour: the most common quantised colour in the frame."""
    small = img.resize((min(64, img.width), min(64, img.height)))
    counts: dict[tuple[int, int, int], int] = {}
    for px in small.getdata():
        key = (px[0] // 16, px[1] // 16, px[2] // 16)
        counts[key] = counts.get(key, 0) + 1
    top = max(counts, key=counts.get)
    return (top[0] * 16 + 8, top[1] * 16 + 8, top[2] * 16 + 8)


def _nonbg_fraction(img, bg, y0_frac: float = 0.0,
                    y1_frac: float = 1.0) -> float:
    y0 = int(img.height * y0_frac)
    y1 = max(y0 + 1, int(img.height * y1_frac))
    region = img.crop((0, y0, img.width, y1))
    total = region.width * region.height
    if not total:
        return 0.0
    off = sum(
        1 for px in region.getdata()
        if abs(px[0] - bg[0]) + abs(px[1] - bg[1]) + abs(px[2] - bg[2])
        > _BG_DISTANCE
    )
    return off / total


def frame_stats(image) -> dict:
    """Pixel stats for one frame: luminance mean/stdev, background
    colour, non-background fraction, blank / near-blank verdicts."""
    img = _load_image(image)
    gray = list(img.convert("L").getdata())
    n = len(gray)
    mean = sum(gray) / n
    variance = sum((v - mean) ** 2 for v in gray) / n
    stdev = variance ** 0.5
    bg = _background_rgb(img)
    nonbg = _nonbg_fraction(img, bg)
    return {
        "width": img.width, "height": img.height,
        "luminance_mean": round(mean, 2),
        "luminance_stdev": round(stdev, 2),
        "background_rgb": list(bg),
        "nonbg_fraction": round(nonbg, 5),
        "blank": nonbg <= BLANK_NONBG_MAX and stdev <= BLANK_STDEV_MAX,
        "near_blank": nonbg <= NEAR_BLANK_NONBG_MAX,
    }


def is_blank_frame(image) -> dict:
    """``{blank, near_blank, stats}`` for one frame."""
    stats = frame_stats(image)
    return {"blank": stats["blank"], "near_blank": stats["near_blank"],
            "stats": stats}


def check_frames(frames, *, max_blank_fraction: float = 0.5) -> dict:
    """Blank-frame gate over sampled frames (e.g. 10/50/90% of a video).

    Fails when there are no frames, every frame is blank, or more than
    ``max_blank_fraction`` of frames are blank. A single fade-in frame
    among real frames does not fail the gate.
    """
    frames = list(frames or [])
    if not frames:
        return {"passed": False, "reasons": ["No frames to check."],
                "blank_indices": [], "frame_count": 0, "stats": []}
    stats = [frame_stats(f) for f in frames]
    blank_idx = [i for i, s in enumerate(stats) if s["blank"]]
    reasons = []
    if len(blank_idx) == len(frames):
        reasons.append("Every sampled frame is blank.")
    elif len(blank_idx) / len(frames) > max_blank_fraction:
        reasons.append(
            f"{len(blank_idx)} of {len(frames)} sampled frames are blank "
            f"(maximum fraction {max_blank_fraction}).")
    return {"passed": not reasons, "reasons": reasons,
            "blank_indices": blank_idx, "frame_count": len(frames),
            "stats": stats}


def frame_diff(a, b) -> dict:
    """Did anything move between two frames? Mean absolute per-channel
    difference (0-255) + fraction of pixels that changed visibly."""
    img_a, img_b = _load_image(a), _load_image(b)
    if img_a.size != img_b.size:
        img_b = img_b.resize(img_a.size)
    data_a, data_b = list(img_a.getdata()), list(img_b.getdata())
    total_diff = 0
    changed = 0
    for pa, pb in zip(data_a, data_b):
        d = abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) + abs(pa[2] - pb[2])
        total_diff += d
        if d > _BG_DISTANCE:
            changed += 1
    n = len(data_a)
    return {
        "mean_abs_diff": round(total_diff / (3 * n), 3) if n else 0.0,
        "changed_fraction": round(changed / n, 5) if n else 0.0,
        "moved": bool(n and changed / n > 0.001),
    }


def check_caption_only_video(frames, *, has_visual_track: bool | None = None,
                             caption_band=DEFAULT_CAPTION_BAND) -> dict:
    """Fail a video whose only content is captions on a blank field.

    Two signals, either fails: the caller states ``has_visual_track``
    is False (no visual layer was ever produced), or every sampled
    frame's non-background content sits inside the caption band with
    (almost) nothing above it. ``has_visual_track=True`` does not
    override blank frames — the pixels are the proof.
    """
    frames = list(frames or [])
    reasons: list[str] = []
    if has_visual_track is False:
        reasons.append(
            "No visual track: the video is captions/text with no "
            "visual layer.")
    per_frame = []
    for frame in frames:
        img = _load_image(frame)
        bg = _background_rgb(img)
        above = _nonbg_fraction(img, bg, 0.0, caption_band[0])
        in_band = _nonbg_fraction(img, bg, caption_band[0], caption_band[1])
        per_frame.append({"above_caption_band_nonbg": round(above, 5),
                          "caption_band_nonbg": round(in_band, 5)})
    if frames and all(
            f["above_caption_band_nonbg"] < VISUAL_NONBG_MIN
            for f in per_frame):
        if any(f["caption_band_nonbg"] >= VISUAL_NONBG_MIN
               for f in per_frame):
            reasons.append(
                "Caption-only video: all visible content is inside the "
                "caption band; nothing is drawn above it.")
        else:
            reasons.append(
                "Blank video: no visible content in any sampled frame.")
    if not frames and has_visual_track is not False:
        reasons.append("No frames supplied — cannot verify a visual track.")
    return {"passed": not reasons, "reasons": reasons,
            "frames": per_frame, "has_visual_track": has_visual_track}


def estimate_text_overflow(text: str, *, box_width_px: float,
                           font_size_px: float, max_lines: int,
                           avg_char_width_ratio: float = 0.52,
                           line_height_ratio: float = 1.25) -> dict:
    """Estimate whether ``text`` fits a box at a given font size.

    Greedy word wrap using an average glyph width of
    ``avg_char_width_ratio * font_size_px`` (0.52 suits Poppins/Inter
    regular; use ~0.58 for bold/display). This is an estimator, not a
    typesetter: it catches text that plainly cannot fit (the clipped /
    overflowing caption class of bug), it does not promise pixel truth.
    A single word wider than the box always overflows.
    """
    if box_width_px <= 0 or font_size_px <= 0 or max_lines < 1:
        raise ValueError("box_width_px, font_size_px and max_lines "
                         "must be positive")
    char_w = avg_char_width_ratio * font_size_px
    max_chars = max(1, int(box_width_px / char_w))
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    widest_word_px = 0.0
    for word in words:
        widest_word_px = max(widest_word_px, len(word) * char_w)
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    overflow = len(lines) > max_lines or widest_word_px > box_width_px
    return {
        "passed": not overflow,
        "overflow": overflow,
        "lines": lines,
        "line_count": len(lines),
        "max_lines": max_lines,
        "max_chars_per_line": max_chars,
        "estimated_height_px": round(
            len(lines) * font_size_px * line_height_ratio, 1),
        "widest_word_px": round(widest_word_px, 1),
        "box_width_px": box_width_px,
    }


def run_content_qa(*, slides=None, frames=None,
                   has_visual_track: bool | None = None,
                   texts=None, caption_cues=None, caption_fg="#FFFFFF",
                   caption_bg="#000000", hook_text=None,
                   duplicate_text=None, recent_posts=None) -> dict:
    """Aggregate gate. ``texts`` is a list of dicts accepted by
    :func:`estimate_text_overflow` (``text`` + box parameters).
    Wave 5: ``caption_cues`` runs caption readability, ``hook_text``
    records hook strength (signal only, never a hard fail here), and
    ``duplicate_text`` + ``recent_posts`` hard-fails a near-duplicate.
    Returns ``{passed, hard_fails, checks}``; any failed check is a
    hard fail with its reasons flattened into ``hard_fails``."""
    checks: dict = {}
    hard_fails: list[str] = []
    if slides is not None:
        checks["slide_bodies"] = check_slide_bodies(slides)
        hard_fails.extend(checks["slide_bodies"]["reasons"])
    if frames is not None:
        checks["frames"] = check_frames(frames)
        hard_fails.extend(checks["frames"]["reasons"])
        checks["caption_only"] = check_caption_only_video(
            frames, has_visual_track=has_visual_track)
        hard_fails.extend(checks["caption_only"]["reasons"])
    elif has_visual_track is False:
        checks["caption_only"] = check_caption_only_video(
            [], has_visual_track=False)
        hard_fails.extend(checks["caption_only"]["reasons"])
    if texts:
        checks["text_fit"] = [
            estimate_text_overflow(**t) for t in texts]
        for t, fit in zip(texts, checks["text_fit"]):
            if fit["overflow"]:
                hard_fails.append(
                    f"Text overflow: {str(t.get('text', ''))[:60]!r} "
                    f"needs {fit['line_count']} lines, box allows "
                    f"{fit['max_lines']}.")
    if caption_cues is not None:
        checks["caption_readability"] = check_caption_readability(
            caption_cues, fg=caption_fg, bg=caption_bg)
        hard_fails.extend(checks["caption_readability"]["reasons"])
    if hook_text is not None:
        checks["hook_strength"] = hook_strength(hook_text)
    if duplicate_text is not None and recent_posts is not None:
        checks["duplicate_content"] = check_duplicate_content(
            duplicate_text, recent_posts)
        if checks["duplicate_content"]["action"] == "hold":
            hard_fails.extend(checks["duplicate_content"]["reasons"])
    return {"passed": not hard_fails, "hard_fails": hard_fails,
            "checks": checks}


# ---------------------------------------------------------------------------
# Wave 5 round 4: caption readability, hook strength, duplicate detection
# ---------------------------------------------------------------------------

# Broadcast caption guidance: ~17 chars/sec comfortable, >21 unreadable
# for most viewers; <=42 chars/line (Netflix timed-text), warn >37.
CAPTION_CPS_WARN = 17.0
CAPTION_CPS_MAX = 21.0
CAPTION_LINE_WARN = 37
CAPTION_LINE_MAX = 42
CAPTION_CONTRAST_MIN = 4.5  # WCAG AA normal text; captions are large/bold
# but sit on moving video, so AA is the safe floor, not the 3.0 large one.

# Render-gate thresholds (wave 6): check_caption_readability FAILS at
# 21 cps / 42 chars / 4.5:1, but a render must not be killed for a
# brisk-but-readable cue — the narration is already recorded and
# re-cueing is a review fix. Only EGREGIOUS cues hard-fail a render:
# >32 cps (a 3-word group flashing past), a >64-char line (wider than
# any caption template draws), contrast under 2:1 (text effectively
# invisible against its outline/box), a majority of cues over the
# 21 cps ceiling (systemically too fast, not one fast phrase), or no
# cues at all when captions were requested. Everything between the
# readability ceiling and egregious is a recorded WARNING.
CAPTION_CPS_EGREGIOUS = 32.0
CAPTION_LINE_EGREGIOUS = 64
CAPTION_CONTRAST_EGREGIOUS = 2.0


def _parse_color(color) -> tuple[int, int, int] | None:
    if isinstance(color, (list, tuple)) and len(color) == 3:
        try:
            return tuple(max(0, min(255, int(c))) for c in color)  # type: ignore[return-value]
        except (TypeError, ValueError):
            return None
    text = str(color or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    if len(text) != 6:
        return None
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError:
        return None


def contrast_ratio(fg, bg) -> float | None:
    """WCAG contrast ratio between two colours (hex or RGB tuple)."""
    def _lum(rgb) -> float:
        def _chan(v: int) -> float:
            s = v / 255.0
            return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
        r, g, b = rgb
        return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)

    fg_rgb, bg_rgb = _parse_color(fg), _parse_color(bg)
    if fg_rgb is None or bg_rgb is None:
        return None
    hi, lo = sorted((_lum(fg_rgb), _lum(bg_rgb)), reverse=True)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _cue_fields(cue) -> dict:
    if isinstance(cue, dict):
        text = str(cue.get("text") or "")
        start, end = cue.get("start"), cue.get("end")
        duration = cue.get("duration_s", cue.get("duration"))
    elif isinstance(cue, (list, tuple)) and len(cue) >= 3:
        start, end, text = cue[0], cue[1], str(cue[2])
        duration = None
    else:
        text = str(getattr(cue, "text", "") or "")
        start, end = getattr(cue, "start", None), getattr(cue, "end", None)
        duration = None
    if duration is None and start is not None and end is not None:
        try:
            duration = float(end) - float(start)
        except (TypeError, ValueError):
            duration = None
    return {"text": text.strip(),
            "duration_s": float(duration) if duration else None}


def check_caption_readability(cues, *, fg="#FFFFFF", bg="#000000",
                              outline: bool = True) -> dict:
    """Caption readability metrics: chars/sec, line length, contrast.

    ``cues`` is a list of ``{text, start, end}`` (or ``duration_s``)
    dicts / ``(start, end, text)`` tuples. Fails when any cue exceeds
    21 chars/sec, a line exceeds 42 chars, or fg/bg contrast is under
    4.5:1. Warnings (17-21 cps, 38-42 char lines) are reported but do
    not fail. ``outline=True`` (the burned-in caption default: heavy
    stroke/shadow) is recorded; it never rescues a low contrast ratio
    on its own because outline colour is not measured here.
    Returns ``{passed, score, metrics, cues, reasons, warnings}``.
    """
    norm = [_cue_fields(c) for c in (cues or [])]
    norm = [c for c in norm if c["text"]]
    reasons: list[str] = []
    warnings: list[str] = []
    per_cue: list[dict] = []
    if not norm:
        return {"passed": False, "score": 0,
                "metrics": {"cue_count": 0, "max_chars_per_second": None,
                            "max_line_chars": 0,
                            "contrast_ratio": contrast_ratio(fg, bg)},
                "cues": [], "reasons": ["No caption cues to check."],
                "warnings": []}
    max_cps = 0.0
    max_line = 0
    for i, cue in enumerate(norm, start=1):
        chars = len(cue["text"].replace("\n", " "))
        lines = [ln.strip() for ln in cue["text"].splitlines() if ln.strip()]
        line_max = max((len(ln) for ln in lines), default=chars)
        max_line = max(max_line, line_max)
        cps = None
        if cue["duration_s"] and cue["duration_s"] > 0:
            cps = round(chars / cue["duration_s"], 1)
            max_cps = max(max_cps, cps)
            if cps > CAPTION_CPS_MAX:
                reasons.append(
                    f"Cue {i}: {cps:.0f} chars/sec (maximum "
                    f"{CAPTION_CPS_MAX:.0f}) — too fast to read.")
            elif cps > CAPTION_CPS_WARN:
                warnings.append(
                    f"Cue {i}: {cps:.0f} chars/sec is brisk "
                    f"(comfortable <= {CAPTION_CPS_WARN:.0f}).")
        else:
            warnings.append(f"Cue {i}: no duration — chars/sec not measured.")
        if line_max > CAPTION_LINE_MAX:
            reasons.append(
                f"Cue {i}: line of {line_max} chars (maximum "
                f"{CAPTION_LINE_MAX}) — split the cue.")
        elif line_max > CAPTION_LINE_WARN:
            warnings.append(
                f"Cue {i}: line of {line_max} chars is long "
                f"(comfortable <= {CAPTION_LINE_WARN}).")
        per_cue.append({"index": i, "chars": chars,
                        "duration_s": cue["duration_s"],
                        "chars_per_second": cps,
                        "max_line_chars": line_max})
    ratio = contrast_ratio(fg, bg)
    if ratio is None:
        warnings.append("Caption colours unparseable — contrast not measured.")
    elif ratio < CAPTION_CONTRAST_MIN:
        reasons.append(
            f"Caption contrast {ratio:.1f}:1 (minimum "
            f"{CAPTION_CONTRAST_MIN:.1f}:1) — not contrast-safe on video.")
    score = 100
    score -= 25 * len(reasons)
    score -= 5 * len(warnings)
    return {
        "passed": not reasons,
        "score": max(0, min(100, score)),
        "metrics": {
            "cue_count": len(norm),
            "max_chars_per_second": round(max_cps, 1) if max_cps else None,
            "max_line_chars": max_line,
            "contrast_ratio": ratio,
            "contrast_safe": bool(ratio is not None
                                  and ratio >= CAPTION_CONTRAST_MIN),
            "outline": bool(outline),
        },
        "cues": per_cue,
        "reasons": reasons,
        "warnings": warnings,
    }


class CaptionReadabilityError(ValueError):
    """Egregiously unreadable captions — the render must not proceed.

    Carries the full gate dict on ``.gate`` so callers can record it
    without re-running the check."""


def caption_readability_gate(cues, *, fg="#FFFFFF", bg="#000000",
                             outline: bool = True,
                             measure_contrast: bool = True,
                             source: str = "render") -> dict:
    """Render-path verdict over :func:`check_caption_readability`.

    Returns ``{verdict: pass|warn|hard_fail, passed, hard_fail,
    egregious_reasons, warnings, readability, source}``. ``passed``
    means "may render" (pass or warn); ``hard_fail`` is reserved for
    the egregious thresholds above. A warn verdict always carries its
    reasons in ``warnings`` — a render path must surface them (sidecar
    / result dict / log), never silently ignore them.

    ``measure_contrast=False`` is for paths whose template owns the
    caption colours and does not expose them (motion templates): the
    contrast ratio is recorded as unmeasured instead of being faked
    with a default white-on-black.
    """
    readability = check_caption_readability(cues, fg=fg, bg=bg,
                                            outline=outline)
    egregious: list[str] = []
    warnings: list[str] = []
    per_cue = readability["cues"]
    if not per_cue:
        egregious.append(
            "No caption cues — captions were requested but there is "
            "nothing to read on screen.")
    fast = 0
    for cue in per_cue:
        cps = cue["chars_per_second"]
        if cps is not None and cps > CAPTION_CPS_MAX:
            fast += 1
            if cps > CAPTION_CPS_EGREGIOUS:
                egregious.append(
                    f"Cue {cue['index']}: {cps:.0f} chars/sec "
                    f"(egregious above {CAPTION_CPS_EGREGIOUS:.0f}) — "
                    "flashes past before it can be read.")
        if cue["max_line_chars"] > CAPTION_LINE_EGREGIOUS:
            egregious.append(
                f"Cue {cue['index']}: line of {cue['max_line_chars']} "
                f"chars (egregious above {CAPTION_LINE_EGREGIOUS}) — "
                "wider than a caption line can draw.")
    if len(per_cue) >= 3 and fast > len(per_cue) / 2:
        egregious.append(
            f"{fast} of {len(per_cue)} cues exceed "
            f"{CAPTION_CPS_MAX:.0f} chars/sec — the whole caption "
            "track is too fast to read, not one brisk phrase.")
    ratio = readability["metrics"]["contrast_ratio"]
    if measure_contrast and ratio is not None \
            and ratio < CAPTION_CONTRAST_EGREGIOUS:
        egregious.append(
            f"Caption contrast {ratio:.1f}:1 (egregious below "
            f"{CAPTION_CONTRAST_EGREGIOUS:.1f}:1) — text is "
            "effectively invisible against its outline/box.")
    # Every non-egregious readability failure/warning stays visible.
    for reason in readability["reasons"]:
        if not any(reason.split(":")[0] in e and
                   ("chars/sec" in e or "line of" in e)
                   for e in egregious):
            if "contrast" in reason and any(
                    "contrast" in e for e in egregious):
                continue
            if "No caption cues" in reason and egregious:
                continue
            warnings.append(reason)
    for warning in readability["warnings"]:
        if not measure_contrast and "contrast" in warning:
            continue  # recorded as unmeasured below, not a warning
        warnings.append(warning)
    verdict = ("hard_fail" if egregious
               else "warn" if warnings else "pass")
    return {
        "verdict": verdict,
        "passed": verdict != "hard_fail",
        "hard_fail": verdict == "hard_fail",
        "egregious_reasons": egregious,
        "warnings": warnings,
        "readability": readability,
        "source": source,
        "contrast_measured": bool(measure_contrast and ratio is not None),
        "contrast_note": (
            None if measure_contrast
            else "template owns caption colours — contrast not measured here"),
    }


def enforce_caption_readability(cues, *, fg="#FFFFFF", bg="#000000",
                                outline: bool = True,
                                measure_contrast: bool = True,
                                source: str = "render") -> dict:
    """Gate a render: raise on egregious, log + return on warn/pass.

    Render paths call this BEFORE spending the encode and record the
    returned dict in their sidecar/result, so a warning is never
    silently dropped."""
    import logging

    gate = caption_readability_gate(
        cues, fg=fg, bg=bg, outline=outline,
        measure_contrast=measure_contrast, source=source)
    if gate["hard_fail"]:
        raise CaptionReadabilityError(
            "Captions are unreadable — render refused: "
            + " ".join(gate["egregious_reasons"]))
    if gate["verdict"] == "warn":
        logging.getLogger(__name__).warning(
            "caption readability warning (%s): %s",
            source, " ".join(gate["warnings"]))
    return gate


_HOOK_WEAK_RE = re.compile(
    r"^\s*[\"'\(\[]?\s*(hey guys|hey everyone|hi guys|hi everyone|"
    r"hello everyone|hello guys|welcome back|welcome to|in this video|"
    r"in today'?s video|in this post|today we'?re going to|"
    r"today we are going to)\b", re.IGNORECASE)
_HOOK_STRONG_OPENERS = {
    "stop", "watch", "listen", "imagine", "discover", "never", "how",
    "why", "what", "did", "are", "is", "can", "this", "here", "your",
    "you", "breaking", "secret",
}
_HOOK_CURIOSITY = (
    "what if", "nobody", "never", "secret", "mistake", "wrong", "stop",
    "before you", "the reason", "actually", "truth", "hidden",
)


def hook_strength(text: str, *, word_timings=None) -> dict:
    """First-line / first-3-seconds hook strength, 0-100.

    Deterministic signals only: question, number, second-person,
    curiosity phrasing, specific name, strong opener, tight length;
    greeting/summary opens are capped low. When ``word_timings``
    ((start, end, word) tuples or dicts) are supplied, the words that
    actually land in the first 3 seconds are reported and a hook whose
    payoff word arrives after 3s is penalised. This is a ranking/QA
    signal; the judge's own hook deduction stays the publish gate.
    """
    stripped = (text or "").strip()
    first = next((ln.strip() for ln in stripped.splitlines() if ln.strip()), "")
    signals: list[str] = []
    reasons: list[str] = []
    if not first:
        return {"score": 0, "grade": "none", "first_line": "",
                "first_3s_text": "", "signals": [],
                "reasons": ["No hook text."]}
    if _HOOK_WEAK_RE.search(first):
        score = 15
        reasons.append("Greeting/summary opener — no hook in the first line.")
    else:
        score = 20  # a real first line exists
        if first.endswith("?"):
            score += 25
            signals.append("question")
        if re.search(r"\d", first):
            score += 15
            signals.append("number")
        if re.search(r"\b(you|your|yours)\b", first, re.IGNORECASE):
            score += 15
            signals.append("second-person")
        lowered = first.lower()
        if any(p in lowered for p in _HOOK_CURIOSITY):
            score += 15
            signals.append("curiosity")
        if re.search(r"\s[A-Z][a-z]{2,}\b", first):
            score += 10
            signals.append("specific-name")
        first_word = re.sub(r"[^a-z]", "", first.split()[0].lower()) \
            if first.split() else ""
        if first_word in _HOOK_STRONG_OPENERS:
            score += 10
            signals.append("strong-opener")
        words = len(first.split())
        if words <= 12:
            score += 10
            signals.append("tight")
        elif words > 20:
            score -= 15
            reasons.append(f"Hook line is {words} words — too long to land.")
        if len(first) > 120:
            score -= 10
            reasons.append("Hook line over 120 chars.")
    first_3s = ""
    if word_timings:
        timed = []
        for item in word_timings:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                timed.append((float(item[0]), str(item[2])))
            elif isinstance(item, dict):
                timed.append((float(item.get("start") or 0),
                              str(item.get("text") or item.get("word") or "")))
        early = [w for start, w in sorted(timed) if start < 3.0 and w]
        first_3s = " ".join(early)
        if timed and len(early) < 3:
            score -= 20
            reasons.append("Fewer than 3 words land in the first 3 seconds.")
    score = max(0, min(100, score))
    grade = ("strong" if score >= 70 else "ok" if score >= 45
             else "weak" if score >= 25 else "none")
    if not reasons and score < 45:
        reasons.append("Hook has no question, number, second-person "
                       "address, curiosity phrase, or specific name.")
    return {"score": score, "grade": grade, "first_line": first,
            "first_3s_text": first_3s, "signals": signals,
            "reasons": reasons}


def normalize_for_duplicate(text: str) -> str:
    """Normalise post text for duplicate comparison: case, punctuation,
    hashtags, mentions and URLs do not make a repost a new post."""
    body = (text or "").lower()
    body = re.sub(r"https?://\S+|www\.\S+", " ", body)
    body = re.sub(r"[#@][\w.]+", " ", body)
    return _norm_text(body)


def text_similarity(a: str, b: str) -> float:
    """0-1 similarity of two post texts after duplicate normalisation.

    Max of token containment (overlap / smaller token set — catches a
    repost with a line added/removed) and character sequence ratio
    (catches light rewording). Short texts (<5 tokens) use Jaccard so
    two different short posts sharing common words do not collide.
    """
    import difflib

    na, nb = normalize_for_duplicate(a), normalize_for_duplicate(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    overlap = len(ta & tb)
    if min(len(ta), len(tb)) >= 5:
        token_score = overlap / min(len(ta), len(tb))
    else:
        token_score = overlap / len(ta | tb) if ta | tb else 0.0
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    return round(max(token_score, seq), 4)


DUPLICATE_HOLD_SIMILARITY = 0.90
DUPLICATE_WARN_SIMILARITY = 0.75


def check_duplicate_content(text: str, recent_posts, *,
                            hold_threshold: float = DUPLICATE_HOLD_SIMILARITY,
                            warn_threshold: float = DUPLICATE_WARN_SIMILARITY) -> dict:
    """Compare a draft against recent posts for the same page/agent.

    ``recent_posts`` items are strings or dicts with ``text``/``content``
    (+ optional ``id``). The caller scopes the list (same page/agent);
    this check never widens that scope. Returns ``{duplicate, action
    (hold|warn|ok), similarity, matched_id, reasons}`` — ``hold`` at
    >= 0.90 similarity, ``warn`` at >= 0.75.
    """
    best_sim = 0.0
    best_id = None
    compared = 0
    for item in recent_posts or []:
        if isinstance(item, dict):
            other = item.get("text") or item.get("content") or ""
            item_id = item.get("id")
        else:
            other, item_id = str(item or ""), None
        if not str(other).strip():
            continue
        compared += 1
        sim = text_similarity(text, str(other))
        if sim > best_sim:
            best_sim, best_id = sim, item_id
    if best_sim >= hold_threshold:
        action = "hold"
    elif best_sim >= warn_threshold:
        action = "warn"
    else:
        action = "ok"
    reasons = []
    if action == "hold":
        reasons.append(
            f"Near-duplicate of a recent post ({best_sim:.0%} similar"
            + (f", post {best_id}" if best_id is not None else "")
            + ") — held instead of reposting the same content.")
    elif action == "warn":
        reasons.append(
            f"Similar to a recent post ({best_sim:.0%} similar) — "
            "vary the angle before publishing.")
    return {"duplicate": action == "hold", "action": action,
            "similarity": best_sim, "matched_id": best_id,
            "compared": compared, "reasons": reasons}
