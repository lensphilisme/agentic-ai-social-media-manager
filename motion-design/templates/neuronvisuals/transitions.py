#!/usr/bin/env python3
"""transitions.py -- dip-to-black and the closer fade.

dip_to_black covers the SCENE layer only (rect#dip is the last child of
#camera): labels/HUD/thesis in svg#ui persist through the dip (rank 5).
The closer fade covers the whole frame (topmost).
"""
from figures import _n


def dip_to_black(film, t, down=0.2, hold=0.1, up=0.2):
    """M7 dip-to-black. Default total 0.5s (12/6/12f @60fps); rank 5's
    faster 0.4s variant via dip_to_black(t, 0.17, 0.06, 0.17)."""
    film.js(f'tl.to("#dip", {{opacity: 1, duration: {_n(down)}, '
            f'ease: "power2.in"}}, {_n(t)});', t + down)
    film.js(f'tl.to("#dip", {{opacity: 0, duration: {_n(up)}, '
            f'ease: "power1.out"}}, {_n(t+down+hold)});',
            t + down + hold + up)


def closer(film, t_start=None, dur=0.5, hold=0.0):
    """M8 closer: whole-frame fade to black, slight ease-in. t_start
    defaults to duration - dur - hold. hold=0.0 default: the fade starts
    the moment the tableau completes (rank 1 passes hold~4.0 because its
    payoff lands at 8.2s)."""
    if t_start is None:
        t_start = film.duration - dur - hold
    film.js(f'tl.to("#closer", {{opacity: 1, duration: {_n(dur)}, '
            f'ease: "power1.in"}}, {_n(t_start)});', t_start + dur)
    film._closer_done = True
