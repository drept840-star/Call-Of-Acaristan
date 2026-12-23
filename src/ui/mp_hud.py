"""Unified Noir Tactical HUD, combat callouts, scoreboard & audio for MP.

Isolated presentation module (zero ``missions.*`` imports so boundary W1 stays
unchanged). Replaces the legacy 38px black top strip, 480x216 mint-green
bottom-left brick wall, and permanent bottom-right debug status box with a
clean split-corner Call of Acaristan tactical HUD matching ``ui/tactical_hud``
and ``ui/multiplayer_style``.
"""
import pygame

from core import profile_store
from core.config import audio as _audio
from core.state import STATE
from engine.core import now_ms as _now_ms
from engine.text import T as _T
from ui import multiplayer_style as S

_TEAM_COL = {0: S.BLUE, 1: S.ACCENT}
_TEAM_NAME = {0: "IPA", 1: "KRAP"}


def _play_sfx(primary, fallback, volume):
    try:
        _audio.warm((primary,))
        if _audio.sounds.get(primary) is not None:
            _audio.play(primary, volume=volume)
        elif fallback:
            _audio.play(fallback, volume=volume)
    except Exception:
        pass


def play_combat_audio(kind, pos=None, listener=None):
    """Distinct studio-SFX combat cues with automatic procedural fallbacks."""
    if kind == "hit":
        _play_sfx("m8_hit_1", "bullet_snap", 0.30)
    elif kind == "headshot":
        _play_sfx("m6_headshot", "sniper_crack", 0.54)
        _play_sfx("m8_head_1", "bullet_impact_enemy", 0.36)
    elif kind == "kill":
        _play_sfx("m6_body_thud", "bullet_impact_enemy", 0.42)
        _play_sfx("m6_tink", "bullet_snap", 0.34)
    elif kind == "death":
        _play_sfx("m8_fall_heavy", "melee_hit", 0.48)
    elif kind == "streak":
        _play_sfx("m8_pa_squelch", "terminal_beep", 0.42)
    elif kind == "shutdown":
        _play_sfx("m8_breaker_pop", "rig_impact_crack", 0.48)
    elif kind == "bomb_keypad":
        _play_sfx("m6_keyclick", "type_tick", 0.44)
    elif kind == "bomb_beep":
        try:
            _audio.warm(("m6_terminal_beep", "terminal_beep"))
            snd = ("m6_terminal_beep" if _audio.sounds.get("m6_terminal_beep")
                   is not None else "terminal_beep")
            if pos is not None and listener is not None:
                _audio.play_3d(snd, pos, listener, max_dist=1800.0,
                               base_volume=0.72)
            else:
                _audio.play(snd, volume=0.52)
        except Exception:
            pass
    elif kind == "bomb_plant":
        _play_sfx("m4_cuff_close", "pickup", 0.56)
        _play_sfx("m6_switch_click", None, 0.42)
    elif kind == "bomb_defuse":
        _play_sfx("m8_bell", "mission_complete", 0.52)
    elif kind == "clutch":
        _play_sfx("heartbeat", None, 0.44)
    elif kind == "util_throw":
        _play_sfx("molotov_throw", "melee_swing", 0.48)
    elif kind == "smoke_bloom":
        _play_sfx("m8_smoke", "wind_gust", 0.54)
    elif kind == "molotov_burn":
        _play_sfx("molotov_explode", "explosion", 0.62)
    elif kind == "flash_bang":
        _play_sfx("breach", "rig_impact_crack", 0.68)
    elif kind == "tinnitus":
        _play_sfx("tinnitus", "radio_static", 0.36)


def draw_top_strip(surface, *, mode, map_title, clock, score_limit,
                   team_scores, scoreboard, local_id, overtime=False):
    """Floating smoked-glass center match pill (zero full-width black bar)."""
    if mode == "DEFUSAL":
        return  # Defusal owns its centered tactical top strip alone
    sw = surface.get_width()
    f_sm = S.mono_font(11, "bold")
    f_clk = S.mono_font(14, "bold")
    secs = max(0, int(clock) // 60) if clock is not None else 0
    clk_str = "%s%d:%02d" % ("OT " if overtime else "", secs // 60, secs % 60)
    lim = int(score_limit or 0)

    if mode == "TDM" and team_scores:
        try:
            a = int(team_scores.get("0", team_scores.get(0, 0)))
        except (TypeError, ValueError):
            a = 0
        try:
            b = int(team_scores.get("1", team_scores.get(1, 0)))
        except (TypeError, ValueError):
            b = 0
        match_pt = bool(lim > 0 and max(a, b) >= lim - 2)
        pw, ph = 340, 40
        rect = pygame.Rect(sw // 2 - pw // 2, 8, pw, ph)
        top_c = S.BAD if overtime else (S.ACCENT if match_pt else (64, 72, 84))
        S.glass_panel(surface, rect, alpha=196, rgb=(8, 11, 15), top_bar=top_c)
        surface.blit(f_sm.render("IPA", True, S.BLUE), (rect.x + 14, rect.y + 13))
        S.display_text(surface, rect.x + 98, rect.y + 6, str(a), 24, S.TEXT,
                       align="right")
        k_s = f_sm.render("KRAP", True, S.ACCENT)
        surface.blit(k_s, (rect.right - 14 - k_s.get_width(), rect.y + 13))
        S.display_text(surface, rect.right - 98, rect.y + 6, str(b), 24, S.TEXT,
                       align="left")
        cbox = pygame.Rect(rect.centerx - 54, rect.y + 5, 108, ph - 10)
        pygame.draw.rect(surface, (16, 20, 26), cbox)
        pygame.draw.rect(surface, top_c, cbox, 1)
        ct = f_clk.render(clk_str, True,
                          S.ACCENT if (overtime or match_pt) else S.TEXT)
        surface.blit(ct, (cbox.centerx - ct.get_width() // 2, cbox.y + 6))
        if overtime or match_pt:
            sub_lbl = (_T("arena.overtime") if overtime
                       else "MATCH POINT  ·  FIRST TO %d" % lim)
            _draw_top_subtag(surface, sw // 2, rect.bottom + 4, sub_lbl,
                             S.BAD if overtime else S.ACCENT)
        return

    # FFA: show YOU vs LEADER right in the floating center pill
    my_k = 0
    lead_k = 0
    for idx, row in enumerate(scoreboard or ()):
        try:
            pid, kills = int(row[0]), int(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        if idx == 0 or kills > lead_k:
            lead_k = kills
        if pid == local_id:
            my_k = kills
    match_pt = bool(lim > 0 and lead_k >= lim - 2)
    pw, ph = 356, 40
    rect = pygame.Rect(sw // 2 - pw // 2, 8, pw, ph)
    top_c = S.BAD if overtime else (S.ACCENT if match_pt else (64, 72, 84))
    S.glass_panel(surface, rect, alpha=196, rgb=(8, 11, 15), top_bar=top_c)
    surface.blit(f_sm.render("YOU", True, S.DIM), (rect.x + 14, rect.y + 13))
    my_col = S.ACCENT if (my_k > 0 and my_k >= lead_k) else S.TEXT
    S.display_text(surface, rect.x + 96, rect.y + 6, str(my_k), 24, my_col,
                   align="right")
    cbox = pygame.Rect(rect.centerx - 52, rect.y + 5, 104, ph - 10)
    pygame.draw.rect(surface, (16, 20, 26), cbox)
    pygame.draw.rect(surface, top_c, cbox, 1)
    ct = f_clk.render(clk_str, True,
                      S.ACCENT if (overtime or match_pt) else S.TEXT)
    surface.blit(ct, (cbox.centerx - ct.get_width() // 2, cbox.y + 6))
    lead_txt = "%d/%d" % (lead_k, lim) if lim > 0 else str(lead_k)
    lt = f_clk.render(lead_txt, True, S.ACCENT if match_pt else S.TEXT)
    surface.blit(lt, (rect.right - 14 - lt.get_width(), rect.y + 11))
    ll = f_sm.render("LEAD", True, S.DIM)
    surface.blit(ll, (rect.right - 22 - lt.get_width() - ll.get_width(), rect.y + 13))
    if overtime or match_pt:
        sub_lbl = (_T("arena.overtime") if overtime
                   else "MATCH POINT  ·  FIRST TO %d" % lim)
        _draw_top_subtag(surface, sw // 2, rect.bottom + 4, sub_lbl,
                         S.BAD if overtime else S.ACCENT)


def _draw_top_subtag(surface, cx, y, text, col):
    s = S.mono_font(11, "bold").render(text, True, col)
    r = pygame.Rect(cx - s.get_width() // 2 - 10, y, s.get_width() + 20, 20)
    S.glass_panel(surface, r, alpha=208, rgb=(22, 14, 10), left_bar=col)
    surface.blit(s, (r.x + 10, r.y + 3))


def draw_corner_loadout(surface, *, hp, armour, weapon_name, mag, cap,
                        reserve, reloading=False, reload_prog=0.0,
                        slots=(), current_wid=None, owned_set=None,
                        icon_fn=None, slot_color_fn=None):
    """Compact split-corner HUD: HP/Armour bottom-left, Ammo/Slots bottom-right."""
    sw, sh = surface.get_size()
    f_sm = S.mono_font(11, "bold")
    f_md = S.mono_font(13, "bold")

    # ── BOTTOM-LEFT: Compact HP & Armour (228 x 56 px) ──
    if hp is not None:
        hp_v = max(0, min(100, int(hp)))
        arm_v = max(0, min(100, int(armour or 0)))
        hp_col = (S.BAD if hp_v <= 25 else
                  S.ACCENT if hp_v <= 45 else S.GREEN)
        hr = pygame.Rect(20, sh - 74, 228, 56)
        S.glass_panel(surface, hr, alpha=184, rgb=(8, 11, 15), left_bar=hp_col)
        S.display_text(surface, hr.x + 14, hr.y + 4, "%d" % hp_v, 28,
                       S.BAD if hp_v <= 25 else S.TEXT)
        surface.blit(f_sm.render("HP", True, S.DIM), (hr.x + 62, hr.y + 18))
        if arm_v > 0:
            arm_s = f_md.render("ARM %d" % arm_v, True, S.BLUE)
            surface.blit(arm_s, (hr.right - 12 - arm_s.get_width(), hr.y + 14))
        bar = pygame.Rect(hr.x + 14, hr.bottom - 14, hr.w - 28, 6)
        pygame.draw.rect(surface, (24, 28, 34), bar)
        fw = int(round(bar.w * (hp_v / 100.0)))
        if fw > 0:
            pygame.draw.rect(surface, hp_col, (bar.x, bar.y, fw, bar.h))
        if arm_v > 0:
            abar = pygame.Rect(hr.x + 14, hr.bottom - 6, hr.w - 28, 3)
            pygame.draw.rect(surface, (20, 26, 36), abar)
            aw = int(round(abar.w * (arm_v / 100.0)))
            if aw > 0:
                pygame.draw.rect(surface, S.BLUE, (abar.x, abar.y, aw, abar.h))

    # ── BOTTOM-RIGHT: Compact Ammo + Slim Weapon Slot Pips (248 px wide) ──
    if weapon_name is None:
        return
    wr = pygame.Rect(sw - 268, sh - 88, 248, 70)
    cap_v = max(0, int(cap or 0))
    mag_v = max(0, min(cap_v, int(mag or 0)))
    ammo_col = (S.BAD if mag_v == 0 else
                S.ACCENT if (cap_v and mag_v <= max(2, cap_v // 5)) else S.TEXT)
    S.glass_panel(surface, wr, alpha=184, rgb=(8, 11, 15))
    pygame.draw.rect(surface, S.ACCENT if not reloading else S.CYAN,
                     (wr.right - 3, wr.y, 3, wr.h))

    w_s = f_sm.render(str(weapon_name).upper()[:18], True, S.TEXT)
    surface.blit(w_s, (wr.x + 14, wr.y + 8))
    if reloading:
        r_s = f_sm.render("RELOADING", True, S.CYAN)
        surface.blit(r_s, (wr.right - 14 - r_s.get_width(), wr.y + 8))

    mag_r = S.display_text(surface, wr.x + 14, wr.y + 24, "%02d" % mag_v, 32, ammo_col)
    if isinstance(reserve, int) and reserve < 0:
        res_str, res_col = "/ INF", S.DIM
    elif reserve is not None:
        rv = max(0, int(reserve))
        res_str = "/ %02d" % rv
        res_col = S.BAD if rv == 0 else (S.ACCENT if rv <= cap_v else S.DIM)
    else:
        res_str, res_col = "/ %02d" % cap_v, S.DIM
    res_s = S.mono_font(15, "bold").render(res_str, True, res_col)
    surface.blit(res_s, (mag_r.right + 8, wr.y + 37))

    pbar = pygame.Rect(wr.x + 14, wr.bottom - 9, wr.w - 28, 3)
    pygame.draw.rect(surface, (26, 30, 38), pbar)
    if reloading:
        frac = max(0.0, min(1.0, float(reload_prog)))
        pcol = S.CYAN
    else:
        frac = (mag_v / float(cap_v)) if cap_v else 0.0
        pcol = ammo_col if mag_v > 0 else S.BAD
    pw_fill = int(round(pbar.w * frac))
    if pw_fill > 0:
        pygame.draw.rect(surface, pcol, (pbar.x, pbar.y, pw_fill, pbar.h))

    # Slim 26px weapon slot strip directly above bottom-right card
    if slots:
        strip_y = wr.y - 30
        gap = 4
        sw_slot = (wr.w - gap * (len(slots) - 1)) // len(slots)
        for i, (num, wid) in enumerate(slots):
            sx = wr.x + i * (sw_slot + gap)
            sr = pygame.Rect(sx, strip_y, sw_slot, 26)
            locked = (owned_set is not None and wid not in owned_set)
            current = (wid == current_wid)
            ink = (slot_color_fn(current, locked) if slot_color_fn
                   else (S.ACCENT if current else (S.MUTED if locked else S.DIM)))
            rgb = S.GLASS_SEL if current else (8, 10, 14)
            S.glass_panel(surface, sr, alpha=206 if current else 156,
                          rgb=rgb, top_bar=S.ACCENT if current else None)
            pygame.draw.rect(surface, S.ACCENT if current else (42, 48, 58), sr, 1)
            kt = f_sm.render(str(num), True, ink)
            surface.blit(kt, (sr.x + 5, sr.centery - kt.get_height() // 2))
            if icon_fn is not None and sw_slot >= 42:
                ic = icon_fn(wid, locked, (max(18, sw_slot - 22), 18))
                if ic is not None:
                    ix = sr.x + 18 + (sr.w - 20 - ic.get_width()) // 2
                    iy = sr.centery - ic.get_height() // 2
                    surface.blit(ic, (ix, iy))


def draw_killfeed(surface, rows, *, local_id, name_fn, color_fn, wpn_names,
                  top=44):
    """Crisp right-aligned killfeed with local highlights & headshot badge."""
    if not rows:
        return
    f_reg = S.mono_font(11, "regular")
    f_bld = S.mono_font(11, "bold")
    sw = surface.get_width()
    y = top
    for row in reversed(list(rows)[-5:]):
        age, killer, victim, weapon = row[0], row[1], row[2], row[3]
        is_hs = bool(row[4]) if len(row) > 4 else False
        alpha = 255 if age < 240 else int(255 * max(0.0, (300 - age) / 60.0))
        if alpha <= 0:
            continue
        wname = str(wpn_names.get(weapon, "")).upper()
        kcol = color_fn(killer, local_id)
        vcol = color_fn(victim, local_id)
        kname = str(name_fn(killer))[:13]
        vname = str(name_fn(victim))[:13]
        if killer == victim:
            kcol = vcol = S.BAD
            vname = "%s (SELF)" % kname
        ksw = f_bld.render(kname, True, kcol)
        hs_s = f_bld.render(" [HS]", True, S.BAD) if is_hs else None
        mid = f_bld.render(" > ", True, S.ACCENT)
        vsw = f_bld.render(vname, True, vcol)
        wtxt = f_reg.render(" [%s]" % wname, True, S.DIM) if wname else None
        total = (ksw.get_width() + mid.get_width() + vsw.get_width()
                 + (hs_s.get_width() if hs_s else 0)
                 + (wtxt.get_width() if wtxt else 0) + 18)
        chip = pygame.Rect(sw - 14 - total, y, total, 22)
        mine_kill = (killer == local_id and victim != local_id)
        mine_death = (victim == local_id)
        bar_c = S.ACCENT if mine_kill else (S.BAD if mine_death else None)
        bg_rgb = (24, 18, 12) if mine_kill else ((26, 12, 12) if mine_death else (9, 12, 16))
        bg_a = int(188 * (alpha / 255.0))
        surface.blit(S._glass_surf(chip.size, (*bg_rgb, bg_a)), chip.topleft)
        if bar_c is not None:
            pygame.draw.rect(surface, bar_c, (chip.x, chip.y, 2, chip.h))
        cx = chip.x + 9
        for part in (ksw, hs_s, mid, vsw, wtxt):
            if part is None:
                continue
            part.set_alpha(alpha)
            surface.blit(part, (cx, y + 4))
            cx += part.get_width()
        y += 25


def draw_combat_callout(surface, callout):
    """Upper-center banner for streaks, shutdowns, bomb events & halftime."""
    if not callout:
        return
    eyebrow, title, subtitle, col, start_ms, dur_ms = callout
    age = _now_ms() - start_ms
    if age < 0 or age >= dur_ms:
        return
    reduced = bool(getattr(STATE, "reduced_motion", False))
    fade_in = 1.0 if reduced else min(1.0, age / 140.0)
    fade_out = 1.0 if reduced else min(1.0, max(0.0, (dur_ms - age) / 360.0))
    alpha = max(0.0, min(1.0, fade_in * fade_out))
    if alpha <= 0.02:
        return
    sw = surface.get_width()
    f_ey = S.mono_font(10, "bold")
    f_sub = S.mono_font(11, "regular")
    t_s = S.display_font(22).render(str(title), True, col)
    e_s = f_ey.render(str(eyebrow), True, S.DIM)
    s_s = f_sub.render(str(subtitle), True, S.TEXT) if subtitle else None
    bw = max(250, t_s.get_width() + 48, (s_s.get_width() + 40 if s_s else 0))
    bh = 54 if s_s else 42
    r = pygame.Rect(sw // 2 - bw // 2, 68, bw, bh)
    S.glass_panel(surface, r, alpha=int(206 * alpha), rgb=(9, 12, 16),
                  left_bar=col, top_bar=col)
    for surf_p, py in ((e_s, r.y + 5), (t_s, r.y + 15)):
        surf_p.set_alpha(int(255 * alpha))
        surface.blit(surf_p, (r.centerx - surf_p.get_width() // 2, py))
    if s_s is not None:
        s_s.set_alpha(int(235 * alpha))
        surface.blit(s_s, (r.centerx - s_s.get_width() // 2, r.bottom - 16))


def draw_kill_confirm(surface, confirm):
    """Crisp lower-center kill confirmation chip beneath the crosshair."""
    if not confirm:
        return
    victim_name, wpn_lbl, is_hs, start_ms, dur_ms = confirm
    age = _now_ms() - start_ms
    if age < 0 or age >= dur_ms:
        return
    fade = min(1.0, max(0.0, (dur_ms - age) / 320.0))
    if fade <= 0.02:
        return
    sw, sh = surface.get_size()
    col = S.BAD if is_hs else S.ACCENT
    f_b = S.mono_font(11, "bold")
    tag = "HEADSHOT  ·  " if is_hs else "ELIMINATED  ·  "
    s1 = f_b.render(tag, True, col)
    s2 = f_b.render(str(victim_name).upper()[:16], True, S.TEXT)
    bw = s1.get_width() + s2.get_width() + 24
    r = pygame.Rect(sw // 2 - bw // 2, sh // 2 + 56, bw, 24)
    surface.blit(S._glass_surf(r.size, (10, 12, 16, int(196 * fade))), r.topleft)
    pygame.draw.rect(surface, col, (r.x, r.y, 2, r.h))
    s1.set_alpha(int(255 * fade))
    s2.set_alpha(int(255 * fade))
    surface.blit(s1, (r.x + 12, r.y + 5))
    surface.blit(s2, (r.x + 12 + s1.get_width(), r.y + 5))


def draw_respawn_card(surface, *, secs, killer_name=None, killer_weapon=None,
                      is_headshot=False, dmg_dealt=0):
    """Sleek smoked-glass death plate positioned cleanly above centered corpse."""
    sw, sh = surface.get_size()
    cx = sw // 2
    cy = sh // 2 - 76
    plate = pygame.Rect(cx - 186, cy - 62, 372, 120)
    S.glass_panel(surface, plate, alpha=214, rgb=(10, 10, 14),
                  top_bar=S.BAD, brackets=True, bracket_col=S.BAD, bracket_sz=7)
    S.display_text(surface, cx, plate.y + 8, _T("arena.eliminated"), 22, S.BAD,
                   align="center")
    S.display_text(surface, cx, plate.y + 34, str(max(1, int(secs))), 28,
                   S.ACCENT, align="center")
    f_sm = S.mono_font(11, "bold")
    if killer_name:
        line = "TAKEN BY %s" % str(killer_name).upper()[:16]
        if killer_weapon:
            line += "  ·  %s" % str(killer_weapon).upper()[:10]
        if is_headshot:
            line += "  [HS]"
        sub = f_sm.render(line, True, S.TEXT)
        surface.blit(sub, (cx - sub.get_width() // 2, plate.y + 72))
    if dmg_dealt and dmg_dealt > 0:
        recap = S.mono_font(11).render("DAMAGE DEALT  %d" % int(dmg_dealt),
                                       True, S.CYAN)
        surface.blit(recap, (cx - recap.get_width() // 2, plate.y + 92))
    else:
        hint = S.mono_font(11).render(_T("arena.enter_chat"), True, S.DIM)
        surface.blit(hint, (cx - hint.get_width() // 2, plate.y + 94))


def draw_telemetry_pill(surface, *, text, dot_col):
    """Whisper-quiet 1-line network pill in top-right (replaces debug card)."""
    sw = surface.get_width()
    f = S.mono_font(11, "regular")
    ts = f.render(str(text), True, (186, 194, 204))
    pw = ts.get_width() + 24
    r = pygame.Rect(sw - pw - 12, 10, pw, 22)
    surface.blit(S._glass_surf(r.size, (8, 10, 14, 152)), r.topleft)
    pygame.draw.circle(surface, dot_col, (r.x + 9, r.centery), 3)
    surface.blit(ts, (r.x + 17, r.y + 4))


def draw_utility_belt(surface, bag, selected_idx=0):
    """Compact tactical utility chips tucked left of the bottom-right ammo box."""
    if not bag:
        return
    sw, sh = surface.get_size()
    names = {1: ("SMK", S.CYAN), 2: ("MOL", S.ACCENT), 3: ("FLS", (236, 240, 248))}
    f_b = S.mono_font(11, "bold")
    bw = 74
    bh = 26
    gap = 5
    total_w = len(bag) * bw + max(0, len(bag) - 1) * gap
    x0 = sw - 268 - total_w - 10
    y0 = sh - 44
    for i, uid in enumerate(bag[:2]):
        lbl, col = names.get(int(uid), ("UTL", S.DIM))
        sel = (i == (selected_idx % len(bag)))
        r = pygame.Rect(x0 + i * (bw + gap), y0, bw, bh)
        S.glass_panel(surface, r, alpha=208 if sel else 156,
                      rgb=S.GLASS_SEL if sel else (8, 10, 14),
                      left_bar=col if sel else None)
        pygame.draw.rect(surface, col if sel else (42, 48, 58), r, 1)
        txt = "[F] %s" % lbl if sel else lbl
        ts = f_b.render(txt, True, col if sel else S.DIM)
        surface.blit(ts, (r.centerx - ts.get_width() // 2, r.y + 6))


def draw_flash_overlay(surface, strength):
    """Flashbang blind overlay honoring ``STATE.flash_reduction``."""
    k = max(0.0, min(1.0, float(strength)))
    if k <= 0.01:
        return
    sw, sh = surface.get_size()
    alpha = int(round(min(242, 242 * (k ** 0.72))))
    if bool(getattr(STATE, "flash_reduction", False)):
        rgb = (14, 16, 20)   # dark blackout for photosensitivity safety
    else:
        rgb = (244, 246, 250)
    surface.blit(S._glass_surf((sw, sh), (*rgb, alpha)), (0, 0))


def draw_warmup_banner(surface, is_host):
    """Sleek top banner shown during live Lobby Warmup Skirmish."""
    sw = surface.get_width()
    txt = ("WARMUP SKIRMISH  ·  [L] LOBBY MENU & START MATCH"
           if is_host else "WARMUP SKIRMISH  ·  [L] LOBBY  ·  WAITING FOR HOST")
    s = S.mono_font(11, "bold").render(txt, True, S.ACCENT)
    r = pygame.Rect(sw // 2 - s.get_width() // 2 - 14, 52, s.get_width() + 28, 22)
    S.glass_panel(surface, r, alpha=206, rgb=(16, 14, 10), left_bar=S.ACCENT)
    surface.blit(s, (r.x + 14, r.y + 4))


def draw_scoreboard_overlay(surface, *, mode, map_title, clock, score_limit,
                            overtime, team_scores, rows, assists, damage,
                            dead_ids, local_id, defusal, ping_ms, is_host,
                            conn_summary, last_payout):
    """Unified smoked-glass Tab scoreboard with Alive dots, Ping & Defusal gear."""
    sw, sh = surface.get_size()
    surface.blit(S._glass_surf((sw, sh), (4, 6, 9, 168)), (0, 0))
    pw = min(640, sw - 32)
    head_h = 88
    teams_h = 38 if mode in ("TDM", "DEFUSAL") else 0
    row_h = 24
    foot_h = 54
    n_rows = max(1, len(rows or ()))
    ph = min(sh - 24, head_h + teams_h + 26 + n_rows * row_h + foot_h)
    px = (sw - pw) // 2
    py = max(12, (sh - ph) // 2)
    panel = pygame.Rect(px, py, pw, ph)
    S.glass_panel(surface, panel, alpha=224, rgb=(8, 10, 14),
                  top_bar=S.ACCENT, brackets=True, bracket_col=S.ACCENT,
                  bracket_sz=10)

    lx, rx = px + 22, px + pw - 22
    cxm = panel.centerx
    mode_lbl = ("BOMB DEFUSAL" if mode == "DEFUSAL" else
                "TEAM DEATHMATCH" if mode == "TDM" else "FREE-FOR-ALL")
    S.display_text(surface, cxm, py + 14, mode_lbl, 26, S.TEXT, align="center")
    bits = [str(map_title)]
    if overtime:
        bits.append("OVERTIME")
    if isinstance(clock, (int, float)) and clock >= 0:
        secs = int(clock) // 60
        bits.append("%d:%02d" % (secs // 60, secs % 60))
    if score_limit:
        bits.append("FT%d" % int(score_limit))
    sub = S.mono_font(11, "bold").render("  ·  ".join(bits), True, S.ACCENT)
    surface.blit(sub, (cxm - sub.get_width() // 2, py + 50))
    pygame.draw.line(surface, (44, 50, 60), (lx, py + 72), (rx, py + 72), 1)

    y = py + head_h - 6
    if teams_h:
        ts = team_scores or {}
        half = (rx - lx - 10) // 2
        for idx, tid in enumerate((0, 1)):
            try:
                sc = int(ts.get(str(tid), ts.get(tid, 0)))
            except (TypeError, ValueError):
                sc = 0
            tr = pygame.Rect(lx + idx * (half + 10), y, half, 30)
            tc = _TEAM_COL[tid]
            S.glass_panel(surface, tr, alpha=196, rgb=(12, 16, 22), left_bar=tc)
            surface.blit(S.mono_font(12, "bold").render(_TEAM_NAME[tid], True, tc),
                         (tr.x + 12, tr.y + 8))
            S.display_text(surface, tr.right - 12, tr.y + 3, str(sc), 22,
                           S.TEXT, align="right")
        y += teams_h

    f_hdr = S.mono_font(11, "bold")
    f_row = S.mono_font(12, "regular")
    f_bld = S.mono_font(12, "bold")
    col_ping = rx
    col_dmg = rx - 58
    col_d = rx - 114
    col_a = rx - 146
    col_k = rx - 178
    surface.blit(f_hdr.render("OPERATOR", True, S.DIM), (lx + 26, y))
    for cx, lbl in ((col_k, "K"), (col_a, "A"), (col_d, "D"),
                    (col_dmg, "DMG"), (col_ping, "PING")):
        hs = f_hdr.render(lbl, True, S.DIM)
        surface.blit(hs, (cx - hs.get_width(), y))
    y += 18
    pygame.draw.line(surface, (42, 48, 56), (lx, y - 2), (rx, y - 2), 1)

    dead_set = set(dead_ids or ())
    assists_m = assists or {}
    dmg_m = damage or {}
    df_cash = (defusal or {}).get("cash") or {}
    df_kit = set((defusal or {}).get("kit") or ())
    df_bc = int((defusal or {}).get("bc", -1)) if defusal else -1
    for rank, line in enumerate(rows or ()):
        if y + row_h > panel.bottom - foot_h:
            break
        deaths, name, kills, mine, team = line[:5]
        pid_row = line[5] if len(line) > 5 else None
        is_dead = (pid_row in dead_set)
        if mine:
            pygame.draw.rect(surface, (44, 32, 12),
                             (lx - 6, y - 1, (rx - lx) + 12, row_h - 2))
            pygame.draw.rect(surface, S.ACCENT, (lx - 6, y - 1, 2, row_h - 2))
        dot_c = (72, 76, 86) if is_dead else S.GREEN
        pygame.draw.circle(surface, dot_c, (lx + 8, y + 10), 3)
        rc = S.ACCENT if mine else (S.DIM if is_dead else S.TEXT)
        rf = f_bld if mine else f_row
        surface.blit(rf.render(str(name)[:16], True, rc), (lx + 26, y + 3))
        if team in _TEAM_NAME:
            surface.blit(f_hdr.render(_TEAM_NAME[team], True, _TEAM_COL[team]),
                         (lx + 190, y + 4))
        if defusal and pid_row is not None:
            extras = []
            cval = df_cash.get(str(pid_row))
            if cval is not None:
                extras.append("$%d" % int(cval))
            if pid_row in df_kit:
                extras.append("KIT")
            if pid_row == df_bc and (defusal.get("bs") == "carried"):
                extras.append("C4")
            if extras:
                es = S.mono_font(11).render(" ".join(extras), True, S.GREEN)
                surface.blit(es, (lx + 240, y + 4))
        ast = int(assists_m.get(str(pid_row), 0)) if pid_row is not None else 0
        dmg = int(dmg_m.get(str(pid_row), 0)) if pid_row is not None else 0
        if pid_row == 0:
            p_txt, p_col = "HOST", S.GREEN
        elif mine and ping_ms is not None:
            p_txt = "%dms" % int(ping_ms)
            p_col = S.GREEN if ping_ms < 75 else (S.ACCENT if ping_ms < 140 else S.BAD)
        else:
            p_txt, p_col = "--", S.MUTED
        for cx, val, vc in (
            (col_k, str(kills), rc),
            (col_a, str(ast), S.DIM),
            (col_d, str(deaths), S.DIM),
            (col_dmg, str(dmg) if dmg > 0 else "-", S.CYAN if dmg > 0 else S.MUTED),
            (col_ping, p_txt, p_col),
        ):
            vs = rf.render(val, True, vc)
            surface.blit(vs, (cx - vs.get_width(), y + 3))
        y += row_h

    fy = panel.bottom - foot_h
    pygame.draw.line(surface, (44, 50, 60), (lx, fy), (rx, fy), 1)
    if conn_summary:
        cs = S.mono_font(11).render(str(conn_summary)[:52], True, S.DIM)
        surface.blit(cs, (lx, fy + 10))
    wallet = profile_store.balance()
    wtxt = "WALLET  %s AB" % "{:,}".format(wallet)
    if last_payout and last_payout[0]:
        wtxt += "  (+%d)" % int(last_payout[0])
    ws = S.mono_font(11, "bold").render(wtxt, True, S.ACCENT)
    surface.blit(ws, (rx - ws.get_width(), fy + 10))
    hint = S.mono_font(11).render("RELEASE TAB TO CLOSE", True, S.MUTED)
    surface.blit(hint, (cxm - hint.get_width() // 2, fy + 30))
