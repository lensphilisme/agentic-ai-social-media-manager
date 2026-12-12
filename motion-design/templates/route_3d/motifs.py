"""Shim: re-exports the route-3d motif vocabulary from the hyphenated
template directory (``templates/route-3d/motifs.py``) under the importable
name ``templates.route_3d.motifs``. No logic lives here."""
import importlib.util
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.normpath(os.path.join(_HERE, "..", "route-3d", "motifs.py"))

_spec = importlib.util.spec_from_file_location("_route_3d_motifs_impl", _SRC)
_impl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_impl)

GOLD = _impl.GOLD
CYAN = _impl.CYAN
MINT = _impl.MINT
WHITE = _impl.WHITE
DIM = _impl.DIM
INK = _impl.INK
FPS = _impl.FPS
STYLE_CYAN = _impl.STYLE_CYAN
STYLE_GOLD = _impl.STYLE_GOLD
STYLE_MINT = _impl.STYLE_MINT
dot_svg = _impl.dot_svg
emit_pin = _impl.emit_pin
emit_pulse = _impl.emit_pulse
emit_route = _impl.emit_route
emit_chip = _impl.emit_chip
emit_eta_card = _impl.emit_eta_card

__all__ = ["GOLD", "CYAN", "MINT", "WHITE", "DIM", "INK", "FPS",
           "STYLE_CYAN", "STYLE_GOLD", "STYLE_MINT",
           "dot_svg", "emit_pin", "emit_pulse", "emit_route", "emit_chip",
           "emit_eta_card"]
