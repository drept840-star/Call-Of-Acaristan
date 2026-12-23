"""KRAPNET frosted-glass 3D presentation for Multiplayer & Operations.

Pairs Oswald condensed display headings with IBM Plex Mono technical
telemetry over the live 3D arena flythrough (``ui/mp_arena_bg3d.py``) and
the physical ``ZARYA-86`` CRT/LCD operations monitor bezel over ``menu3d``.
"""
import math
import pygame
from core import profile_store
from core.config import TILE_SIZE, audio as _audio, get_scaled_mouse
from core.state import STATE
from engine.core import now_ms as _now_ms
from engine.text import T as _T  # RPE6 Phase 4 text table
from missions import arena as AR
from ui import kit
from ui import mp_arena_bg3d as _bg3d

BG = (8, 8, 10)
PLATE = (12, 12, 14)
GLASS_RGB = (10, 12, 16)
GLASS_HI = (18, 22, 28)
GLASS_SEL = (32, 24, 14)
CARD_BG = (14, 15, 18)
CARD_HOVER = (22, 24, 28)
CARD_SEL = (36, 27, 13)
EDGE = (58, 48, 36)
EDGE_SOFT = (40, 36, 30)
ACCENT = (255, 176, 64)
ORANGE = (255, 128, 24)
CYAN = (118, 198, 214)
TEXT = (232, 228, 216)
DIM = (152, 148, 136)
MUTED = (104, 102, 96)
GREEN = (155, 194, 134)
BLUE = (110, 175, 255)
BAD = (238, 108, 88)

_PICKUP_PIPS = {
    'R': (90, 230, 130),
    'B': (110, 175, 255),
    'W': (242, 156, 72),
    'M': (204, 128, 240),
    'S': (184, 214, 118),
}

_GLASS_CACHE = {}
_GLARE_CACHE = {}
_SCAN_CACHE = {}
_BROWSER_FONTS = {}


def map_title(name):
    """Formatted Acaristan arena title (keeps ui/mp free of missions imports)."""
    return AR.map_title(name)


def play_ui_sfx(name, volume=0.32):
    """Best-effort crisp mechanical UI sound (never raises in headless tests)."""
    try:
        _audio.play(name, volume=volume)
    except Exception:
        pass


def display_font(size):
    """Heavy condensed sans-serif (Oswald) for titles, map names & CTAs."""
    return kit.font(int(size), "display")


def mono_font(size, weight="regular"):
    """IBM Plex Mono strictly for technical telemetry & codes."""
    return kit.font(int(size), weight)


def _glass_surf(size, rgba):
    key = (int(size[0]), int(size[1]), rgba)
    s = _GLASS_CACHE.get(key)
    if s is None:
        if len(_GLASS_CACHE) > 96:
            _GLASS_CACHE.pop(next(iter(_GLASS_CACHE)))
        s = pygame.Surface(size, pygame.SRCALPHA)
        s.fill(rgba)
        _GLASS_CACHE[key] = s
    return s


def glass_panel(surface, rect, alpha=184, rgb=GLASS_RGB, left_bar=None,
                top_bar=None, brackets=False, bracket_col=ACCENT, bracket_sz=9):
    """Dark frosted-glass plate with subtle top specular hairline & optional accents."""
    if rect.w <= 0 or rect.h <= 0:
        return
    surface.blit(_glass_surf(rect.size, (*rgb, int(alpha))), rect.topleft)
    # Soft glass catchlight at top + muted inner shadow at bottom (no boxy grid)
    pygame.draw.line(surface, (255, 255, 255, 28) if surface.get_flags() & pygame.SRCALPHA else (46, 52, 62),
                     (rect.x + 1, rect.y), (rect.right - 2, rect.y))
    pygame.draw.line(surface, (18, 20, 26),
                     (rect.x + 1, rect.bottom - 2), (rect.right - 2, rect.bottom - 2))
    if left_bar is not None:
        pygame.draw.rect(surface, left_bar, (rect.x, rect.y, 3, rect.h))
    if top_bar is not None:
        pygame.draw.rect(surface, top_bar, (rect.x, rect.y, rect.w, 2))
    if brackets:
        kit.ticks(surface, rect, bracket_col, size=bracket_sz, width=1)


def _step_hover_clock(ui):
    now = _now_ms()
    last = getattr(ui, '_ui_last_ms', -1)
    dt = 0.0 if last < 0 else min(0.06, max(0.0, (now - last) / 1000.0))
    ui._ui_last_ms = now
    return dt


def hover_slide(ui, key, hovered, dt, max_px=3.5):
    """Smooth 0..max_px horizontal hover slide + single mechanical hover tick."""
    slides = getattr(ui, '_hover_slide', None)
    if slides is None:
        slides = {}
        ui._hover_slide = slides
    if hovered:
        if getattr(ui, '_last_hover_key', None) != key:
            ui._last_hover_key = key
            play_ui_sfx("menu_hover", 0.2)
    else:
        if getattr(ui, '_last_hover_key', None) == key:
            ui._last_hover_key = None
    if bool(getattr(STATE, 'reduced_motion', False)):
        slides[key] = 1.0 if hovered else 0.0
        return 0
    cur = slides.get(key, 0.0)
    tgt = 1.0 if hovered else 0.0
    k = 1.0 - math.exp(-18.0 * dt) if dt > 0 else 1.0
    cur = cur + (tgt - cur) * k
    slides[key] = cur
    return int(round(cur * max_px))


def _monitor_glare(size):
    s = _GLARE_CACHE.get(size)
    if s is not None:
        return s
    w, h = size
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pts1 = [(0, 0), (int(w * 0.42), 0), (int(w * 0.14), h), (0, h)]
    pygame.draw.polygon(s, (165, 200, 224, 9), pts1)
    pts2 = [(int(w * 0.48), 0), (int(w * 0.54), 0), (int(w * 0.26), h), (int(w * 0.2), h)]
    pygame.draw.polygon(s, (180, 212, 232, 6), pts2)
    for y in range(0, h, 3):
        pygame.draw.line(s, (0, 0, 0, 24), (0, y), (w, y))
    for i, a in enumerate((72, 42, 18)):
        pad = i * 5
        pygame.draw.rect(s, (2, 4, 8, a), (pad, pad, w - 2 * pad, h - 2 * pad), 5)
    _GLARE_CACHE[size] = s
    return s


def monitor_frame(surface, panel, status_col=GREEN, link_label="FREQ STANDBY"):
    """Physical bevelled ZARYA-86 tactical monitor housing floating over menu3d."""
    outer = panel.inflate(28, 42)
    outer.y += 4
    shadow = _glass_surf((outer.w + 14, outer.h + 14), (0, 0, 0, 148))
    surface.blit(shadow, (outer.x + 6, outer.y + 8))
    pygame.draw.rect(surface, (24, 27, 32), outer, border_radius=6)
    pygame.draw.line(surface, (66, 74, 86), (outer.x + 4, outer.y), (outer.right - 5, outer.y), 2)
    pygame.draw.line(surface, (52, 58, 68), (outer.x, outer.y + 4), (outer.x, outer.bottom - 5), 2)
    pygame.draw.line(surface, (10, 12, 16), (outer.x + 4, outer.bottom - 1), (outer.right - 5, outer.bottom - 1), 2)
    pygame.draw.line(surface, (14, 16, 20), (outer.right - 1, outer.y + 4), (outer.right - 1, outer.bottom - 5), 2)
    step = outer.inflate(-10, -10)
    pygame.draw.rect(surface, (17, 20, 24), step, border_radius=4)
    pygame.draw.rect(surface, (38, 44, 52), step, 1, border_radius=4)
    for bx, by in ((outer.x + 10, outer.y + 10), (outer.right - 10, outer.y + 10),
                   (outer.x + 10, outer.bottom - 10), (outer.right - 10, outer.bottom - 10)):
        pygame.draw.circle(surface, (12, 14, 18), (bx, by), 4)
        pygame.draw.circle(surface, (56, 62, 72), (bx, by), 3, 1)
    surface.blit(mono_font(9, 'bold').render('ZARYA-86  //  KRAPNET RELAY MONITOR', True, (96, 104, 114)),
                 (outer.x + 6, outer.y + 5))
    lbl = mono_font(9, 'semibold').render(link_label, True, status_col)
    surface.blit(lbl, (outer.right - 6 - lbl.get_width(), outer.y + 5))
    inner = panel.inflate(6, 6)
    pygame.draw.rect(surface, (6, 8, 10), inner, 3)
    pygame.draw.rect(surface, (46, 52, 62), inner, 1, border_radius=3)
    surface.blit(_glass_surf(inner.size, (9, 12, 16, 206)), inner.topleft)
    pygame.draw.rect(surface, ACCENT, (inner.x, inner.y, 120, 2))
    kit.ticks(surface, inner, ACCENT, size=10, width=1)
    pygame.draw.line(surface, (10, 12, 14), (panel.x + 8, panel.bottom + 8), (panel.x + 140, panel.bottom + 8), 2)
    pygame.draw.rect(surface, (10, 12, 14), (panel.x + 42, panel.bottom + 8, 4, 8))
    pygame.draw.line(surface, (40, 44, 52), (panel.x + 10, panel.bottom + 3), (panel.x + 10, panel.bottom + 16), 2)
    tag = mono_font(9, 'bold').render('ACARISTAN SIGNALS CORPS  ·  MODEL 86-K', True, (76, 82, 92))
    surface.blit(tag, (outer.centerx - tag.get_width() // 2, outer.bottom - 21))
    pulse = 0.5 + 0.5 * math.sin(_now_ms() * 0.005)
    alpha = int(64 + 191 * (0.72 * pulse + 0.28 * (1.0 - pulse)))
    led = _glass_surf((18, 18), (235, 245, 240, alpha))
    surface.blit(led, (outer.right - 27, outer.y + 9))
    pygame.draw.circle(surface, status_col, (outer.right - 18, outer.y + 18), 3)
    pygame.draw.circle(surface, (235, 245, 240), (outer.right - 19, outer.y + 17), 1)
    link = mono_font(9).render('LINK', True, (92, 98, 108))
    surface.blit(link, (outer.right - 10 - link.get_width(), outer.y + 13))


def finish_monitor_glass(surface, panel):
    """Overlay subtle glass reflection & scanlines strictly onto the monitor viewport."""
    surface.blit(_monitor_glare(panel.size), panel.topleft)


def text(ui, surface, x, y, label, size=12, color=DIM, bold=False):
    w = "bold" if bold else "regular"
    s = mono_font(size, w).render(str(label), True, color)
    surface.blit(s, (int(x), int(y)))


def display_text(surface, x, y, label, size=24, color=TEXT, align="left", middle=False):
    s = display_font(size).render(str(label), True, color)
    dx = x - s.get_width() if align == "right" else (x - s.get_width() // 2 if align == "center" else x)
    dy = y - s.get_height() // 2 if middle else y
    surface.blit(s, (int(dx), int(dy)))
    return pygame.Rect(int(dx), int(dy), s.get_width(), s.get_height())


def fitted(ui, surface, rect, label, size=12, color=DIM, bold=False):
    w = "bold" if bold else "regular"
    f = mono_font(size, w)
    shown = kit.fit(str(label), size, max(16, rect.w), w)
    surface.blit(f.render(shown, True, color), (int(rect.x), int(rect.y)))


def background(surface, map_name=None):
    """Live 3D arena flythrough when a map is given, else dark kit backdrop."""
    if map_name is not None and _bg3d.draw_backdrop(surface, map_name):
        return
    kit.backdrop(surface, 220)


def frame(ui, surface, panel, title, subtitle, state, glass_alpha=156):
    """Frosted-glass operations header floating over the live 3D arena."""
    glass_panel(surface, panel, alpha=glass_alpha, rgb=(8, 10, 14),
                brackets=True, bracket_col=ACCENT, bracket_sz=11)
    pygame.draw.rect(surface, ACCENT, (panel.x, panel.y, 4, 76))
    x = panel.x + 24
    text(ui, surface, x, panel.y + 13, 'KRAPNET // ARENA OPERATIONS', 10, ACCENT, True)
    display_text(surface, x + 2, panel.y + 26, title, 34, (0, 0, 0))
    display_text(surface, x, panel.y + 24, title, 34, TEXT)
    text(ui, surface, x, panel.y + 68, subtitle, 11, DIM)
    r = pygame.Rect(panel.right - 190, panel.y + 18, 166, 28)
    glass_panel(surface, r, alpha=200, rgb=GLASS_HI, left_bar=GREEN)
    pygame.draw.circle(surface, GREEN, (r.x + 14, r.centery), 3)
    text(ui, surface, r.x + 25, r.y + 7, state, 10, GREEN, True)
    pygame.draw.line(surface, (44, 50, 58), (x, panel.y + 90), (panel.right - 24, panel.y + 90))


def section(ui, surface, x, y, label, width):
    text(ui, surface, x, y, label, 10, ACCENT, True)
    tw = mono_font(10, "bold").size(label)[0]
    pygame.draw.line(surface, (48, 54, 62), (x + tw + 10, y + 6), (x + width, y + 6))


def card(surface, rect, accent=None):
    glass_panel(surface, rect, alpha=188, rgb=GLASS_RGB, left_bar=accent,
                brackets=(accent is not None), bracket_col=accent or EDGE, bracket_sz=7)


def _glass_cta(ui, surface, rect, label, primary=True, accent=ACCENT, key=None, dt=0.0):
    """Refined smoked-glass noir CTA (no garish flat solid-yellow brick)."""
    hovered = rect.collidepoint(get_scaled_mouse())
    dx = hover_slide(ui, key or ("cta_" + label), hovered, dt, max_px=3.0)
    draw_r = rect.move(dx, 0)
    if primary:
        rgb = (54, 38, 16) if hovered else (34, 24, 12)
        if accent == CYAN:
            rgb = (20, 42, 48) if hovered else (14, 28, 34)
        glass_panel(surface, draw_r, alpha=232 if hovered else 212, rgb=rgb,
                    left_bar=accent, top_bar=accent)
        pygame.draw.rect(surface, accent, draw_r, 2 if hovered else 1)
        fg = (255, 246, 226) if hovered else accent
        display_text(surface, draw_r.centerx, draw_r.centery, label, 19, fg,
                     align="center", middle=True)
    else:
        glass_panel(surface, draw_r, alpha=210 if hovered else 184,
                    rgb=GLASS_HI if hovered else GLASS_RGB,
                    left_bar=accent if hovered else (accent[0] // 2, accent[1] // 2, accent[2] // 2),
                    brackets=hovered, bracket_col=accent, bracket_sz=7)
        pygame.draw.rect(surface, accent if hovered else (52, 58, 68), draw_r, 1)
        display_text(surface, draw_r.centerx, draw_r.centery, label, 16,
                     TEXT if hovered else accent, align="center", middle=True)


def _glass_chip(ui, surface, rect, label, selected, key=None, dt=0.0):
    """Sleek frosted selector chip (capacity / route) with 3px left bar."""
    hovered = rect.collidepoint(get_scaled_mouse())
    dx = hover_slide(ui, key or ("chip_" + label), hovered, dt, max_px=2.0)
    draw_r = rect.move(dx, 0)
    if selected:
        glass_panel(surface, draw_r, alpha=212, rgb=GLASS_SEL, left_bar=ACCENT)
        pygame.draw.rect(surface, ACCENT, draw_r, 1)
        fg, wt = ACCENT, "bold"
    elif hovered:
        glass_panel(surface, draw_r, alpha=198, rgb=GLASS_HI, left_bar=(128, 92, 44))
        pygame.draw.rect(surface, (86, 72, 54), draw_r, 1)
        fg, wt = TEXT, "semibold"
    else:
        glass_panel(surface, draw_r, alpha=168, rgb=GLASS_RGB)
        fg, wt = DIM, "regular"
    f = mono_font(12, wt)
    shown = kit.fit(str(label), 12, max(12, draw_r.w - 10), wt)
    s = f.render(shown, True, fg)
    surface.blit(s, (draw_r.centerx - s.get_width() // 2, draw_r.centery - s.get_height() // 2))


def _theatre_card(ui, surface, rect, map_key, title, subtitle, seats, selected, dt=0.0):
    """Clean, spacious map card with 3D thumbnail and crisp >=11px typography."""
    hovered = rect.collidepoint(get_scaled_mouse())
    dx = hover_slide(ui, "map_" + map_key, hovered, dt, max_px=4.0)
    draw_r = rect.move(dx, 0)
    lit = selected or hovered

    if selected:
        glass_panel(surface, draw_r, alpha=216, rgb=GLASS_SEL, left_bar=ACCENT)
        pygame.draw.rect(surface, ACCENT, draw_r, 1)
    elif hovered:
        glass_panel(surface, draw_r, alpha=198, rgb=GLASS_HI, left_bar=(160, 114, 52))
    else:
        glass_panel(surface, draw_r, alpha=162, rgb=GLASS_RGB)

    th_w = 112
    th_h = max(32, draw_r.h - 8)
    th_rect = pygame.Rect(draw_r.x + 8, draw_r.y + 4, th_w, th_h)
    thumb = _bg3d.map_thumbnail(map_key, th_rect.size, lit=lit)
    if thumb is not None:
        surface.blit(thumb, th_rect.topleft)
    else:
        pygame.draw.rect(surface, (18, 24, 30) if lit else (12, 15, 19), th_rect)
        t_dot = mono_font(11, "bold").render("3D", True, ACCENT if lit else MUTED)
        surface.blit(t_dot, (th_rect.centerx - t_dot.get_width() // 2,
                             th_rect.centery - t_dot.get_height() // 2))
    pygame.draw.rect(surface, ACCENT if selected else ((72, 80, 92) if hovered else (32, 38, 46)),
                     th_rect, 1)

    bs = mono_font(11, "bold" if selected else "regular").render(
        '%dP' % seats, True, ACCENT if selected else DIM)
    surface.blit(bs, (draw_r.right - 12 - bs.get_width(),
                      draw_r.centery - bs.get_height() // 2))

    tx = th_rect.right + 14
    tw = max(40, (draw_r.right - 22 - bs.get_width()) - tx)
    ty = draw_r.centery - 18
    display_text(surface, tx, ty, title, 19,
                 ACCENT if selected else (TEXT if hovered else (214, 212, 204)))
    fitted(ui, surface, pygame.Rect(tx, ty + 22, tw, 16),
           subtitle, 11, TEXT if selected else (DIM if hovered else MUTED))


def _mode_card(ui, surface, rect, title, sub, selected, key=None, dt=0.0):
    """Clean top-of-rail Rules-of-Engagement selector tab."""
    hovered = rect.collidepoint(get_scaled_mouse())
    dx = hover_slide(ui, key or ("mode_" + title), hovered, dt, max_px=3.0)
    draw_r = rect.move(dx, 0)
    if selected:
        glass_panel(surface, draw_r, alpha=216, rgb=GLASS_SEL, top_bar=ACCENT)
        pygame.draw.rect(surface, ACCENT, draw_r, 1)
        fg, sub_c = ACCENT, TEXT
    elif hovered:
        glass_panel(surface, draw_r, alpha=198, rgb=GLASS_HI, top_bar=(148, 108, 48))
        fg, sub_c = TEXT, DIM
    else:
        glass_panel(surface, draw_r, alpha=162, rgb=GLASS_RGB)
        fg, sub_c = (210, 208, 200), MUTED
    display_text(surface, draw_r.x + 12, draw_r.y + 6, title, 16, fg)
    fitted(ui, surface, pygame.Rect(draw_r.x + 12, draw_r.y + 28, draw_r.w - 20, 16),
           sub, 11, sub_c, False)


def mini_schematic(ui, surface, rect, name):
    """Compact semi-transparent 2D tactical blueprint tucked inside Theatre Brief."""
    key = ("mini", name, rect.size)
    cache = getattr(ui, '_mini_survey_cache', None)
    if cache is None or cache[0] != key:
        image = pygame.Surface(rect.size, pygame.SRCALPHA)
        image.fill((8, 18, 22, 152))
        for gx in range(0, rect.w, 16):
            pygame.draw.line(image, (24, 50, 56, 90), (gx, 0), (gx, rect.h))
        for gy in range(0, rect.h, 16):
            pygame.draw.line(image, (24, 50, 56, 90), (0, gy), (rect.w, gy))
        rows = AR.ARENAS.get(name, AR.ARENAS['yard'])
        cols = max(map(len, rows))
        cell = max(1, min((rect.w - 14) // cols, (rect.h - 14) // len(rows)))
        ox = (rect.w - cols * cell) // 2
        oy = (rect.h - len(rows) * cell) // 2
        pygame.draw.rect(image, (52, 92, 98, 180),
                         (ox - 2, oy - 2, cols * cell + 4, len(rows) * cell + 4), 1)
        for row, line in enumerate(rows):
            for col, tile in enumerate(line):
                r = pygame.Rect(ox + col * cell, oy + row * cell, cell, cell)
                if tile == '#':
                    pygame.draw.rect(image, (78, 108, 106, 220), r)
                elif tile == '=':
                    pygame.draw.rect(image, (*CYAN, 220),
                                     (r.x, r.centery - 1, max(1, r.w), 2))
                elif tile == '+':
                    pygame.draw.rect(image, (186, 158, 104, 210), r.inflate(-1, -1))
                else:
                    if tile == '^':
                        pygame.draw.rect(image, (34, 62, 68, 140), r)
                    if tile in '12345678':
                        pygame.draw.circle(image, (*GREEN, 235), r.center, max(1, cell // 3), 1)
                    elif tile in _PICKUP_PIPS:
                        pc = _PICKUP_PIPS[tile]
                        sz = max(2, cell // 2)
                        pygame.draw.rect(image, (*pc, 235),
                                         (r.centerx - sz // 2, r.centery - sz // 2, sz, sz))
        for prect in AR.build_prop_rects(name, rows):
            px = ox + int(round(prect.x / float(TILE_SIZE) * cell))
            py = oy + int(round(prect.y / float(TILE_SIZE) * cell))
            pw = max(3, int(round(prect.w / float(TILE_SIZE) * cell)))
            ph = max(3, int(round(prect.h / float(TILE_SIZE) * cell)))
            pygame.draw.rect(image, (152, 178, 164, 190), (px, py, pw, ph), 1)
        ui._mini_survey_cache = (key, image)
    surface.blit(ui._mini_survey_cache[1], rect.topleft)
    kit.ticks(surface, rect, (74, 128, 134), size=6, width=1)
    # Compact North arrow
    text(ui, surface, rect.right - 13, rect.y + 4, 'N', 9, CYAN, True)


def preview(ui, surface, rect, name):
    """Full Theatre Brief blueprint used in the pre-game lobby."""
    glass_panel(surface, rect, alpha=178, rgb=(8, 14, 18), left_bar=CYAN,
                brackets=True, bracket_col=EDGE, bracket_sz=8)
    side_w = min(186, max(148, rect.w // 3))
    map_w = rect.w - side_w
    mini_schematic(ui, surface, pygame.Rect(rect.x + 6, rect.y + 6, map_w - 12, rect.h - 12), name)
    title_fn = getattr(AR, 'map_title', lambda n: n.upper())
    subs = getattr(AR, 'MAP_SUBTITLES', {})
    title = title_fn(name)
    sub = subs.get(name, 'TACTICAL ARENA')
    rows = AR.ARENAS.get(name, AR.ARENAS['yard'])
    cols_n, rows_n = len(rows[0]), len(rows)
    sx = rect.x + map_w + 10
    sw = side_w - 18
    text(ui, surface, sx, rect.y + 10, 'THEATRE BRIEF', 9, ACCENT, True)
    display_text(surface, sx, rect.y + 24, title, 20, TEXT)
    parts = [p.strip() for p in sub.split('//')]
    fitted(ui, surface, pygame.Rect(sx, rect.y + 52, sw, 14), parts[0], 10, DIM)
    if len(parts) > 1:
        fitted(ui, surface, pygame.Rect(sx, rect.y + 66, sw, 14), parts[1], 10, CYAN)
    pygame.draw.line(surface, (44, 52, 60), (sx, rect.y + 86), (sx + sw, rect.y + 86))
    m_w = int(round(cols_n * TILE_SIZE * AR.K_3D))
    m_h = int(round(rows_n * TILE_SIZE * AR.K_3D))
    text(ui, surface, sx, rect.y + 94, 'AREA', 10, DIM)
    text(ui, surface, sx + 52, rect.y + 94, '%dm x %dm' % (m_w, m_h), 10, TEXT, True)
    text(ui, surface, sx, rect.y + 110, 'SEATS', 10, DIM)
    text(ui, surface, sx + 52, rect.y + 110, 'UP TO %dP' % AR.max_players(name), 10, ACCENT, True)


def _draw_operator_card(ui, surface, card_r):
    """Compact operator identity block inside the unified Deployment Dossier."""
    turn_w = 104
    turn_h = card_r.h - 8
    turn_r = pygame.Rect(card_r.x, card_r.y + 4, turn_w, turn_h)
    glass_panel(surface, turn_r, alpha=140, rgb=(12, 16, 22))
    pygame.draw.ellipse(surface, (42, 54, 68),
                        (turn_r.x + 18, turn_r.bottom - 18, turn_w - 36, 9), 1)
    try:
        look = profile_store.equipped()
    except Exception:
        look = None
    rig = "k9_smg" if ui.map_name == "foundry" else ("shotgun" if ui.map_name == "fallow" else "os12")
    op_surf = _bg3d.operator_turntable(look, rig=rig, size=(turn_w, turn_h))
    if op_surf is not None:
        surface.blit(op_surf, turn_r.topleft)
    else:
        text(ui, surface, turn_r.x + 16, turn_r.centery - 6, "OPERATOR", 11, DIM, True)

    ix = turn_r.right + 14
    iw = card_r.right - ix
    text(ui, surface, ix, card_r.y + 6, 'CALLSIGN', 11, ACCENT, True)
    name_r = pygame.Rect(ix, card_r.y + 24, iw, 34)
    ui._draw_name_box(surface, name_r)

    wallet = profile_store.balance()
    text(ui, surface, ix, card_r.y + 68, 'WALLET', 11, DIM, True)
    text(ui, surface, ix + 68, card_r.y + 68, '%s AB' % '{:,}'.format(wallet), 11, ACCENT, True)
    text(ui, surface, ix, card_r.y + 90, 'OUTFITTER GEAR ACTIVE', 11, CYAN)


def _draw_top_tabs(ui, surface, panel, active_tab, dt):
    """Clean top-level HOST MATCH / JOIN MATCH tab switcher in header."""
    ui._tab_rects = {}
    specs = (
        ("host", "HOST MATCH", ACCENT),
        ("join", "JOIN MATCH", CYAN),
    )
    tab_w = 148
    tab_h = 34
    tx = panel.right - 24 - (tab_w * 2 + 10)
    ty = panel.y + 44
    mouse = get_scaled_mouse()
    for i, (key, label, col) in enumerate(specs):
        r = pygame.Rect(tx + i * (tab_w + 10), ty, tab_w, tab_h)
        ui._tab_rects[key] = r
        sel = (active_tab == key)
        hov = r.collidepoint(mouse)
        dx = hover_slide(ui, "tab_" + key, hov and not sel, dt, max_px=2.5)
        dr = r.move(dx, 0)
        if sel:
            glass_panel(surface, dr, alpha=216, rgb=GLASS_SEL if key == "host" else (14, 24, 30),
                        left_bar=col)
            pygame.draw.rect(surface, col, (dr.x, dr.bottom - 2, dr.w, 2))
            fg = col
        elif hov:
            glass_panel(surface, dr, alpha=194, rgb=GLASS_HI, left_bar=(col[0] // 2, col[1] // 2, col[2] // 2))
            fg = TEXT
        else:
            glass_panel(surface, dr, alpha=154, rgb=GLASS_RGB)
            fg = DIM
        display_text(surface, dr.centerx, dr.centery, label, 17, fg, align="center", middle=True)


def draw_entry(ui, surface, panel):
    dt = _step_hover_clock(ui)
    background(surface, map_name=ui.map_name)

    tab = getattr(ui, 'panel_tab', 'host')
    if tab not in ('host', 'join'):
        tab = 'host'
    # Open-center floating layout: slim header + separated left/right rails
    # so the live 3D arena flythrough breathes cleanly between panels.
    hdr_r = pygame.Rect(panel.x, panel.y, panel.w, 74)
    glass_panel(surface, hdr_r, alpha=168, rgb=(8, 10, 14),
                left_bar=ACCENT if tab == 'host' else CYAN)

    x = panel.x + 24
    text(ui, surface, x, panel.y + 10, 'KRAPNET // ARENA OPERATIONS', 11, ACCENT, True)
    display_text(surface, x + 2, panel.y + 26, 'MULTIPLAYER', 34, (0, 0, 0))
    display_text(surface, x, panel.y + 24, 'MULTIPLAYER', 34, TEXT)
    _draw_top_tabs(ui, surface, panel, tab, dt)

    ui._map_rects, ui._pl_rects, ui._mode_rects, ui._btn_rects = {}, {}, {}, {}
    ui._net_rects, ui._lan_join_rects = {}, {}
    ui._howto_rect = None
    ui._playit_rect = None
    ui._paste_rect = None
    ui._addr_rect = None

    by = panel.y + 90
    fy = panel.bottom - 50
    body_h = fy - by - 12
    left_w = 456
    rw = min(376, max(310, panel.w - left_w - 92))
    rx = panel.right - 24 - rw
    maps = ui.maps()
    title_fn = getattr(AR, 'map_title', lambda n: n.upper())
    subs = getattr(AR, 'MAP_SUBTITLES', {})

    if tab == 'host':
        # ── LEFT RAIL: 01 Mode First -> 02 Spacious Theatres -> 03 Operators ──
        section(ui, surface, x, by, '01 / MODE', left_w)
        tdm_lim = AR.score_limit_for(AR.MODE_TDM) if hasattr(AR, 'score_limit_for') else 25
        ffa_lim = AR.score_limit_for(AR.MODE_FFA) if hasattr(AR, 'score_limit_for') else 15
        df_lim = AR.score_limit_for(AR.MODE_DEFUSAL) if hasattr(AR, 'score_limit_for') else 5
        mw = (left_w - 16) // 3
        mode_specs = (
            (AR.MODE_TDM, 'TEAM DM', 'FIRST TO %d' % tdm_lim),
            (AR.MODE_FFA, 'FREE-FOR-ALL', 'FIRST TO %d' % ffa_lim),
            (AR.MODE_DEFUSAL, 'DEFUSAL', 'FT%d · BUY' % df_lim),
        )
        my = by + 20
        for i, (mode, label, sub) in enumerate(mode_specs):
            r = pygame.Rect(x + i * (mw + 8), my, mw, 48)
            _mode_card(ui, surface, r, label, sub, ui.mode_name == mode,
                       key="mode_%d" % i, dt=dt)
            ui._mode_rects[i] = r

        ty_hdr = my + 62
        section(ui, surface, x, ty_hdr, '02 / THEATRE', left_w)
        n_maps = max(1, len(maps))
        cap_reserve = 64
        card_gap = 7
        avail_mh = max(120, (by + body_h) - (ty_hdr + 22) - cap_reserve)
        card_h = max(44, min(64, (avail_mh - card_gap * (n_maps - 1)) // n_maps))
        cy = ty_hdr + 22
        for i, name in enumerate(maps):
            r = pygame.Rect(x, cy + i * (card_h + card_gap), left_w, card_h)
            _theatre_card(ui, surface, r, name, title_fn(name),
                          subs.get(name, 'TACTICAL ARENA'),
                          AR.max_players(name), name == ui.map_name, dt=dt)
            ui._map_rects[i] = r

        cap_y = (by + body_h) - 52
        section(ui, surface, x, cap_y, '03 / OPERATORS', left_w)
        cap = ui.max_players()
        cw = (left_w - (cap - 2) * 6) // (cap - 1)
        for i in range(2, cap + 1):
            r = pygame.Rect(x + (i - 2) * (cw + 6), cap_y + 20, cw, 30)
            _glass_chip(ui, surface, r, str(i), i == ui.players, key="cap_%d" % i, dt=dt)
            ui._pl_rects[i] = r

        # ── RIGHT RAIL: ONE Unified Smoked-Glass Deployment Dossier ──
        dossier = pygame.Rect(rx, by, rw, body_h)
        glass_panel(surface, dossier, alpha=188, rgb=(8, 10, 14),
                    top_bar=ACCENT, brackets=True, bracket_col=(88, 72, 46),
                    bracket_sz=8)
        pad = 16
        ix = dossier.x + pad
        iw = dossier.w - pad * 2

        op_r = pygame.Rect(ix, dossier.y + 12, iw, 114)
        _draw_operator_card(ui, surface, op_r)
        div1_y = op_r.bottom + 12
        pygame.draw.line(surface, (42, 48, 56), (ix, div1_y), (ix + iw, div1_y), 1)

        sch_y = div1_y + 12
        sch_h = 112
        sch_w = 154
        sch_r = pygame.Rect(ix, sch_y, sch_w, sch_h)
        mini_schematic(ui, surface, sch_r, ui.map_name)
        bx = sch_r.right + 14
        bw = (ix + iw) - bx
        rows = AR.ARENAS.get(ui.map_name, AR.ARENAS['yard'])
        m_w = int(round(len(rows[0]) * TILE_SIZE * AR.K_3D))
        m_h = int(round(len(rows) * TILE_SIZE * AR.K_3D))
        text(ui, surface, bx, sch_y + 4, 'THEATRE SPECS', 11, CYAN, True)
        text(ui, surface, bx, sch_y + 28, 'AREA', 11, DIM)
        text(ui, surface, bx + 54, sch_y + 28, '%dx%dm' % (m_w, m_h), 11, TEXT, True)
        text(ui, surface, bx, sch_y + 52, 'SEATS', 11, DIM)
        text(ui, surface, bx + 54, sch_y + 52, '%d / %dP' % (ui.players, ui.max_players()),
             11, ACCENT, True)
        text(ui, surface, bx, sch_y + 76, 'ROUTE', 11, DIM)
        net_modes = ui.host_net_modes() if hasattr(ui, 'host_net_modes') else ui.NET_MODES
        net_lbl = dict(net_modes).get(ui.net_mode, 'UDP')
        fitted(ui, surface, pygame.Rect(bx + 54, sch_y + 76, bw - 54, 16),
               net_lbl, 11, GREEN, True)

        div2_y = sch_r.bottom + 14
        pygame.draw.line(surface, (42, 48, 56), (ix, div2_y), (ix + iw, div2_y), 1)

        playit = (ui.net_mode == ui.NET_PLAYIT)
        ny = div2_y + 12
        text(ui, surface, ix, ny + 2, 'NETWORK ROUTING', 11, ACCENT, True)
        ui._howto_rect = pygame.Rect(ix + iw - 74, ny - 2, 74, 22)
        h_hov = ui._howto_rect.collidepoint(get_scaled_mouse())
        glass_panel(surface, ui._howto_rect, alpha=210, rgb=GLASS_HI if h_hov else GLASS_RGB,
                    left_bar=ACCENT if h_hov else None)
        text(ui, surface, ui._howto_rect.x + 8, ui._howto_rect.y + 4, '? GUIDE', 11,
             ACCENT if h_hov else DIM, True)

        count = len(net_modes)
        nw = (iw - 6 * (count - 1)) // count
        for i, (net, label) in enumerate(net_modes):
            r = pygame.Rect(ix + i * (nw + 6), ny + 28, nw, 30)
            _glass_chip(ui, surface, r, label, ui.net_mode == net, key="net_" + net, dt=dt)
            ui._net_rects[net] = r

        note, good = (ui.host_net_note(ui.net_mode)
                      if hasattr(ui, 'host_net_note') else ui.NET_NOTES[ui.net_mode])
        fitted(ui, surface, pygame.Rect(ix, ny + 66, iw, 16),
               note, 11, GREEN if good else ACCENT, False)

        if playit:
            ui._draw_playit_box(surface, pygame.Rect(ix, ny + 88, iw, 28))
            hr = pygame.Rect(ix, dossier.bottom - 52, iw, 38)
        else:
            hr = pygame.Rect(ix, dossier.bottom - 58, iw, 44)
        _glass_cta(ui, surface, hr, 'LAUNCH OPERATION', primary=True, accent=ACCENT,
                   key="cta_host", dt=dt)
        ui._btn_rects[1] = hr
    else:
        # ── JOIN MATCH TAB: Direct Code + One-Click PASTE + Live LAN Rooms ──
        join_card = pygame.Rect(x, by, left_w, 198)
        glass_panel(surface, join_card, alpha=196, rgb=GLASS_RGB, left_bar=CYAN,
                    brackets=True, bracket_col=CYAN, bracket_sz=9)
        text(ui, surface, x + 16, by + 12, '01 / DIRECT DEPLOYMENT CODE', 10, CYAN, True)
        display_text(surface, x + 16, by + 26, 'JOIN BY ROOM CODE', 24, TEXT)
        text(ui, surface, x + 16, by + 62,
             'Paste the full invite code (ROOMCODE@TOKEN) or direct host:port.', 11, DIM)

        # Address input box with integrated one-click PASTE button on right edge
        addr_row = pygame.Rect(x + 16, by + 86, left_w - 32, 40)
        paste_w = 78
        addr_box = pygame.Rect(addr_row.x, addr_row.y, addr_row.w - paste_w - 6, addr_row.h)
        paste_r = pygame.Rect(addr_box.right + 6, addr_row.y, paste_w, addr_row.h)
        ui._draw_addr_box(surface, addr_box)
        ui._paste_rect = paste_r
        p_hov = paste_r.collidepoint(get_scaled_mouse())
        pdx = hover_slide(ui, "btn_paste", p_hov, dt, max_px=2.0)
        pdr = paste_r.move(pdx, 0)
        p_flash = (_now_ms() < getattr(ui, '_paste_flash_until', 0))
        p_col = GREEN if p_flash else (CYAN if p_hov else ACCENT)
        glass_panel(surface, pdr, alpha=214, rgb=GLASS_HI if p_hov else (16, 22, 26),
                    left_bar=p_col)
        plbl = 'PASTED' if p_flash else 'PASTE'
        ps = mono_font(11, "bold").render(plbl, True, p_col)
        surface.blit(ps, (pdr.centerx - ps.get_width() // 2, pdr.centery - ps.get_height() // 2))

        jr = pygame.Rect(x + 16, by + 140, left_w - 32, 44)
        _glass_cta(ui, surface, jr, 'JOIN OPERATION', primary=True, accent=CYAN,
                   key="cta_join", dt=dt)
        ui._btn_rects[2] = jr

        # Real Local Network Rooms (UDP 27018 scanner)
        lan_y = join_card.bottom + 14
        lan_h = max(140, fy - lan_y - 8)
        lan_card = pygame.Rect(x, lan_y, left_w, lan_h)
        glass_panel(surface, lan_card, alpha=184, rgb=GLASS_RGB, left_bar=GREEN,
                    brackets=True, bracket_col=(66, 98, 72), bracket_sz=8)
        text(ui, surface, x + 16, lan_y + 12, '02 / LOCAL NETWORK OPERATIONS (LAN)', 10, GREEN, True)
        rooms = ui.lan_rooms() if hasattr(ui, 'lan_rooms') else []
        if rooms:
            ry = lan_y + 34
            row_h = 44
            mouse = get_scaled_mouse()
            for idx, rm in enumerate(rooms):
                if ry + row_h > lan_card.bottom - 10:
                    break
                rr = pygame.Rect(x + 14, ry, left_w - 28, row_h - 4)
                ui._lan_join_rects[idx] = (rr, rm["join_addr"])
                hov = rr.collidepoint(mouse)
                rdx = hover_slide(ui, "lan_%d" % idx, hov, dt, max_px=3.0)
                drr = rr.move(rdx, 0)
                glass_panel(surface, drr, alpha=210 if hov else 174,
                            rgb=GLASS_HI if hov else GLASS_RGB,
                            left_bar=ACCENT if hov else GREEN)
                display_text(surface, drr.x + 12, drr.y + 3, rm["name"], 16,
                             ACCENT if hov else TEXT)
                meta = "%s  ·  %s  ·  %d/%dP  ·  %dms" % (
                    title_fn(rm["map"]), rm["mode"], rm["cur"], rm["max"], rm["ping"])
                text(ui, surface, drr.x + 12, drr.y + 23, meta, 10, DIM)
                jtag = mono_font(10, "bold").render("JOIN >", True, ACCENT if hov else GREEN)
                surface.blit(jtag, (drr.right - jtag.get_width() - 12,
                                    drr.centery - jtag.get_height() // 2))
                ry += row_h
        else:
            dots = "." * (((_now_ms() // 450) % 3) + 1)
            display_text(surface, lan_card.centerx, lan_card.centery - 14,
                         'LISTENING ON LOCAL FREQUENCY', 18, DIM, align="center")
            text(ui, surface, lan_card.x + 28, lan_card.centery + 12,
                 'UDP 27018 SCAN ACTIVE%s  No local matches broadcasting yet.' % dots,
                 11, MUTED)

        # Right rail: Unified Operator & Connection Dossier
        dossier = pygame.Rect(rx, by, rw, body_h)
        glass_panel(surface, dossier, alpha=188, rgb=(8, 10, 14),
                    top_bar=CYAN, brackets=True, bracket_col=(56, 86, 94),
                    bracket_sz=8)
        pad = 16
        ix = dossier.x + pad
        iw = dossier.w - pad * 2
        op_r = pygame.Rect(ix, dossier.y + 12, iw, 114)
        _draw_operator_card(ui, surface, op_r)
        div_y = op_r.bottom + 14
        pygame.draw.line(surface, (42, 48, 56), (ix, div_y), (ix + iw, div_y), 1)
        text(ui, surface, ix, div_y + 12, 'CONNECTION PROTOCOL', 11, CYAN, True)
        lines = (
            ('P2P UDP PUNCH', 'Automatic NAT hole-punching upgrades to direct UDP when possible.'),
            ('AUTO-RELAY', 'Falls back seamlessly to TCP relay if a firewall blocks UDP.'),
            ('ZERO SETUP', 'Joining requires no port forwarding or external tools.'),
        )
        py = div_y + 38
        for head, body in lines:
            text(ui, surface, ix, py, head, 11, ACCENT, True)
            words, cur, wrapped = body.split(), '', []
            f = mono_font(11)
            for wd in words:
                cand = (cur + ' ' + wd).strip()
                if f.size(cand)[0] <= iw:
                    cur = cand
                else:
                    if cur:
                        wrapped.append(cur)
                    cur = wd
            if cur:
                wrapped.append(cur)
            for wi, ln in enumerate(wrapped[:2]):
                text(ui, surface, ix, py + 17 + wi * 15, ln, 11, DIM)
            py += 20 + len(wrapped[:2]) * 15 + 12

    # ── Footer bar ──
    foot_r = pygame.Rect(panel.x, fy, panel.w, panel.bottom - fy)
    glass_panel(surface, foot_r, alpha=158, rgb=(8, 10, 14))
    br = pygame.Rect(x, fy + 8, 138, 32)
    _glass_cta(ui, surface, br, 'BACK', primary=False, accent=ACCENT, key="cta_back", dt=dt)
    ui._btn_rects[3] = br
    if ui.status:
        label, color = ui.status, ACCENT
        if any(word in label.lower() for word in ('could not', 'closed', 'invalid', 'failed')):
            color = BAD
    else:
        label = ('TAB / SWITCH FIELD   ·   ENTER / LAUNCH   ·   ESC / BACK'
                 if tab == 'host' else
                 'CTRL+V OR PASTE   ·   ENTER / JOIN   ·   ESC / BACK')
        color = DIM
    fitted(ui, surface, pygame.Rect(br.right + 20, fy + 17, panel.right - br.right - 44, 18),
           label, 11, color)
    if getattr(ui, '_howto', False):
        draw_howto(ui, surface, panel)


def draw_howto(ui, surface, panel):
    """Frosted-glass modal guide for the selected host choice, plus joining."""
    shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    shade.fill((2, 5, 8, 210))
    surface.blit(shade, (0, 0))
    title, steps = (ui.host_net_guide(ui.net_mode)
                    if hasattr(ui, 'host_net_guide') else ui.NET_GUIDES[ui.net_mode])
    note, good = (ui.host_net_note(ui.net_mode)
                  if hasattr(ui, 'host_net_note') else ui.NET_NOTES[ui.net_mode])
    rows = sum(step.count('\n') + 1 for step in steps) + len(ui.JOIN_GUIDE)
    box = pygame.Rect(0, 0, 660, 166 + 20 * rows + 6 * len(steps))
    box.center = panel.center
    glass_panel(surface, box, alpha=236, rgb=(10, 12, 16), left_bar=ACCENT,
                top_bar=ACCENT, brackets=True, bracket_col=ACCENT, bracket_sz=10)
    x, y = box.x + 24, box.y + 18
    display_text(surface, x, y, 'DEPLOYMENT GUIDE // ' + title, 22, TEXT)
    text(ui, surface, x, y + 32, note, 11, GREEN if good else ACCENT, True)
    y += 60
    for i, step in enumerate(steps):
        text(ui, surface, x, y, str(i + 1), 12, ACCENT, True)
        for line in step.split('\n'):
            text(ui, surface, x + 24, y, line, 11, TEXT)
            y += 15
        y += 8
    text(ui, surface, x, y + 6, 'JOINING', 12, CYAN, True)
    for i, step in enumerate(ui.JOIN_GUIDE):
        text(ui, surface, x + 24, y + 24 + i * 15, step, 11, DIM)


def draw_lobby(ui, surface, panel):
    dt = _step_hover_clock(ui)
    background(surface, map_name=ui.map_name)
    host = ui.mode == 'hosting'
    roster = ui._lobby_roster() if host else (ui._match_state or {}).get('roster', [])
    roster = list(roster or [])[:8]
    cap = ui.players if host else (ui._match_state or {}).get('room_capacity', 8)
    cap = max(2, min(8, int(cap or 8)))
    count = len(roster)
    map_lbl = AR.map_title(ui.map_name)
    limit = AR.score_limit_for(ui.mode_name) if hasattr(AR, 'score_limit_for') else 15
    mode_lbl = ('BOMB DEFUSAL' if ui.mode_name == AR.MODE_DEFUSAL else
                'TEAM DEATHMATCH' if ui._team_play() else 'FREE-FOR-ALL')
    frame(ui, surface, panel, 'MATCH LOBBY',
          '%s  /  %s  /  FIRST TO %d' % (
              map_lbl, mode_lbl, int(limit)),
          'HOST CONTROL' if host else 'WAITING FOR HOST',
          glass_alpha=146)
    # These are presentation-only click targets; event dispatch stays in the owner.
    ui._wait_rects, ui._lobby_rects = {}, {}
    x, y, lw = panel.x + 24, panel.y + 122, 540
    rx, rw = x + lw + 24, 328
    section(ui, surface, x, y, 'THEATRE / ' + ui.map_name.upper(), lw)
    if host:
        # Host-only mode + map-cycle chips on the section header row, placed
        # after the measured section label so they can never collide with
        # it. Event dispatch stays in MatchScreen (it owns reconfiguration);
        # these are presentation rects only, like every other lobby target.
        _lbl = 'THEATRE / ' + ui.map_name.upper()
        _cx = x + mono_font(11, "bold").size(_lbl)[0] + 18
        for _m in (AR.MODE_FFA, AR.MODE_TDM, AR.MODE_DEFUSAL):
            _r = pygame.Rect(_cx, y - 4, 78, 20)
            _glass_chip(ui, surface, _r, _m, ui.mode_name == _m,
                        key="mode_" + _m, dt=dt)
            ui._lobby_rects["mode_" + _m] = _r
            _cx += 84
        _r = pygame.Rect(_cx, y - 4, 96, 20)
        _glass_chip(ui, surface, _r, 'MAP >', False, key="map_cycle", dt=dt)
        ui._lobby_rects["map_cycle"] = _r
    preview(ui, surface, pygame.Rect(x, y + 24, lw, 194), ui.map_name)
    box = pygame.Rect(x, y + 236, lw, 104)
    card(surface, box)
    text(ui, surface, x + 16, box.y + 14, 'INVITE / ROOM CODE' if host else 'ROOM / CONNECTION STATUS', 10, ACCENT, True)
    if host:
        ready = ui.room_code_ready()
        label = ui.share_code() if ready else 'ESTABLISHING CONNECTION...'
        if not ready:
            code_sz = 15
        elif len(label) <= 28:
            code_sz = 21
        elif len(label) <= 46:
            code_sz = 14
        else:
            code_sz = 11
        fitted(ui, surface, pygame.Rect(x + 16, box.y + 37, lw - 32, 26), label, code_sz, TEXT if ready else DIM, True)
        text(ui, surface, x + 16, box.y + 78, 'Share the full code. Friends paste it into JOIN MATCH.', 12)
    else:
        text(ui, surface, x + 16, box.y + 38, 'CONNECTED / AWAITING HOST', 21, GREEN, True)
        text(ui, surface, x + 16, box.y + 78, 'Choose a side. The host controls match deployment.', 12)
    if host:
        ready = ui.room_code_ready()
        copy = pygame.Rect(x, y + 358, 190, 44)
        _glass_cta(ui, surface, copy, 'COPY CODE' if ready else 'CHECKING...',
                   primary=ready, accent=ACCENT, key="lob_copy", dt=dt)
        if ready:
            ui._wait_rects['copy'] = copy
        reason = ui._unstartable_reason()
        can_start = count >= 2 and reason is None
        start = pygame.Rect(x + 206, y + 358, 334, 44)
        label = 'NEED 2+ PLAYERS' if count < 2 else (reason or 'START MATCH')
        _glass_cta(ui, surface, start, label, primary=can_start, accent=ACCENT,
                   key="lob_start", dt=dt)
        if can_start:
            ui._lobby_rects['start'] = start
        # Host Bot Fill & Opt-in Warmup Skirmish toolbar (below the code box)
        tb_y = y + 412
        bot_n = int(getattr(ui, '_bot_count', 0))
        wu_on = (ui.session_phase() == 'warmup')
        mp = get_scaled_mouse()
        r_brem = pygame.Rect(x, tb_y, 76, 26)
        r_badd = pygame.Rect(x + 82, tb_y, 134, 26)
        r_warm = pygame.Rect(x + 224, tb_y, 188, 26)
        for rk, rr, rlbl, rcol, en in (
            ('bot_rem', r_brem, '- BOT', BAD, bot_n > 0),
            ('bot_add', r_badd, '+ BOT (%d)' % bot_n, CYAN, count < cap),
            ('warmup', r_warm, 'WARMUP: LIVE' if wu_on else 'WARMUP: OFF',
             GREEN if wu_on else ACCENT, True),
        ):
            hov = en and rr.collidepoint(mp)
            glass_panel(surface, rr, alpha=216 if hov else 184,
                        rgb=GLASS_SEL if (wu_on and rk == 'warmup') else (GLASS_HI if hov else GLASS_RGB),
                        left_bar=rcol if en else MUTED)
            pygame.draw.rect(surface, rcol if hov else EDGE, rr, 1)
            ts = mono_font(11, 'bold').render(rlbl, True, rcol if en else MUTED)
            surface.blit(ts, (rr.centerx - ts.get_width() // 2, rr.y + 6))
            if en:
                ui._lobby_rects[rk] = rr
        note, color = ui._forward_status()
        # Two measured lines, not an unbounded status string.
        font = mono_font(12)
        words, line, lines = note.split(), '', []
        for word in words:
            candidate = (line + ' ' + word).strip()
            if font.size(candidate)[0] > lw and line:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        for i, line in enumerate(lines[:1]):
            fitted(ui, surface, pygame.Rect(x, y + 444 + i * 18, lw, 18), line, 11, color)
    else:
        card(surface, pygame.Rect(x, y + 358, lw, 44))
        text(ui, surface, x + 16, y + 374, 'STANDBY / THE HOST WILL START WHEN EVERYONE IS IN', 12, DIM, True)
    section(ui, surface, rx, y, 'OPERATORS / %02d OF %02d' % (count, cap), rw)
    board = pygame.Rect(rx, y + 24, rw, 392)
    if ui._team_play():
        ui._draw_team_board(surface, board, roster, ui._teams_table(), ui._local_slot(), host)
    else:
        card(surface, board)
        text(ui, surface, board.x + 12, board.y + 14, 'FREE-FOR-ALL / NO ALLIANCES', 11, ACCENT, True)
        for slot in range(cap):
            r = pygame.Rect(board.x + 12, board.y + 46 + slot * 40, board.w - 24, 34)
            card(surface, r)
            if slot < count:
                try:
                    pid, name = int(roster[slot][0]), str(roster[slot][1])
                except (ValueError, TypeError, IndexError):
                    pid, name = slot, 'OPERATOR'
                mine = pid == ui._local_slot()
                label = ('YOU / ' if mine else '') + name
                color = TEXT if mine else GREEN
            else:
                label, color = 'OPEN SLOT / AWAITING OPERATOR', DIM
            fitted(ui, surface, pygame.Rect(r.x + 10, r.y + 10, r.w - 20, 18), label, 12, color)
    text(ui, surface, rx, y + 440, 'SIMULATION HELD UNTIL HOST STARTS', 11)
    fy = panel.bottom - 52
    pygame.draw.line(surface, (46, 52, 62), (x, fy), (panel.right - 24, fy))
    text(ui, surface, x, fy + 21, 'ESC / MATCH OPTIONS', 12, TEXT, True)
    fitted(ui, surface, pygame.Rect(x + 230, fy + 21, panel.w - 278, 18), ui.status or ('HOST / INVITE YOUR SQUAD' if host else 'CONNECTED / WAITING FOR DEPLOYMENT'), 12)


def draw_teams(ui, surface, board, roster, teams, my_slot, host):
    # Balance chip across the top (host only); teams are two columns below.
    names = {}
    for row in roster or ():
        try:
            names[int(row[0])] = str(row[1])
        except (TypeError, ValueError, IndexError):
            continue
    if host:
        bal = pygame.Rect(board.x, board.y, board.w, 32)
        _glass_chip(ui, surface, bal, 'AUTO-BALANCE TEAMS', False, key="balance", dt=0.0)
        ui._lobby_rects['balance'] = bal
    top = board.y + (42 if host else 8)
    col_w = (board.w - 8) // 2
    team_cols = {AR.TEAM_IPA: (232, 166, 82), AR.TEAM_KRAP: (131, 191, 200)}
    for idx, team in enumerate((AR.TEAM_IPA, AR.TEAM_KRAP)):
        cx = board.x + idx * (col_w + 8)
        col = team_cols[team]
        members = [pid for pid in names if int(teams.get(pid, teams.get(str(pid), -1))) == team]
        pygame.draw.rect(surface, col, (cx, top, col_w, 2))
        pygame.draw.rect(surface, (18, 22, 26), (cx, top + 2, col_w, board.bottom - top - 2))
        text(ui, surface, cx + 10, top + 10, '%s / %02d' % (
            AR.TEAM_NAMES.get(team, 'TEAM'), len(members)), 13, col, True)
        # Clickable column header target (join this side).
        ui._lobby_rects['team_%d' % team] = pygame.Rect(cx, top, col_w, 32)
        cap = max(2, min(8, int((ui._match_state or {}).get('room_capacity', 8) or 8)))
        rows_h = board.bottom - (top + 40)
        row_h = max(30, min(44, rows_h // max(1, cap) if cap else 44))
        ry = top + 44
        for slot in range(cap):
            r = pygame.Rect(cx + 8, ry, col_w - 16, row_h - 6)
            pid = members[slot] if slot < len(members) else None
            if pid is not None:
                mine = pid == my_slot
                label = ('> ' if mine else '') + names.get(pid, 'OPERATOR')
                card(surface, r, accent=col if mine else None)
                fitted(ui, surface, pygame.Rect(r.x + 10, r.y + 4, r.w - 20, 18),
                       label, 12, TEXT if mine else (230, 228, 218))
                if host and not mine:
                    mv = pygame.Rect(r.right - 48, r.y + 4, 40, 24)
                    pygame.draw.rect(surface, (27, 40, 43), mv)
                    pygame.draw.rect(surface, col, mv, 1)
                    text(ui, surface, mv.x + 5, mv.y + 7, 'MOVE', 10, col, True)
                    ui._lobby_rects['swap_%d' % pid] = mv
            else:
                card(surface, r)
                fitted(ui, surface, pygame.Rect(r.x + 10, r.y + 4, r.w - 20, 18),
                       '-- OPEN --', 11, MUTED)
            pygame.draw.line(surface, (25, 39, 41), (r.x, r.bottom - 8), (r.right, r.bottom - 8))
            ry += row_h
        hint = 'YOUR SIDE' if my_slot in members else 'CLICK TO JOIN'
        text(ui, surface, cx + 10, board.bottom - 23, hint, 11, col, True)


def browser_font(size, bold):
    key = (size, bold)
    if key not in _BROWSER_FONTS:
        _BROWSER_FONTS[key] = mono_font(size, 'bold' if bold else 'regular')
    return _BROWSER_FONTS[key]


def browser_shell(surface, panel, status_col=GREEN, link_label="FREQ STANDBY"):
    """Physical 3D-lit ZARYA-86 monitor chrome over the live menu3d backdrop."""
    monitor_frame(surface, panel, status_col=status_col, link_label=link_label)
    surface.blit(mono_font(10, 'bold').render(_T('multiplayer_style.krapnet_operations_terminal'), True, ACCENT),
                 (panel.x + 26, panel.y + 14))
    title = kit.font(32, 'display')
    label = _T('multiplayer_style.multiplayer')
    surface.blit(title.render(label, True, (0, 0, 0)), (panel.x + 28, panel.y + 30))
    surface.blit(title.render(label, True, TEXT), (panel.x + 26, panel.y + 28))
