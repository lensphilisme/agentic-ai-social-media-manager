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
import unicodedata
from pathlib import Path

# A body shorter than this is a stub, not content ("Save this." is an
# end-slide ask, not a body). Both bounds must pass: chars AND words.
MIN_BODY_CHARS = 12
MIN_BODY_WORDS = 3
# Roles that legitimately carry no body: cover = hook only, end/cta =
# one ask. Every other role must carry a real body.
BODY_EXEMPT_ROLES = frozenset({"cover", "end", "cta"})
# Wave 74 echo-body: a body that mostly restates its heading ("Track
# every dollar weekly, yes really do it") adds no content even though
# it is neither empty nor an exact copy. It fails when at least half
# its tokens are heading tokens AND it carries no concrete specific
# (number/date) the heading lacks — a body that repeats the heading
# then delivers a figure is elaboration, not echo.
ECHO_HEADING_SHARE_MIN = 0.5
# Wave 74 near-duplicate slide bodies: two slides whose bodies are
# >=85% similar (one word swapped in filler) are one idea twice.
# Summary slides repeat the steps by design and are exempt.
SLIDE_BODY_DUPLICATE_SIMILARITY = 0.85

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
# Wave 74: non-background area alone is gameable — a corner logo/watermark
# over captions reached 1% and passed as a "visual track", and a smooth
# colour gradient is 100% non-background with nothing drawn. A real
# visual above the caption band must also SPREAD (its non-background
# bounding box spans a meaningful share of the frame width or height)
# and have STRUCTURE (sharp edges: shapes/text/photo detail, not a
# flat wash). Thresholds are deliberately low — a headline, a character,
# a chart or a photo all clear them easily; a logo bug and a gradient
# do not.
VISUAL_BBOX_SPAN_MIN = 0.25     # bbox width or height fraction
VISUAL_EDGE_FRACTION_MIN = 0.0002  # adjacent-pixel sharp-edge fraction
_EDGE_DISTANCE = 48             # per-pixel channel-sum jump = an edge
# Wave 118: a headline / border / title pill above the caption band
# cleared area+span+edges (glyphs and frame lines are wide, edgy and
# cover a few percent). What they lack is interior structure: text
# occupies thin horizontal bands and a border lives in the frame
# margin, so rows through the inset interior are mostly empty, and
# a tall empty strip separates the headline from the captions.
# Measured on Wave 111 frames: real motion/video visuals have
# interior occupied-row fraction >= 0.34 (she-explained line art is
# the sparsest); synthetic headline/border/pill frames <= 0.18,
# a 3-line headline 0.28 with a 0.56 empty strip. A typographic
# lockup frame can dip below — the majority-of-frames rule is what
# keeps one lockup from failing a real video.
VISUAL_INTERIOR_ROW_MIN = 0.28
VISUAL_EMPTY_STRIP_MAX = 0.42
VISUAL_EMPTY_STRIP_NONBG_MAX = 0.12


def _norm_text(text: str) -> str:
    """Lowercase alphanumeric normalisation for echo/duplicate checks.

    Wave 74: format characters (zero-width space/joiner, BOM, soft
    hyphen — category Cf) are stripped BEFORE tokenising, so padding
    a repost with invisible characters inside words cannot split its
    tokens and dodge duplicate detection; accents are folded to their
    base letters (NFKD) instead of splitting the word, so dropping
    accents ("hábitos" -> "habitos") is still the same post and an
    accented heading echoed in the body is still an echo."""
    raw = "".join(
        c for c in (text or "")
        if unicodedata.category(c) != "Cf")
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", raw.lower())
        if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()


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


# Wave 111: filler padding ("...and really truly yes do it now please
# today") diluted the echo share below the threshold while adding no
# content. Echo is judged on content tokens only.
_FILLER_TOKENS = frozenset(
    "and or but so really truly honestly basically literally actually "
    "just very yes no do it now please today this that the a an to of "
    "in on for with you your we i is are be y e o si se la el los las "
    "un una de en que wi ou a an nan pou se ye".split())


def _is_echo_body(heading: str, body: str) -> bool:
    heading_tokens = _norm_text(heading).split()
    body_tokens = _norm_text(body).split()
    if len(heading_tokens) < 2 or len(body_tokens) < 3:
        return False
    heading_set = set(heading_tokens)
    content = [t for t in body_tokens if t not in _FILLER_TOKENS]
    judged = content if len(content) >= 3 else body_tokens
    share = (sum(1 for t in judged if t in heading_set) / len(judged))
    if share < ECHO_HEADING_SHARE_MIN:
        return False
    # A number/date in the body that the heading does not carry is
    # delivered content, not echo.
    body_numbers = {t for t in body_tokens if any(c.isdigit() for c in t)}
    heading_numbers = {t for t in heading_tokens
                       if any(c.isdigit() for c in t)}
    return not (body_numbers - heading_numbers)


def _is_repeated_filler(body: str) -> bool:
    """Wave 111: "word word word ..." cleared the stub minimums."""
    tokens = _norm_text(body).split()
    if len(tokens) < 6:
        return False
    from collections import Counter
    top = Counter(tokens).most_common(1)[0][1]
    return top / len(tokens) > 0.6 or len(set(tokens)) <= 2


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
        elif "lorem ipsum" in _norm_text(f"{heading} {body}"):
            # Wave 111: placeholder copy is not content on any role,
            # cover included (the draft judge already hard-fails it).
            problem = "placeholder body (lorem ipsum)"
        elif role in exempt_roles:
            problem = None  # hook / one-ask slides carry no body by design
        elif not body:
            problem = "title-only slide (heading with no body)"
        elif _norm_text(body) == _norm_text(heading):
            problem = "body repeats the heading (no added content)"
        elif _is_echo_body(heading, body):
            problem = ("echo body (mostly restates the heading, "
                       "no added content)")
        elif _is_repeated_filler(body):
            problem = "repeated-word filler body (no added content)"
        elif len(body) < min_body_chars or len(body.split()) < min_body_words:
            problem = (f"stub body ({len(body)} chars, "
                       f"{len(body.split())} words; minimum "
                       f"{min_body_chars} chars / {min_body_words} words)")
        if problem:
            bad.append({"index": i, "role": role,
                        "heading": heading[:60], "problem": problem})
    # Near-duplicate bodies across slides (summary exempt: it repeats
    # the steps by design). Exact repeats are caught here too, so a
    # caller using only this gate gets the repeated-idea failure.
    seen_bodies: list[tuple[int, str]] = []
    for i, slide in enumerate(norm, start=1):
        if slide["role"] == "summary" or not slide["body"]:
            continue
        for j, other in seen_bodies:
            if text_similarity(slide["body"], other) \
                    >= SLIDE_BODY_DUPLICATE_SIMILARITY:
                bad.append({
                    "index": i, "role": slide["role"],
                    "heading": slide["heading"][:60],
                    "problem": (f"body near-duplicates slide {j} "
                                "(same idea twice)")})
                break
        seen_bodies.append((i, slide["body"]))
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


def _region_structure(img, bg, y0_frac: float = 0.0,
                      y1_frac: float = 1.0) -> dict:
    """Non-background fraction + bbox span + sharp-edge fraction for a
    horizontal band of the frame (Wave 74 visual-track structure)."""
    y0 = int(img.height * y0_frac)
    y1 = max(y0 + 1, int(img.height * y1_frac))
    region = img.crop((0, y0, img.width, y1))
    width, height = region.size
    pixels = list(region.getdata())
    total = max(1, width * height)
    off = 0
    min_x, min_y, max_x, max_y = width, height, -1, -1
    # Wave 118 interior structure: per-row off-background counts,
    # overall and inside a 10%-inset interior (a border lives in the
    # margin; headline glyphs occupy thin bands).
    row_off = [0] * height
    ix0, ix1 = int(width * 0.10), int(width * 0.90)
    iy0, iy1 = int(height * 0.10), int(height * 0.90)
    interior_row_off = [0] * height
    interior_off = 0
    for idx, px in enumerate(pixels):
        if abs(px[0] - bg[0]) + abs(px[1] - bg[1]) \
                + abs(px[2] - bg[2]) > _BG_DISTANCE:
            off += 1
            x, y = idx % width, idx // width
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
            row_off[y] += 1
            if ix0 <= x < ix1 and iy0 <= y < iy1:
                interior_row_off[y] += 1
                interior_off += 1
    edges = 0
    pairs = 0
    for y in range(height):
        row = y * width
        for x in range(width - 1):
            a, b = pixels[row + x], pixels[row + x + 1]
            pairs += 1
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) \
                    + abs(a[2] - b[2]) > _EDGE_DISTANCE:
                edges += 1
    row_min = max(2, width * 0.01)
    longest_empty = current_empty = 0
    for count in row_off:
        if count < row_min:
            current_empty += 1
            longest_empty = max(longest_empty, current_empty)
        else:
            current_empty = 0
    interior_h = max(1, iy1 - iy0)
    interior_row_min = max(2, (ix1 - ix0) * 0.01)
    interior_occ_rows = sum(
        1 for y in range(iy0, iy1)
        if interior_row_off[y] >= interior_row_min) / interior_h
    interior_total = max(1, (ix1 - ix0) * interior_h)
    return {
        "nonbg_fraction": round(off / total, 5),
        "bbox_width_fraction": round(
            (max_x - min_x + 1) / width, 4) if max_x >= 0 else 0.0,
        "bbox_height_fraction": round(
            (max_y - min_y + 1) / height, 4) if max_y >= 0 else 0.0,
        "edge_fraction": round(edges / pairs, 5) if pairs else 0.0,
        "interior_nonbg_fraction": round(interior_off / interior_total, 5),
        "interior_occupied_row_fraction": round(interior_occ_rows, 4),
        "empty_strip_fraction": round(longest_empty / max(1, height), 4),
    }


def _text_or_border_only(structure: dict) -> bool:
    """Wave 118: headline/border/pill-only structure (see constants)."""
    return (
        structure["interior_occupied_row_fraction"]
        < VISUAL_INTERIOR_ROW_MIN
        or (structure["empty_strip_fraction"] > VISUAL_EMPTY_STRIP_MAX
            and structure["nonbg_fraction"]
            < VISUAL_EMPTY_STRIP_NONBG_MAX))


def frame_visual_structure(image, caption_band=DEFAULT_CAPTION_BAND) -> dict:
    """Above-caption-band structure + headline/border-only verdict.

    Shared by ``check_caption_only_video`` and the publish-path
    pixel gate (``video_pipeline.visuals.analyze_frame``) so both
    reject the same typographic-only frames.
    """
    img = _load_image(image)
    bg = _background_rgb(img)
    structure = _region_structure(img, bg, 0.0, caption_band[0])
    return {**structure,
            "text_or_border_only": _text_or_border_only(structure)}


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
    structure = _region_structure(img, bg)
    return {
        "width": img.width, "height": img.height,
        "luminance_mean": round(mean, 2),
        "luminance_stdev": round(stdev, 2),
        "background_rgb": list(bg),
        "nonbg_fraction": round(nonbg, 5),
        "edge_fraction": structure["edge_fraction"],
        # Wave 74: a smooth gradient / flat wash has colour variance
        # but no drawn structure — flat, not content.
        "flat": structure["edge_fraction"] < VISUAL_EDGE_FRACTION_MIN,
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
                "blank_indices": [], "flat_indices": [],
                "frame_count": 0, "stats": []}
    stats = [frame_stats(f) for f in frames]
    blank_idx = [i for i, s in enumerate(stats) if s["blank"]]
    # Wave 74: flat frames (smooth gradient / colour wash, no drawn
    # structure) count with blank ones — colour variance is not content.
    flat_idx = [i for i, s in enumerate(stats)
                if s["flat"] and not s["blank"]]
    bad_idx = sorted(set(blank_idx) | set(flat_idx))
    reasons = []
    if len(bad_idx) == len(frames):
        reasons.append(
            "Every sampled frame is blank/flat (no drawn content).")
    elif len(bad_idx) / len(frames) > max_blank_fraction:
        reasons.append(
            f"{len(bad_idx)} of {len(frames)} sampled frames are "
            f"blank/flat (maximum fraction {max_blank_fraction}).")
    return {"passed": not reasons, "reasons": reasons,
            "blank_indices": blank_idx, "flat_indices": flat_idx,
            "frame_count": len(frames), "stats": stats}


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
        above = _region_structure(img, bg, 0.0, caption_band[0])
        in_band = _nonbg_fraction(img, bg, caption_band[0], caption_band[1])
        # Wave 74: area alone is gameable (corner logo, smooth
        # gradient). A visual above the band must cover area, spread
        # across the frame, and contain drawn structure (edges).
        # Wave 118: headline/border/pill-only frames clear all three
        # — they must also carry interior structure, not just text
        # bands or a frame margin.
        text_or_border_only = _text_or_border_only(above)
        has_visual = (
            above["nonbg_fraction"] >= VISUAL_NONBG_MIN
            and max(above["bbox_width_fraction"],
                    above["bbox_height_fraction"]) >= VISUAL_BBOX_SPAN_MIN
            and above["edge_fraction"] >= VISUAL_EDGE_FRACTION_MIN
            and not text_or_border_only)
        per_frame.append({
            "above_caption_band_nonbg": above["nonbg_fraction"],
            "above_bbox_width_fraction": above["bbox_width_fraction"],
            "above_bbox_height_fraction": above["bbox_height_fraction"],
            "above_edge_fraction": above["edge_fraction"],
            "above_interior_occupied_row_fraction":
                above["interior_occupied_row_fraction"],
            "above_empty_strip_fraction": above["empty_strip_fraction"],
            "text_or_border_only": text_or_border_only,
            "caption_band_nonbg": round(in_band, 5),
            "has_visual_above_band": has_visual})
    # Wave 111: one visual frame used to carry a caption-only
    # majority (intro card + flat captions passed). Majority of
    # sampled frames must carry a visual, matching
    # visuals.analyze_video_visuals.
    visual_frames = sum(1 for f in per_frame if f["has_visual_above_band"])
    if frames and visual_frames * 2 <= len(frames):
        if any(f["caption_band_nonbg"] >= VISUAL_NONBG_MIN
               for f in per_frame):
            reasons.append(
                "Caption-only video: no drawn visual above the caption "
                "band in most sampled frames "
                f"({visual_frames}/{len(frames)} have one; nothing "
                "there, or only a logo/flat wash/headline/border).")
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
                   duplicate_text=None, recent_posts=None,
                   expected_language=None, language_text=None,
                   body_text=None) -> dict:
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
        # Wave 74: identical sampled frames = a still image with
        # captions, not a video. Any consecutive pair moving passes.
        frame_list = list(frames)
        if len(frame_list) >= 2:
            diffs = [frame_diff(a, b) for a, b in
                     zip(frame_list, frame_list[1:])]
            checks["motion"] = {
                "passed": any(d["moved"] for d in diffs),
                "diffs": diffs}
            if not checks["motion"]["passed"]:
                hard_fails.append(
                    "Static video: sampled frames are identical — "
                    "no motion/visual change across the video.")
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
        if body_text is not None:
            checks["hook_bait"] = check_hook_bait(hook_text, body_text)
            hard_fails.extend(checks["hook_bait"]["reasons"])
    if expected_language is not None and language_text is not None:
        checks["language_match"] = check_language_match(
            language_text, expected_language)
        hard_fails.extend(checks["language_match"]["reasons"])
        checks["text_substance"] = text_substance(language_text)
        hard_fails.extend(checks["text_substance"]["reasons"])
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
    try:
        start_f = float(start) if start is not None else None
    except (TypeError, ValueError):
        start_f = None
    try:
        end_f = float(end) if end is not None else None
    except (TypeError, ValueError):
        end_f = None
    return {"text": text.strip(),
            "duration_s": float(duration) if duration else None,
            "start": start_f, "end": end_f}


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
            # Wave 74: a cue with missing/zero/negative duration
            # cannot be shown readable — it was a warning, so a
            # caption track with broken timing passed. Hard reason.
            reasons.append(
                f"Cue {i}: invalid or missing duration — "
                "readability cannot be verified.")
        # Wave 105: a numeric-only cue ("3.8", "$40,000") is a readable
        # caption — word grouping can isolate a number into its own cue,
        # and the finance secondary track is digit cues by design. Only
        # emoji/punctuation-only cues are not captions.
        if not any(c.isalnum() for c in cue["text"]):
            reasons.append(
                f"Cue {i}: no letters or numbers "
                "(emoji/punctuation only) — not a caption.")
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
    # Wave 74: overlapping cues draw on top of each other — neither
    # is readable. (>0.1s overlap; back-to-back cues are fine.)
    timed = sorted((c for c in norm
                    if c["start"] is not None and c["end"] is not None),
                   key=lambda c: c["start"])
    for prev, nxt in zip(timed, timed[1:]):
        if nxt["start"] < prev["end"] - 0.1:
            reasons.append(
                "Caption cues overlap in time — stacked captions "
                "are unreadable.")
            break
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
    # Wave 74: broken timing / stacked / letterless cues are
    # egregious, not warnings — the caption track cannot be read
    # as drawn, and re-cueing after the encode is too late.
    for reason in readability["reasons"]:
        if ("invalid or missing duration" in reason
                or "overlap in time" in reason
                or "no letters" in reason):
            egregious.append(reason)
    ratio = readability["metrics"]["contrast_ratio"]
    if measure_contrast and ratio is not None \
            and ratio < CAPTION_CONTRAST_EGREGIOUS:
        egregious.append(
            f"Caption contrast {ratio:.1f}:1 (egregious below "
            f"{CAPTION_CONTRAST_EGREGIOUS:.1f}:1) — text is "
            "effectively invisible against its outline/box.")
    # Every non-egregious readability failure/warning stays visible.
    for reason in readability["reasons"]:
        if reason in egregious:
            continue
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


# Wave 20: ES/HT greetings, second person, openers and curiosity
# phrases score the same as their English twins; an emoji/hashtag
# prefix cannot dodge the greeting cap.
_HOOK_WEAK_RE = re.compile(
    r"^\s*(?:[#@][\wÀ-ÿ]+\s+|[^\w\s]+\s*)?"
    r"(hey guys|hey everyone|hi guys|hi everyone|"
    r"hello everyone|hello guys|welcome back|welcome to|in this video|"
    r"in today'?s video|in this post|today we'?re going to|"
    r"today we are going to|hola a todos|hola chicos|bienvenidos a|"
    r"en este video|hoy vamos a|bonjou tout moun|bonswa tout moun|"
    r"byenveni sou|byenveni nan|nan videyo sa a|jodi a nou pral)\b",
    re.IGNORECASE)
_HOOK_STRONG_OPENERS = {
    "stop", "watch", "listen", "imagine", "discover", "never", "how",
    "why", "what", "did", "are", "is", "can", "this", "here", "your",
    "you", "breaking", "secret",
    "por", "cómo", "qué", "deja", "nunca", "imagina", "descubre",
    "mira", "tu", "tú", "nadie",
    "poukisa", "kijan", "kisa", "sispann", "janm", "imajine", "gade",
    "ou", "pèsonn", "èske",
}
_HOOK_CURIOSITY = (
    "what if", "nobody", "never", "secret", "mistake", "wrong", "stop",
    "before you", "the reason", "actually", "truth", "hidden",
    "qué pasaría", "nadie", "nunca", "secreto", "error", "deja de",
    "antes de", "la razón", "la verdad", "oculto",
    "kisa k ap pase", "pèsonn", "janm", "sekrè", "erè", "sispann",
    "anvan ou", "rezon an", "verite", "kache",
)
_HOOK_SECOND_PERSON_RE = re.compile(
    r"\b(you|your|yours|tú|tu|tus|usted|ustedes|ou|nou)\b",
    re.IGNORECASE)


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
        if _HOOK_SECOND_PERSON_RE.search(first):
            score += 15
            signals.append("second-person")
        lowered = first.lower()
        if any(p in lowered for p in _HOOK_CURIOSITY):
            score += 15
            signals.append("curiosity")
        if re.search(r"\s[A-ZÀ-Þ][a-zà-ÿ]{2,}\b", first):
            score += 10
            signals.append("specific-name")
        _words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", first,
                            re.UNICODE)
        first_word = _words[0].lower() if _words else ""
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


# ---------------------------------------------------------------------------
# Wave 74: language match, hook-bait, text substance
# ---------------------------------------------------------------------------

# Stopword fingerprints for the languages this system generates in
# (EN/ES/HT primary; FR/PT detected so French copy in a Creole slot —
# and vice versa — is caught). Deterministic counting, no model: a
# verdict is only "confident" with enough stopword evidence and a
# clear margin, otherwise the check records inconclusive and passes —
# short or name-heavy copy must not false-fail.
_LANGUAGE_STOPWORDS = {
    "en": frozenset(
        "the and you your with for this that from are was were will "
        "would can could should have has had not but they them then "
        "than when what why how who all any out about into over "
        "after before because while every".split()),
    "es": frozenset(
        "el la los las una unos unas que por para con sin sobre "
        "entre desde hasta como más muy pero porque cuando donde "
        "esto esta este eso esa ese también ya no se su sus al del "
        "es son era fue han hay".split()),
    "ht": frozenset(
        "mwen ou nou yo se pa ak nan pou ki sa yon epi men lè tout "
        "paske kote kijan poukisa kisa anpil deja toujou pral ap te "
        "fin vin gen fè di wè konnen vle bezwen chak lòt menm jan".split()),
    "fr": frozenset(
        "je tu il elle nous vous ils les des une est sont pas pour "
        "dans qui que avec sur plus mais comme tout cette ces aux "
        "être avoir fait aussi très chez sans sous entre la le de "
        "du en au et ou ne se ce cet dont où quand comment pourquoi "
        "chaque depuis pendant avant après vers par".split()),
    "pt": frozenset(
        "você não para com uma uns umas que por pelo pela sobre "
        "entre desde até como mais muito mas porque quando onde "
        "isso esta este também já seu sua seus suas são era foi".split()),
}
LANGUAGE_MIN_WORDS = 8
LANGUAGE_MIN_EVIDENCE = 3
LANGUAGE_MARGIN = 2


def detect_language(text: str) -> dict:
    """Stopword language fingerprint: {language, confident, scores,
    word_count}. ``language`` is None when evidence is too thin."""
    words = re.findall(r"[^\W\d_]+", (text or "").lower(), re.UNICODE)
    scores = {code: sum(1 for w in words if w in stops)
              for code, stops in _LANGUAGE_STOPWORDS.items()}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    best, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    confident = (len(words) >= LANGUAGE_MIN_WORDS
                 and best_score >= LANGUAGE_MIN_EVIDENCE
                 and best_score >= second_score + LANGUAGE_MARGIN)
    return {"language": best if confident else None,
            "confident": confident, "scores": scores,
            "word_count": len(words)}


def check_language_match(text: str, expected_language: str) -> dict:
    """Fail copy confidently written in the wrong language.

    The generation prompt already directs the language
    (``content_engine.language``); nothing verified the result, so an
    English caption in a Spanish slot (or French in a Creole slot)
    published as-is. Inconclusive detection passes and is recorded.
    """
    expected = str(expected_language or "").strip().lower() \
        .replace("_", "-").split("-")[0]
    detection = detect_language(text)
    reasons: list[str] = []
    if expected and detection["confident"] \
            and detection["language"] != expected:
        reasons.append(
            f"Wrong language: copy reads as "
            f"{detection['language']!r}, expected {expected!r} "
            f"(stopword evidence {detection['scores']}).")
    return {"passed": not reasons, "reasons": reasons,
            "expected_language": expected or None,
            "detected_language": detection["language"],
            "confident": detection["confident"],
            "scores": detection["scores"],
            "word_count": detection["word_count"]}


_HOOK_LIST_NOUNS = (
    "ways|tips|steps|reasons|things|mistakes|habits|signs|secrets|"
    "tricks|ideas|rules|lessons|maneras|consejos|pasos|razones|"
    "cosas|errores|hábitos|habitos|fason|konsèy|konsey|etap|"
    "rezon|bagay|erè|ere")
# Spelled-out list promises ("seven ways…", "siete consejos…",
# "sèt etap…") are the same promise as digits. Haitian "de" (=2) is
# handled separately below: in Spanish it is the preposition "of",
# so "de maneras" must not parse as a 2-item promise.
_HOOK_NUMBER_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "veinte": 20,
    "twa": 3, "kat": 4, "senk": 5, "sis": 6, "uit": 8,
    "nef": 9, "dis": 10, "onz": 11, "douz": 12, "trez": 13,
    "katoz": 14, "kenz": 15, "ven": 20,
}
_HOOK_PROMISE_RE = re.compile(
    r"\b(?:(\d{1,2})|("
    + "|".join(sorted(_HOOK_NUMBER_WORDS, key=len, reverse=True))
    + r"))[\s-]+(?:" + _HOOK_LIST_NOUNS + r")\b", re.IGNORECASE)
_HOOK_PROMISE_HT_DE_RE = re.compile(
    r"\bde[\s-]+(?:fason|konsèy|etap|rezon|bagay|erè)\b",
    re.IGNORECASE)
# Content stopwords are FRAMING, not topic: grammar words plus the
# generic hook furniture (ordinals, time spans, list nouns, outcome
# verbs like "fail", clickbait nouns like "secret"/"trick") that a
# body legitimately never repeats. Wave 84 root cause: the good
# moneyprinter script "Why do 9 out of 10 budgets fail in the first
# month?" scored content=[budgets, fail, first, month] with zero
# literal overlap over a body delivering it as spent/money/numbers,
# so framing words inflated the topic set and hard-failed it.
_HOOK_CONTENT_STOP = frozenset(
    "the and you your with for this that from are was will would can "
    "could should have has not but they them then than when what why "
    "how who all any out about into over after before because while "
    "every each stop watch listen imagine discover never here there "
    "really actually just like know knows need needs want wants "
    "between only away still even also already always often "
    "sometimes maybe perhaps almost quite rather instead together "
    "alone back down under through against without within across "
    "most more less much many several various "
    "behind beyond around toward towards upon among ago once twice "
    "first second third fourth fifth sixth seventh eighth ninth "
    "tenth last next month months week weeks year years day days "
    "today tomorrow yesterday morning night time times minute "
    "minutes second seconds hour hours "
    "way ways tip tips step steps reason reasons thing things "
    "mistake mistakes habit habits sign signs secret secrets "
    "trick tricks idea ideas rule rules lesson lessons hack hacks "
    "fail fails failed failing "
    "el la los las una que por para con sin como más muy pero porque "
    "cuando donde esto esta también tambien cada semana mes ano "
    "hoy manana entre solo siempre nunca "
    "maneras consejos pasos razones cosas errores habitos "
    "mwen nou yo se pa ak nan pou ki sa yon epi men lè tout paske "
    "kote kijan poukisa kisa anpil deja toujou chak semen mwa ane "
    "ant selman janm "
    "jodi demen fason konsey etap rezon bagay ere".split()) \
    | frozenset(_HOOK_NUMBER_WORDS)

# Irregular verb forms whose stem no suffix rule recovers.
_HOOK_IRREGULAR_STEMS = {
    "spent": "spend", "bought": "buy", "brought": "bring",
    "took": "take", "went": "go", "grew": "grow", "lost": "lose",
    "paid": "pay", "sold": "sell", "made": "make", "gave": "give",
    "found": "find", "ate": "eat", "drank": "drink",
    "slept": "sleep", "ran": "run", "won": "win",
    "children": "child", "people": "person",
}


def _hook_stem_variants(word: str) -> set[str]:
    """Stem variants of one normalised word.

    A set, not one stem: "savings" must meet "save" (savings ->
    saving -> sav/save) and "spent" must meet "spending" (spend),
    which no single suffix strip achieves. Variants stay close to
    the surface form so unrelated words do not collide ("moonlight"
    never yields "moon")."""
    variants = {word}
    if word in _HOOK_IRREGULAR_STEMS:
        variants.add(_HOOK_IRREGULAR_STEMS[word])
    base = word
    if base.endswith("ies") and len(base) > 4:
        base = base[:-3] + "y"
        variants.add(base)
    elif base.endswith("es") and len(base) > 4:
        variants.add(base[:-2])
        base = base[:-1]
        variants.add(base)
    elif base.endswith("s") and len(base) > 3:
        base = base[:-1]
        variants.add(base)
    for suffix in ("ing", "ed"):
        if base.endswith(suffix) and len(base) > len(suffix) + 2:
            stem = base[:-len(suffix)]
            variants.add(stem)
            variants.add(stem + "e")
            if len(stem) >= 2 and stem[-1] == stem[-2]:
                variants.add(stem[:-1])  # running -> run
    if base.endswith("ly") and len(base) > 5:
        variants.add(base[:-2])  # yearly -> year, finally -> final
    return variants


# Topic synonym clusters (EN/ES/HT, accent-folded forms): a hook
# delivered in synonyms is not bait — "budgets" answered with
# spent/money, "dinero" with gastos/dólares, "lajan" with
# depans/dola. Words are kept unambiguous (no post/page/content/
# market/total) so a cluster hit is real topic evidence. A cluster
# only counts as overlap when the BODY carries >=2 distinct words
# from it: one incidental synonym ("great value for your money" in
# a soap ad under a budgets hook) is not delivery.
_HOOK_TOPIC_CLUSTERS = (
    # money / finance
    "money budget cash dollar spend expense cost price save saving "
    "bank debt loan income salary paycheck bill rent tax invest "
    "investment wealth compound afford expensive discount coupon "
    "sale buy "
    "purchase shop pay payment dinero gasto dolar ahorro ahorrar "
    "deuda ingreso precio compra pagar pago banco presupuesto "
    "factura alquiler lajan depans dola ekonomize det prete pri "
    "acha peye peman bidje fakti lwaye",
    # food / groceries
    "food grocery meal recipe cook cooking kitchen eat breakfast "
    "lunch dinner snack rice ingredient fruit vegetable meat "
    "chicken comida receta cocina arroz fruta verdura carne pollo "
    "desayuno almuerzo cena manje reset kwizin diri fwi legim vyann "
    "poul dejene dine",
    # fitness
    "workout exercise gym muscle strength cardio running walking "
    "weight protein diet calorie burn ejercicio gimnasio musculo "
    "peso proteina dieta caloria salud egzesis misk pwa pwoteyin "
    "sante",
    # health / sleep
    "sleep sleeping tired energy doctor healthy pain sick illness "
    "stress anxiety brain heart blood vitamin dormir sueno cansado "
    "energia medico dolor estres cerebro corazon sangre domi "
    "fatige eneji dokte doule sevo san",
    # beauty / skin / hair
    "skin skincare hair beauty makeup face glow acne wrinkle cream "
    "serum shampoo nail lip piel cabello belleza maquillaje cara "
    "crema champu labio po cheve bote makiyaj figi krem "
    "chanpou zong",
    # home / cleaning
    "cleaning soap detergent stain laundry dish floor bathroom "
    "closet organize jabon limpieza mancha ropa plato piso bano "
    "savon netwayaj tach rad asyet etaj twalet",
    # tech / phone
    "phone computer laptop app software internet camera screen "
    "battery charger password website telefono computadora "
    "aplicacion pantalla bateria contrasena telefon odinate "
    "aplikasyon ekran batri modpas",
    # space / astronomy
    "nasa moon earth mars planet space rocket astronaut orbit "
    "gravity telescope solar lunar eclipse galaxy universe luna "
    "tierra marte planeta espacio cohete astronauta orbita "
    "gravedad telescopio estrella lalin planet espas fize astronot "
    "obit gravitasyon teleskop zetwal soley",
    # business / audience
    "business empire customer marketing brand follower audience "
    "engagement "
    "subscriber channel negocio cliente mercadeo marca seguidor "
    "audiencia biznis kliyan maketing odyans",
    # travel
    "travel flight hotel trip vacation beach airport ticket "
    "passport destination viaje vuelo vacaciones playa aeropuerto "
    "boleto pasaporte destino vwayaj vol otel vakans plaj ayewopo "
    "biye paspo destinasyon",
    # car / driving
    "car driving driver engine tire fuel brake road traffic carro "
    "coche conducir motor gasolina freno carretera trafico machin "
    "kondwi mote gaz fren wout trafik",
    # growth / motivation (abstract hooks delivered by a story:
    # "waiting ... life you want" -> started/finished/course)
    "waiting wait start begin finish goal dream discipline focus "
    "success successful course learn learning study practice "
    "progress esperar empezar terminar meta sueno disciplina "
    "exito curso aprender estudiar progreso tann komanse fini "
    "objektif rev disiplin sikse kou aprann etidye pwogre",
    # crime / interrogation story
    "detective suspect interrogation police officer crime criminal "
    "evidence witness arrest prison guilty innocent murder victim "
    "tape recording silence pause sospechoso policia crimen "
    "evidencia testigo arresto prision culpable inocente asesinato "
    "victima cinta silencio pausa detektif sispe lapolis krim prev "
    "temwen arestasyon prizon koupab inosan asasina viktim kaset "
    "silans poz",
)
_HOOK_CLUSTER_BY_VARIANT: dict[str, set[int]] = {}
for _cluster_idx, _cluster_words in enumerate(_HOOK_TOPIC_CLUSTERS):
    for _cluster_word in _cluster_words.split():
        for _variant in _hook_stem_variants(_cluster_word):
            _HOOK_CLUSTER_BY_VARIANT.setdefault(_variant, set()).add(
                _cluster_idx)

# Enumeration markers that prove a list was delivered, incl. prose
# ordinals ("First… Second… Third…") and inline numbering, not only
# line-start "1." / bullets. Distinct values only, so repeating
# "first first first" cannot game the count.
_HOOK_ORDINALS = frozenset(
    "first second third fourth fifth sixth seventh eighth ninth "
    "tenth primero segundo tercero cuarto quinto sexto septimo "
    "octavo noveno decimo premye dezyem twazyem katriyem senkyem "
    "sizyem setyem uityem nevyem dizyem".split())


def check_hook_bait(hook: str, body: str) -> dict:
    """Fail a hook the body does not deliver (hook-bait mismatch).

    Two deterministic signals, either hard-fails:
    1. Zero topic overlap: the hook carries >=3 topic words (framing
       words excluded) and NONE is delivered in a body of >=15 words
       — neither by stem variant (savings/save, spent/spending) nor
       by topic synonym cluster with >=2 body words from the hook's
       cluster (budgets -> spent + money). The hook is about
       something else entirely.
    2. Undelivered list promise: "7 ways/tips/steps…" (digits or
       spelled out, EN/ES/HT) whose body is too short to contain
       that many items (<6 words per promised item and fewer
       distinct enumeration markers — numbered, bulleted or prose
       ordinals — than promised). This signal is independent of
       topic overlap: an on-topic body that never enumerates the
       promised items still fails.
    A hook with no body, or a short body, is not judged here — other
    gates own emptiness.
    """
    reasons: list[str] = []
    hook_words = _norm_text(hook).split()
    body_words = _norm_text(body).split()
    content = [w for w in hook_words
               if len(w) >= 4 and w not in _HOOK_CONTENT_STOP
               and not w.isdigit()]

    body_variants: set[str] = set()
    for body_word in body_words:
        body_variants |= _hook_stem_variants(body_word)
    overlap = sorted(
        {w for w in content
         if _hook_stem_variants(w) & body_variants})

    # Synonym-cluster delivery: hook topic words name a cluster and
    # the body carries >=2 distinct words from that same cluster.
    hook_clusters: set[int] = set()
    for word in content:
        for variant in _hook_stem_variants(word):
            hook_clusters |= _HOOK_CLUSTER_BY_VARIANT.get(
                variant, set())
    cluster_body_words: dict[int, set[str]] = {}
    for body_word in set(body_words):
        for variant in _hook_stem_variants(body_word):
            for cluster_idx in _HOOK_CLUSTER_BY_VARIANT.get(
                    variant, set()):
                if cluster_idx in hook_clusters:
                    cluster_body_words.setdefault(
                        cluster_idx, set()).add(body_word)
    cluster_overlap = sorted(
        {word for words in cluster_body_words.values()
         if len(words) >= 2 for word in words})

    if len(content) >= 3 and len(body_words) >= 15 \
            and not overlap and not cluster_overlap:
        reasons.append(
            "Hook-bait mismatch: hook topic words "
            f"({', '.join(sorted(set(content))[:5])}) never appear "
            "in the body — the hook promises a different post.")
    promised = None
    match = _HOOK_PROMISE_RE.search(_norm_text(hook))
    if match:
        promised = int(match.group(1)) if match.group(1) else \
            _HOOK_NUMBER_WORDS[match.group(2)]
    elif _HOOK_PROMISE_HT_DE_RE.search(hook or ""):
        promised = 2
    if promised is not None and len(body_words) >= 15:
        numbered = set(re.findall(
            r"(?:^|\s)(\d{1,2})[.)]\s", body or ""))
        bullets = len(re.findall(r"(?:^|\n)\s*[-•]\s", body or ""))
        ordinals = {w for w in body_words if w in _HOOK_ORDINALS}
        markers = max(len(numbered), bullets, len(ordinals))
        if 2 <= promised <= 30 and markers < promised \
                and len(body_words) < promised * 6:
            reasons.append(
                f"Hook-bait mismatch: hook promises {promised} "
                f"items but the body ({len(body_words)} words) "
                "cannot deliver them.")
    return {"passed": not reasons, "reasons": reasons,
            "hook_content_words": sorted(set(content)),
            "overlap": overlap,
            "cluster_overlap": cluster_overlap,
            "body_word_count": len(body_words)}


def text_substance(text: str) -> dict:
    """Is there actual copy here? Emoji/hashtag/URL/punctuation-only
    and one-word-repeated drafts scored 80-88 in the judge (Wave 74
    probe) because every rubric check is about shape, not substance.
    Real words = alphabetic tokens after stripping hashtags,
    mentions and URLs."""
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", text or "")
    cleaned = re.sub(r"[#@][\w.]+", " ", cleaned)
    words = [w.lower() for w in
             re.findall(r"[^\W\d_]{2,}", cleaned, re.UNICODE)]
    unique = set(words)
    top_share = 0.0
    if words:
        from collections import Counter

        top_share = Counter(words).most_common(1)[0][1] / len(words)
    reasons: list[str] = []
    if len(words) < 2 or len(unique) < 2:
        reasons.append(
            f"No substantive copy: {len(words)} real word(s), "
            f"{len(unique)} unique (emoji/hashtags/URLs/punctuation "
            "are not content).")
    elif len(words) >= 8 and top_share > 0.6:
        reasons.append(
            f"Repeated-word filler: one word is {top_share:.0%} "
            "of the draft.")
    return {"passed": not reasons, "reasons": reasons,
            "word_count": len(words), "unique_word_count": len(unique),
            "top_word_share": round(top_share, 3)}
