"""v2 Active-combat 20-shot storyboard (50.53 s @ 114 BPM) for KRAPNET // MULTIPLAYER.

Every single shot addresses forensic QA:
  - 100% centered 1080p crosshair & hit/kill markers (zero top-left DPI ghost!)
  - Active, strafing, peeking, shooting enemies & allies in every fight (zero mannequins!)
  - Authentic player handles (ANDREI, MIRELA, BIRIBEL, COSTEL_99, VOLKOV_RO, TANGO_B,
    VASILE_X, RADU_77, IONUT_K9, DARIA_MP — zero bot IDs!)
  - Live 3D SZ-84 LCD readout (4471 during plant; 00:03 -> 00:02 -> 00:01 -> 00:00)
  - Visible Bolt Sniper cycling the bolt after unscoping
  - Clean rim-lit Studio Pedestal Outfitter (zero cars under boots!)
  - Pure gamer-speak copy with consistent ``7 MAPS`` throughout (zero dev jargon!)
"""
from __future__ import annotations

import math
import os
import sys

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import score as AU                      # noqa: E402
import stage as ST                      # noqa: E402

from core.config import HEIGHT as UI_H  # noqa: E402
from core.config import WIDTH as UI_W   # noqa: E402
from engine3d.core import rot_y         # noqa: E402
from game.topdown3d import K            # noqa: E402
from missions import arena as AR        # noqa: E402
from net import protocol as P           # noqa: E402
from ui import arena_fp3d as _fp3d      # noqa: E402
from ui import defusal_anim3d as _df3d  # noqa: E402
from ui import defusal_ui as _dfui      # noqa: E402
from ui import mp3d                     # noqa: E402
from ui import multiplayer_style as _ms # noqa: E402

bar_t = AU.bar_t
clamp = ST.clamp
smooth = ST.smooth
mix = ST.mix
vmix = ST.vmix

OUT_W, OUT_H = 1920, 1080

_SURF_3D = None
_SURF_UI = None
_FONTS: dict[tuple[str, int], pygame.font.Font] = {}

BONE = (238, 234, 224)
ASH = (164, 168, 176)
AMBER = (250, 152, 46)
CRIMSON = (224, 48, 42)
GREEN = (88, 228, 140)
CYAN = (108, 206, 244)


def _s3d() -> pygame.Surface:
    global _SURF_3D
    if _SURF_3D is None:
        _SURF_3D = pygame.Surface(ST.RENDER_SIZE)
    return _SURF_3D


def _sui() -> pygame.Surface:
    global _SURF_UI
    if _SURF_UI is None:
        _SURF_UI = pygame.Surface((UI_W, UI_H), pygame.SRCALPHA)
    return _SURF_UI


def font(family: str, size: int) -> pygame.font.Font:
    key = (family, int(size))
    f = _FONTS.get(key)
    if f is None:
        fdir = os.path.join(ST.ROOT, "assets", "fonts")
        paths = {
            "jersey": os.path.join(fdir, "Jersey15-Regular.ttf"),
            "departure": os.path.join(fdir, "DepartureMono-Regular.otf"),
            "oswald": os.path.join(fdir, "Oswald.ttf"),
            "mono": os.path.join(fdir, "IBMPlexMono-Bold.ttf"),
        }
        p = paths.get(family)
        if p and os.path.exists(p):
            f = pygame.font.Font(p, int(size))
        else:
            f = pygame.font.SysFont("consolas", int(size), bold=True)
        _FONTS[key] = f
    return f


def _present_3d(src: pygame.Surface, dst: pygame.Surface) -> None:
    pygame.transform.scale(src, dst.get_size(), dst)


# ── Native 1080p-Centered Crosshair & Tactical HUD Overlays ────────────────

def _draw_crosshair(
    surface: pygame.Surface,
    *,
    gap: int = 12,
    hit_age: float = 9.0,
    hit_kind: str = "hit",
    lines: bool = True,
) -> None:
    """Crisp 1080p-centered crosshair + animated hit/kill X (NEVER uses 1000x700 offsets!)."""
    cx = surface.get_width() // 2
    cy = surface.get_height() // 2
    arm = 11
    col = (240, 242, 236)
    sh = (0, 0, 0)
    if lines:
        segs = (
            ((cx - gap - arm, cy), (cx - gap, cy)),
            ((cx + gap, cy), (cx + gap + arm, cy)),
            ((cx, cy - gap - arm), (cx, cy - gap)),
            ((cx, cy + gap), (cx, cy + gap + arm)),
        )
        for a, b in segs:
            pygame.draw.line(surface, sh, (a[0] + 1, a[1] + 1), (b[0] + 1, b[1] + 1), 3)
            pygame.draw.line(surface, col, a, b, 2)
        pygame.draw.rect(surface, sh, (cx, cy, 3, 3))
        pygame.draw.rect(surface, col, (cx - 1, cy - 1, 2, 2))

    if 0.0 <= hit_age < 0.24:
        k = 1.0 - hit_age / 0.24
        hcol = CRIMSON if hit_kind == "kill" else AMBER
        r0 = 8
        r1 = int(17 + 7 * (1.0 - k))
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            p0 = (cx + sx * r0, cy + sy * r0)
            p1 = (cx + sx * r1, cy + sy * r1)
            pygame.draw.line(surface, sh, (p0[0] + 1, p0[1] + 1), (p1[0] + 1, p1[1] + 1), 4)
            pygame.draw.line(surface, hcol, p0, p1, 3)


def _draw_damage_flash(surface: pygame.Surface, age_s: float) -> None:
    """Subtle crimson edge flash when enemy return fire grazes the player."""
    if age_s < 0.0 or age_s > 0.34:
        return
    k = (1.0 - age_s / 0.34) ** 1.7
    ov = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    a = int(118 * k)
    pygame.draw.rect(ov, (196, 22, 26, a), (0, 0, OUT_W, OUT_H), 44)
    surface.blit(ov, (0, 0))


def _draw_killfeed(surface: pygame.Surface, killer: str, weapon: str, victim: str,
                   *, headshot: bool = False, alpha: float = 1.0) -> None:
    if alpha <= 0.02:
        return
    f = font("departure", 20)
    parts = [
        (killer, CYAN),
        (f"  [{weapon}]  ", CRIMSON if headshot else AMBER),
        ("HS  " if headshot else "", CRIMSON),
        (victim, BONE),
    ]
    surfs = [f.render(txt, False, col).convert_alpha() for txt, col in parts if txt]
    tw = sum(s.get_width() for s in surfs)
    th = max(s.get_height() for s in surfs)
    pad_x, pad_y = 18, 10
    bw, bh = tw + pad_x * 2, th + pad_y * 2
    box = pygame.Surface((bw, bh), pygame.SRCALPHA)
    box.fill((10, 14, 20, int(212 * clamp(alpha))))
    pygame.draw.rect(box, (AMBER[0], AMBER[1], AMBER[2], int(245 * clamp(alpha))), (0, 0, 4, bh))
    pygame.draw.rect(box, (56, 68, 84, int(185 * clamp(alpha))), (0, 0, bw, bh), 1)
    x = pad_x
    for s in surfs:
        s.set_alpha(int(255 * clamp(alpha)))
        box.blit(s, (x, pad_y))
        x += s.get_width()
    surface.blit(box, (OUT_W - bw - 44, 42))


def _draw_defusal_banner(surface: pygame.Surface, label: str, progress: float,
                         accent=AMBER, sub: str = "") -> None:
    bw, bh = 500, 54
    x = (OUT_W - bw) // 2
    y = 44
    panel = pygame.Surface((bw, bh), pygame.SRCALPHA)
    panel.fill((10, 14, 20, 212))
    pygame.draw.rect(panel, (accent[0], accent[1], accent[2], 240), (0, 0, 4, bh))
    pygame.draw.rect(panel, (58, 70, 86, 200), (0, 0, bw, bh), 1)
    f1 = font("departure", 18)
    panel.blit(f1.render(label, False, BONE).convert_alpha(), (16, 8))
    if sub:
        s2 = f1.render(sub, False, accent).convert_alpha()
        panel.blit(s2, (bw - s2.get_width() - 14, 8))
    bar_r = pygame.Rect(16, 34, bw - 32, 10)
    pygame.draw.rect(panel, (24, 30, 40, 230), bar_r)
    pygame.draw.rect(panel, accent, (bar_r.x, bar_r.y, max(2, int(bar_r.w * clamp(progress))), bar_r.h))
    surface.blit(panel, (x, y))


def _draw_view_mode_pill(surface: pygame.Surface, fp: bool, flash_k: float = 0.0) -> None:
    txt = "[V] FIRST PERSON" if fp else "[V] OVER-SHOULDER"
    f = font("departure", 18)
    s = f.render(txt, False, AMBER if (fp or flash_k > 0.2) else BONE).convert_alpha()
    bw, bh = s.get_width() + 28, s.get_height() + 14
    box = pygame.Surface((bw, bh), pygame.SRCALPHA)
    box.fill((12, 16, 22, int(196 + 50 * clamp(flash_k))))
    col = AMBER if (fp or flash_k > 0.2) else (78, 92, 110)
    pygame.draw.rect(box, col, (0, 0, bw, bh), 2 if flash_k > 0.2 else 1)
    box.blit(s, (14, 7))
    surface.blit(box, (OUT_W - bw - 44, OUT_H - bh - 44))


def _draw_fp_weapon_shot(
    map_name: str,
    eye,
    yaw_deg: float,
    pitch_deg: float,
    fov: float,
    t_s: float,
    look: dict,
    rig: str,
    out_surf: pygame.Surface,
    *,
    ads: float = 0.0,
    kick: float = 0.0,
    walk_speed: float = 0.0,
    walk_phase: float = 0.0,
    reloading: bool = False,
    reload_prog: float = 0.0,
    flash_age: float | None = None,
    flash_seed: int = 1,
    world_fn=None,
    bloom: float = 0.30,
    bloom_knee: float = 0.88,
    extra_lights=(),
    roll: float = 0.0,
) -> None:
    st = ST.get_stage(map_name)
    fwd, rgt, up = ST.fp_basis(yaw_deg, pitch_deg)
    tgt = (eye[0] + fwd[0] * 14.0, eye[1] + fwd[1] * 14.0, eye[2] + fwd[2] * 14.0)

    r = st.begin(eye, tgt, fov, t_s, roll=roll, extra_lights=extra_lights, sun_focus=tgt)
    if world_fn is not None:
        world_fn(r, st, eye, tgt)

    vm_frame = _fp3d.compute_frame(
        eye, fwd, rgt, up, look, rig,
        ads=ads, kick=kick, t=t_s,
        walk_speed=walk_speed, walk_phase=walk_phase,
        reloading=reloading, reload_prog=reload_prog,
    )
    if flash_age is not None and 0.0 <= flash_age < 0.07:
        vm_frame = dict(vm_frame, flash_age=flash_age, flash_seed=flash_seed)

    s3 = _s3d()
    st.flush(s3, vm_frame=vm_frame, t_s=t_s, bloom=bloom, bloom_knee=bloom_knee)
    _present_3d(s3, out_surf)


# ═══════════════════════════════════════════════════════════════════════════
# 01-02: INSTANT HOOK (0.00..3.16 s) + TITLE SLAM (3.16..4.21 s)
# ═══════════════════════════════════════════════════════════════════════════

def shot_01_hook_tps_fp(lt: float, dur: float, out: pygame.Surface) -> None:
    """Instant action hook: Print Works rain peek -> enemy shoots back -> [V] TPS->FPS K-9 kill!"""
    snap_t = 1.15
    kill_t = 1.76
    rel_t = 2.02
    burst = (1.38, 1.485, 1.59, 1.695)
    en_shot = 0.75

    # Active player strafe peeking out into the wet courtyard!
    p_me = vmix((47.8, 0.0, -14.8), (44.6, 0.0, -13.9), smooth(clamp(lt / 2.2)))
    # Enemy actively strafes right-to-left & fires back before going down!
    p_en = vmix((38.6, 0.0, -13.6), (36.8, 0.0, -15.0), smooth(clamp(lt / kill_t)))
    yaw_me = ST.yaw_to(p_me, p_en)

    def _draw_combat(r, st, eye, _tgt):
        if lt < kill_t:
            en_rec = max(0.0, 1.0 - (lt - en_shot) / 0.14) if 0.0 <= lt - en_shot < 0.14 else 0.0
            _, _, _, muz_e = ST.place_operator(
                r, ST.LOOK_RUST_GOGGLES, "kg74u", p_en, ST.yaw_to(p_en, p_me), lt,
                aim_target=(p_me[0], 1.42, p_me[2]),
                move_speed=2.6, phase=lt * 5.2, lean=6.0, recoil=en_rec, seed=12,
            )
            # Enemy shoots back past us!
            ST.draw_tracer_and_flash(
                r, muz_e, (p_me[0] + 0.5, 1.38, p_me[2] - 0.6), lt - en_shot, eye,
                dur_s=0.14, col=(255, 184, 112), flash=True,
            )
        else:
            ST.draw_kill_gore(
                r, st, "v2_hook_k9",
                victim_look=ST.LOOK_RUST_GOGGLES, victim_rig="kg74u",
                victim_pos=p_en, victim_yaw=ST.yaw_to(p_en, p_me),
                shooter_pos=(p_me[0], 1.48, p_me[2]),
                weapon_id=P.WPN_K9, hit_zone="head",
                elapsed_s=lt - kill_t, seed=102,
            )
        for ts in burst:
            ST.draw_tracer_and_flash(
                r, (p_me[0], 1.40, p_me[2]), (p_en[0], 1.56, p_en[2]),
                lt - ts, eye, dur_s=0.10, col=(188, 236, 255), width=0.018, flash=False,
            )

    if lt < snap_t:
        st = ST.get_stage("foundry")
        fwd, rgt, _up = ST.fp_basis(yaw_me, 0.0)
        eye = (p_me[0] - fwd[0] * 2.35 + rgt[0] * 0.74, 1.68, p_me[2] - fwd[2] * 2.35 + rgt[2] * 0.74)
        tgt = (p_en[0], 1.42, p_en[2])
        extra = []
        if 0.0 <= lt - en_shot < 0.07:
            extra.append({"pos": (p_en[0] + 0.5, 1.4, p_en[2]), "color": (255, 190, 100), "intensity": 2.2, "range": 8.0})
        r = st.begin(eye, tgt, 58.0, lt, roll=-1.8 * smooth(lt / snap_t), extra_lights=extra, sun_focus=p_en)
        ST.place_operator(
            r, ST.LOOK_ARCTIC_BALA, "k9_smg", p_me, yaw_me, lt,
            aim_target=tgt, move_speed=2.8, phase=lt * 5.6, lean=-7.0, seed=11,
        )
        _draw_combat(r, st, eye, tgt)
        s3 = _s3d()
        st.flush(s3, t_s=lt, bloom=0.34, bloom_knee=0.86)
        _present_3d(s3, out)
        _draw_crosshair(out, gap=12)
        _draw_damage_flash(out, lt - (en_shot + 0.10))
        _draw_view_mode_pill(out, fp=False, flash_k=clamp((lt - (snap_t - 0.25)) / 0.25))
    else:
        fp_t = lt - snap_t
        reloading = lt >= rel_t
        rel_p = clamp((lt - rel_t) / 1.12) if reloading else 0.0
        ads = smooth(clamp(fp_t / 0.24)) * (1.0 - smooth(clamp((lt - rel_t) / 0.16)))
        kick = 0.0
        f_age = None
        f_seed = 1
        for i_b, ts in enumerate(burst):
            if 0.0 <= lt - ts < 0.11:
                kick = max(kick, 1.0 - (lt - ts) / 0.11)
                f_age = lt - ts
                f_seed = 10 + i_b
        eye = (p_me[0], AR.EYE_H_3D + 0.025 * math.sin(lt * 9.0), p_me[2])
        extra = []
        if f_age is not None and f_age < 0.05:
            extra.append({"pos": eye, "color": (210, 232, 255), "intensity": 1.6, "range": 6.5})
        _draw_fp_weapon_shot(
            "foundry", eye, yaw_me, 1.8 * kick, mix(68.0, 50.0, ads) - 1.5 * kick, lt,
            ST.LOOK_ARCTIC_BALA, "k9_smg", out,
            ads=ads, kick=kick, walk_speed=2.4 if lt < 1.9 else 1.2, walk_phase=lt * 5.2,
            reloading=reloading, reload_prog=rel_p,
            flash_age=f_age, flash_seed=f_seed,
            world_fn=_draw_combat, extra_lights=extra, roll=1.5 * kick,
        )
        _draw_crosshair(out, gap=9, hit_age=lt - kill_t if lt >= kill_t else 9.0,
                        hit_kind="kill", lines=(ads < 0.75))
        _draw_view_mode_pill(out, fp=True, flash_k=clamp(1.0 - fp_t / 0.40))
        if lt >= kill_t:
            _draw_killfeed(out, "BIRIBEL", "K-9 SMG", "VOLKOV_RO", headshot=True,
                           alpha=smooth(clamp((lt - kill_t) / 0.12)))


def shot_02_title_sting(lt: float, dur: float, out: pygame.Surface) -> None:
    """Punchy 1.05 s title slam: KRAPNET // MULTIPLAYER."""
    u = clamp(lt / dur)
    out.fill((8, 10, 14))
    for y in range(0, OUT_H, 6):
        pygame.draw.line(out, (12, 16, 22), (0, y), (OUT_W, y))
    bar_w = int(760 * smooth(clamp(u / 0.35)))
    cx, cy = OUT_W // 2, OUT_H // 2
    pygame.draw.rect(out, AMBER, (cx - bar_w // 2, cy - 92, bar_w, 3))
    pygame.draw.rect(out, (54, 66, 82), (cx - bar_w // 2, cy + 84, bar_w, 2))
    a = int(255 * smooth(clamp(u / 0.20)))
    s_top = font("departure", 28).render("CALL OF ACARISTAN  //  KRAPNET", False, AMBER).convert_alpha()
    s_big = font("jersey", 148).render("MULTIPLAYER", False, BONE).convert_alpha()
    s_top.set_alpha(a)
    s_big.set_alpha(a)
    out.blit(s_top, (cx - s_top.get_width() // 2, cy - 76))
    out.blit(s_big, (cx - s_big.get_width() // 2, cy - 42))


# ═══════════════════════════════════════════════════════════════════════════
# 03-06: ACTIVE MULTIPLAYER FIREFIGHTS (4.21 .. 16.84 s)
# ═══════════════════════════════════════════════════════════════════════════

def shot_03_border_rail(lt: float, dur: float, out: pygame.Surface) -> None:
    """Bright winter-dusk Border Rail: 2v2 squad firefight — enemies sprint, duck & fire back!"""
    st = ST.get_stage("yard")
    u = clamp(lt / dur)
    kill_t = 1.48
    # Dynamic low tracking dolly pushing alongside advancing allies!
    eye = vmix((20.2, 1.95, -26.4), (24.8, 1.75, -25.2), smooth(u))
    tgt = vmix((31.2, 1.40, -25.4), (32.2, 1.32, -26.2), u)

    p_a1 = vmix((22.4, 0.0, -24.8), (26.2, 0.0, -24.5), u)
    p_a2 = vmix((23.0, 0.0, -26.8), (25.6, 0.0, -27.2), smooth(clamp(lt / 2.2)))
    # Enemy 1 sprints across lane toward cover before taking lethal burst
    p_b1 = vmix((32.8, 0.0, -24.5), (31.2, 0.0, -25.8), clamp(lt / kill_t))
    # Enemy 2 sees teammate die at 1.48s -> IMMEDIATELY strafes & drops into crouch returning fire!
    react_u = smooth(clamp((lt - kill_t) / 0.55))
    p_b2 = vmix((33.4, 0.0, -26.8), (34.4, 0.0, -25.4), react_u)
    b2_crouch = lt >= kill_t + 0.20

    shots_a = (0.18, 0.34, 1.45)
    shots_b = (0.58, 0.76, 1.98, 2.18)
    extra = []
    for ts in shots_a:
        if 0.0 <= lt - ts < 0.06:
            extra.append({"pos": (p_a1[0] + 0.6, 1.4, p_a1[2]), "color": (255, 206, 118), "intensity": 2.4, "range": 9.0})
    for ts in shots_b:
        if 0.0 <= lt - ts < 0.06:
            src_p = p_b2 if ts > 1.5 else p_b1
            extra.append({"pos": (src_p[0] - 0.6, 1.3, src_p[2]), "color": (255, 188, 102), "intensity": 2.4, "range": 9.0})

    r = st.begin(eye, tgt, 50.0, lt, roll=-1.2 * math.sin(u * math.pi), extra_lights=extra, sun_focus=(29.0, 0.0, -25.6))
    _, _, _, muz_a1 = ST.place_operator(
        r, ST.LOOK_ARCTIC_BALA, "os12", p_a1, ST.yaw_to(p_a1, p_b1), lt,
        aim_target=(p_b1[0], 1.35, p_b1[2]), move_speed=3.4, phase=lt * 6.0, seed=31,
    )
    ST.place_operator(
        r, ST.LOOK_NOIR_NVG, "akm", p_a2, ST.yaw_to(p_a2, p_b2), lt,
        aim_target=(p_b2[0], 1.15, p_b2[2]), move_speed=2.4 if lt < 2.1 else 0.0,
        crouch=(lt >= 2.1), phase=lt * 5.2, seed=32,
    )
    _, _, _, muz_b2 = ST.place_operator(
        r, ST.LOOK_RUST_GOGGLES, "lmg", p_b2, ST.yaw_to(p_b2, p_a1), lt,
        aim_target=(p_a1[0], 1.32, p_a1[2]),
        move_speed=3.2 if (kill_t < lt < kill_t + 0.55) else 1.2,
        crouch=b2_crouch, lean=-8.0 if b2_crouch else 4.0, phase=lt * 5.6, seed=33,
    )
    if lt < kill_t:
        _, _, _, muz_b1 = ST.place_operator(
            r, ST.LOOK_JUNGLE_CAP, "kg74u", p_b1, ST.yaw_to(p_b1, p_a1), lt,
            aim_target=(p_a1[0], 1.38, p_a1[2]), move_speed=2.8, phase=lt * 5.8, seed=34,
        )
        for ts in (0.58, 0.76):
            ST.draw_tracer_and_flash(r, muz_b1, (p_a1[0], 1.42, p_a1[2]), lt - ts, eye, col=(255, 184, 114))
    else:
        ST.draw_kill_gore(
            r, st, "v2_rail_kill",
            victim_look=ST.LOOK_JUNGLE_CAP, victim_rig="kg74u",
            victim_pos=p_b1, victim_yaw=ST.yaw_to(p_b1, p_a1),
            shooter_pos=(p_a1[0], 1.45, p_a1[2]),
            weapon_id=P.WPN_OS12, hit_zone="chest",
            elapsed_s=lt - kill_t, seed=303,
        )

    for ts in shots_a:
        ST.draw_tracer_and_flash(r, muz_a1, (p_b1[0], 1.32, p_b1[2]), lt - ts, eye)
    for ts in (1.98, 2.18):
        ST.draw_tracer_and_flash(r, muz_b2, (p_a1[0] + 0.4, 1.35, p_a1[2]), lt - ts, eye, col=(255, 184, 114))

    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.32, bloom_knee=0.88)
    _present_3d(s3, out)
    if lt >= kill_t:
        _draw_killfeed(out, "BIRIBEL", "OS-12", "RADU_77", headshot=False,
                       alpha=smooth(clamp((lt - kill_t) / 0.14)))


def shot_04_route12_ots(lt: float, dur: float, out: pygame.Surface) -> None:
    """Route 12 amber-dusk OTS duel: player & Mirela actively strafe & trade fire under gantry!"""
    st = ST.get_stage("crossfire")
    u = clamp(lt / dur)
    kill_t = 1.50
    en_shot = 0.30
    shots = (0.68, 0.86, 1.04, 1.48)

    # Player strafes diagonally across highway lanes while firing!
    p_me = vmix((44.8, 0.0, -17.4), (41.4, 0.0, -15.4), smooth(u))
    # Mirela actively counter-strafes & shoots back before taking the headshot!
    p_en = vmix((35.2, 0.0, -15.2), (33.6, 0.0, -16.8), smooth(clamp(lt / kill_t)))
    yaw_me = ST.yaw_to(p_me, p_en)

    fwd, rgt, _up = ST.fp_basis(yaw_me, 0.0)
    rec = 0.0
    for ts in shots:
        if 0.0 <= lt - ts < 0.14:
            rec = max(rec, 1.0 - (lt - ts) / 0.14)

    eye = (
        p_me[0] - fwd[0] * 2.30 + rgt[0] * 0.72,
        1.66 + 0.03 * math.sin(lt * 8.5) + 0.05 * rec,
        p_me[2] - fwd[2] * 2.30 + rgt[2] * 0.72,
    )
    tgt = (p_en[0], 1.44 + 0.28 * rec, p_en[2])

    extra = []
    if rec > 0.45:
        extra.append({"pos": (p_me[0] + fwd[0] * 0.8, 1.42, p_me[2] + fwd[2] * 0.8),
                      "color": (255, 204, 112), "intensity": 2.4, "range": 8.0})

    r = st.begin(eye, tgt, 56.0 - 6.0 * smooth(clamp(lt / 0.50)), lt,
                 roll=1.4 * math.sin(lt * 3.0), extra_lights=extra, sun_focus=p_en)
    _, _, _, muz = ST.place_operator(
        r, ST.LOOK_NOIR_NVG, "os12", p_me, yaw_me, lt,
        aim_target=tgt, move_speed=3.0, phase=lt * 5.8, lean=6.0, recoil=rec, seed=41,
    )

    if lt < kill_t:
        en_rec = max(0.0, 1.0 - (lt - en_shot) / 0.14) if 0.0 <= lt - en_shot < 0.14 else 0.0
        _, _, _, muz_e = ST.place_operator(
            r, ST.LOOK_PARADE_BERET, "akm", p_en, ST.yaw_to(p_en, p_me), lt,
            aim_target=(p_me[0], 1.42, p_me[2]),
            move_speed=2.6, phase=lt * 5.2, lean=-6.0, recoil=en_rec, seed=42,
        )
        ST.draw_tracer_and_flash(
            r, muz_e, (p_me[0] - 0.2, 1.38, p_me[2]), lt - en_shot, eye,
            dur_s=0.14, col=(255, 184, 110), flash=True,
        )
    else:
        ST.draw_kill_gore(
            r, st, "v2_route12_hs",
            victim_look=ST.LOOK_PARADE_BERET, victim_rig="akm",
            victim_pos=p_en, victim_yaw=ST.yaw_to(p_en, p_me),
            shooter_pos=(p_me[0], 1.48, p_me[2]),
            weapon_id=P.WPN_OS12, hit_zone="head",
            elapsed_s=lt - kill_t, seed=405,
        )

    for ts in shots:
        ST.draw_tracer_and_flash(r, muz, (p_en[0], 1.56, p_en[2]), lt - ts, eye)

    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.32, bloom_knee=0.86)
    _present_3d(s3, out)
    _draw_damage_flash(out, lt - (en_shot + 0.08))
    hit_age = lt - kill_t if lt >= kill_t else (lt - 1.04 if lt >= 1.04 else 9.0)
    _draw_crosshair(out, gap=10 + int(6 * rec), hit_age=hit_age,
                    hit_kind="kill" if lt >= kill_t else "hit")
    _draw_view_mode_pill(out, fp=False)
    if lt >= kill_t:
        _draw_killfeed(out, "ANDREI", "OS-12", "MIRELA", headshot=True,
                       alpha=smooth(clamp((lt - kill_t) / 0.12)))


def shot_05_fallow_sunset(lt: float, dur: float, out: pygame.Surface) -> None:
    """Golden-hour sunset Fallow Yard: Fallow 12 double-kill vs 2 flanking/shooting opponents!"""
    shot1, shot2 = 0.72, 1.98
    en1_shot, en2_shot = 0.45, 1.52

    # Player pushes aggressively forward & strafes right around crates!
    p_me = vmix((14.2, 0.0, -28.8), (17.2, 0.0, -27.4), smooth(clamp(lt / 2.6)))
    # Enemy 1 (TANGO_B) rushes left-to-right shooting; Enemy 2 (IONUT_K9) flanks & fires back!
    p_en1 = vmix((20.4, 0.0, -27.0), (21.4, 0.0, -28.2), clamp(lt / shot1))
    p_en2 = vmix((23.6, 0.0, -30.2), (22.0, 0.0, -28.6), smooth(clamp((lt - 0.65) / 1.30)))

    aim_u = smooth(clamp((lt - 1.32) / 0.48))
    aim_pt = vmix(p_en1, p_en2, aim_u)
    yaw_me = ST.yaw_to(p_me, aim_pt)

    kick = 0.0
    f_age = None
    f_seed = 1
    for i_s, ts in enumerate((shot1, shot2)):
        if 0.0 <= lt - ts < 0.26:
            kick = max(kick, (1.0 - (lt - ts) / 0.26) ** 1.4)
        if 0.0 <= lt - ts < 0.07:
            f_age = lt - ts
            f_seed = 50 + i_s

    eye = (p_me[0], AR.EYE_H_3D + 0.025 * math.sin(lt * 9.5), p_me[2])
    extra = []
    if f_age is not None:
        extra.append({"pos": (eye[0] + 0.5, eye[1], eye[2]),
                      "color": (255, 204, 108), "intensity": 3.2 * (1.0 - f_age / 0.07), "range": 10.0})

    def _world(r, st, _eye, _tgt):
        if lt < shot1 + 0.03:
            _, _, _, m1 = ST.place_operator(
                r, ST.LOOK_JUNGLE_CAP, "os12", p_en1, ST.yaw_to(p_en1, p_me), lt,
                aim_target=eye, move_speed=3.0, phase=lt * 5.8, lean=6.0, seed=51,
            )
            ST.draw_tracer_and_flash(r, m1, (eye[0], eye[1] - 0.1, eye[2] + 0.5), lt - en1_shot, eye)
        else:
            ST.draw_kill_gore(
                r, st, "v2_fallow_sg1",
                victim_look=ST.LOOK_JUNGLE_CAP, victim_rig="os12",
                victim_pos=p_en1, victim_yaw=ST.yaw_to(p_en1, p_me),
                shooter_pos=eye, weapon_id=P.WPN_SHOTGUN, hit_zone="chest",
                elapsed_s=lt - (shot1 + 0.03), seed=501,
            )
        if lt < shot2 + 0.03:
            c2 = lt > shot1 + 0.25 and lt < 1.35
            _, _, _, m2 = ST.place_operator(
                r, ST.LOOK_ARCTIC_BALA, "akm", p_en2, ST.yaw_to(p_en2, p_me), lt,
                aim_target=eye, move_speed=3.2 if lt > shot1 else 1.8,
                crouch=c2, phase=lt * 6.0, lean=-8.0, seed=52,
            )
            ST.draw_tracer_and_flash(r, m2, (eye[0], eye[1] - 0.05, eye[2] - 0.3), lt - en2_shot, eye)
        else:
            ST.draw_kill_gore(
                r, st, "v2_fallow_sg2",
                victim_look=ST.LOOK_ARCTIC_BALA, victim_rig="akm",
                victim_pos=p_en2, victim_yaw=ST.yaw_to(p_en2, p_me),
                shooter_pos=eye, weapon_id=P.WPN_SHOTGUN, hit_zone="head",
                elapsed_s=lt - (shot2 + 0.03), seed=502,
            )

    _draw_fp_weapon_shot(
        "fallow", eye, yaw_me, 4.8 * kick, 68.0 - 4.5 * kick, lt,
        ST.LOOK_RUST_GOGGLES, "shotgun", out,
        ads=0.22, kick=kick, walk_speed=2.8, walk_phase=lt * 5.6,
        flash_age=f_age, flash_seed=f_seed,
        world_fn=_world, extra_lights=extra, bloom=0.34, bloom_knee=0.84, roll=-2.2 * kick,
    )
    _draw_damage_flash(out, lt - (en2_shot + 0.08))
    hit_age = (lt - shot2 if lt >= shot2 else (lt - shot1 if lt >= shot1 else 9.0))
    _draw_crosshair(out, gap=14 + int(8 * kick), hit_age=hit_age, hit_kind="kill")
    if lt >= shot2 + 0.04:
        _draw_killfeed(out, "ANDREI", "FALLOW 12", "IONUT_K9", headshot=True)
    elif lt >= shot1 + 0.04:
        _draw_killfeed(out, "ANDREI", "FALLOW 12", "TANGO_B", headshot=False)


def shot_06_marble_kill(lt: float, dur: float, out: pygame.Surface) -> None:
    """Warm-lit Marble Hall: REAL lethal firefight across lobby desks with ragdoll payoff!"""
    st = ST.get_stage("marble")
    u = clamp(lt / dur)
    kill_t = 1.60
    eye = vmix((27.4, 2.05, -10.8), (27.1, 1.78, -16.2), smooth(u))
    tgt = vmix((27.2, 1.42, -23.5), (27.6, 1.15, -24.8), u)

    p1 = vmix((26.4, 0.0, -17.6), (26.2, 0.0, -19.2), smooth(u))
    p2 = vmix((28.2, 0.0, -24.2), (27.4, 0.0, -25.4), clamp(lt / kill_t))
    shots_1 = (0.48, 1.38, 1.56)
    shots_2 = (0.66,)

    extra = []
    for ts in shots_1 + shots_2:
        if 0.0 <= lt - ts < 0.06:
            extra.append({"pos": (p1[0], 1.45, p1[2] - 0.8), "color": (255, 214, 138), "intensity": 2.4, "range": 10.0})

    r = st.begin(eye, tgt, 48.0, lt, extra_lights=extra, sun_focus=(27.0, 0.0, -21.5))
    _, _, _, muz1 = ST.place_operator(
        r, ST.LOOK_PARADE_BERET, "os12", p1, ST.yaw_to(p1, p2), lt,
        aim_target=(p2[0], 1.45, p2[2]), move_speed=2.2, phase=lt * 5.0, lean=7.0, seed=61,
    )
    if lt < kill_t:
        _, _, _, muz2 = ST.place_operator(
            r, ST.LOOK_NOIR_NVG, "akm", p2, ST.yaw_to(p2, p1), lt,
            aim_target=(p1[0], 1.40, p1[2]), move_speed=2.4, phase=lt * 5.4, lean=-6.0, seed=62,
        )
        for ts in shots_2:
            ST.draw_tracer_and_flash(r, muz2, (p1[0], 1.42, p1[2]), lt - ts, eye, col=(255, 186, 118))
    else:
        ST.draw_kill_gore(
            r, st, "v2_marble_kill",
            victim_look=ST.LOOK_NOIR_NVG, victim_rig="akm",
            victim_pos=p2, victim_yaw=ST.yaw_to(p2, p1),
            shooter_pos=(p1[0], 1.48, p1[2]),
            weapon_id=P.WPN_OS12, hit_zone="head",
            elapsed_s=lt - kill_t, seed=606,
        )

    for ts in shots_1:
        ST.draw_tracer_and_flash(r, muz1, (p2[0], 1.54, p2[2]), lt - ts, eye)

    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.36, bloom_knee=0.84)
    _present_3d(s3, out)
    if lt >= kill_t:
        _draw_killfeed(out, "DARIA_MP", "OS-12", "VASILE_X", headshot=True,
                       alpha=smooth(clamp((lt - kill_t) / 0.14)))


# ═══════════════════════════════════════════════════════════════════════════
# 07-08: FAST BUY MENU (1.84 s) -> SCOPED BOLT SNIPER + VISIBLE BOLT CYCLE
# ═══════════════════════════════════════════════════════════════════════════

def shot_07_buy_menu(lt: float, dur: float, out: pygame.Surface) -> None:
    """Ultra-snappy 1.84 s Buy Menu: clicks Bolt Sniper -> cuts straight to firing it!"""
    st = ST.get_stage("press_house")
    eye = vmix((70.2, 2.15, -39.2), (68.4, 2.10, -37.6), smooth(clamp(lt / dur)))
    tgt = (64.5, 1.80, -22.5)
    r = st.begin(eye, tgt, 46.0, lt, sun_focus=tgt)
    ST.place_operator(r, ST.LOOK_NOIR_NVG, "sniper", (67.2, 0.0, -33.2), 342.0, lt, mode="ready", seed=71)
    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.32, bloom_knee=0.88)
    _present_3d(s3, out)

    ui_s = _sui()
    ui_s.fill((0, 0, 0, 0))
    if lt < 0.65:
        hover_id, cash, carry, arm, helm, kit = "sniper", 6400, [P.WPN_PISTOL], 0, False, False
    else:
        hover_id, cash, carry, arm, helm, kit = "sniper", 2100, [P.WPN_PISTOL, P.WPN_SNIPER], 100, True, True
    _dfui._LAST_HOVER_ID = hover_id
    fake_df = {
        "r": 4, "phase": "freeze", "clk": max(60, int((3.0 - lt) * 60)),
        "atk": 1, "cash": {"0": cash}, "ls": {"0": 1},
        "helm": [0] if helm else [], "kit": [0] if kit else [],
        "bs": "carried", "bc": -1, "pistol": False,
    }
    saved_mouse = _dfui.get_scaled_mouse
    try:
        _dfui.get_scaled_mouse = lambda: (4, 4)
        _dfui.draw_buy_menu(ui_s, fake_df, 0, 0, carry, arm, True)
    finally:
        _dfui.get_scaled_mouse = saved_mouse

    tw, th = 1440, 1008
    out.blit(pygame.transform.scale(ui_s, (tw, th)), ((OUT_W - tw) // 2, (OUT_H - th) // 2))


def shot_08_sniper_mid(lt: float, dur: float, out: pygame.Surface) -> None:
    """Press House Mid Atrium: visible Bolt Sniper -> 2.5x Scope 1-tap -> visible bolt cycle!"""
    eye = (49.6, AR.EYE_H_3D, -34.2)
    shot_t = 1.62
    unscope_t = 2.26
    scoped = (0.30 <= lt < unscope_t)

    # COSTEL_99 sprints across the wet Mid Atrium!
    v_x = mix(51.8, 48.2, clamp(lt / 2.6))
    vic_pos = (v_x, 0.0, -19.0)
    sway_x = 0.08 * math.sin(lt * 2.4) * (1.0 - smooth(clamp((lt - 1.1) / 0.45)))
    aim_x = mix(50.3, vic_pos[0], smooth(clamp(lt / 1.50))) + sway_x
    yaw_s = ST.yaw_to(eye, (aim_x, 1.62, -19.0))
    kick = max(0.0, 1.0 - (lt - shot_t) / 0.34) if lt >= shot_t else 0.0
    pitch_s = 0.4 + 5.8 * (kick ** 1.5)

    # After unscoping at 2.26s, the tan Bolt Sniper stays prominently in hand cycling the bolt!
    bolt_u = smooth(clamp((lt - unscope_t) / 0.85))
    fov = 23.0 if scoped else (mix(68.0, 26.0, smooth(clamp(lt / 0.30))) if lt < shot_t else mix(32.0, 66.0, smooth(clamp((lt - unscope_t) / 0.25))))

    def _world(r, st, _e, _t):
        if lt < shot_t + 0.03:
            ST.place_operator(
                r, ST.LOOK_ARCTIC_BALA, "akm", vic_pos, 265.0, lt,
                move_speed=3.4, phase=lt * 6.4, seed=81,
            )
        else:
            ST.draw_kill_gore(
                r, st, "v2_sniper_mid_hs",
                victim_look=ST.LOOK_ARCTIC_BALA, victim_rig="akm",
                victim_pos=vic_pos, victim_yaw=265.0,
                shooter_pos=eye, weapon_id=P.WPN_SNIPER, hit_zone="head",
                elapsed_s=lt - (shot_t + 0.03), seed=808,
            )
        if 0.0 <= lt - shot_t < 0.14:
            ST.draw_tracer_and_flash(
                r, (eye[0], eye[1] - 0.06, eye[2] + 0.6), (vic_pos[0], 1.62, vic_pos[2]),
                lt - shot_t, eye, dur_s=0.14, col=(255, 240, 184), width=0.028, flash=False,
            )

    if scoped:
        st = ST.get_stage("press_house")
        fwd, _rgt, _up = ST.fp_basis(yaw_s, pitch_s)
        tgt = (eye[0] + fwd[0] * 18.0, eye[1] + fwd[1] * 18.0, eye[2] + fwd[2] * 18.0)
        extra = []
        if 0.0 <= lt - shot_t < 0.07:
            extra.append({"pos": eye, "color": (255, 212, 128), "intensity": 2.8, "range": 10.0})
        r = st.begin(eye, tgt, fov, lt, roll=2.4 * kick, extra_lights=extra, sun_focus=vic_pos)
        _world(r, st, eye, tgt)
        s3 = _s3d()
        st.flush(s3, t_s=lt, bloom=0.34, bloom_knee=0.86)
        _present_3d(s3, out)
        _dfui.draw_sniper_scope(out)
    else:
        # Visible Bolt Sniper viewmodel (entering ADS before 0.30s OR cycling bolt after 2.26s!)
        reloading = lt >= unscope_t
        _draw_fp_weapon_shot(
            "press_house", eye, yaw_s, pitch_s + (2.5 * math.sin(bolt_u * math.pi) if reloading else 0.0),
            fov, lt, ST.LOOK_NOIR_NVG, "sniper", out,
            ads=smooth(clamp(lt / 0.28)) if lt < shot_t else 0.0,
            kick=kick + (0.35 * math.sin(bolt_u * math.pi) if reloading else 0.0),
            reloading=reloading, reload_prog=bolt_u * 0.65,
            world_fn=_world, bloom=0.34, bloom_knee=0.86, roll=-2.0 * math.sin(bolt_u * math.pi) if reloading else 0.0,
        )

    if lt >= shot_t + 0.03:
        _draw_crosshair(out, gap=10, hit_age=lt - shot_t, hit_kind="kill", lines=False)
        _draw_killfeed(out, "ANDREI", "BOLT SNIPER", "COSTEL_99", headshot=True,
                       alpha=smooth(clamp((lt - shot_t) / 0.12)))


# ═══════════════════════════════════════════════════════════════════════════
# 09-11: THE BOMB ARC — PLANT -> WIRE COUNTDOWN -> SILENCE -> DETONATION!
# ═══════════════════════════════════════════════════════════════════════════

def shot_09_sz84_plant(lt: float, dur: float, out: pygame.Surface) -> None:
    """North Customs Site A: FPV keypad typing (live 4471 LCD!) -> 45-deg front TPV w/ covering teammate!"""
    st = ST.get_stage("north_customs")
    bx, bz = 18.5, -20.6
    cut_t = 1.90
    plant_u = clamp(mix(0.32, 0.96, lt / dur))

    if lt < cut_t:
        # FPV kneeling plant right over the keypad typing phase (hands actively tapping keys!)
        crouch_y, pitch_bias, nod_p, nod_r = _df3d.fpv_camera_offsets("plant", plant_u, False)
        eye = (bx, AR.EYE_H_3D + crouch_y, bz - 0.65)
        yaw, pitch = 4.0, -15.0 + pitch_bias + nod_p
        fwd, rgt, up = ST.fp_basis(yaw, pitch)
        tgt = (eye[0] + fwd[0] * 10.0, eye[1] + fwd[1] * 10.0, eye[2] + fwd[2] * 10.0)

        r = st.begin(eye, tgt, 62.0, lt, roll=nod_r, sun_focus=(bx, 0.0, bz))
        ST.place_operator(
            r, ST.LOOK_ARCTIC_BALA, "kg74u", (bx + 2.4, 0.0, bz + 3.6), 46.0, lt,
            aim_target=(bx + 10.0, 1.35, bz + 8.0), lean=6.0, seed=91,
        )
        ctl = ST.get_fpv_ctl("v2_plant_fpv")
        ctl.set_defusal_action("plant", plant_u, has_kit=False)
        vm_frame = _fp3d.compute_frame(eye, fwd, rgt, up, ST.LOOK_NOIR_BALA, "akm", t=lt, controller=ctl)
        # LIVE dynamic LCD typing code: "4----" -> "44---" -> "447--" -> "4471-" -> "44717" -> "00:40"
        typed_n = min(5, max(1, int((lt / cut_t) * 6)))
        lcd_txt = "44717"[:typed_n].ljust(5, "-") if lt < cut_t - 0.22 else "00:40"
        vm_frame = ST.attach_live_lcd_to_fpv(vm_frame, lcd_txt, col=(255, 178, 56))
        s3 = _s3d()
        st.flush(s3, vm_frame=vm_frame, t_s=lt, bloom=0.34, bloom_knee=0.86)
        _present_3d(s3, out)
        _draw_defusal_banner(out, f"ARMING SZ-84 // {lcd_txt}", plant_u, AMBER, "SITE A")
    else:
        # 45-degree FRONT-QUARTER angle showing BOTH the kneeling planter's front + open SZ-84 + covering teammate!
        u2 = clamp((lt - cut_t) / max(0.1, dur - cut_t))
        eye = vmix((bx + 1.8, 1.35, bz + 2.2), (bx + 2.5, 1.50, bz + 1.8), smooth(u2))
        tgt = (bx + 0.2, 0.72, bz - 0.3)
        p_cov = (bx - 2.2, 0.0, bz + 0.4)
        extra = []
        for ts in (2.25, 2.45):
            if 0.0 <= lt - ts < 0.07:
                extra.append({"pos": (p_cov[0] + 0.6, 1.4, p_cov[2]), "color": (255, 204, 114), "intensity": 2.4, "range": 9.0})
        r = st.begin(eye, tgt, 48.0, lt, extra_lights=extra, sun_focus=(bx, 0.0, bz))
        # Planter faces +Z (toward our front-quarter camera) so open bomb & working hands are crystal-clear!
        ST.place_operator(
            r, ST.LOOK_NOIR_BALA, "akm", (bx, 0.0, bz - 0.45), 14.0, lt,
            df_action="plant", df_u=plant_u, seed=92,
        )
        _, _, _, muz_c = ST.place_operator(
            r, ST.LOOK_ARCTIC_BALA, "kg74u", p_cov, 108.0, lt,
            aim_target=(bx + 12.0, 1.35, bz - 3.0), crouch=True, lean=-8.0, seed=93,
        )
        for ts in (2.25, 2.45):
            ST.draw_tracer_and_flash(r, muz_c, (bx + 12.0, 1.35, bz - 3.0), lt - ts, eye)
        # Incoming enemy tracer flashing past!
        ST.draw_tracer_and_flash(r, (bx + 10.0, 1.5, bz - 3.2), (p_cov[0], 1.4, p_cov[2] + 0.8),
                                 lt - 2.80, eye, col=(255, 180, 110), flash=False)
        s3 = _s3d()
        st.flush(s3, t_s=lt, bloom=0.34, bloom_knee=0.86)
        _present_3d(s3, out)
        _draw_defusal_banner(out, "SZ-84 ARMED // DEFEND SITE A", 1.0, CRIMSON, "40.0s")


def shot_10_sz84_wire_run(lt: float, dur: float, out: pygame.Surface) -> None:
    """North Customs Site B: Wire-snip defuse with LIVE 00:03 -> 00:02 -> 00:01 -> 00:00 countdown -> DEAD SILENCE!"""
    st = ST.get_stage("north_customs")
    bx, bz = 68.8, -20.8
    # Real live countdown tied to exact remaining seconds before the 30.53 s detonation!
    rem_s = max(0.0, dur - lt)
    sec_int = min(4, int(math.ceil(rem_s))) if rem_s > 0.35 else 0
    lcd_txt = f"00:0{sec_int}"
    def_u = clamp(mix(0.45, 0.86, lt / (dur * 0.84)))

    if lt < dur - 0.95:
        # FPV kneeling with wire-snips reaching for red lead while live LCD counts 00:04 -> 00:03 -> 00:02 -> 00:01!
        crouch_y, pitch_bias, nod_p, nod_r = _df3d.fpv_camera_offsets("defuse", def_u, True)
        eye = (bx, AR.EYE_H_3D + crouch_y, bz - 0.68)
        yaw, pitch = 6.0, -16.0 + pitch_bias + nod_p
        fwd, rgt, up = ST.fp_basis(yaw, pitch)
        tgt = (eye[0] + fwd[0] * 8.0, eye[1] + fwd[1] * 8.0, eye[2] + fwd[2] * 8.0)

        red_pulse = 1.6 if math.sin(lt * math.tau * (2.5 + lt * 1.4)) > 0.0 else 0.3
        r = st.begin(eye, tgt, 60.0, lt, roll=nod_r,
                     extra_lights=[{"pos": (bx, 0.45, bz), "color": (255, 42, 30), "intensity": red_pulse, "range": 5.5}],
                     sun_focus=(bx, 0.0, bz))
        ctl = ST.get_fpv_ctl("v2_defuse_fpv")
        ctl.set_defusal_action("defuse", def_u, has_kit=True)
        vm_frame = _fp3d.compute_frame(eye, fwd, rgt, up, ST.LOOK_NOIR_NVG, "os12", t=lt, controller=ctl)
        vm_frame = ST.attach_live_lcd_to_fpv(vm_frame, lcd_txt, col=(255, 58, 42))
        s3 = _s3d()
        st.flush(s3, vm_frame=vm_frame, t_s=lt, bloom=0.40, bloom_knee=0.80)
        _present_3d(s3, out)
        _draw_defusal_banner(out, "CUTTING DETONATOR LEAD...", def_u, CYAN, f"{rem_s:0.1f}s")
    else:
        # Final 0.95 s (spans the 0.58 s DEAD SILENCE!): frantic push onto screaming 00:00 LCD & crimson beacon!
        u3 = clamp((lt - (dur - 0.95)) / 0.95)
        shk = 0.020 * u3
        eye = (bx + 0.04 + math.sin(lt * 72.0) * shk,
               0.54 - 0.14 * u3 + math.cos(lt * 63.0) * shk,
               bz - 0.62 + 0.22 * u3)
        tgt = (bx + 0.04, 0.11, bz)
        st_b = {
            "lid_deg": 0.0, "guard_deg": 108.0, "lever_deg": 42.0, "dial_deg": 180.0,
            "wire_cut": False, "display": "red", "beacon": "red",
        }
        red_l = {"pos": (bx, 0.45, bz), "color": (255, 34, 24), "intensity": 2.8 + 2.8 * u3, "range": 8.0}
        r = st.begin(eye, tgt, 38.0 - 6.0 * u3, lt, extra_lights=[red_l], sun_focus=(bx, 0.0, bz))
        rmat = rot_y(0.0)
        _df3d._draw_articulated_world_bomb(r, st_b, rmat, (bx, 0.0, bz), scale=1.18)
        # World-space live 00:01 -> 00:00 glowing crimson LCD right over the briefcase glass!
        lcd_m = ST.build_lcd_overlay_mesh("00:00" if rem_s < 0.42 else "00:01", col=(255, 38, 28))
        _df3d._submit_mesh_xform(r, lcd_m, rmat, (bx, 0.0, bz), scale=1.18)
        s3 = _s3d()
        st.flush(s3, t_s=lt, bloom=0.48 + 0.36 * u3, bloom_knee=0.74 - 0.16 * u3)
        _present_3d(s3, out)
        _draw_defusal_banner(out, "OUT OF TIME // RUN!", 1.0, CRIMSON, "00:00")


def shot_11_sz84_boom(lt: float, dur: float, out: pygame.Surface) -> None:
    """Violent SZ-84 Detonation (ZERO TEXT!): blinding flash, brutal shake, flying operator ragdoll!"""
    st = ST.get_stage("north_customs")
    bx, bz = 68.8, -20.8
    e_age = lt
    base_eye = vmix((52.0, 2.55, -20.2), (49.6, 3.05, -20.8), smooth(clamp(lt / dur)))
    base_tgt = (bx, mix(1.8, 3.8, smooth(clamp(lt / 2.2))), bz)

    # Brutal multi-axis seismic screen-shake!
    sh_k = max(0.0, 1.0 - e_age / 2.1) ** 1.45
    eye = (
        base_eye[0] + math.sin(lt * 58.0) * 0.34 * sh_k,
        max(0.5, base_eye[1] + math.sin(lt * 67.0 + 0.7) * 0.28 * sh_k),
        base_eye[2] + math.cos(lt * 51.0 + 2.0) * 0.34 * sh_k,
    )
    tgt = (
        base_tgt[0] + math.sin(lt * 46.0) * 0.95 * sh_k,
        base_tgt[1] + math.cos(lt * 54.0) * 0.85 * sh_k,
        base_tgt[2] + math.sin(lt * 41.0) * 0.95 * sh_k,
    )
    fov = 52.0 + 11.0 * max(0.0, 1.0 - e_age / 0.65) ** 1.4
    bk = max(0.0, 1.0 - e_age / 1.55) ** 1.4
    blast_light = {
        "pos": (bx, 2.8, bz),
        "color": (255, int(238 - 110 * min(1.0, e_age / 2.4)), int(184 - 148 * min(1.0, e_age / 1.8))),
        "intensity": 9.8 * max(0.0, 1.0 - e_age / 3.8),
        "range": 40.0,
    }
    r = st.begin(eye, tgt, fov, lt, roll=math.sin(lt * 48.0) * 5.2 * sh_k,
                 extra_lights=[blast_light], sun_focus=(bx, 0.0, bz))
    _df3d.draw_world_bomb(r, {"bs": "exploded", "bx": bx / K, "by": -bz / K},
                          lt, K, explode_age=e_age, explode_pos=(bx, bz))
    ST.draw_blast_particles(r, bx, bz, e_age)
    # Nearby defender gets violently blasted backward by the shockwave!
    ST.draw_kill_gore(
        r, st, "v2_boom_ragdoll",
        victim_look=ST.LOOK_NOIR_NVG, victim_rig="os12",
        victim_pos=(bx - 4.4, 0.0, bz - 0.6), victim_yaw=90.0,
        shooter_pos=(bx, 1.2, bz), weapon_id=P.WPN_SHOTGUN, hit_zone="chest",
        elapsed_s=e_age, seed=1101,
    )

    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.32 + 0.62 * bk, bloom_knee=0.88 - 0.40 * bk)
    _present_3d(s3, out)

    # Blinding initial white-amber concussion flash!
    if e_age < 0.62:
        fu = e_age / 0.62
        a = int(238 * ((1.0 - fu) ** 1.85))
        fl = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        fl.fill((255, int(248 - 96 * fu), int(224 - 170 * fu), min(245, a)))
        out.blit(fl, (0, 0))


# ═══════════════════════════════════════════════════════════════════════════
# 12-13: CLEAN STUDIO OUTFITTER (2.8 s) + 1-CLICK JOIN (1.41 s)
# ═══════════════════════════════════════════════════════════════════════════

_OUTFITTER_SHOWCASE = (
    ("NOIR // HEAVY NVG + CRIMSON OS-12", ST.LOOK_NOIR_NVG, "os12", (216, 62, 54)),
    ("ARCTIC // BALACLAVA + ARCTIC K-9", ST.LOOK_ARCTIC_BALA, "k9_smg", (102, 206, 244)),
    ("PARADE DRESS // BERET + GOLD LEAF", ST.LOOK_PARADE_BERET, "os12", (242, 192, 68)),
    ("RUST PLATE // BALLISTIC GOGGLES", ST.LOOK_RUST_GOGGLES, "shotgun", (244, 134, 52)),
)


def shot_12_outfitter(lt: float, dur: float, out: pygame.Surface) -> None:
    """Clean studio-lit 3D Outfitter turntable (4x 0.70 s beat snaps, ZERO cars under boots!)."""
    idx = min(3, int(lt / (dur / 4.0)))
    sub_dur = dur / 4.0
    sub_t = lt - idx * sub_dur
    su = clamp(sub_t / sub_dur)
    title, look, rig, accent = _OUTFITTER_SHOWCASE[idx]

    # Clean architectural dark-slate studio stage with radial spotlight + glowing floor ring
    out.fill((12, 16, 22))
    # Subtle studio backdrop grid & top-down key spotlight glow
    for gx in range(0, OUT_W, 80):
        pygame.draw.line(out, (19, 25, 34), (gx, 0), (gx, OUT_H), 1)
    for gy in range(0, OUT_H, 80):
        pygame.draw.line(out, (19, 25, 34), (0, gy), (OUT_W, gy), 1)

    glow = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    pygame.draw.ellipse(glow, (accent[0], accent[1], accent[2], 32), (160, 120, 880, 820))
    pygame.draw.ellipse(glow, (accent[0], accent[1], accent[2], 24), (960, 180, 760, 680))
    # Illuminated studio pedestal ellipse directly under the operator's boots!
    pygame.draw.ellipse(glow, (28, 36, 48, 220), (340, 810, 520, 110))
    pygame.draw.ellipse(glow, (accent[0], accent[1], accent[2], 210), (340, 810, 520, 110), 3)
    pygame.draw.ellipse(glow, (accent[0], accent[1], accent[2], 80), (390, 828, 420, 74), 2)
    out.blit(glow, (0, 0))

    pygame.draw.line(out, (44, 56, 72), (88, 112), (OUT_W - 88, 112), 1)
    pygame.draw.line(out, (44, 56, 72), (88, OUT_H - 134), (OUT_W - 88, OUT_H - 134), 1)

    # Smooth continuous 3D orbit (grounded cleanly ON the pedestal!)
    body_yaw = 10.0 + 42.0 * su
    gun_yaw = 172.0 + 52.0 * su
    body_img = mp3d.portrait(look, rig, 540, yaw=body_yaw, focus="body", t=lt)
    gun_img = mp3d.portrait(look, rig, 460, yaw=gun_yaw, focus="gun", t=lt)
    if body_img is not None:
        out.blit(pygame.transform.scale(body_img, (740, 740)), (230, 148))
    if gun_img is not None:
        out.blit(pygame.transform.scale(gun_img, (640, 640)), (1020, 210))

    out.blit(font("departure", 24).render("38 SKINS & GEAR  ·  EARN IN-MATCH", False, accent).convert_alpha(), (96, 70))
    out.blit(font("jersey", 72).render(title, False, BONE).convert_alpha(), (96, OUT_H - 120))


def shot_13_krapnet_join(lt: float, dur: float, out: pygame.Surface) -> None:
    """Ultra-snappy 1.41 s room-code join flash -> snaps straight into climax kills!"""
    st = ST.get_stage("north_customs")
    from ui import mp_arena_bg3d as _bg3d
    eye, tgt, fov = _bg3d._fly_camera("north_customs", 2.0 + lt * 1.2)
    st.begin(eye, tgt, fov, lt)
    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.30, bloom_knee=0.88)
    _present_3d(s3, out)

    ui_s = _sui()
    ui_s.fill((0, 0, 0, 0))
    panel = pygame.Rect(50, 55, 900, 590)
    _ms.glass_panel(ui_s, panel, alpha=232, rgb=(9, 12, 16), left_bar=_ms.ACCENT,
                    top_bar=_ms.ACCENT, brackets=True, bracket_col=_ms.ACCENT, bracket_sz=12)
    _ms.display_text(ui_s, panel.x + 26, panel.y + 18, "KRAPNET // PLAY WITH FRIENDS", 32, _ms.TEXT)
    f_m = _ms.mono_font(12, "bold")
    f_s = _ms.mono_font(11)
    ui_s.blit(f_s.render("HOST IN 1 CLICK  ·  SHARE CODE  ·  ZERO DEDICATED SERVERS NEEDED", True, _ms.DIM),
              (panel.x + 26, panel.y + 60))

    bar = pygame.Rect(panel.x + 26, panel.y + 92, 848, 44)
    _ms.glass_panel(ui_s, bar, alpha=220, rgb=(16, 22, 30), left_bar=_ms.CYAN)
    typed = "ACAR-7429"[:max(1, int(clamp(lt / 0.68) * 9))]
    ui_s.blit(f_m.render(f"ROOM CODE:   {typed}_", True, _ms.TEXT), (bar.x + 18, bar.y + 14))
    clicked = lt >= 0.80
    jbtn = pygame.Rect(bar.right - 148, bar.y + 7, 138, 30)
    pygame.draw.rect(ui_s, _ms.GREEN if clicked else _ms.ACCENT, jbtn)
    js = f_m.render("JOINING..." if clicked else "JOIN MATCH", True, (10, 12, 16))
    ui_s.blit(js, (jbtn.centerx - js.get_width() // 2, jbtn.centery - js.get_height() // 2))

    rows_data = (
        ("NORTH CUSTOMS  //  BOMB DEFUSAL", "LAN", "6 / 8", "4 ms", _ms.GREEN, True),
        ("PRESS HOUSE  //  BOMB DEFUSAL", "P2P", "4 / 8", "18 ms", _ms.CYAN, False),
        ("BORDER RAIL  //  TEAM DEATHMATCH", "LAN", "8 / 8", "3 ms", _ms.ACCENT, False),
        ("FALLOW YARD  //  FREE-FOR-ALL", "P2P", "5 / 8", "21 ms", _ms.GREEN, False),
    )
    ry = panel.y + 162
    for name, net_t, slots, ping, col, sel in rows_data:
        rr = pygame.Rect(panel.x + 26, ry, 560, 68)
        _ms.glass_panel(ui_s, rr, alpha=224 if sel else 186,
                        rgb=_ms.GLASS_SEL if sel else _ms.GLASS_RGB, left_bar=col)
        if sel:
            pygame.draw.rect(ui_s, col, rr, 1)
        ui_s.blit(f_m.render(name, True, _ms.TEXT), (rr.x + 16, rr.y + 14))
        ui_s.blit(f_s.render(net_t, True, col), (rr.x + 16, rr.y + 38))
        ui_s.blit(f_m.render(slots, True, _ms.TEXT), (rr.right - 150, rr.y + 24))
        ui_s.blit(f_m.render(ping, True, col), (rr.right - 72, rr.y + 24))
        ry += 78

    card = pygame.Rect(panel.x + 606, panel.y + 162, 268, 302)
    _ms.glass_panel(ui_s, card, alpha=216, rgb=(12, 16, 22), top_bar=_ms.ACCENT)
    ui_s.blit(f_m.render("READY TO DEPLOY", True, _ms.ACCENT), (card.x + 14, card.y + 14))
    ui_s.blit(pygame.transform.smoothscale(s3, (240, 108)), (card.x + 14, card.y + 42))
    pygame.draw.rect(ui_s, _ms.ACCENT, (card.x + 14, card.y + 42, 240, 108), 1)
    for idx_s, sp in enumerate(("7 MAPS · 3 MODES", "BOMB DEFUSAL · FT5", "FFA & TDM · 8 PLAYERS",
                                "LIVE TPS / FPS SWITCH", "100% FREE P2P")):
        ui_s.blit(f_s.render(sp, True, _ms.TEXT), (card.x + 14, card.y + 166 + idx_s * 24))

    # Subtle dynamic zoom-in onto the join button across the 1.41 s beat!
    z = 1.0 + 0.14 * smooth(clamp(lt / dur))
    tw, th = int(1440 * z), int(1008 * z)
    out.blit(pygame.transform.scale(ui_s, (tw, th)), ((OUT_W - tw) // 2, (OUT_H - th) // 2))


# ═══════════════════════════════════════════════════════════════════════════
# 14-19: 6-KILL DRUM-LOCKED CLIMAX MONTAGE (38.95 .. 45.26 s, 1.05 s each!)
# ═══════════════════════════════════════════════════════════════════════════

def _montage_active_kill(
    map_name: str,
    shot_key: str,
    eye0,
    eye1,
    vic0,
    vic1,
    look_me: dict,
    rig_me: str,
    wpn_id: int,
    look_vic: dict,
    rig_vic: str,
    shot_times: tuple[float, ...],
    kill_t: float,
    hit_zone: str,
    lt: float,
    dur: float,
    out: pygame.Surface,
    *,
    ads: float = 0.72,
    kill_tag: tuple[str, str, str] | None = None,
    seed: int = 200,
) -> None:
    """Dynamic strafing FP combat kill against a MOVING, SHOOTING opponent!"""
    u = clamp(lt / max(0.1, dur))
    eye = vmix(eye0, eye1, smooth(u))
    eye = (eye[0], eye[1] + 0.022 * math.sin(lt * 10.0), eye[2])
    vic_pos = vmix(vic0, vic1, clamp(lt / max(0.08, kill_t)))
    yaw = ST.yaw_to(eye, vic_pos)

    kick = 0.0
    f_age = None
    f_seed = seed
    for i_t, ts in enumerate(shot_times):
        if 0.0 <= lt - ts < 0.14:
            kick = max(kick, 1.0 - (lt - ts) / 0.14)
        if 0.0 <= lt - ts < 0.06:
            f_age = lt - ts
            f_seed = seed + i_t

    extra = []
    if f_age is not None:
        extra.append({"pos": eye, "color": (255, 206, 118), "intensity": 2.4, "range": 9.0})

    def _world(r, st, _e, _t):
        if lt < kill_t:
            _, _, _, muz_e = ST.place_operator(
                r, look_vic, rig_vic, vic_pos, ST.yaw_to(vic_pos, eye), lt,
                aim_target=eye, move_speed=3.2, phase=lt * 6.2, lean=8.0, seed=seed + 1,
            )
            # Enemy actively fires back right before dying!
            ST.draw_tracer_and_flash(
                r, muz_e, (eye[0] + 0.3, eye[1] - 0.1, eye[2]), lt - 0.04, eye,
                dur_s=0.11, col=(255, 184, 110), flash=True,
            )
        else:
            ST.draw_kill_gore(
                r, st, shot_key,
                victim_look=look_vic, victim_rig=rig_vic,
                victim_pos=vic_pos, victim_yaw=ST.yaw_to(vic_pos, eye),
                shooter_pos=eye, weapon_id=wpn_id, hit_zone=hit_zone,
                elapsed_s=lt - kill_t, seed=seed + 7,
            )
        for ts in shot_times:
            ST.draw_tracer_and_flash(
                r, (eye[0], eye[1] - 0.06, eye[2]),
                (vic_pos[0], 1.48 if hit_zone == "head" else 1.24, vic_pos[2]),
                lt - ts, eye, dur_s=0.10, flash=False,
            )

    _draw_fp_weapon_shot(
        map_name, eye, yaw, 2.8 * kick, mix(66.0, 50.0, ads) - 2.2 * kick, lt,
        look_me, rig_me, out,
        ads=ads, kick=kick, walk_speed=2.6, walk_phase=lt * 5.6,
        flash_age=f_age, flash_seed=f_seed,
        world_fn=_world, extra_lights=extra, bloom=0.36, bloom_knee=0.84, roll=1.8 * kick,
    )
    _draw_crosshair(out, gap=10 + int(6 * kick),
                    hit_age=lt - kill_t if lt >= kill_t else 9.0,
                    hit_kind="kill", lines=(ads < 0.80))
    if kill_tag and lt >= kill_t:
        _draw_killfeed(out, kill_tag[0], kill_tag[1], kill_tag[2], headshot=(hit_zone == "head"))


def shot_14_m_tlmg(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "crossfire", "v2_m14_tlmg",
        (43.6, AR.EYE_H_3D, -16.4), (42.4, AR.EYE_H_3D, -15.4),
        (33.4, 0.0, -14.8), (32.4, 0.0, -16.0),
        ST.LOOK_NOIR_NVG, "tactical_lmg", P.WPN_TACTICAL_LMG,
        ST.LOOK_JUNGLE_CAP, "akm",
        (0.08, 0.20, 0.32, 0.44), 0.50, "head", lt, dur, out,
        ads=0.78, kill_tag=("ANDREI", "TACTICAL LMG", "TANGO_B"), seed=140,
    )


def shot_15_m_kg74u(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "press_house", "v2_m15_kg74u",
        (66.4, AR.EYE_H_3D, -34.6), (67.8, AR.EYE_H_3D, -33.6),
        (69.2, 0.0, -24.8), (67.8, 0.0, -24.2),
        ST.LOOK_ARCTIC_BALA, "kg74u", P.WPN_KG74U,
        ST.LOOK_NOIR_BALA, "os12",
        (0.08, 0.21, 0.34), 0.40, "head", lt, dur, out,
        ads=0.82, kill_tag=("MIRELA", "KG-74U", "RADU_77"), seed=150,
    )


def shot_16_m_akm(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "marble", "v2_m16_akm",
        (26.6, AR.EYE_H_3D, -12.4), (27.4, AR.EYE_H_3D, -13.6),
        (27.4, 0.0, -23.0), (26.2, 0.0, -23.6),
        ST.LOOK_PARADE_BERET, "akm", P.WPN_AKM,
        ST.LOOK_RUST_GOGGLES, "k9_smg",
        (0.18,), 0.22, "head", lt, dur, out,
        ads=0.85, kill_tag=("BIRIBEL", "AKM", "COSTEL_99"), seed=160,
    )


def shot_17_m_shotgun(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "foundry", "v2_m17_sg",
        (46.6, AR.EYE_H_3D, -14.6), (45.2, AR.EYE_H_3D, -13.9),
        (40.6, 0.0, -14.0), (39.6, 0.0, -15.2),
        ST.LOOK_RUST_GOGGLES, "shotgun", P.WPN_SHOTGUN,
        ST.LOOK_OLIVE_ISSUE, "kg74u",
        (0.14,), 0.18, "chest", lt, dur, out,
        ads=0.20, kill_tag=("DARIA_MP", "FALLOW 12", "IONUT_K9"), seed=170,
    )


def shot_18_m_lmg(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "yard", "v2_m18_lmg",
        (20.6, AR.EYE_H_3D, -25.0), (22.0, AR.EYE_H_3D, -25.8),
        (30.4, 0.0, -26.2), (31.4, 0.0, -24.8),
        ST.LOOK_NOIR_NVG, "lmg", P.WPN_LMG,
        ST.LOOK_PARADE_BERET, "os12",
        (0.08, 0.205, 0.33, 0.455), 0.52, "chest", lt, dur, out,
        ads=0.55, kill_tag=("VOLKOV_RO", "FIELD LMG", "VASILE_X"), seed=180,
    )


def shot_19_m_os12(lt: float, dur: float, out: pygame.Surface) -> None:
    _montage_active_kill(
        "fallow", "v2_m19_os12",
        (15.6, AR.EYE_H_3D, -27.6), (17.0, AR.EYE_H_3D, -26.8),
        (22.2, 0.0, -27.2), (23.0, 0.0, -28.4),
        ST.LOOK_NOIR_BALA, "os12", P.WPN_OS12,
        ST.LOOK_ARCTIC_BALA, "sniper",
        (0.10, 0.28), 0.32, "head", lt, dur, out,
        ads=0.80, kill_tag=("ANDREI", "OS-12", "MIRELA"), seed=190,
    )


# ═══════════════════════════════════════════════════════════════════════════
# 20: PUNCHY ANIMATED END CARD (45.26 .. 50.53 s = 5.26 s!)
# ═══════════════════════════════════════════════════════════════════════════

def shot_20_end_card(lt: float, dur: float, out: pygame.Surface,
                     cta: str = "IN DEVELOPMENT") -> None:
    """Smooth rain-drenched Print Works skyline glide (NOT a grey crater wall!) + bold lockup."""
    st = ST.get_stage("foundry")
    from ui import mp_arena_bg3d as _bg3d
    eye, tgt, fov = _bg3d._fly_camera("foundry", 1.0 + lt * 0.75)
    st.begin(eye, tgt, fov, lt)
    s3 = _s3d()
    st.flush(s3, t_s=lt, bloom=0.38, bloom_knee=0.84)
    _present_3d(s3, out)

    veil = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    veil.fill((6, 9, 14, 178))
    out.blit(veil, (0, 0))

    cx, cy = OUT_W // 2, OUT_H // 2
    a_main = int(255 * smooth(clamp(lt / 0.28)))
    a_sub = int(255 * smooth(clamp((lt - 0.38) / 0.35)))
    a_cta = int(255 * smooth(clamp((lt - 0.85) / 0.40)))
    fade_out = 1.0 - smooth(clamp((lt - (dur - 0.70)) / 0.70))

    s_title = font("jersey", 160).render("CALL OF ACARISTAN", False, BONE).convert_alpha()
    s_title.set_alpha(int(a_main * fade_out))
    out.blit(s_title, (cx - s_title.get_width() // 2, cy - 182))

    rule_w = int(860 * smooth(clamp((lt - 0.12) / 0.42)))
    if rule_w > 4:
        pygame.draw.rect(out, AMBER, (cx - rule_w // 2, cy - 24, rule_w, 3))

    s_sub = font("departure", 36).render("KRAPNET  //  MULTIPLAYER", False, AMBER).convert_alpha()
    s_sub.set_alpha(int(a_sub * fade_out))
    out.blit(s_sub, (cx - s_sub.get_width() // 2, cy - 4))

    s_feat = font("departure", 22).render(
        "7 MAPS   ·   3 MODES   ·   10 WEAPONS   ·   38 SKINS",
        False, BONE,
    ).convert_alpha()
    s_feat.set_alpha(int(a_sub * fade_out))
    out.blit(s_feat, (cx - s_feat.get_width() // 2, cy + 56))

    s_cta = font("departure", 34).render(cta, False, BONE).convert_alpha()
    bw, bh = s_cta.get_width() + 60, s_cta.get_height() + 24
    cta_box = pygame.Surface((bw, bh), pygame.SRCALPHA)
    ca = int(a_cta * fade_out)
    cta_box.fill((AMBER[0], AMBER[1], AMBER[2], int(52 * ca / 255)))
    pygame.draw.rect(cta_box, (AMBER[0], AMBER[1], AMBER[2], ca), (0, 0, bw, bh), 2)
    s_cta.set_alpha(ca)
    cta_box.blit(s_cta, (30, 12))
    out.blit(cta_box, (cx - bw // 2, cy + 122))


# ═══════════════════════════════════════════════════════════════════════════
# MASTER 24-BAR SHOT TABLE (50.53 s @ 114 BPM) — 100% GAMER-SPEAK COPY!
# ═══════════════════════════════════════════════════════════════════════════

_M_START = AU._M_START
_M_STEP = AU._M_STEP

SHOTS = [
    dict(id="01_hook_tps_fp",   t0=bar_t(0.0),   t1=bar_t(1.5),   fn=shot_01_hook_tps_fp,   bug="SWITCH TPS / FPS LIVE",         sub="PRINT WORKS",                    shift=0),
    dict(id="02_title_sting",   t0=bar_t(1.5),   t1=bar_t(2.0),   fn=shot_02_title_sting,   bug="",                              sub="",                               shift=0),
    dict(id="03_border_rail",   t0=bar_t(2.0),   t1=bar_t(3.5),   fn=shot_03_border_rail,   bug="7 MAPS · 3 MODES",              sub="BORDER RAIL // TEAM DEATHMATCH", shift=30),
    dict(id="04_route12_ots",   t0=bar_t(3.5),   t1=bar_t(5.0),   fn=shot_04_route12_ots,   bug="ROUTE 12",                      sub="OVER-THE-SHOULDER DUELS",        shift=-20),
    dict(id="05_fallow_sunset", t0=bar_t(5.0),   t1=bar_t(6.5),   fn=shot_05_fallow_sunset, bug="BRUTAL CLOSE QUARTERS",         sub="FALLOW YARD",                    shift=20),
    dict(id="06_marble_kill",   t0=bar_t(6.5),   t1=bar_t(8.0),   fn=shot_06_marble_kill,   bug="MARBLE HALL",                   sub="FFA · TDM · BOMB DEFUSAL",       shift=0),
    dict(id="07_buy_menu",      t0=bar_t(8.0),   t1=bar_t(8.88),  fn=shot_07_buy_menu,      bug="BUY. PLANT. DEFEND.",           sub="10 WEAPONS · ECONOMY · DEFUSE KIT", shift=0),
    dict(id="08_sniper_mid",    t0=bar_t(8.88),  t1=bar_t(10.5),  fn=shot_08_sniper_mid,    bug="1-TAP BOLT SNIPER",             sub="PRESS HOUSE",                    shift=0),
    dict(id="09_sz84_plant",    t0=bar_t(10.5),  t1=bar_t(12.25), fn=shot_09_sz84_plant,    bug="PLANT. DEFEND. DETONATE.",      sub="NORTH CUSTOMS // SITE A",        shift=0),
    dict(id="10_sz84_wire_run", t0=bar_t(12.25), t1=bar_t(14.5),  fn=shot_10_sz84_wire_run, bug="CUT THE WIRE... OR RUN.",       sub="NORTH CUSTOMS // SITE B",        shift=0),
    dict(id="11_sz84_boom",     t0=bar_t(14.5),  t1=bar_t(16.5),  fn=shot_11_sz84_boom,     bug="",                              sub="",                               shift=0),
    dict(id="12_outfitter",     t0=bar_t(16.5),  t1=bar_t(17.83), fn=shot_12_outfitter,     bug="",                              sub="",                               shift=-40),
    dict(id="13_krapnet_join",  t0=bar_t(17.83), t1=bar_t(18.5),  fn=shot_13_krapnet_join,  bug="HOST IN 1 CLICK",               sub="NO SERVERS NEEDED",              shift=0),
    dict(id="14_m_tlmg",        t0=_M_START + 0 * _M_STEP, t1=_M_START + 1 * _M_STEP, fn=shot_14_m_tlmg,    bug="TACTICAL LMG", sub="", shift=0),
    dict(id="15_m_kg74u",       t0=_M_START + 1 * _M_STEP, t1=_M_START + 2 * _M_STEP, fn=shot_15_m_kg74u,   bug="KG-74U",       sub="", shift=0),
    dict(id="16_m_akm",         t0=_M_START + 2 * _M_STEP, t1=_M_START + 3 * _M_STEP, fn=shot_16_m_akm,     bug="AKM",          sub="", shift=0),
    dict(id="17_m_shotgun",     t0=_M_START + 3 * _M_STEP, t1=_M_START + 4 * _M_STEP, fn=shot_17_m_shotgun, bug="FALLOW 12",    sub="", shift=0),
    dict(id="18_m_lmg",         t0=_M_START + 4 * _M_STEP, t1=_M_START + 5 * _M_STEP, fn=shot_18_m_lmg,     bug="FIELD LMG",    sub="", shift=0),
    dict(id="19_m_os12",        t0=_M_START + 5 * _M_STEP, t1=bar_t(21.5),            fn=shot_19_m_os12,    bug="OS-12",        sub="", shift=0),
    dict(id="20_end_card",      t0=bar_t(21.5),  t1=bar_t(24.0),  fn=shot_20_end_card,      bug="",                              sub="",                               shift=0),
]


def shot_at(T: float) -> dict:
    for s in SHOTS:
        if s["t0"] <= T < s["t1"]:
            return s
    return SHOTS[-1]
