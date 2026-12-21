#!/usr/bin/env python3
"""mindsetvibrations template engine (v3 vector rebuild, 2026-10-31).

THE ENGINE DRAWS; IT DOES NOT FETCH. The account's vector reels are
original thin gold line-art diagrams drawn/animated per topic on a dark
void (#060809) - zero photographic footage. This template is a VECTOR
SCENE BUILDER: the diagram IS the content.

  engine="vector" (DEFAULT): the flagship grammar -
    * canvas flat #060809, no grain/vignette/camera moves, no watermark
      (brand= raises ValueError - user rule: steal the design, never
      the identity)
    * diagram beats: film.scene(bid, t_in, t_out) + motifs.py builders
      (m_circle, m_waveform, m_tally, m_infinity, m_ladder, m_orbital,
      m_nodes, m_dial, m_numerology, m_moons, m_scale, m_wire, m_orbits,
      m_body, m_cylinder, m_spoked_copy, m_crosshair, m_rings, ...)
    * signature linework: 5px gold #D3C46A + white-hot #FFF4C5 core +
      BAKED halftone dot halo (no live SVG filters, hard rule)
    * instruments: line-art PEN (human) + teal COMPASS (machine); nib
      tracks the dash frontier at ~275 px/s, timeline-fixed (NOT VO-synced)
    * karaoke captions: mv1 geometric sans 48px (Poppins) or mv2 slab
      serif 50px (Zilla Slab), 3-state word flips
      (dim #4A4A48 -> white #EDEDEB; keyword dim-gold -> bright-gold-bold
      when spoken), phrases hard-cut in/out, no entrance animation
    * CTA enders: concentric rings + pill (hard swap) | corner brackets
      + serif hero word
    * pacing: beats hard-cut ~4s; no crossfades, no dissolves

  engines "speaker" / "narrator" / "letterbox": LEGACY footage-lane
  caption-system knowledge from the 0.2s restudy (kept cleanly separable
  below). The footage pipeline (motifs.fetch_broll / prep_clip) was
  REMOVED - the vector engine never fetches.

Usage (vector):
    from template import Film
    import motifs  # attaches builders
    film = Film("The Hand That Draws", 24.0, engine="vector", seed=7)
    film.scene("b1", 0, 4.0)
    film.m_circle("d1", 540, 770, 150, t0=0.1, label="ONE HAND")
    film.end_scene()
    film.karaoke("k1", words=[...], keywords=["you."], style="mv1")
    film.build("index.html")

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS (seeded here in
Python). Initial hidden states are baked at element creation. No SVG
filters anywhere; grain is banned on this canvas (measured: none).
"""
import json
import random
from PIL import ImageFont

W, H = 1080, 1920
FPS = 30
BG = "#060809"

# ---- vector caption systems (measured) ----
VCAP = {
    "mv1": {  # geometric sans, bottom third
        "family": "Poppins",
        "reg": "Poppins-Regular.ttf",
        "bold": "Poppins-Bold.ttf",
        "px": 48,
        "body": "#EDEDEB",
        "gold": "#D3C46A",
        "dim": "#4A4A48",
        "golddim": "#847C46",
        "maxw": 880,
        "baselines": {"bottom": [1465], "bottom2": [1437, 1493]},
    },
    "mv2": {  # slab serif, adaptive top/bottom
        "family": "Zilla Slab",
        "reg": "ZillaSlab-Bold.ttf",
        "bold": "ZillaSlab-Bold.ttf",
        "px": 50,
        "body": "#EDEDEB",
        "gold": "#D3C46A",
        "dim": "#4A4A48",
        "golddim": "#847C46",
        "maxw": 900,
        "baselines": {"top": [288], "top2": [260, 316],
                      "bottom": [1628], "bottom2": [1600, 1656]},
    },
}

# ---- legacy footage-lane engines (caption-system knowledge, kept) ----
ENGINES = {
    "vector": None,  # uses VCAP + scene builders, not this table
    "speaker": {
        "family": "Zilla Slab", "file": "ZillaSlab-Bold.ttf", "px": 75,
        "body": "#FFFFFF", "gold": "#F4E003", "div_top": 919, "maxw": 840,
        "shadow": None, "hero_family": "Zilla Slab",
    },
    "narrator": {
        "family": "Caprasimo", "file": "Caprasimo-Regular.ttf", "px": 62,
        "body": "#FDFFFE", "gold": "#EDE021", "div_top": 895, "maxw": 600,
        "shadow": "3px 3px 5px rgba(0,0,0,0.45)",
        "hero_family": "Caprasimo",
    },
    "letterbox": {
        "family": "Open Sans BI", "file": "OpenSans-BoldItalic.ttf",
        "px": 93, "px_body": 63, "body": "#F3F3F5", "gold": "#F9E11D",
        "shadow": None, "hero_family": "Open Sans BI",
    },
}


def _norm(w):
    return w.lower().strip().strip(".,!?;:'\"")


class Film:
    def __init__(self, title, duration, words_json=None,
                 assets_dir="assets", seed=7, engine="vector",
                 brand=None, letterbox_band=(656, 1264)):
        assert engine in ENGINES, f"unknown engine {engine!r}"
        if brand is not None:
            raise ValueError(
                "brand= is disabled in this template: our videos carry "
                "no brand (user rule: steal the design, never the "
                "identity).")
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        self.engine = engine
        self.spec = ENGINES[engine]
        self.letterbox_band = letterbox_band
        random.seed(seed)
        self.seed = seed
        self.words = json.load(open(words_json)) if words_json else None
        self._js = []
        # vector engine state
        self._beats = []        # (bid, svg, t_in, t_out)
        self._cur = None        # open scene under construction
        self._caps_html = []
        self._legacy_html = []
        # legacy footage-lane state
        self._scenes_html = []
        self._hero_html = []
        self._cta_html = []
        self._cards_html = []
        self._caps = []
        self._caps_abs = []
        if engine != "vector":
            self._cap_font = ImageFont.truetype(
                f"{assets_dir}/{self.spec['file']}", self.spec["px"])

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ================= vector engine =================
    def scene(self, bid, t_in, t_out):
        """Open a diagram beat: one SVG group, hard-cut in/out.
        Builders (motifs.py) append into the open scene; close it with
        end_scene(). Between beats: hard cuts only (<=1 frame)."""
        assert self.engine == "vector", "scene() needs engine='vector'"
        assert self._cur is None, f"scene {self._cur['id']} still open"
        assert t_out <= self.duration + 1e-6, "scene outlives the film"
        self._cur = {"id": bid, "parts": [], "t_in": t_in, "t_out": t_out}

    def end_scene(self):
        assert self._cur is not None, "no scene open"
        bid = self._cur["id"]
        svg = "".join(self._cur["parts"])
        self._beats.append(
            (bid, f'<g id="{bid}" opacity="0">{svg}</g>',
             self._cur["t_in"], self._cur["t_out"]))
        self.js(f'tl.set("#{bid}", {{opacity: 1}}, '
                f'{self._cur["t_in"]:.3f});')
        self.js(f'tl.set("#{bid}", {{opacity: 0}}, '
                f'{self._cur["t_out"]:.3f});')
        self._cur = None

    def karaoke(self, cid, words, keywords=(), style="mv1", pos="bottom",
                breaks=None, hold=0.25):
        """Vector-lane caption: karaoke 3-state word flips.
        words: [{"w","s","e"}] (whisper format) or [(w, s)] tuples.
        keywords: words that ignite gold (dim-gold upcoming ->
                  bright-gold-bold the moment spoken; past words stay).
        breaks: [[i0,i1], ...] word-index ranges per centered line.
        style="mv1": Poppins 48px bottom-third; "mv2": Zilla Slab 50px,
        adaptive pos="top"|"bottom". Phrase hard-cuts in/out; words flip
        strictly left-to-right; no other animation."""
        assert self.engine == "vector"
        spec = VCAP[style]
        if words and isinstance(words[0], (list, tuple)):
            words = [{"w": w, "s": s, "e": s + 0.28}
                     for w, s in words]
        n = len(words)
        assert n > 0
        if breaks is None:
            breaks = [[0, n - 1]]
        nkw = set(_norm(k) for k in keywords)
        reg = ImageFont.truetype(
            f"{self.assets_dir}/{spec['reg']}", spec["px"])
        asc = reg.getmetrics()[0]
        key = "bottom2" if len(breaks) == 2 else "bottom"
        if style == "mv2":
            key = (pos + "2") if len(breaks) == 2 else pos
        baselines = spec["baselines"][key]
        lines_html = []
        for li, (i0, i1) in enumerate(breaks):
            assert 0 <= i0 <= i1 < n, f"break {li} out of range"
            spans = []
            for i in range(i0, i1 + 1):
                wtxt = words[i]["w"]
                kw = _norm(wtxt) in nkw
                col = spec["golddim"] if kw else spec["dim"]
                wt = "700" if (kw and style == "mv2") else \
                    ("700" if style == "mv2" else "400")
                spans.append(
                    f'<span id="{cid}w{i}" style="color:{col};'
                    f'font-weight:{wt}">{self.esc(wtxt)}</span>')
            line_txt = " ".join(w["w"] for w in words[i0:i1 + 1])
            lw = reg.getlength(line_txt)
            # Wave 39: one long word asserted and killed the render.
            # Shrink that line's face to fit (floor 60% of spec size).
            top = baselines[li] - asc
            style_attr = f"top:{top}px"
            if lw > spec["maxw"]:
                shrunk = max(int(spec["px"] * 0.6),
                             int(spec["px"] * spec["maxw"] / lw))
                style_attr += f";font-size:{shrunk}px"
            lines_html.append(
                f'<div class="kline" style="{style_attr}">'
                f'{" ".join(spans)}</div>')
        t_in = words[0]["s"]
        t_out = words[-1]["e"] + hold
        self._caps_html.append(
            f'<div class="kara {style}" id="{cid}" style="opacity:0">'
            f'{"".join(lines_html)}</div>')
        self.js(f'tl.set("#{cid}", {{opacity: 1}}, {t_in:.3f});')
        self.js(f'tl.set("#{cid}", {{opacity: 0}}, {t_out:.3f});')
        for i, w in enumerate(words):
            kw = _norm(w["w"]) in nkw
            col = spec["gold"] if kw else spec["body"]
            self.js(f'tl.set("#{cid}w{i}", {{color: "{col}", '
                    f'fontWeight: "700"}}, {w["s"]:.3f});')

    # ============ legacy footage-lane (caption-system knowledge) ============
    # The 0.2s restudy measured these caption engines on the account's
    # speaker/narrator/letterbox reels. Kept cleanly separable; the
    # footage pipeline (fetch_broll/prep_clip) was removed in v3.

    def video_scene(self, sid, src, t_in, t_out, base=False):
        """LEGACY: full-bleed footage layer for speaker/narrator engines.
        The author supplies their own licensable file (the template no
        longer fetches). Not available on engine='vector'."""
        assert self.engine != "vector", \
            "video_scene() is legacy footage-lane; the vector engine draws"
        assert t_out <= self.duration + 1e-6, "scene outlives the film"
        op = 1 if base else 0
        dur = t_out - t_in
        self._scenes_html.append(
            f'<div class="scene" id="{sid}" style="opacity:{op}">'
            f'<video id="{sid}v" muted playsinline preload="auto" '
            f'src="{src}" '
            f'data-start="{t_in:.2f}" data-duration="{dur:.2f}"></video>'
            f'</div>')
        if not base:
            self.js(f'tl.set("#{sid}", {{opacity: 1}}, {t_in:.2f});')
            self.js(f'tl.set("#{sid}", {{opacity: 0}}, {t_out:.2f});')

    def flash_cut(self, t, frames=1):
        """LEGACY 1-frame white flash (footage lane)."""
        self.js(f'tl.set("#flash", {{opacity: 1}}, {t:.3f});')
        self.js(f'tl.set("#flash", {{opacity: 0}}, '
                f'{t + frames / FPS:.3f});')

    def pink_dip(self, t, dur=0.9):
        """LEGACY pink dip-dissolve (footage lane)."""
        assert 0.6 <= dur <= 1.2
        assert t + dur <= self.duration + 1e-6
        h = dur / 2
        self.js(f'tl.to("#dippink", {{opacity: 0.42, duration: {dur*0.35:.3f}, '
                f'ease: "power1.in"}}, {t:.3f});')
        self.js(f'tl.to("#dippink", {{opacity: 0, duration: {dur*0.65:.3f}, '
                f'ease: "power1.out"}}, {t + dur*0.35:.3f});')
        self.js(f'tl.to("#dipwhite", {{opacity: 1, duration: {h:.3f}, '
                f'ease: "power1.in"}}, {t:.3f});')
        self.js(f'tl.to("#dipwhite", {{opacity: 0, duration: {h:.3f}, '
                f'ease: "power1.out"}}, {t + h:.3f});')

    def jump_cut(self, t, scale=1.03):
        self.js(f'tl.set("#cam", {{scale: {scale}}}, {t:.2f});')

    def caption(self, cid, a, b, text, keywords=()):
        """LEGACY phrase caption (keywords pre-colored gold from frame 1
        - NOT karaoke). Aligned 1:1 to whisper word indices a..b."""
        assert self.engine not in ("vector", "letterbox")
        wlist = text.split()
        assert (b - a + 1) == len(wlist), \
            f"{cid}: whisper range {b-a+1} != {len(wlist)} words"
        self._caps.append((cid, a, b, text, tuple(keywords)))

    def caption_abs(self, cid, t_in, t_out, text, keywords=()):
        assert self.engine not in ("vector", "letterbox")
        self._caps_abs.append((cid, t_in, t_out, text, tuple(keywords)))

    def _break_lines(self, text):
        w = self._cap_font.getlength(text)
        assert w <= self.spec["maxw"], \
            (f"caption too wide ({w:.0f}px > {self.spec['maxw']}px): "
             f"{text!r}")
        return [text]

    def _cap_div(self, cid, text, keywords):
        nkw = set(_norm(k) for k in keywords)
        parts = []
        for wtxt in text.split():
            cls = ' class="k"' if _norm(wtxt) in nkw else ""
            parts.append(f'<span{cls}>{self.esc(wtxt)}</span>')
        return (f'<div class="cap" id="{cid}" style="opacity:0">'
                f'{" ".join(parts)}</div>')

    def _captions(self):
        if self.words is not None:
            dw = []
            for (cid, a, b, text, kws) in self._caps:
                dw += text.split()
            assert len(dw) == len(self.words)
            for i, (d, w) in enumerate(zip(dw, self.words)):
                assert _norm(d) == _norm(w["w"]), \
                    f"word {i}: display '{d}' vs whisper '{w['w']}'"
            assert self.words[0]["s"] < 0.05
            bounds = []
            for (cid, a, b, text, kws) in self._caps:
                bounds.append((cid, self.words[a]["s"], text, kws))
            spans = []
            for i, (cid, tin, text, kws) in enumerate(bounds):
                tout = bounds[i + 1][1] if i + 1 < len(bounds) \
                    else self.duration
                spans.append((cid, tin, tout, text, kws))
        else:
            spans = [(cid, tin, tout, text, kws)
                     for (cid, tin, tout, text, kws) in self._caps_abs]
        for (cid, tin, tout, text, kws) in spans:
            self._break_lines(text)
            self._caps_html.append(self._cap_div(cid, text, kws))
            self.js(f'tl.set("#{cid}", {{opacity: 1}}, {tin:.2f});')
            self.js(f'tl.set("#{cid}", {{opacity: 0}}, {tout:.2f});')
        return len(spans)

    def hero_numeral(self, tid, text, t_in, t_out, style="serif"):
        """LEGACY white hero numeral (footage lane)."""
        assert self.engine != "vector"
        assert style in ("serif", "outline", "solid")
        fam = self.spec["hero_family"]
        fs = 700
        fpath = f"{self.assets_dir}/{self.spec['file']}"
        fnt = ImageFont.truetype(fpath, fs)
        while fnt.getlength(text) > 940 and fs > 200:
            fs -= 4
            fnt = ImageFont.truetype(fpath, fs)
        if style == "outline":
            extra = ("color: transparent; -webkit-text-stroke: 4px #FFFFFF;"
                     " text-shadow: 0 0 22px rgba(255,255,255,0.85);")
        elif style == "solid":
            extra = ("color: rgba(255,255,255,0.88);"
                     " text-shadow: 0 0 26px rgba(255,255,255,0.75);")
        else:
            extra = ("color: #FFFFFF;"
                     " text-shadow: 0 0 24px rgba(255,255,255,0.8),"
                     " 3px 3px 8px rgba(0,0,0,0.5);")
        self._hero_html.append(
            f'<div class="hero" id="{tid}" style="opacity:0;font-size:{fs}px;'
            f'top:{985 - fs // 2}px;'
            f'font-family:\'{fam}\';{extra}">{self.esc(text)}</div>')
        self.js(f'tl.set("#{tid}", {{opacity: 1}}, {t_in:.2f});')
        self.js(f'tl.set("#caps", {{opacity: 0}}, {t_in:.2f});')
        self.js(f'tl.set("#{tid}", {{opacity: 0}}, {t_out:.2f});')
        self.js(f'tl.set("#caps", {{opacity: 1}}, {t_out:.2f});')

    def cta(self, cid, t_in, t_out, text, keywords=(), icon=None):
        """LEGACY CTA overlay (footage lane)."""
        assert self.engine != "vector"
        nkw = set(_norm(k) for k in keywords)
        parts = []
        for wtxt in text.split():
            cls = ' class="k"' if _norm(wtxt) in nkw else ""
            parts.append(f'<span{cls}>{self.esc(wtxt)}</span>')
        self._cta_html.append(
            f'<div class="cta" id="{cid}" style="opacity:0">'
            f'<div class="cta_text">{" ".join(parts)}</div></div>')
        self.js(f'tl.set("#{cid}", {{opacity: 1}}, {t_in:.2f});')
        self.js(f'tl.set("#{cid}", {{opacity: 0}}, {t_out:.2f});')

    def title_card(self, cid, lines, keywords=(), where="top"):
        """LEGACY letterbox cards."""
        assert self.engine == "letterbox"
        assert where in ("top", "bottom")
        spec = self.spec
        nkw = set(_norm(k) for k in keywords)
        rendered = []
        for ln in lines:
            parts = []
            for wtxt in ln.split():
                cls = ' class="k"' if _norm(wtxt) in nkw else ""
                parts.append(f'<span{cls}>{self.esc(wtxt)}</span>')
            rendered.append(" ".join(parts))
        fs = spec["px"] if where == "top" else spec["px_body"]
        band_top, band_bot = self.letterbox_band
        top = band_top // 2 - 110 if where == "top" else \
            band_bot + (1920 - band_bot) // 2 - 80
        self._cards_html.append(
            f'<div class="lbcard" id="{cid}" '
            f'style="top:{top}px;font-size:{fs}px">'
            f'{"<br>".join(rendered)}</div>')

    def _letterbox_bars(self):
        band_top, band_bot = self.letterbox_band
        return (f'<div class="lbbar" style="top:0;height:{band_top}px"></div>'
                f'<div class="lbbar" style="top:{band_bot}px;'
                f'height:{1920 - band_bot}px"></div>')

    # ---------- build ----------
    def build(self, out_html):
        assert self._cur is None, \
            f"scene {self._cur['id']} was never closed with end_scene()"
        if self.engine == "vector":
            n_caps = len(self._caps_html)
            vec_svg = ("<svg id=\"vec\" viewBox=\"0 0 1080 1920\" "
                       "width=\"1080\" height=\"1920\">"
                       + "".join(svg for _, svg, _, _ in self._beats)
                       + "</svg>")
            cam_inner = vec_svg
            caps_css = self._karaoke_css()
        elif self.engine == "letterbox":
            n_caps = 0
            cam_inner = "\n".join(self._scenes_html)
            caps_css = ""
            self._letterbox_bars()
        else:
            n_caps = self._captions()
            cam_inner = "\n".join(self._scenes_html)
            caps_css = self._legacy_cap_css()
        self.js(f'tl.to("#stage", {{opacity: 1, duration: 0.01}}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = cam_inner
        caps = "\n".join(self._caps_html)
        heroes = "\n".join(self._hero_html)
        ctas = "\n".join(self._cta_html)
        cards = "\n".join(self._cards_html)
        legacy = ("<svg id=\"legacy\" viewBox=\"0 0 1080 1920\" "
                  "width=\"1080\" height=\"1920\">"
                  + "".join(self._legacy_html) + "</svg>"
                  if self._legacy_html else "")
        timeline = "\n".join(self._js)
        lb = self._letterbox_bars() if self.engine == "letterbox" else ""
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: 'Poppins'; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: 'Poppins'; src: url(Poppins-Bold.ttf); font-weight: 700; }}
@font-face {{ font-family: 'Zilla Slab'; src: url(ZillaSlab-Bold.ttf); font-weight: 700; }}
@font-face {{ font-family: 'Caprasimo'; src: url(Caprasimo-Regular.ttf); }}
@font-face {{ font-family: 'Open Sans BI'; src: url(OpenSans-BoldItalic.ttf); font-weight: 700; font-style: italic; }}
html,body {{ margin: 0; padding: 0; background: {BG}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {BG}; overflow: hidden; }}
#cam {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  transform-origin: 540px 960px; }}
#vec {{ position: absolute; left: 0; top: 0; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
.scene video {{ width: 1080px; height: 1920px; object-fit: cover; }}
#flash {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  background: #FFFFFF; opacity: 0; }}
#dippink {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  background: #E845C8; opacity: 0; }}
#dipwhite {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  background: #FFFFFF; opacity: 0; }}
#caps {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
#hero_layer {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; pointer-events: none; }}
#cta_layer {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; pointer-events: none; }}
{caps_css}
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
<div id="cam">
{body}
{legacy}
</div>
<div id="flash" data-layout-allow-occlusion="flash-cut"></div>
<div id="dippink" data-layout-allow-occlusion="dip-dissolve"></div>
<div id="dipwhite" data-layout-allow-occlusion="dip-dissolve"></div>
<div id="caps">
{caps}
</div>
<div id="hero_layer">
{heroes}
</div>
<div id="cta_layer">
{ctas}
</div>
{lb}
{cards}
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
              f"{len(self._beats)} beats, {n_caps} captions, "
              f"engine={self.engine}")

    def _karaoke_css(self):
        return """
.kara { position: absolute; left: 0; width: 1080px; height: 1920px; }
.kline { position: absolute; left: 0; width: 1080px; text-align: center;
  font-family: 'Poppins', sans-serif; font-size: 48px; line-height: 1.18;
  white-space: nowrap; }
.kara.mv2 .kline { font-family: 'Zilla Slab', serif; font-size: 50px;
  font-weight: 700; }"""

    def _legacy_cap_css(self):
        spec = self.spec
        shadow_css = (f"text-shadow: {spec['shadow']};" if spec["shadow"]
                      else "")
        return f"""
.cap {{ position: absolute; left: 0; width: 1080px; top: {spec['div_top']}px; line-height: 1;
  text-align: center; font-family: '{spec['family']}', serif; font-size: {spec['px']}px;
  color: {spec['body']}; {shadow_css} white-space: nowrap; }}
.cap .k {{ color: {spec['gold']}; }}
.hero {{ position: absolute; left: 0; width: 1080px;
  text-align: center; font-weight: 400; line-height: 1; }}
.cta {{ position: absolute; left: 0; width: 1080px; top: 1230px; text-align: center; }}
.cta_text {{ font-family: '{spec['family']}', serif; font-size: {spec['px']}px;
  color: {spec['body']}; {shadow_css} }}
.cta_text .k {{ color: {spec['gold']}; }}
.lbbar {{ position: absolute; left: 0; width: 1080px; background: {BG}; }}
.lbcard {{ position: absolute; left: 0; width: 1080px; text-align: center;
  font-family: 'Open Sans BI', sans-serif; font-weight: 700; font-style: italic;
  color: {spec['body']}; line-height: 1.25; padding: 0 60px; box-sizing: border-box; }}
.lbcard .k {{ color: {spec['gold']}; }}"""
