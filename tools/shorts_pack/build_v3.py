"""Call of Acaristan — YouTube Shorts Pack v3 (60 fps, Native 9:16 3D, Zero Recycling).

Every Short has:
  - 100% bespoke footage freshly staged/captured for THAT Short (zero recycled
    trailer clips, zero cross-Short clip reuse).
  - Full-bleed native 9:16 3D rendering (540x960 GL -> 1080x1920), full-bleed
    wipes, or sleek hardware framing (zero tiny boxes in dead black voids).
  - Unique visual identity, kinetic typography, and live-motion end slams.
  - Single-spine BPM-locked OST (exact tempos from tools/ost/album.py) + studio
    procedural/game SFX + real VO synced to exact frames + -1.8 dB headroom.
  - Honest pre-release CTAs (game is in development / coming soon).

Usage:
    python tools/shorts_pack/build_v3.py             # build all 6 + storyboards
    python tools/shorts_pack/build_v3.py 1 2 5       # build selected shorts
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np      # noqa: E402
import pygame           # noqa: E402
import v3_core as C     # noqa: E402
import v3_stages as S   # noqa: E402

W, H, FPS = C.W, C.H, C.FPS
OUT = C.OUT_DIR
RAW = C.RAW_V3
AUDIO = C.AUDIO_V3
AUDIT = C.AUDIT_V3

VO_BALACEANU_007 = C.VOICE_DIR / "Balaceanu" / "VO_007.wav"
VO_BODI_221 = C.VOICE_DIR / "Bodi" / "VO_221.wav"


def _crop_inner(src: pygame.Surface, top: float = 0.11, bot: float = 0.80, left: float = 0.0, right: float = 1.0) -> pygame.Surface:
    sw, sh = src.get_size()
    x0 = int(round(sw * left))
    x1 = int(round(sw * right))
    y0 = int(round(sh * top))
    y1 = int(round(sh * bot))
    return src.subsurface((x0, y0, max(16, x1 - x0), max(16, y1 - y0)))


def _fit_wide_screen(dst: pygame.Surface, src: pygame.Surface, *, bg_tint: tuple[int, int, int] = (20, 32, 24), border: tuple[int, int, int] = C.PHOSPHOR, cy: int = 920) -> None:
    """Display full-width unclipped UI/terminal screen seamlessly over matching phosphor/metal backdrop."""
    dst.blit(C.bg_blur(src, bg_tint), (0, 0))
    sw, sh = src.get_size()
    tw = W
    th = int(round(tw * sh / float(max(1, sw))))
    img = pygame.transform.smoothscale(src, (tw, th))
    y0 = cy - th // 2
    dst.blit(img, (0, y0))
    pygame.draw.line(dst, border, (0, y0), (W, y0), 4)
    pygame.draw.line(dst, border, (0, y0 + th), (W, y0 + th), 4)


def _save_cover(surf: pygame.Surface, num: int) -> Path:
    p = OUT / f"thumb_0{num}.jpg"
    p.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(p))
    return p


def _draw_phone_hud_bar(
    dst: pygame.Surface,
    ext: str,
    typed: str,
    status: str,
    accent: tuple[int, int, int],
    *,
    wave_amp: float = 0.0,
    t: float = 0.0,
    y: int = 365,
) -> None:
    """Clean, large, readable diegetic rotary-line phosphor bar over 9:16 safehouse."""
    bw, bh = 860, 152
    box = pygame.Surface((bw, bh), pygame.SRCALPHA)
    pygame.draw.rect(box, (8, 12, 16, 212), (0, 0, bw, bh), border_radius=10)
    pygame.draw.rect(box, (*accent, 235), (0, 0, bw, bh), width=3, border_radius=10)
    pygame.draw.rect(box, (*accent, 255), (0, 0, 10, bh), border_radius=3)

    f_lbl = C.font("departure", 24)
    f_dig = C.font("departure", 56)
    box.blit(f_lbl.render(ext, False, accent).convert_alpha(), (28, 16))
    box.blit(f_lbl.render(status, False, C.BONE).convert_alpha(), (28, 106))

    # Crisp spaced digits [ 2  0  1  9 ]
    dig_s = "  ".join(list(typed.ljust(4, "_")))
    box.blit(f_dig.render(dig_s, False, C.WHITE).convert_alpha(), (28, 44))

    # Live voice/carrier waveform bars on right side
    wx0 = 495
    for k in range(22):
        h_norm = (0.14 + 0.86 * abs(math.sin(t * 16.0 + k * 0.72)) * abs(math.cos(t * 7.3 - k * 0.41))) * max(0.08, wave_amp)
        bh_k = max(6, int(86 * h_norm))
        bx = wx0 + k * 15
        by = bh // 2 - bh_k // 2
        pygame.draw.rect(box, (*accent, 235), (bx, by, 9, bh_k), border_radius=2)

    dst.blit(box, (W // 2 - bw // 2, y))


# ===========================================================================
# SHORT 1: 5 MONTHS AGO vs NOW (19.2 s — 8 exact bars @ 100 BPM 07_whiteout)
# ===========================================================================
def build_short_1() -> Path:
    t0_w = time.perf_counter()
    g = C.BarGrid(100.0, 4.0)  # 2.400 s/bar, 0.600 s/beat
    dur = g.bar(8.0)           # 19.200 s

    jul = C.ClipReader(RAW / "jul20_m1.mp4", fps=FPS, max_w=1000)
    dec = C.ClipReader(RAW / "dec26_m1.mp4", fps=FPS, max_w=1000)
    camp = S.Campaign916()

    # Single-spine BPM-locked audio: 07_whiteout.mp3 (100 BPM)
    mix = C.new_mix(dur)
    ost_intro = C.slice_ost_bars("07_whiteout.mp3", g, [(2.0, 4.0)], fade_in=0.05, fade_out=0.04)
    ost_intro_lp = C.lowpass_hz(ost_intro, 900.0, order=3)
    C.add_clip(mix, ost_intro_lp, 0.0, gain=0.52)
    # Full-bandwidth climax bars from 07_whiteout.mp3 at Bar 2 (4.8s) -> Bar 8 (19.2s)
    ost_main = C.slice_ost_bars("07_whiteout.mp3", g, [(24.0, 26.0), (36.0, 40.0)], fade_in=0.02, fade_out=1.1)
    C.add_clip(mix, ost_main, g.bar(2.0), gain=0.68)

    # Exact foley on July 20 (muffled lo-fi!) + Dec 2026 2.5D
    C.add_foley_json(mix, RAW / "jul20_m1.foley.json", at_s=0.0, src_start=0.5, src_dur=4.4, weapon="pistol", gain=0.45, seed=11)
    # Silence pocket + sharp riser into Bar 2 (2.5D) & Bar 3 (FULL 3D DROP!)
    C.silence(mix, g.bar(2.0) - 0.35, g.bar(2.0), fade=0.03)
    C.add_riser(mix, g.bar(2.0) - 0.55, 0.55, gain=0.68, seed=12)
    C.add_boom(mix, g.bar(2.0), gain=0.86, f0=118.0, f1=30.0)
    C.add_loop(mix, "rain.ogg", g.bar(2.0), g.bar(3.0), gain=0.22, fade=0.12)
    C.add_foley_json(mix, RAW / "dec26_m1.foley.json", at_s=g.bar(2.0), src_start=0.4, src_dur=2.3, weapon="pistol", gain=0.78, seed=13)

    # HUGE drop at Bar 3 (7.2s) — Full 3D Blizzard Rail Fight
    C.silence(mix, g.bar(3.0) - 0.32, g.bar(3.0), fade=0.025)
    C.add_riser(mix, g.bar(3.0) - 0.65, 0.65, gain=0.85, seed=14)
    C.add_boom(mix, g.bar(3.0), gain=1.08, f0=132.0, f1=26.0)
    C.add_loop(mix, "m6_wind_bed.ogg", g.bar(3.0), g.bar(4.0), gain=0.24, fade=0.1)
    for k, st_t in enumerate((0.28, 0.52, 0.88, 1.12, 1.48, 1.82)):
        C.add_clip(mix, C.studio_sfx("rifle", k), g.bar(3.0) + st_t, gain=0.74, pan=-0.12)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(3.0) + 1.52, gain=0.68)

    # Bar 4 (9.6s) — Grand Marble Palace Crane Shot
    C.add_whoosh(mix, g.bar(4.0) - 0.14, dur=0.26, gain=0.40, seed=15)
    for k, st_t in enumerate((0.35, 0.65, 1.05, 1.45, 1.85)):
        C.add_clip(mix, C.studio_sfx("rifle", k + 10), g.bar(4.0) + st_t, gain=0.76, pan=0.12)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(4.0) + 1.55, gain=0.65)

    # Bar 5 (12.0s) — Carpathian Gunship Rotor Pass
    C.add_whoosh(mix, g.bar(5.0) - 0.14, dur=0.26, gain=0.42, seed=16)
    C.add_loop(mix, "m8_heli.ogg", g.bar(5.0), g.bar(6.0), gain=0.44, fade=0.12)
    for k in range(7):
        C.add_clip(mix, C.studio_sfx("lmg", k), g.bar(5.0) + 0.18 + k * 0.24, gain=0.62, pan=-0.15)

    # Bar 6 (14.4s) — Golden-Hour 3D Multiplayer FPV
    C.add_whoosh(mix, g.bar(6.0) - 0.14, dur=0.26, gain=0.40, seed=17)
    for k, st_t in enumerate((0.42, 0.68, 1.18, 1.44, 1.72)):
        C.add_clip(mix, C.studio_sfx("rifle", k + 20), g.bar(6.0) + st_t, gain=0.78)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(6.0) + 1.48, gain=0.72)

    # Bar 7 (16.8s) — End Slam
    C.add_boom(mix, g.bar(7.0), gain=0.96, f0=108.0, f1=28.0)
    wav = C.master_wav(mix, AUDIO / "s01_v3.wav")

    out_mp4 = OUT / "01_5_months_vs_now.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    f3d = pygame.Surface((W, H))
    vig = C.draw_vignette(150, 185, 420, 520)
    cover_saved = False

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < g.bar(1.0):
            # Bar 0..1: FULL-BLEED VERTICAL LIVE WIPE (JULY 20 vs DEC 2026!) — clean HUD-free inner crop
            f_old = C.fit_cover(_crop_inner(jul.at(0.5 + t), 0.12, 0.72), W, H, focus_x=0.52, focus_y=0.50, zoom=1.08, nearest=True)
            f_new = C.fit_cover(_crop_inner(dec.at(0.4 + t), 0.12, 0.76), W, H, focus_x=0.50, focus_y=0.50, zoom=1.08)
            split = 0.50 + 0.32 * math.sin(t * 2.8 - 0.3)
            sx = C.wipe_vertical(cv, f_old, f_new, split, line_col=C.GOLD, line_w=7)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "5 MONTHS AGO", 230, t, family="oswald", size=96, color=C.BONE, stroke=7)
            C.slam_text(cv, "VS  NOW", 335, t - 0.25, family="oswald", size=104, color=C.GOLD, stroke=7)
            # Clean side date pills moving cleanly with halves
            if sx > 230:
                C.slide_tag(cv, "JUL 20, 2026", 48, 1340, t, accent=C.ASH, text_col=C.BONE, size=26)
            if sx < W - 260:
                C.slide_tag(cv, "DEC 2026", W - 48, 1340, t, accent=C.AMBER, text_col=C.GOLD, size=26, from_left=False)
            if not cover_saved and abs(t - 0.72) < 0.015:
                _save_cover(cv, 1)
                cover_saved = True
        elif t < g.bar(2.0):
            # Bar 1..2: FULL-BLEED JULY 20 FIRST COMMIT
            lt = t - g.bar(1.0)
            cv.blit(C.fit_cover(_crop_inner(jul.at(2.9 + lt), 0.12, 0.72), W, H, focus_x=0.52, focus_y=0.50, zoom=1.06 + 0.06 * (lt / 2.4), nearest=True), (0, 0))
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "JUL 20, 2026  //  FIRST COMMIT", 56, 210, lt, accent=C.ASH, size=26)
            C.slam_text(cv, "34 PYTHON FILES", 335, lt, family="oswald", size=88, color=C.BONE)
            C.slam_text(cv, "FLAT 2D  ·  ZERO 3D", 1420, lt - 0.12, family="departure", size=34, color=C.ASH)
        elif t < g.bar(3.0):
            # Bar 2..3: FULL-BLEED DEC 2026 2.5D OVERHAUL
            lt = t - g.bar(2.0)
            cv.blit(C.fit_cover(_crop_inner(dec.at(0.4 + lt), 0.12, 0.76), W, H, focus_x=0.50, focus_y=0.50, zoom=1.08 + 0.08 * (lt / 2.4)), (0, 0))
            if lt < 0.16:
                cv = C.apply_vhs_tear(cv, (0.16 - lt) * 4.5, i)
                C.shutter_flash(cv, (0.16 - lt) * 4.0)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "DEC 2026  //  2.5D REBUILD", 56, 210, lt, accent=C.AMBER, text_col=C.GOLD, size=26)
            C.slam_text(cv, "REAL WALLS & SHADOWS", 335, lt, family="oswald", size=82, color=C.GOLD)
            C.slam_text(cv, "SAME MISSION. SAME PYTHON.", 1420, lt - 0.1, family="departure", size=32, color=C.BONE)
        elif t < g.bar(4.0):
            # Bar 3..4: NATIVE 9:16 FULL 3D DROP — SNOWSTORM RAIL FIGHT
            lt = t - g.bar(3.0)
            S.render_train_corridor(f3d, lt, fpv=False)
            cv.blit(C.apply_shake(f3d, 14.0 * math.exp(-lt / 0.14), i) if lt < 0.25 else f3d, (0, 0))
            if lt < 0.16:
                C.shutter_flash(cv, (0.16 - lt) * 5.0)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "CUSTOM OPENGL 3.3 ENGINE", 56, 210, lt, accent=C.CRIMSON, size=26)
            C.slam_text(cv, "NOW IN FULL 3D", 335, lt, family="oswald", size=96, color=C.BONE)
            C.slam_text(cv, "ZERO UNITY  ·  ZERO GODOT", 1420, lt - 0.1, family="departure", size=32, color=C.GOLD)
        elif t < g.bar(5.0):
            # Bar 4..5: NATIVE 9:16 GRAND MARBLE PALACE CRANE SHOT
            lt = t - g.bar(4.0)
            camp.palace_crane(f3d, lt)
            cv.blit(f3d, (0, 0))
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 5.0)
            cv.blit(vig, (0, 0))
            cnt = int(34 + (551 - 34) * C.ease_out(lt / 1.4))
            C.slide_tag(cv, "LIVE CODEBASE GROWTH", 56, 210, lt, accent=C.GOLD, text_col=C.GOLD, size=26)
            C.slam_text(cv, f"{cnt} PYTHON FILES", 335, lt, family="oswald", size=94, color=C.GOLD)
            C.slam_text(cv, "317,775 LINES OF CODE", 1420, lt - 0.1, family="departure", size=34, color=C.BONE)
        elif t < g.bar(6.0):
            # Bar 5..6: NATIVE 9:16 CARPATHIAN GUNSHIP PASS
            lt = t - g.bar(5.0)
            camp.gunship_exterior(f3d, lt)
            cv.blit(f3d, (0, 0))
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "MISSION 8  //  GUNSHIP RUN", 56, 210, lt, accent=C.AMBER, size=26)
            C.slam_text(cv, "8 MISSIONS", 335, lt, family="oswald", size=102, color=C.BONE)
            C.slam_text(cv, "20 OST TRACKS  ·  446 VO LINES", 1420, lt - 0.1, family="departure", size=32, color=C.GOLD)
        elif t < g.bar(7.0):
            # Bar 6..7: NATIVE 9:16 GOLDEN-HOUR 3D MULTIPLAYER
            lt = t - g.bar(6.0)
            S.render_fallow_golden_fps(f3d, lt)
            cv.blit(f3d, (0, 0))
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "KRAPNET  //  P2P UDP", 56, 210, lt, accent=C.TEAL, text_col=C.TEAL, size=26)
            C.slam_text(cv, "REAL 3D MULTIPLAYER", 335, lt, family="oswald", size=88, color=C.TEAL)
            C.slam_text(cv, "7 ARENAS  ·  BOMB DEFUSAL  ·  FP/OTS", 1420, lt - 0.1, family="departure", size=29, color=C.BONE)
        else:
            # Bar 7..8: LIVE-MOTION END SLAM OVER MOVING GUNSHIP SKY!
            lt = t - g.bar(7.0)
            camp.gunship_exterior(f3d, 1.4 + lt * 0.45)
            C.draw_live_end_slam(
                cv, f3d, lt,
                kicker="34 FILES  ->  551 FILES  IN 5 MONTHS",
                tagline="CUSTOM PYTHON + OPENGL 3.3",
                cta="COMING SOON  ·  FOLLOW FOR UPDATES",
                accent=C.AMBER, dim=168,
            )
            if lt < 0.12:
                C.shutter_flash(cv, (0.12 - lt) * 4.5)
        if t < g.bar(7.0):
            C.draw_thin_progress(cv, t / dur, C.AMBER)
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_01.jpg",
                                    [0.5, 1.8, 3.0, 4.2, 5.6, 7.8, 8.8, 10.6, 12.8, 15.2, 16.2, 18.2])
    print(f"[DONE S01] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


# ===========================================================================
# SHORT 2: 3D FPS IN PYTHON — NO UNITY / GODOT / UNREAL (19.35 s @ 124 BPM)
# ===========================================================================
def build_short_2() -> Path:
    t0_w = time.perf_counter()
    g = C.BarGrid(124.0, 4.0)  # 1.9355 s/bar, 0.4839 s/beat
    dur = g.bar(10.0)          # 19.355 s

    tt = S.Turntable916()

    # Single-spine BPM-locked OST: 04_the_vostral.mp3 (124 BPM!)
    mix = C.new_mix(dur)
    ost = C.slice_ost_bars("04_the_vostral.mp3", g, [(8.0, 12.0), (24.0, 30.0)], fade_in=0.03, fade_out=1.1)
    C.add_clip(mix, ost, 0.0, gain=0.62)

    # Pass reveal electronic scan clicks on exact beats!
    for b_i in (2, 4, 6):
        C.add_sfx(mix, "m6_terminal_beep.ogg", g.beat(b_i), gain=0.58, rate=0.92 + b_i * 0.04)
        C.add_whoosh(mix, g.beat(b_i) - 0.10, dur=0.22, gain=0.34, seed=20 + b_i)
    C.add_boom(mix, g.bar(2.0), gain=0.88, f0=116.0, f1=28.0)

    # Bar 2..4: Arctic TPS -> [V] click -> FPS burst kill!
    t_arc = g.bar(2.0)
    C.add_sfx(mix, "m6_switch_click.ogg", t_arc + 1.85, gain=0.85)
    for k, st_t in enumerate((2.15, 2.33, 2.51, 2.75)):
        C.add_clip(mix, C.studio_sfx("rifle", k), t_arc + st_t, gain=0.80)
    C.add_sfx(mix, "m6_headshot.ogg", t_arc + 2.77, gain=0.76)

    # Bar 4..6: GL vs CPU Software live wipe shootout
    t_yd = g.bar(4.0)
    C.add_boom(mix, t_yd, gain=0.88, f0=112.0, f1=28.0)
    C.add_loop(mix, "m6_wind_bed.ogg", t_yd, g.bar(6.0), gain=0.22, fade=0.12)
    for k, st_t in enumerate((0.35, 0.72, 1.15, 1.68, 2.12, 2.65, 3.05)):
        C.add_clip(mix, C.studio_sfx("rifle", k + 15), t_yd + st_t, gain=0.74)
    C.add_sfx(mix, "m6_headshot.ogg", t_yd + 2.68, gain=0.70)

    # Bar 6..8: 4-Asset Studio 3D Mesh Turntable (2 beats per asset)
    for idx in range(4):
        at = g.bar(6.0) + g.beat(idx * 2.0)
        C.add_whoosh(mix, at - 0.10, dur=0.20, gain=0.38, seed=40 + idx)
        C.add_sfx(mix, "m6_keyclick.ogg", at, gain=0.68)

    # Bar 8..9: Crossfire Shotgun breach!
    t_cf = g.bar(8.0)
    C.add_boom(mix, t_cf, gain=0.92, f0=118.0, f1=28.0)
    C.add_clip(mix, C.studio_sfx("shotgun", 0), t_cf + 0.38, gain=0.92)
    C.add_sfx(mix, "shotgun_pump.ogg", t_cf + 0.74, gain=0.72)
    C.add_clip(mix, C.studio_sfx("shotgun", 1), t_cf + 1.18, gain=0.96)
    C.add_sfx(mix, "m6_headshot.ogg", t_cf + 1.22, gain=0.76)

    # Bar 9..10: End slam
    C.add_boom(mix, g.bar(9.0), gain=0.94, f0=102.0, f1=28.0)
    wav = C.master_wav(mix, AUDIO / "s02_v3.wav")

    out_mp4 = OUT / "02_3d_fps_in_python.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    f1 = pygame.Surface((W, H))
    f2 = pygame.Surface((W, H))
    vig = C.draw_vignette(145, 185, 400, 500)
    cover_saved = False

    pass_labels = [
        ("PASS 01 // WIREFRAME GEOMETRY", C.CYAN),
        ("PASS 02 // TEXTURES + LIGHTS", C.BONE),
        ("PASS 03 // SHADOWS + FOG + FX", C.AMBER),
        ("PASS 04 // GLSL BLOOM + HDR", C.GOLD),
    ]
    tt_assets = [
        ("ak74", "AK-74 RIFLE", C.AMBER),
        ("gunship", "MARU GUNSHIP", C.CYAN),
        ("tractor", "M7 FARM TRACTOR", C.GOLD),
        ("pig", "32-FRAME 3D PIG", C.TEAL),
    ]

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < g.bar(2.0):
            # Bar 0..2: LIVE 4-PASS HORIZONTAL SCAN WIPE ON MARBLE HALL!
            step_s = g.beat(2.0)  # 0.9677 s per pass
            p_idx = min(3, int(t / step_s))
            pl_t = t - p_idx * step_s
            if p_idx == 0:
                S.render_marble_pass(cv, t, 0)
            else:
                # Silky 0.34 s horizontal scanline wipe upgrading prev pass -> current pass!
                if pl_t < 0.34:
                    S.render_marble_pass(f1, t, p_idx)
                    S.render_marble_pass(f2, t, p_idx - 1)
                    C.wipe_horizontal(cv, f1, f2, C.smooth(pl_t / 0.34), line_col=pass_labels[p_idx][1], line_w=7)
                else:
                    S.render_marble_pass(cv, t, p_idx)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "I BUILT A 3D FPS", 225, t, family="oswald", size=92, color=C.BONE, stroke=7)
            C.slam_text(cv, "IN PYTHON.", 328, t - 0.14, family="oswald", size=106, color=C.AMBER, stroke=7)
            lbl, col = pass_labels[p_idx]
            C.slide_tag(cv, lbl, 56, 1365, pl_t, accent=col, text_col=col, size=27)
            C.slam_text(cv, "NO UNITY.  NO GODOT.  NO UNREAL.", 1465, t, family="departure", size=29, color=C.BONE)
            if not cover_saved and abs(t - (step_s * 3.0 + 0.18)) < 0.015:
                _save_cover(cv, 2)
                cover_saved = True
        elif t < g.bar(4.0):
            # Bar 2..4: ARCTIC NORTH CUSTOMS LIVE TPS -> [V] -> FPS KILL!
            lt = t - g.bar(2.0)
            S.render_arctic_tps_fps(f1, lt)
            sh_amp = 10.0 * math.exp(-max(0.0, lt - 2.75) / 0.08) if lt >= 2.75 else 0.0
            cv.blit(C.apply_shake(f1, sh_amp, i) if sh_amp > 0.8 else f1, (0, 0))
            if abs(lt - 1.85) < 0.08:
                C.shutter_flash(cv, (0.08 - abs(lt - 1.85)) * 7.5, C.CYAN)
            cv.blit(vig, (0, 0))
            if lt < 1.85:
                C.slide_tag(cv, "CAMERA // THIRD-PERSON OTS", 56, 210, lt, accent=C.CYAN, text_col=C.CYAN, size=26)
                C.slam_text(cv, "LIVE TPS <-> FPS", 330, lt, family="oswald", size=92, color=C.BONE)
            else:
                C.slide_tag(cv, "[V] PRESSED // FIRST-PERSON ADS", 56, 210, lt - 1.85, accent=C.GOLD, text_col=C.GOLD, size=26)
                C.slam_text(cv, "REAL 3D VIEWMODEL", 330, lt - 1.85, family="oswald", size=86, color=C.GOLD)
            C.slam_text(cv, "RECOIL  ·  IK AIM  ·  RAGDOLLS", 1435, lt, family="departure", size=31, color=C.BONE)
        elif t < g.bar(6.0):
            # Bar 4..6: FULL-BLEED VERTICAL WIPE: OPENGL 3.3 GPU vs PURE CPU SOFTWARE!
            lt = t - g.bar(4.0)
            S.render_yard_dual_backend(f1, f2, lt)
            split = 0.50 + 0.34 * math.sin(lt * 2.1 - 0.5)
            sx = C.wipe_vertical(cv, f1, f2, split, line_col=C.GOLD, line_w=7)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "2 BACKENDS. 1 ENGINE.", 255, lt, family="oswald", size=88, color=C.BONE)
            if sx > 235:
                C.slide_tag(cv, "OPENGL 3.3 GPU", 42, 1345, lt, accent=C.AMBER, text_col=C.GOLD, size=25)
            if sx < W - 260:
                C.slide_tag(cv, "CPU SOFTWARE", W - 42, 1345, lt, accent=C.TEAL, text_col=C.TEAL, size=25, from_left=False)
            C.slam_text(cv, "SILENT FALLBACK WITHOUT A GPU", 1455, lt, family="departure", size=29, color=C.BONE)
        elif t < g.bar(8.0):
            # Bar 6..8: 4-ASSET STUDIO 3D MESH TURNTABLE!
            lt = t - g.bar(6.0)
            step_s = g.beat(2.0)
            idx = min(3, int(lt / step_s))
            al_t = lt - idx * step_s
            akey, alabel, acol = tt_assets[idx]
            nv, nf = tt.render(f1, lt + idx * 0.7, akey)
            cv.blit(f1, (0, 0))
            if al_t < 0.08:
                C.shutter_flash(cv, (0.08 - al_t) * 5.0, acol)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, f"CUSTOM .MESH.JSON  //  {nv} VERTS · {nf} FACES", 56, 210, al_t, accent=acol, text_col=acol, size=24)
            C.slam_text(cv, alabel, 335, al_t, family="oswald", size=96, color=C.BONE)
            C.slam_text(cv, "31 HAND-BUILT 3D ASSETS IN PYTHON", 1435, lt, family="departure", size=30, color=C.ASH)
        elif t < g.bar(9.0):
            # Bar 8..9: CROSSFIRE WARM-DUSK SHOTGUN BREACH!
            lt = t - g.bar(8.0)
            S.render_crossfire_shotgun(f1, lt)
            sh = 14.0 * max(math.exp(-max(0.0, lt - 0.38) / 0.08) if lt >= 0.38 else 0.0,
                            math.exp(-max(0.0, lt - 1.18) / 0.08) if lt >= 1.18 else 0.0)
            cv.blit(C.apply_shake(f1, sh, i) if sh > 0.8 else f1, (0, 0))
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "YES. PYGAME.", 260, lt, family="oswald", size=104, color=C.GOLD)
            C.slam_text(cv, "60 FPS ON OPENGL 3.3", 1435, lt, family="departure", size=34, color=C.BONE)
        else:
            # Bar 9..10: LIVE-MOTION SPINNING AK-74 END SLAM!
            lt = t - g.bar(9.0)
            tt.render(f1, lt + 2.0, "ak74")
            C.draw_live_end_slam(
                cv, f1, lt,
                kicker="100% CUSTOM PYTHON + GLSL",
                tagline="GUESS THE FPS IN THE COMMENTS",
                cta="IN DEVELOPMENT  ·  FOLLOW FOR UPDATES",
                accent=C.CYAN, dim=148,
            )
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5, C.CYAN)
        if t < g.bar(9.0):
            C.draw_thin_progress(cv, t / dur, C.CYAN)
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_02.jpg",
                                    [0.4, 1.5, 2.5, 3.5, 4.8, 6.2, 8.6, 10.6, 12.2, 13.8, 16.6, 18.4])
    print(f"[DONE S02] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


# ===========================================================================
# SHORT 3: THIS GAME COULDN'T PICK ONE GENRE (18.0 s — 9 exact bars @ 120 BPM)
# ===========================================================================
def build_short_3() -> Path:
    t0_w = time.perf_counter()
    g = C.BarGrid(120.0, 4.0)  # Exact 2.000 s/bar, 0.500 s/beat!
    dur = g.bar(9.0)           # 18.000 s

    m3_25d = C.ClipReader(RAW / "m3_archives_25d.mp4", fps=FPS, max_w=1000)
    m3_os = C.ClipReader(RAW / "m3_os_live.mp4", fps=FPS, max_w=1000)
    m7_goat = C.ClipReader(RAW / "m7_goat_herd.mp4", fps=FPS, max_w=1000)
    m7_ch = C.ClipReader(RAW / "m7_choice_live.mp4", fps=FPS, max_w=1000)
    camp = S.Campaign916()

    # Single-spine 120 BPM OST: 11_old_friends.mp3 (with comedic goat pause at Bar 5!)
    mix = C.new_mix(dur)
    ost = C.slice_ost_bars("11_old_friends.mp3", g, [(8.0, 17.0)], fade_in=0.03, fade_out=0.9)
    C.add_clip(mix, ost, 0.0, gain=0.58)
    # Comedic dead-pan farm cut on Bar 5 (10.0..12.0s)!
    C.silence(mix, 10.0, 11.98, fade=0.025)
    C.add_vinyl_stop(mix, ost, 9.85, 9.78, dur=0.28, gain=0.78)
    C.add_loop(mix, "m7_farm_bed.ogg", 10.05, 11.95, gain=0.45, fade=0.08)
    C.add_sfx(mix, "m7_bird.ogg", 10.18, gain=0.62, max_dur=1.1)
    C.add_sfx(mix, "m7_pig_squeal.ogg", 10.82, gain=0.68, max_dur=0.9)

    # Channel flip clicks + distinct diegetic SFX per genre!
    for ch_i in range(1, 8):
        if ch_i != 5:
            C.add_whoosh(mix, g.bar(ch_i) - 0.10, dur=0.18, gain=0.36, seed=30 + ch_i)
            C.add_sfx(mix, "m6_switch_click.ogg", g.bar(ch_i), gain=0.55)
    # CH 01 Stealth
    C.add_foley_json(mix, RAW / "m3_archives_25d.foley.json", at_s=0.0, src_start=0.5, src_dur=1.9, weapon="suppressed", gain=0.78, seed=31)
    # CH 02 Sniper (fire at 2.0 + 1.25 = 3.25s!)
    C.add_loop(mix, "m6_wind_bed.ogg", 2.0, 4.0, gain=0.28, fade=0.08)
    C.add_clip(mix, C.studio_sfx("sniper", 0), 3.25, gain=0.94)
    C.add_sfx(mix, "m8_bolt_cycle.ogg", 3.55, gain=0.72, max_dur=0.45)
    # CH 03 Hacking OS
    for k in range(12):
        C.add_sfx(mix, f"type_tick_{(k % 3) + 1}.ogg", 4.10 + k * 0.12, gain=0.52)
    C.add_sfx(mix, "m6_terminal_beep.ogg", 5.55, gain=0.72)
    # CH 04 Train FPS
    for k, st_t in enumerate((0.28, 0.52, 0.88, 1.12, 1.48, 1.82)):
        C.add_clip(mix, C.studio_sfx("rifle", k), 6.0 + st_t, gain=0.78)
    C.add_sfx(mix, "m6_headshot.ogg", 6.0 + 1.52, gain=0.72)
    # CH 05 Heli Gunner
    C.add_loop(mix, "m8_heli.ogg", 8.0, 9.85, gain=0.44, fade=0.08)
    for k in range(7):
        C.add_clip(mix, C.studio_sfx("lmg", k), 8.22 + k * 0.22, gain=0.68)
    # CH 07 Highway Turret (SMASH BACK IN at 12.0s!)
    C.add_boom(mix, 12.0, gain=0.96, f0=124.0, f1=28.0)
    for k in range(8):
        C.add_clip(mix, C.studio_sfx("lmg", k + 10), 12.12 + k * 0.21, gain=0.70)
    # CH 08 Branching Radio Choice
    C.add_sfx(mix, "squelch_head.ogg", 14.05, gain=0.68)
    C.add_sfx(mix, "m6_switch_click.ogg", 14.62, gain=0.72)
    C.add_heartbeat(mix, 14.1, 15.9, bpm=120.0, gain=0.60)
    # End slam CRT thunk
    C.add_sfx(mix, "crt_thunk.ogg", 16.0, gain=0.85)
    C.add_boom(mix, 16.0, gain=0.92, f0=108.0, f1=28.0)
    wav = C.master_wav(mix, AUDIO / "s03_v3.wav")

    out_mp4 = OUT / "03_cant_pick_one_genre.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    f3d = pygame.Surface((W, H))
    vig = C.draw_vignette(150, 185, 420, 520)
    cover_saved = False

    channels = [
        ("CH 01", "2.5D STEALTH", "ARCHIVES INFILTRATION", C.AMBER),
        ("CH 02", "SNIPER AMBUSH", "ROUTE 12 OVERLOOK", C.CRIMSON),
        ("CH 03", "HACKING OS", "HIJACK THE STATE FEED", C.PHOSPHOR),
        ("CH 04", "TRAIN FPS", "BORDER BLIZZARD BREACH", C.CYAN),
        ("CH 05", "HELI GUNNER", "CARPATHIAN NIGHT RUN", C.AMBER),
        ("CH 06", "...GOAT RESCUE?!", "YES. ACTUALLY IN THE GAME.", C.GOLD),
        ("CH 07", "HIGHWAY TURRET", "FLATBED LMG CHASE", C.CRIMSON),
        ("CH 08", "PICK YOUR ENDING", "DUTY  VS  REVENGE", C.BONE),
    ]

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < 16.0:
            ch = min(7, int(t / 2.0))
            lt = t - ch * 2.0
            if ch == 0:
                cv.blit(C.fit_cover(_crop_inner(m3_25d.at(0.5 + lt), 0.14, 0.86), W, H, focus_x=0.50, focus_y=0.50, zoom=1.10), (0, 0))
            elif ch == 1:
                camp.sniper_scope(cv, lt, fire_t=1.25)
            elif ch == 2:
                # Full-width unclipped retro CRT terminal (login -> files -> RED ALERT -> DONE!)
                _fit_wide_screen(cv, m3_os.at(lt * 1.72, loop=False), bg_tint=(18, 42, 24), border=C.PHOSPHOR, cy=890)
            elif ch == 3:
                S.render_train_corridor(cv, lt, fpv=True)
            elif ch == 4:
                camp.gunship_door_gunner(cv, lt)
            elif ch == 5:
                # Focus cleanly right onto Biribel + the white goat running through the orchard!
                cv.blit(C.fit_cover(m7_goat.at(lt * 1.4), W, H, focus_x=0.56, focus_y=0.45, zoom=1.45, nearest=True), (0, 0))
            elif ch == 6:
                camp.highway_turret(cv, lt)
            else:
                # Full-width unclipped VASILE vs MARU dual-channel radio receiver!
                _fit_wide_screen(cv, m7_ch.at(lt * 1.4), bg_tint=(28, 32, 40), border=C.AMBER, cy=890)

            if lt < 0.08 and ch > 0:
                cv = C.apply_vhs_tear(cv, (0.08 - lt) * 8.0, i)
                C.shutter_flash(cv, (0.08 - lt) * 5.0)

            cv.blit(vig, (0, 0))
            code, title, sub, col = channels[ch]
            # Top hook stays ultra-clean
            C.slam_text(cv, "THIS GAME COULDN'T PICK ONE GENRE", 200, t, family="departure", size=30, color=C.BONE, stroke=4)
            C.slide_tag(cv, f"{code}  //  {title}", 56, 260, lt, accent=col, text_col=col, size=30)
            C.slam_text(cv, sub, 1440, lt, family="oswald", size=64, color=col if ch == 5 else C.BONE, stroke=6)
            if not cover_saved and abs(t - 10.9) < 0.015:
                _save_cover(cv, 3)
                cover_saved = True
            C.draw_thin_progress(cv, t / dur, col)
        else:
            lt = t - 16.0
            if lt < 0.28:
                C.crt_poweroff(cv, C.fit_cover(m7_ch.at(2.8), W, H, zoom=1.02), lt / 0.28)
            else:
                camp.highway_turret(f3d, 0.5 + lt * 0.4)
                C.draw_live_end_slam(
                    cv, f3d, lt - 0.28,
                    kicker="8 GENRES. ONE INDIE GAME.",
                    tagline="WHICH CHANNEL WOULD YOU PLAY FIRST?",
                    cta="COMING SOON  ·  FOLLOW FOR UPDATES",
                    accent=C.GOLD, dim=172,
                )
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_03.jpg",
                                    [0.8, 2.8, 3.3, 4.9, 5.7, 7.1, 8.9, 10.9, 13.0, 14.9, 16.1, 17.4])
    print(f"[DONE S03] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


# ===========================================================================
# SHORT 4: SERIOUS SPY THRILLER... THEN BODI'S PIG & GOAT (21.33 s)
# ===========================================================================
def build_short_4() -> Path:
    t0_w = time.perf_counter()
    dur = 21.333

    farm_d = S.Farm916("dawn")
    farm_b = S.Farm916("burn")
    camp = S.Campaign916()
    m7_goat = C.ClipReader(RAW / "m7_goat_herd.mp4", fps=FPS, max_w=1000)
    m7_trac = C.ClipReader(RAW / "m7_tractor_live.mp4", fps=FPS, max_w=1000)

    # Clean 3-act comedy audio (ZERO overlapping tracks!):
    #   Act I (0.0..5.33s): 03_quiet_on_route_12.mp3 (90 BPM -> 2 bars)
    #   Vinyl brake (5.33..5.78s)
    #   Act II (5.80..15.55s): 16_mending_wire.mp3 acoustic farm guitar + pig squeal + REAL Bodi VO_221!
    #   Silence pocket (15.55..15.72s)
    #   Act III (15.72..19.40s): MASSIVE explosion + shotgun + 15_cold_iron.mp3!
    #   Punchline (19.40..21.33s): quiet pig squeal + gentle guitar chord!
    mix = C.new_mix(dur)
    g_noir = C.BarGrid(90.0, 4.0)
    ost_noir = C.slice_ost_bars("03_quiet_on_route_12.mp3", g_noir, [(4.0, 6.0)], fade_in=0.05, fade_out=0.02)
    C.add_clip(mix, ost_noir, 0.0, gain=0.62)
    C.add_loop(mix, "rain.ogg", 0.0, 5.33, gain=0.24, fade=0.1)
    C.add_sfx(mix, "m8_bolt_cycle.ogg", 3.15, gain=0.72, max_dur=0.7)
    C.add_vinyl_stop(mix, ost_noir, 5.10, 5.33, dur=0.45, gain=0.90)

    g_farm = C.BarGrid(84.0, 3.0)
    ost_farm = C.slice_ost_bars("16_mending_wire.mp3", g_farm, [(2.0, 7.0)], fade_in=0.12, fade_out=0.08)
    C.add_clip(mix, ost_farm, 5.80, gain=0.50, src_dur=9.75)
    C.add_loop(mix, "m7_farm_bed.ogg", 5.80, 15.55, gain=0.34, fade=0.15)
    C.add_sfx(mix, "m7_bird.ogg", 5.95, gain=0.48, max_dur=1.2)
    C.add_sfx(mix, "m7_pig_squeal.ogg", 6.18, gain=0.84, max_dur=1.05)

    # REAL Bodi VO ("I grow potatoes. I don't do politics.") starting at 6.95s!
    bodi_vo = C.load_norm(VO_BODI_221)
    vo_t0 = 6.95
    if bodi_vo is not None:
        C.duck(mix, vo_t0 - 0.05, vo_t0 + 3.85, depth=0.22, ramp=0.08)
        C.add_clip(mix, bodi_vo, vo_t0, gain=1.08, fade_in=0.02, fade_out=0.06)

    # Goat chase & Tractor engine rev
    C.add_sfx(mix, "m7_bird.ogg", 11.2, gain=0.42, max_dur=1.0)
    C.add_sfx(mix, "m7_trac_rev.ogg", 13.35, gain=0.72, max_dur=2.1)
    C.silence(mix, 15.52, 15.72, fade=0.02)

    # SMASH CUT BACK TO BURNING FARM SHOTGUN RAID (15.72..19.35s)
    t_raid = 15.72
    C.add_boom(mix, t_raid, gain=1.10, f0=132.0, f1=26.0)
    C.add_clip(mix, C.studio_sfx("explosion", 0), t_raid, gain=0.72)
    g_act = C.BarGrid(162.0, 6.0)
    ost_act = C.slice_ost_bars("15_cold_iron.mp3", g_act, [(18.0, 20.0)], fade_in=0.02, fade_out=0.15)
    C.add_clip(mix, ost_act, t_raid, gain=0.64, src_dur=3.65)
    for k, st_t in enumerate((0.15, 0.95, 1.75, 2.55)):
        C.add_clip(mix, C.studio_sfx("shotgun", k), t_raid + st_t, gain=0.86)
        C.add_sfx(mix, "shotgun_pump.ogg", t_raid + st_t + 0.36, gain=0.65, max_dur=0.45)
    C.add_sfx(mix, "m6_headshot.ogg", t_raid + 1.00, gain=0.70)
    C.add_sfx(mix, "m6_headshot.ogg", t_raid + 2.60, gain=0.70)

    # Comedic End Punchline back to peaceful pig!
    C.silence(mix, 19.35, 19.44, fade=0.02)
    C.add_sfx(mix, "m7_pig_squeal.ogg", 19.48, gain=0.82, max_dur=1.0)
    C.add_clip(mix, ost_farm, 19.44, gain=0.42, src_start=0.0, src_dur=1.88, fade_in=0.08, fade_out=0.7)
    wav = C.master_wav(mix, AUDIO / "s04_v3.wav")

    # Phrase-grouped synced captions matching our measured VO_221 envelope!
    bodi_words = [
        [
            (vo_t0 + 0.25, vo_t0 + 0.55, "I"),
            (vo_t0 + 0.55, vo_t0 + 0.95, "GROW"),
            (vo_t0 + 0.95, vo_t0 + 1.65, "POTATOES."),
        ],
        [
            (vo_t0 + 1.95, vo_t0 + 2.25, "I"),
            (vo_t0 + 2.25, vo_t0 + 2.60, "DON'T"),
            (vo_t0 + 2.60, vo_t0 + 2.85, "DO"),
            (vo_t0 + 2.85, vo_t0 + 3.55, "POLITICS."),
        ],
    ]

    out_mp4 = OUT / "04_spy_thriller_vs_goat.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    f3d = pygame.Surface((W, H))
    vig = C.draw_vignette(145, 190, 420, 520)
    cover_saved = False

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < 2.67:
            camp.noir_checkpoint(cv, t, profile=False)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "A DEAD-SERIOUS", 240, t, family="oswald", size=88, color=C.BONE)
            C.slam_text(cv, "SPY THRILLER.", 342, t - 0.15, family="oswald", size=100, color=C.ASH)
            C.slam_text(cv, "POLITICAL CONSPIRACY. BLACK SITES.", 1455, t, family="departure", size=28, color=C.ASH)
        elif t < 5.75:
            lt = t - 2.67
            camp.noir_checkpoint(cv, min(lt, 2.65), profile=True)
            if t >= 5.33:
                cv = C.apply_vhs_tear(cv, (t - 5.33) * 2.4, i)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "NO JOKES.", 255, lt, family="oswald", size=102, color=C.BONE)
            C.slam_text(cv, "PURE SURVIVAL.", 362, lt - 0.14, family="oswald", size=88, color=C.CRIMSON)
        elif t < 11.0:
            # THE HERO SHOT: BODI'S 3D PIG IN GOLDEN DAWN NATIVE 9:16!!
            lt = t - 5.75
            farm_d.render_pig_macro(cv, lt, closeup=False)
            if lt < 0.12:
                C.shutter_flash(cv, (0.12 - lt) * 5.0, C.GOLD)
            cv.blit(vig, (0, 0))
            C.slide_tag(cv, "MISSION 7  //  BODI'S FARM", 56, 195, lt, accent=C.GOLD, text_col=C.GOLD, size=26)
            C.slam_text(cv, "...AND THEN THIS PIG.", 312, lt, family="oswald", size=88, color=C.GOLD)
            if t < vo_t0:
                C.slam_text(cv, "32 WALK FRAMES.  MODELED NOSTRILS.", 1435, lt, family="departure", size=30, color=C.BONE)
            else:
                C.draw_word_captions(cv, bodi_words, t, cy=1425, active_col=C.GOLD, base_col=C.WHITE, size=66)
            if not cover_saved and abs(t - 8.2) < 0.015:
                _save_cover(cv, 4)
                cover_saved = True
        elif t < 13.3:
            lt = t - 11.0
            cv.blit(C.fit_cover(m7_goat.at(lt * 1.45), W, H, focus_x=0.56, focus_y=0.45, zoom=1.42, nearest=True), (0, 0))
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "...A GOAT RESCUE.", 280, lt, family="oswald", size=94, color=C.GOLD)
            C.slam_text(cv, "YES. YOU ACTUALLY HERD IT HOME.", 1445, lt, family="departure", size=29, color=C.BONE)
        elif t < 15.72:
            lt = t - 13.3
            # Full-width unclipped farmyard view so BOTH the rolling green tractor AND speedometer gauge read clearly!
            _fit_wide_screen(cv, m7_trac.at(lt * 1.42), bg_tint=(62, 52, 34), border=C.AMBER, cy=930)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "...AND A TRACTOR.", 255, lt, family="oswald", size=96, color=C.AMBER)
            C.slam_text(cv, "PARK IT BEFORE NIGHTFALL.", 1445, lt, family="departure", size=30, color=C.BONE)
        elif t < 19.40:
            # SMASH CUT BACK TO BURNING FARM SHOTGUN AMBUSH!
            lt = t - 15.72
            farm_b.render_farm_burn(f3d, lt)
            sh = 16.0 * max((math.exp(-(lt - s) / 0.08) for s in (0.15, 0.95, 1.75, 2.55) if lt >= s), default=0.0)
            cv.blit(C.apply_shake(f3d, sh, i) if sh > 0.8 else f3d, (0, 0))
            if lt < 0.14:
                C.shutter_flash(cv, (0.14 - lt) * 6.0, (255, 198, 138))
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "OKAY. BACK TO SHOOTING.", 275, lt, family="oswald", size=88, color=C.CRIMSON)
            C.slam_text(cv, "SAME MISSION.  10 MINUTES LATER.", 1440, lt, family="departure", size=31, color=C.BONE)
        else:
            # Comedic peaceful pig close-up end punchline!
            lt = t - 19.40
            farm_d.render_pig_macro(f3d, 3.0 + lt * 0.6, closeup=True)
            C.draw_live_end_slam(
                cv, f3d, lt,
                kicker="100% SERIOUS SPY THRILLER",
                tagline="RATE BODI'S PIG  1 - 10",
                cta="COMING SOON  ·  FOLLOW FOR UPDATES",
                accent=C.GOLD, dim=132,
            )
        if t < 19.40:
            C.draw_thin_progress(cv, t / dur, C.GOLD if 5.75 <= t < 15.72 else C.CRIMSON)
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_04.jpg",
                                    [0.8, 3.5, 6.5, 8.2, 10.0, 11.8, 12.8, 14.4, 16.0, 17.5, 18.6, 20.4])
    print(f"[DONE S04] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


# ===========================================================================
# SHORT 5: HIDDEN IN OUR MAIN MENU — SECRET ROTARY PHONE (21.82 s @ 66 BPM 3/4)
# ===========================================================================
def build_short_5() -> Path:
    t0_w = time.perf_counter()
    g = C.BarGrid(66.0, 3.0)   # 2.7273 s/bar (3/4 waltz noir!)
    dur = g.bar(8.0)           # 21.818 s

    sh = S.Safehouse916()

    mix = C.new_mix(dur)
    ost = C.slice_ost_bars("19_paper_trail.mp3", g, [(0.0, 8.0)], fade_in=0.12, fade_out=1.0)
    C.add_clip(mix, ost, 0.0, gain=0.48)
    C.add_loop(mix, "rain_inside.ogg", 0.0, 19.64, gain=0.22, fade=0.2)

    # Ring x2 -> pickup -> dial 2019 -> REAL BALACEANU VO_007 THROUGH COPPER PHONE EQ!
    C.add_sfx(mix, "phone_ring.ogg", 0.18, gain=0.86, max_dur=1.10)
    C.add_sfx(mix, "phone_ring.ogg", 1.42, gain=0.86, max_dur=0.90)
    C.add_sfx(mix, "phone_pickup.ogg", 2.48, gain=0.88)
    C.add_rotary_dial(mix, "2019", 2.85, gain=0.72)
    C.add_sfx(mix, "squelch_head.ogg", 4.65, gain=0.72)
    bal = C.load_norm(VO_BALACEANU_007)
    vo_t0 = 4.80
    if bal is not None:
        bal_ph = C.phone_eq(bal)
        C.duck(mix, vo_t0 - 0.08, vo_t0 + 3.75, depth=0.16, ramp=0.07)
        C.add_clip(mix, bal_ph, vo_t0, gain=1.18, fade_in=0.02, fade_out=0.06)
    C.add_sfx(mix, "squelch_tail.ogg", 8.55, gain=0.65)

    # Dial 4471 -> Relay 07 Diagnostic
    C.add_rotary_dial(mix, "4471", 9.65, gain=0.70)
    C.add_sfx(mix, "m6_terminal_beep.ogg", 11.45, gain=0.84)
    C.add_sfx(mix, "menu_click.ogg", 11.88, gain=0.68)

    # Dial 0666 -> LAMP DIES -> MUSIC DIES -> DEAD CARRIER HORROR!
    C.add_rotary_dial(mix, "0666", 13.75, gain=0.74)
    C.silence(mix, 15.65, 19.64, fade=0.03)
    C.add_sfx(mix, "m6_switch_click.ogg", 15.72, gain=0.92)  # lamp relay snap!
    C.add_sfx(mix, "m8_dead_carrier.ogg", 15.80, gain=0.74, max_dur=3.8)
    C.add_riser(mix, 16.40, 2.50, gain=0.82, seed=666)
    C.add_glitch_burst(mix, 18.25, dur=0.55, gain=0.86, seed=66)
    C.add_glitch_burst(mix, 18.95, dur=0.68, gain=0.94, seed=67)
    C.add_sfx(mix, "crt_thunk.ogg", 19.64, gain=0.88)
    C.add_boom(mix, 19.64, gain=1.02, f0=92.0, f1=26.0)
    wav = C.master_wav(mix, AUDIO / "s05_v3.wav", target_rms_db=-14.2)

    bal_words = [
        [
            (vo_t0 + 0.22, vo_t0 + 0.50, "WHAT"),
            (vo_t0 + 0.50, vo_t0 + 0.72, "IS"),
            (vo_t0 + 0.72, vo_t0 + 1.15, "THIS?!"),
        ],
        [
            (vo_t0 + 1.48, vo_t0 + 1.72, "CUT"),
            (vo_t0 + 1.72, vo_t0 + 1.90, "THE"),
            (vo_t0 + 1.90, vo_t0 + 2.35, "FEED."),
        ],
        [
            (vo_t0 + 2.48, vo_t0 + 2.78, "CUT"),
            (vo_t0 + 2.78, vo_t0 + 2.98, "THE"),
            (vo_t0 + 2.98, vo_t0 + 3.55, "FEED!"),
        ],
    ]

    out_mp4 = OUT / "05_secret_menu_phone.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    f3d = pygame.Surface((W, H))
    vig = C.draw_vignette(150, 195, 420, 520)
    cover_saved = False

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < 2.73:
            # Shot 1: Slow dolly across the rainy safehouse desk toward the ringing rotary phone!
            u = C.smooth(t / 2.73)
            eye = S.vmix((-1.15, 1.46, 0.12), (-0.56, 1.24, 0.74), u)
            tgt = S.vmix((0.36, 1.08, 1.95), (0.04, 0.94, 1.70), u)
            sh.render(cv, t, eye=eye, tgt=tgt, fov=S.mix(42.0, 36.0, u), phone_ringing=True, lamp_on=True)
            cv.blit(vig, (0, 0))
            C.slam_text(cv, "HIDDEN IN OUR", 215, t, family="oswald", size=86, color=C.BONE)
            C.slam_text(cv, "MAIN MENU...", 316, t - 0.14, family="oswald", size=98, color=C.AMBER)
            C.slam_text(cv, "PRESS [P] TO ANSWER THE PHONE", 1455, t, family="departure", size=30, color=C.GOLD)
        elif t < 9.55:
            # Shot 2: Over-the-phone + CRT + Biribel grinning -> DIAL 2019 -> REAL BALACEANU VO!
            lt = t - 2.73
            u = C.smooth(lt / 6.82)
            eye = S.vmix((-0.56, 1.24, 0.74), (-0.42, 1.20, 0.86), u)
            tgt = S.vmix((0.04, 0.94, 1.70), (0.28, 1.04, 1.96), u)
            answered = t >= 4.65
            sh.render(
                cv, t, eye=eye, tgt=tgt, fov=35.5,
                phone_active=True, phone_talking=answered,
                crt_mode="vostral" if answered else "",
                crt_rgb=(246.0, 176.0, 68.0),
                biribel_expr="grin" if answered else "stern",
                biribel_look_cam=answered,
            )
            cv.blit(vig, (0, 0))
            n_dig = min(4, max(0, int((t - 2.85) / 0.42) + 1)) if t >= 2.85 else 0
            C.slam_text(cv, "EXT. 2019  //  PRIME MINISTER", 215, lt, family="oswald", size=72, color=C.GOLD)
            _draw_phone_hud_bar(
                cv, "KRAPNET COPPER LINE", "2019"[:n_dig],
                "CONNECTED — PRIVATE LINE" if answered else "DIALING...",
                C.GOLD, wave_amp=0.95 if (4.9 <= t <= 8.4) else 0.12, t=t, y=285,
            )
            if t >= vo_t0:
                C.draw_word_captions(cv, bal_words, t, cy=1420, active_col=C.GOLD, base_col=C.WHITE, size=66)
            if not cover_saved and abs(t - 6.6) < 0.015:
                _save_cover(cv, 5)
                cover_saved = True
        elif t < 13.64:
            # Shot 3: Pan to Zarya CRT -> DIAL 4471 -> RELAY 07 EMERALD PHOSPHOR!
            lt = t - 9.55
            u = C.smooth(lt / 4.09)
            eye = S.vmix((-0.42, 1.20, 0.86), (-0.28, 1.16, 0.96), u)
            tgt = S.vmix((0.28, 1.04, 1.96), (0.18, 1.06, 1.94), u)
            conn = t >= 11.45
            sh.render(
                cv, t, eye=eye, tgt=tgt, fov=34.5,
                phone_active=True, crt_mode="relay7" if conn else "",
                crt_rgb=(76.0, 224.0, 148.0),
                biribel_expr="stern",
            )
            cv.blit(vig, (0, 0))
            n_dig = min(4, max(0, int((t - 9.65) / 0.42) + 1)) if t >= 9.65 else 0
            C.slam_text(cv, "EXT. 4471  //  RELAY 07", 215, lt, family="oswald", size=76, color=C.TEAL)
            _draw_phone_hud_bar(
                cv, "STATE DIAGNOSTIC", "4471"[:n_dig],
                "BUILD 4471 VERIFIED" if conn else "DIALING...",
                C.TEAL, wave_amp=0.45 if conn else 0.10, t=t, y=285,
            )
            if conn:
                C.slam_text(cv, "ALL ROUTE 12 LOGS ARCHIVED", 1435, t - 11.45, family="departure", size=29, color=C.TEAL)
        elif t < 19.64:
            # Shot 4: DIAL 0666 -> LAMP SNAPS OFF -> BLOOD CRIMSON -> DUTCH TILT HORROR!
            lt = t - 13.64
            dark = t >= 15.72
            u = C.smooth(C.clamp((t - 15.72) / 3.8))
            eye = S.vmix((-0.28, 1.16, 0.96), (-0.36, 1.14, 1.04), u)
            tgt = S.vmix((0.18, 1.06, 1.94), (0.12, 1.00, 1.82), u)
            roll = 7.5 * u if dark else 0.0
            lamp_on = not dark
            sh.render(
                cv, t, eye=eye, tgt=tgt, fov=S.mix(34.5, 31.5, u), roll=roll,
                lamp_on=lamp_on, lamp_k=0.0 if dark else 1.0,
                phone_active=True, phone_talking=dark,
                crt_mode="666" if dark else "",
                crt_rgb=(232.0, 56.0, 48.0) if dark else (180.0, 140.0, 90.0),
                biribel_expr="surprised" if dark else "stern",
                biribel_turned=dark, biribel_look_cam=dark, bloom=0.45 if dark else 0.28,
            )
            if t >= 18.0:
                cv = C.apply_vhs_tear(cv, min(1.0, (t - 18.0) / 1.5), i)
            cv.blit(vig, (0, 0))
            n_dig = min(4, max(0, int((t - 13.75) / 0.44) + 1)) if t >= 13.75 else 0
            C.slam_text(cv, "DON'T DIAL 0666.", 215, lt, family="oswald", size=88, color=C.CRIMSON)
            _draw_phone_hud_bar(
                cv, "UNKNOWN // DEAD CARRIER", "0666"[:n_dig],
                "SIGNAL CORRUPTION" if dark else "DIALING...",
                C.CRIMSON, wave_amp=1.0 if dark else 0.12, t=t, y=285,
            )
            if dark:
                msg = "...WRONG VAULT, OPERATOR."
                show = msg[:min(len(msg), int((t - 15.9) * 18.0))]
                if show:
                    C.slam_text(cv, show, 1425, t - 15.9, family="departure", size=34, color=C.CRIMSON, in_dur=0.05)
        else:
            # Shot 5: CRT POWER-OFF -> CRIMSON END SLAM!
            lt = t - 19.64
            sh.render(
                f3d, t, eye=(-0.36, 1.14, 1.04), tgt=(0.12, 1.00, 1.82), fov=32.0, roll=6.0,
                lamp_on=False, lamp_k=0.0, crt_mode="666", crt_rgb=(232.0, 56.0, 48.0),
                biribel_expr="surprised", biribel_turned=True, bloom=0.42,
            )
            if lt < 0.25:
                C.crt_poweroff(cv, f3d, lt / 0.25)
            else:
                C.draw_live_end_slam(
                    cv, f3d, lt - 0.25,
                    kicker="MORE CODES PINNED ON THE CORKBOARD",
                    tagline="SECRET ROTARY PHONE IN THE MENU",
                    cta="COMING SOON  ·  FOLLOW FOR UPDATES",
                    accent=C.CRIMSON, dim=168,
                )
        if t < 19.64:
            C.draw_thin_progress(cv, t / dur, C.CRIMSON if t >= 13.64 else C.GOLD)
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_05.jpg",
                                    [0.8, 2.2, 3.8, 5.4, 7.2, 8.8, 10.6, 12.4, 14.6, 16.5, 18.8, 20.8])
    print(f"[DONE S05] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


# ===========================================================================
# SHORT 6: ANDROID BUILD PREVIEW — PC vs MOBILE GLES 3.0 (18.86 s @ 140 BPM)
# ===========================================================================
def build_short_6() -> Path:
    t0_w = time.perf_counter()
    g = C.BarGrid(140.0, 4.0)  # 1.7143 s/bar, 0.4286 s/beat
    dur = g.bar(11.0)          # 18.857 s

    mob_m1 = C.ClipReader(RAW / "mobile_m1_live.mp4", fps=FPS, max_w=1280)
    t_path = RAW / "mobile_m1_live.touches.json"
    mob_touches = json.loads(t_path.read_text(encoding="utf-8"))["frames"] if t_path.exists() else []

    mix = C.new_mix(dur)
    ost = C.slice_ost_bars("18_to_the_crossing.mp3", g, [(8.0, 19.0)], fade_in=0.04, fade_out=1.1)
    C.add_clip(mix, ost, 0.0, gain=0.60)
    # Bar 0..3: Mobile M1 2.5D gunfight foley
    C.add_loop(mix, "rain.ogg", 0.0, g.bar(3.0), gain=0.20, fade=0.12)
    C.add_foley_json(mix, RAW / "mobile_m1_live.foley.json", at_s=0.0, src_start=0.2, src_dur=g.bar(3.0), weapon="pistol", gain=0.76, seed=61)
    # Bar 3..6: Full 3D Foundry Android Preview gunfight!
    C.add_boom(mix, g.bar(3.0), gain=0.90, f0=116.0, f1=28.0)
    for k, st_t in enumerate((0.35, 0.62, 0.90, 1.45, 1.72, 2.02, 2.65, 2.95, 3.30, 3.85, 4.15, 4.55)):
        C.add_clip(mix, C.studio_sfx("rifle", k), g.bar(3.0) + st_t, gain=0.74)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(3.0) + 1.75, gain=0.72)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(3.0) + 4.20, gain=0.72)
    # Bar 6..9: PC vs Android 50/50 split!
    C.add_boom(mix, g.bar(6.0), gain=0.92, f0=118.0, f1=28.0)
    for k, st_t in enumerate((0.35, 0.62, 0.90, 1.45, 1.72, 2.02, 2.65, 2.95, 3.30, 3.85, 4.15, 4.55)):
        C.add_clip(mix, C.studio_sfx("rifle", k + 20), g.bar(6.0) + st_t, gain=0.74)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(6.0) + 1.75, gain=0.72)
    C.add_sfx(mix, "m6_headshot.ogg", g.bar(6.0) + 4.20, gain=0.72)
    # Bar 9..11: End slam
    C.add_boom(mix, g.bar(9.0), gain=0.96, f0=102.0, f1=28.0)
    wav = C.master_wav(mix, AUDIO / "s06_v3.wav")

    out_mp4 = OUT / "06_android_mobile_port.mp4"
    vw = C.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    s_pc = pygame.Surface((W, H // 2))       # 1080x960 top half!
    s_mob = pygame.Surface((1516, 700))      # Real wide Android canvas!
    vig = C.draw_vignette(145, 185, 400, 480)
    cover_saved = False

    n_frames = int(round(dur * FPS))
    for i in range(n_frames):
        t = i / float(FPS)
        if t < g.bar(3.0):
            # Bar 0..3: SLEEK SMARTPHONE BEZEL + LIVE 2.5D M1 + ANIMATED TOUCH RIPPLES!
            lt = t
            mf = mob_m1.at(0.2 + lt)
            cv.blit(C.bg_blur(mf, (42, 62, 74)), (0, 0))
            cv.blit(vig, (0, 0))
            ti = min(len(mob_touches) - 1, int(round((0.2 + lt) * FPS))) if mob_touches else -1
            tc = mob_touches[ti] if ti >= 0 else {"sx": 0.5, "sy": -0.3, "fire": False}
            touches = [
                (0.115 + tc["sx"] * 0.036, 0.78 + tc["sy"] * 0.058, 0.5 + 0.5 * math.sin(lt * 8.0), C.TEAL),
            ]
            if tc.get("fire") or (int(lt * 10) % 4 == 0):
                touches.append((0.885, 0.785, (lt * 8.0) % 1.0, C.AMBER))
            tilt = 2.6 * math.sin(lt * 1.1)
            C.draw_phone_mockup(cv, mf, cx=W // 2, cy=945, phone_w=1036, tilt_deg=tilt, touches=touches)
            C.slide_tag(cv, "ANDROID BUILD PREVIEW  //  IN DEV", 56, 175, lt, accent=C.TEAL, text_col=C.TEAL, size=25)
            C.slam_text(cv, "YES, OUR PYTHON GAME", 285, lt, family="oswald", size=82, color=C.BONE)
            C.slam_text(cv, "RUNS ON ANDROID.", 382, lt - 0.14, family="oswald", size=92, color=C.TEAL)
            C.slam_text(cv, "TWIN-STICK TOUCH + AIM ASSIST", 1420, lt, family="departure", size=30, color=C.BONE)
        elif t < g.bar(6.0):
            # Bar 3..6: FULL 3D FOUNDRY FIREFIGHT INSIDE THE SMARTPHONE BEZEL!
            lt = t - g.bar(3.0)
            st_t = S.render_foundry_pc_mobile(None, s_mob, lt)
            cv.blit(C.bg_blur(s_mob, (46, 56, 72)), (0, 0))
            cv.blit(vig, (0, 0))
            touches = [
                (0.115 + st_t["sx"] * 0.034, 0.78 + st_t["sy"] * 0.052, 0.5 + 0.5 * math.sin(lt * 7.0), C.TEAL),
            ]
            if st_t["fire"]:
                touches.append((0.885, 0.785, (lt * 12.0) % 1.0, C.AMBER))
            C.draw_phone_mockup(cv, s_mob, cx=W // 2, cy=955, phone_w=1044, tilt_deg=-1.8 * math.sin(lt * 0.9), touches=touches)
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5, C.TEAL)
            C.slide_tag(cv, "GLES 3.0 SHADERS  //  LIVE 3D", 56, 175, lt, accent=C.GOLD, text_col=C.GOLD, size=25)
            C.slam_text(cv, "NOT A 2D DOWNGRADE.", 295, lt, family="oswald", size=86, color=C.GOLD)
            C.slam_text(cv, "FULL 3D  ·  ADAPTIVE RESOLUTION", 1420, lt, family="departure", size=30, color=C.BONE)
            if not cover_saved and abs(lt - 1.73) < 0.015:
                _save_cover(cv, 6)
                cover_saved = True
        elif t < g.bar(9.0):
            # Bar 6..9: 100% FULL-BLEED 50/50 EDGE-TO-EDGE PC vs ANDROID LIVE SPLIT!
            lt = t - g.bar(6.0)
            S.render_foundry_pc_mobile(s_pc, s_mob, lt)
            cv.blit(s_pc, (0, 0))
            cv.blit(C.fit_cover(s_mob, W, H // 2, focus_x=0.50, focus_y=0.50, zoom=1.0), (0, H // 2))
            # Glowing divider bar across y=960
            pygame.draw.rect(cv, C.INK, (0, H // 2 - 5, W, 10))
            pygame.draw.line(cv, C.TEAL, (0, H // 2), (W, H // 2), 5)
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5, C.TEAL)
            C.slide_tag(cv, "PC  //  OPENGL 3.3", 48, 130, lt, accent=C.AMBER, text_col=C.GOLD, size=28)
            C.slide_tag(cv, "ANDROID PREVIEW  //  GLES 3.0", 48, H // 2 + 28, lt, accent=C.TEAL, text_col=C.TEAL, size=28)
            C.slam_text(cv, "SAME ENGINE. ONE CODEBASE.", H // 2 - 56, lt, family="oswald", size=62, color=C.WHITE, stroke=6)
        else:
            # Bar 9..11: LIVE-MOTION FOUNDRY END SLAM!
            lt = t - g.bar(9.0)
            S.render_foundry_pc_mobile(s_pc, None, 2.0 + lt * 0.5)
            bg_live = C.fit_cover(s_pc, W, H, zoom=1.05)
            C.draw_live_end_slam(
                cv, bg_live, lt,
                kicker="ANDROID PREVIEW  ·  NOT PHONE FOOTAGE",
                tagline="PC OR ANDROID — WHICH FIRST?",
                cta="IN DEVELOPMENT  ·  FOLLOW FOR UPDATES",
                accent=C.TEAL, dim=162,
            )
            if lt < 0.10:
                C.shutter_flash(cv, (0.10 - lt) * 4.5, C.TEAL)
        if t < g.bar(9.0):
            C.draw_thin_progress(cv, t / dur, C.TEAL)
        vw.write(cv)

    vw.close()
    board = C.make_storyboard_strip(out_mp4, AUDIT / "board_06.jpg",
                                    [0.8, 2.6, 4.4, 5.8, 7.0, 9.2, 11.2, 12.6, 14.4, 16.0, 17.2, 18.2])
    print(f"[DONE S06] {out_mp4} ({time.perf_counter() - t0_w:.1f}s) board={board}")
    return out_mp4


METADATA_MD = """# Call of Acaristan — YouTube Shorts Pack v3 (60 fps, Native 9:16 3D, Pre-Release)

6 bespoke vertical Shorts (**1080x1920 @ 60 fps**, H.264 CRF 18 + AAC 256 kbps, single-spine BPM-locked audio mastered to ~-14.8 dB RMS with -1.8 dB true-peak ceiling). **Zero recycled trailer clips**, **zero story spoilers**, and honest **pre-release CTAs** (`COMING SOON` / `IN DEVELOPMENT`).

> **Note on Short #6:** Uses authentic `ACA_PLATFORM=mobile` build preview captures (`1516x700` wide canvas + real `TouchOverlay` + GLES 3.0 shaders) presented in a clean device frame and clearly labelled `ANDROID BUILD PREVIEW` (not physical phone-camera footage).

## 1. `01_5_months_vs_now.mp4` (`19.2 s` @ 100 BPM — cover: `thumb_01.jpg`)
- **Title:** 5 months ago vs NOW (custom Python game — coming soon) #shorts #indiegame
- **Description:** July 20, 2026: 34 Python files, flat 2D squares. December 2026: 551 files, 317,775 lines, 2.5D overhaul, custom OpenGL 3.3 3D engine, 8 missions, real P2P multiplayer. Not out yet — follow to catch launch! #shorts #gamedev #indiegame #python #CallOfAcaristan
- **Pinned comment:** Which jump surprised you most — the 2.5D rebuild or the full 3D engine?

## 2. `02_3d_fps_in_python.mp4` (`19.35 s` @ 124 BPM — cover: `thumb_02.jpg`)
- **Title:** I built a 3D FPS in Python (no Unity, no Godot, no Unreal) #shorts
- **Description:** Live 4-stage render pass breakdown, real-time TPS/FPS switching, OpenGL 3.3 GPU vs pure CPU software renderer live wipe, and 31 custom 3D meshes — all in Python. Still in development! #shorts #gamedev #python #pygame #indiegame
- **Pinned comment:** Guess the FPS on a custom Python + OpenGL 3.3 engine!

## 3. `03_cant_pick_one_genre.mp4` (`18.0 s` @ 120 BPM — cover: `thumb_03.jpg`)
- **Title:** This upcoming indie game couldn't pick ONE genre #shorts #indiegame
- **Description:** 8 channels in 18 seconds: 2.5D stealth, Route 12 sniper, 1980s hacking OS, border train FPS, helicopter door-gunner, ...goat rescue(?), highway turret chase, and branching radio endings. Coming soon! #shorts #gamedev #CallOfAcaristan
- **Pinned comment:** Which channel would you play first?

## 4. `04_spy_thriller_vs_goat.mp4` (`21.33 s` — cover: `thumb_04.jpg`)
- **Title:** We made a serious spy thriller... then added a 32-frame 3D pig #shorts
- **Description:** Dead-serious Eastern-European espionage meets Bodi's pig (yes, we modeled nostrils), goat rescue, and a farm tractor — 10 minutes before the farm burns down. Coming soon! #shorts #indiegame #gamedev #CallOfAcaristan
- **Pinned comment:** Rate Bodi's pig 1-10.

## 5. `05_secret_menu_phone.mp4` (`21.82 s` @ 66 BPM — cover: `thumb_05.jpg`)
- **Title:** Hidden inside our main menu is a secret rotary phone (don't dial 0666) #shorts
- **Description:** Press [P] in the 3D safehouse main menu and dial extensions from the corkboard. Prime Minister Balaceanu's private line, Relay 07 diagnostics... and whatever answers 0666. Coming soon! #shorts #indiegame #easteregg #CallOfAcaristan
- **Pinned comment:** Would you dial 0666 when the desk lamp cuts out?

## 6. `06_android_mobile_port.mp4` (`18.86 s` @ 140 BPM — cover: `thumb_06.jpg`)
- **Title:** Our upcoming Python 3D game has an Android build #shorts #indiegame
- **Description:** Live twin-stick touch controls, GLES 3.0 shaders, and a side-by-side PC OpenGL 3.3 vs Android Preview split running from one Python codebase. Both in development! #shorts #androidgaming #gamedev #CallOfAcaristan
- **Pinned comment:** PC or Android — which one are you playing first?
"""

BUILDERS = {
    1: build_short_1,
    2: build_short_2,
    3: build_short_3,
    4: build_short_4,
    5: build_short_5,
    6: build_short_6,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("nums", nargs="*", type=int)
    args = ap.parse_args()

    pygame.init()
    pygame.display.set_mode((1, 1))
    OUT.mkdir(parents=True, exist_ok=True)
    AUDIT.mkdir(parents=True, exist_ok=True)

    todo = args.nums or [1, 2, 3, 4, 5, 6]
    for k in todo:
        BUILDERS[k]()

    (OUT / "youtube_metadata.md").write_text(METADATA_MD, encoding="utf-8")

    # Build overview contact sheet alongside per-Short 12-frame storyboards
    import kit as K
    all_mp4s = [OUT / f for f in (
        "01_5_months_vs_now.mp4",
        "02_3d_fps_in_python.mp4",
        "03_cant_pick_one_genre.mp4",
        "04_spy_thriller_vs_goat.mp4",
        "05_secret_menu_phone.mp4",
        "06_android_mobile_port.mp4",
    ) if (OUT / f).exists()]
    if all_mp4s:
        K.make_contact_sheet(all_mp4s, OUT / "contact_sheet.jpg")
    print("SHORTS PACK V3 OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
