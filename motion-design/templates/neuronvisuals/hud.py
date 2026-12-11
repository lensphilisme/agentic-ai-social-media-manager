#!/usr/bin/env python3
"""hud.py -- pixel-HUD kit for the neuronvisuals template.

All text: Silkscreen, ALL CAPS, anti-aliased (TTF used directly in SVG --
never pixelated). All HUD lives in svg#ui (OUTSIDE #camera): camera moves
and dip-to-black never touch UI.

Caption fade rule: any HUD element with tout gets its fade-out STARTING at
tout - fade_duration.

Every builder registers an ENFORCED layout zone (film.register_zone):
text never shares the figure's vertical band (LOOKS-STUDY.md, zero
violations observed). "top" elements must sit inside y 290-750.
"""
import math
from figures import _n


class HudKit:
    def __init__(self, film):
        self.f = film

    # ------------------------------------------------------------------
    def _label_zone(self, p, text, x, y, fs, ls, anchor, kind):
        f = self.f
        font = f._font_at(fs)
        tw = font.getlength(text.upper()) + ls * max(0, len(text) - 1)
        if anchor == "middle":
            x0, x1 = x - tw / 2, x + tw / 2
        elif anchor == "start":
            x0, x1 = x, x + tw
        else:
            x0, x1 = x - tw, x
        if kind == "follow":
            # ALL-CAPS has no descenders: the ink bottom IS the baseline,
            # pinned exactly at head_top - 90 (the figure zone's inflated
            # top already carries the clearance -- touching is legal).
            f.register_zone(f"{p}lbl", kind, x0, y - fs * 0.85, x1, y)
        else:
            f.register_zone(f"{p}lbl", kind, x0, y - fs * 0.85,
                            x1, y + fs * 0.25)

    def label(self, p, text, x, y, fs=26, ls=6, t0=0.0, tout=None,
              anchor="middle"):
        """Character label. Position from Layout.label_pos() (pinned ~325,
        the caption band) or explicit -- never a hardcoded constant.
        Registers a "top" zone (must sit inside y 290-750)."""
        f = self.f
        self._label_zone(p, text, x, y, fs, ls, anchor, "top")
        f._ui.append(
            f'<text id="{p}lbl" x="{_n(x)}" y="{_n(y)}" '
            f'text-anchor="{anchor}" class="lbl" font-size="{fs}" '
            f'letter-spacing="{ls}" opacity="0">{f._up(text)}</text>')
        f.js(f'tl.set("#{p}lbl", {{opacity: 1}}, {_n(t0)});', t0)
        if tout is not None:
            f.js(f'tl.to("#{p}lbl", {{opacity: 0, duration: 0.25}}, '
                 f'{_n(tout-0.25)});', tout)
        return f"{p}lbl"

    def follow_label(self, p, text, x, head_top_y, fs=26, ls=6, t0=0.0,
                     tout=None, anchor="middle"):
        """R5 overhead label variant: baseline pinned at head_top - 90px
        (Layout.label_follow). kind="follow": no top-band assert, but the
        90px min gap to the figure's head is enforced by the zone."""
        f = self.f
        y = f.layout.label_follow(head_top_y)
        self._label_zone(p, text, x, y, fs, ls, anchor, "follow")
        f._ui.append(
            f'<text id="{p}lbl" x="{_n(x)}" y="{_n(y)}" '
            f'text-anchor="{anchor}" class="lbl" font-size="{fs}" '
            f'letter-spacing="{ls}" opacity="0">{f._up(text)}</text>')
        f.js(f'tl.set("#{p}lbl", {{opacity: 1}}, {_n(t0)});', t0)
        if tout is not None:
            f.js(f'tl.to("#{p}lbl", {{opacity: 0, duration: 0.25}}, '
                 f'{_n(tout-0.25)});', tout)
        return f"{p}lbl"

    def lane_label(self, p, text, x, feet_y, fs=24, ls=4, t0=0.0,
                   tout=None):
        """R3 stacked-lane label: pinned ~146px BELOW the figure's feet
        (Layout.lane_label_drop), never beside the figure. kind="floor"."""
        f = self.f
        y = feet_y + f.layout.lane_label_drop
        assert y - fs >= feet_y + 100, (
            f"lane label {p!r}: must sit >= 100px below the feet")
        self._label_zone(p, text, x, y, fs, ls, "middle", "floor")
        f._ui.append(
            f'<text id="{p}lbl" x="{_n(x)}" y="{_n(y)}" '
            f'text-anchor="middle" class="lbl" font-size="{fs}" '
            f'letter-spacing="{ls}" opacity="0">{f._up(text)}</text>')
        f.js(f'tl.set("#{p}lbl", {{opacity: 1}}, {_n(t0)});', t0)
        if tout is not None:
            f.js(f'tl.to("#{p}lbl", {{opacity: 0, duration: 0.25}}, '
                 f'{_n(tout-0.25)});', tout)
        return f"{p}lbl"

    # ------------------------------------------------------------------
    def ticker(self, p, x, y, unit, events, value_fs=30, unit_fs=18,
               pad=0, t0=None, layout="stacked"):
        """Diegetic counter with VERTICAL ODometer ROLL (M4).

        events = [(t, value), ...]. Each digit column is a clipPath rect +
        a <g class="strip"> of ten <text> 0-9; strips have NO baked
        translate (positioned via tl.set at t0). ticker_roll() tweens each
        column's strip y to -d*cell (12-18f ease-out); carries resolve
        naturally per column. layout="stacked" puts digits under the unit;
        "inline" puts the (larger) number right of the unit.
        """
        f = self.f
        unit = unit.upper()
        values = [v for _, v in events]
        n = max(pad, max(len(str(v)) for v in values))
        t0 = events[0][0] if t0 is None else t0
        font = f._font_at(value_fs)
        adv = font.getlength("0")
        # Baseline-anchored bbox ("ls"): SVG text y IS the baseline, so the
        # glyph ink box must be measured from the baseline. (Default "la"
        # anchor measures from the ascender -- using it here shifted every
        # strip by a full cell: the ticker showed "11" for value 0.)
        bb = font.getbbox("0", anchor="ls")
        glyph_h = bb[3] - bb[1]
        cell = glyph_h + 8
        # Center the glyph ink vertically in the cell: baseline sits
        # (cell+glyph_h)/2 below the clip top.
        baseline_off = (cell + glyph_h) / 2
        if layout == "stacked":
            ux, uy = x, y
            uanchor = "middle"
            cols_x0 = x - n * adv / 2
            top = y + 14
        else:  # inline: unit left, number right
            ufont = f._font_at(unit_fs)
            ux, uy = x, y
            uanchor = "start"
            cols_x0 = x + ufont.getlength(unit) + 14
            top = y - cell + 6
        s = (f'<text id="{p}tku" x="{_n(ux)}" y="{_n(uy)}" '
             f'text-anchor="{uanchor}" class="hud" font-size="{unit_fs}" '
             f'letter-spacing="2" opacity="0">{f.esc(unit)}</text>')
        v0 = values[0]
        digits = str(v0).zfill(n)
        for i, ch in enumerate(digits):
            cx = cols_x0 + i * adv
            s += (f'<clipPath id="{p}tkc{i}"><rect x="{_n(cx)}" '
                  f'y="{_n(top)}" width="{_n(adv)}" height="{_n(cell)}"/>'
                  f'</clipPath>')
            # Clip lives on a STATIC outer g; the strip (inner g) is what GSAP
            # translates. (A clip-path on the moving element itself travels
            # with its CSS transform in Chrome, so the digit window would
            # slide with the strip and only ever show "0".)
            s += (f'<g clip-path="url(#{p}tkc{i})"><g id="{p}tks{i}">')
            for k in range(10):
                s += (f'<text x="{_n(cx+adv/2)}" '
                      f'y="{_n(top+baseline_off+k*cell)}" text-anchor="middle" '
                      f'class="hud" font-size="{value_fs}">{k}</text>')
            s += '</g></g>'
        if layout == "stacked":
            f.register_zone(f"{p}tk", "top", cols_x0,
                            min(y - unit_fs, top), cols_x0 + n * adv,
                            top + cell)
        else:
            f.register_zone(f"{p}tk", "top", x, top,
                            cols_x0 + n * adv, y + 6)
        f._ui.append(s)
        f.js(f'tl.set("#{p}tku", {{opacity: 1}}, {_n(t0)});', t0)
        for i, ch in enumerate(digits):
            f.js(f'tl.set("#{p}tks{i}", {{y: {_n(-int(ch)*cell)}}}, '
                 f'{_n(t0)});', t0)
        f._tickers[p] = {"value": v0, "n": n, "cell": cell}
        return f"{p}tk"

    def ticker_roll(self, p, t, value):
        """Set the odometer to `value` (discrete tl.set per column).
        Seek-safe: absolute y targets. (A 0.22s tl.to roll was tried; it
        renders on sequential play but HyperFrames' cold-seek snapshots
        only applied the first roll per strip. Large multi-digit jumps
        should be verified in the MP4, not snapshots.)
        Clip architecture: the clip-path sits on a STATIC outer g; only
        the inner strip g translates. A clip on the moving element would
        travel with its CSS transform (Chrome) and freeze the readout."""
        f = self.f
        st = f._tickers[p]
        digits = str(value).zfill(st["n"])
        for i, ch in enumerate(digits):
            f.js(f'tl.set("#{p}tks{i}", {{y: {_n(-int(ch)*st["cell"])}}}, '
                 f'{_n(t)});', t)
        st["value"] = value

    # ------------------------------------------------------------------
    def counter(self, p, x, y, prefix="#", fs=24, t0=0.0, initial=1,
                kind="top"):
        """Simple integer readout (#1 -> #11 -> #15). Discrete tl.set
        textContent updates -- no roll for small counts. kind="diegetic"
        puts it ON a prop (R8 desk fronts) instead of the top band."""
        f = self.f
        font = f._font_at(fs)
        tw = font.getlength(f"{prefix}00")
        f.register_zone(f"{p}ct", kind, x - tw / 2, y - fs, x + tw / 2,
                        y + 6)
        f._ui.append(
            f'<text id="{p}ct" x="{_n(x)}" y="{_n(y)}" text-anchor="middle" '
            f'class="hud" font-size="{fs}" letter-spacing="2" '
            f'opacity="0">{f.esc(prefix)}{initial}</text>')
        f.js(f'tl.set("#{p}ct", {{opacity: 1}}, {_n(t0)});', t0)
        f._counters[p] = {"prefix": prefix}
        return f"{p}ct"

    def numeral(self, p, x, y, value, fs=77, t0=0.0):
        """Giant diegetic numeral (R3: ~77px tall hit counters on the
        set). kind="diegetic": part of the set, not the HUD -- but still
        clear of the figures. numeral_set() updates it discretely."""
        f = self.f
        font = f._font_at(fs)
        tw = font.getlength(str(value))
        f.register_zone(f"{p}nm", "diegetic", x - tw / 2, y - fs,
                        x + tw / 2, y + 8)
        f._ui.append(
            f'<text id="{p}nm" x="{_n(x)}" y="{_n(y)}" text-anchor="middle" '
            f'class="hud" font-size="{fs}" letter-spacing="2" '
            f'opacity="0">{value}</text>')
        f.js(f'tl.set("#{p}nm", {{opacity: 1}}, {_n(t0)});', t0)
        f._counters[p] = {"prefix": ""}
        return f"{p}nm"

    def numeral_set(self, p, t, v):
        f = self.f
        f.js(f'tl.set("#{p}nm", {{textContent: "{v}"}}, {_n(t)});', t)

    def counter_set(self, p, t, v):
        f = self.f
        pre = f._counters[p]["prefix"]
        f.js(f'tl.set("#{p}ct", {{textContent: "{f.esc(pre)}{v}"}}, '
             f'{_n(t)});', t)

    # ------------------------------------------------------------------
    def battery(self, p, x, y, label, events, w=150, h=20, t0=None):
        """M5 battery-as-emotion: label + % text + meter. Fill width tweens
        smoothly between stepped values; fill AND % text turn meaning-red
        at frac <= 0.10 (20% is WHITE -- measured). events=[(t, frac)]."""
        f = self.f
        label = label.upper()
        t0 = events[0][0] if t0 is None else t0
        f0 = events[0][1]
        bx = x - w / 2
        col0 = f.meaning_color if f0 <= 0.10 else "#FFFFFF"
        s = (
            f'<text id="{p}bl" x="{_n(bx)}" y="{_n(y-10)}" '
            f'text-anchor="start" class="hud" font-size="20" '
            f'letter-spacing="2" opacity="0">{f.esc(label)}</text>'
            f'<text id="{p}bp" x="{_n(x+w/2+44)}" y="{_n(y+4)}" '
            f'text-anchor="middle" class="hud" font-size="20" '
            f'letter-spacing="2" opacity="0" fill="{col0}">'
            f'{int(round(f0*100))}%</text>'
            f'<g id="{p}bg" opacity="0">'
            f'<rect x="{_n(bx)}" y="{_n(y)}" width="{_n(w)}" '
            f'height="{_n(h)}" rx="5" fill="none" stroke="#8A8A8A" '
            f'stroke-width="2"/>'
            f'<rect x="{_n(bx+w+5)}" y="{_n(y+4)}" width="7" '
            f'height="{_n(h-8)}" rx="2" fill="#8A8A8A"/>'
            f'<rect id="{p}bf" x="{_n(bx+4)}" y="{_n(y+4)}" '
            f'width="{_n((w-8)*f0)}" height="{_n(h-8)}" rx="3" '
            f'fill="{col0}"/></g>')
        f.register_zone(f"{p}bg", "top", bx, y - 32, x + w / 2 + 84,
                        y + h + 8)
        f._ui.append(s)
        for lid in (f"{p}bl", f"{p}bp", f"{p}bg"):
            f.js(f'tl.set("#{lid}", {{opacity: 1}}, {_n(t0)});', t0)
        f._batteries[p] = {"w": w}
        return f"{p}bg"

    def battery_set(self, p, t, frac, dur=0.4):
        """Step the battery: smooth fill tween + discrete % text. Red at
        <= 10%."""
        f = self.f
        w = f._batteries[p]["w"]
        col = f.meaning_color if frac <= 0.10 else "#FFFFFF"
        f.js(f'tl.to("#{p}bf", {{attr: {{width: {_n((w-8)*frac)}}}, '
             f'fill: "{col}", duration: {_n(dur)}, ease: "power2.out"}}, '
             f'{_n(t)});', t + dur)
        f.js(f'tl.set("#{p}bp", {{textContent: "{int(round(frac*100))}%", '
             f'fill: "{col}"}}, {_n(t)});', t)

    # ------------------------------------------------------------------
    def clock(self, p, x, y, t0=0.0, initial="11:12 PM", fs=24):
        """Red digital clock (red = time passing). Discrete tl.set."""
        f = self.f
        font = f._font_at(fs)
        tw = font.getlength(initial)
        f.register_zone(f"{p}ck", "top", x - tw / 2, y - fs, x + tw / 2,
                        y + 6)
        f._ui.append(
            f'<text id="{p}ck" x="{_n(x)}" y="{_n(y)}" text-anchor="middle" '
            f'class="hud" font-size="{fs}" letter-spacing="2" opacity="0" '
            f'fill="{f.meaning_color}">{f.esc(initial)}</text>')
        f.js(f'tl.set("#{p}ck", {{opacity: 1}}, {_n(t0)});', t0)
        return f"{p}ck"

    def clock_set(self, p, t, text):
        f = self.f
        f.js(f'tl.set("#{p}ck", {{textContent: "{f.esc(text.upper())}"}}, '
             f'{_n(t)});', t)

    # ------------------------------------------------------------------
    def thought_cascade(self, p, x, y, bubble_w=360, size=19, lh=40,
                        t0=0.0, max_lines=10):
        """M6 thought cascade: dark rounded cloud bubble baked behind;
        lines are added with thought_add() and graded newest-brightest."""
        f = self.f
        bh = max_lines * lh + 44
        s = (f'<g id="{p}th" opacity="0">'
             f'<rect x="{_n(x-24)}" y="{_n(y-size-24)}" width="{bubble_w}" '
             f'height="{bh}" rx="30" fill="#0D0D0D" stroke="#2A2A2A" '
             f'stroke-width="2"/></g>')
        f.register_zone(f"{p}th", "top", x - 24, y - size - 24,
                        x - 24 + bubble_w, y - size - 24 + bh)
        f._ui.append(s)
        f.js(f'tl.set("#{p}th", {{opacity: 1}}, {_n(t0)});', t0)
        f._thoughts[p] = {"x": x, "y": y, "size": size, "lh": lh,
                          "lines": []}
        return f"{p}th"

    def thought_add(self, p, t, text):
        """New line fades/slides in at the stack end; older lines re-grade
        to max(0.25, 1 - 0.10 * age_lines)."""
        f = self.f
        st = f._thoughts[p]
        i = len(st["lines"])
        yy = st["y"] + i * st["lh"]
        # bubble group is below the lines: append line markup into _ui AFTER
        # the bubble so it draws on top (ui order = paint order).
        f._ui.append(
            f'<text id="{p}thl{i}" x="{_n(st["x"])}" y="{_n(yy)}" '
            f'text-anchor="start" class="thought" font-size="{st["size"]}" '
            f'opacity="0">{f._up(text)}</text>')
        f.js(f'tl.to("#{p}thl{i}", {{opacity: 1, y: -8, duration: 0.3, '
             f'ease: "power2.out"}}, {_n(t)});', t + 0.3)
        for j in range(i):
            op = max(0.25, 1 - 0.10 * (i - j))
            f.js(f'tl.to("#{p}thl{j}", {{opacity: {_n(op)}, duration: 0.4}}, '
                 f'{_n(t)});', t + 0.4)
        st["lines"].append(text)

    def thought_reset(self, p, t, keep=2):
        """Fade out all but the first `keep` lines (0.4s)."""
        f = self.f
        st = f._thoughts[p]
        for j in range(keep, len(st["lines"])):
            f.js(f'tl.to("#{p}thl{j}", {{opacity: 0, duration: 0.4}}, '
                 f'{_n(t)});', t + 0.4)
        st["lines"] = st["lines"][:keep]

    # ------------------------------------------------------------------
    def divider_v(self, p, x=540, y0=700, y1=1500):
        """Thin vertical split line (rank 12: x~540, y 700-1500). Returns
        svg for the SCENE (dividers sit above figures in scene z-order,
        below diegetic micro-text)."""
        f = self.f
        f.js(f'tl.set("#{p}dv", {{opacity: 0.7}}, 0);', 0)
        return (f'<line id="{p}dv" x1="{_n(x)}" y1="{_n(y0)}" x2="{_n(x)}" '
                f'y2="{_n(y1)}" stroke="#2E2E2E" stroke-width="2" '
                f'opacity="0"/>')

    def divider_band(self, p, y, h=64):
        """Horizontal band divider carrying a centered ticker (rank 2:
        DAY band at y~955). Returns svg for the SCENE; the ticker itself
        is placed by the author."""
        f = self.f
        f.js(f'tl.set("#{p}db", {{opacity: 1}}, 0);', 0)
        return (f'<g id="{p}db" opacity="0">'
                f'<rect x="0" y="{_n(y-h/2)}" width="1080" height="{h}" '
                f'fill="#0A0A0A" stroke="#2E2E2E" stroke-width="2"/>'
                f'</g>')

    # ------------------------------------------------------------------
    def speech_bubble(self, p, x, y, text, t0, tout=None, fs=22):
        """Diegetic micro-text ("!", "OK?", bark "<" marks): rounded rect +
        text, pop-in 0.15s, fx.flash for apex flashes.

        MARGIN CLAMP (TALKER3 audit: bubbles were cramped at the frame
        edge): the bubble is clamped inside [hud_margin, 1080-hud_margin]
        and above y=64, then zone-registered -- breathing room is
        enforced, not hoped for."""
        f = self.f
        font = f._font_at(fs)
        tw = font.getlength(text.upper()) + 36
        m = f.layout.hud_margin
        cx = min(max(x, m + tw / 2), 1080 - m - tw / 2)
        if y - fs - 16 < 64:
            y += 64 - (y - fs - 16)
        f.register_zone(f"{p}sb", "top", cx - tw / 2, y - fs - 16,
                        cx + tw / 2, y + 12)
        s = (f'<g id="{p}sb" opacity="0">'
             f'<rect x="{_n(cx-tw/2)}" y="{_n(y-fs-16)}" width="{_n(tw)}" '
             f'height="{_n(fs+28)}" rx="14" fill="#0D0D0D" stroke="#3A3A3A" '
             f'stroke-width="2"/>'
             f'<text x="{_n(cx)}" y="{_n(y)}" text-anchor="middle" '
             f'class="hud" font-size="{fs}" letter-spacing="2">'
             f'{f._up(text)}</text></g>')
        f._ui.append(s)
        # svgOrigin-safe pop: the bubble has no baked transform and no
        # moving ancestor (svg#ui), so the anchor is exact.
        f.fx.pop(f"{p}sbp", f"{p}sb", cx, y - fs / 2, (cx, y - fs / 2),
                 t0, dur=0.15)
        if tout is not None:
            f.js(f'tl.to("#{p}sb", {{opacity: 0, duration: 0.25}}, '
                 f'{_n(tout-0.25)});', tout)
        return f"{p}sb"

    def bubble_grid(self, p, texts, x0, x1, row_ys, fs=22, t0=0.0,
                    dt=0.8, margin=None):
        """A pile of speech bubbles laid out with REAL margins: `texts`
        flow into len(row_ys) rows; each row's bubbles are evenly spaced
        across [x0+margin, x1-margin] (margin defaults to
        layout.hud_margin = 48). Each bubble is margin-clamped and
        zone-registered by speech_bubble -- no two bubbles overlap, none
        touches the frame edge. Staggered appearance t0 + i*dt."""
        f = self.f
        margin = f.layout.hud_margin if margin is None else margin
        rows = len(row_ys)
        cols = math.ceil(len(texts) / rows)
        ids = []
        for i, text in enumerate(texts):
            r = i // cols
            row = texts[r * cols:(r + 1) * cols]
            c = i % cols
            n = len(row)
            span = (x1 - margin) - (x0 + margin)
            cx = x0 + margin + span * (c + 0.5) / n if n > 1 \
                else (x0 + x1) / 2
            ids.append(self.speech_bubble(f"{p}g{i}", cx, row_ys[r],
                                          text, t0 + i * dt, fs=fs))
        return ids
