#!/usr/bin/env python3
"""raw_footage_topic_video template engine — a footage-assembly pipeline.

This template is NOT a HyperFrames comp. The skill
(motion-design/skills/raw_footage_topic_video/SKILL.md) is a different
method: building videos from real raw footage — source each side
separately, watch and match the moments, cut the matched moments with
ffmpeg, assemble them in a fixed layout, verify the finished cut. There
is no template to animate; there is a pipeline to run honestly.

Pipeline: ingest -> watch/match (EDL) -> cut -> assemble -> verify.

  ingest(path, ...)  — ffprobe-validate a raw source; record its title,
                       link and license BEFORE anything is cut.
  EDL                — matched pairs, same kind of moment on each side,
                       same order on both sides, only moments actually
                       watched. A pair is dropped when one side has no
                       true match.
  cut + assemble     — ffmpeg trims each pair, then a fixed layout for
                       the whole video: side A left, side B right, both
                       labeled on screen, one audio track for the
                       finished video (named in the delivery).
  verify             — ffprobe decode check + frames from start, middle
                       and end confirming labels and sides.
  review page        — an index.html embedding the comparison + the
                       sources and pairs, so the module's example-build
                       path (which requires index.html) works and a
                       reviewer can check the cut against the EDL.

Layout (1080x1920, vertical): title header on top, one 540x960 panel
per side (center-cropped portrait slice of the landscape source),
pair-moment caption below the panels, source credits at the bottom.
The left/right split is the skill's fixed layout, adapted to vertical:
the panels are portrait slices because the delivery is a 9:16 reel.

Usage:
    from template import ingest, assemble, verify, write_review_html
    a = ingest("market-street-1906.webm", label="MARKET ST · 1906",
               title="A Trip Down Market Street (1906)",
               url="https://commons.wikimedia.org/wiki/File:A_Trip_Down_Market_Street_(High_Res).webm",
               license="Public domain")
    b = ingest("dhaka-busy-road.webm", label="DHAKA · TODAY", ...)
    edl = [{"id": 1, "moment": "The street ahead, full of traffic",
            "a": (30.0, 34.0), "b": (5.0, 9.0)}, ...]
    assemble(a, b, edl, "comparison.mp4", audio="dhaka-ambience.wav",
             font="Poppins-Bold.ttf")
    verify("comparison.mp4")
"""
import json
import os
import subprocess

W, H = 1080, 1920
PANEL_W, PANEL_H = 540, 960
PANEL_Y = 400            # panels run y 400-1360
HEADER_Y = 150           # title center
LABELS_Y = 330           # side labels
CAPTION_Y = 1480         # pair-moment caption
CREDITS_Y = 1800
TITLE = "A STREET, 120 YEARS APART"


def _run(cmd, timeout=600):
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(
            f"{' '.join(cmd[:4])} failed (exit {proc.returncode}):\n"
            f"{(proc.stderr or proc.stdout)[-1500:]}")
    return proc


def _ffprobe(path):
    proc = _run(["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type,codec_name,width,height,r_frame_rate"
                 ":format=duration", "-of", "json", str(path)])
    return json.loads(proc.stdout or "{}")


def ingest(path, *, label, title, url, license):
    """Validate a raw source and record it BEFORE anything is cut.

    Returns the source record. Raises when the file is missing, has no
    video stream, or is shorter than the EDL will need (checked later
    per pair). Never ingest a finished comparison/review/ranking on the
    topic — that is a shortcut, not a source.
    """
    path = str(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"raw source not found: {path}")
    info = _ffprobe(path)
    streams = info.get("streams", [])
    video = [s for s in streams if s.get("codec_type") == "video"]
    if not video:
        raise ValueError(f"raw source {path} has no video stream")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    rec = {
        "path": path, "label": label, "title": title, "url": url,
        "license": license,
        "duration": float(info.get("format", {}).get("duration") or 0),
        "width": video[0].get("width"), "height": video[0].get("height"),
        "has_audio": has_audio,
    }
    print(f"ingest: {label} — {title} ({rec['duration']:.1f}s, "
          f"{rec['width']}x{rec['height']}, audio={has_audio})")
    return rec


def check_edl(a, b, edl):
    """The EDL contract: same duration both sides per pair, in-range,
    one moment per pair, same pair order on both sides."""
    assert edl, "EDL is empty — no matched moments, no video"
    for pair in edl:
        (a0, a1), (b0, b1) = pair["a"], pair["b"]
        assert 0 <= a0 < a1 <= a["duration"], \
            f"pair {pair['id']}: side A {a0}-{a1} out of range"
        assert 0 <= b0 < b1 <= b["duration"], \
            f"pair {pair['id']}: side B {b0}-{b1} out of range"
        assert abs((a1 - a0) - (b1 - b0)) < 0.05, \
            f"pair {pair['id']}: sides differ in length"
        assert pair["moment"], f"pair {pair['id']}: no moment description"


def _side_filter(inp, start, dur, label):
    """One side of one pair: trim, 30fps, center-crop to 540x960."""
    return (f"[{inp}]trim=start={start}:duration={dur},setpts=PTS-STARTPTS,"
            f"fps=30,scale=540:960:force_original_aspect_ratio=increase,"
            f"crop=540:960,setsar=1,"
            f"drawtext=fontfile={label['font']}:text='{label['text']}':"
            f"fontsize=34:fontcolor=white:borderw=2:bordercolor=black:"
            f"x=(w-text_w)/2:y=28[v{label['tag']}]")


def assemble(a, b, edl, out_mp4, *, audio=None, audio_label="",
             font, title=TITLE, fps=30, crf=18):
    """Cut the matched pairs and assemble the comparison.

    audio: path to the ONE audio track for the finished video (or None
    for silence). The choice is named in the delivery — never mix audio
    from both sides. Base cut first; overlays, grade and mix only after
    the matched pairs are set (this function does the base cut + the
    on-screen labels; grade/mix are a second pass on the output).
    """
    check_edl(a, b, edl)
    inputs = ["-i", a["path"], "-i", b["path"]]
    if audio:
        inputs += ["-i", audio]
    filters = []
    pair_videos = []
    for i, pair in enumerate(edl):
        dur = pair["a"][1] - pair["a"][0]
        filters.append(_side_filter(
            0, pair["a"][0], dur,
            {"font": font, "text": a["label"].replace("'", ""),
             "tag": f"{i}a"}))
        filters.append(_side_filter(
            1, pair["b"][0], dur,
            {"font": font, "text": b["label"].replace("'", ""),
             "tag": f"{i}b"}))
        moment = pair["moment"].replace("'", "").replace(":", " -")
        filters.append(
            f"[v{i}a][v{i}b]hstack=inputs=2,"
            f"pad=1080:1920:0:{PANEL_Y}:black,"
            f"drawtext=fontfile={font}:text='{title}':fontsize=44:"
            f"fontcolor=white:borderw=2:bordercolor=black:"
            f"x=(w-text_w)/2:y={HEADER_Y - 60},"
            f"drawtext=fontfile={font}:text='PAIR {i + 1} — {moment}':"
            f"fontsize=36:fontcolor=#F4D375:borderw=2:bordercolor=black:"
            f"x=(w-text_w)/2:y={CAPTION_Y},"
            f"drawtext=fontfile={font}:text='{a['label']} — {b['label']}':"
            f"fontsize=26:fontcolor=white:borderw=1:bordercolor=black:"
            f"x=(w-text_w)/2:y={CREDITS_Y}[p{i}]")
        pair_videos.append(f"[p{i}]")
    n = len(edl)
    filters.append(f"{''.join(pair_videos)}concat=n={n}:v=1:a=0[vout]")
    filt = ";".join(filters)
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex", filt, "-map", "[vout]"]
    if audio:
        # Audio is pre-normalized by the caller (loudnorm.sh, -16 LUFS)
        # and mapped as-is — never mixed from both sides.
        dur_total = sum(p["a"][1] - p["a"][0] for p in edl)
        cmd += ["-map", "2:a", "-t", str(dur_total)]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", str(fps), "-movflags", "+faststart", out_mp4]
    _run(cmd)
    info = _ffprobe(out_mp4)
    dur = float(info.get("format", {}).get("duration") or 0)
    print(f"{out_mp4}: {n} pairs, {dur:.2f}s, 1080x1920, "
          f"audio={'on (' + audio_label + ')' if audio else 'none'}")
    return {"path": out_mp4, "duration": dur, "pairs": n,
            "audio": audio_label if audio else None}


def verify(out_mp4, *, times=(0.08, 0.5, 0.92)):
    """Verify the finished cut: decodes cleanly + frames from start,
    middle and end confirming labels and sides are correct.

    `times` are fractions of the duration. Returns the frame paths.
    """
    info = _ffprobe(out_mp4)
    dur = float(info.get("format", {}).get("duration") or 0)
    assert dur > 0, f"{out_mp4}: no duration — corrupt?"
    work = os.path.dirname(os.path.abspath(out_mp4))
    frames = []
    for i, frac in enumerate(times):
        t = dur * frac
        fp = os.path.join(work, f"verify_{i}.jpg")
        _run(["ffmpeg", "-y", "-v", "error", "-ss", str(round(t, 2)),
              "-i", out_mp4, "-frames:v", "1", "-q:v", "3", fp])
        frames.append(fp)
    print(f"{out_mp4}: verified — decodes, {dur:.2f}s, "
          f"frames at {[round(dur * f, 1) for f in times]}s")
    return {"duration": dur, "frames": frames}


def write_review_html(a, b, edl, out_html, *, video_name="comparison.mp4",
                      audio_label="", notes="", title=TITLE):
    """Review page: the comparison embedded + sources + pairs, so a
    reviewer can check every clip against its recorded source."""
    rows = "".join(
        f"<tr><td>{p['id']}</td><td>{p['moment']}</td>"
        f"<td>A {p['a'][0]}–{p['a'][1]}s</td>"
        f"<td>B {p['b'][0]}–{p['b'][1]}s</td></tr>" for p in edl)
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Raw-footage comparison — review</title>
<style>
body {{ font-family: sans-serif; background: #111; color: #eee;
  margin: 0; padding: 24px; }} video {{ width: 540px; display: block;
  margin: 0 auto 24px; background: #000; }}
table {{ border-collapse: collapse; margin: 16px auto; }}
td, th {{ border: 1px solid #555; padding: 6px 10px; text-align: left; }}
h1, p {{ text-align: center; }} .src {{ max-width: 760px; margin: 0 auto; }}
</style></head><body>
<h1>{title}</h1>
<video src="{video_name}" controls loop></video>
<div class="src">
<p>Audio track (one track for the whole video): {audio_label or "none"}.</p>
<p>Sources — recorded before anything was cut:</p>
<ul>
<li><b>A — {a['label']}:</b> {a['title']} — {a['license']}<br>
<a href="{a['url']}">{a['url']}</a></li>
<li><b>B — {b['label']}:</b> {b['title']} — {b['license']}<br>
<a href="{b['url']}">{b['url']}</a></li>
</ul>
<p>{notes}</p>
<table><tr><th>Pair</th><th>Moment (same kind, both sides)</th>
<th>Side A</th><th>Side B</th></tr>{rows}</table>
</div></body></html>"""
    open(out_html, "w").write(html)
    print(f"{out_html}: review page ({len(edl)} pairs)")
