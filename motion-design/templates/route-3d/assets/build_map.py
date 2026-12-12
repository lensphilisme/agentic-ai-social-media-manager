#!/usr/bin/env python3
"""route-3d map builder.

Method (a): fetch real OpenStreetMap standard tiles at BUILD time
(never at render time), stitch a 5x8 grid at z15, and dark-tint them with
a color-segmentation pass so the street network reads as light lines on
a near-black map. Tiles are cached in assets/tiles/ so repeat builds are
offline and instant.

OSM tile usage policy compliance: max 2 tiles/sec (we use 0.5s delay),
a real User-Agent identifying the build, one-time 40-tile download.
Rendered videos carry the required attribution line
"Map data (c) OpenStreetMap contributors".

Fallback: if any tile fetch fails, build_map falls back to method (b) —
a coded stylized dark street grid (deterministic, seeded) at the same
1080x1920 size. The template renders either way.

Outputs:
    assets/map-dark.png   1080x1920 dark map (baked into the comp)
    assets/map-meta.json  tile grid + crop offsets so scripts can convert
                          lat/lon waypoints -> map pixels
"""
import json
import math
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TILE_DIR = os.path.join(HERE, "tiles")
OUT_PNG = os.path.join(HERE, "map-dark.png")
OUT_META = os.path.join(HERE, "map-meta.json")
W, H = 1080, 1920
Z = 15
COLS, ROWS = 5, 8
UA = "route3d-studio-template/1.0 (build-time map fetch; contact: studio)"

# Default map center: San Marco, Jacksonville FL (example route area)
CENTER_LAT, CENTER_LON = 30.2998, -81.6573


def latlon_to_global_px(lat, lon, z=Z):
    n = 2 ** z
    px = (lon + 180.0) / 360.0 * 256 * n
    s = math.sin(math.radians(lat))
    py = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * 256 * n
    return px, py


def tile_xy(lat, lon, z=Z):
    gx, gy = latlon_to_global_px(lat, lon, z)
    return int(gx // 256), int(gy // 256)


def fetch_tiles(x0, y0):
    from PIL import Image
    os.makedirs(TILE_DIR, exist_ok=True)
    paths = []
    for ty in range(y0, y0 + ROWS):
        for tx in range(x0, x0 + COLS):
            p = os.path.join(TILE_DIR, f"{Z}_{tx}_{ty}.png")
            if not os.path.exists(p):
                url = f"https://tile.openstreetmap.org/{Z}/{tx}/{ty}.png"
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                try:
                    with urllib.request.urlopen(req, timeout=25) as r, \
                            open(p, "wb") as f:
                        f.write(r.read())
                except Exception as e:
                    print(f"tile fetch failed {tx},{ty}: {e}", file=sys.stderr)
                    return None
                time.sleep(0.5)  # <= 2 tiles/sec per OSM policy
            paths.append(p)
    stitched = Image.new("RGB", (COLS * 256, ROWS * 256))
    for i, p in enumerate(paths):
        tx_i, ty_i = i % COLS, i // COLS
        stitched.paste(Image.open(p).convert("RGB"), (tx_i * 256, ty_i * 256))
    return stitched


def dark_tint(stitched):
    """Color-segmentation dark tint: white roads + yellow/orange arterials
    become light lines; water goes deep blue; parks deep green; everything
    else near-black. (Tuned against a real z15 San Marco tile.)"""
    import numpy as np
    from PIL import Image, ImageFilter
    a = np.asarray(stitched.filter(ImageFilter.GaussianBlur(0.6))).astype(
        np.float32) / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = a.max(-1)
    mn = a.min(-1)
    d = mx - mn
    hue = np.zeros_like(mx)
    m = d > 1e-6
    i = m & (mx == r)
    hue[i] = ((g[i] - b[i]) / d[i]) % 6 / 6
    i = m & (mx == g)
    hue[i] = ((b[i] - r[i]) / d[i] + 2) / 6
    i = m & (mx == b)
    hue[i] = ((r[i] - g[i]) / d[i] + 4) / 6
    sat = np.where(mx > 1e-6, d / mx, 0.0)
    val = mx
    white_road = np.clip((mn - 0.86) * 9, 0, 1) * np.clip((0.35 - sat) * 4, 0, 1)
    arterial = (np.clip((0.16 - np.abs(hue - 0.10)) * 12, 0, 1)
                * np.clip((sat - 0.12) * 5, 0, 1)
                * np.clip((val - 0.55) * 3, 0, 1))
    road = np.clip(white_road + arterial, 0, 1) ** 0.7
    water = np.clip((b - r - 0.06) * 8, 0, 1)
    park = (np.clip((g - np.maximum(r, b) - 0.03) * 8, 0, 1)
            * np.clip((sat - 0.08) * 4, 0, 1))
    base = np.array([10, 13, 18], np.float32)
    roadc = np.array([140, 155, 175], np.float32)
    out = base[None, None, :] * (1 - road[..., None]) + \
        roadc[None, None, :] * road[..., None]
    out = out * (1 - water[..., None] * 0.7) + \
        np.array([6, 10, 22], np.float32)[None, None, :] * (water[..., None] * 0.7)
    out = out * (1 - park[..., None] * 0.5) + \
        np.array([10, 22, 14], np.float32)[None, None, :] * (park[..., None] * 0.5)
    return Image.fromarray(out.astype(np.uint8))


def coded_grid_fallback():
    """Method (b): stylized dark street grid, deterministic (seed 3).
    Same 1080x1920 output so the comp never changes shape."""
    import random
    from PIL import Image, ImageDraw
    random.seed(3)
    im = Image.new("RGB", (W, H), (10, 13, 18))
    d = ImageDraw.Draw(im)
    # city blocks: faint lighter rectangles
    for _ in range(90):
        x = random.randint(0, W - 120)
        y = random.randint(0, H - 160)
        bw, bh = random.randint(80, 220), random.randint(100, 300)
        d.rectangle([x, y, x + bw, y + bh], fill=(16, 20, 27),
                    outline=(30, 36, 46), width=2)
    # minor streets
    for x in range(0, W, random.choice([110])):
        pass
    for i, x in enumerate(range(40, W, 118)):
        d.line([x, 0, x + random.randint(-30, 30), H], fill=(120, 134, 152),
               width=3)
    for i, y in enumerate(range(60, H, 142)):
        d.line([0, y, W, y + random.randint(-30, 30)], fill=(120, 134, 152),
               width=3)
    # arterials
    d.line([120, 0, 420, H], fill=(150, 162, 180), width=10)
    d.line([0, 520, W, 700], fill=(150, 162, 180), width=8)
    # river band (left)
    d.polygon([(0, 0), (210, 0), (150, H), (0, H)], fill=(6, 10, 22))
    d.line([(210, 0), (150, H)], fill=(120, 134, 152), width=3)
    return im


def finish(im, crop):
    from PIL import Image, ImageDraw
    import numpy as np
    cx, cy = crop
    im = im.crop((cx, cy, cx + W, cy + H))
    a = np.asarray(im).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # vignette: darken edges to 0.72
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    vig = np.clip(1 - 0.28 * np.clip(dx * dx * 0.7 + dy * dy, 0, 1) ** 1.2,
                  0.72, 1.0)
    a *= vig[..., None]
    # bottom shade for the ETA card zone (bottom 30%)
    shade = np.clip((yy - H * 0.68) / (H * 0.32), 0, 1) ** 1.5 * 0.45
    a *= (1 - shade[..., None])
    im = Image.fromarray(a.astype(np.uint8))
    dr = ImageDraw.Draw(im, "RGBA")
    dr.rectangle([0, H - 120, W, H], fill=(5, 7, 10, 200))  # attribution bar
    im.save(OUT_PNG)
    print(f"wrote {OUT_PNG}")


def main():
    cx, cy = tile_xy(CENTER_LAT, CENTER_LON)
    x0, y0 = cx - COLS // 2, cy - ROWS // 2
    stitched = fetch_tiles(x0, y0)
    method = "osm-tiles"
    if stitched is None:
        print("tiles unavailable -> coded grid fallback", file=sys.stderr)
        im = coded_grid_fallback()
        method = "coded-grid"
        meta = {"method": method, "note": "coded fallback has no geo mapping"}
    else:
        im = dark_tint(stitched)
        method = "osm-tiles"
        sw, sh = im.size
        crop = ((sw - W) // 2, (sh - H) // 2)
        meta = {"method": method, "z": Z, "x0": x0, "y0": y0,
                "crop": list(crop),
                "center_lat": CENTER_LAT, "center_lon": CENTER_LON}
    if method == "osm-tiles":
        finish(im, meta["crop"])
    else:
        from PIL import Image
        im.save(OUT_PNG)
        print(f"wrote {OUT_PNG} (fallback)")
    json.dump(meta, open(OUT_META, "w"), indent=2)
    print(f"method={method}")


def latlon_to_map_px(lat, lon, meta):
    """Convert lat/lon to pixels in the finished 1080x1920 map."""
    gx, gy = latlon_to_global_px(lat, lon, meta["z"])
    return gx - meta["x0"] * 256 - meta["crop"][0], \
        gy - meta["y0"] * 256 - meta["crop"][1]


if __name__ == "__main__":
    main()
