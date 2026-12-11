#!/usr/bin/env python3
"""mono-line template engine.

Builds quiet poetic line-art videos (see README.md): near-black canvas
(#060809), thin white strokes (2-4px), one drawing per scene, each drawing
IS the metaphor for one poetic line. One small caption per scene fades in
after the drawing completes. Slow pacing, ~60% stillness.

The star is the draw-on: stroke-dashoffset driven through the ATTRIBUTE
via per-frame tl.set steps ({attr:{"stroke-dashoffset": v}}), never the CSS
property (CSS dashoffset does not interpolate under HyperFrames seek
capture -- verified). Initial hidden state (stroke-dashoffset=1 with
pathLength=1) is baked as an attribute at creation. A small leading dot
rides the tip, decelerating into rest (sine.inOut).

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS (seeded RNG passed to
motifs). No live SVG filters. No watermark.

The visual vocabulary lives in motifs.py as pure, importable, side-effect-
free functions (see its STACKING CONTRACT) -- this Film is a thin
scene/caption/timeline shell around them.

Usage:
    from template import Film
    film = Film(title="the quiet between stars", duration=20.0,
                assets_dir="../_shared", seed=7)
    svg = film.m_orbit("a", 540, 780, rx=300, ry=210, t0=1.2, dur=2.0,
                       dot_at=0.3)
    film.close_scene("s1", svg)
    film.fade("s1", 0.0, 0.4, 1)
    film.caption("c1", "everything begins with a point", at=3.2, dur=1.6)
    film.fade("s1", 4.6, 5.0, 0)
    film.build("index.html")
"""
import random
from PIL import ImageFont
import motifs as _m

W, H = 1080, 1920
BG = _m.BG
WHITE = _m.WHITE
LINE = _m.LINE
LIGHT = _m.LIGHT
DIM = _m.DIM
FS = 40              # caption font size, Poppins
MAXW = 760           # max caption line width px
CAP_Y = 1460         # caption center (lower third, clear of motifs)


class Film:
    def __init__(self, title, duration, assets_dir="../_shared", seed=7):
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        self._rng = random.Random(seed)   # deterministic layouts
        self._js = []
        self._html = []
        self._font = ImageFont.truetype(f"{assets_dir}/Poppins-Regular.ttf",
                                        FS)

    # ---------- low-level ----------
    def js(self, s):
        for ln in s.splitlines():
            self._js.append(ln)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ----- seek-safe draw primitives (thin wrappers over motifs.py) -----
    def lead_dot(self, gid, r=3.0, halo_r=9.0, op=0):
        return _m.lead_dot_svg(gid, r=r, halo_r=halo_r, op=op)

    def draw_poly(self, path_id, pts, t0, dur):
        self.js(_m.draw_poly_js(path_id, pts, t0, dur))

    def dot_ride(self, dot_id, frames, fade_at_end=0.35):
        self.js(_m.dot_ride_js(dot_id, frames, fade_at_end=fade_at_end))

    def draw_on(self, path_id, dot_id, pts, t0, dur, ease=_m.sine_io,
                keep_tip=False):
        js, x, y = _m.draw_on_js(path_id, dot_id, pts, t0, dur, ease=ease,
                                 keep_tip=keep_tip)
        self.js(js)
        return x, y

    # ----- motif builders (vocabulary lives in motifs.py) -----
    def m_dot(self, p, x, y, t_appear, r=4.0, dur=0.8, fade_op=1.0):
        svg, js = _m.dot(p, x, y, t_appear, r=r, dur=dur, fade_op=fade_op)
        self.js(js)
        return svg

    def m_orbit(self, p, cx, cy, rx, ry, t0, dur, sw=2.5, dot_r=5.0,
                dot_at=None, keep_tip=True):
        svg, js = _m.orbit(p, cx, cy, rx, ry, t0, dur, dot_at=dot_at, sw=sw,
                           dot_r=dot_r, keep_tip=keep_tip)
        self.js(js)
        return svg

    def m_constellation(self, p, stars, order, t_stars, star_gap=0.16,
                        t0=6.6, seg_dur=0.5, overlap=0.18, sw=2.0,
                        star_r=3.5):
        svg, js = _m.constellation(p, stars, order, t_stars,
                                   star_gap=star_gap, t0=t0, seg_dur=seg_dur,
                                   overlap=overlap, sw=sw, star_r=star_r)
        self.js(js)
        return svg

    def m_wave(self, p, x0, x1, y, amp, waves, t0, dur, sw=2.5, points=240):
        svg, js = _m.wave(p, x0, x1, y, amp, waves, t0, dur, sw=sw,
                          points=points)
        self.js(js)
        return svg

    def m_grid(self, p, x0, x1, y0, y1, cols, rows, t0, dur, sw=1.5,
               opacity=0.4):
        svg, js = _m.grid(p, x0, x1, y0, y1, cols, rows, t0, dur, sw=sw,
                          opacity=opacity)
        self.js(js)
        return svg

    def m_particles(self, p, n, x_range, y_range, t_appear, drift=40.0,
                    drift_dur=8.0, r=2.5, opacity=0.5):
        svg, js = _m.particles(p, n, x_range, y_range, t_appear, drift=drift,
                               drift_dur=drift_dur, r=r, opacity=opacity,
                               rng=self._rng)
        self.js(js)
        return svg

    def m_circle(self, p, cx, cy, r, t0, dur, sw=3.0, converge=None):
        svg, js = _m.circle(p, cx, cy, r, t0, dur, sw=sw, converge=converge,
                            rng=self._rng)
        self.js(js)
        return svg

    # ---------- scenes ----------
    def close_scene(self, sid, inner_svg):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner_svg}</svg></div>')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    # ---------- captions (quiet, one per scene) ----------
    def _break_lines(self, text):
        words, lines, cur, cw = text.split(), [], [], 0.0
        for wtxt in words:
            ww = self._font.getlength(wtxt)
            sp = self._font.getlength(" ") if cur else 0
            if cur and cw + sp + ww > MAXW:
                lines.append(cur)
                cur, cw = [wtxt], ww
            else:
                cur.append(wtxt)
                cw += sp + ww
        if cur:
            lines.append(cur)
        assert len(lines) <= 3, f"caption too long: {text}"
        return [" ".join(l) for l in lines]

    def caption(self, cid, text, at, dur):
        """One small quiet caption. Fades in (1.0s, slow) at `at` -- call
        with `at` AFTER the scene's drawing completes. Fades out in the
        last 0.8s of `dur`."""
        lines = self._break_lines(text)
        self._html.append(
            f'<div class="cap" id="{cid}" style="opacity:0">'
            f'{"<br>".join(self.esc(l) for l in lines)}</div>')
        self.js(f'tl.to("#{cid}", {{opacity: 1, duration: 1.0, '
                f'ease: "sine.inOut"}}, {at:.2f});')
        self.js(f'tl.to("#{cid}", {{opacity: 0, duration: 0.8, '
                f'ease: "sine.inOut"}}, {at+dur-0.8:.2f});')

    # ---------- build ----------
    def build(self, out_html):
        self.js(f'tl.to("#stage", {{opacity: 1, duration: 0.01}}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: {BG}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {BG}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
.cap {{ position: absolute; left: 0; width: 1080px; top: {CAP_Y}px; transform: translateY(-50%);
  text-align: center; font-family: Poppins, sans-serif; font-size: {FS}px; line-height: 1.5;
  color: {LIGHT}; font-weight: 400; letter-spacing: 1px; }}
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
