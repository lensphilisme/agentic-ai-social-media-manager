# Route-3D Motifs

Motif vocabulary for 3D-ish journey films — pins, pulses, self-drawing routes, label chips and ETA cards on a dark map. This is a motifs library, not a template: it performs no render of its own. Any motion template may list it among its skills when it needs journey-map vocabulary.

## Source

The motif emitters live in `motion-design/templates/route_3d/motifs.py` (an import shim re-exporting `motion-design/templates/route-3d/motifs.py`). Both template directories are kept on disk as archived motif source — `route-3d` and `route_3d` were deleted as templates on 2026-12-03 (see `docs/MOTION-DESIGN.md` §2), but the motif code stays so templates can reuse it. Do not delete the vendored source.

## Palette and styles

`GOLD #E9D189`, `CYAN #22D3EE`, `MINT #5EEAD4`, `WHITE #FFFFFF`, `DIM #8A93A0`, `INK #0E1319`; 30 fps. Named styles: `STYLE_CYAN`, `STYLE_GOLD`, `STYLE_MINT`.

## Emitters (`film` is the GSAP composition the emitter appends to)

- `dot_svg(x, y, r, core, halo)` — a glowing leading dot (white core, coloured halo).
- `emit_pin(film, pid, x, y, color, t0, chip_text)` — a pin drops from above and lands with a label chip.
- `emit_pulse(film, gid, x, y, color, t0, n, r0, grow, dur)` — expanding pulse rings at a point.
- `emit_route(film, rid, pts, t0, dur, color, smooth)` — the route draws itself along smoothed points, led by a glowing dot.
- `emit_chip(film, cid, x, y, text, color, t0, fs)` — a label chip.
- `emit_eta_card(film, cid, title, dist, dist_unit, eta, eta_unit, t0)` — the distance/ETA card that slides up at the end.

## Honesty note

This entry is a reference playbook for a motif library, like the other studio skills — only `genart-film` is wired code in this system. No template currently lists `route-3d-motifs` in its own skills; it is indexed so a template can list it when it needs journey motifs.
