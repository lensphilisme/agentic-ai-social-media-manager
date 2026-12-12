"""storyboard-film / camera.py

Seek-safe GSAP camera verbs for the #camera rig.

Rig: #camera (positioned div, 1080x1920) containing .layer-bg,
.layer-mid, .layer-fg (absolutely positioned full-frame divs).
Camera moves are transforms on #camera; parallax moves the layers
at different rates INSIDE the rig.

Every verb is a pure function: (tl, at, dur, **kw) -> None.
It appends real tweens only (seek-safe per AGENTS.md: no onUpdate,
no tl.call for visual state, baked initial states set by template.py
at creation).

Scale math: the rig is 1080x1920. A zoom is scale on #camera with
transformOrigin "50% 50%" (set once at creation — symmetric div,
no smoothOrigin trap).
"""

# Parallax rate per layer: bg drifts least, fg most.
PARALLAX_RATES = {"bg": 0.3, "mid": 0.6, "fg": 1.0}


def _cam(tl, at, dur, x=None, y=None, scale=None, ease="sine.inOut"):
    """Core camera tween on #camera. Pass only what changes."""
    v = {}
    if x is not None:
        v["x"] = x
    if y is not None:
        v["y"] = y
    if scale is not None:
        v["scale"] = scale
    tl.to("#camera", v | {"duration": dur, "ease": ease}, at)


def zoom_in(tl, at, dur, mag=1.35, ease="sine.inOut"):
    """Intimacy: attention narrowing. Slow."""
    _cam(tl, at, dur, scale=mag, ease=ease)


def zoom_out(tl, at, dur, mag=1.35, ease="sine.inOut"):
    """Vastness: context, aftermath. Starts tight, ends wide.

    NOTE: the shot must START at scale=mag — template.py bakes that
    initial state at creation (seek-safe), this verb only tweens out.
    """
    _cam(tl, at, dur, scale=1.0, ease=ease)


def pan(tl, at, dur, dx=120, dy=0, ease="sine.inOut"):
    """Surveying: gentle lateral/vertical drift."""
    _cam(tl, at, dur, x=dx, y=dy, ease=ease)


def parallax(tl, at, dur, dx=120, ease="sine.inOut"):
    """Depth: layers drift at 0.3x/0.6x/1.0x. The world feels real.

    Implemented as opposing tweens: #camera stays put, layers move.
    (Equivalent to camera moving the other way; keeps #camera's
    transform clean for shot-to-shot continuity.)
    """
    for layer, rate in ((".layer-bg", 0.3), (".layer-mid", 0.6), (".layer-fg", 1.0)):
        tl.to(
            f"#camera {layer}",
            {"x": -dx * rate, "duration": dur, "ease": ease},
            at,
        )


def push_through(tl, at, dur, ease="power2.in"):
    """Transition: the foreground rushes past the camera into the
    next world. fg scales 1.0 -> 3.2 while fading; next shot's art
    should already be staged underneath at scale ~1.0.

    Split into two halves so a shot boundary can sit at at+dur/2:
    [0, dur/2]: fg grows 1.0 -> 3.2 (passing the lens)
    [dur/2, dur]: fg opacity -> 0 (fully past)
    """
    half = dur / 2
    tl.to(
        "#camera .layer-fg",
        {"scale": 3.2, "transformOrigin": "50% 50%",
         "duration": half, "ease": ease},
        at,
    )
    tl.to(
        "#camera .layer-fg",
        {"opacity": 0, "duration": half, "ease": "sine.out"},
        at + half,
    )


def hold(tl, at, dur, drift=8):
    """Let the moment breathe: barely-there drift so the frame
    never feels frozen, without reading as a move."""
    tl.to(
        "#camera",
        {"x": f"+={drift}", "y": f"+={-drift}",
         "duration": dur, "ease": "sine.inOut"},
        at,
    )


def settle(tl, at):
    """Return #camera to neutral between shots. Call at every shot
    boundary BEFORE staging the next shot's initial state."""
    tl.set("#camera", {"x": 0, "y": 0, "scale": 1, "opacity": 1})
    for layer in (".layer-bg", ".layer-mid", ".layer-fg"):
        tl.set(f"#camera {layer}", {"x": 0, "y": 0, "scale": 1, "opacity": 1})
