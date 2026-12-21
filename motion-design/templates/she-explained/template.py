#!/usr/bin/env python3
"""she.explained template engine.

Builds grammar-faithful neon-anatomy explainer videos (see README.md and
../../she-explained-study/GRAMMAR.md): deep maroon-black canvas, drifting
pink bokeh, glowing pink HER vs periwinkle HIM neon line-art, gold stat
badges, phrase-chunk captions at the TOP of frame (never karaoke), ~3.5s
hard-cut scenes on an independent clock from caption changes.

Usage:
    from template import Film
    film = Film(title="...", duration=46.0, words_json="words.json",
                assets_dir=".", seed=7)
    film.caption("c1", 0, 3, "Why can she smell", keyword="smell")
    svg = film.m_her_him_duet("a", t_in=0.1)
    film.close_scene("s1", svg)
    film.cut("s1", 0.0, 1); film.cut("s1", 4.4, 0)
    film.build("index.html")

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS (seeded here in Python).
Glow is baked as layered strokes at build time -- NO live SVG filters.
"""
import json
import math
import random
from PIL import ImageFont

W, H = 1080, 1920
BG = "#14070E"
PINK_CORE = "#FF97C0"   # HER neon line-art core, hero objects
PINK_HALO = "#CA6688"   # glow halo around pink (bloom)
BLUE_CORE = "#A9BBE5"   # HIM neon line-art, "his" side of duets
BLUE_HALO = "#7E8FC4"   # glow halo around blue
GOLD = "#F9BB0F"        # badges, pills, micro-labels, thesis accents only
CAP_DIM = "#8E7F88"     # caption carrier words (dim lavender-gray)
WHITE = "#FFFFFF"       # caption keyword, bold
BOKEH = "#5A2438"       # background blobs @ low alpha
XRED = "#E85D75"        # negation cross strokes (red-pink)

CAP_FS = 72             # caption font size, Inter (measured from reference)
MAXW = 860              # max caption line width px
CAP_TOP = 236           # caption block top (zone y240-420)
HERO_TOP, HERO_BOT = 500, 1500   # hero scene zone; nothing below y1500
CAPTION_SAFE_TOP = 420  # motifs stay clear of y240-420

EXPAND = {}


def _norm(w):
    return w.lower().strip(".,!?;:'\"")


def _sine_io(t):
    return -(math.cos(math.pi * t) - 1) / 2


def _p2out(t):
    return 1 - (1 - t) ** 2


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
    def __init__(self, title, duration, words_json, assets_dir=".", seed=7):
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        self.seed = seed
        random.seed(seed)
        self.words = json.load(open(words_json))
        self._js = []
        self._html = []
        self._caps = []   # (cid, a, b, text, keyword)
        self._freg = ImageFont.truetype(
            f"{assets_dir}/Inter-Regular.ttf", CAP_FS)
        self._fbold = ImageFont.truetype(
            f"{assets_dir}/Inter-Bold.ttf", CAP_FS)

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ---------- glow primitives (baked layers, no live filters) ----------
    def glow_dot(self, x, y, r=5, core=WHITE, halo=PINK_HALO, gid=None, op=1.0):
        g = (f'<g opacity="{op}"' + (f' id="{gid}"' if gid else '') +
             f' transform="translate({x:.1f} {y:.1f})">')
        g += f'<circle r="{r*3.8:.1f}" fill="{halo}" opacity="0.14"/>'
        g += f'<circle r="{r*2.1:.1f}" fill="{halo}" opacity="0.30"/>'
        g += f'<circle r="{r:.1f}" fill="{core}"/></g>'
        return g

    def neon_layers(self, gid, d, core, halo, w=3.5, op=1.0):
        """3 stacked strokes = baked bloom. Group id=gid; layers gid+'-h',
        gid+'-m', gid+'-c' for synced animation."""
        return (
            f'<g id="{gid}" opacity="{op}">'
            f'<path id="{gid}-h" d="{d}" fill="none" stroke="{halo}" '
            f'stroke-width="{w+16:.1f}" stroke-linecap="round" opacity="0.26" '
            f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="0"/>'
            f'<path id="{gid}-m" d="{d}" fill="none" stroke="{halo}" '
            f'stroke-width="{w+7:.1f}" stroke-linecap="round" opacity="0.55" '
            f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="0"/>'
            f'<path id="{gid}-c" d="{d}" fill="none" stroke="{core}" '
            f'stroke-width="{w:.1f}" stroke-linecap="round" '
            f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="0"/>'
            f'</g>')

    def neon_circle(self, gid, cx, cy, r, core, halo, w=3.5, op=1.0):
        d = (f"M {cx-r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 1 1 "
             f"{cx+r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 1 1 {cx-r:.1f} {cy:.1f}")
        return self.neon_layers(gid, d, core, halo, w, op)

    # ---------- seek-safe draw-on (tip positions baked per frame) ----------
    def draw_on(self, path_ids, dot_id, pts, t0, dur, ease=_sine_io,
                keep_tip=False, trail=0, tip_halo=PINK_HALO):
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
        for pid in path_ids:
            self.js(f'tl.to("#{pid}", {{strokeDashoffset: 0, duration: {dur}, '
                    f'ease: "none"}}, {t0});')
        self.js(f'tl.set("#{dot_id}", {{opacity: 1}}, {t0});')
        for t, x, y in frames:
            self.js(f'tl.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, '
                    f'{t:.3f});')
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
                t, x, y = (frames[i-k][0] + k/30.0, frames[i-k][1],
                           frames[i-k][2])
                if t <= t0 + dur + 0.01:
                    self.js(f'tl.set("#{tid}", {{x: {x:.1f}, y: {y:.1f}}}, '
                            f'{t:.3f});')
            self.js(f'tl.to("#{tid}", {{opacity: 0, duration: 0.25}}, '
                    f'{t0+dur-0.05:.3f});')
        return frames[-1][1], frames[-1][2]

    def neon_draw(self, p, d, pts, core, halo, w, t0, dur,
                  tip=True, tip_r=5):
        """Neon path drawn from hidden: sets all 3 layers to dashoffset 1 at
        build (inline in SVG below), animates them in sync, glow tip rides.
        Layers sit in a group hidden until t0 -- Chrome paints a round-cap
        dot on dash-hidden paths otherwise."""
        svg = (f'<g id="{p}" opacity="0">'
               f'<path id="{p}-h" d="{d}" fill="none" stroke="{halo}" '
               f'stroke-width="{w+16:.1f}" stroke-linecap="round" '
               f'opacity="0.26" pathLength="1" stroke-dasharray="1" '
               f'stroke-dashoffset="1"/>'
               f'<path id="{p}-m" d="{d}" fill="none" stroke="{halo}" '
               f'stroke-width="{w+7:.1f}" stroke-linecap="round" '
               f'opacity="0.55" pathLength="1" stroke-dasharray="1" '
               f'stroke-dashoffset="1"/>'
               f'<path id="{p}-c" d="{d}" fill="none" stroke="{core}" '
               f'stroke-width="{w:.1f}" stroke-linecap="round" '
               f'pathLength="1" stroke-dasharray="1" '
               f'stroke-dashoffset="1"/></g>')
        self.js(f'tl.set("#{p}", {{opacity: 1}}, {t0});')
        if tip:
            svg += self.glow_dot(0, 0, r=tip_r, core=WHITE, halo=halo,
                                 gid=f"{p}-tip", op=0)
            self.draw_on([f"{p}-h", f"{p}-m", f"{p}-c"], f"{p}-tip",
                         pts, t0, dur, keep_tip=True, tip_halo=halo)
        else:
            for pid in (f"{p}-h", f"{p}-m", f"{p}-c"):
                self.js(f'tl.to("#{pid}", {{strokeDashoffset: 0, '
                        f'duration: {dur}, ease: "none"}}, {t0});')
        return svg

    # ---------- gold primitives ----------
    def stat_badge(self, pid, cx, cy, text, at, fs=34, pop=True):
        """Gold pill: dark fill, 3px amber border. Pop scale 0.8->1.0."""
        tw = self._fbold.getlength(text)
        w, h = tw + 56, 66
        svg = (f'<g id="{pid}" opacity="0" transform="translate({cx} {cy})">'
               f'<rect x="{-w/2:.0f}" y="{-h/2:.0f}" width="{w:.0f}" '
               f'height="{h:.0f}" rx="{h/2:.0f}" fill="{BG}" '
               f'stroke="{GOLD}" stroke-width="3"/>'
               f'<text x="0" y="{fs*0.36:.0f}" text-anchor="middle" '
               f'class="badge">{self.esc(text)}</text></g>')
        self.js(f'tl.set("#{pid}", {{opacity: 1}}, {at:.2f});')
        if pop:
            self.js(f'tl.set("#{pid}", {{scale: 0.8, '
                    f'transformOrigin: "center"}}, {at:.2f});')
            self.js(f'tl.to("#{pid}", {{scale: 1, duration: 0.35, '
                    f'ease: "power2.out"}}, {at:.2f});')
        return svg

    def gold_label(self, lid, x, y, text, at, size=19, leader_to=None):
        """ALL-CAPS letterspaced micro-label. Fade in only, never out."""
        svg = (f'<text id="{lid}" x="{x}" y="{y}" text-anchor="middle" '
               f'class="mlabel" style="font-size:{size}px" opacity="0">'
               f'{self.esc(text)}</text>')
        if leader_to:
            x2, y2 = leader_to
            svg += (f'<line id="{lid}-ln" x1="{x}" y1="{y+8}" x2="{x2}" '
                    f'y2="{y2}" stroke="{GOLD}" stroke-width="1.5" '
                    f'opacity="0"/>')
            self.js(f'tl.to("#{lid}-ln", {{opacity: 0.7, duration: 0.5}}, '
                    f'{at:.2f});')
        self.js(f'tl.to("#{lid}", {{opacity: 1, duration: 0.5}}, {at:.2f});')
        return svg

    # ---------- scenes ----------
    def close_scene(self, sid, inner_svg):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner_svg}</svg></div>')

    def cut(self, sid, at, to):
        """Hard cut (the grammar's scene-change default)."""
        self.js(f'tl.set("#{sid}", {{opacity: {to}}}, {at:.2f});')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0:.2f});')

    # ---------- captions: phrase chunks, hard cuts, never karaoke ----------
    def caption(self, cid, a, b, text, keyword, hold_until=None):
        words = text.split()
        assert (b - a + 1) == len(words), \
            f"{cid}: whisper range {b-a+1} != {len(words)} words"
        assert _norm(keyword) in [_norm(w) for w in words], \
            f"{cid}: keyword '{keyword}' not in chunk"
        self._caps.append((cid, a, b, words, _norm(keyword), hold_until))

    def _break_lines(self, words, kw):
        lines, cur, cw = [], [], 0.0
        for wtxt in words:
            f = self._fbold if _norm(wtxt) == kw else self._freg
            ww = f.getlength(wtxt)
            sp = self._freg.getlength(" ") if cur else 0
            if cur and cw + sp + ww > MAXW:
                lines.append(cur)
                cur, cw = [wtxt], ww
            else:
                cur.append(wtxt)
                cw += sp + ww
        if cur:
            lines.append(cur)
        assert len(lines) <= 2, f"caption needs {len(lines)} lines: {words}"
        return [" ".join(l) for l in lines]

    def _chunks(self):
        # verify 1:1 word alignment with whisper timings
        dw = []
        for cid, a, b, words, kw, _h in self._caps:
            dw += words
        assert len(dw) == len(self.words), \
            f"display {len(dw)} != whisper {len(self.words)}"
        for i, (d, w) in enumerate(zip(dw, self.words)):
            assert _norm(d) == _norm(w["w"]), \
                f"word {i}: display '{d}' vs whisper '{w['w']}'"
        for (cid, a, b, words, kw, _h) in self._caps:
            spans = []
            for ln in self._break_lines(words, kw):
                parts = []
                for wtxt in ln.split():
                    if _norm(wtxt) == kw:
                        parts.append(
                            '<span class="kw">' + self.esc(wtxt) + '</span>')
                    else:
                        parts.append(self.esc(wtxt))
                spans.append(" ".join(parts))
            br = "<br>".join(spans)
            self._html.append(
                '<div class="cap" id="' + cid + '" style="opacity:0">'
                + br + '</div>')
        # hard-cut timings: old chunk fully gone <=0.05s after the next
        # arrives (no overlap, no ghosting)
        times = []
        for cid, a, b, words, kw, hold in self._caps:
            tout = self.words[b]["e"] + 0.05
            if hold:
                tout = max(tout, hold)
            times.append([cid, max(0, self.words[a]["s"] - 0.05), tout])
        for i in range(len(times) - 1):
            if times[i][2] > times[i + 1][1] + 0.05:
                times[i][2] = times[i + 1][1] + 0.05
        for cid, tin, tout in times:
            self.js('tl.set("#' + cid + '", {opacity: 1}, '
                    + f'{tin:.2f}' + ');')
            self.js('tl.set("#' + cid + '", {opacity: 0}, '
                    + f'{tout:.2f}' + ');')

    def _bokeh_html(self):
        rng = random.Random(self.seed + 999)
        out = []
        nseg = 3
        seg = self.duration / nseg
        for i in range(11):
            r = rng.uniform(80, 200)
            x0 = rng.uniform(60, W - 60)
            y0 = rng.uniform(100, H - 100)
            op = rng.uniform(0.07, 0.16)
            pts = [(x0, y0)]
            for _ in range(nseg):
                pts.append((x0 + rng.uniform(-160, 160),
                            y0 + rng.uniform(-220, 220)))
            out.append(
                '<circle id="bk%d" cx="%.0f" cy="%.0f" r="%.0f" fill="%s" '
                'opacity="%.2f"/>' % (i, x0, y0, r, BOKEH, op))
            for k in range(nseg):
                x2, y2 = pts[k + 1]
                self.js('tl.to("#bk%d", {attr:{cx: %.0f, cy: %.0f}, '
                        'duration: %.2f, ease: "sine.inOut"}, %.2f);'
                        % (i, x2, y2, seg, k * seg))
        return ('<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
                + "".join(out) + '</svg>')

    def build(self, out_html):
        self._chunks()
        bokeh = self._bokeh_html()
        self.js('tl.to("#stage", {opacity: 1, duration: 0.01}, 0);')
        self.js('tl.set("#stage", {opacity: 1}, %.2f);' % self.duration)
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = ("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">\n"
"<style>\n"
"@font-face { font-family: Inter; src: url(Inter-Regular.ttf); font-weight: 400; }\n"
"@font-face { font-family: Inter; src: url(Inter-Bold.ttf); font-weight: 700; }\n"
"html,body { margin: 0; padding: 0; background: " + BG + "; }\n"
"#stage { position: relative; width: 1080px; height: 1920px; background: " + BG
+ "; overflow: hidden; }\n"
"#bokeh { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }\n"
".scene { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }\n"
".cap { position: absolute; left: 0; width: 1080px; top: " + str(CAP_TOP)
+ "px; text-align: center; font-family: Inter, sans-serif; font-size: "
+ str(CAP_FS) + "px; line-height: 1.28; color: " + CAP_DIM
# Wave 118: a single very long word wraps instead of clipping.
+ "; font-weight: 400; overflow-wrap: anywhere; padding: 0 40px; "
+ "box-sizing: border-box; }\n"
".cap .kw { color: " + WHITE + "; font-weight: 700; }\n"
".mlabel { font-family: Inter, sans-serif; font-weight: 700; letter-spacing: 4px; fill: "
+ GOLD + "; }\n"
".badge { font-family: Inter, sans-serif; font-size: 34px; font-weight: 700; fill: "
+ GOLD + "; letter-spacing: 2px; }\n"
"</style></head>\n<body>\n"
'<div id="stage" data-composition-id="main" data-width="1080" '
'data-height="1920" data-duration="' + str(self.duration) + '">\n'
'<div id="bokeh">' + bokeh + "</div>\n" + body + "\n</div>\n"
'<script src="gsap.min.js"></script>\n<script>\n'
"const tl = gsap.timeline();\n" + timeline
+ "\nwindow.__timelines = {main: tl};\n</script>\n</body></html>")
        open(out_html, "w").write(html)
        print("%s: %d timeline statements, %d captions"
              % (out_html, len(self._js), len(self._caps)))
