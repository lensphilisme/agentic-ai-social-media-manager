#!/usr/bin/env python3
"""colored-pencil template engine.

Builds grammar-faithful colored-pencil illustration videos (see README.md):
warm paper background (any color, cream default), a hand-lettered title at
the top that stays for the whole video, one generated colored-pencil
illustration per beat with a gentle Ken Burns push-in, soft crossfades
between beats, and one-line hand-lettered captions synced to word timings.

Usage:
    from template import Film
    film = Film(title="The Morning Paradox", duration=16.0,
                words_json="example_words.json", paper_color="#F6EEDC")
    film.caption("c1", 0, 5, "We set the alarm for five.")
    film.scene("s1", "beat1-alarm.png", mode="cutout",
               t_in=0.0, t_out=5.5, kb="in")
    film.build("index.html")

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS. Initial hidden states
are baked into the HTML at creation (inline opacity:0) -- never rely on a
tween's from-values to hide anything, because HyperFrames captures by
seeking and a tween's from-state does not apply before its start time.
Word-color changes (karaoke mode) are LONG tweens with a SNAP ease that run
to the end of the timeline -- short color tweens and tl.set color changes
do not survive seek capture (verified 2026-11-01).
"""
import json
import os

from PIL import ImageFont

W, H = 1080, 1920

# ---- palette (measured from the reference frames) ----
PAPER_DEFAULT = "#F6EEDC"   # warm cream paper
INK = "#3B2A20"             # dark warm brown -- title + captions
PENCIL_GRAY = "#9A8B7A"     # caption pre-speech (karaoke mode only)
TERRA = "#C97B5E"           # keyword ignition color (karaoke mode)
# Pencil-box accent colors, for the optional multi-color title variant:
PENCIL_BOX = ["#7A9BB5", "#C97B5E", "#9DB98A", "#D9B45B", "#C98A8A",
              "#8A7BA8"]

# ---- layout grid (1080x1920, full-frame paper) ----
TITLE_FS = 72               # Virgil, all caps
TITLE_Y = 250               # title line center (zone y 120-300)
TITLE_TRACKING = 2          # letter-spacing px
TITLE_MAXW = 960            # title must fit in one line
CAP_FS = 54                 # Virgil, sentence case
CAP_Y = 1700                # caption line center (zone y 1620-1780)
CAP_MAXW = 960              # caption must fit in ONE line, never wrapped
ILL_X, ILL_Y = 60, 340      # illustration zone top-left
ILL_W, ILL_H = 960, 1220    # illustration zone size (ends y 1560)

KB_SCALE = 1.06             # Ken Burns push-in end scale (1.00 -> 1.06)
FADE = 0.6                  # scene crossfade duration (seconds)

EXPAND = {"1": "one", "%": "percent"}


def _norm(w):
    w = w.lower().strip(".,!?;:'\"")
    return EXPAND.get(w, w)


class Film:
    def __init__(self, title, duration, words_json, assets_dir=None,
                 paper_color=PAPER_DEFAULT, title_color=INK,
                 title_colors=None, karaoke=False):
        """title_colors: optional list of hex colors cycled per letter for
        the multi-color title variant. karaoke: optional per-word ignition
        (words start pencil-gray, ignite to ink on their spoken beat)."""
        self.title = title
        self.duration = duration
        self.paper = paper_color
        self.title_color = title_color
        self.title_colors = title_colors
        self.karaoke = karaoke
        if assets_dir is None:
            assets_dir = os.path.dirname(os.path.abspath(__file__))
        self.assets_dir = assets_dir
        self.words = json.load(open(words_json))
        self._js = []
        self._html = []
        self._caps = []   # (cid, a, b, wlist, kws)
        # Wave 39: a long autonomous title asserted and killed the
        # whole render. Shrink the title face until it fits one line
        # (floor 40px; beyond that the planner's short label applies).
        self.title_fs = TITLE_FS
        while self.title_fs > 40:
            self._font_title = ImageFont.truetype(
                f"{assets_dir}/Virgil.ttf", self.title_fs)
            tw = self._font_title.getlength(title.upper()) \
                + TITLE_TRACKING * max(0, len(title) - 1)
            if tw <= TITLE_MAXW:
                break
            self.title_fs -= 4
        self._font_cap = ImageFont.truetype(
            f"{assets_dir}/Virgil.ttf", CAP_FS)

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ---------- scenes ----------
    def scene(self, sid, img, mode="cutout", t_in=0.0, t_out=5.0,
              kb="in", kb_scale=KB_SCALE, fade=FADE):
        """One illustrated beat.

        img: file name (copied into the build dir by the script).
        mode: "cutout" -- transparent PNG, contained in the illustration
            zone on the paper; "full" -- full-bleed scene image, cover-fit
            in the zone (cropped to 960x1220).
        kb: "in" (1.00 -> kb_scale), "out" (kb_scale -> 1.00), "none".
        Crossfade: pass t_in of the next scene = t_out of this one - fade
        so the fades overlap (soft dissolve, no black gap).
        """
        assert mode in ("cutout", "full"), f"bad mode {mode!r}"
        assert kb in ("in", "out", "none"), f"bad kb {kb!r}"
        fit = "contain" if mode == "cutout" else "cover"
        # Opacity is baked hidden at creation (seek-safe); the Ken Burns
        # scale lives on the inner .kb div so fade and zoom never fight.
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<div class="kb" id="{sid}kb">'
            f'<img src="{img}" style="object-fit:{fit}" alt=""></div></div>')
        self.js(f'tl.to("#{sid}", {{opacity: 1, duration: {fade}}}, '
                f'{t_in});')
        self.js(f'tl.to("#{sid}", {{opacity: 0, duration: {fade}}}, '
                f'{t_out - fade:.2f});')
        if kb == "in":
            self.js(f'tl.fromTo("#{sid}kb", {{scale: 1.0}}, '
                    f'{{scale: {kb_scale}, duration: {t_out - t_in:.2f}, '
                    f'ease: "sine.inOut"}}, {t_in});')
        elif kb == "out":
            self.js(f'tl.fromTo("#{sid}kb", {{scale: {kb_scale}}}, '
                    f'{{scale: 1.0, duration: {t_out - t_in:.2f}, '
                    f'ease: "sine.inOut"}}, {t_in});')

    # ---------- captions ----------
    def caption(self, cid, a, b, text, keywords=()):
        wlist = text.split()
        assert (b - a + 1) == len(wlist), \
            f"{cid}: whisper range {b-a+1} != {len(wlist)} words"
        # ONE line, never wrapped: the whole line must fit the caption zone.
        w = self._font_cap.getlength(text)
        assert w <= CAP_MAXW, \
            (f"{cid}: caption {w:.0f}px > {CAP_MAXW}px at {CAP_FS}px -- "
             f"shorten the line, never wrap it: {text!r}")
        self._caps.append((cid, a, b, wlist, tuple(keywords)))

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
            parts = []
            for wi in range(a, b + 1):
                cls = ' class="pk"' if self.karaoke else ""
                parts.append(f'<span id="w{wi}"{cls}>'
                             f'{self.esc(wlist[wi - a])}</span>')
            self._html.append(
                f'<div class="cap" id="{cid}" style="opacity:0">'
                f'{" ".join(parts)}</div>')
            tin = max(0, self.words[a]["s"] - 0.35)
            tout = self.words[b]["e"] + 0.15
            spans.append([cid, tin, tout, a, b, nkw])
        # contiguous captions: old fully gone <=0.2s after the new arrives
        for i in range(len(spans) - 1):
            if spans[i][2] > spans[i + 1][1] + 0.15:
                spans[i][2] = spans[i + 1][1] + 0.15
        for (cid, tin, tout, a, b, nkw) in spans:
            self.js(f'tl.to("#{cid}", {{opacity: 1, duration: 0.3}}, '
                    f'{tin:.2f});')
            # fade-out STARTS at tout-duration (never ghost over the next)
            self.js(f'tl.to("#{cid}", {{opacity: 0, duration: 0.2}}, '
                    f'{tout - 0.2:.2f});')
            if not self.karaoke:
                continue
            # SNAP-ease color tweens, one per word, running to the END of
            # the timeline: a completed color tween does not survive seek
            # capture, so no color tween may ever complete mid-timeline.
            for wi in range(a, b + 1):
                s = self.words[wi]["s"]
                col = TERRA if _norm(dw[wi]) in nkw else INK
                self.js(f'tl.to("#w{wi}", {{color: "{col}", '
                        f'duration: {self.duration - s:.2f}, ease: SNAP}}, '
                        f'{s:.2f});')

    # ---------- build ----------
    def _title_html(self):
        text = self.title.upper()
        if self.title_colors:
            letters = "".join(
                f'<span style="color:{self.title_colors[i % len(self.title_colors)]}">'
                f'{self.esc(ch)}</span>' if ch != " " else " "
                for i, ch in enumerate(text))
        else:
            letters = self.esc(text)
        return (f'<div class="title" id="title" style="opacity:0">'
                f'{letters}</div>')

    def build(self, out_html):
        self._karaoke()
        # Title: soft fade in, stays the whole video, fades out with the
        # final scene (the video ends on bare paper).
        self.js('tl.to("#title", {opacity: 1, duration: 0.8}, 0.3);')
        self.js(f'tl.to("#title", {{opacity: 0, duration: 0.8}}, '
                f'{self.duration - 1.2:.2f});')
        self.js('tl.to("#stage", {opacity: 1, duration: 0.01}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join([self._title_html()] + self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Virgil; src: url(Virgil.ttf); }}
html,body {{ margin: 0; padding: 0; background: {self.paper}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {self.paper}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
.kb {{ position: absolute; left: {ILL_X}px; top: {ILL_Y}px; width: {ILL_W}px; height: {ILL_H}px; overflow: hidden; }}
.kb img {{ width: 100%; height: 100%; }}
.title {{ position: absolute; left: 0; width: 1080px; top: {TITLE_Y}px; transform: translateY(-50%);
  text-align: center; font-family: Virgil, cursive; font-size: {self.title_fs}px; letter-spacing: {TITLE_TRACKING}px;
  color: {self.title_color}; }}
.cap {{ position: absolute; left: 0; width: 1080px; top: {CAP_Y}px; transform: translateY(-50%);
  text-align: center; font-family: Virgil, cursive; font-size: {CAP_FS}px; line-height: 1.15;
  color: {INK}; white-space: nowrap; }}
.cap span.pk {{ color: {PENCIL_GRAY}; }}
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
{body}
</div>
<script src="gsap.min.js"></script>
<script>
const SNAP = t => t <= 0 ? 0 : 1;
const tl = gsap.timeline();
{timeline}
window.__timelines = {{main: tl}};
</script>
</body></html>"""
        open(out_html, "w").write(html)
        print(f"{out_html}: {len(self._js)} timeline statements, "
              f"{len(self._caps)} captions")
