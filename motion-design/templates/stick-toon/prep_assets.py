#!/usr/bin/env python3
"""prep_assets.py — sprite sheet -> expression cells for stick-toon.

1. Slices the generated 5-expression sprite sheet into equal columns.
2. Background-removes each cell with rembg new_session("u2net")
   (NEVER plain remove() -- defaults to a 1GB session that OOM-kills).
3. Peg-registers: uniform cell size (900x900), uniform character height,
   feet on ONE shared baseline (y=880), horizontally centered.
4. Writes assets/dave_<expr>.png + a contact sheet for eye-checking.

Run with the venv python (has rembg):
    templates/stick-toon/.venv/bin/python prep_assets.py
"""
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
SHEET = os.path.join(
    ASSETS, "media-generation-dave-sheet-0-434a5de5-01b7-4504-9ab4-cb0d633b998a.png")
EXPRS = ["sleepy", "happy", "shocked", "sad", "determined"]

CELL = 900
FEET_Y = 880        # shared feet baseline inside the cell
CHAR_H = 856        # normalized character height (bbox)


def slice_sheet(sheet):
    w, h = sheet.size
    cw = w / 5
    cells = []
    for i in range(5):
        x0 = int(i * cw + (12 if i > 0 else 4))
        x1 = int((i + 1) * cw - (12 if i < 4 else 4))
        cells.append(sheet.crop((x0, 0, x1, h)))
    return cells


def cutout(cell):
    from rembg import remove, new_session
    session = new_session("u2net")
    return remove(cell.convert("RGB"), session=session)


def register(rgba):
    """Normalize to CELLxCELL: uniform height, feet at FEET_Y, centered."""
    bbox = rgba.getbbox()
    assert bbox, "empty cutout!"
    fig = rgba.crop(bbox)
    bw, bh = fig.size
    s = CHAR_H / bh
    fig = fig.resize((max(1, int(bw * s)), CHAR_H), Image.LANCZOS)
    canvas = Image.new("RGBA", (CELL, CELL), (0, 0, 0, 0))
    cx = (CELL - fig.size[0]) // 2
    canvas.alpha_composite(fig, (cx, FEET_Y - CHAR_H))
    return canvas


def main():
    sheet = Image.open(SHEET)
    print("sheet:", sheet.size)
    cells = slice_sheet(sheet)
    outs = []
    for expr, cell in zip(EXPRS, cells):
        rgba = cutout(cell)
        reg = register(rgba)
        out = os.path.join(ASSETS, f"dave_{expr}.png")
        reg.save(out)
        outs.append(reg)
        print(f"{expr}: cell {cell.size} -> {out}")
    # contact sheet for eye-check
    contact = Image.new("RGBA", (CELL * 5 + 40, CELL + 20), (255, 255, 255, 255))
    for i, im in enumerate(outs):
        contact.alpha_composite(im, (i * (CELL + 10), 10))
    contact.save(os.path.join(ASSETS, "_check_contact.png"))
    print("contact sheet: assets/_check_contact.png")


if __name__ == "__main__":
    main()
