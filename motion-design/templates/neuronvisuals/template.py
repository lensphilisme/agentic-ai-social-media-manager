#!/usr/bin/env python3
"""template.py -- neuronvisuals template engine (Film: the composition surface).

Silent 3D morality plays (see README.md and ../neuronvisuals-study/STUDY-01.md):
near-black void stage, one soft spotlight pool, white clay mannequin figures
(2D SVG, baked vertical-gradient shading -- NO live SVG filters), pixel type
(Silkscreen, anti-aliased, ALL CAPS), one meaning color, labeled contrast
driven by diegetic tickers/HUD, slapstick payoff, twist-closer, hold + fade.
No voiceover, no karaoke, no SFX -- one continuous music bed. NO WATERMARK.

Usage:
    from template import Film
    import motifs  # attaches the 8 scene devices as film.m_*
    film = Film(title="...", duration=12.0, assets_dir="../_shared", seed=7)
    film.stage()
    svg = film.m_split_duet("nv", "LIFTER", "WAITER")
    svg += film.figure("lf", 270, 1250, H=320)
    film.scene("A", svg)
    film.build("index.html")

All motion is declarative GSAP (seek-safe for HyperFrames): real tweens or
precomputed tl.set() only -- no onUpdate, no tl.call for visual state, no
Math.random in JS (seeded random.Random in Python). Initial hidden states
are baked at creation. Joint groups rotate about their constructed local
origin via px transformOrigin over stabilizer-circle-pinned bboxes (see
figures.py) -- never svgOrigin, never percentage origins.

`from template import Film` is the single import surface: figures, hud,
camera, transitions, fx and motifs are re-exported/bound here.
"""
import random
import re
from PIL import ImageFont

import figures
import hud as hud_mod
import camera as camera_mod
import transitions as transitions_mod
import fx as fx_mod
from figures import _n

W, H = 1080, 1920

# ---- color tokens (measured, STUDY-01.md) ----
BG = "#050505"            # void black
FIGURE_LIT = "#FEFDFC"    # hero highlight
FIGURE_MID = "#C9C7C5"    # gradient stop
FIGURE_SHADOW = "#7F7D7B" # gradient foot
FIGURE_DIM = "#B2B2B4"    # losing side / background cast (~60%), no glow
MEANING_RED = "#E83A30"   # default meaning color
MEANING_SHADE = "#B31F17" # shaded red
GOLD = "#E8C547"          # meaning-color override (reel 3)
AMBER = "#F5A623"         # meaning-color override (reel 11)
ORANGE = "#C76327"        # basketball orange -- diegetic prop only
DIRT = "#322B24"          # cross-section sets
ICE = "#202428"           # rink sets
WHITE = "#FFFFFF"
OUTLINE = "#141414"

THESIS_MAXW = 750


class Layout:
    """Layout bands -- LOOKS-STUDY.md hard numbers (measured, not guessed).

    The frame is three horizontal territories that NEVER mix:
      top band    y 290-750 : ALL text (captions, labels, tickers, bubbles).
                              y 0-290 is ALWAYS empty black.
      figure zone y 380-1500: figures act here; heads stay below y=380
                              while text is up top (min gap 90px).
      floor       y = 1440  : feet land here; reflections fade by ~1700;
                              bottom ~310px (y>1610) stays empty black.

    Label/ticker positions are NEVER hardcoded in builders -- they come
    from here or from explicit author placement inside the bands."""

    def __init__(self, left_cx=270, right_cx=810, divider_x=540,
                 floor_y=1440, figure_H=518,
                 caption_baseline=350, label_pinned_y=325,
                 ticker_band=(420, 750),
                 top_empty=290, bottom_empty=1610,
                 min_text_head_gap=90, lane_label_drop=146,
                 hud_margin=48):
        self.left_cx = left_cx
        self.right_cx = right_cx
        self.divider_x = divider_x
        self.floor_y = floor_y            # feet land here (study: 1410-1485)
        self.figure_H = figure_H          # default hero height (0.27H = 518)
        self.caption_baseline = caption_baseline  # caption band 290-370
        self.label_pinned_y = label_pinned_y      # labels w/o caption: ~325
        self.ticker_band = ticker_band    # tickers/HUD live in 420-750
        self.top_empty = top_empty        # y < 290: always empty black
        self.bottom_empty = bottom_empty  # y > 1610: always empty black
        self.min_text_head_gap = min_text_head_gap  # >= 90px, target 300+
        self.lane_label_drop = lane_label_drop      # lane labels: 146px
                                                    # below the feet
        self.hud_margin = hud_margin      # bubble edge margin (48px)

    def thesis_y(self):
        """Caption baseline -- inside the 290-370 caption band."""
        return self.caption_baseline

    def label_pos(self, side):
        """(cx, y) for side in left/right/center -- pinned labels live at
        ~325 (the caption band) when there is no caption."""
        cx = {"left": self.left_cx, "right": self.right_cx,
              "center": 540}[side]
        return (cx, self.label_pinned_y)

    def label_follow(self, head_top_y):
        """R5 overhead variant: label baseline = head top - 90px."""
        return head_top_y - self.min_text_head_gap

    def ticker_pos(self, x, y):
        """Explicit pass-through: the engine never invents a ticker
        position. The author places every ticker inside the 420-750 band
        (asserted at registration); FRAMES.md records the choice."""
        return (x, y)


class Film:
    def __init__(self, title, duration, assets_dir="../_shared", seed=7,
                 meaning_color=MEANING_RED, beat=1.0):
        if duration > 18:
            raise AssertionError(
                f"duration {duration}s > 18s hard ceiling (rank-11 exception)")
        if duration > 14:
            print(f"WARNING: duration {duration}s > 14s standard "
                  f"(rank-11 exception -- 18s max)")
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        self.meaning_color = meaning_color
        self.beat = beat
        self._rng = random.Random(seed)   # seeded; never global random
        self._js = []          # (statement, end_time)
        self._scene_parts = [] # svg strings inside g#camera
        self._ui = []          # svg strings inside svg#ui
        self._ui_top = []      # twist etc: above everything in svg#ui
        self._figs = {}        # pid -> {x, y, H, tilt, dim}
        self._tickers = {}
        self._counters = {}
        self._batteries = {}
        self._thoughts = {}
        self._scenes = {}
        self._zones = {}       # name -> {kind, rect}; enforced layout zones
        self._set_lock = {}    # pid -> {t0}; set-dressing lock registry
        self._cam = {"x": 0, "y": 0, "scale": 1}
        self._fonts = {}
        self._staged = False
        self._closer_done = False
        self._thesis = None
        self.layout = Layout()
        self.hud = hud_mod.HudKit(self)
        self.fx = fx_mod.FxKit(self)

    # ---------- low-level ----------
    def js(self, stmt, end):
        """Append a timeline statement. `end` (latest affected time) is
        REQUIRED -- build() asserts the latest tween end <= duration
        (the duration trap: a stray repeat/yoyo must fail LOUD here)."""
        self._js.append((stmt, end))

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def _up(self, s):
        return self.esc(s.upper())

    def _font_at(self, size):
        if size not in self._fonts:
            self._fonts[size] = ImageFont.truetype(
                f"{self.assets_dir}/Silkscreen-Regular.ttf", size)
        return self._fonts[size]

    # ---------- enforced layout zones (LOOKS-STUDY.md) ----------
    # The collision rule, observed with ZERO violations in 10 reels: text
    # never shares the figure's vertical band. Enforced here at build-
    # script time (fail LOUD), not suggested in docs.
    #
    # kinds: "top"      caption/labels/tickers/bubbles -- MUST sit inside
    #                    y 290-750 (top 0-290 always empty black)
    #        "figure"   rest-pose body bbox (registered by figure());
    #                    top inflated by the 90px min text-head gap
    #        "diegetic" counters ON props -- no band, but clear of figures
    #        "floor"    lane labels -- pinned ~146px BELOW the feet
    #        "follow"   R5 overhead labels -- baseline at head_top - 90
    # Conflicts checked: top<->figure, top<->top, diegetic<->figure,
    # floor<->figure, follow<->figure. Touching edges are legal; overlap
    # is a build error naming both zones.
    def register_zone(self, name, kind, x0, y0, x1, y1):
        assert kind in ("top", "figure", "diegetic", "floor", "follow"), kind
        assert name not in self._zones, f"zone {name!r} already registered"
        assert x1 > x0 and y1 > y0, f"zone {name!r}: empty rect"
        L = self.layout
        if kind == "top":
            assert y0 >= L.top_empty - 1e-6, (
                f"HUD ZONE {name!r}: top {y0:.0f}px enters the always-empty "
                f"top (y < {L.top_empty}) -- move it into the 290-750 band")
            assert y1 <= L.ticker_band[1] + 1e-6, (
                f"HUD ZONE {name!r}: bottom {y1:.0f}px leaves the text band "
                f"(y <= {L.ticker_band[1]}) -- text never shares the "
                f"figure's vertical band")
        # inflation per kind (figure's top carries the 90px min gap;
        # follow labels are pinned exactly at that boundary -- no extra
        # inflation, touching edges are legal)
        if kind == "figure":
            rect = (x0 - 24, y0 - L.min_text_head_gap, x1 + 24, y1 + 10)
        elif kind == "follow":
            rect = (x0, y0, x1, y1)
        else:
            rect = (x0 - 16, y0 - 16, x1 + 16, y1 + 16)
        for oname, o in self._zones.items():
            okind = o["kind"]
            pair = (kind, okind)
            check = (pair in (("top", "figure"), ("figure", "top"),
                              ("top", "top"),
                              ("diegetic", "figure"), ("figure", "diegetic"),
                              ("floor", "figure"), ("figure", "floor"),
                              ("follow", "figure"), ("figure", "follow")))
            if not check:
                continue
            ox0, oy0, ox1, oy1 = o["rect"]
            if rect[0] < ox1 and ox0 < rect[2] and \
                    rect[1] < oy1 and oy0 < rect[3]:
                raise AssertionError(
                    f"HUD COLLISION: {kind} zone {name!r} overlaps "
                    f"{okind} zone {oname!r} -- text never shares the "
                    f"figure's vertical band (LOOKS-STUDY.md: min gap 90px, "
                    f"target 300px+). Move one of them.")
        self._zones[name] = {"kind": kind, "rect": rect}

    def head_top(self, pid):
        """Rest-pose head top y for figure `pid` (feet y - 0.94H).
        Follow-labels pin to head_top(pid) - 90 (Layout.label_follow)."""
        b = self._figs[pid]
        return b["y"] - 0.94 * b["H"]

    # ---------- set-dressing lock ----------
    def set_piece(self, p, svg, t0=0.0):
        """Register a set-dressing piece (desk, slab, wall...). THE LOCK:
        once introduced, a set piece may NEVER fade, hide, or remove
        itself -- build() scans the timeline and fails LOUD on any
        opacity-0 targeting a locked pid (TALKER3 audit: tables
        appeared/vanished for no reason). The set persists across all
        beats and scenes. Returns the svg (author places it in the
        scene)."""
        assert p not in self._set_lock, f"set piece {p!r} already locked"
        self._set_lock[p] = {"t0": t0}
        return svg

    def _check_set_lock(self):
        for pid, meta in self._set_lock.items():
            t0 = meta["t0"]
            for stmt, _end in self._js:
                m = re.search(r'tl\.(to|set)\("#' + re.escape(pid) + r'"',
                              stmt)
                if not m:
                    continue
                if not re.search(r'opacit\w*:\s*0(?![\d.])', stmt):
                    continue
                if m.group(1) == "to":
                    raise AssertionError(
                        f"SET-DRESSING LOCK: {pid!r} was introduced at "
                        f"t={t0} but a tl.to fades it to opacity 0 "
                        f"({stmt.strip()[:90]}...). Once introduced, the "
                        f"set persists across all beats.")
                tm = re.search(r'\},\s*([0-9.]+)\)\s*;', stmt)
                t = float(tm.group(1)) if tm else 0.0
                if t > t0 + 1e-6:
                    raise AssertionError(
                        f"SET-DRESSING LOCK: {pid!r} was introduced at "
                        f"t={t0} but a tl.set hides it at t={t}. Once "
                        f"introduced, the set persists across all beats.")

    # ---------- stage ----------
    def stage(self):
        """Initialize the stage (idempotent). The script composes scene
        svg and passes it to film.scene(). build() inserts the camera-home
        set as the very first timeline statement."""
        self._staged = True

    def _stage_bg(self):
        # LOOKS-STUDY.md stage: wall/floor split at floor_y (1440); the
        # floor band 1440-1700 carries a sheen (texture comes from
        # props.floor(), per-scene); y>1700 falls back to void black.
        # Top 0-290 stays empty (vignette keeps it dark).
        fy = self.layout.floor_y
        return (
            f'<rect width="1080" height="1920" fill="{BG}"/>'
            f'<rect width="1080" height="{fy}" fill="#0A0A0A"/>'
            f'<rect y="{fy}" width="1080" height="{1920-fy}" fill="#080808"/>'
            f'<rect y="{fy}" width="1080" height="260" fill="#0D0D0D"/>'
            f'<defs>'
            f'<radialGradient id="spot" cx="50%" cy="50%" r="50%">'
            f'<stop offset="0" stop-color="#2A2A2A"/>'
            f'<stop offset="0.55" stop-color="#1B1B1B"/>'
            f'<stop offset="1" stop-color="#1B1B1B" stop-opacity="0"/>'
            f'</radialGradient>'
            f'<radialGradient id="vig" cx="50%" cy="46%" r="72%">'
            f'<stop offset="0.55" stop-color="{BG}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{BG}"/>'
            f'</radialGradient></defs>'
            f'<ellipse cx="540" cy="1080" rx="470" ry="360" fill="url(#spot)"/>'
            f'<line x1="0" y1="{fy}" x2="1080" y2="{fy}" stroke="#2A2A2A" '
            f'stroke-width="2" opacity="0.6"/>'
            f'<rect width="1080" height="1920" fill="url(#vig)"/>')
        # NOTE: no watermark. Ever. (user rule: steal the design grammar,
        # never the identity.)

    # ---------- captions ----------
    def _fit(self, lines, fs_start=40, fs_floor=18, maxw=THESIS_MAXW):
        fs = fs_start
        f = self._font_at(fs)
        while max(f.getlength(l) for l in lines) > maxw and fs > fs_floor:
            fs -= 2
            f = self._font_at(fs)
        return fs

    def thesis(self, text, t0=0.0, tout=None, y=None, fs=None):
        """OPTIONAL, schedulable thesis caption. Auto-fits to <=750px,
        cap-height 20-30px (fs 28-40 Silkscreen), ls 4-6px, centered at
        layout.thesis_y() (explicit y= overrides). Fade-in 0.3s at t0
        (baked opacity 0); if tout, fade-out STARTS at tout - 0.3.
        Two lines via "\\n" (block grows downward). Absent entirely in
        thesis-less videos (8/12 top reels) -- labels + action carry it."""
        lines = [self.esc(l) for l in text.upper().split("\n")]
        assert len(lines) <= 2, "thesis is one or two lines"
        if fs is None:
            fs = self._fit([l for l in text.upper().split("\n")])
        y = self.layout.thesis_y() if y is None else y
        s = ""
        for i, line in enumerate(lines):
            yy = y + i * fs * 1.35
            s += (f'<text id="thesis{i}" x="540" y="{_n(yy)}" '
                  f'text-anchor="middle" class="thesis" font-size="{fs}" '
                  f'letter-spacing="5" opacity="0">{line}</text>')
            self.js(f'tl.to("#thesis{i}", {{opacity: 1, duration: 0.3}}, '
                    f'{_n(t0)});', t0 + 0.3)
            if tout is not None:
                self.js(f'tl.to("#thesis{i}", {{opacity: 0, duration: 0.3}}, '
                        f'{_n(tout-0.3)});', tout)
        self._ui.append(s)
        self._thesis = {"y": y, "fs": fs, "lines": len(lines)}

    def twist(self, text, t, y=None):
        """M19 twist: second line fades/slides in BELOW the thesis
        (existing text does not move). Renders in svg#ui ABOVE tickers
        (covers them -- rank 1). Exempt from the zone system (it is the
        verdict, allowed to cover), but defaults into the top band."""
        if y is None:
            if self._thesis:
                th = self._thesis
                y = th["y"] + (th["lines"] - 1) * th["fs"] * 1.35 + 44
            else:
                y = 560
        fs = self._fit([text.upper()], fs_start=28)
        self._ui_top.append(
            f'<text id="twist" x="540" y="{_n(y+18)}" text-anchor="middle" '
            f'class="twist" font-size="{fs}" letter-spacing="4" '
            f'opacity="0">{self._up(text)}</text>')
        self.js(f'tl.to("#twist", {{opacity: 1, y: -18, duration: 0.3, '
                f'ease: "power2.out"}}, {_n(t)});', t + 0.3)

    # ---------- build ----------
    def build(self, out_html):
        if not self._staged:
            raise AssertionError("film.stage() was never called")
        self._check_set_lock()
        if not self._closer_done:
            transitions_mod.closer(self)  # default: fade at duration - 0.5
        # camera home FIRST: a pullback/zoom starting at t0=0 must win.
        self._js.insert(0, ('tl.set("#camera", {x: 0, y: 0, scale: 1}, 0);',
                            0))
        latest = max((end for _, end in self._js), default=0)
        assert latest <= self.duration + 1e-6, (
            f"TIMELINE OVERRUN: latest tween end {latest:.3f}s > duration "
            f"{self.duration}s -- bound every repeat/yoyo (duration trap)")
        scenes = "\n".join(self._scene_parts)
        ui = "\n".join(self._ui)
        ui_top = "\n".join(self._ui_top)
        timeline = "\n".join(stmt for stmt, _ in self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Silkscreen; src: url(Silkscreen-Regular.ttf); font-weight: 400; }}
html,body {{ margin: 0; padding: 0; background: {BG}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {BG}; overflow: hidden; }}
#world {{ position: absolute; left: 0; top: 0; }}
#ui {{ position: absolute; left: 0; top: 0; }}
#closer {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; background: #000; opacity: 0; }}
.thesis {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
.twist {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
.lbl {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
.hud {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
.thought {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
.prop {{ font-family: Silkscreen, monospace; fill: {WHITE}; }}
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
<svg id="world" width="1080" height="1920" viewBox="0 0 1080 1920">
{self._stage_bg()}
<g id="camera" data-layout-allow-overflow="true">
{scenes}
<rect id="dip" width="1080" height="1920" fill="#000000" opacity="0"/>
</g>
</svg>
<svg id="ui" width="1080" height="1920" viewBox="0 0 1080 1920">
{ui}
{ui_top}
</svg>
<div id="closer"></div>
</div>
<script src="gsap.min.js"></script>
<script>
const tl = gsap.timeline();
{timeline}
window.__timelines = {{main: tl}};
</script>
</body></html>"""
        assert "neuronvisuals" not in html.lower(), \
            "WATERMARK GUARD: the string 'neuronvisuals' (any case) must " \
            "never appear in emitted HTML -- our videos carry no watermark."
        with open(out_html, "w") as fh:
            fh.write(html)
        print(f"{out_html}: {len(self._js)} timeline statements, "
              f"latest tween end {latest:.2f}s / duration {self.duration}s")


# ---------------------------------------------------------------------------
# re-exports: `from template import Film` stays the single import surface.
# ---------------------------------------------------------------------------
Film.figure = figures.figure
Film.pose = figures.pose
Film.pose_arm = figures.pose_arm
Film.pose_head = figures.pose_head
Film.idle = figures.idle
Film.walk = figures.walk
Film.walk_off = figures.walk_off
Film.run_cycle = figures.run_cycle
Film.dive = figures.dive
Film.climb = figures.climb
Film.slump_staged = figures.slump_staged
Film.defeat_staged = figures.defeat_staged
Film.lunge = figures.lunge
Film.aim_sway = figures.aim_sway
Film.shoot_cycle = figures.shoot_cycle
Film.hop = figures.hop
Film.fall = figures.fall
Film.move_to = figures.move_to

Film.camera_pan = camera_mod.camera_pan
Film.camera_pullback = camera_mod.camera_pullback
Film.camera_zoom = camera_mod.camera_zoom
Film.camera_reset = camera_mod.camera_reset
Film.scene = camera_mod.scene
Film.show_scene = camera_mod.show_scene
Film.hide_scene = camera_mod.hide_scene
Film.lighting_ramp = camera_mod.lighting_ramp
Film.framed_callback = camera_mod.framed_callback

Film.dip_to_black = transitions_mod.dip_to_black
Film.closer = transitions_mod.closer
