"""Hostiles - the HOSTILES counter box.

Body moved verbatim from the M4 ``_draw_m4_hud`` / M5 ``_draw_hud`` blocks,
which differed only in how the count is computed (M5 counts living, non-passive
enemies; M4 counts every entry) - that stays with the mission, the box does not.
"""
from __future__ import annotations

import pygame

from engine.text import T

from ..theme import Theme

__all__ = ["draw"]

BOX_W = 180
BOX_H = 26


def draw(surface: pygame.Surface, theme: Theme, count: int, *, x: int = 20, y: int = 20,
         label: str | None = None) -> None:
    """Draw the hostiles counter in the top-left corner (string: ``hud.hostiles``).

    ``label`` is the legacy override: a ``{}``-template formatted with the count.
    """
    text = label.format(int(count)) if label is not None else T("hud.hostiles", n=int(count))
    if theme.extra.get("minimal_hud", False):
        col = theme.c_terminal if int(count) <= 0 else theme.c_amber
        sh = theme.font_terminal_small.render(text, True, (6, 8, 10))
        img = theme.font_terminal_small.render(text, True, col)
        pw = img.get_width() + 22
        ph = img.get_height() + 8
        scrim = pygame.Surface((pw, ph), pygame.SRCALPHA)
        scrim.fill((11, 12, 14, 180))
        pygame.draw.rect(scrim, (54, 44, 32, 230), (0, 0, pw, ph), 1)
        pygame.draw.rect(scrim, (*theme.c_amber[:3], 255), (0, 0, 3, ph))
        surface.blit(scrim, (x - 8, y - 4))
        surface.blit(sh, (x + 4, y + 1))
        surface.blit(img, (x + 3, y))
        return
    surface.blit(theme.panel(BOX_W, BOX_H), (x, y))
    surface.blit(theme.font_terminal_small.render(text, True, theme.c_terminal),
                 (x + 10, y + 5))
