#!/usr/bin/env python3
"""route-3d example: "home to the gym" (~14s).

Riverside -> San Marco, Jacksonville FL, on real OSM tiles (baked at build
time by assets/build_map.py). Waypoints are lat/lon so the script survives
a map rebuild; build_map converts them to map pixels.

Beats:
  0.0-1.2  map fades in, camera settles on the origin
  0.8      HOME pin drops (gold) + pulse + chip, whoosh
  2.2-9.6  route draws along streets, glowing dot leads, camera drifts
           with the head
  9.8      THE GYM pin drops (cyan) + pulse + chip, whoosh
  10.6     ETA card slides up: 1.4 MILES / 6 MIN ETA, soft thud
  13.3-14  fade to black

SFX (mixed afterwards, not in the HTML):
  sfx-kit whoosh-fast-soft.wav @0.8, whoosh-slow-soft.wav @2.2,
  whoosh-medium-soft.wav @9.8, impacts/impact-deep-soft.wav @10.6
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "assets"))

from template import RouteFilm, GOLD, CYAN  # noqa: E402
from build_map import latlon_to_map_px  # noqa: E402

DUR = 14.0

# lat/lon waypoints: home (Riverside) -> the gym (San Marco)
HOME_LL = (30.31200, -81.66600)
GYM_LL = (30.29850, -81.65350)
WPS_LL = [HOME_LL,
          (30.31180, -81.66000),
          (30.31000, -81.65800),
          (30.30600, -81.65550),
          (30.30150, -81.65450),
          GYM_LL]

meta = json.load(open(os.path.join(HERE, "assets", "map-meta.json")))
assert meta["method"] == "osm-tiles", "example expects the OSM tile map"
WPS = [latlon_to_map_px(la, lo, meta) for la, lo in WPS_LL]
HOME = WPS[0]
GYM = WPS[-1]
print("route px:", [(round(x), round(y)) for x, y in WPS])


def head_at(frames, t):
    for (t0, x0, y0), (t1, x1, y1) in zip(frames, frames[1:]):
        if t0 <= t <= t1:
            f = (t - t0) / max(t1 - t0, 1e-6)
            return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
    return frames[-1][1], frames[-1][2]


def main():
    film = RouteFilm(title="home to the gym", duration=DUR,
                     map_png="map-dark.png")

    # ---- beat 1: map + origin pin ----
    film.map_layer()
    film.fade_in_map(0.0, 1.2)
    film.pin("p_home", HOME[0], HOME[1], GOLD, t0=0.8, chip_text="HOME")

    # ---- beat 2: the route draws itself ----
    frames = film.route("r_main", WPS, t0=2.2, dur=7.4, color=CYAN)

    # ---- beat 3: destination pin + ETA card ----
    film.pin("p_gym", GYM[0], GYM[1], CYAN, t0=9.8, chip_text="THE GYM")
    film.eta_card("c_eta", "HOME \u2192 THE GYM", "1.4", "MILES",
                  "6", "MIN ETA", t0=10.6)

    # ---- camera: slow drift following the route head ----
    def key(t, hx, hy, s, ax=540, ay=980):
        return (t, ax - s * hx, ay - s * hy, s)

    keys = [key(0.0, HOME[0], HOME[1], 1.04, ay=1010),
            key(2.2, HOME[0] + 40, HOME[1] - 20, 1.05, ay=1000)]
    for t, s in ((4.0, 1.06), (6.0, 1.08), (8.0, 1.09)):
        hx, hy = head_at(frames, t)
        keys.append(key(t, hx, hy, s))
    keys.append(key(9.6, GYM[0], GYM[1], 1.10, ay=930))
    keys.append(key(DUR, GYM[0], GYM[1], 1.07, ay=940))
    film.camera(keys)

    film.attribution()
    film.fade_out(13.3, 14.0)
    film.build(os.path.join(HERE, "example_build", "index.html"))


if __name__ == "__main__":
    main()
