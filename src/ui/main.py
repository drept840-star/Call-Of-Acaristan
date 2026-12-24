"""Main menu rendering, hover-reactive 3D safehouse host, and menu cursor."""
import math
import os
import time
import pygame
from core.config import (C_BLACK, C_ORANGE, C_WHITE, HEIGHT, WIDTH, audio, bg_image, font_title, get_scaled_mouse, screen)
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream

from core.state import STATE

from core import save_system

from ui.widgets import ModernButton, buttons, consume_hover, note_hover, _menu_overlay, _btn_hover_bg, _subtitle_font, _tagline_font, _classification_font, _micro_font, _glyph_font, _lerp_dt
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
from engine.text import T as _T  # RPE6 Phase 4 text table
from pathlib import Path as _Path
from ui import kit
from ui import menu3d as _menu3d
from ui import menu_egg as _egg


_FAST_2D = os.environ.get("ACA_FAST_2D", "").strip() == "1"
_ROW_TEXT_CACHE = {}
_PILL_CACHE = {}
_SLOT_PLATE_CACHE = {}
_FOOTER_CACHE = {"key": None, "surf": None, "ver_rect": None}
_SLOT_CONTENT_CACHE = {"key": None, "surf": None}


def _cached_row_text(kind, text_str, col):
    key = (kind, text_str, col)
    s = _ROW_TEXT_CACHE.get(key)
    if s is None:
        if len(_ROW_TEXT_CACHE) >= 128:
            _ROW_TEXT_CACHE.clear()
        if kind == "num":
            s = kit.font(11, "bold").render(text_str, True, col)
        elif kind == "eyebrow":
            s = kit.font(10, "bold").render(text_str, True, col)
        else:
            s = _row_font.render(text_str, True, col)
        _ROW_TEXT_CACHE[key] = s
    return s


def _cached_pill(size, alpha):
    a_q = max(0, min(255, int(alpha) // 6 * 6))
    key = (tuple(size), a_q)
    s = _PILL_CACHE.get(key)
    if s is None:
        if len(_PILL_CACHE) >= 64:
            _PILL_CACHE.clear()
        s = pygame.Surface(size, pygame.SRCALPHA)
        s.fill((18, 14, 11, a_q))
        try:
            s = s.convert_alpha()
        except Exception:
            pass
        _PILL_CACHE[key] = s
    return s


def _resolve_menu_version_override() -> str:
    try:
        from launcher import load_local_version
        lv = load_local_version(_Path(__file__).resolve().parents[2])
        if (lv.version, lv.build) != ("0.1.0", "4471"):
            return f"v{lv.version}  \u00b7  BUILD {lv.build}"
    except Exception:
        pass
    return ""


_menu_version_override = _resolve_menu_version_override()

# Maps main-menu button indices (contract with app.py) to 3D safehouse stations.
_BTN_STATIONS = {
    0: "continue",
    1: "new",
    2: "multiplayer",
    3: "settings",
    4: "exit",
}

_MISSION_INDEX = {
    "MISSION_1": 1, "MISSION_2": 2, "MISSION_3": 3, "MISSION_4": 4,
    "MISSION_5": 5, "MISSION_6": 6, "MISSION_7": 7, "MISSION_8": 8,
}
_PROGRESS_CHAPTER = {
    "walk": (0, "PROLOGUE", "Mission 1 - Arrival"),
    "m1":   (0, "CHAPTER 01", "Mission 1 - Black Notebook"),
    "m2":   (1, "CHAPTER 02", "Mission 2 - Quiet on Route 12"),
    "m3":   (2, "CHAPTER 03", "Mission 3 - The Vostral"),
    "m4":   (3, "CHAPTER 04", "Mission 4 - The Aftermath"),
    "m5":   (4, "CHAPTER 05", "Mission 5 - Martial Law"),
    "m6":   (5, "CHAPTER 06", "Mission 6 - Whiteout"),
    "m7":   (6, "CHAPTER 07", "Mission 7 - Fallow Ground"),
    "m8":   (7, "CHAPTER 08", "Mission 8 - The Call"),
}


def slot_progress_info(slot):
    """Return ``(done_count, eyebrow, headline, route_tag)`` for a save slot."""
    if not isinstance(slot, dict) or not slot.get("occupied"):
        return 0, "EMPTY DOSSIER", "No operation record", ""
    last = str(slot.get("last_completed_mission") or "")
    prog = str(slot.get("progress") or "")
    flags = slot.get("flags") or {}
    route = str(flags.get("m8_route") or "").upper()
    route_tag = f"ROUTE: {route}" if route in ("DUTY", "REVENGE") else ""

    done = _MISSION_INDEX.get(last, 0)
    m3_cp = save_system.m3_checkpoint_label(slot)
    if m3_cp:
        return max(done, 2), "IN PROGRESS", m3_cp, route_tag

    if last == "MISSION_8":
        return 8, "CAMPAIGN COMPLETE", "Mission 8 - The Call", route_tag

    # Prefer active mid-mission progress when ahead of last_completed_mission.
    if prog in _PROGRESS_CHAPTER:
        p_done, p_eye, p_title = _PROGRESS_CHAPTER[prog]
        if p_done >= done:
            cp = str(slot.get("checkpoint") or "").replace("_", " ").strip()
            headline = f"{p_title} ({cp.title()})" if cp else p_title
            return max(done, p_done), p_eye, headline, route_tag

    if last:
        label = slot.get("last_completed_label") or last.replace("_", " ").title()
        return done, f"COMPLETED {done:02d}/08", label, route_tag

    return done, "IN PROGRESS", slot.get("last_completed_label") or "Campaign started", route_tag


def _mouse_norm():
    try:
        mx, my = get_scaled_mouse()
    except Exception:
        return 0.0, 0.0
    nx = max(-1.0, min(1.0, (mx - WIDTH * 0.5) / (WIDTH * 0.5)))
    ny = max(-1.0, min(1.0, (my - HEIGHT * 0.5) / (HEIGHT * 0.5)))
    return nx, ny


def draw_menu_background(station=None, slot_focus=None, dim=168):
    """Sub-screen backdrop: live 3D KRAPNET safehouse under a dark ink veil.

    Falls back cleanly to ``kit.backdrop(screen)`` when 3D is disabled or
    unavailable.
    """
    cur_idx = save_system.current_slot_index()
    slot = save_system.get_slot(cur_idx)
    active_folder = cur_idx if slot_focus is None else max(0, min(2, int(slot_focus)))
    st = station or "subscreen"
    if _menu3d.render_into(
        screen,
        station=st,
        slot_focus=slot_focus,
        active_slot_idx=active_folder,
        slot_data=slot,
        mouse_norm=_mouse_norm(),
        dim_alpha=dim,
    ):
        return
    kit.backdrop(screen, dim=max(160, dim))


def draw_menu():
    """Main Menu: full-bleed diegetic 3D safehouse + Cinematic Noir tactical chrome."""
    now_ms = _now_ms()
    if not _anim.initialized:
        _init_menu_anim()
        _anim.last_ms = now_ms
    dt = (now_ms - _anim.last_ms) / 1000.0
    _anim.last_ms = now_ms
    dt = min(dt, 1.0 / 15.0)
    _update_menu_anim(dt)
    if _menu3d.enabled():
        _egg.update(dt)
    else:
        _egg.reset_session()

    mx, my = pygame.mouse.get_rel()
    if mx != 0 or my != 0:
        reset_keyboard_selection()

    # ── Layout buttons first so hover determines the live 3D camera station ──
    # Index order is a contract with app.py's routing; CONTINUE only shows
    # once a save slot exists.
    names = ["CONTINUE", "NEW CAMPAIGN", "MULTIPLAYER", "SETTINGS", "EXIT"]
    has_save = save_system.has_any_save()
    shown = range(5) if has_save else range(1, 5)
    layout = [(idx, _ROW_TOP + n * _ROW_STEP, names[idx]) for n, idx in enumerate(shown)]

    for btn in buttons:
        btn.y = -999
        btn.rect.y = -999

    for idx, y, text in layout:
        buttons[idx].text = text
        buttons[idx].y = y
        buttons[idx].rect.update(_ROW_X, y, _ROW_W, _ROW_STEP)

    mouse_pos = get_scaled_mouse()
    focused = None
    focused_idx = -1
    for idx, _y, _text in layout:
        btn = buttons[idx]
        btn.check_hover(mouse_pos)
        btn.is_selected = (_anim.keyboard_idx == idx) and not btn.is_hovered
        btn.update(dt)
        if btn.is_hovered or btn.is_selected:
            focused = btn
            focused_idx = idx
    for btn in buttons:
        if btn.y < 0:
            btn.is_hovered = False
            btn.is_selected = False
            btn.update(dt)

    slot_hot = SLOT_PANEL_RECT.collidepoint(mouse_pos)
    if slot_hot:
        note_hover()
        if not _anim.slot_hot:
            audio.play("menu_hover", volume=0.3)
    _anim.slot_hot = slot_hot

    if _menu3d.enabled():
        _egg.update_hover(mouse_pos, blocked=(focused is not None or slot_hot))
        egg_station = _egg.station_override()
    else:
        egg_station = None
    if egg_station is not None:
        station = egg_station
    elif focused_idx in _BTN_STATIONS:
        station = _BTN_STATIONS[focused_idx]
    elif slot_hot:
        station = "continue"
    else:
        station = "idle"

    cur_idx = save_system.current_slot_index()
    active_slot = save_system.get_slot(cur_idx)

    # ── Live 3D KRAPNET safehouse backdrop (2D fallback when ACA_MENU_2D=1) ──
    drew_3d = _menu3d.render_into(
        screen,
        station=station,
        active_slot_idx=cur_idx,
        slot_data=active_slot,
        mouse_norm=_mouse_norm(),
        dim_alpha=0,
    )
    _skip_veils = False
    if not drew_3d:
        if _FAST_2D and _anim.baked_2d_bg is not None:
            screen.blit(_anim.baked_2d_bg, (0, 0))
            _draw_rain(screen, (0, 0))
            _draw_embers(screen, (0, 0))
            _skip_veils = True
        else:
            bg_off, fg_off = _parallax_offsets(dt)
            if _anim.parallax_bg is not None:
                screen.blit(_anim.parallax_bg,
                            (bg_off[0] - _PARALLAX_PAD_X, bg_off[1] - _PARALLAX_PAD_Y))
            else:
                kit.backdrop(screen)
            _draw_rain(screen, fg_off)
            _draw_embers(screen, fg_off)

    # Subtle feathered left/bottom noir shadow veils (full-bleed scene stays visible)
    if not _skip_veils:
        screen.blit(_anim.shade_left, (0, 0))
        screen.blit(_anim.shade_bottom, (0, HEIGHT - _anim.shade_bottom.get_height()))

    # ── Sculpted Title Block & Minimal Eyebrow ──
    _draw_title(screen)

    # ── Minimal Tactical Navigation Stack ──
    for n, (idx, _y, _text) in enumerate(layout):
        _draw_row(screen, buttons[idx], n, _reveal(0.12 + n * 0.055), active_slot if idx == 0 else None)

    _draw_brief(screen, focused, _ROW_TOP + len(layout) * _ROW_STEP + 14, dt)

    # ── Smoked-Glass Operation File Card (bottom-right) ──
    _draw_slot_card(screen, active_slot, cur_idx, slot_hot)

    # ── Minimal Floating Cinematic Footer ──
    _draw_footer(screen)

    # ── Interactive safehouse prop brackets & KRAPNET phone wire overlay ──
    if drew_3d:
        _egg.draw_overlay(screen)

    # Subtle radial cinema vignette
    if not _skip_veils:
        _draw_vignette(screen)


def _reveal(delay, dur=0.42):
    """0..1 ease-out for the intro stagger, *delay* seconds after first show.

    Frame count backs the clock up, so a pinned timebase (headless tools)
    still ends with the menu fully drawn.
    """
    t = max(0.0, min(1.0, (max(_anim.t, _anim.frames / 60.0) - delay) / dur))
    return 1.0 - (1.0 - t) ** 3


def _draw_top_bar(surface):
    """Legacy top status bar helper (kept for compatibility; unused in new noir layout)."""
    pygame.draw.rect(surface, kit.INK, (0, 0, WIDTH, 26))
    pygame.draw.line(surface, kit.EDGE, (0, 26), (WIDTH, 26))
    pygame.draw.rect(surface, kit.ORANGE, (0, 0, 4, 26))
    if not _draw_boot_banner(surface):
        kit.text(surface, _T("menu.krapnet_terminal_clearance_opera"), 20, 6, 11, kit.AMBER, "bold")
    live = (_now_ms() // 600) % 2 == 0
    r = kit.text(surface, time.strftime("%H:%M:%S"), WIDTH - 20, 6, 11, kit.DIM, "bold", "right")
    r = kit.text(surface, _T("menu.connected_krapnet_relay_7"), r.x - 22, 6, 11, kit.MUTED,
                 align="right")
    pygame.draw.circle(surface, kit.GOOD if live else (40, 120, 70), (r.x - 10, 13), 3)


def _draw_title(surface):
    """Sculpted two-line wordmark + understated KRAPNET eyebrow."""
    a = _reveal(0.0, 0.55)
    # Subtle live eyebrow tag above wordmark (no heavy bar)
    live = (_now_ms() // 700) % 2 == 0
    ey = _TITLE_Y - 24
    dot_col = kit.GOOD if live else (46, 118, 72)
    pygame.draw.circle(surface, dot_col, (_TITLE_X + 4, ey + 7), 3)
    eb_txt = _egg.eyebrow_label()
    if a >= 0.999:
        eyebrow = _cached_row_text("eyebrow", eb_txt, (162, 141, 110))
    else:
        eyebrow = kit.font(10, "bold").render(eb_txt, True, (186, 162, 126))
        eyebrow.set_alpha(int(210 * a))
    er = surface.blit(eyebrow, (_TITLE_X + 15, ey))
    _egg.register_hud_rects(eyebrow_rect=pygame.Rect(_TITLE_X, ey - 2, er.right - _TITLE_X + 4, er.h + 4))

    if _anim.title_surf is None:
        top_f = kit.font(30, "display")
        top_sh = top_f.render("CALL OF", True, (0, 0, 0))
        top = top_f.render("CALL OF", True, kit.AMBER)
        big_f = kit.font(90, "display")
        big_sh = big_f.render("ACARISTAN", True, (0, 0, 0))
        big = big_f.render("ACARISTAN", True, (240, 236, 224))
        w = max(top.get_width(), big.get_width()) + 10
        big_y = max(4, top.get_height() - 10)
        s = pygame.Surface((w, big_y + big.get_height() + 10), pygame.SRCALPHA)
        s.blit(top_sh, (4, 2))
        s.blit(top, (2, 0))
        s.blit(big_sh, (4, big_y + 4))
        s.blit(big_sh, (2, big_y + 2))
        s.blit(big, (0, big_y))
        ts = s.subsurface(s.get_bounding_rect()).copy()
        try:
            ts = ts.convert_alpha()
        except Exception:
            pass
        _anim.title_surf = ts

    s = _anim.title_surf
    if a >= 0.999:
        if not _anim.title_full:
            s.set_alpha(255)   # None would also switch off per-pixel alpha
            _anim.title_full = True
    else:
        _anim.title_full = False
        s.set_alpha(int(255 * a))
    y = _TITLE_Y + int(10 * (1 - a))
    surface.blit(s, (_TITLE_X, y))

    # Crisp hairline divider + warm amber accent bar
    rule_y = _TITLE_Y + s.get_height() + 18
    rule_w = int(312 * a)
    if rule_w > 0:
        pygame.draw.line(surface, (82, 68, 52), (_TITLE_X, rule_y), (_TITLE_X + rule_w, rule_y), 1)
    bar_w = int(78 * a)
    if bar_w > 0:
        pygame.draw.rect(surface, kit.ORANGE, (_TITLE_X, rule_y - 1, bar_w, 3))


def _draw_row(surface, btn, n, reveal, continue_slot=None):
    """Floating cinematic nav row with translucent smoked-amber glass focus plate."""
    hot = btn.is_hovered or btn.is_selected
    g = max(0.0, min(1.0, btn.glow_alpha / 220.0))
    r = btn.rect
    box = pygame.Rect(r.x, r.y + 4, r.w, r.h - 8)
    dip = int(btn.press_dip)
    fade = int(255 * reveal)

    if g > 0.02:
        # Smoked-glass translucent highlight pill (no heavy opaque box)
        pill = _cached_pill(box.size, int(156 * g))
        surface.blit(pill, box.topleft)
        # Subtle warm hairline top & bottom edge growing from left
        line_w = int(box.w * g)
        if line_w > 2:
            pygame.draw.line(surface, (150, 96, 40), (box.x, box.y), (box.x + line_w, box.y), 1)
            pygame.draw.line(surface, (110, 72, 34), (box.x, box.bottom - 1),
                             (box.x + line_w, box.bottom - 1), 1)
        # Crisp illuminated amber left spine
        spine_h = max(6, int(box.h * g))
        sy = box.centery - spine_h // 2
        pygame.draw.rect(surface, kit.ORANGE, (box.x, sy, 3, spine_h))

    # Row index ("01".."05")
    idx_col = kit.AMBER if hot else (112, 108, 100)
    num_s = "%02d" % (n + 1)
    label_col = (255, 224, 152) if hot else (220, 216, 206)
    if fade >= 255:
        num = _cached_row_text("num", num_s, idx_col)
        sh = _cached_row_text("row", btn.text, (8, 8, 10))
        label = _cached_row_text("row", btn.text, label_col)
    else:
        num = kit.font(11, "bold").render(num_s, True, idx_col)
        num.set_alpha(fade)
        sh = _row_font.render(btn.text, True, (0, 0, 0))
        sh.set_alpha(int(fade * 0.78))
        label = _row_font.render(btn.text, True, label_col)
        label.set_alpha(fade)
    surface.blit(num, (box.x + 14, box.centery - num.get_height() // 2 + dip))

    # Sculpted Oswald label with soft drop shadow for legibility over 3D scene
    x = box.x + 44 + int(btn.anim_offset * 0.48) - int(22 * (1 - reveal))
    ty = box.centery - label.get_height() // 2 - 2 + dip
    surface.blit(sh, (x + 2, ty + 2))
    surface.blit(label, (x, ty))

    # Inline active-file badge when CONTINUE is focused
    if hot and continue_slot and continue_slot.get("occupied"):
        done, _eye, _head, _rt = slot_progress_info(continue_slot)
        badge_txt = f"FILE {save_system.current_slot_index() + 1:02d} \u00b7 {done}/8"
        bf = kit.font(10, "bold")
        bw = bf.size(badge_txt)[0] + 14
        bx = x + label.get_width() + 14
        if bx + bw < box.right - 26:
            badge = pygame.Rect(bx, box.centery - 9 + dip, bw, 18)
            bs = pygame.Surface(badge.size, pygame.SRCALPHA)
            bs.fill((36, 24, 12, int(200 * g)))
            surface.blit(bs, badge.topleft)
            pygame.draw.rect(surface, kit.EDGE_HI, badge, 1)
            kit.text(surface, badge_txt, badge.centerx, badge.y + 3, 10, kit.AMBER, "bold", "center")

    if hot:
        chev = kit.font(14, "bold").render(">", True, kit.ORANGE)
        chev.set_alpha(int(255 * g))
        surface.blit(chev, (box.right - 20, box.centery - chev.get_height() // 2 + dip))

    if btn.flash_timer > 0.0:
        flash = pygame.Surface(box.size, pygame.SRCALPHA)
        flash.fill((255, 236, 200, int(115 * btn.flash_timer / 0.18)))
        surface.blit(flash, box.topleft)


def _draw_brief(surface, focused, y, dt):
    """Quiet one-line operational readout beneath the navigation stack."""
    egg_line = _egg.brief_override()
    if focused and not _egg._egg.phone_open:
        line = _BRIEFS.get(focused.text, "")
    elif egg_line:
        line = egg_line
    else:
        line = ""
    if line != _anim.brief_line:
        _anim.brief_line = line
        _anim.brief_t = 0.0
    _anim.brief_t += dt
    x = _ROW_X + 14
    if not line:
        kit.text(surface, "//  " + _BRIEF_IDLE, x, y, 11, (118, 114, 106))
        return
    shown = line[:int(_anim.brief_t * 95)]
    if int(_anim.t * 3) % 2 == 0:
        shown += "_"
    kit.text(surface, "//  " + shown, x, y, 11, (194, 186, 168))


def _slot_status(slot):
    _done, _eye, headline, _rt = slot_progress_info(slot)
    if not slot.get("occupied"):
        return "EMPTY FILE - START A NEW CAMPAIGN"
    return headline.upper()


def _draw_slot_card(surface, slot, cur, hot):
    """Compact smoked-glass Operation File dossier strip (bottom-right)."""
    data = save_system.load_data()
    slots = data.get("slots", [])
    if not any(s.get("occupied") for s in slots):
        return
    rect = SLOT_PANEL_RECT
    a = _reveal(0.36)
    if a < 0.85:
        return

    # Subtle drop shadow + smoked translucent glass plate
    skey = (rect.size, bool(hot), int(round(a * 10)))
    pair = _SLOT_PLATE_CACHE.get(skey)
    if pair is None:
        if len(_SLOT_PLATE_CACHE) >= 32:
            _SLOT_PLATE_CACHE.clear()
        sh = pygame.Surface(rect.size, pygame.SRCALPHA)
        sh.fill((0, 0, 0, int(110 * a)))
        plate = pygame.Surface(rect.size, pygame.SRCALPHA)
        plate.fill((11, 13, 17, int((204 if hot else 172) * a)))
        try:
            sh = sh.convert_alpha()
            plate = plate.convert_alpha()
        except Exception:
            pass
        pair = _SLOT_PLATE_CACHE[skey] = (sh, plate)
    sh, plate = pair
    surface.blit(sh, (rect.x + 4, rect.y + 4))
    surface.blit(plate, rect.topleft)

    done, eyebrow, headline, route_tag = slot_progress_info(slot)
    occupied = bool(slot.get("occupied"))
    if occupied:
        meta = f"{slot.get('total_time', '00:00')}"
        if route_tag:
            meta += f"  \u00b7  {route_tag}"
    else:
        meta = "NO RECORD IN THIS FILE"
    _mob_ui = False
    try:
        from mobile import is_mobile as _is_mob_slot
        _mob_ui = _is_mob_slot()
    except Exception:
        pass
    occ_mask = tuple(bool(slots[i].get("occupied")) for i in range(min(save_system.SLOT_COUNT, len(slots))))
    ckey = (rect.size, cur, bool(hot), done, eyebrow, headline, meta, occupied, occ_mask, _mob_ui)
    if _SLOT_CONTENT_CACHE["key"] != ckey or _SLOT_CONTENT_CACHE["surf"] is None:
        cs = pygame.Surface(rect.size, pygame.SRCALPHA)
        lrect = pygame.Rect(0, 0, rect.w, rect.h)
        edge_col = kit.ORANGE if hot else (76, 62, 46)
        pygame.draw.rect(cs, edge_col, lrect, 1)
        pygame.draw.rect(cs, kit.ORANGE if hot else kit.AMBER_DIM, (0, 0, 3, rect.h))
        kit.ticks(cs, lrect, color=kit.AMBER if hot else (112, 86, 54), size=7, width=1)
        lx = 15
        hdr = f"FILE {cur + 1:02d}  \u00b7  {eyebrow}"
        kit.text(cs, kit.fit(hdr, 10, rect.w - 78, "bold"), lx, 10, 10,
                 kit.AMBER if hot else kit.STEEL, "bold")
        for i in range(save_system.SLOT_COUNT):
            pip = pygame.Rect(rect.w - 14 - (save_system.SLOT_COUNT - i) * 14, 11, 9, 9)
            if i < len(occ_mask) and occ_mask[i]:
                pygame.draw.rect(cs, kit.AMBER if i == cur else kit.STEEL, pip)
            pygame.draw.rect(cs, kit.AMBER if i == cur else (92, 84, 72), pip, 1)
        kit.text(cs, kit.fit(headline, 13, rect.w - 30, "semibold"), lx, 27, 13,
                 kit.TEXT if occupied else kit.DIM, "semibold")
        bar_y = 51
        seg_w, seg_gap = 20, 4
        for m_i in range(8):
            sr = pygame.Rect(lx + m_i * (seg_w + seg_gap), bar_y, seg_w, 4)
            if m_i < done:
                pygame.draw.rect(cs, kit.AMBER, sr)
            elif occupied and m_i == done:
                pygame.draw.rect(cs, kit.STEEL, sr)
            else:
                pygame.draw.rect(cs, (42, 40, 38), sr)
        kit.text(cs, kit.fit(meta, 10, rect.w - 118), lx, 62, 10, kit.MUTED)
        kit.text(cs, "TAP TO SWITCH" if _mob_ui else "[TAB] SWITCH", rect.w - 13, 62, 10,
                 kit.AMBER if hot else kit.AMBER_DIM, "bold", "right")
        try:
            cs = cs.convert_alpha()
        except Exception:
            pass
        _SLOT_CONTENT_CACHE["key"] = ckey
        _SLOT_CONTENT_CACHE["surf"] = cs
    surface.blit(_SLOT_CONTENT_CACHE["surf"], rect.topleft)


def _draw_footer(surface):
    """Airy floating bottom metadata and key hints (no opaque footer bar)."""
    a = _reveal(0.45)
    if a <= 0.05:
        return
    fy = HEIGHT - 28
    footer_ver_str = _T("menu.v0_1_0_build_4471")
    if _menu_version_override:
        footer_ver_str = _menu_version_override
    studio_str = _T("menu.retardovici_inc")
    _mob_ft = False
    try:
        from mobile import is_mobile as _is_mob_ft
        _mob_ft = _is_mob_ft()
    except Exception:
        pass
    fkey = (footer_ver_str, studio_str, WIDTH, _mob_ft)
    if _FOOTER_CACHE["key"] != fkey or _FOOTER_CACHE["surf"] is None:
        fs = pygame.Surface((WIDTH, 32), pygame.SRCALPHA)
        vr = kit.text(fs, footer_ver_str, 56, 4, 10, (118, 114, 106))
        if not _mob_ft:
            kit.key_hints(fs, [("W/S", "NAVIGATE"), ("ENTER", "SELECT"), ("TAB", "FILE")],
                          WIDTH - 196, 1, color=(126, 122, 114))
        kit.text(fs, studio_str, WIDTH - 32, 4, 10, (112, 108, 100), align="right")
        try:
            fs = fs.convert_alpha()
        except Exception:
            pass
        _FOOTER_CACHE["key"] = fkey
        _FOOTER_CACHE["surf"] = fs
        _FOOTER_CACHE["ver_rect"] = pygame.Rect(vr.x, fy - 4 + vr.y, vr.w, vr.h).inflate(8, 6)
    surface.blit(_FOOTER_CACHE["surf"], (0, fy - 4))
    _egg.register_hud_rects(build_rect=_FOOTER_CACHE["ver_rect"])


# States that get the custom arrow instead of the OS pointer. Deliberately
# excludes:
#   GAME / WALK          - aiming states; they use the combat reticle instead
#   CUTSCENE / ESCAPE_CUTSCENE / BOOT_INTRO / ENGINE_INTRO - cinematics
#                          and the studio + engine bumpers, where a
#                          pointer of any kind is out of place
# app.py hides the OS cursor on exactly these states (plus GAME/WALK), so the
# two lists must stay in step or you get either a double cursor or none.
CURSOR_ARROW_STATES = frozenset({
    "MENU", "SLOT_SELECT", "MULTIPLAYER", "SETTINGS", "SHOP", "BRIEFING",
    "PAUSED", "DEATH", "MISSION_COMPLETE", "NOTEBOOK_INSPECT",
})


def draw_menu_cursor(surface=None, state_name=None, suppressed=False):
    """Custom arrow cursor, replacing the OS pointer on every menu screen.

    Tactical pointer arrow (KRAP amber, bright pale-amber on hover). Tip is
    the hotspot.
    """
    if surface is None:
        surface = screen

    if suppressed:
        consume_hover()
        return

    try:
        from mobile import is_android as _is_android_cur
        if _is_android_cur():
            consume_hover()
            return
    except Exception:
        pass

    if state_name is None:
        import app as _app
        state_name = getattr(getattr(_app, "gsm", None), "current_name", "")
    if state_name not in CURSOR_ARROW_STATES:
        consume_hover()
        return

    try:
        mx, my = get_scaled_mouse()
    except Exception:
        consume_hover()
        return

    hovered = consume_hover() or any(
        getattr(b, "is_hovered", False)
        for b in buttons
        if getattr(b, "y", -999) > 0
    )
    fill = (255, 214, 130) if hovered else _CURSOR_AMBER
    pts = [
        (mx, my), (mx, my + 22), (mx + 5.5, my + 16.8),
        (mx + 8.8, my + 24), (mx + 11.4, my + 22.6),
        (mx + 8.2, my + 15.2), (mx + 13.6, my + 15.2),
    ]
    int_pts = [(int(x), int(y)) for x, y in pts]
    if hovered:
        glow = pygame.Surface((44, 44))
        pygame.draw.circle(glow, (60, 28, 0), (22, 22), 16)
        surface.blit(glow, (mx - 22, my - 22),
                     special_flags=pygame.BLEND_RGB_ADD)
    shadow = [(x + 1, y + 2) for x, y in int_pts]
    pygame.draw.polygon(surface, (0, 0, 0), shadow)
    pygame.draw.polygon(surface, fill, int_pts)
    pygame.draw.polygon(surface, (0, 0, 0), int_pts, 2)
    pygame.draw.line(surface, C_ORANGE,
                     (mx + 1, my + 3), (mx + 1, my + 19), 1)
    bx, by = mx - 4, my - 4
    for col, o in (((0, 0, 0), 1), (fill, 0)):
        pygame.draw.rect(surface, col, (bx + o, by + o, 5, 2))
        pygame.draw.rect(surface, col, (bx + o, by + o, 2, 5))


_CURSOR_AMBER = (255, 170, 40)

# Main-menu layout. Row hitboxes are _ROW_STEP tall so gaps close seamlessly.
# Lowest row bottom with 5 buttons: 286 + 4*54 + 40 = 542 <= HEIGHT - 60 (640).
_TITLE_X, _TITLE_Y = 56, 76
_ROW_X, _ROW_W = 46, 336
_ROW_TOP, _ROW_STEP = 286, 54
SLOT_PANEL_RECT = pygame.Rect(WIDTH - 344, HEIGHT - 134, 312, 84)
_row_font = kit.font(30, "display")

# One quiet line per row, shown beneath the menu while that row has focus.
_BRIEFS = {
    "CONTINUE": "RESUME THE ACTIVE OPERATION DOSSIER",
    "NEW CAMPAIGN": "DEPLOY FRESH FROM ROUTE 12 ARRIVAL",
    "MULTIPLAYER": "KRAPNET LOBBIES, ARENA MATCHES & OUTFITTER",
    "SETTINGS": "DISPLAY, AUDIO, CONTROLS & ACCESSIBILITY",
    "EXIT": "DISCONNECT FROM RELAY 07",
}
_BRIEF_IDLE = "AWAITING OPERATOR INPUT"

# Parallax travel for 2D fallback mode (ACA_MENU_2D=1).
_PARALLAX_BG = (7, 5)
_PARALLAX_FG = (12, 7)
_PARALLAX_PAD_X, _PARALLAX_PAD_Y = 8, 6
_PARALLAX_SPEED = 6.0


def _parallax_offsets(dt):
    """Smoothed (bg, fg) pixel offsets from the pointer's place on screen."""
    mx, my = get_scaled_mouse()
    nx = max(-1.0, min(1.0, (mx - WIDTH / 2) / (WIDTH / 2)))
    ny = max(-1.0, min(1.0, (my - HEIGHT / 2) / (HEIGHT / 2)))
    _anim.parallax_x = _lerp_dt(_anim.parallax_x, nx, _PARALLAX_SPEED, dt)
    _anim.parallax_y = _lerp_dt(_anim.parallax_y, ny, _PARALLAX_SPEED, dt)
    px, py = _anim.parallax_x, _anim.parallax_y
    bg = (int(round(-px * _PARALLAX_BG[0])), int(round(-py * _PARALLAX_BG[1])))
    fg = (int(round(px * _PARALLAX_FG[0])), int(round(py * _PARALLAX_FG[1])))
    return bg, fg


def slot_panel_clicked(event, mp):
    """Left click on the save slot panel: cycle to the next slot."""
    if not (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            and SLOT_PANEL_RECT.collidepoint(mp)):
        return False
    audio.play("menu_click", volume=0.5)
    save_system.select_slot((save_system.current_slot_index() + 1) % save_system.SLOT_COUNT)
    return True


# ═══════════════════════════════════════════════════════════════════════════
# MENU ANIMATION STATE & FALLBACK / LEGACY HELPERS
# ═══════════════════════════════════════════════════════════════════════════


class _MenuAnimState:
    """Holds per-frame animation state for the main menu."""

    def __init__(self):
        self.initialized = False
        self.last_ms = 0
        self.t = 0.0
        self.rain_drops = []
        self.splashes = []
        self.embers = []
        self.vignette = None
        self.title_glow_pulse = 0.0
        self.boot_done = False
        self.boot_t = 0.0
        self.boot_chars_typed = 0
        self.ticker_offset = 0.0
        # Keyboard nav
        self.keyboard_idx = -1
        self.pending_trigger = -1
        self.slot_hot = False
        # Mouse parallax (2D fallback)
        self.parallax_x = 0.0
        self.parallax_y = 0.0
        self.parallax_bg = None
        self.baked_2d_bg = None
        # Cached shades, wordmark, typed brief line
        self.shade_left = None
        self.shade_bottom = None
        self.title_surf = None
        self.title_full = False
        self.brief_line = ""
        self.brief_t = 0.0
        self.ticker_surf = None
        self.frames = 0


_anim = _MenuAnimState()

_BOOT_LINES = [
    "> KRAPNET TERMINAL v7.2.1",
    "> ESTABLISHING UPLINK ........ OK",
    "> AUTHENTICATING OPERATOR .... OK",
    "> CLEARANCE: OPERATOR",
    "> READY.",
]
_BOOT_LINE_DELAY = 0.18
_BOOT_CHAR_RATE = 70.0

_TICKER_ITEMS = [
    "ROUTE 12 CHECKPOINT REMAINS UNDER KRAP CONTROL",
    "MAG SPOKESMAN DENIES INVOLVEMENT IN HIGHWAY BOMBING",
    "KRAP PATROL SCHEDULE EXTENDED - ROUTE 12",
    "IPA REINFORCEMENTS ARRIVING FROM THE NORTH - EXPECT DELAYS",
    "BIRIBEL TASKING ORDERS UPDATED - RELAY 7",
    "FUEGOTECH K1 LAUNCH PARTY INVITES LEAKED ONLINE",
    "WEATHER: HEAVY RAIN, VISIBILITY LOW - ALL ROUTES",
    "KRAP PUBLIC AFFAIRS: 'WE HAVE THE SITUATION IN HAND'",
]
_TICKER_SPEED = 60.0


def _init_menu_anim():
    """Populate fallback particles and pre-rendered noir gradient veils."""
    if _anim.initialized:
        return
    _anim.initialized = True
    _anim.last_ms = _now_ms()

    layer_specs = (
        [
            (9,  (8, 14),  (220, 320), (45, 75),  1),
            (6,  (14, 20), (380, 500), (75, 115), 1),
        ]
        if _FAST_2D
        else [
            (18, (6, 10),  (160, 240), (35, 60),  1),
            (15, (10, 16), (280, 380), (60, 90),  1),
            (7,  (16, 22), (440, 560), (90, 130), 1),
        ]
    )
    for count, lr, sr, ar, thick in layer_specs:
        for _ in range(count):
            _anim.rain_drops.append({
                "x": _rng_legacy.uniform(0, WIDTH + 80),
                "y": _rng_legacy.uniform(0, HEIGHT),
                "length": _rng_legacy.uniform(*lr),
                "speed": _rng_legacy.uniform(*sr),
                "alpha": _rng_legacy.randint(*ar),
                "thickness": thick,
                "wind": -0.18,
            })

    # Subtle radial cinema vignette (lighter than old menu so 3D scene breathes)
    vig = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    cx, cy = WIDTH // 2, HEIGHT // 2
    max_r = math.hypot(cx, cy)
    for r in range(int(max_r), 0, -3):
        t = r / max_r
        alpha = int(115 * (t ** 2.6))
        if alpha < 2:
            continue
        pygame.draw.circle(vig, (0, 0, 0, alpha), (cx, cy), r)
    try:
        vig = vig.convert_alpha()
    except Exception:
        pass
    _anim.vignette = vig

    # Soft feathered left noir shadow (cropped to active fade width; keeps 3D visible)
    fade_w = 490
    shade = pygame.Surface((fade_w, HEIGHT), pygame.SRCALPHA)
    for x in range(fade_w):
        u = 1.0 - x / float(fade_w)
        a = int(198 * (u ** 1.55))
        if a > 0:
            pygame.draw.line(shade, (6, 8, 12, a), (x, 0), (x, HEIGHT))
    try:
        shade = shade.convert_alpha()
    except Exception:
        pass
    _anim.shade_left = shade

    # Gentle bottom cinema edge shadow for footer readability
    band_h = 118
    band = pygame.Surface((WIDTH, band_h), pygame.SRCALPHA)
    for y in range(band_h):
        a = int(165 * ((y / float(band_h - 1)) ** 1.8))
        pygame.draw.line(band, (5, 7, 10, a), (0, y), (WIDTH, y))
    try:
        band = band.convert_alpha()
    except Exception:
        pass
    _anim.shade_bottom = band

    if bg_image:
        _anim.parallax_bg = pygame.transform.scale(
            bg_image, (WIDTH + 2 * _PARALLAX_PAD_X, HEIGHT + 2 * _PARALLAX_PAD_Y))
        baked = bg_image.copy()
        baked.blit(_anim.shade_left, (0, 0))
        baked.blit(_anim.shade_bottom, (0, HEIGHT - _anim.shade_bottom.get_height()))
        if _anim.vignette is not None:
            baked.blit(_anim.vignette, (0, 0))
        try:
            baked = baked.convert()
        except Exception:
            pass
        _anim.baked_2d_bg = baked


def _update_menu_anim(dt):
    """Advance menu animation timers and fallback particles by dt seconds."""
    if not _anim.initialized:
        _init_menu_anim()

    _anim.t += dt
    _anim.frames += 1
    _anim.title_glow_pulse = 0.5 + 0.5 * math.sin(_anim.t * 1.8)

    # Only step 2D fallback rain/embers when 3D safehouse is off
    if not _menu3d.enabled():
        ground_y = int(HEIGHT * 0.88)
        for d in _anim.rain_drops:
            vx = math.sin(d["wind"]) * d["speed"]
            vy = math.cos(d["wind"]) * d["speed"]
            d["x"] += vx * dt
            d["y"] += vy * dt
            if d["y"] > ground_y:
                if d["thickness"] >= 1 and _rng_legacy.random() < 0.12:
                    _anim.splashes.append({
                        "x": d["x"],
                        "y": ground_y + _rng_legacy.uniform(0, 6),
                        "age": 0.0,
                        "max_age": _rng_legacy.uniform(0.35, 0.55),
                        "radius": _rng_legacy.uniform(3, 6),
                    })
                d["y"] = _rng_legacy.uniform(-40, 0)
                d["x"] = _rng_legacy.uniform(-40, WIDTH + 80)
            elif d["x"] < -50:
                d["x"] = WIDTH + 40

        i = 0
        while i < len(_anim.splashes):
            s = _anim.splashes[i]
            s["age"] += dt
            if s["age"] >= s["max_age"]:
                _anim.splashes[i] = _anim.splashes[-1]
                _anim.splashes.pop()
            else:
                i += 1

        spawn_chance = 60.0 * dt
        while spawn_chance > 0:
            if _rng_legacy.random() < min(1.0, spawn_chance):
                _anim.embers.append({
                    "x": _rng_legacy.uniform(WIDTH - 80, WIDTH + 10),
                    "y": _rng_legacy.uniform(HEIGHT * 0.45, HEIGHT * 0.85),
                    "vx": _rng_legacy.uniform(-1.5, -0.4),
                    "vy": _rng_legacy.uniform(-1.2, -0.2),
                    "age": 0.0,
                    "max_age": _rng_legacy.uniform(2.0, 4.0),
                    "brightness": _rng_legacy.uniform(0.6, 1.0),
                    "size": _rng_legacy.randint(1, 2),
                })
            spawn_chance -= 1.0

        i = 0
        while i < len(_anim.embers):
            e = _anim.embers[i]
            e["age"] += dt
            e["x"] += e["vx"]
            e["y"] += e["vy"]
            e["vy"] -= 0.02 * dt * 60
            if e["age"] >= e["max_age"] or e["x"] < -10 or e["y"] < -10:
                _anim.embers[i] = _anim.embers[-1]
                _anim.embers.pop()
            else:
                i += 1

    if not _anim.boot_done:
        _anim.boot_t += dt
        total_chars = sum(len(line) for line in _BOOT_LINES)
        total_delays = _BOOT_LINE_DELAY * len(_BOOT_LINES)
        total_duration = total_chars / _BOOT_CHAR_RATE + total_delays
        _anim.boot_chars_typed = int(max(0.0, _anim.boot_t) * _BOOT_CHAR_RATE)
        if _anim.boot_t >= total_duration + 0.4:
            _anim.boot_done = True

    _anim.ticker_offset += _TICKER_SPEED * dt
    if _anim.ticker_offset > 10_000:
        _anim.ticker_offset -= 10_000


_MENU_RAIN_CACHE: dict = {}
_MENU_EMBER_CACHE: dict = {}


def _menu_rain_sprite(length: int, alpha: int, thickness: int) -> pygame.Surface:
    key = (length, alpha // 12, thickness)
    spr = _MENU_RAIN_CACHE.get(key)
    if spr is None:
        dx = max(1, int(round(abs(math.sin(-0.18)) * length)))
        dy = max(2, int(round(math.cos(-0.18) * length)))
        s = pygame.Surface((dx + 3, dy + 2), pygame.SRCALPHA)
        col = (180, 200, 220, alpha)
        pygame.draw.line(s, col, (dx + 1, 0), (1, dy), 1 if thickness == 1 else 2)
        try:
            s = s.convert_alpha()
        except Exception:
            pass
        _MENU_RAIN_CACHE[key] = spr = s
    return spr


def _menu_ember_sprite(size: int, bucket: int, alpha_bucket: int, halo: bool) -> pygame.Surface:
    key = (size, bucket, alpha_bucket, halo)
    spr = _MENU_EMBER_CACHE.get(key)
    if spr is None:
        rad = size * 2 + 2 if halo else size + 1
        side = rad * 2 + 1
        s = pygame.Surface((side, side), pygame.SRCALPHA)
        alpha = min(255, alpha_bucket * 24)
        if bucket == 0:
            col = (255, 210, 80, alpha)
        elif bucket == 1:
            col = (255, 130, 40, alpha)
        else:
            col = (220, 80, 30, int(alpha * 0.82))
        pygame.draw.circle(s, col, (rad, rad), size)
        if halo:
            pygame.draw.circle(s, (255, 140, 60, max(12, alpha // 4)), (rad, rad), size * 2, 1)
        try:
            s = s.convert_alpha()
        except Exception:
            pass
        _MENU_EMBER_CACHE[key] = spr = s
    return spr


def _draw_rain(surface, offset=(0, 0)):
    """2D fallback rain + splashes (used when ACA_MENU_2D=1).

    Uses tiny cached sprites instead of allocating full-screen SRCALPHA layers
    every frame (huge ARM64 speedup on Android).
    """
    if not _anim.initialized:
        return
    ox, oy = int(offset[0]), int(offset[1])
    for d in _anim.rain_drops:
        spr = _menu_rain_sprite(int(d["length"]), int(d["alpha"]), int(d["thickness"]))
        surface.blit(spr, (int(d["x"]) + ox - spr.get_width() + 2, int(d["y"]) + oy))

    for s in _anim.splashes:
        t = s["age"] / s["max_age"]
        r = int(s["radius"] * (1 + t * 3))
        a = int(180 * (1 - t))
        if a <= 0 or r <= 0:
            continue
        k = max(0.2, a / 255.0)
        col = (int(180 * k), int(200 * k), int(220 * k))
        pygame.draw.ellipse(
            surface, col,
            (int(s["x"] - r) + ox, int(s["y"] - r // 2) + oy, r * 2, max(2, r)), 1)


def _draw_embers(surface, offset=(0, 0)):
    """2D fallback embers (used when ACA_MENU_2D=1)."""
    if not _anim.initialized or not _anim.embers:
        return
    ox, oy = int(offset[0]), int(offset[1])
    for e in _anim.embers:
        t = e["age"] / e["max_age"]
        fade = math.sin(t * math.pi) * e["brightness"]
        if fade <= 0:
            continue
        bucket = 0 if t < 0.4 else (1 if t < 0.75 else 2)
        ab = max(1, min(10, int(round(fade * 9.0))))
        spr = _menu_ember_sprite(int(e["size"]), bucket, ab, fade > 0.5)
        hw = spr.get_width() // 2
        surface.blit(spr, (int(e["x"]) + ox - hw, int(e["y"]) + oy - hw))


def _draw_vignette(surface):
    """Pre-rendered radial dark edge overlay."""
    if _anim.vignette is not None:
        surface.blit(_anim.vignette, (0, 0))


def _draw_title_glow(surface, title_x, title_y, title_w, title_h):
    """Legacy title glow helper (kept for facade compatibility)."""
    if not _anim.initialized:
        return
    glow_w = title_w + 80
    glow_h = title_h + 60
    glow = pygame.Surface((glow_w, glow_h), pygame.SRCALPHA)
    cx, cy = glow_w // 2, glow_h // 2
    max_r = math.hypot(cx, cy)
    pulse = _anim.title_glow_pulse
    for r in range(int(max_r), 4, -8):
        t = r / max_r
        alpha = int(45 * ((1 - t) ** 2) * pulse)
        if alpha < 2:
            continue
        pygame.draw.ellipse(glow, (255, 120, 0, alpha),
                            (cx - r, cy - int(r * 0.55), r * 2, int(r * 1.1)))
    surface.blit(glow, (title_x + title_w // 2 - glow_w // 2,
                        title_y + title_h // 2 - glow_h // 2),
                 special_flags=pygame.BLEND_RGBA_ADD)


def _draw_scanline_drift(surface, x, y, w, h):
    """Legacy scanline drift helper (kept for facade compatibility)."""
    if not _anim.initialized:
        return
    period = 5.0
    t = (_anim.t % period) / period
    line_y = y + int(t * h)
    line_surf = pygame.Surface((w, 12), pygame.SRCALPHA)
    for i in range(12):
        a = int(80 * (1 - abs(i - 6) / 6))
        if a > 0:
            pygame.draw.line(line_surf, (255, 200, 140, a), (0, i), (w, i), 1)
    surface.blit(line_surf, (x, line_y - 6), special_flags=pygame.BLEND_RGBA_ADD)


def _draw_boot_banner(surface):
    """Legacy typewriter KRAPNET boot sequence (kept for facade compatibility)."""
    if _anim.boot_done:
        return False
    chars = _anim.boot_chars_typed
    line = ""
    for line_idx, candidate in enumerate(_BOOT_LINES):
        start = sum(len(l) for l in _BOOT_LINES[:line_idx]) + \
            int(line_idx * _BOOT_LINE_DELAY * _BOOT_CHAR_RATE)
        if chars <= start:
            break
        line = candidate[:chars - start]
    if int(_anim.t * 3) % 2 == 0:
        line += "_"
    kit.text(surface, line, 20, 6, 11, kit.AMBER, "bold")
    return True


def _draw_news_ticker(surface):
    """Legacy scrolling lore ticker (kept for facade compatibility)."""
    separator = "   //   "
    if _anim.ticker_surf is None:
        f = kit.font(11)
        _anim.ticker_surf = f.render(separator.join(_TICKER_ITEMS) + separator, True,
                                     (184, 164, 120))
    full_surf = _anim.ticker_surf
    period = full_surf.get_width()
    ticker_y = HEIGHT - 56
    ticker_h = 20
    strip = pygame.Surface((WIDTH, ticker_h), pygame.SRCALPHA)
    strip.fill((*kit.INK, 210))
    surface.blit(strip, (0, ticker_y))
    pygame.draw.line(surface, kit.EDGE, (0, ticker_y), (WIDTH, ticker_y))
    pygame.draw.line(surface, kit.EDGE, (0, ticker_y + ticker_h), (WIDTH, ticker_y + ticker_h))
    label = kit.font(10, "bold").render(_T("menu.krapnet_wire"), True, kit.INK)
    tag = pygame.Rect(0, ticker_y + 1, label.get_width() + 28, ticker_h - 1)
    pygame.draw.rect(surface, kit.AMBER, tag)
    surface.blit(label, (tag.x + 14, ticker_y + 4))
    window = pygame.Rect(tag.right + 8, ticker_y, WIDTH - tag.right - 8, ticker_h)
    if period <= 0:
        return
    offset = int(_anim.ticker_offset) % period
    prev_clip = surface.get_clip()
    surface.set_clip(window)
    surface.blit(full_surf, (window.x - offset, ticker_y + 3))
    surface.blit(full_surf, (window.x - offset + period, ticker_y + 3))
    surface.set_clip(prev_clip)


# ── Keyboard navigation API ──────────────────────────────────────────────


def _visible_button_indices():
    """Return list of indices into `buttons[]` that are currently on-screen."""
    return [i for i, b in enumerate(buttons) if b.y > 0]


def handle_menu_event(event, mp):
    """Handle main-menu 3D prop / HUD hotspot clicks and phone wire input."""
    blocked = SLOT_PANEL_RECT.collidepoint(mp) or any(
        b.y > 0 and b.rect.collidepoint(mp) for b in buttons
    )
    return _egg.handle_event(event, mp, blocked=blocked)


def reset_menu_egg(clear_lamp=False):
    """Reset active main-menu phone rings/calls when leaving MENU."""
    _egg.reset_session(clear_lamp=clear_lamp)


def handle_menu_keydown(event):
    """Process a KEYDOWN event in the MENU state."""
    if not _anim.initialized:
        _init_menu_anim()

    if _egg.handle_keydown(event):
        return

    if event.key in (pygame.K_UP, pygame.K_w):
        visible = _visible_button_indices()
        if not visible:
            return
        if _anim.keyboard_idx == -1:
            _anim.keyboard_idx = visible[-1]
        elif _anim.keyboard_idx in visible:
            i = visible.index(_anim.keyboard_idx)
            _anim.keyboard_idx = visible[(i - 1) % len(visible)]
        else:
            _anim.keyboard_idx = visible[-1]
        audio.play("menu_hover", volume=0.3)
    elif event.key in (pygame.K_DOWN, pygame.K_s):
        visible = _visible_button_indices()
        if not visible:
            return
        if _anim.keyboard_idx == -1:
            _anim.keyboard_idx = visible[0]
        elif _anim.keyboard_idx in visible:
            i = visible.index(_anim.keyboard_idx)
            _anim.keyboard_idx = visible[(i + 1) % len(visible)]
        else:
            _anim.keyboard_idx = visible[0]
        audio.play("menu_hover", volume=0.3)
    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
        if _anim.keyboard_idx != -1:
            _anim.pending_trigger = _anim.keyboard_idx
            buttons[_anim.keyboard_idx].press()
            audio.play("menu_click", volume=0.5)
    elif event.key == pygame.K_TAB:
        audio.play("menu_click", volume=0.5)
        save_system.select_slot((save_system.current_slot_index() + 1) % save_system.SLOT_COUNT)
    elif pygame.K_1 <= event.key <= pygame.K_9:
        visible = _visible_button_indices()
        n = event.key - pygame.K_1
        if n < len(visible):
            _anim.keyboard_idx = visible[n]
            _anim.pending_trigger = visible[n]
            buttons[visible[n]].press()
            audio.play("menu_click", volume=0.5)


def consume_keyboard_trigger():
    """Return the button index that should fire this frame, or -1."""
    t = _anim.pending_trigger
    _anim.pending_trigger = -1
    return t


def reset_keyboard_selection():
    """Clear keyboard focus - called when the mouse moves."""
    _anim.keyboard_idx = -1
