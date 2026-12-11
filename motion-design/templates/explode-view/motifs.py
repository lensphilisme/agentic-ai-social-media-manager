#!/usr/bin/env python3
"""Stackable visual vocabulary for the explode-view template.

Every builder in this module is a PURE function: it takes explicit params
(position, size, colors, ids) and returns an SVG string. No hidden globals,
no side effects on import, no dependency on template.py — a host video can
do:

    import sys
    sys.path.insert(0, "<motion-reels>/templates/explode-view")
    import motifs as ev
    svg = ev.part_piston(gid="p1", accent="#35D3E8")

and drop the result into any scene / timeline. Builders that participate in
animation expose stable element ids derived from the `gid` prefix (documented
per builder); all timing is the host's job.

Style isolation: the SVG carries NO css classes and NO external stylesheet
dependency — text sets font-family inline (param `font`), every color is a
parameter. Defaults reproduce the explode-view look (amber #F5A524 accent
on near-black).

Stackable motifs: iso_box, iso_cylinder, part_body, part_piston, part_seal,
part_pads, part_bracket, callout_chip, leader_line, title_block,
flash_rings, axis_line.

Iso convention (30-degree dimetric): ax = x-axis half-vector points
down-right, depth half-vector points down-left, +y screen = down. Boxes are
addressed by the center of their TOP face; cylinders by the center of their
top ellipse. Gradients are baked linearGradients (not live filters), so
HyperFrames captures at full speed.
"""
import math

COS30 = math.cos(math.radians(30))

# ---- default palette (explode-view look; override per call) ----
BG = "#0B0D10"
ACCENT = "#F5A524"     # the one accent color
WHITE = "#FFFFFF"
LTXT = "#E8E4DA"
PANEL = "#12151A"
LEAD = "#C9CDD3"
FONT = "Poppins, sans-serif"

CAST = {"top": [(0, "#454E59"), (1, "#2B3138")],
        "r": [(0, "#23272D"), (1, "#14171B")],
        "f": [(0, "#30363D"), (1, "#181C20")]}
STEEL = {"top": [(0, "#9AA4B0"), (1, "#5F6873")],
         "r": [(0, "#41484F"), (1, "#22262C")],
         "f": [(0, "#57606A"), (1, "#2A2F35")]}
RUBBER = {"top": [(0, "#23262B"), (1, "#121417")],
          "r": [(0, "#17191D"), (1, "#0C0D0F")],
          "f": [(0, "#1D2024"), (1, "#0E0F11")]}
FRICTION = {"top": [(0, "#2A2D31"), (1, "#16181B")],
            "r": [(0, "#1A1C1F"), (1, "#0D0E10")],
            "f": [(0, "#232629"), (1, "#101214")]}


def _grad(gid, stops, x1=0, y1=0, x2=0, y2=1):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return (f'<defs><linearGradient id="{gid}" x1="{x1}" y1="{y1}" '
            f'x2="{x2}" y2="{y2}">{s}</linearGradient></defs>')


def _face(pts, fill, stroke=None, sw=0, op=1.0):
    st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    return (f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" '
            f'fill="{fill}"{st} opacity="{op}"/>')


def _iso_top(cx, cy, w, d):
    ax = (w / 2 * COS30, w / 4)
    bx = (-d / 2 * COS30, d / 4)
    p1 = (cx - ax[0] - bx[0], cy - ax[1] - bx[1])
    p2 = (cx + ax[0] - bx[0], cy + ax[1] - bx[1])
    p3 = (cx + ax[0] + bx[0], cy + ax[1] + bx[1])
    p4 = (cx - ax[0] + bx[0], cy - ax[1] + bx[1])
    return p1, p2, p3, p4


def iso_box(w, d, h, palette=None, accent=ACCENT, rim=WHITE,
            cx=0.0, cy=0.0, gid="box"):
    """Iso box; (cx, cy) = center of the TOP face. Rim light on the top
    outline; a single `accent` edge on the front-top rim."""
    pal = palette or CAST
    svg = (_grad(f"{gid}t", pal["top"]) + _grad(f"{gid}r", pal["r"])
           + _grad(f"{gid}f", pal["f"]))
    p1, p2, p3, p4 = _iso_top(cx, cy, w, d)
    b2 = (p2[0], p2[1] + h)
    b3 = (p3[0], p3[1] + h)
    b4 = (p4[0], p4[1] + h)
    svg += _face([p2, p3, b3, b2], f"url(#{gid}r)")   # right face
    svg += _face([p4, p3, b3, b4], f"url(#{gid}f)")   # front face
    svg += _face([p1, p2, p3, p4], f"url(#{gid}t)")   # top face
    svg += (f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in [p1, p2, p3, p4])}" '
            f'fill="none" stroke="{rim}" stroke-width="2" opacity="0.45"/>')
    svg += (f'<line x1="{p4[0]:.1f}" y1="{p4[1]:.1f}" x2="{p3[0]:.1f}" '
            f'y2="{p3[1]:.1f}" stroke="{accent}" stroke-width="3" '
            f'opacity="0.9"/>')
    return svg


def iso_cylinder(r, h, palette=None, rim=WHITE, cx=0.0, cy=0.0, gid="cyl"):
    """Iso cylinder; (cx, cy) = center of the top ellipse. palette may carry
    optional 'body' (horizontal gradient stops) and 'rim' (bottom arc color)."""
    pal = palette or STEEL
    body_pal = pal.get("body", pal["f"])
    arc = pal.get("rim", rim)
    rx, ry = r, r * 0.5
    svg = _grad(f"{gid}b", body_pal, x1=0, y1=0, x2=1, y2=0) \
        + _grad(f"{gid}t", pal["top"])
    svg += (f'<rect x="{cx-rx:.1f}" y="{cy:.1f}" width="{2*rx:.1f}" '
            f'height="{h:.1f}" fill="url(#{gid}b)"/>')
    svg += (f'<path d="M {cx-rx:.1f} {cy+h:.1f} A {rx:.1f} {ry:.1f} 0 0 0 '
            f'{cx+rx:.1f} {cy+h:.1f} L {cx+rx:.1f} {cy+h-2:.1f} '
            f'A {rx:.1f} {ry:.1f} 0 0 1 {cx-rx:.1f} {cy+h-2:.1f} Z" '
            f'fill="{body_pal[1][1]}" opacity="0.85"/>')
    svg += (f'<path d="M {cx-rx:.1f} {cy+h:.1f} A {rx:.1f} {ry:.1f} 0 0 0 '
            f'{cx+rx:.1f} {cy+h:.1f}" fill="none" '
            f'stroke="{arc}" stroke-width="2" opacity="0.5"/>')
    svg += (f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
            f'fill="url(#{gid}t)" stroke="{rim}" stroke-width="2"/>')
    return svg


# ---------------- product parts (local coords, origin = part center) ------
def part_body(gid="body", accent=ACCENT, cast=CAST, steel=STEEL):
    """Brake caliper body / bridge: casting, machined bore, bleeder screw,
    brake-line port. Local vertical extent ~ -34 .. +75."""
    svg = iso_box(300, 190, 150, palette=cast, accent=accent, gid=f"{gid}m")
    svg += (f'<ellipse cx="0" cy="0" rx="80" ry="42" fill="#0A0C0E" '
            f'stroke="#7E8894" stroke-width="3"/>')
    svg += '<ellipse cx="0" cy="0" rx="64" ry="33" fill="#050607"/>'
    svg += ('<g transform="translate(105 -18)">'
            + iso_cylinder(16, 46, palette=steel, gid=f"{gid}bleed") + '</g>')
    svg += (f'<rect x="98" y="-32" width="14" height="9" fill="{accent}" '
            f'opacity="0.85"/>')   # bleeder cap tip
    svg += ('<circle cx="118" cy="52" r="13" fill="#0A0C0E" '
            'stroke="#7E8894" stroke-width="2.5"/>')   # line port
    return svg


def part_piston(gid="piston", accent=ACCENT, steel=STEEL):
    """Brake piston: hollow steel cylinder. Extent ~ -44 .. +140."""
    pal = dict(steel, body=[(0, "#8A93A0"), (1, "#3A4048")], rim="#C9D2DD")
    svg = iso_cylinder(88, 110, palette=pal, gid=f"{gid}m")
    svg += (f'<ellipse cx="0" cy="0" rx="58" ry="30" fill="#0B0D10" '
            f'stroke="{WHITE}" stroke-width="2" opacity="0.8"/>')
    return svg


def part_seal(gid="seal", accent=ACCENT, rubber=RUBBER, bg=BG):
    """Dust seal: thin rubber ring with a dark opening. Extent ~ -48 .. +50."""
    pal = dict(rubber, body=[(0, "#26292E"), (1, "#0E0F11")], rim="#5A6068")
    svg = iso_cylinder(95, 26, palette=pal, gid=f"{gid}m")
    svg += (f'<ellipse cx="0" cy="0" rx="95" ry="47.5" fill="none" '
            f'stroke="{accent}" stroke-width="2" opacity="0.55"/>')
    svg += (f'<ellipse cx="0" cy="0" rx="70" ry="35" fill="{bg}" '
            f'stroke="#3A4046" stroke-width="2"/>')
    return svg


def part_pads(gid="pads", accent=ACCENT, steel=STEEL, friction=FRICTION,
              spread=118):
    """Brake pads: two plates (steel backing + friction face) at +/-spread.
    Extent ~ -14 .. +36."""
    svg = ""
    for i, sx in enumerate((-spread, spread)):
        svg += iso_box(190, 130, 24, palette=steel, accent=accent,
                       cx=sx, cy=12, gid=f"{gid}{i}")
        svg += iso_box(178, 120, 14, palette=friction, accent=accent,
                       cx=sx, cy=-7, gid=f"{gid}{i}f")
    return svg


def part_bracket(gid="bracket", accent=ACCENT, cast=CAST):
    """Mounting bracket: base bar with two bolt-ear towers.
    Extent ~ -74 .. +44."""
    svg = iso_box(400, 240, 36, palette=cast, accent=accent,
                  cx=0, cy=8, gid=f"{gid}base")
    for i, sx in enumerate((-150, 150)):
        svg += iso_box(95, 95, 64, palette=cast, accent=accent,
                       cx=sx, cy=-42, gid=f"{gid}ear{i}")
        svg += (f'<ellipse cx="{sx}" cy="-74" rx="22" ry="11" fill="#07080A" '
                f'stroke="#7E8894" stroke-width="2.5"/>')
    return svg


# ---------------- annotation / dressing (all stackable) --------------------
def callout_chip(num, name, x, y, accent=ACCENT, panel=PANEL, text=LTXT,
                 font=FONT, gid="chip", visible=True):
    """Numbered callout chip + small-caps name. Stable id: `gid`.
    visible=False bakes the hidden initial state (host reveals it)."""
    op = "" if visible else ' opacity="0"'
    esc = name.replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<g id="{gid}"{op}>'
        f'<circle cx="{x}" cy="{y}" r="30" fill="{panel}" '
        f'stroke="{accent}" stroke-width="3"/>'
        f'<text x="{x}" y="{y+13}" text-anchor="middle" font-family="{font}" '
        f'font-size="34" font-weight="700" fill="{accent}">{num}</text>'
        f'<text x="{x}" y="{y+72}" text-anchor="middle" font-family="{font}" '
        f'font-size="24" letter-spacing="4" fill="{text}">{esc}</text>'
        f'</g>')


def leader_line(x1, y1, x2, y2, elbow=44, color=LEAD, width=2, gid="lead",
                hidden=True):
    """Thin leader with one machined elbow: (x1,y1) -> elbow -> (x2,y2).
    hidden=True bakes pathLength=1/dashoffset=1 so the host can draw it on
    with per-frame `attr: {stroke-dashoffset}` sets (seek-safe). Stable id:
    `gid`."""
    ex = x1 + (elbow if x2 > x1 else -elbow)
    d = f"M {x1} {y1} L {ex} {y1} L {x2} {y2}"
    if hidden:
        return (f'<path id="{gid}" d="{d}" fill="none" stroke="{color}" '
                f'stroke-width="{width}" pathLength="1" stroke-dasharray="1" '
                f'stroke-dashoffset="1" opacity="0.65"/>')
    return (f'<path id="{gid}" d="{d}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" opacity="0.65"/>')


def title_block(title, subtitle, cx=540, y=250, accent=ACCENT, text=WHITE,
                font=FONT, gid="ttl", visible=True):
    """Title + letterspaced subtitle. Stable id: `gid`."""
    op = "" if visible else ' opacity="0"'
    t = title.replace("&", "&amp;").replace("<", "&lt;")
    s = subtitle.replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<g id="{gid}"{op}>'
        f'<text x="{cx}" y="{y}" text-anchor="middle" font-family="{font}" '
        f'font-size="66" font-weight="700" letter-spacing="6" '
        f'fill="{text}">{t}</text>'
        f'<text x="{cx}" y="{y+58}" text-anchor="middle" font-family="{font}" '
        f'font-size="26" letter-spacing="10" fill="{accent}">{s}</text>'
        f'</g>')


def flash_rings(cx=0, cy=0, accent=ACCENT, gid="flash"):
    """Two confirmation rings, baked hidden. Host animates #{gid}0 / #{gid}1
    (attr r + opacity). Returned inside a translated group."""
    svg = f'<g transform="translate({cx} {cy})">'
    for k in range(2):
        svg += (f'<circle id="{gid}{k}" cx="0" cy="0" r="60" fill="none" '
                f'stroke="{accent}" stroke-width="3" opacity="0"/>')
    return svg + '</g>'


def axis_line(cx=540, y0=470, y1=1430, color=WHITE, gid="axis",
              visible=False):
    """Dashed dissection axis. Stable id: `gid`."""
    op = ' opacity="0"' if not visible else ' opacity="0.14"'
    return (f'<path id="{gid}" d="M {cx} {y0} L {cx} {y1}" stroke="{color}" '
            f'stroke-width="2" stroke-dasharray="3 12"{op}/>')
