#!/usr/bin/env python3
"""paint-mv template engine.

Hand-painted watercolor music video, adapted from the paint-mv skill
(motion-design/skills/paint-mv/SKILL.md) to the HyperFrames+GSAP render
family — see README.md for what transfers and what does not.

The look, fixed: watercolor + ink line on paper, "boiling" lines
re-seeded 12 times per second, a karaoke bar under the lyrics,
brush-wipe transitions. One shot per lyric line, one set per chapter,
one color arc per chapter, the same frame opening and closing the video
(the twist is what changed between the two showings).

Seek-safety (HyperFrames captures by seeking): every initial hidden
state is baked as an attribute at creation; ink draw-ons and the karaoke
bar are precomputed ``tl.set`` attribute steps (no ``onUpdate``, no
``tl.call`` for visual state, no ``Math.random`` in JS — all jitter is
seeded Python-side); fades/zooms are plain GSAP tweens.

Usage:
    from template import Film
    film = Film("Paper Boats", 24.0, bpm=100, first_beat=0.5, seed=7)
    film.chapter("ch1", paper="#F3E6C8", t_in=0.0, t_out=12.0,
                 washes=[(540, 700, 380, 260, "#7A9BB5")])
    film.shot("s1", "We folded paper boats at dawn",
              t0=0.5, t1=6.0, draw=[(200, 900), (540, 700), (880, 900)],
              wash=(540, 800, 300, 200, "#7A9BB5"))
    film.wipe(12.0)
    film.build("index.html")
"""
import math
import random

W, H = 1080, 1920

PAPER_DEFAULT = "#F3E6C8"   # warm paper
INK = "#2E2620"             # ink line + lyric text
BAR_TRACK = "#D8C9A8"       # karaoke bar track
BAR_FILL = "#C96F4A"        # karaoke bar fill (terracotta)
LYRIC_FS = 54
BOIL_HZ = 12                # boiling re-seed rate (skill: 12/s)
BOIL_PX = 1.6               # boiling jitter amplitude, px
BOIL_DEG = 0.5              # boiling jitter amplitude, degrees
DRAW_STEPS = 30             # dashoffset steps per ink draw
BAR_STEPS = 40              # karaoke-bar fill steps per lyric line
FADE = 0.6                  # scene crossfade


def _smooth_closed_path(pts):
    """Closed Catmull-Rom -> cubic Bezier path through pts."""
    n = len(pts)
    d = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        d.append(f"C {c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} "
                 f"{p2[0]:.1f} {p2[1]:.1f}")
    return "".join(d) + " Z"


def _blob_path(rng, cx, cy, rx, ry):
    """One irregular watercolor wash blob (seeded, deterministic)."""
    pts = []
    for i in range(12):
        a = 2 * math.pi * i / 12
        jit = 1.0 + rng.uniform(-0.28, 0.28)
        pts.append((cx + math.cos(a) * rx * jit,
                    cy + math.sin(a) * ry * jit))
    return _smooth_closed_path(pts)


def _ease_io(t):
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _polyline_path(pts):
    return ("M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts))


def _sample_polyline(pts, n):
    """n+1 evenly spaced points along a polyline."""
    segs = []
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append(ln)
        total += ln
    out = []
    for i in range(n + 1):
        d = total * i / n
        for (a, b), ln in zip(zip(pts, pts[1:]), segs):
            if d <= ln or b == pts[-1]:
                t = 0.0 if ln == 0 else d / ln
                out.append((a[0] + (b[0] - a[0]) * t,
                            a[1] + (b[1] - a[1]) * t))
                break
            d -= ln
    return out


class Film:
    def __init__(self, title, duration, bpm=100, first_beat=0.5, seed=7):
        self.title = title
        self.duration = duration
        self.bpm = bpm
        self.first_beat = first_beat
        self._rng = random.Random(seed)
        self._js = []
        self._html = []
        self._paper = PAPER_DEFAULT

    # ---------- low-level ----------
    def js(self, s):
        for ln in s.splitlines():
            self._js.append(ln)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def beat_times(self, t0, t1):
        """Beat boundaries inside [t0, t1] from the beat grid."""
        step = 60.0 / self.bpm
        beats = []
        t = self.first_beat
        while t < t0:
            t += step
        while t <= t1:
            beats.append(round(t, 3))
            t += step
        return beats

    # ---------- paper + washes ----------
    def _speckles(self, gid):
        """Faint paper fibre speckles (static, seeded — no animation)."""
        out = []
        for _ in range(48):
            x = self._rng.uniform(40, 1040)
            y = self._rng.uniform(40, 1880)
            r = self._rng.uniform(1.0, 2.6)
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r:.1f}" '
                       f'fill="#8A7B5C" opacity="0.05"/>')
        return "".join(out)

    def _wash(self, gid, cx, cy, rx, ry, color, opacity=0.38):
        """One watercolor wash: 2 layered blobs, same hue, offset seeds."""
        p1 = _blob_path(self._rng, cx, cy, rx, ry)
        p2 = _blob_path(self._rng, cx + self._rng.uniform(-30, 30),
                        cy + self._rng.uniform(-20, 20),
                        rx * 0.82, ry * 0.82)
        return (f'<path d="{p1}" fill="{color}" opacity="{opacity}"/>'
                f'<path d="{p2}" fill="{color}" opacity="{opacity * 0.7}"/>')

    def chapter(self, cid, paper, t_in, t_out, washes=()):
        """One chapter = one set + one paper color + one color arc.

        washes: [(cx, cy, rx, ry, color), ...] — large background washes
        that set the chapter's palette. The chapter is a full-frame scene
        that crossfades in at t_in and out at t_out.
        """
        if not self._html:
            self._paper = paper
        inner = (f'<rect width="1080" height="1920" fill="{paper}"/>'
                 + self._speckles(cid)
                 + "".join(self._wash(f"{cid}w{i}", *w)
                           for i, w in enumerate(washes)))
        self._html.append(
            f'<div class="scene" id="{cid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner}</svg></div>')
        self.js(f'tl.to("#{cid}", {{opacity: 1, duration: {FADE}}}, {t_in});')
        self.js(f'tl.to("#{cid}", {{opacity: 0, duration: {FADE}}}, '
                f'{t_out - FADE:.2f});')

    # ---------- shots: one per lyric line ----------
    def shot(self, sid, line, t0, t1, draw, wash, keyword=None,
             lyric_y=1560):
        """One lyric line = one shot.

        draw: polyline points for the ink-line drawing (the shot's image,
        drawn live on the beat grid). wash: (cx, cy, rx, ry, color) — the
        shot's own watercolor wash. The lyric line sits above a karaoke
        bar that fills across the line's sung time; `keyword` (if given)
        is set in the bar-fill color.
        """
        assert t1 > t0, f"{sid}: empty shot"
        gid = f"{sid}g"
        inner = self._wash(gid, *wash)
        # ink drawing: baked dashoffset steps, leading dot rides the tip
        d = _polyline_path(draw)
        inner += (f'<g id="{gid}">'
                  f'<path id="{sid}ink" d="{d}" fill="none" stroke="{INK}" '
                  f'stroke-width="5" stroke-linecap="round" '
                  f'pathLength="1" stroke-dasharray="1" '
                  f'stroke-dashoffset="1"/>'
                  f'<circle id="{sid}dot" cx="{draw[0][0]:.0f}" '
                  f'cy="{draw[0][1]:.0f}" r="7" fill="{INK}" opacity="0"/>'
                  f'</g>')
        # lyric + karaoke bar (bar fills by baked width steps)
        words = line.split()
        if keyword:
            kw = keyword.strip(".,!?")
            shown = " ".join(
                f'<tspan fill="{BAR_FILL}">{self.esc(w)}</tspan>'
                if w.strip(".,!?") == kw else self.esc(w) for w in words)
        else:
            shown = self.esc(line)
        bar_y = lyric_y + 78
        inner += (f'<text x="540" y="{lyric_y}" text-anchor="middle" '
                  f'font-family="Poppins, sans-serif" font-size="{LYRIC_FS}" '
                  f'fill="{INK}">{shown}</text>'
                  f'<rect x="140" y="{bar_y}" width="800" height="10" rx="5" '
                  f'fill="{BAR_TRACK}"/>'
                  f'<rect id="{sid}bar" x="140" y="{bar_y}" width="0" '
                  f'height="10" rx="5" fill="{BAR_FILL}"/>')
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner}</svg></div>')
        self.js(f'tl.to("#{sid}", {{opacity: 1, duration: {FADE}}}, {t0});')
        self.js(f'tl.to("#{sid}", {{opacity: 0, duration: {FADE}}}, '
                f'{t1 - FADE:.2f});')
        # ink draw-on: dashoffset 1 -> 0 in DRAW_STEPS baked sets, with
        # the leading dot riding sampled points on the same steps.
        dur = (t1 - t0) * 0.55
        pts = _sample_polyline(draw, DRAW_STEPS)
        self.js(f'tl.set("#{sid}dot", {{attr: {{opacity: 1}}}}, {t0:.2f});')
        for i in range(DRAW_STEPS + 1):
            t = t0 + dur * i / DRAW_STEPS
            off = 1.0 - _ease_io(i / DRAW_STEPS)
            x, y = pts[i]
            self.js(f'tl.set("#{sid}ink", {{attr: '
                    f'{{"stroke-dashoffset": {off:.4f}}}}}, {t:.3f});')
            self.js(f'tl.set("#{sid}dot", {{attr: {{cx: {x:.1f}, '
                    f'cy: {y:.1f}}}}}, {t:.3f});')
        self.js(f'tl.set("#{sid}dot", {{attr: {{opacity: 0}}}}, '
                f'{t0 + dur:.2f});')
        # boiling: re-seed the drawing group's tiny offset 12x/second
        # while the shot is on screen (the hand-drawn wobble).
        boil_end = t1 - FADE
        n_boil = int((boil_end - t0) * BOIL_HZ)
        for i in range(n_boil + 1):
            t = t0 + i / BOIL_HZ
            dx = self._rng.uniform(-BOIL_PX, BOIL_PX)
            dy = self._rng.uniform(-BOIL_PX, BOIL_PX)
            rot = self._rng.uniform(-BOIL_DEG, BOIL_DEG)
            self.js(f'tl.set("#{gid}", {{x: {dx:.2f}, y: {dy:.2f}, '
                    f'rotation: {rot:.2f}, svgOrigin: "540 960"}}, {t:.3f});')
        # karaoke bar: baked width steps across the lyric's sung time.
        for i in range(BAR_STEPS + 1):
            t = t0 + (t1 - t0) * i / BAR_STEPS
            w = 800.0 * i / BAR_STEPS
            self.js(f'tl.set("#{sid}bar", {{attr: {{width: {w:.1f}}}}}, '
                    f'{t:.3f});')

    # ---------- brush-wipe transition ----------
    def wipe(self, t, color=INK, dur=0.55):
        """A brush-stroke wipe sweeping left -> right at time t.

        A jagged brush shape (seeded edge) crosses the frame; the next
        chapter/scene fades in underneath it. The wipe itself is a plain
        x tween on a pre-built shape — seek-safe.
        """
        top, bot = [], []
        for i in range(13):
            x = i * 100
            top.append((x, 880 + self._rng.uniform(-70, 70)))
            bot.append((x, 1060 + self._rng.uniform(-70, 70)))
        pts = top + list(reversed(bot))
        d = _smooth_closed_path(pts)
        wid = f"wipe{len(self._html)}"
        self._html.append(
            f'<div class="scene" id="{wid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'<g transform="translate(-1400 0)">'
            f'<path id="{wid}p" d="{d}" fill="{color}" opacity="0.92"/>'
            f'</g></svg></div>')
        self.js(f'tl.set("#{wid}", {{opacity: 1}}, {t:.2f});')
        self.js(f'tl.to("#{wid}p", {{x: 2600, duration: {dur}, '
                f'ease: "power2.inOut"}}, {t:.2f});')
        self.js(f'tl.set("#{wid}", {{opacity: 0}}, {t + dur:.2f});')

    # ---------- build ----------
    def build(self, out_html):
        self.js('tl.to("#stage", {opacity: 1, duration: 0.01}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: {self._paper}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {self._paper}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
{body}
</div>
<script src="gsap.min.js"></script>
<script>
const tl = gsap.timeline();
{timeline}
window.__timelines = {{main: tl}};
</script>
</body></html>"""
        open(out_html, "w").write(html)
        print(f"{out_html}: {len(self._js)} timeline statements")
