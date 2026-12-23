"""Bomb Defusal Buy Menu ([B]), tactical round HUD, site beacons & sniper scope.

All visual chrome follows KRAPNET smoked-glass styling (``ui.multiplayer_style``)
with keyboard + mouse parity, cached 3D-projected weapon silhouettes, live
stat comparison, economy forecast, and zero per-frame surface/font allocations.
"""
import math
import pygame

from core.config import get_scaled_mouse
from engine.core import now_ms
from missions import arena as AR
from missions import defusal as DF
from missions import defusal_maps as DM
from net import protocol as P
from ui import multiplayer_style as S

_SCOPE_CACHE = {}
_DIM_CACHE = {}
_WPN_THUMB_CACHE = {}
_GEAR_ICON_CACHE = {}
_LAST_HOVER_ID = "os12"

_CAT_TITLES = {
    "PISTOL": "01 / SIDEARM",
    "CQB": "02 / CLOSE QUARTERS",
    "RIFLE": "03 / RIFLES & PRECISION",
    "HEAVY": "04 / MACHINE GUNS",
    "GEAR": "05 / ARMOR & UTILITY",
    "UTIL": "06 / TACTICAL THROWABLES  ([F] THROW)",
}
_WPN_RIG = {
    P.WPN_PISTOL: "pistol",
    P.WPN_SUPP_PISTOL: "suppressed_pistol",
    P.WPN_K9: "k9_smg",
    P.WPN_SHOTGUN: "shotgun",
    P.WPN_KG74U: "kg74u",
    P.WPN_OS12: "os12",
    P.WPN_AKM: "akm",
    P.WPN_SNIPER: "sniper",
    P.WPN_LMG: "lmg",
    P.WPN_TACTICAL_LMG: "tactical_lmg",
}
_WPN_TAGS = {
    P.WPN_PISTOL: ("9MM", "SIDEARM"),
    P.WPN_SUPP_PISTOL: ("9MM-S", "SILENCED"),
    P.WPN_K9: ("9MM-S", "HOLO CQB"),
    P.WPN_SHOTGUN: ("12GA", "PUMP BREACH"),
    P.WPN_KG74U: ("5.45", "CARBINE"),
    P.WPN_OS12: ("5.56-S", "SUPPRESSED"),
    P.WPN_AKM: ("7.62", "1-TAP HEAD"),
    P.WPN_SNIPER: ("7.62R", "SCOPED 2.5x"),
    P.WPN_LMG: ("5.56", "100-RD BELT"),
    P.WPN_TACTICAL_LMG: ("5.56+", "REFLEX ELITE"),
}


def _dim_surface(size, alpha=184):
    key = (size[0], size[1], int(alpha))
    surf = _DIM_CACHE.get(key)
    if surf is None:
        if len(_DIM_CACHE) > 8:
            _DIM_CACHE.clear()
        surf = pygame.Surface(size, pygame.SRCALPHA)
        surf.fill((4, 6, 10, int(alpha)))
        _DIM_CACHE[key] = surf
    return surf


def _shade_rgb(rgb, k, muted=False):
    r, g, b = rgb[0], rgb[1], rgb[2]
    if muted:
        lum = int((r * 0.30 + g * 0.59 + b * 0.11) * 0.58)
        return (lum, lum, min(255, lum + 6))
    return (
        max(0, min(255, int(r * k))),
        max(0, min(255, int(g * k))),
        max(0, min(255, int(b * k))),
    )


def _weapon_thumb(wpn_id, w, h, *, muted=False):
    """Cached orthographic side-profile render straight from the 3D weapon mesh."""
    key = (int(wpn_id), int(w), int(h), bool(muted))
    hit = _WPN_THUMB_CACHE.get(key)
    if hit is not None:
        return hit

    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    rig = _WPN_RIG.get(int(wpn_id), "pistol")
    drawn = False
    try:
        from ui import mp3d
        mesh, _mz = mp3d.gun(rig)
        if mesh is not None and mesh.verts and mesh.faces:
            # Gun space: +z muzzle right, +y up, +x toward viewer
            zs = [v[2] for v in mesh.verts]
            ys = [v[1] for v in mesh.verts]
            z0, z1 = min(zs), max(zs)
            y0, y1 = min(ys), max(ys)
            span_z = max(1e-4, z1 - z0)
            span_y = max(1e-4, y1 - y0)
            pad = max(3, min(w, h) // 10)
            sc = min((w - pad * 2) / span_z, (h - pad * 2) / span_y)
            cz = 0.5 * (z0 + z1)
            cy = 0.5 * (y0 + y1)
            cx_s, cy_s = w * 0.5, h * 0.5

            # Painter-sort ascending along +x (right side of gun faces viewer)
            order = []
            verts = mesh.verts
            for f in mesh.faces:
                idx = f[0]
                if len(idx) < 3:
                    continue
                ax = sum(verts[i][0] for i in idx) / len(idx)
                order.append((ax, idx, f[1], bool(f[4]) if len(f) > 4 else False))
            order.sort(key=lambda e: e[0])

            for _ax, idx, col, em in order:
                p0, p1, p2 = verts[idx[0]], verts[idx[1]], verts[idx[2]]
                e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
                e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
                nx = e1[1] * e2[2] - e1[2] * e2[1]
                ny = e1[2] * e2[0] - e1[0] * e2[2]
                nz = e1[0] * e2[1] - e1[1] * e2[0]
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                # Studio upper-left-front directional key light for crisp metallic contrast
                nd = abs((nx * 0.52 + ny * 0.72 - nz * 0.28) / nl)
                shade = 1.25 if em else (0.72 + 0.62 * nd)
                fc = _shade_rgb(col, shade, muted=muted)
                pts = [(int(round(cx_s + (verts[i][2] - cz) * sc)),
                        int(round(cy_s - (verts[i][1] - cy) * sc))) for i in idx]
                pygame.draw.polygon(surf, fc, pts)
            drawn = True
    except Exception:
        drawn = False

    if not drawn:
        # Clean procedural fallback silhouette
        col = (90, 96, 106) if muted else (178, 188, 198)
        pygame.draw.rect(surf, col, (w // 6, h // 2 - 4, w * 2 // 3, 8))
        pygame.draw.rect(surf, col, (w // 4, h // 2 + 2, 10, h // 4))

    _WPN_THUMB_CACHE[key] = surf
    return surf


def _gear_icon(item_id, w, h, *, muted=False):
    """Cached tactical vector icon for Kevlar Vest, Vest + Helmet, & Defuse Kit."""
    key = (str(item_id), int(w), int(h), bool(muted))
    hit = _GEAR_ICON_CACHE.get(key)
    if hit is not None:
        return hit
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx, cy = w // 2, h // 2
    s = min(w, h)
    c_body = (82, 90, 102) if muted else (112, 148, 184)
    c_hi = (108, 116, 128) if muted else (172, 210, 242)
    c_dark = (38, 42, 48) if muted else (34, 48, 66)
    c_acc = (104, 108, 114) if muted else S.ACCENT

    if item_id in ("kevlar", "helmet"):
        # Ballistic plate carrier vest
        vw = int(s * 0.56)
        vh = int(s * 0.68)
        vx = cx - vw // 2 if item_id == "kevlar" else cx - int(vw * 0.78)
        vy = cy - vh // 2 + int(s * 0.04)
        pts = [
            (vx + int(vw * 0.16), vy),
            (vx + int(vw * 0.34), vy),
            (vx + int(vw * 0.40), vy + int(vh * 0.22)),
            (vx + int(vw * 0.60), vy + int(vh * 0.22)),
            (vx + int(vw * 0.66), vy),
            (vx + int(vw * 0.84), vy),
            (vx + vw, vy + int(vh * 0.30)),
            (vx + int(vw * 0.94), vy + vh),
            (vx + int(vw * 0.06), vy + vh),
            (vx, vy + int(vh * 0.30)),
        ]
        pygame.draw.polygon(surf, c_body, pts)
        pygame.draw.polygon(surf, c_hi, pts, max(1, s // 26))
        # Center ceramic SAPI plate & MOLLE bars
        pr = pygame.Rect(vx + int(vw * 0.24), vy + int(vh * 0.32), int(vw * 0.52), int(vh * 0.46))
        pygame.draw.rect(surf, c_dark, pr)
        pygame.draw.rect(surf, c_hi, pr, 1)
        for i in range(3):
            ly = pr.y + int(pr.h * (0.28 + i * 0.24))
            pygame.draw.line(surf, c_body, (pr.x + 3, ly), (pr.right - 4, ly), max(1, s // 30))

        if item_id == "helmet":
            # Ballistic MICH/Altyn helmet beside vest
            hr = int(s * 0.26)
            hx, hy = cx + int(s * 0.22), cy + int(s * 0.04)
            pygame.draw.arc(surf, c_hi, (hx - hr, hy - hr, hr * 2, hr * 2), 0.0, math.pi, max(2, hr // 2))
            pygame.draw.polygon(surf, c_body, [
                (hx - hr, hy + 1), (hx - hr + 2, hy - int(hr * 0.65)),
                (hx, hy - hr), (hx + hr - 2, hy - int(hr * 0.65)),
                (hx + hr, hy + 1), (hx + int(hr * 0.72), hy + int(hr * 0.32)),
                (hx - int(hr * 0.72), hy + int(hr * 0.32)),
            ])
            pygame.draw.polygon(surf, c_hi, [
                (hx - hr, hy + 1), (hx - hr + 2, hy - int(hr * 0.65)),
                (hx, hy - hr), (hx + hr - 2, hy - int(hr * 0.65)),
                (hx + hr, hy + 1),
            ], max(1, s // 28))
            # NVG shroud & chin strap accent
            pygame.draw.rect(surf, c_acc, (hx - max(2, hr // 5), hy - int(hr * 0.62), max(4, hr * 2 // 5), max(3, hr // 3)))
    elif item_id == "smoke":
        # Cylindrical RGD-S smoke canister with lever & grey band
        cw, ch = max(10, int(s * 0.34)), max(16, int(s * 0.68))
        cr = pygame.Rect(cx - cw // 2, cy - ch // 2 + 2, cw, ch)
        pygame.draw.rect(surf, (96, 108, 102) if not muted else (68, 72, 76), cr, border_radius=2)
        pygame.draw.rect(surf, c_hi, cr, 1, border_radius=2)
        pygame.draw.rect(surf, S.CYAN if not muted else (90, 96, 100), (cr.x + 1, cr.centery - 3, cr.w - 2, 6))
        pygame.draw.rect(surf, c_acc, (cx - 4, cr.y - 4, 8, 5))
    elif item_id == "molotov":
        # Glass bottle + burning cloth wick
        bw, bh = max(10, int(s * 0.36)), max(14, int(s * 0.48))
        br = pygame.Rect(cx - bw // 2, cy - bh // 2 + 6, bw, bh)
        pygame.draw.rect(surf, (132, 88, 38) if not muted else (74, 70, 66), br, border_radius=3)
        pygame.draw.rect(surf, c_acc, br, 1, border_radius=3)
        pygame.draw.rect(surf, (164, 120, 60) if not muted else (86, 82, 78), (cx - 3, br.y - 8, 6, 9))
        if not muted:
            pygame.draw.circle(surf, (255, 196, 76), (cx, br.y - 11), 4)
            pygame.draw.circle(surf, S.BAD, (cx + 1, br.y - 13), 2)
    elif item_id == "flash":
        # Stun grenade canister with vented band & bright chevron
        cw, ch = max(10, int(s * 0.34)), max(16, int(s * 0.64))
        cr = pygame.Rect(cx - cw // 2, cy - ch // 2 + 2, cw, ch)
        pygame.draw.rect(surf, (124, 134, 148) if not muted else (72, 76, 82), cr, border_radius=2)
        pygame.draw.rect(surf, (240, 246, 255) if not muted else c_hi, cr, 1, border_radius=2)
        pygame.draw.rect(surf, S.ACCENT if not muted else (96, 96, 96), (cr.x + 1, cr.y + 4, cr.w - 2, 4))
        pygame.draw.circle(surf, (255, 248, 210) if not muted else (106, 108, 112), (cx, cr.centery + 2), 3)
    else:
        # Tactical Defuse Kit: insulated wire-snips + jumper lead
        sc = max(1, s // 14)
        c_steel = (106, 112, 118) if muted else (196, 208, 220)
        c_grip = (96, 98, 102) if muted else S.CYAN
        # Insulated handles
        pygame.draw.line(surf, c_grip, (cx - int(s * 0.30), cy + int(s * 0.30)),
                         (cx - int(s * 0.04), cy + int(s * 0.02)), max(3, sc + 1))
        pygame.draw.line(surf, c_acc, (cx + int(s * 0.28), cy + int(s * 0.30)),
                         (cx + int(s * 0.04), cy + int(s * 0.02)), max(3, sc + 1))
        # Steel cutter jaws
        pygame.draw.line(surf, c_steel, (cx - int(s * 0.04), cy + int(s * 0.02)),
                         (cx + int(s * 0.14), cy - int(s * 0.30)), max(2, sc))
        pygame.draw.line(surf, c_steel, (cx + int(s * 0.04), cy + int(s * 0.02)),
                         (cx - int(s * 0.14), cy - int(s * 0.30)), max(2, sc))
        # Center pivot rivet
        pygame.draw.circle(surf, c_dark, (cx, cy + int(s * 0.02)), max(3, sc + 1))
        pygame.draw.circle(surf, c_steel, (cx, cy + int(s * 0.02)), max(2, sc), 1)
        # Cut wire spark detail
        if not muted:
            pygame.draw.line(surf, S.BAD, (cx - int(s * 0.22), cy - int(s * 0.22)),
                             (cx - int(s * 0.08), cy - int(s * 0.22)), 2)
            pygame.draw.line(surf, S.BAD, (cx + int(s * 0.08), cy - int(s * 0.22)),
                             (cx + int(s * 0.22), cy - int(s * 0.22)), 2)

    _GEAR_ICON_CACHE[key] = surf
    return surf


def _plant_step_label(u):
    if u < 0.14:
        return "POSITIONING SZ-84 CASE..."
    if u < 0.28:
        return "UNLATCHING & OPENING LID..."
    if u < 0.68:
        code = "4471742"
        entered = min(len(code), int(((u - 0.28) / 0.40) * (len(code) + 1)))
        disp = code[:entered] + "_" * (len(code) - entered)
        return "ARMING CODE  [ %s ]" % disp
    if u < 0.80:
        return "THROWING DETONATOR SWITCH..."
    return "SETTING ARMED CHARGE ON SITE..."


def _defuse_step_label(u, has_kit):
    if has_kit:
        if u < 0.14:
            return "DEPLOYING DEFUSE KIT..."
        if u < 0.42:
            return "SNIPPING COPPER DETONATOR LEAD..."
        if u < 0.68:
            return "ZEROING BRIDGE DIAL..."
        if u < 0.86:
            return "SWITCHING DETONATOR TO SAFE..."
        return "CHARGE NEUTRALIZED"
    if u < 0.12:
        return "BRACING SZ-84 CASE..."
    if u < 0.36:
        return "ENTERING OVERRIDE SEQUENCE..."
    if u < 0.56:
        return "TUNING BRIDGE DIAL..."
    if u < 0.72:
        return "SECURING ARMING TOGGLE..."
    if u < 0.88:
        return "PULLING DETONATOR LEAD..."
    return "CHARGE NEUTRALIZED"


def draw_defusal_hud(surface, defusal, local_id, local_team, local_pos,
                     map_rows, *, local_dead=False, spectate_name=None,
                     buy_open=False, buy_can=False, local_armour=0):
    """Draw Bomb Defusal top score/timer/alive strip, cash/gear badge, prompts & bars."""
    if not defusal:
        return
    sw, sh = surface.get_size()
    rs = defusal.get("rs") or {}
    alive = defusal.get("alive") or {}
    atk_team = int(defusal.get("atk", 1))
    dfn_team = 0 if atk_team == 1 else 1
    phase = defusal.get("phase", "live")
    r_num = int(defusal.get("r", 1))
    win_r = int(defusal.get("win_r", DF.WIN_ROUNDS))
    clk = int(defusal.get("clk", 0))
    bs = defusal.get("bs", "")
    secs = max(0, clk // 60)

    # ── Top Center Tactical Scoreboard Strip ──
    strip_w = 444
    strip_h = 48
    sx = sw // 2 - strip_w // 2
    sy = 8
    S.glass_panel(surface, pygame.Rect(sx, sy, strip_w, strip_h), alpha=216,
                  rgb=(9, 12, 16), top_bar=S.ACCENT if bs != "planted" else S.BAD)

    dfn_score = int(rs.get(str(dfn_team), 0))
    atk_score = int(rs.get(str(atk_team), 0))
    dfn_alive = int(alive.get(str(dfn_team), 0))
    atk_alive = int(alive.get(str(atk_team), 0))
    dfn_name = "%s (DEF)" % AR.TEAM_NAMES.get(dfn_team, "DEF")
    atk_name = "%s (ATK)" % AR.TEAM_NAMES.get(atk_team, "ATK")

    f_sm = S.mono_font(11, "bold")
    f_md = S.mono_font(12, "bold")
    f_lg = S.display_font(26)

    # Defender side (left)
    surface.blit(f_sm.render(dfn_name, True, S.BLUE), (sx + 12, sy + 6))
    for i in range(4):
        col = S.BLUE if i < dfn_alive else (34, 42, 54)
        pygame.draw.rect(surface, col, (sx + 12 + i * 14, sy + 24, 10, 14))
    ds = f_lg.render(str(dfn_score), True, S.TEXT)
    surface.blit(ds, (sx + 132 - ds.get_width() // 2, sy + 9))

    # Attacker side (right)
    an_s = f_sm.render(atk_name, True, S.ACCENT)
    surface.blit(an_s, (sx + strip_w - 12 - an_s.get_width(), sy + 6))
    for i in range(4):
        col = S.ACCENT if i < atk_alive else (46, 38, 28)
        pygame.draw.rect(surface, col, (sx + strip_w - 22 - i * 14, sy + 24, 10, 14))
    as_s = f_lg.render(str(atk_score), True, S.TEXT)
    surface.blit(as_s, (sx + strip_w - 132 - as_s.get_width() // 2, sy + 9))

    # Center Clock / Bomb Fuse Box
    cbox = pygame.Rect(sw // 2 - 64, sy + 4, 128, strip_h - 8)
    if bs == "planted":
        pulse = 0.5 + 0.5 * math.sin(now_ms() * 0.012)
        bg = (int(56 + 44 * pulse), 16, 16)
        pygame.draw.rect(surface, bg, cbox)
        pygame.draw.rect(surface, S.BAD, cbox, 1)
        site_lbl = f_sm.render("BOMB PLANTED", True, S.BAD)
        surface.blit(site_lbl, (cbox.centerx - site_lbl.get_width() // 2, cbox.y + 3))
        f_txt = f_md.render("%02d.%ds" % (secs, (clk % 60) * 10 // 60), True, (255, 224, 210))
        surface.blit(f_txt, (cbox.centerx - f_txt.get_width() // 2, cbox.y + 19))
    else:
        pygame.draw.rect(surface, (14, 18, 24), cbox)
        pygame.draw.rect(surface, S.ACCENT if phase == "freeze" else (52, 58, 68), cbox, 1)
        tag = ("FREEZE TIME" if phase == "freeze" else
               "PISTOL R%d" % r_num if defusal.get("pistol") else
               "R%d / FT%d" % (r_num, win_r))
        ts = f_sm.render(tag, True, S.ACCENT if phase == "freeze" else S.DIM)
        surface.blit(ts, (cbox.centerx - ts.get_width() // 2, cbox.y + 3))
        t_col = S.BAD if (phase == "live" and secs <= 20) else S.TEXT
        ct = f_md.render("%d:%02d" % (secs // 60, secs % 60), True, t_col)
        surface.blit(ct, (cbox.centerx - ct.get_width() // 2, cbox.y + 19))

    # ── Bottom-Left Economy & Defusal Gear Strip ──
    cash_map = defusal.get("cash") or {}
    my_cash = int(cash_map.get(str(local_id), DF.START_CASH))
    has_helm = int(local_id) in (defusal.get("helm") or ())
    has_kit = int(local_id) in (defusal.get("kit") or ())
    is_carrier = (bs == "carried" and int(defusal.get("bc", -1)) == int(local_id))

    # Compact 228x28 bar directly above the 228px HP card (was 480px at sh-216).
    eco_r = pygame.Rect(20, sh - 108, 228, 28)
    S.glass_panel(surface, eco_r, alpha=196, rgb=(8, 12, 16),
                  left_bar=S.GREEN if buy_can else S.ACCENT)
    c_surf = S.mono_font(14, "bold").render("$%s" % "{:,}".format(my_cash), True, S.GREEN)
    surface.blit(c_surf, (eco_r.x + 10, eco_r.y + 5))

    tags = []
    if is_carrier:
        tags.append(("C4", S.BAD))
    if has_kit:
        tags.append(("KIT", S.CYAN))
    if has_helm:
        tags.append(("HELM", S.BLUE))
    tx = eco_r.right - 8
    if buy_can and not local_dead and not buy_open:
        hint = f_sm.render("[B] BUY", True, S.ACCENT)
        tx -= hint.get_width()
        surface.blit(hint, (tx, eco_r.y + 7))
        tx -= 8
    for t_txt, t_col in tags:
        ts = f_sm.render(t_txt, True, t_col)
        if tx - ts.get_width() < eco_r.x + c_surf.get_width() + 16:
            break
        tx -= ts.get_width()
        surface.blit(ts, (tx, eco_r.y + 7))
        tx -= 7

    # ── Context Prompt & Phase-Synced Plant/Defuse Progress Bar ──
    act_p = int(defusal.get("act_p", -1))
    act_k = defusal.get("act_k", "")
    act_u = max(0.0, min(1.0, float(defusal.get("act_u", 0.0))))
    if act_p == int(local_id) and act_k in ("plant", "defuse"):
        bw, bh = 356, 46
        br = pygame.Rect(sw // 2 - bw // 2, sh // 2 + 88, bw, bh)
        col = S.BAD if act_k == "plant" else S.CYAN
        total_s = 3.5 if (act_k == "plant" or has_kit) else 6.0
        rem_s = max(0.0, total_s * (1.0 - act_u))
        S.glass_panel(surface, br, alpha=228, rgb=(10, 12, 16), left_bar=col,
                      brackets=True, bracket_col=col, bracket_sz=6)
        step_txt = (_plant_step_label(act_u) if act_k == "plant"
                    else _defuse_step_label(act_u, has_kit))
        ts = f_sm.render(step_txt, True, col)
        rs_txt = f_sm.render("%.1fs" % rem_s, True, S.TEXT)
        surface.blit(ts, (br.x + 12, br.y + 7))
        surface.blit(rs_txt, (br.right - rs_txt.get_width() - 12, br.y + 7))
        bar = pygame.Rect(br.x + 12, br.y + 26, bw - 24, 10)
        pygame.draw.rect(surface, (24, 28, 34), bar)
        fill_w = max(0, min(bar.w, int(bar.w * act_u)))
        pygame.draw.rect(surface, col, (bar.x, bar.y, fill_w, bar.h))
        # Subtle phase tick notches along the progress bar
        ticks = (0.14, 0.28, 0.68, 0.80) if act_k == "plant" else (
            (0.14, 0.42, 0.68, 0.86) if has_kit else (0.12, 0.36, 0.56, 0.72, 0.88))
        for tk in ticks:
            tx = bar.x + int(bar.w * tk)
            pygame.draw.line(surface, (10, 12, 16), (tx, bar.y), (tx, bar.bottom - 1), 1)
        pygame.draw.rect(surface, (62, 70, 82), bar, 1)
    elif not local_dead and phase == "live" and not buy_open:
        prompt = None
        if is_carrier and local_pos is not None:
            site = DM.site_at(map_rows, local_pos[0], local_pos[1])
            if site is not None:
                prompt = ("HOLD [E] TO PLANT SZ-84  (SITE %s)" % site, S.BAD)
        elif bs == "planted" and local_team == dfn_team and local_pos is not None:
            bx_px, by_px = float(defusal.get("bx", 0.0)), float(defusal.get("by", 0.0))
            if math.hypot(local_pos[0] - bx_px, local_pos[1] - by_px) <= DF.BOMB_DEFUSE_RADIUS:
                prompt = ("HOLD [E] TO DEFUSE SZ-84%s" % (" (3.5s KIT)" if has_kit else " (6.0s)"),
                          S.CYAN)
        if prompt is not None:
            ptxt, pcol = prompt
            ps = f_md.render(ptxt, True, pcol)
            pr = pygame.Rect(sw // 2 - ps.get_width() // 2 - 14, sh // 2 + 88,
                             ps.get_width() + 28, 28)
            S.glass_panel(surface, pr, alpha=216, rgb=(10, 12, 16), left_bar=pcol)
            surface.blit(ps, (pr.x + 14, pr.y + 6))

    # ── Spectator Banner when dead ──
    if local_dead and phase in ("live", "freeze"):
        sr = pygame.Rect(sw // 2 - 210, sh - 96, 420, 44)
        S.glass_panel(surface, sr, alpha=218, rgb=(10, 12, 16), left_bar=S.ACCENT)
        who = (spectate_name or "TEAMMATE").upper()
        l1 = f_md.render("ELIMINATED  //  SPECTATING %s" % who, True, S.ACCENT)
        l2 = f_sm.render("LMB / RMB SWITCH CAMERA   ·   NEXT ROUND ON COMPLETION", True, S.DIM)
        surface.blit(l1, (sr.centerx - l1.get_width() // 2, sr.y + 6))
        surface.blit(l2, (sr.centerx - l2.get_width() // 2, sr.y + 24))

    # ── Freeze Time / Round-End Banner ──
    if phase == "freeze" and not buy_open:
        br = pygame.Rect(sw // 2 - 210, 66, 420, 42)
        S.glass_panel(surface, br, alpha=208, rgb=(12, 16, 22), left_bar=S.ACCENT)
        hdr = ("PISTOL ROUND %d  ·  FREEZE TIME" % r_num if defusal.get("pistol")
               else "ROUND %d  ·  BUY PHASE" % r_num)
        role = "ATTACK: PLANT AT SITE A OR B" if local_team == atk_team else "DEFEND: GUARD SITE A & SITE B"
        h_s = f_md.render(hdr, True, S.ACCENT)
        r_s = f_sm.render("%s   ·   PRESS [B] TO BUY" % role, True, S.TEXT)
        surface.blit(h_s, (br.centerx - h_s.get_width() // 2, br.y + 5))
        surface.blit(r_s, (br.centerx - r_s.get_width() // 2, br.y + 23))
    elif phase == "round_end":
        bnr = defusal.get("bnr") or "ROUND OVER"
        sub = defusal.get("sub") or ""
        wt = int(defusal.get("wt", -1))
        col = S.DIM if wt < 0 else (S.GREEN if wt == local_team else S.BAD)
        br = pygame.Rect(sw // 2 - 230, 74, 460, 64)
        S.glass_panel(surface, br, alpha=228, rgb=(10, 12, 16), left_bar=col,
                      brackets=True, bracket_col=col, bracket_sz=8)
        S.display_text(surface, br.centerx, br.y + 6, bnr, 26, col, align="center")
        sub_s = f_sm.render(sub, True, S.TEXT)
        surface.blit(sub_s, (br.centerx - sub_s.get_width() // 2, br.y + 42))


def draw_world_site_markers(surface, project_fn, map_rows, defusal, local_team):
    """Draw world-projected A / B site diamonds and attacker dropped-bomb marker."""
    if not defusal or project_fn is None:
        return
    f_b = S.mono_font(12, "bold")
    bs = defusal.get("bs", "")
    centers = DM.site_centers(map_rows)
    for name, (cx_px, cy_px) in centers.items():
        sc = project_fn((cx_px * AR.K_3D, 1.85, -cy_px * AR.K_3D))
        if sc is None:
            continue
        sx, sy = int(sc[0]), int(sc[1])
        col = S.ACCENT if name == "A" else S.CYAN
        pts = [(sx, sy - 12), (sx + 12, sy), (sx, sy + 12), (sx - 12, sy)]
        pygame.draw.polygon(surface, (10, 12, 16), pts)
        pygame.draw.polygon(surface, col, pts, 2)
        t = f_b.render(name, True, col)
        surface.blit(t, (sx - t.get_width() // 2, sy - t.get_height() // 2))

    # Never reveal which site the planted bomb is on via through-wall markers.
    atk_team = int(defusal.get("atk", 1))
    if bs == "dropped" and local_team == atk_team:
        bx = float(defusal.get("bx", 0.0)) * AR.K_3D
        bz = -float(defusal.get("by", 0.0)) * AR.K_3D
        sc = project_fn((bx, 0.72, bz))
        if sc is not None:
            sx, sy = int(sc[0]), int(sc[1])
            col = S.ACCENT
            ts = S.mono_font(10, "bold").render("BOMB DROPPED", True, col)
            r = pygame.Rect(sx - ts.get_width() // 2 - 6, sy - 22, ts.get_width() + 12, 18)
            S.glass_panel(surface, r, alpha=208, rgb=(12, 10, 10), left_bar=col)
            surface.blit(ts, (r.x + 6, r.y + 3))


# ── Armory stat helpers for Live Tactical Inspector ────────────────────────

def _weapon_stat_rows(wpn_id):
    """Derive 5 normalized tactical stat bars directly from ``arena.WEAPONS``."""
    ws = AR.weapon_stats(wpn_id)
    pellets = int(ws.get("pellets", 1))
    dmg = int(ws["damage"])
    eff_dmg = dmg * pellets
    dmg_norm = min(1.0, (eff_dmg / 96.0) if pellets > 1 else (dmg / 68.0))
    dmg_txt = "%dx%d" % (dmg, pellets) if pellets > 1 else "%d" % dmg

    cd = max(1, int(ws["cooldown"]))
    rpm = int(round(3600.0 / cd))
    rpm_norm = min(1.0, rpm / 620.0)
    rpm_txt = "%d RPM" % rpm

    spread = float(ws["spread"])
    acc_norm = max(0.12, min(1.0, 1.0 - (spread - 0.30) / 6.6))
    acc_txt = "%.1f°" % spread

    rng_m = float(ws["range"]) * AR.K_3D
    rng_norm = min(1.0, rng_m / 45.0)
    rng_txt = "%dm" % int(round(rng_m))

    mob = float(ws.get("move_mul", 1.0))
    mob_norm = max(0.15, min(1.0, (mob - 0.65) / 0.35))
    mob_txt = "%d%%" % int(round(mob * 100))

    return (
        ("DAMAGE", dmg_norm, dmg_txt),
        ("FIRE RATE", rpm_norm, rpm_txt),
        ("PRECISION", acc_norm, acc_txt),
        ("RANGE", rng_norm, rng_txt),
        ("MOBILITY", mob_norm, mob_txt),
    )


def _draw_blueprint_grid(surface, rect, accent_col):
    pygame.draw.rect(surface, (11, 15, 20), rect)
    step = 18
    for gx in range(rect.x + step, rect.right, step):
        pygame.draw.line(surface, (20, 26, 34), (gx, rect.y + 1), (gx, rect.bottom - 2), 1)
    for gy in range(rect.y + step, rect.bottom, step):
        pygame.draw.line(surface, (20, 26, 34), (rect.x + 1, gy), (rect.right - 2, gy), 1)
    pygame.draw.rect(surface, (44, 54, 66), rect, 1)
    # Corner reticle ticks
    t = 6
    x0, y0, x1, y1 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
    for a, b in (
        ((x0, y0), (x0 + t, y0)), ((x0, y0), (x0, y0 + t)),
        ((x1, y0), (x1 - t, y0)), ((x1, y0), (x1, y0 + t)),
        ((x0, y1), (x0 + t, y1)), ((x0, y1), (x0, y1 - t)),
        ((x1, y1), (x1 - t, y1)), ((x1, y1), (x1, y1 - t)),
    ):
        pygame.draw.line(surface, accent_col, a, b, 1)


def _draw_inspector(surface, rect, item, *, my_cash, price, is_owned, side_ok,
                    can_buy, owned_set, cur_primary, cur_secondary,
                    local_armour, has_helm, has_kit, is_carrier):
    """Draw the right-hand Tactical Dossier Inspector + Active Loadout bay."""
    f_cat = S.mono_font(10, "bold")
    f_name = S.mono_font(14, "bold")
    f_sm = S.mono_font(10)
    f_smb = S.mono_font(10, "bold")
    f_val = S.mono_font(11, "bold")

    # ── Top Card: Live Inspected Item Dossier ──
    insp_h = max(264, rect.h - 168)
    insp_r = pygame.Rect(rect.x, rect.y, rect.w, insp_h)
    afford = (my_cash >= price) and can_buy and side_ok and (not is_owned)
    acc = S.GREEN if is_owned else (S.ACCENT if afford else (S.CYAN if side_ok else S.MUTED))
    S.glass_panel(surface, insp_r, alpha=216, rgb=(11, 15, 20), top_bar=acc)

    surface.blit(f_cat.render("DOSSIER // %s" % item["cat"], True, acc), (insp_r.x + 12, insp_r.y + 8))
    surface.blit(f_name.render(item["name"], True, S.TEXT), (insp_r.x + 12, insp_r.y + 22))
    if is_owned:
        st_lbl, st_col = "EQUIPPED", S.GREEN
    elif not side_ok:
        st_lbl, st_col = "DEF ONLY", S.MUTED
    else:
        st_lbl = "$%s" % "{:,}".format(price)
        st_col = S.ACCENT if afford else S.BAD
    sts = f_name.render(st_lbl, True, st_col)
    surface.blit(sts, (insp_r.right - sts.get_width() - 12, insp_r.y + 20))

    # Blueprint Preview Viewport (inset thumb vertically between top/bottom captions)
    vp = pygame.Rect(insp_r.x + 12, insp_r.y + 44, insp_r.w - 24, 100)
    _draw_blueprint_grid(surface, vp, acc)
    if item["kind"] == "weapon":
        wpn = int(item["wpn"])
        thumb = _weapon_thumb(wpn, vp.w - 24, vp.h - 42, muted=False)
        surface.blit(thumb, (vp.centerx - thumb.get_width() // 2,
                             vp.y + 21 + (vp.h - 42 - thumb.get_height()) // 2))
        cal, role_t = _WPN_TAGS.get(wpn, ("", ""))
        bounty = DF.KILL_REWARDS.get(wpn, 300)
        if cal:
            surface.blit(f_smb.render("%s · %s" % (cal, role_t), True, S.DIM), (vp.x + 7, vp.y + 5))
        b_col = S.GREEN if bounty >= 600 else (S.DIM if bounty >= 300 else S.ACCENT)
        bs_s = f_smb.render("+$%d/KILL" % bounty, True, b_col)
        surface.blit(bs_s, (vp.right - bs_s.get_width() - 7, vp.y + 5))
        ws = AR.weapon_stats(wpn)
        res_s = "INF" if ws["reserve"] < 0 else str(ws["reserve"])
        cap_s = "%d / %s RDS   ·   %.1fs RLD" % (ws["mag"], res_s, ws["reload"] / 60.0)
        surface.blit(f_sm.render(cap_s, True, S.DIM), (vp.x + 7, vp.bottom - 16))
    else:
        icon = _gear_icon(item["id"], 88, 76, muted=not side_ok)
        surface.blit(icon, (vp.centerx - icon.get_width() // 2, vp.centery - icon.get_height() // 2))
        surface.blit(f_smb.render("TACTICAL ISSUE", True, S.DIM), (vp.x + 7, vp.y + 5))

    # Stat Bars or Gear Mechanical Specs
    sy = vp.bottom + 10
    if item["kind"] == "weapon":
        wpn = int(item["wpn"])
        cmp_wpn = cur_primary if item["slot"] == "primary" else cur_secondary
        rows = _weapon_stat_rows(wpn)
        cmp_rows = _weapon_stat_rows(cmp_wpn) if (cmp_wpn is not None and cmp_wpn != wpn) else None
        bar_x = insp_r.x + 84
        bar_w = insp_r.w - 150
        for idx, (label, val, vtxt) in enumerate(rows):
            surface.blit(f_sm.render(label, True, S.DIM), (insp_r.x + 12, sy))
            br = pygame.Rect(bar_x, sy + 3, bar_w, 8)
            pygame.draw.rect(surface, (22, 28, 36), br)
            fw = int(bar_w * val)
            if cmp_rows is not None:
                cval = cmp_rows[idx][1]
                cw = int(bar_w * cval)
                if fw >= cw:
                    pygame.draw.rect(surface, (118, 134, 152), (br.x, br.y, cw, br.h))
                    if fw > cw:
                        pygame.draw.rect(surface, S.GREEN, (br.x + cw, br.y, fw - cw, br.h))
                else:
                    pygame.draw.rect(surface, (118, 134, 152), (br.x, br.y, fw, br.h))
                    pygame.draw.rect(surface, S.BAD, (br.x + fw, br.y, cw - fw, br.h))
            else:
                pygame.draw.rect(surface, acc, (br.x, br.y, fw, br.h))
            pygame.draw.rect(surface, (44, 52, 64), br, 1)
            vs = f_smb.render(vtxt, True, S.TEXT)
            surface.blit(vs, (insp_r.right - vs.get_width() - 12, sy))
            sy += 20

        # Replacement / special tactical footer line (pixel-fitted, never chopped mid-word)
        if not is_owned and cmp_wpn is not None and cmp_wpn != wpn and item["slot"] == "primary":
            old_nm = AR.weapon_stats(cmp_wpn)["name"]
            note = "REPLACES %s (DROPPED)" % old_nm
            ncol = S.ACCENT
        else:
            note = item["desc"]
            ncol = S.DIM
        max_nw = insp_r.w - 24
        if f_smb.size(note)[0] > max_nw:
            while len(note) > 4 and f_smb.size(note + "...")[0] > max_nw:
                note = note[:-1]
            note = note.rstrip() + "..."
        surface.blit(f_smb.render(note, True, ncol), (insp_r.x + 12, insp_r.bottom - 20))
    else:
        if item["id"] == "kevlar":
            lines = (
                ("BODY SOAK", "67% DAMAGE ABSORBED"),
                ("PROTECTION", "100 ARMOR INTEGRITY"),
                ("UPGRADE", "HELMET LATER FOR $%d" % DF.HELMET_UPGRADE_PRICE),
                ("CARRYOVER", "KEPT IF YOU SURVIVE"),
            )
        elif item["id"] == "helmet":
            lines = (
                ("BODY SOAK", "67% DAMAGE ABSORBED"),
                ("HEADSHOTS", "SOFTENED 1.45x -> 1.18x"),
                ("NOTE", "SNIPER STILL 1-TAPS HEAD"),
                ("DISCOUNT", "$%d IF ARMOR >= %d" % (DF.HELMET_UPGRADE_PRICE, DF.HELMET_UPGRADE_MIN_ARMOR)),
            )
        else:
            lines = (
                ("DEFUSE TIME", "6.0s  ->  3.5s"),
                ("TOOLING", "INSULATED WIRE-SNIPS"),
                ("SIDE LOCK", "GUARD DEFENDERS ONLY"),
                ("CARRYOVER", "KEPT IF YOU SURVIVE"),
            )
        for k_lbl, v_lbl in lines:
            surface.blit(f_sm.render(k_lbl, True, S.DIM), (insp_r.x + 12, sy))
            vs = f_smb.render(v_lbl, True, S.TEXT)
            surface.blit(vs, (insp_r.right - vs.get_width() - 12, sy))
            sy += 22

    # ── Bottom Card: Active Loadout Strip ──
    lo_r = pygame.Rect(rect.x, insp_r.bottom + 10, rect.w, rect.bottom - (insp_r.bottom + 10))
    S.glass_panel(surface, lo_r, alpha=212, rgb=(10, 14, 19), left_bar=S.CYAN)
    surface.blit(f_cat.render("ACTIVE LOADOUT", True, S.CYAN), (lo_r.x + 12, lo_r.y + 8))

    slots = [
        ("PRIMARY", AR.weapon_stats(cur_primary)["name"] if cur_primary is not None else "NONE",
         S.TEXT if cur_primary is not None else S.MUTED, cur_primary),
        ("SIDEARM", AR.weapon_stats(cur_secondary)["name"] if cur_secondary is not None else "PISTOL",
         S.TEXT, cur_secondary if cur_secondary is not None else P.WPN_PISTOL),
        ("ARMOR", ("VEST %d + HELM" % local_armour if has_helm else
                   ("KEVLAR %d" % local_armour if local_armour > 0 else "UNARMORED")),
         S.BLUE if local_armour > 0 else S.MUTED, None),
        ("UTILITY", ("SZ-84 CHARGE" if is_carrier else
                     ("DEFUSE KIT (3.5s)" if has_kit else "STANDARD ISSUE")),
         S.BAD if is_carrier else (S.CYAN if has_kit else S.MUTED), None),
    ]
    ly = lo_r.y + 26
    slot_h = max(26, (lo_r.h - 34) // 4)
    for sl_lbl, sl_val, sl_col, w_id in slots:
        sr = pygame.Rect(lo_r.x + 10, ly, lo_r.w - 20, slot_h - 4)
        pygame.draw.rect(surface, (16, 21, 28), sr)
        pygame.draw.rect(surface, (36, 44, 56), sr, 1)
        surface.blit(f_sm.render(sl_lbl, True, S.DIM), (sr.x + 8, sr.centery - 6))
        if w_id is not None:
            mini = _weapon_thumb(w_id, 46, max(16, sr.h - 4), muted=False)
            surface.blit(mini, (sr.x + 68, sr.centery - mini.get_height() // 2))
        vs = f_val.render(sl_val, True, sl_col)
        surface.blit(vs, (sr.right - vs.get_width() - 8, sr.centery - vs.get_height() // 2))
        ly += slot_h


def draw_buy_menu(surface, defusal, local_id, local_team, local_carry,
                  local_armour, can_buy):
    """Draw the KRAPNET Tactical Armory Buy Menu and return ``{item_id: Rect, '_close': Rect}``."""
    global _LAST_HOVER_ID
    sw, sh = surface.get_size()
    surface.blit(_dim_surface((sw, sh), alpha=184), (0, 0))

    pw, ph = min(944, sw - 28), min(616, sh - 30)
    px, py = (sw - pw) // 2, (sh - ph) // 2
    panel = pygame.Rect(px, py, pw, ph)
    S.glass_panel(surface, panel, alpha=236, rgb=(9, 12, 16), left_bar=S.ACCENT,
                  top_bar=S.ACCENT, brackets=True, bracket_col=S.ACCENT, bracket_sz=10)

    df = defusal or {}
    cash_map = df.get("cash") or {}
    my_cash = int(cash_map.get(str(local_id), DF.START_CASH))
    atk_team = int(df.get("atk", 1))
    is_def = (local_team != atk_team)
    has_helm = int(local_id) in (df.get("helm") or ())
    has_kit = int(local_id) in (df.get("kit") or ())
    is_carrier = (df.get("bs") == "carried" and int(df.get("bc", -1)) == int(local_id))
    owned_list = list(local_carry or ())
    owned = set(owned_list)
    cur_primary = next((w for w in owned_list if w in DF.PRIMARY_WEAPONS), None)
    cur_secondary = next((w for w in owned_list if w in DF.SECONDARY_WEAPONS), P.WPN_PISTOL)

    r_num = int(df.get("r", 1))
    phase = df.get("phase", "live")
    clk_s = max(0, int(df.get("clk", 0)) // 60)

    # ── Top Header Bar ──
    S.display_text(surface, px + 20, py + 10, "KRAPNET // FIELD REQUISITION", 26, S.TEXT)
    role_txt = "GUARD DEFENSE" if is_def else "INSURGENT ATTACK"
    role_col = S.BLUE if is_def else S.ACCENT
    f_sm = S.mono_font(10)
    f_smb = S.mono_font(10, "bold")
    f_name = S.mono_font(12, "bold")
    f_key = S.mono_font(11, "bold")

    badge_r = pygame.Rect(px + 20, py + 43, 124, 17)
    pygame.draw.rect(surface, (18, 24, 32), badge_r)
    pygame.draw.rect(surface, role_col, badge_r, 1)
    bs_s = f_smb.render(role_txt, True, role_col)
    surface.blit(bs_s, (badge_r.centerx - bs_s.get_width() // 2, badge_r.y + 2))

    if phase == "freeze":
        win_txt = "FREEZE TIME  ·  %02ds REMAINING" % clk_s
    elif can_buy:
        win_txt = "BUY WINDOW OPEN  ·  ROUND %d%s" % (r_num, " (PISTOL)" if df.get("pistol") else "")
    else:
        win_txt = "BUY WINDOW CLOSED  ·  OPENS NEXT FREEZE TIME"
    surface.blit(f_smb.render(win_txt, True, S.ACCENT if can_buy else S.BAD),
                 (badge_r.right + 12, py + 45))

    # ── Build Column Geometry & Determine Hovered Item First (for Economy Preview) ──
    mouse = get_scaled_mouse()
    body_y = py + 72
    body_h = ph - 114
    insp_w = max(248, min(286, int(pw * 0.305)))
    grid_w = pw - 44 - insp_w
    col_gap = 12
    col_w = (grid_w - col_gap) // 2
    col1_x = px + 16
    col2_x = col1_x + col_w + col_gap
    insp_x = col2_x + col_w + 14

    left_cats = ("PISTOL", "CQB", "GEAR")
    right_cats = ("RIFLE", "HEAVY")
    util_tray_h = 66
    row_h = max(40, min(48, (body_h - util_tray_h - 94) // 6))

    rects = {}
    hovered_id = None

    def _effective_price(item):
        price = int(item["price"])
        if (item["id"] == "helmet"
                and local_armour >= DF.HELMET_UPGRADE_MIN_ARMOR
                and not has_helm):
            price = DF.HELMET_UPGRADE_PRICE
        return price

    def _item_status(item):
        price = _effective_price(item)
        side_ok = (item.get("side") != "def") or is_def
        util_inv = ((df.get("_util_inv") or {}).get(str(local_id), ())
                    if isinstance(df, dict) else ())
        is_owned = (
            (item["kind"] == "weapon" and item["wpn"] in owned)
            or (item["kind"] == "kit" and has_kit)
            or (item["kind"] == "util" and len(util_inv) >= AR.MAX_UTILITY_CARRY)
            or (item["id"] == "kevlar" and local_armour >= 100)
            or (item["id"] == "helmet" and local_armour >= 100 and has_helm)
        )
        afford = (my_cash >= price) and can_buy and side_ok and (not is_owned)
        return price, side_ok, is_owned, afford

    # Layout cards and capture hover before painting header economy preview
    card_specs = []
    for cats, cx in ((left_cats, col1_x), (right_cats, col2_x)):
        y = body_y
        for cat in cats:
            card_specs.append(("hdr", cat, cx, y))
            y += 17
            for item in DF.BUY_CATALOG:
                if item["cat"] != cat:
                    continue
                r = pygame.Rect(cx, y, col_w, row_h)
                rects[item["id"]] = r
                if r.collidepoint(mouse):
                    hovered_id = item["id"]
                card_specs.append(("item", item, r, None))
                y += row_h + 6
            y += 8

    # Bottom horizontal 3-card Tactical Utility Tray spanning both columns
    util_items = [it for it in DF.BUY_CATALOG if it["cat"] == "UTIL"]
    if util_items:
        uy = body_y + body_h - util_tray_h + 2
        card_specs.append(("hdr", "UTIL", col1_x, uy))
        uw = (grid_w - 8 * (len(util_items) - 1)) // len(util_items)
        for ui_i, u_it in enumerate(util_items):
            ur = pygame.Rect(col1_x + ui_i * (uw + 8), uy + 18, uw, util_tray_h - 20)
            rects[u_it["id"]] = ur
            if ur.collidepoint(mouse):
                hovered_id = u_it["id"]
            card_specs.append(("item", u_it, ur, None))

    if hovered_id is not None:
        _LAST_HOVER_ID = hovered_id
    insp_item = DF.BUY_BY_ID.get(_LAST_HOVER_ID) or DF.BUY_CATALOG[0]
    i_price, i_side_ok, i_owned, i_afford = _item_status(insp_item)

    # ── Top-Right Cash & Live Economy Forecast ──
    ls_map = df.get("ls") or {}
    my_streak = int(ls_map.get(str(local_team), 0)) if local_team in (0, 1) else 0
    next_loss = DF.loss_reward_for_streak(my_streak + 1)
    streak_tag = " (L%d)" % (min(4, my_streak + 1)) if my_streak > 0 else ""
    cash_s = S.display_font(28).render("$%s" % "{:,}".format(my_cash), True, S.GREEN)
    surface.blit(cash_s, (panel.right - 20 - cash_s.get_width(), py + 8))
    if hovered_id is not None and i_afford:
        rem = my_cash - i_price
        fc_txt = "AFTER BUY: $%s   ·   NEXT LOSS +$%s%s" % (
            "{:,}".format(rem), "{:,}".format(next_loss), streak_tag)
        fc_col = S.ACCENT
    else:
        fc_txt = "NEXT LOSS: +$%s%s   ·   WIN: +$%s" % (
            "{:,}".format(next_loss), streak_tag, "{:,}".format(DF.WIN_REWARD))
        fc_col = S.DIM
    fcs = f_smb.render(fc_txt, True, fc_col)
    surface.blit(fcs, (panel.right - 20 - fcs.get_width(), py + 45))
    pygame.draw.line(surface, (42, 50, 62), (px + 16, py + 65), (panel.right - 16, py + 65))

    # ── Render Armory Cards (Left 2 Columns) ──
    for kind, obj, arg2, arg3 in card_specs:
        if kind == "hdr":
            surface.blit(f_smb.render(_CAT_TITLES[obj], True, S.ACCENT), (arg2, arg3))
            continue
        item, r = obj, arg2
        price, side_ok, is_owned, afford = _item_status(item)
        hov = (item["id"] == hovered_id)
        sel = (item["id"] == insp_item["id"])

        bar_col = (S.GREEN if is_owned else
                   (S.ACCENT if (hov and afford) else
                    (S.CYAN if afford else (48, 52, 60))))
        rgb = (S.GLASS_SEL if (hov and afford) else
               (S.GLASS_HI if (hov or sel) else S.GLASS_RGB))
        S.glass_panel(surface, r, alpha=224 if hov else (204 if sel else 184),
                      rgb=rgb, left_bar=bar_col)
        if hov:
            pygame.draw.rect(surface, bar_col, r, 1)

        # Hotkey keycap
        kb = pygame.Rect(r.x + 8, r.y + (r.h - 22) // 2, 24, 22)
        pygame.draw.rect(surface, (16, 20, 26), kb)
        pygame.draw.rect(surface, bar_col, kb, 1)
        ks = f_key.render(item["hotkey"], True, S.TEXT if (afford or is_owned) else S.DIM)
        surface.blit(ks, (kb.centerx - ks.get_width() // 2, kb.centery - ks.get_height() // 2))

        # Mini 3D weapon silhouette / tactical gear icon
        thumb_box = pygame.Rect(kb.right + 6, r.y + 7, 66, r.h - 14)
        pygame.draw.rect(surface, (11, 15, 20), thumb_box)
        pygame.draw.rect(surface, (30, 38, 48), thumb_box, 1)
        muted = (not afford) and (not is_owned)
        if item["kind"] == "weapon":
            th = _weapon_thumb(item["wpn"], thumb_box.w - 4, thumb_box.h - 4, muted=muted)
        else:
            th = _gear_icon(item["id"], thumb_box.w - 6, thumb_box.h - 4, muted=muted)
        surface.blit(th, (thumb_box.centerx - th.get_width() // 2,
                          thumb_box.centery - th.get_height() // 2))

        # Name + concise role subtitle
        tx = thumb_box.right + 8
        name_col = S.GREEN if is_owned else (S.TEXT if afford else S.DIM)
        _nm = item["name"]
        try:
            _nm = S.kit.fit(_nm, 12, max(40, r.w - (tx - r.x) - (98 if is_owned else 60)), "bold")
        except Exception:
            pass
        surface.blit(f_name.render(_nm, True, name_col), (tx, r.y + 8))
        if item["kind"] == "weapon":
            cal, role_t = _WPN_TAGS.get(int(item["wpn"]), ("", ""))
            sub_t = "%s · %s" % (cal, role_t)
        elif item["id"] == "helmet" and local_armour >= DF.HELMET_UPGRADE_MIN_ARMOR and not has_helm:
            sub_t = "HELMET UPGRADE"
        elif item["id"] == "defuse_kit":
            sub_t = "3.5s WIRE-SNIPS"
        elif item["kind"] == "util":
            sub_t = item.get("desc", "TACTICAL UTILITY")[:24]
        else:
            sub_t = "100 BODY ARMOR" if item["id"] == "kevlar" else "ARMOR + HEAD"
        surface.blit(f_sm.render(sub_t, True, S.DIM if (afford or is_owned) else S.MUTED),
                     (tx, r.y + r.h - 20))

        # Right-aligned price / owned badge + bonus bounty indicator
        if is_owned:
            ptxt, pcol = "EQUIPPED", S.GREEN
        elif not side_ok:
            ptxt, pcol = "DEF ONLY", S.MUTED
        else:
            ptxt = "$%s" % "{:,}".format(price)
            pcol = S.ACCENT if afford else S.BAD
        ps = f_name.render(ptxt, True, pcol)
        surface.blit(ps, (r.right - ps.get_width() - 10, r.y + 9))
        if item["kind"] == "weapon":
            bounty = DF.KILL_REWARDS.get(int(item["wpn"]), 300)
            if bounty >= 600:
                bt = f_smb.render("+$%d/K" % bounty, True, S.GREEN if afford else S.MUTED)
                surface.blit(bt, (r.right - bt.get_width() - 10, r.y + r.h - 19))

    # ── Right-Hand Live Tactical Inspector + Active Loadout ──
    insp_rect = pygame.Rect(insp_x, body_y, insp_w, body_h)
    _draw_inspector(
        surface, insp_rect, insp_item,
        my_cash=my_cash, price=i_price, is_owned=i_owned, side_ok=i_side_ok,
        can_buy=can_buy, owned_set=owned, cur_primary=cur_primary,
        cur_secondary=cur_secondary, local_armour=local_armour,
        has_helm=has_helm, has_kit=has_kit, is_carrier=is_carrier,
    )

    # ── Bottom Footer Strip ──
    foot_y = panel.bottom - 38
    pygame.draw.line(surface, (42, 50, 62), (px + 16, foot_y - 6), (panel.right - 16, foot_y - 6))
    leg = "HOTKEYS [1-9] WEAPONS  ·  [F1-F6] GEAR & UTILITY  ·  [F] THROW  ·  [B / ESC] CLOSE"
    surface.blit(f_sm.render(leg, True, S.DIM), (px + 18, foot_y + 7))

    close_r = pygame.Rect(panel.right - 134, foot_y, 118, 28)
    S.glass_panel(surface, close_r, alpha=216,
                  rgb=S.GLASS_HI if close_r.collidepoint(mouse) else S.GLASS_RGB,
                  left_bar=S.ACCENT)
    cs = f_key.render("CLOSE [B]", True, S.ACCENT)
    surface.blit(cs, (close_r.centerx - cs.get_width() // 2, close_r.centery - cs.get_height() // 2))
    rects["_close"] = close_r
    return rects


def draw_sniper_scope(surface):
    """Cached crisp nocturnal Bolt Sniper scope bezel + mil-dot crosshairs."""
    size = surface.get_size()
    ov = _SCOPE_CACHE.get(size)
    if ov is None:
        w, h = size
        cx, cy = w // 2, h // 2
        rad = int(h * 0.43)
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        ov.fill((4, 6, 8, 246))
        pygame.draw.circle(ov, (0, 0, 0, 0), (cx, cy), rad)
        pygame.draw.circle(ov, (16, 20, 24, 210), (cx, cy), rad, 5)
        pygame.draw.circle(ov, (76, 84, 94, 255), (cx, cy), rad + 3, 2)
        pygame.draw.line(ov, (18, 22, 24, 225), (cx - rad, cy), (cx + rad, cy), 1)
        pygame.draw.line(ov, (18, 22, 24, 225), (cx, cy - rad), (cx, cy + rad), 1)
        pygame.draw.line(ov, (10, 12, 14, 245), (cx - rad, cy), (cx - rad // 2, cy), 3)
        pygame.draw.line(ov, (10, 12, 14, 245), (cx + rad // 2, cy), (cx + rad, cy), 3)
        pygame.draw.line(ov, (10, 12, 14, 245), (cx, cy + rad // 2), (cx, cy + rad), 3)
        step = max(14, rad // 9)
        for i in range(-4, 5):
            if i == 0:
                continue
            pygame.draw.line(ov, (24, 28, 32, 220), (cx + i * step, cy - 4), (cx + i * step, cy + 4), 1)
            pygame.draw.line(ov, (24, 28, 32, 220), (cx - 4, cy + i * step), (cx + 4, cy + i * step), 1)
        pygame.draw.circle(ov, (255, 86, 62, 230), (cx, cy), 2)
        _SCOPE_CACHE[size] = ov
    surface.blit(ov, (0, 0))
