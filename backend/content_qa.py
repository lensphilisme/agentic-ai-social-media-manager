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
                   texts=None) -> dict:
    """Aggregate gate. ``texts`` is a list of dicts accepted by
    :func:`estimate_text_overflow` (``text`` + box parameters).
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
    return {"passed": not hard_fails, "hard_fails": hard_fails,
            "checks": checks}
