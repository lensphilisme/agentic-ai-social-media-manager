#!/usr/bin/env python3
"""route-3d template engine — the journey film.

Grammar: dark stylized map -> origin pin drops with a pulse -> route draws
itself along streets (seek-safe dashoffset bake, glowing dot leads) ->
destination pin drops -> ETA/distance card slides up. Camera: slow drift
following the route head.

1080x1920, 30fps, HyperFrames + GSAP. All motion is declarative and
seek-safe: initial hidden states are baked at creation, no onUpdate, no
tl.call for visual state, deterministic randomness only (seeded here).

The visual vocabulary lives in motifs.py (importable, stackable); this
engine provides the map layer, the camera, the card scaffold, and the
film protocol (js/esc/cam/ui) that the motif emitters need.

Usage:
    from template import RouteFilm
    film = RouteFilm(title="home to the gym", duration=14.0,
                     map_png="assets/map-dark.png")
    film.map_layer()
    film.fade_in_map(0.0, 1.2)
    film.route("r1", pts, t0=2.2, dur=7.4)
    film.pin("p1", x, y, color=GOLD, t0=0.8, chip_text="HOME")
    film.pin("p2", x2, y2, color=CYAN, t0=9.8, chip_text="THE GYM")
    film.camera([(0, tx, ty, s), (2.2, ...), ...])
    film.eta_card("c1", "HOME \u2192 THE GYM", "1.4", "MILES", "6", "MIN ETA",
                  t0=10.6)
    film.attribution()
    film.build("index.html")

The map PNG is baked at build time (assets/build_map.py) — never hotlink
tiles at render time.
"""
import random

import motifs
from motifs import GOLD, CYAN  # re-exported for scripts

W, H = 1080, 1920
BG = "#07090C"


class RouteFilm:
    def __init__(self, title, duration, map_png="assets/map-dark.png",
                 assets_dir="../_shared", seed=7):
        self.title = title
        self.duration = duration
        self.map_png = map_png
        self.assets_dir = assets_dir
        random.seed(seed)
        self._js = []
        self._html = []       # screen-space layers (outside camera)
        self._cam_html = []   # camera-group layers (map, route, pins)
        self._has_map = False

    # ---------- film protocol (what stacked motifs need) ----------
    def js(self, s):
        self._js.append(s)

    def cam(self, svg):
        self._cam_html.append(svg)

    def ui(self, svg):
        self._html.append(svg)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def glow_dot(self, x, y, r=6.0, core="#FFFFFF", halo=CYAN, gid=None,
                 op=0.0):
        return motifs.dot_svg(x, y, r, core, halo, gid, op)

    # ---------- layers ----------
    def map_layer(self):
        """Dark map image inside the camera group. Fades in from black."""
        self._has_map = True
        self.cam(f'<g id="mapfade" opacity="0">'
                 f'<image href="{self.map_png}" x="0" y="0" width="{W}" '
                 f'height="{H}"/></g>')

    def fade_in_map(self, t0=0.0, dur=1.2):
        self.js(f'tl.to("#mapfade", {{opacity: 1, duration: {dur}, '
                f'ease: "sine.inOut"}}, {t0});')

    # ---------- motif wrappers (delegate to motifs.py) ----------
    def route(self, rid, pts, t0, dur, color=CYAN, smooth=True):
        return motifs.emit_route(self, rid, pts, t0, dur, color=color,
                                 smooth=smooth)

    def pin(self, pid, x, y, color, t0, chip_text, **kw):
        motifs.emit_pin(self, pid, x, y, color, t0, chip_text, **kw)

    def pulse(self, gid, x, y, color, t0, **kw):
        motifs.emit_pulse(self, gid, x, y, color, t0, **kw)

    def chip(self, cid, x, y, text, color, t0, **kw):
        motifs.emit_chip(self, cid, x, y, text, color, t0, **kw)

    def waypoint_dot(self, gid, x, y, color, t0, label=None):
        self.cam(
            f'<g id="{gid}" opacity="0" transform="translate({x:.1f} {y:.1f})">'
            f'<circle r="16" fill="{color}" opacity="0.25"/>'
            f'<circle r="8" fill="{color}"/>'
            f'<circle r="8" fill="#FFFFFF" opacity="0.9"/></g>')
        self.js(f'tl.to("#{gid}", {{opacity: 1, duration: 0.3}}, {t0});')
        if label:
            self.chip(f"{gid}c", x, y + 46, label, color, t0 + 0.1, fs=24)

    def eta_card(self, cid, title, dist, dist_unit, eta, eta_unit, t0,
                 **kw):
        motifs.emit_eta_card(self, cid, title, dist, dist_unit, eta,
                             eta_unit, t0, **kw)

    # ---------- camera / chrome ----------
    def camera(self, keys):
        """keys: [(t, tx, ty, scale), ...] absolute camera-group transforms,
        tweened with sine.inOut. (No pre-existing transform on #cam, so
        GSAP x/y are absolute — never deltas.)"""
        (t0, x0, y0, s0) = keys[0]
        self.js(f'tl.set("#cam", {{x: {x0:.1f}, y: {y0:.1f}, scale: {s0:.4f}, '
                f'svgOrigin: "540 960"}});')
        for (t1, x1, y1, s1), (t2, x2, y2, s2) in zip(keys, keys[1:]):
            self.js(f'tl.to("#cam", {{x: {x2:.1f}, y: {y2:.1f}, '
                    f'scale: {s2:.4f}, duration: {t2 - t1:.2f}, '
                    f'ease: "sine.inOut", svgOrigin: "540 960"}}, {t1});')

    def attribution(self):
        self.ui(
            f'<text x="1052" y="1888" text-anchor="end" '
            f'style="font-family:Poppins,sans-serif;font-size:20px;'
            f'fill:#5A636E" opacity="0.8">'
            f'\u00a9 OpenStreetMap contributors</text>')

    def fade_out(self, t0, t1):
        self.js(f'tl.to("#stage", {{opacity: 0, duration: {t1 - t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    def build(self, out_html):
        assert self._has_map, "call map_layer() before build()"
        self.js(f'tl.set("#stage", {{opacity: 1}}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        cam = "\n".join(self._cam_html)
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
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
<div class="scene" id="camscene"><svg width="1080" height="1920" viewBox="0 0 1080 1920"><g id="cam">{cam}</g></svg></div>
<div class="scene" id="uispace"><svg width="1080" height="1920" viewBox="0 0 1080 1920">{body}</svg></div>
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
