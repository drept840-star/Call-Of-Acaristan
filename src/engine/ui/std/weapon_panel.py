"""WeaponPanel (MagIcons) - the 84px magazine-icon weapon panel.

Body moved verbatim from the M4 ``_draw_m4_hud`` / M5 ``_draw_hud`` weapon
blocks, which were identical. The mission supplies the data (``WeaponInfo``)
and the magazine painter (each mission bakes its own ``mag_icon`` sprite set and
keeps its procedural painter as the fallback), the engine supplies the layout.

The reload-bar duration per weapon is part of the panel's drawing, not of the
mission: it moved with the body (``RELOAD_MS``; anything unknown = pistol).
"""
from __future__ import annotations

from dataclasses import dataclass

import pygame

from engine.text import T

from ..theme import Theme

__all__ = ["RELOAD_MS", "WeaponInfo", "draw"]

PANEL_W = 246
PANEL_H = 84
MINIMAL_W = 268
RELOAD_MS = {"k9_smg": 72, "os12": 90, "fallow12": 132}      # anything else (sidearm) = 60
_MIN_STRIPS: dict = {}


def _minimal_strip(w: int, h: int, alpha: int = 204) -> pygame.Surface:
    key = (w, h, alpha)
    s = _MIN_STRIPS.get(key)
    if s is None:
        if len(_MIN_STRIPS) > 32:
            _MIN_STRIPS.clear()
        s = _MIN_STRIPS[key] = pygame.Surface((w, h), pygame.SRCALPHA)
        s.fill((11, 12, 14, alpha))
        pygame.draw.rect(s, (54, 44, 32, 240), (0, 0, w, h), 1)
        pygame.draw.rect(s, (255, 176, 64, 255), (0, 0, 3, h))
    return s


@dataclass
class WeaponInfo:
    """The panel's data: what the HUD needs to know about the held weapon."""
    cw: str = "pistol"
    label: str = "SIDEARM"
    caliber: str = "9MM"
    kind: str = "box"
    ammo: int = 0
    mag: int = 1
    spares: int = 0
    reloading: bool = False
    reload_timer: int = 0
    reserve: int | None = None
    reload_prog: float | None = None

    @classmethod
    def from_state(cls, state) -> "WeaponInfo":
        """Read the classic ``STATE`` weapon attributes (same rules as both missions)."""
        cw = getattr(state, "current_weapon", "pistol")
        if cw == "k9_smg":
            ammo, mag, spares = (getattr(state, "k9_ammo_in_mag", 0),
                                 getattr(state, "k9_mag_size", 24),
                                 getattr(state, "k9_spare_mags", 0))
            label, caliber, kind = "K-9 SMG", "9MM-S", "stick"
        elif cw == "os12":
            ammo, mag, spares = (getattr(state, "os12_ammo_in_mag", 0),
                                 getattr(state, "os12_mag_size", 25),
                                 getattr(state, "os12_spare_mags", 0))
            label, caliber, kind = "OS-12", "12GA", "stick"
        else:
            ammo, mag, spares = state.ammo_in_mag, state.mag_size, state.spare_mags
            label, caliber, kind = "SIDEARM", "9MM", "box"
        return cls(cw=cw, label=label, caliber=caliber, kind=kind, ammo=ammo, mag=mag,
                   spares=spares, reloading=bool(getattr(state, "is_reloading", False)),
                   reload_timer=getattr(state, "reload_timer", 0))


def draw(surface: pygame.Surface, theme: Theme, info: WeaponInfo, *, panel_bg, mag_icon,
         x: int = 24, y: int | None = None, panel_h: int = PANEL_H,
         reload_label_dx: int = 0) -> None:
    """Draw the weapon panel; ``mag_icon(surface, mx, my, kind, rounds, cap, active)`` paints one mag.

    ``panel_h`` and ``reload_label_dx`` exist for the M3 variant (92px firearm
    panel, "RELOADING" 2px right of M4/M5's); the defaults are the M4/M5 look.
    """
    panel_y = (y if y is not None else theme.height - 40) - panel_h - 2
    if theme.extra.get("minimal_hud", False):
        strip_w = MINIMAL_W
        surface.blit(_minimal_strip(strip_w, panel_h), (x, panel_y))
        shell_mode = info.kind == "shell"
        total_reserve = (
            int(info.reserve)
            if info.reserve is not None
            else int(info.spares) * int(info.mag)
        )
        total_reserve = max(0, total_reserve)
        mx0, my0 = x + 148, panel_y + 16
        for i in range(4):
            is_active = i == 0
            if is_active:
                rounds, cap = info.ammo, info.mag
            elif info.reserve is not None or shell_mode:
                cap = info.mag
                rounds = max(0, min(cap, total_reserve - (i - 1) * cap))
            else:
                cap = info.mag
                rounds = info.mag if info.spares >= i else 0
            mag_icon(surface, mx0 + i * 28, my0, info.kind, rounds, cap, is_active)
        max_shown = 3 * max(1, int(info.mag))
        f_small = theme.font_terminal_small
        f_big = theme.font_terminal or f_small
        if shell_mode and total_reserve > max_shown:
            over = f_small.render("+%d" % (total_reserve - max_shown), True, theme.c_white)
            surface.blit(over, (mx0 + 3 * 28 + 12 - over.get_width() // 2, panel_y + 67))
        tx_right = x + 136
        shadow = (6, 8, 10)
        low = info.ammo <= 0 or (info.mag > 1 and info.ammo <= max(1, int(info.mag) // 5))
        ammo_col = (224, 74, 62) if low else theme.c_terminal
        lbl_txt = str(info.label).upper()
        lbl_s = f_small.render(lbl_txt, True, theme.c_white)
        surface.blit(f_small.render(lbl_txt, True, shadow), (tx_right - lbl_s.get_width() + 1, panel_y + 11))
        surface.blit(lbl_s, (tx_right - lbl_s.get_width(), panel_y + 10))
        a_txt = str(int(info.ammo))
        c_txt = " / %d" % int(info.mag)
        a_s = f_big.render(a_txt, True, ammo_col)
        c_s = f_big.render(c_txt, True, theme.c_grey)
        ax = tx_right - (a_s.get_width() + c_s.get_width())
        ay = panel_y + 27
        surface.blit(f_big.render(a_txt, True, shadow), (ax + 1, ay + 1))
        surface.blit(a_s, (ax, ay))
        surface.blit(f_big.render(c_txt, True, shadow), (ax + a_s.get_width() + 1, ay + 1))
        surface.blit(c_s, (ax + a_s.get_width(), ay))
        reserve_lbl = (T("hud.shells", n=total_reserve) if shell_mode
                       else T("hud.mags", n=int(info.spares)))
        r_s = f_small.render(reserve_lbl, True, theme.c_grey)
        surface.blit(f_small.render(reserve_lbl, True, shadow), (tx_right - r_s.get_width() + 1, panel_y + 59))
        surface.blit(r_s, (tx_right - r_s.get_width(), panel_y + 58))
        if info.reloading:
            if info.reload_prog is not None:
                prog = info.reload_prog
            else:
                dur = RELOAD_MS.get(info.cw, 60)
                prog = 1.0 - info.reload_timer / dur if info.reload_timer > 0 else 0.0
            prog = max(0.0, min(1.0, prog))
            pygame.draw.rect(surface, (24, 30, 34), (x, panel_y + panel_h - 3, strip_w, 3))
            pygame.draw.rect(surface, theme.c_terminal, (x, panel_y + panel_h - 3, int(strip_w * prog), 3))
            rel_txt = T("hud.reloading")
            rel_s = f_small.render(rel_txt, True, theme.c_terminal)
            rx = x + strip_w - rel_s.get_width() + reload_label_dx
            ry = panel_y - rel_s.get_height() - 4
            surface.blit(f_small.render(rel_txt, True, shadow), (rx + 1, ry + 1))
            surface.blit(rel_s, (rx, ry))
        return
    surface.blit(panel_bg(PANEL_W, panel_h), (x, panel_y))
    pygame.draw.line(surface, theme.c_krap_blue, (x, panel_y), (x, panel_y + panel_h), 3)
    ammo_x, ammo_y = x + 6, panel_y + 6
    shell_mode = info.kind == "shell"
    total_reserve = (
        int(info.reserve)
        if info.reserve is not None
        else int(info.spares) * int(info.mag)
    )
    total_reserve = max(0, total_reserve)
    for i in range(4):
        is_active = i == 0
        if is_active:
            rounds, cap = info.ammo, info.mag
        elif info.reserve is not None or shell_mode:
            cap = info.mag
            rounds = max(0, min(cap, total_reserve - (i - 1) * cap))
        else:
            cap = info.mag
            rounds = info.mag if info.spares >= i else 0
        mag_icon(surface, ammo_x + 8 + i * 34, ammo_y + 8, info.kind, rounds, cap, is_active)
    max_shown = 3 * max(1, int(info.mag))
    if shell_mode and total_reserve > max_shown:
        over = theme.font_terminal_small.render(
            "+%d" % (total_reserve - max_shown), True, (212, 174, 78)
        )
        surface.blit(over, (ammo_x + 8 + 3 * 34 + 12 - over.get_width() // 2, ammo_y + 56))
    tc = theme.c_terminal if info.ammo > 0 else (220, 60, 60)
    tx = ammo_x + 154
    surface.blit(theme.font_terminal_small.render(info.label, True, (150, 210, 190)),
                 (tx, ammo_y - 6))
    surface.blit(theme.font_terminal_small.render("{}/{}".format(int(info.ammo), int(info.mag)),
                                                  True, tc), (tx, ammo_y + 10))
    surface.blit(theme.font_terminal_small.render(info.caliber, True, (100, 130, 120)),
                 (tx, ammo_y + 28))
    reserve_lbl = (T("hud.shells", n=total_reserve) if shell_mode
                   else T("hud.mags", n=int(info.spares)))
    surface.blit(theme.font_terminal_small.render(reserve_lbl, True, (140, 150, 130)),
                 (tx, ammo_y + 46))
    if info.reloading:
        bar_x, bar_y = ammo_x + 148, ammo_y + 64
        if info.reload_prog is not None:
            prog = info.reload_prog
        else:
            dur = RELOAD_MS.get(info.cw, 60)
            prog = 1.0 - info.reload_timer / dur if info.reload_timer > 0 else 0.0
        prog = max(0.0, min(1.0, prog))
        pygame.draw.rect(surface, (50, 50, 50), (bar_x, bar_y, 80, 8), border_radius=2)
        pygame.draw.rect(surface, (220, 160, 40), (bar_x, bar_y, int(80 * prog), 8),
                         border_radius=2)
        surface.blit(theme.font_terminal_small.render(T("hud.reloading"), True, (220, 160, 40)),
                     (bar_x + reload_label_dx, bar_y + 12))
