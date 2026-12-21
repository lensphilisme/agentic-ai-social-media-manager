#!/usr/bin/env python3
"""stick-toon template engine.

Builds grammar-faithful cartoon stick-figure gag videos (see README.md):
caption-driven micro-stories, flat color washes, generated stick-toon
characters (sprite-sheet cells, peg-registered), expression-swap acting,
and physical reactions (shake / hop / flop / rise). 1080x1920, 30fps.

Usage:
    from template import Film
    film = Film(title="Dave vs Monday Morning", duration=16.0,
                assets_dir="../_shared", sprites_dir="assets", seed=7)
    film.close_scene("bedroom", motifs.m_wash("#2B3A67") + motifs.m_bed(...))
    film.fade("bedroom", 0, 0.4, 1)
    film.character("dave", x=540, y=1330, h=760, default="sleepy")
    film.caption("c1", 0.3, 3.8, "monday. 6am.", punch=("6am.",))
    film.flop("dave", 12.3)
    film.express("dave", "shocked", 8.8, pop=True)
    film.build("index.html")

Fixed beat timings (no whisper): every beat lands on the bpm grid, and
render_click_track() writes an audible click track for muxing so the
gag syncs to something you can hear. A TTS voiceover wav can be muxed
instead / as well -- see README.

All motion is declarative GSAP (seek-safe for HyperFrames): no onUpdate,
no tl.call for visual state, no Math.random in JS (seeded here in Python).
Tween targets are ABSOLUTE scene coordinates tracked by the engine --
never "+=" on elements that carry transforms (iron rule).
"""
import base64
import math
import os
import random
import wave
import struct
from PIL import ImageFont

try:  # package import (templates.stick_toon.template)
    from templates.stick_toon.motifs import (
        m_character_stack, m_caption_html, m_zzz_html, fx_zzz,
        CELL as M_CELL, FEET_FRAC as M_FEET_FRAC)
except ImportError:  # run as a script from the template dir
    from motifs import (
        m_character_stack, m_caption_html, m_zzz_html, fx_zzz,
        CELL as M_CELL, FEET_FRAC as M_FEET_FRAC)

W, H = 1080, 1920
FPS = 30

INK = "#23233B"      # outline / caption stroke
PAPER = "#FFFFFF"
PUNCH = "#FFD93D"    # punchline word color
CAP_Y = 1560         # caption block center (lower third)
CAP_FS = 76          # Poppins Bold
CAP_MAXW = 880

CELL = 900           # sprite cells are CELL x CELL px, feet at FEET_Y
FEET_Y = 880


def _b64(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


class Film:
    def __init__(self, title, duration, assets_dir="../_shared",
                 sprites_dir="assets", expressions=("sleepy", "happy",
                 "shocked", "sad", "determined"), seed=7, bpm=120):
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        self.sprites_dir = sprites_dir
        self.expressions = expressions
        self.bpm = bpm
        self.beat = 60.0 / bpm
        random.seed(seed)
        self._js = []
        self._html = []
        self._chars = {}   # cid -> dict(tx, ty, rot, scale, shown, cur)
        self._props = {}
        self._font = ImageFont.truetype(f"{assets_dir}/Poppins-Bold.ttf",
                                        CAP_FS)

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def get_pose(self, tid):
        """Absolute transform state tracked by the engine: (tx, ty, rot)."""
        c = self._chars.get(tid) or self._props.get(tid)
        return (c["tx"], c["ty"], c["rot"])

    def set_pose(self, tid, tx, ty, rot):
        c = self._chars.get(tid) or self._props.get(tid)
        c["tx"], c["ty"], c["rot"] = tx, ty, rot

    # ---------- scenes (background washes + per-scene props) ----------
    def close_scene(self, sid, inner_html):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">{inner_html}'
            f'</div>')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    # ---------- global props (cross scene boundaries) ----------
    def prop(self, pid, html):
        """Register a prop built by a motifs builder. `html` must be the
        builder's return string whose outer element id is `pid` (motif
        builders take pid= explicitly). The prop starts hidden."""
        assert f'id="{pid}"' in html, f"prop html outer id != {pid}"
        self._html.append(
            f'<div id="propwrap_{pid}" style="opacity:0">{html}</div>')
        self._props[pid] = {"tx": 0, "ty": 0, "rot": 0, "sel": f"#{pid}"}

    def _prop_sel(self, pid):
        return self._props[pid]["sel"]

    def prop_show(self, pid, t, dur=0.35):
        sel = self._prop_sel(pid)
        self.js(f'tl.set("#propwrap_{pid}", {{opacity: 1}}, {t:.3f});')
        self.js(f'tl.fromTo("{sel}", {{scale: 0.4}}, '
                f'{{scale: 1, duration: {dur}, '
                f'ease: "back.out(1.8)", transformOrigin: "50% 80%"}}, {t});')

    def prop_hide(self, pid, t, dur=0.25):
        self.js(f'tl.to("#propwrap_{pid}", {{opacity: 0, '
                f'duration: {dur}}}, {t});')

    # ---------- characters ----------
    def character(self, cid, x, y, h, default="sleepy"):
        """Register a stick-toon character. (x, y) = feet anchor in px,
        h = character height in px. All expression cells are stacked <img>s;
        only `default` is visible. The .char div is positioned so that at
        transform (0,0,0) the feet anchor sits at (x, y)."""
        assert default in self.expressions
        srcs = {}
        for e in self.expressions:
            p = os.path.join(self.sprites_dir, f"dave_{e}.png")
            srcs[e] = _b64(p)
        self._html.append(
            m_character_stack(cid, srcs, x, y, h, default=default))
        scale = h / FEET_Y  # feet at FEET_Y px in the CELL box
        self._chars[cid] = {"tx": 0, "ty": 0, "rot": 0, "scale": scale,
                            "shown": False, "cur": default, "x": x, "y": y}

    def _char_sel(self, cid):
        return f"#char_{cid}"

    def _ensure_shown(self, cid, t):
        c = self._chars[cid]
        if not c["shown"]:
            self.js(f'tl.to("{self._char_sel(cid)}", {{opacity: 1, '
                    f'duration: 0.25}}, {t});')
            c["shown"] = True

    def express(self, cid, expr, t, pop=False):
        """Swap expression. pop=True adds a quick squash-pop on the swap."""
        assert expr in self.expressions, f"unknown expression {expr}"
        c = self._chars[cid]
        self._ensure_shown(cid, t)
        if expr == c["cur"] and not pop:
            return
        old = c["cur"]
        self.js(f'tl.set("#char_{cid}_{old}", {{opacity: 0}}, {t:.3f});')
        self.js(f'tl.set("#char_{cid}_{expr}", {{opacity: 1}}, {t:.3f});')
        if pop:
            self.js(f'tl.fromTo("#char_{cid}_{expr}", '
                    f'{{scale: 1.22}}, {{scale: 1, duration: 0.28, '
                    f'ease: "back.out(2.2)"}}, {t:.3f});')
        c["cur"] = expr

    def move(self, cid, t0, dur, x, y, ease="power2.inOut"):
        """Move the feet anchor to absolute (x, y)."""
        c = self._chars[cid]
        self._ensure_shown(cid, t0)
        ntx = c["tx"] + (x - c["x"])
        nty = c["ty"] + (y - c["y"])
        self.js(f'tl.to("{self._char_sel(cid)}", {{x: {ntx:.1f}, '
                f'y: {nty:.1f}, duration: {dur}, ease: "{ease}"}}, {t0});')
        c["tx"], c["ty"], c["x"], c["y"] = ntx, nty, x, y

    def rotate(self, cid, t0, dur, rot, ease="power3.out"):
        """Absolute rotation about the feet anchor (transformOrigin 50%/100%
        is baked into .char CSS)."""
        c = self._chars[cid]
        self._ensure_shown(cid, t0)
        self.js(f'tl.to("{self._char_sel(cid)}", {{rotation: {rot}, '
                f'duration: {dur}, ease: "{ease}"}}, {t0});')
        c["rot"] = rot

    # ----- reaction verbs (canned, seek-safe, absolute targets) -----
    def shake(self, tid, t, dur=0.45, amp=22):
        """Horizontal shudder about the current pose. Bounded repeats."""
        sel = self._char_sel(tid) if tid in self._chars else self._prop_sel(tid)
        tx, ty, rot = self.get_pose(tid)
        n = 6
        step = dur / (n + 1)
        self.js(f'tl.to("{sel}", {{x: {tx+amp}, duration: {step:.3f}, '
                f'ease: "none"}}, {t:.3f});')
        for i in range(n):
            sign = -1 if i % 2 == 0 else 1
            self.js(f'tl.to("{sel}", {{x: {tx+sign*amp:.1f}, '
                    f'duration: {step:.3f}, ease: "none"}}, '
                    f'{t+(i+1)*step:.3f});')
        self.js(f'tl.to("{sel}", {{x: {tx:.1f}, duration: {step:.3f}, '
                f'ease: "none"}}, {t+dur:.3f});')

    def hop(self, cid, t, height=140, dur=0.55):
        """Jump arc: up on power2.out, down on power2.in. Arcs, not lines."""
        sel = self._char_sel(cid)
        tx, ty, rot = self.get_pose(cid)
        self._ensure_shown(cid, t)
        self.js(f'tl.to("{sel}", {{y: {ty-height:.1f}, duration: {dur/2:.3f}, '
                f'ease: "power2.out"}}, {t:.3f});')
        self.js(f'tl.to("{sel}", {{y: {ty:.1f}, duration: {dur/2:.3f}, '
                f'ease: "power2.in"}}, {t+dur/2:.3f});')
        # tiny squash on landing
        self.js(f'tl.to("{sel}", {{scaleY: 0.92, duration: 0.08}}, '
                f'{t+dur:.3f});')
        self.js(f'tl.to("{sel}", {{scaleY: 1, duration: 0.18, '
                f'ease: "back.out(3)"}}, {t+dur+0.08:.3f});')

    def flop(self, cid, t, dur=0.5, direction=-1):
        """Fall over flat: rotate about the feet to +/-90 with a thud."""
        c = self._chars[cid]
        self._ensure_shown(cid, t)
        tx, ty, rot = self.get_pose(cid)
        self.js(f'tl.to("{self._char_sel(cid)}", '
                f'{{rotation: {direction*90}, y: {ty+26:.1f}, '
                f'duration: {dur}, ease: "power2.in"}}, {t:.3f});')
        # thud bounce, bounded
        self.js(f'tl.to("{self._char_sel(cid)}", {{y: {ty+26:.1f}, '
                f'duration: 0.09, yoyo: true, repeat: 1}}, {t+dur:.3f});')
        c["rot"] = direction * 90
        c["ty"] = ty + 26

    def rise(self, cid, t, dur=0.45):
        """Snap back upright from a flop."""
        c = self._chars[cid]
        self._ensure_shown(cid, t)
        tx, ty, rot = self.get_pose(cid)
        self.js(f'tl.to("{self._char_sel(cid)}", {{rotation: 0, '
                f'y: {ty-26:.1f}, duration: {dur}, ease: "back.out(1.6)"}}, '
                f'{t:.3f});')
        c["rot"] = 0
        c["ty"] = ty - 26

    # ----- floating Zzz -----
    def zzz(self, zid, x, y, t0, n=3, gap=0.55, rise_px=150, dur=1.7):
        """Sleep Z's drifting up-right and fading. Real tweens, seek-safe."""
        self._html.append(m_zzz_html(zid, x, y, n=n))
        fx_zzz(self, zid, t0, n=n, gap=gap, rise_px=rise_px, dur=dur)

    # ---------- captions ----------
    def _break_lines(self, wlist):
        lines, cur, cw = [], [], 0.0
        for wtxt in wlist:
            ww = self._font.getlength(wtxt)
            sp = self._font.getlength(" ") if cur else 0
            if cur and cw + sp + ww > CAP_MAXW:
                lines.append(cur)
                cur, cw = [wtxt], ww
            else:
                cur.append(wtxt)
                cw += sp + ww
        if cur:
            lines.append(cur)
        assert len(lines) <= 2, f"caption needs {len(lines)} lines: {wlist}"
        return [" ".join(l) for l in lines]

    def caption(self, cid, t0, t1, text, punch=()):
        """Block caption for a beat. punch=() marks punchline words (words
        are matched case-insensitively, punctuation-insensitive)."""
        wlist = text.split()
        raw_lines = self._break_lines(wlist)
        lines = [self.esc(l) for l in raw_lines]
        # Wave 118: a single very long word cannot wrap and clipped
        # at both edges at CAP_FS. Shrink the caption face until the
        # widest line fits CAP_MAXW (floor 38px; overflow-wrap in
        # m_caption_html is the backstop past the floor).
        widest = max((self._font.getlength(l) for l in raw_lines),
                     default=0)
        font_size = CAP_FS
        if widest > CAP_MAXW:
            font_size = max(38, int(CAP_FS * CAP_MAXW / widest))
        self._html.append(m_caption_html(cid, lines, punch=punch,
                                         font_size=font_size))
        self.js(f'tl.fromTo("#{cid}", {{opacity: 0, y: 34, scale: 0.94}}, '
                f'{{opacity: 1, y: 0, scale: 1, duration: 0.3, '
                f'ease: "back.out(1.7)"}}, {t0:.3f});')
        # Fade-out ends at t1; the autonomous build ends the window
        # 0.12s past the beat boundary so the caption holds full
        # opacity to the boundary and exits fast while the next
        # pops in (Wave 118: 0.2s exit double-printed captions).
        self.js(f'tl.to("#{cid}", {{opacity: 0, y: -18, duration: 0.12}}, '
                f'{t1-0.12:.3f});')

    # ---------- beat grid + audible click track ----------
    def beat_grid(self, n_beats):
        return [round(i * self.beat, 3) for i in range(n_beats + 1)]

    def render_click_track(self, path, accent_every=8, gain=0.5):
        """Write a 120bpm-style click WAV: soft tick every beat, deeper
        thump on scene accents. Mux under the render with ffmpeg."""
        sr = 44100
        n = int(self.duration * sr)
        data = [0.0] * n

        def blip(at, freq, ms, amp):
            s0 = int(at * sr)
            m = int(ms * sr / 1000)
            for i in range(m):
                if s0 + i < n:
                    env = 1 - i / m
                    data[s0 + i] += amp * env * env * math.sin(
                        2 * math.pi * freq * i / sr)

        b = 0
        while b * self.beat < self.duration:
            accent = (b % accent_every == 0)
            if accent:
                blip(b * self.beat, 880, 90, 0.6 * gain)
            else:
                blip(b * self.beat, 2200, 28, 0.32 * gain)
            b += 1
        with wave.open(path, "w") as wv:
            wv.setnchannels(1)
            wv.setsampwidth(2)
            wv.setframerate(sr)
            wv.writeframes(struct.pack(
                "<" + "h" * n,
                *(int(max(-1, min(1, v)) * 32767) for v in data)))
        print(f"{path}: {b} beats, {self.duration}s click track")

    # ---------- build ----------
    def build(self, out_html):
        self.js(f'tl.to("#stage", {{opacity: 1, duration: 0.01}}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: #101020; }}
#stage {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; z-index: 0; }}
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
              f"{len(self._chars)} characters")
