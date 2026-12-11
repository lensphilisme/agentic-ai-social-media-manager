#!/usr/bin/env python3
"""Phase-2 proof: static 1080x1920 sheet, "signal" variant, 4 poses at
hero scale. Poses are baked by injecting rotate() on the exact joint
groups the GSAP pipeline drives (#p_tilt, #p_head, #p_armL/R ...),
using POSE_LIB angles with the module's own sign convention
(down-joints: SVG rotation = -a; head: +a; tilt: +a)."""
import sys

sys.path.insert(0, "/home/hatch/workspace/motion-reels/templates/neuronvisuals")
import figures as F
from figures import _n, POSE_LIB, _DOWN_JOINTS


class FakeLayout:
    figure_H = F.HERO_H


class FakeFilm:
    def __init__(self):
        self._figs = {}
        self.layout = FakeLayout()
        self.duration = 10.0

    def js(self, code, t):
        pass

    def register_zone(self, *a):
        pass


POSES = [("stand", "STAND", 0), ("talk_a", "TALK GESTURE", 0),
         ("wave", "WAVE OVERHEAD", 0), ("slump3", "STAGED SLUMP", -170)]
H = F.HERO_H
OUT = "/home/hatch/workspace/motion-reels/templates/neuronvisuals/proof"

cells = []
for i, (pname, label, dx) in enumerate(POSES):
    film = FakeFilm()
    svg = F.figure(film, f"g{i}", 0, 0, H=H, pose="stand", variant="signal")
    dy = 0.0
    for joint, a in POSE_LIB[pname].items():
        if joint == "root_dy":
            dy += a * H
        elif joint == "root_rot":
            r = a
            tag = f'<g id="g{i}tilt">'
            assert tag in svg, tag
            svg = svg.replace(tag,
                              f'<g id="g{i}tilt" transform="rotate({_n(r)})">')
        elif joint == "head":
            r = a
            tag = f'<g id="g{i}head">'
            assert tag in svg, tag
            svg = svg.replace(tag,
                              f'<g id="g{i}head" transform="rotate({_n(r)})">')
        else:
            assert joint in _DOWN_JOINTS, joint
            r = -a
            tag = f'<g id="g{i}{joint}">'
            assert tag in svg, tag
            svg = svg.replace(
                tag, f'<g id="g{i}{joint}" transform="rotate({_n(r)})">')
    col, row = i % 2, i // 2
    cx = 270 + col * 540 + dx
    feet = row * 960 + 860 + dy
    cells.append((f'<g transform="translate({cx} {_n(feet)})">{svg}</g>',
                  label, col, row, feet))

parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" '
         'height="1920" viewBox="0 0 1080 1920">',
         '<rect width="1080" height="1920" fill="#0A0A10"/>',
         '<text x="540" y="54" fill="#8A8AA0" font-family="sans-serif" '
         'font-size="30" text-anchor="middle">SIGNAL variant -- design proof '
         '(chunky prop, hero 518px)</text>']
for body, label, col, row, feet in cells:
    parts.append(body)
    parts.append(
        f'<text x="{270 + col * 540}" y="{row * 960 + 110}" fill="#FFFFFF" '
        f'font-family="sans-serif" font-size="34" '
        f'text-anchor="middle">{label}</text>')
    parts.append(
        f'<line x1="{col * 540 + 60}" y1="{_n(feet)}" '
        f'x2="{col * 540 + 480}" y2="{_n(feet)}" stroke="#2E2E44" '
        f'stroke-width="2"/>')
parts.append('</svg>')
open(f"{OUT}/proof_signal.svg", "w").write("".join(parts))
print("wrote proof_signal.svg")
