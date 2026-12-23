"""Shared 3D tactical HUD (M6 Train/Yard, M7 Raid, M8 Trap/Mansion).

Minimal borderless 2-color layout:
* top-left: 1-line objective (auto-fades after 5 s; Tab peeks it back)
* top-center (or top-right when no minimap): MGS-style codec transmission
* bottom-left: borderless segmented HP strip
* bottom-right: compact weapon + ammo + mag-icon strip tucked under the gun
* bottom-center: contextual key prompts only when needed
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import pygame

from core.config import HEIGHT, WIDTH, font_terminal_small
from engine.core import now_ms as _now_ms
from engine.ui import Theme as _Theme
from engine.ui import crosshair as _reticle
from engine.ui import health_bar as _health_bar
from engine.ui import hostiles as _hostiles
from engine.ui import objective_banner as _objective_banner
from engine.ui import weapon_panel as _weapon_panel
from entities.art_cache import get_panel_bg
from ui.hud import THEME, MiniMap
from ui.radio import draw_radio as _draw_radio

CELL = 0.5           # metres per minimap tile
TILE = 64            # the 2D world's tile size in px: MiniMap's unit
OBJECTIVE_COL = (255, 220, 100)   # the 2D minimap's objective square
HUD_MARGIN = 28

BONE = (232, 230, 220)
BONE_DIM = (168, 172, 166)
ACCENT = (86, 224, 134)

MINIMAL_THEME = _Theme(
    size=THEME.size,
    letter_h=THEME.letter_h,
    tile_size=THEME.tile_size,
    font_prompt=THEME.font_terminal_small,
    font_terminal=THEME.font_terminal,
    font_terminal_small=THEME.font_terminal_small,
    font_dialogue=THEME.font_dialogue,
    font_speaker=THEME.font_speaker,
    font_title=THEME.font_title,
    font_btn=THEME.font_btn,
    c_white=BONE,
    c_grey=BONE_DIM,
    c_orange=THEME.c_orange,
    c_terminal=ACCENT,
    c_krap_blue=THEME.c_krap_blue,
    speaker_colors=THEME.speaker_colors,
    extra={"minimal_hud": True, "objective_alpha": 255},
)

_OBJ_HOLD_MS = 4400
_OBJ_FADE_MS = 5000
_OBJ_STATE = {"text": None, "changed_ms": 0, "peek_until_ms": 0}
_PROMPT_CACHE: dict = {}


def reset_hud() -> None:
    """Reset objective auto-fade state on scene start/redeploy."""
    _OBJ_STATE["text"] = None
    _OBJ_STATE["changed_ms"] = _now_ms()
    _OBJ_STATE["peek_until_ms"] = 0


def peek_objective(duration_ms: int = 3500) -> None:
    """Temporarily reveal the top-left objective (bound to Tab)."""
    _OBJ_STATE["peek_until_ms"] = _now_ms() + int(duration_ms)

_MAP = {}            # the baked MiniMap and its grid origin (built once)


def _grid(bounds, blockers, platform, rails, road_x):
    """Rasterise the yard into the 2D game's tile letters (m6 palette):
    ``W`` wall, ``C`` cover, ``O`` platform, ``Y`` its yellow edge, ``K``
    rail, ``g`` the truck road, ``.`` snow."""
    bx0, bx1, bz0, bz1 = bounds
    x1, z0 = bx1 + 1.0, bz0 - 1.0
    cols = int(math.ceil((bx1 - bx0 + 2.0) / CELL))
    rows = int(math.ceil((bz1 - bz0 + 2.0) / CELL))
    solids = [(a, c, d, f) for a, b, c, d, e, f in blockers
              if b < 1.5 and d - a <= 50 and f - c <= 25]
    px0, pz0, px1, pz1 = platform
    grid = []
    for r in range(rows):
        z = z0 + (r + 0.5) * CELL
        row = []
        for c in range(cols):
            x = x1 - (c + 0.5) * CELL          # engine3d mirrors x: +x is west
            if not (bx0 <= x <= bx1 and bz0 <= z <= bz1):
                row.append("W")
            elif any(a <= x <= d and cc <= z <= f for a, cc, d, f in solids):
                row.append("C")
            elif px0 <= x <= px1 and pz0 <= z <= pz1:
                row.append("Y" if z - pz0 < CELL else "O")
            elif any(abs(z - zr) < 0.75 for zr in rails):
                row.append("K")
            elif abs(x - road_x) < 2.5:
                row.append("g")
            else:
                row.append(".")
        grid.append("".join(row))
    return grid, (x1, z0)


def build_minimap(bounds, blockers, platform, rails, road_x):
    if "map" not in _MAP:
        grid, origin = _grid(bounds, blockers, platform, rails, road_x)
        _MAP["map"] = MiniMap(grid, tile_size=TILE, palette="m6")
        _MAP["origin"] = origin
    return _MAP["map"]


def _px(x, z):
    """Yard metres -> the minimap's world pixels."""
    x1, z0 = _MAP["origin"]
    return (x1 - x) / CELL * TILE, (z - z0) / CELL * TILE


def _actor(x, z, angle=0.0):
    rect = pygame.Rect(0, 0, 2, 2)
    px, py = _px(x, z)
    rect.center = (int(px), int(py))
    return SimpleNamespace(rect=rect, angle=angle)


def minimap(surface, player, facing, enemies, objective):
    """``player`` / ``objective`` (x, z), ``facing`` (dx, dz), ``enemies``
    [(x, z)].  The heading becomes the panel's screen angle (x mirrored, z
    down).  No camera box: the 2D one marks the screen's slice of the map."""
    mm = _MAP.get("map")
    if mm is None:
        return
    me = _actor(player[0], player[1], math.atan2(facing[1], -facing[0]))
    mm.draw(surface, me, [_actor(x, z) for x, z in enemies], None, None,
            notebook_pos=_px(*objective) if objective else None)


def _objective_alpha(text: str) -> int:
    now = _now_ms()
    if _OBJ_STATE["text"] != text or now < _OBJ_STATE["changed_ms"]:
        _OBJ_STATE["text"] = text
        _OBJ_STATE["changed_ms"] = now
    try:
        from game import input_adapter as _ia
        if _ia.apply(pygame.key.get_pressed())[pygame.K_TAB]:
            _OBJ_STATE["peek_until_ms"] = max(_OBJ_STATE["peek_until_ms"], now + 600)
    except Exception:
        pass
    if now < _OBJ_STATE["peek_until_ms"]:
        rem = _OBJ_STATE["peek_until_ms"] - now
        return 255 if rem >= 600 else max(0, int(255 * rem / 600.0))
    age = now - _OBJ_STATE["changed_ms"]
    if age <= _OBJ_HOLD_MS:
        return 255
    if age >= _OBJ_FADE_MS:
        return 0
    return int(255 * (1.0 - (age - _OBJ_HOLD_MS) / float(_OBJ_FADE_MS - _OBJ_HOLD_MS)))


def objective(surface, text, *, with_radio=True):
    from core import subtitles_i18n as _i18n
    disp = _i18n.tr_objective(str(text))
    MINIMAL_THEME.extra["objective_alpha"] = _objective_alpha(disp)
    _objective_banner.draw(surface, disp, MINIMAL_THEME, x=HUD_MARGIN, y=24, label="")
    if with_radio:
        _draw_radio(surface, anchor="upper_left", minimal=True)


def hostiles(surface, count):
    _hostiles.draw(surface, MINIMAL_THEME, count, x=HUD_MARGIN, y=54)


def _mag_icon(surface, mx, my, kind, rounds, capacity, active):
    """The same K-9 stick mag as the 2D weapon panel (draw._panel_mag_icon)."""
    from .draw import _panel_mag_icon          # late: pulls in the 2D mission
    _panel_mag_icon(surface, mx, my, kind, rounds, capacity, active)


def weapon(surface, hp, hp_max, mag, mag_size, reserve, reload_left, reload_s,
           cw="k9_smg", label="K-9 SMG", caliber="9MM-S", kind="stick", reload_ms=None,
           slot_prog=None, slot_count=None):
    """Bottom-left HP strip and bottom-right weapon block."""
    _health_bar.draw(surface, MINIMAL_THEME, hp, hp_max,
                     panel_bg=get_panel_bg, x=HUD_MARGIN,
                     y=HEIGHT - HUD_MARGIN - _health_bar.PANEL_H)
    dur = reload_ms if reload_ms is not None else _weapon_panel.RELOAD_MS.get(cw, 60)
    reloading = reload_left > 0.0
    prog = max(0.0, min(1.0, 1.0 - reload_left / reload_s)) if (reloading and reload_s > 0.0) else 0.0
    res = max(0, int(reserve))
    incoming = min(max(0, int(mag_size) - int(mag)), res) if reloading else 0
    s_prog = prog if slot_prog is None else slot_prog
    s_count = incoming if slot_count is None else slot_count
    info = _weapon_panel.WeaponInfo(
        cw=cw, label=label, caliber=caliber, kind=kind,
        ammo=mag, mag=mag_size, spares=-(-res // max(1, int(mag_size))),
        reloading=reloading,
        reload_timer=max(1, int(round(dur * reload_left / reload_s))) if reloading else 0,
        reserve=res, reload_prog=prog)
    def _icon(surf, mx, my, ikind, rounds, capacity, active):
        from .draw import _panel_mag_icon
        _panel_mag_icon(
            surf, mx, my, ikind, rounds, capacity, active,
            reload_prog=s_prog if active else 0.0,
            incoming=s_count if active else 0,
        )
    _weapon_panel.draw(
        surface, MINIMAL_THEME, info, panel_bg=get_panel_bg, mag_icon=_icon,
        x=WIDTH - _weapon_panel.MINIMAL_W - HUD_MARGIN,
        y=HEIGHT - HUD_MARGIN + 2,
    )
    try:
        from core.state import STATE as _ST
        _ST._hud3d_weapon = (str(label), int(mag), int(mag_size), int(info.spares), _now_ms())
    except Exception:
        pass


def reticle(surface, spread=0):
    """Combat reticle pinned to the screen centre (honours accessibility prefs)."""
    from core.user_settings import SETTINGS
    try:
        if not SETTINGS.show_crosshair:
            return
        size = max(3, int(SETTINGS.crosshair_size))
        cb = SETTINGS.colorblind_mode
    except Exception:
        size, cb = 6, "none"
    col = _reticle.color_for(cb, default=BONE)
    _reticle.draw_combat(surface, WIDTH // 2, HEIGHT // 2, size=size + spread, color=col)


def prompt(surface, label, key=None):
    """Contextual interaction / cover / reload strip (borderless, cached)."""
    pkey = (str(label).upper(), None if key is None else str(key).upper())
    panel = _PROMPT_CACHE.get(pkey)
    if panel is None:
        if len(_PROMPT_CACHE) > 32:
            _PROMPT_CACHE.clear()
        txt, ktxt = pkey
        lbl = font_terminal_small.render(txt, True, BONE)
        sh = font_terminal_small.render(txt, True, (6, 8, 10))
        h = max(28, lbl.get_height() + 10)
        pad_l = 12
        cap_w = max(22, font_terminal_small.size(ktxt)[0] + 10) if ktxt else 0
        w = pad_l + (cap_w + 10 if ktxt else 0) + lbl.get_width() + 12
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        panel.fill((10, 14, 18, 210))
        tx = pad_l
        if ktxt:
            cap = pygame.Rect(pad_l, (h - 20) // 2, cap_w, 20)
            panel.fill(ACCENT, cap)
            kt = font_terminal_small.render(ktxt, True, (10, 14, 18))
            panel.blit(kt, (cap.centerx - kt.get_width() // 2, cap.centery - kt.get_height() // 2))
            tx = cap.right + 10
        ty = (h - lbl.get_height()) // 2
        panel.blit(sh, (tx + 1, ty + 1))
        panel.blit(lbl, (tx, ty))
        _PROMPT_CACHE[pkey] = panel
    x = (WIDTH - panel.get_width()) // 2
    y = HEIGHT - 72
    surface.blit(panel, (x, y))
