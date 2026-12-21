#!/usr/bin/env python3
"""vox-explainer template engine.

Paper-collage documentary explainers (skill:
motion-design/skills/vox-explainer/SKILL.md): script in beats ->
voiceover FIRST (the master clock) -> keyframes with a style anchor ->
subtle animation -> ffmpeg assembly. Music bed OFF by default — VO
only unless explicitly requested.

The look, fixed: cutouts with white sticker borders (3-6px) + soft drop
shadows on aged-cream paper; halftone dots and washi tape as texture;
ONE accent color and a limited palette; bold condensed editorial type
for headlines. Motion is subtle only: slow 2D push-ins, layer parallax,
one moving element per beat. FORBIDDEN: 3D rotation, morphing, face
animation, camera shake.

Seek-safety (HyperFrames captures by seeking): every initial hidden
state is baked as an attribute at creation; push-ins/parallax are plain
GSAP scale/translate tweens; subtitles are word-timed divs shown/hidden
by opacity tweens — no onUpdate, no tl.call for visual state, no
Math.random in JS.

Usage:
    from template import Film
    film = Film("Why 28 tiles", 30.0, words_json="example_words.json",
                accent="#C94F2E")
    film.beat("b1", headline="EXACTLY 28.", img="cut-tiles.png",
              t_in=0.0, t_out=10.0, rot=-2)
    film.subtitle("s1", 0, 14, "A double-six set has exactly 28 tiles.",
                  keywords=["28"])
    film.build("index.html")

Collage art: `beat(..., img=...)` takes a staged cutout (genart-film
supply chain: generated art -> rembg/u2net -> transparent PNG, staged
into example_build/assets/ by render_motion_template(visuals=...)).
With img=None the beat is built from coded paper pieces (scraps,
halftone, tape) — the honest fallback until art is staged.
"""
import json
import math
import os
import random

from PIL import ImageFont

W, H = 1080, 1920

PAPER_DEFAULT = "#F2E8D5"   # aged-cream paper
INK = "#221C15"             # ink / headline
ACCENT_DEFAULT = "#C94F2E"  # ONE accent color (terracotta)
TAPE_COLORS = ["#D9B45B", "#7A9BB5", "#9DB98A"]  # washi tape
SUB_FS = 52
# Wave 16: 42 chars at 52px Poppins Bold measures ~1284px — wider
# than the 1080 frame, so long chunks clipped at both edges. Wrap
# by measured pixels instead of a char count.
SUB_MAX_WIDTH = 940
SUB_MAX_LINES = 2
SUB_FADE = 0.12
HEAD_FS = 96
FADE = 0.6


def _torn_rect(rng, x, y, w, h, fill):
    """A torn-paper rectangle: jagged seeded edges, flat fill."""
    pts = []
    steps = 10
    for i in range(steps + 1):          # top edge
        pts.append((x + w * i / steps, y + rng.uniform(-7, 7)))
    for i in range(1, steps + 1):       # right edge
        pts.append((x + w + rng.uniform(-7, 7), y + h * i / steps))
    for i in range(1, steps + 1):       # bottom edge
        pts.append((x + w - w * i / steps, y + h + rng.uniform(-7, 7)))
    for i in range(1, steps):           # left edge
        pts.append((x + rng.uniform(-7, 7), y + h - h * i / steps))
    d = "M " + " L ".join(f"{a:.0f} {b:.0f}" for a, b in pts) + " Z"
    return f'<path d="{d}" fill="{fill}"/>'


def _halftone(rng, x0, y0, x1, y1, step=46):
    """Halftone dot field (static, seeded) — paper texture."""
    out = []
    row = 0
    y = y0
    while y <= y1:
        x = x0 + (step / 2 if row % 2 else 0)
        while x <= x1:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="3" '
                       f'fill="#8A7B5C" opacity="0.16"/>')
            x += step
        y += step * 0.87
        row += 1
    return "".join(out)


class Film:
    def __init__(self, title, duration, words_json, assets_dir=None,
                 paper=PAPER_DEFAULT, accent=ACCENT_DEFAULT, seed=7):
        self.title = title
        self.duration = duration
        self.paper = paper
        self.accent = accent
        self._rng = random.Random(seed)
        if assets_dir is None:
            assets_dir = os.path.dirname(os.path.abspath(__file__))
        self.assets_dir = assets_dir
        self.words = json.load(open(words_json))
        self._js = []
        self._html = []
        self._subs = []   # (cid, a, b, lines, keyword)
        self._font_head = ImageFont.truetype(
            f"{assets_dir}/Poppins-Bold.ttf", HEAD_FS)
        self._font_sub = ImageFont.truetype(
            f"{assets_dir}/Poppins-Bold.ttf", SUB_FS)

    # ---------- low-level ----------
    def js(self, s):
        for ln in s.splitlines():
            self._js.append(ln)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ---------- beats ----------
    def beat(self, sid, headline, t_in, t_out, img=None, rot=0,
             scrap_color="#E4D3B0", tape=0):
        """One beat = one idea, 8-14s spoken, one moving element.

        img: staged cutout filename (transparent PNG) or None for coded
        paper pieces. The collage is the star; motion is the quiet hand
        turning the page: a slow push-in (1.00 -> 1.04) and, when a
        second layer exists, a slower parallax drift behind it.
        """
        assert 7.95 <= (t_out - t_in) <= 16.05, \
            f"{sid}: beat should be 8-14s spoken (got {t_out - t_in:.1f}s)"
        svg = (f'<rect width="1080" height="1920" fill="{self.paper}"/>'
               + _halftone(self._rng, 60, 60, 1020, 420))
        # coded paper pieces behind the cutout (the collage bed)
        svg += _torn_rect(self._rng, 90, 480, 900, 880, scrap_color)
        svg += _halftone(self._rng, 120, 510, 960, 1330, step=58)
        if not img:
            # Coded collage (Wave 118): flat torn rectangles read as
            # an empty placeholder where they peeked out from behind
            # the idea card — especially the dark scrap. Pattern the
            # pieces (halftone, paper sun/ring, accent strip) so the
            # collage bed reads as designed paper art, not a missing
            # image slot. Still no fake subject: shapes only.
            svg += _torn_rect(self._rng, 240, 640, 600, 420,
                              self.accent)
            svg += '<g class="vox-scrap-pattern">'
            svg += _halftone(self._rng, 280, 680, 800, 1020, step=46)
            svg += (f'<circle cx="660" cy="770" r="112" '
                    f'fill="{self.paper}" opacity="0.92"/>'
                    f'<circle cx="660" cy="770" r="112" fill="none" '
                    f'stroke="{INK}" stroke-width="6" opacity="0.55"/>'
                    f'<circle cx="415" cy="905" r="72" fill="none" '
                    f'stroke="{self.paper}" stroke-width="16" '
                    f'opacity="0.9"/>'
                    f'<circle cx="415" cy="905" r="26" '
                    f'fill="{self.paper}" opacity="0.9"/>')
            svg += _torn_rect(self._rng, 300, 1120, 480, 200,
                              "#3B2A20")
            svg += _halftone(self._rng, 335, 1155, 745, 1290, step=42)
            svg += _torn_rect(self._rng, 345, 1182, 390, 56,
                              self.accent)
            svg += "".join(
                f'<circle cx="{385 + n * 78}" cy="1280" r="13" '
                f'fill="{self.paper}" opacity="0.9"/>'
                for n in range(5))
            svg += "</g>"
        html = ""
        if img:
            html += (f'<div class="cutwrap" id="{sid}cw">'
                     f'<div class="cutout" style="transform:'
                     f'rotate({rot}deg)">'
                     f'<img src="{img}" alt=""></div></div>')
        # washi tape strips across the top corners of the collage
        tape_c = TAPE_COLORS[tape % len(TAPE_COLORS)]
        html += (f'<div class="tape" style="left:120px;top:430px;'
                 f'background:{tape_c};transform:rotate(-4deg)"></div>'
                 f'<div class="tape" style="left:820px;top:430px;'
                 f'background:{tape_c};transform:rotate(5deg)"></div>')
        # headline: bold condensed editorial type (Poppins Bold, tight)
        tw = self._font_head.getlength(headline.upper())
        assert tw <= 980, \
            f"{sid}: headline {tw:.0f}px > 980px — shorten it"
        html += (f'<div class="head" id="{sid}h">{self.esc(headline.upper())}'
                 f'</div>')
        inner = (f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
                 f'{svg}</svg>' + html)
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">{inner}</div>')
        self.js(f'tl.to("#{sid}", {{opacity: 1, duration: {FADE}}}, '
                f'{t_in});')
        self.js(f'tl.to("#{sid}", {{opacity: 0, duration: {FADE}}}, '
                f'{t_out - FADE:.2f});')
        # slow push-in on the collage layer only (one moving element)
        if img:
            self.js(f'tl.fromTo("#{sid}cw", {{scale: 1.0}}, '
                    f'{{scale: 1.04, duration: {t_out - t_in:.2f}, '
                    f'ease: "sine.inOut"}}, {t_in});')

    # ---------- subtitles (VO-timed, bold white + black outline) ----------
    def subtitle(self, cid, a, b, text, keywords=()):
        """One subtitle chunk: max 2 lines, ~42 chars/line, chunked at
        clause boundaries by the author (never split a phrase). Timed
        from the VO words — the VO is the master clock."""
        wlist = text.split()
        assert (b - a + 1) == len(wlist), \
            f"{cid}: whisper range {b - a + 1} != {len(wlist)} words"
        lines, cur = [], ""
        for w in wlist:
            trial = (cur + " " + w).strip()
            if cur and self._font_sub.getlength(trial) > SUB_MAX_WIDTH:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        assert len(lines) <= SUB_MAX_LINES, \
            f"{cid}: subtitle needs {len(lines)} lines — split the chunk"
        self._subs.append((cid, a, b, lines, tuple(keywords)))

    def _subtitles(self):
        # 1:1 word alignment with the whisper timings
        dw = []
        for _, a, b, lines, _ in self._subs:
            dw += " ".join(lines).split()
        assert len(dw) == len(self.words), \
            f"display {len(dw)} != whisper {len(self.words)}"
        for i, (d, w) in enumerate(zip(dw, self.words)):
            assert d.lower().strip(".,!?") == w["w"].lower().strip(".,!?"), \
                f"word {i}: display '{d}' vs whisper '{w['w']}'"
        # Wave 16 double-print fix: chunk N held 0.4s past its last
        # word then faded 0.15s while chunk N+1 was already fading
        # in — both subtitles printed at once on transition frames.
        # Windows are now strictly sequential: fade-out COMPLETES
        # before the next fade-in starts (a clean cut with a short
        # fade, never a crossfade between two texts).
        windows = []
        for cid, a, b, lines, kws in self._subs:
            tin = max(0.0, self.words[a]["s"] - 0.08)
            tout = self.words[b]["e"] + 0.35
            windows.append([tin, tout])
        for i in range(len(windows) - 1):
            latest_out = windows[i + 1][0] - SUB_FADE
            if windows[i][1] > latest_out:
                windows[i][1] = max(windows[i][0] + SUB_FADE, latest_out)
        for (cid, a, b, lines, kws), (tin, tout) in zip(self._subs, windows):
            nkw = {k.lower().strip(".,!?") for k in kws}
            tspans = []
            for li, ln in enumerate(lines):
                words = []
                for w in ln.split():
                    if w.lower().strip(".,!?") in nkw:
                        words.append(f'<tspan fill="{self.accent}">'
                                     f'{self.esc(w)}</tspan>')
                    else:
                        words.append(self.esc(w))
                line = " ".join(words)
                if li == 0:
                    tspans.append(f'<tspan x="540" y="1690">{line}</tspan>')
                else:
                    tspans.append(f'<tspan x="540" dy="64">{line}</tspan>')
            body = "".join(tspans)
            # Wave 118: a single very long word cannot wrap and
            # clipped at both edges at SUB_FS. Shrink this chunk's
            # face until its widest line fits (floor 28px).
            widest = max((self._font_sub.getlength(ln) for ln in lines),
                         default=0)
            sub_fs = SUB_FS
            if widest > SUB_MAX_WIDTH:
                sub_fs = max(28, int(SUB_FS * SUB_MAX_WIDTH / widest))
            self._html.append(
                f'<div class="scene" id="{cid}" style="opacity:0">'
                f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
                f'<text x="540" y="1690" text-anchor="middle" '
                f'font-family="Poppins, sans-serif" font-weight="700" '
                # Ink on aged-cream paper (wave 16): white fill was
                # near-invisible on the paper despite the outline.
                f'font-size="{sub_fs}" fill="{INK}" stroke="{self.paper}" '
                f'stroke-width="7" paint-order="stroke" '
                f'stroke-linejoin="round">{body}</text>'
                f'</svg></div>')
            self.js(f'tl.to("#{cid}", {{opacity: 1, duration: {SUB_FADE}}}, '
                    f'{tin:.2f});')
            self.js(f'tl.to("#{cid}", {{opacity: 0, duration: {SUB_FADE}}}, '
                    f'{tout:.2f});')

    # ---------- build ----------
    def build(self, out_html):
        self._subtitles()
        self.js('tl.to("#stage", {opacity: 1, duration: 0.01}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: {self.paper}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {self.paper}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
.head {{ position: absolute; left: 0; width: 1080px; top: 250px; text-align: center;
  font-family: Poppins, sans-serif; font-weight: 700; font-size: {HEAD_FS}px;
  letter-spacing: -1px; line-height: 1.05; color: {INK}; }}
.cutwrap {{ position: absolute; left: 140px; top: 520px; width: 800px; height: 820px; }}
.cutout {{ background: #FFFFFF; padding: 14px; box-shadow: 0 10px 30px rgba(34,28,21,0.35); }}
.cutout img {{ display: block; width: 100%; height: 100%; object-fit: contain; }}
.tape {{ position: absolute; width: 150px; height: 44px; opacity: 0.85; }}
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
              f"{len(self._subs)} subtitle chunks")
