"""route_3d import shim.

The template directory is named ``route-3d`` (hyphen), which Python cannot
import directly. This package exposes the same code under the importable
name ``templates.route_3d`` so other videos can stack the motif vocabulary::

    from templates.route_3d.motifs import emit_pin, emit_route, emit_eta_card

The real source of truth stays in ``templates/route-3d/motifs.py``.
"""
from .motifs import (  # noqa: F401
    GOLD, CYAN, MINT, WHITE, DIM, INK, FPS,
    STYLE_CYAN, STYLE_GOLD, STYLE_MINT,
    dot_svg, emit_pin, emit_pulse, emit_route, emit_chip, emit_eta_card,
)
