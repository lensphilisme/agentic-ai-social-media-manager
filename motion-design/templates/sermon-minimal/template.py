#!/usr/bin/env python3
"""sermon-minimal template engine.

Builds grammar-faithful minimalist law-sermon videos (see README.md):
near-black canvas, thin gold/white line-art, stroke draw-on with a leading
glow dot, word-timed karaoke captions, physics easing, ~50% stillness.

Usage:
    from template import Film
    film = Film(title="...", duration=39.0, words_json="words.json",
                assets_dir="../_shared", seed=7)
    film.caption("c1", 0, 4, "Look closely at anything great,", keywords=[])
    svg = film.m_dots_grid(n=24, ...)
    svg += film.m_circle(...)
    film.close_scene("s1", svg)
    film.fade("s1", 4.9, 5.3, 0)
    film.build("index.html")

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS (seeded here in Python).
"""
import json
import math
import random
from PIL import ImageFont

W, H = 1080, 1920
BG = "#0A0C0E"
GOLD = "#E9D189"
WHITE = "#FFFFFF"
DARK = "#3D3D3D"    # caption pre-speech
LIGHT = "#B8B8B8"   # caption spoken
DIM = "#787878"
DGOLD = "#F0E9C8"   # small-caps data labels
FS = 52             # caption font size, Poppins (measured from reference)
MAXW = 610          # max caption line width px
CAP_Y = 1440        # caption block center (75% of 1920)

EXPAND = {"1": "one", "%": "percent", "37": "thirty-seven"}


def _norm(w):
    w = w.lower().strip(".,!?;:'\"")
    return EXPAND.get(w, w)


def _sine_io(t):
    return -(math.cos(math.pi * t) - 1) / 2


def _p2out(t):
    return 1 - (1 - t) ** 2


def _p3io(t):
    return 4 * t ** 3 if t < .5 else 1 - ((-2 * t + 2) ** 3) / 2


def _poly(points):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def _arclen_sample(points, n):
    segs, total = [], 0.0
    for i in range(len(points) - 1):
        d = math.dist(points[i], points[i + 1])
        segs.append(d)
        total += d
    out, target, acc, j = [points[0]], total / (n - 1), 0.0, 0
    for i in range(1, n):
        want = i * target
        while j < len(segs) - 1 and acc + segs[j] < want:
            acc += segs[j]
            j += 1
        t = (want - acc) / segs[j] if segs[j] else 0
        a, b = points[j], points[j + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


class Film:
    def __init__(self, title, duration, words_json, assets_dir="../_shared", seed=7):
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        random.seed(seed)
        self.words = json.load(open(words_json))
        self._js = []
        self._html = []
        self._caps = []   # (cid, a, b, wlist, kws)
        self._font = ImageFont.truetype(f"{assets_dir}/Poppins-Regular.ttf", FS)

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def glow_dot(self, x, y, r=4.5, core="#FFF8E7", halo=GOLD, gid=None, op=1.0):
        g = (f'<g opacity="{op}"' + (f' id="{gid}"' if gid else '') +
             f' transform="translate({x:.1f} {y:.1f})">')
        g += f'<circle r="{r*3.6:.1f}" fill="{halo}" opacity="0.16"/>'
        g += f'<circle r="{r*2.0:.1f}" fill="{halo}" opacity="0.32"/>'
        g += f'<circle r="{r:.1f}" fill="{core}"/></g>'
        return g

    def label(self, lid, x, y, text):
        return (f'<text id="{lid}" x="{x}" y="{y}" text-anchor="middle" '
                f'class="lbl" opacity="0">{self.esc(text)}</text>')

    def show(self, lid, at, dur=0.6):
        self.js(f'tl.to("#{lid}", {{opacity: 1, duration: {dur}}}, {at});')

    def draw_on(self, path_id, dot_id, pts, t0, dur, ease=_sine_io,
                keep_tip=False, trail=0):
        """Stroke draw-on (pathLength=1 dashoffset 1->0) + glow dot riding the
        tip. Dot positions baked per-frame -> seek-safe, no MotionPathPlugin.
        The STROKE is also baked as per-frame tl.set steps: a tl.to tween on
        strokeDashoffset does not interpolate reliably under HyperFrames
        seek capture (verified: stroke stays hidden then pops in mid-tween).
        Baked values are linear in i (same look as the old ease:"none");
        the dot rides ease() as before."""
        n = max(8, int(dur * 30))
        samp = _arclen_sample(pts, 400)
        frames = []
        for i in range(n):
            p = ease(i / (n - 1))
            idx = p * (len(samp) - 1)
            i0, i1 = int(idx), min(int(idx) + 1, len(samp) - 1)
            f = idx - i0
            a, b = samp[i0], samp[i1]
            frames.append((t0 + i / 30.0, a[0] + (b[0] - a[0]) * f,
                           a[1] + (b[1] - a[1]) * f))
        for i in range(n):  # seek-safe baked stroke (no tween)
            # NOTE: must use attr: strokeDashoffset as a CSS property does
            # not interpolate under seek (unitless values are invalid CSS and
            # get ignored); the attribute stays in pathLength units, exactly
            # like the initial stroke-dashoffset="1" that hides the path.
            t = t0 + i / 30.0
            self.js(f'tl.set("#{path_id}", {{attr: {{"stroke-dashoffset": '
                    f'{1 - i / (n - 1):.4f}}}}}, {t:.3f});')
        self.js(f'tl.set("#{dot_id}", {{opacity: 1}}, {t0});')
        for t, x, y in frames:
            self.js(f'tl.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, {t:.3f});')
        if keep_tip:
            x, y = frames[-1][1], frames[-1][2]
            self.js(f'tl.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, '
                    f'{t0+dur:.3f});')
        else:
            self.js(f'tl.to("#{dot_id}", {{opacity: 0, duration: 0.3}}, '
                    f'{t0+dur-0.05:.3f});')
        for k in range(1, trail + 1):
            tid = f"{dot_id}t{k}"
            op = [0.5, 0.4, 0.32, 0.25, 0.2, 0.15, 0.1, 0.07][min(k - 1, 7)]
            self.js(f'tl.set("#{tid}", {{opacity: {op}}}, {t0});')
            for i in range(k, n):
                t, x, y = frames[i-k][0] + k/30.0, frames[i-k][1], frames[i-k][2]
                if t <= t0 + dur + 0.01:
                    self.js(f'tl.set("#{tid}", {{x: {x:.1f}, y: {y:.1f}}}, '
                            f'{t:.3f});')
            self.js(f'tl.to("#{tid}", {{opacity: 0, duration: 0.25}}, '
                    f'{t0+dur-0.05:.3f});')
        return frames[-1][1], frames[-1][2]

    # ---------- scenes ----------
    def close_scene(self, sid, inner_svg):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner_svg}</svg></div>')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    def caption(self, cid, a, b, text, keywords=()):
        wlist = text.split()
        assert (b - a + 1) == len(wlist), \
            f"{cid}: whisper range {b-a+1} != {len(wlist)} words"
        self._caps.append((cid, a, b, wlist, tuple(keywords)))

    # ---------- captions / karaoke ----------
    def _break_lines(self, wlist):
        lines, cur, cw = [], [], 0.0
        for wtxt in wlist:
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
        while len(lines) > 1 and len(lines[-1]) <= 2 \
                and len(" ".join(lines[-1])) < 12:
            w = lines[-2].pop()
            lines[-1].insert(0, w)
            if not lines[-2]:
                lines.pop(-2)
                break
        assert len(lines) <= 3, f"caption needs {len(lines)} lines: {wlist}"
        return [" ".join(l) for l in lines]

    def _karaoke(self):
        # verify 1:1 word alignment with whisper timings
        dw = []
        for cid, a, b, wlist, kws in self._caps:
            dw += wlist
        assert len(dw) == len(self.words), \
            f"display {len(dw)} != whisper {len(self.words)}"
        for i, (d, w) in enumerate(zip(dw, self.words)):
            assert _norm(d) == _norm(w["w"]), \
                f"word {i}: display '{d}' vs whisper '{w['w']}'"
        spans = []
        for (cid, a, b, wlist, kws) in self._caps:
            nkw = set(_norm(k) for k in kws)
            html_lines, wi = [], a
            for ln in self._break_lines(wlist):
                parts = []
                for wtxt in ln.split():
                    parts.append(f'<span id="w{wi}">{self.esc(wtxt)}</span>')
                    wi += 1
                html_lines.append(" ".join(parts))
            self._html.append(
                f'<div class="cap" id="{cid}" style="opacity:0">'
                f'{"<br>".join(html_lines)}</div>')
            tin = max(0, self.words[a]["s"] - 0.35)
            tout = self.words[b]["e"] + 0.15
            spans.append([cid, tin, tout, a, b, nkw])
        # contiguous captions: old fully gone <=0.2s after the new arrives
        for i in range(len(spans) - 1):
            if spans[i][2] > spans[i+1][1] + 0.15:
                spans[i][2] = spans[i+1][1] + 0.15
        for (cid, tin, tout, a, b, nkw) in spans:
            self.js(f'tl.to("#{cid}", {{opacity: 1, duration: 0.3}}, '
                    f'{tin:.2f});')
            for wi in range(a, b + 1):  # keywords bold+dark pre-ignition
                if _norm(dw[wi]) in nkw:
                    self.js(f'tl.set("#w{wi}", {{fontWeight: "700"}}, '
                            f'{tin:.2f});')
            # fade-out STARTS at tout-duration (never ghost over the next)
            self.js(f'tl.to("#{cid}", {{opacity: 0, duration: 0.2}}, '
                    f'{tout-0.2:.2f});')
            for wi in range(a, b + 1):
                s = self.words[wi]["s"]
                if _norm(dw[wi]) in nkw:
                    self.js(f'tl.set("#w{wi}", {{color: "{WHITE}"}}, '
                            f'{s:.2f});')
                else:
                    self.js(f'tl.set("#w{wi}", {{color: "{WHITE}"}}, '
                            f'{s:.2f});')
                    self.js(f'tl.set("#w{wi}", {{color: "{LIGHT}"}}, '
                            f'{s+0.12:.2f});')

    def build(self, out_html):
        self._karaoke()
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
  text-align: center; font-family: Poppins, sans-serif; font-size: {FS}px; line-height: 1.32;
  color: {DARK}; font-weight: 400; }}
.cap span {{ font-weight: 400; }}
.lbl {{ font-family: Poppins, sans-serif; font-size: 26px; letter-spacing: 8px; fill: {DGOLD}; font-weight: 400; }}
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
        print(f"{out_html}: {len(self._js)} timeline statements, "
              f"{len(self._caps)} captions")
