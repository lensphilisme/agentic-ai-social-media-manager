#!/usr/bin/env python3
"""motifs.py -- the 8 neuronvisuals scene devices, rewritten onto the new
primitive engine (figures/hud/camera/transitions/fx).

Each device is a blocking/timing SKELETON -- fresh visuals per video (the
iron rule: motifs are vocabulary, not a sequence). A motif COMPOSES
primitives; it never reimplements them. Importing this module attaches the
builders to Film (single import surface stays `from template import Film`).

Recipe map (design-bank techniques this template owns):
  m_split_duet     <- R61 behavior-contrast duet + R52 versus-card
  m_ticker         <- R97 odometer digits as tickers
  m_hud_battery    <- R68 metaphor-chart fusion (battery-as-emotion)
  m_text_prop      <- R75 keyword-metaphor bloom as text-as-prop
  closer           <- R84 micro-resolve
  m_thought_cascade / m_deplete / m_choice_reveal / m_label_switch
                     <- devices measured in the neuronvisuals study
"""
import math
from template import Film
from figures import _n


def _split_duet(self, p, left_label, right_label, layout="vertical",
                t0=0.0):
    """Split-screen labeled contrast. layout: "vertical" (divider line),
    "band" (horizontal ticker band -- the author adds the ticker into it),
    "none" (the set itself divides: two cliffs, two beds, two hoops).
    Labels via hud.label at layout.label_pos(); figures placed by the
    script. Returns the divider svg for the SCENE ("" for "none")."""
    L = self.layout
    svg = ""
    if layout == "vertical":
        # divider starts BELOW the text band (760 > 750): it divides the
        # stage, never the HUD (LOOKS-STUDY.md).
        svg = self.hud.divider_v(f"{p}sd", x=L.divider_x, y0=760, y1=1500)
    elif layout == "band":
        svg = self.hud.divider_band(f"{p}sd", y=955)
    lx, ly = L.label_pos("left")
    rx, ry = L.label_pos("right")
    self.hud.label(f"{p}sll", left_label, lx, ly, t0=t0)
    self.hud.label(f"{p}slr", right_label, rx, ry, t0=t0)
    return svg


def _ticker(self, p, unit, events, x, y, **kw):
    """Thin wrapper: hud.ticker + one ticker_roll per event after the
    first. events = [(t, value), ...]."""
    self.hud.ticker(p, x, y, unit, events, **kw)
    for t, v in events[1:]:
        self.hud.ticker_roll(p, t, v)
    return f"{p}tk"


def _hud_battery(self, p, label, events, x, y, **kw):
    """Thin wrapper: hud.battery + one battery_set per event after the
    first. events = [(t, frac), ...]; 10% red threshold."""
    self.hud.battery(p, x, y, label, events, **kw)
    for t, f in events[1:]:
        self.hud.battery_set(p, t, f)
    return f"{p}bg"


def _text_prop(self, p, items, size=26):
    """Text-as-prop: words as physical objects. items: list of dicts.
      {"mode": "spear", "word", "t0", "tx", "ty", "sx" (opt),
       "thrower" (opt pid), "windup" (opt {joint: deg})}
         thrower wind-up 0.3s (anticipation) -> flight dist/540 s
         (power1.out, slight ease-out) -> 6f settle bounce on stick;
         fx.smear during flight; meaning-colored tip.
      {"mode": "rung"/"floor", "word", "t0", "x", "y"}
         placed words; 0.1s settle bounce on land.
    Returns one svg string (smear ghosts paint behind their spear)."""
    svg = ""
    for i, it in enumerate(items):
        w = self._up(it["word"])
        mode, t0 = it["mode"], it["t0"]
        wid = f"{p}w{i}"
        if mode == "spear":
            tx, ty = it["tx"], it["ty"]
            sx = it.get("sx", self._rng.uniform(150, 930))
            sy = -60
            thrower = it.get("thrower")
            if thrower is not None:
                windup = it.get("windup", {"armR": -60})
                wt = max(0.0, t0 - 0.3)
                self.pose(thrower, windup, wt, dur=0.3, ease="power2.in")
            font = self._font_at(size)
            tw = font.getlength(w)
            rot = self._rng.uniform(-25, 25)
            # word + meaning-colored tip, drawn centered at local (0,0);
            # NO baked transform -- positioned via tl.set at t0.
            item_svg = (f'<g id="{wid}" opacity="0">'
                        f'<text x="0" y="0" text-anchor="middle" class="prop" '
                        f'font-size="{size}" letter-spacing="2">{w}</text>'
                        f'<polygon points="{_n(tw/2+8)},-14 {_n(tw/2+8)},14 '
                        f'{_n(tw/2+34)},0" fill="{self.meaning_color}"/>'
                        f'</g>')
            self.js(f'tl.set("#{wid}", {{x: {_n(sx)}, y: {_n(sy)}, '
                    f'rotation: {_n(rot)}, opacity: 1}}, {_n(t0)});', t0)
            dist = math.hypot(tx - sx, ty - sy)
            fdur = dist / 540.0
            self.js(f'tl.to("#{wid}", {{x: {_n(tx)}, y: {_n(ty)}, '
                    f'duration: {_n(fdur)}, ease: "power1.out"}}, {_n(t0)});',
                    t0 + fdur)
            # smear ghosts behind the flight (paint before the spear)
            item_svg = (self.fx.smear(f"{p}s{i}", wid, t0, t0 + fdur,
                                      tx - sx, ty - sy) + item_svg)
            svg += item_svg
            # 6f settle bounce on stick
            self.js(f'tl.to("#{wid}", {{y: "+=10", duration: 0.05}}, '
                    f'{_n(t0+fdur)});', t0 + fdur + 0.05)
            self.js(f'tl.to("#{wid}", {{y: "-=10", duration: 0.05}}, '
                    f'{_n(t0+fdur+0.05)});', t0 + fdur + 0.1)
        else:  # rung / floor: placed words
            x, y = it["x"], it["y"]
            svg += (f'<text id="{wid}" x="{_n(x)}" y="{_n(y-14)}" '
                    f'text-anchor="middle" class="prop" font-size="{size}" '
                    f'letter-spacing="2" opacity="0">{w}</text>')
            self.js(f'tl.to("#{wid}", {{opacity: 1, duration: 0.15}}, '
                    f'{_n(t0)});', t0 + 0.15)
            self.js(f'tl.to("#{wid}", {{y: 14, duration: 0.1, '
                    f'ease: "bounce.out"}}, {_n(t0)});', t0 + 0.1)
    return svg


def _thought_cascade(self, p, x, y, lines, **kw):
    """Thin wrapper: hud.thought_cascade + one thought_add per (t, text).
    lines = [(t, text), ...]; graded dimming; reset via
    film.hud.thought_reset."""
    self.hud.thought_cascade(p, x, y, **kw)
    for t, text in lines:
        self.hud.thought_add(p, t, text)
    return f"{p}th"


def _deplete(self, p, figures, set_svg, events, dist=250, direction=1):
    """Depletion: figures (pids, already placed by the author) leave one by
    one as the ticker ticks up; the SET (designed per video -- never
    placeholder rects) stays. events = [(t, pid), ...] or [(t, pid, dir)].
    Returns (set_svg, smear_svg): place smear_svg BEFORE the figure svg in
    the scene (ghosts paint behind)."""
    smear_svg = ""
    for ev in events:
        t, pid = ev[0], ev[1]
        d = ev[2] if len(ev) > 2 else direction
        self.walk_off(pid, t, dist=dist, direction=d)
        smear_svg += self.fx.smear(f"{p}dp{pid}", f"{pid}w", t + 0.2,
                                   t + 0.7, d * dist, 0)
    return set_svg, smear_svg


def _choice_reveal(self, p, doors, t0=0.5, base_y=1060):
    """Choice-reveal: symmetrical set, delayed interior reveals (rank 9).
    doors = [{cx, w, h, label, interior_svg}]. Returns
    (svg, door_ids, interior_ids). Door slides use relative x strings on
    rects with baked x attributes (safe pattern); interiors are
    opacity-only."""
    svg, door_ids, in_ids = "", [], []
    for i, d in enumerate(doors):
        cx, w, h = d["cx"], d["w"], d["h"]
        x, y = cx - w / 2, base_y - h
        svg += (f'<g id="{p}in{i}" opacity="0" '
                f'transform="translate({_n(cx)} {_n(base_y-h/2)})">'
                f'{d["interior_svg"]}</g>')
        svg += (f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" '
                f'height="{_n(h)}" fill="#050505" stroke="#2E2E2E" '
                f'stroke-width="3"/>')
        svg += (f'<rect id="{p}d{i}" x="{_n(x)}" y="{_n(y)}" '
                f'width="{_n(w)}" height="{_n(h)}" fill="#101010" '
                f'stroke="#3A3A3A" stroke-width="3"/>')
        svg += (f'<text id="{p}dl{i}" x="{_n(cx)}" y="{_n(y-24)}" '
                f'text-anchor="middle" class="lbl" font-size="26" '
                f'letter-spacing="6" opacity="0">{self._up(d["label"])}</text>')
        door_ids.append(f"{p}d{i}")
        in_ids.append(f"{p}in{i}")
        self.js(f'tl.set("#{p}dl{i}", {{opacity: 1}}, {_n(t0)});', t0)
    return svg, door_ids, in_ids


def _open_door(self, p, i, t, slide=150):
    """Slide door i open and reveal its interior."""
    self.js(f'tl.to("#{p}d{i}", {{x: "+={_n(slide)}", duration: 0.5, '
            f'ease: "power2.inOut"}}, {_n(t)});', t + 0.5)
    self.js(f'tl.to("#{p}in{i}", {{opacity: 1, duration: 0.4}}, '
            f'{_n(t+0.25)});', t + 0.65)


def _label_switch(self, p, label_id, to_text, t, burst=False, fs=26,
                  anchor="middle", bx=540, by=560):
    """0.3s crossfade (0.15 out -> tl.set textContent -> 0.15 in),
    re-centering x tween if the anchor isn't middle. Burst is OPT-IN and
    meaning-colored (rank 7's switch has NO burst -- don't decorate)."""
    to_text = to_text.upper()
    svg = ""
    self.js(f'tl.to("#{label_id}", {{opacity: 0, duration: 0.15}}, {_n(t)});',
            t + 0.15)
    self.js(f'tl.set("#{label_id}", {{textContent: "{self.esc(to_text)}"}}, '
            f'{_n(t+0.15)});', t + 0.15)
    self.js(f'tl.to("#{label_id}", {{opacity: 1, duration: 0.15}}, '
            f'{_n(t+0.15)});', t + 0.3)
    if burst:
        svg = self.fx.burst(f"{p}sw", bx, by, 10, self.meaning_color,
                            t + 0.15)
    return svg


# attach to Film (single import surface)
Film.m_split_duet = _split_duet
Film.m_ticker = _ticker
Film.m_hud_battery = _hud_battery
Film.m_text_prop = _text_prop
Film.m_thought_cascade = _thought_cascade
Film.m_deplete = _deplete
Film.m_choice_reveal = _choice_reveal
Film.m_open_door = _open_door
Film.m_label_switch = _label_switch
