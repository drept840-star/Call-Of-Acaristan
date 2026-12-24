"""Draw-time blending between 60 Hz game steps (setting "Frame Rate: SCREEN").

The game always thinks in 1/60 s steps. On a faster screen some frames fall
between two steps, so the top-down missions draw the player, the enemies and
the bullets part-way from the last step to the current one. ``GAME.render``
blends the camera the same way. The game's own numbers are put back right
after the draw, so nothing here can change what happens in a fight.
"""
from contextlib import contextmanager

from core.state import STATE

SNAP_PX = 64        # further than a tile in one step is a teleport: do not glide
_LISTS = ("enemies", "bullets", "thrown_bottles", "m4_allies")
_prev = {}          # id(mover) -> (mover, x, y) before the last step


def screen_hz():
    """Refresh rate of the window's screen, or 0 when 60 fps already fills it."""
    import pygame
    try:
        hz = int(pygame.display.get_current_refresh_rate())
    except Exception:
        return 0
    return hz if hz > 62 else 0


def _movers():
    for one in (STATE.player, getattr(STATE, "m5_maru", None)):
        if one:
            yield one
    for name in _LISTS:
        yield from getattr(STATE, name, None) or ()


def _get(o):
    return (o["x"], o["y"]) if isinstance(o, dict) else o.rect.topleft


def _put(o, xy):
    if isinstance(o, dict):
        o["x"], o["y"] = xy
    else:
        o.rect.topleft = xy


def remember():
    """Call right before each game step."""
    _prev.clear()
    for o in _movers():
        _prev[id(o)] = (o,) + tuple(_get(o))


def forget():
    _prev.clear()


@contextmanager
def blended(alpha):
    """Movers stand ``alpha`` of the way into the last step while drawing."""
    moved = []
    try:
        for o in _movers():
            was = _prev.get(id(o))
            if was is None or was[0] is not o:
                continue
            x, y = now = _get(o)
            dx, dy = x - was[1], y - was[2]
            if not (dx or dy) or max(abs(dx), abs(dy)) > SNAP_PX:
                continue
            at = (was[1] + dx * alpha, was[2] + dy * alpha)
            if not isinstance(o, dict):
                at = (round(at[0]), round(at[1]))       # pygame.Rect holds whole pixels
            _put(o, at)
            moved.append((o, now, at))
        yield
    finally:
        for o, now, at in moved:
            if tuple(_get(o)) == at:                    # a scene that placed it itself wins
                _put(o, now)
