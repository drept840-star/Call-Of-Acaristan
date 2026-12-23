"""Compose all 6 Call of Acaristan 1080x1920 YouTube Shorts + covers + metadata.

Usage:
    python tools/shorts_pack/build_shorts.py           # build all 6
    python tools/shorts_pack/build_shorts.py 1 4 5     # build selected shorts
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pygame  # noqa: E402
import kit as K  # noqa: E402

W, H, FPS = K.W, K.H, K.FPS
OUT = K.OUT_DIR
RAW = K.RAW_DIR
ROOT = K.ROOT

MP_TRAILER = ROOT / "outputs" / "trailer_mp" / "krapnet_multiplayer_1080p60.mp4"
M4_EXISTING = ROOT / "trailers" / "announce_25d" / "clips" / "m4_3d.mp4"


def _clip(name: str, *, max_w: int = 1000, start: float = 0.0, duration: float | None = None) -> K.ClipReader:
    p = RAW / f"{name}.mp4"
    return K.ClipReader(p, fps=FPS, max_w=max_w, start=start, duration=duration)


def _save_cover(surf: pygame.Surface, num: int) -> Path:
    p = OUT / f"thumb_0{num}.jpg"
    p.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(p))
    return p


def _compose_single(
    dst: pygame.Surface,
    vig: pygame.Surface,
    frame: pygame.Surface,
    *,
    panel_h: int = 756,
    panel_y: int = 900,
    border: tuple[int, int, int] = K.AMBER,
    zoom: float = 1.0,
    focus_x: float = 0.5,
    focus_y: float = 0.5,
    bg_mult: tuple[int, int, int] = (58, 64, 76),
    panel_w: int = W,
    nearest: bool = False,
) -> pygame.Rect:
    dst.blit(K.bg_fill(frame, bg_mult), (0, 0))
    dst.blit(vig, (0, 0))
    img = K.fit_cover(frame, panel_w, panel_h, focus_x=focus_x, focus_y=focus_y, zoom=zoom, nearest=nearest)
    return K.draw_panel(dst, img, panel_y, border=border, thickness=4)


def _compose_split(
    dst: pygame.Surface,
    vig: pygame.Surface,
    top_frame: pygame.Surface,
    bot_frame: pygame.Surface,
    *,
    top_label: str,
    bot_label: str,
    top_col: tuple[int, int, int] = K.AMBER,
    bot_col: tuple[int, int, int] = K.TEAL,
    top_focus_y: float = 0.5,
    bot_focus_y: float = 0.5,
    top_zoom: float = 1.0,
    bot_zoom: float = 1.0,
) -> None:
    dst.blit(K.bg_fill(top_frame, (44, 48, 58)), (0, 0))
    dst.blit(vig, (0, 0))
    pw, ph = W, 456
    t_img = K.fit_cover(top_frame, pw, ph, focus_y=top_focus_y, zoom=top_zoom)
    b_img = K.fit_cover(bot_frame, pw, ph, focus_y=bot_focus_y, zoom=bot_zoom)
    r_top = K.draw_panel(dst, t_img, 635, border=top_col, thickness=4)
    r_bot = K.draw_panel(dst, b_img, 1135, border=bot_col, thickness=4)
    K.draw_pill(dst, top_label, r_top.top + 38, cx=205, border=top_col, color=K.BONE, size=24, pad_x=18, pad_y=8)
    K.draw_pill(dst, bot_label, r_bot.top + 38, cx=235, border=bot_col, color=K.BONE, size=24, pad_x=18, pad_y=8)


def _header(
    dst: pygame.Surface,
    line1: str,
    line2: str = "",
    *,
    col1: tuple[int, int, int] = K.BONE,
    col2: tuple[int, int, int] = K.AMBER,
    sz1: int = 86,
    sz2: int = 76,
    y1: int = 210,
    y2: int = 294,
    family: str = "jersey",
) -> None:
    s1 = K.stroke_text(line1, family, sz1, col1, stroke=6)
    K.blit_centered(dst, s1, y1)
    if line2:
        s2 = K.stroke_text(line2, family, sz2, col2, stroke=6)
        K.blit_centered(dst, s2, y2)


def _caption(dst: pygame.Surface, text: str, *, y: int = 1410, color: tuple[int, int, int] = K.GOLD, border: tuple[int, int, int] = K.AMBER, size: int = 30, alpha: int = 255) -> None:
    K.draw_pill(dst, text, y, border=border, color=color, size=size, pad_x=26, pad_y=12, alpha=alpha)


# ===========================================================================
# SHORT 1: 5 MONTHS AGO vs NOW (24.0 s)
# ===========================================================================
def build_short_1() -> Path:
    dur = 24.0
    jul = _clip("jul20")
    m1 = _clip("m1_25d")
    m6 = _clip("m6_train")
    m8c = _clip("m8_chase")
    m8m = _clip("m8_mansion")
    mp = K.ClipReader(MP_TRAILER, fps=FPS, max_w=1080, start=0.2, duration=3.5)

    # Audio
    mix = K.new_mix(dur)
    ost = K.load_audio(K.OST_DIR / "15_cold_iron.mp3")
    K.add_clip(mix, ost, 0.0, gain=0.26, src_start=2.0, src_dur=5.0, fade_in=0.2, fade_out=0.25)
    K.add_bass_hit(mix, 5.0, gain=0.80, f0=128.0, f1=32.0)
    K.add_clip(mix, ost, 5.0, gain=0.62, src_start=34.0, src_dur=19.0, fade_in=0.05, fade_out=1.6)
    for t in (8.5, 12.0, 15.0, 17.8):
        K.add_whoosh(mix, t - 0.12, dur=0.24, gain=0.26, seed=int(t * 10))
    K.add_sfx(mix, "gunshot_rifle.ogg", 9.0, gain=0.40, max_dur=0.5)
    K.add_sfx(mix, "shotgun_blast.ogg", 15.6, gain=0.38, max_dur=0.55)
    K.add_bass_hit(mix, 20.8, gain=0.65, f0=100.0, f1=36.0)
    wav = K.save_wav(mix, OUT / "audio" / "s01.wav")

    out_mp4 = OUT / "01_5_months_vs_now.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    n = int(round(dur * FPS))
    for i in range(n):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 1.5:
            # Instant hook: animated vertical split wipe July 2D vs Dec 2.5D!
            f_old = K.fit_cover(jul.at(t + 2.8), W, 756, focus_x=0.58, focus_y=0.42, zoom=1.18)
            f_new = K.fit_cover(m1.at(t + 2.0), W, 756, zoom=1.08)
            cv.blit(K.bg_fill(f_new, (52, 58, 70)), (0, 0))
            cv.blit(vig, (0, 0))
            split_x = int(W * (0.28 + 0.44 * (0.5 + 0.5 * math.sin(t * 3.6))))
            comp = f_new.copy()
            comp.blit(f_old.subsurface((0, 0, split_x, 756)), (0, 0))
            pygame.draw.line(comp, K.GOLD, (split_x, 0), (split_x, 756), 6)
            K.draw_panel(cv, comp, 900, border=K.AMBER, thickness=4)
            _header(cv, "5 MONTHS AGO", "VS  NOW", col2=K.GOLD, sz1=90, sz2=92)
            K.draw_pill(cv, "JULY 2026", 575, cx=190, border=K.ASH, color=K.BONE, size=24)
            K.draw_pill(cv, "DEC 2026", 575, cx=W - 190, border=K.AMBER, color=K.GOLD, size=24)
            _caption(cv, "SAME PYTHON GAME. SAME MISSION.", size=28)
        elif t < 5.0:
            lt = t - 1.5
            f = jul.at(2.4 + lt * 0.9)
            _compose_single(cv, vig, f, focus_x=0.58, focus_y=0.42, zoom=1.16 + 0.04 * (lt / 3.5), border=K.ASH, bg_mult=(42, 44, 52))
            _header(cv, "JULY 20, 2026", "THE FIRST COMMIT", col1=K.BONE, col2=K.ASH, sz1=88, sz2=52, y2=282)
            if lt < 1.15:
                _caption(cv, "34 PYTHON FILES  ·  FLAT 2D", color=K.BONE, border=K.ASH)
            elif lt < 2.3:
                _caption(cv, "3 MISSIONS  ·  ZERO 3D ENGINE", color=K.BONE, border=K.ASH)
            else:
                _caption(cv, "FAKE MP SERVER BROWSER", color=K.CRIMSON, border=K.CRIMSON)
        elif t < 8.5:
            lt = t - 5.0
            f = m1.at(lt)
            _compose_single(cv, vig, f, zoom=1.08 + 0.06 * K.ease_out(lt / 3.5), border=K.AMBER)
            _header(cv, "DECEMBER 2026", "SAME MISSION  ·  2.5D", col1=K.GOLD, col2=K.BONE, sz1=88, sz2=56, y2=286)
            _caption(cv, "REAL WALLS · SHADOWS · LIGHTING", color=K.GOLD)
            if lt < 0.25:
                cv = K.apply_glitch(cv, (0.25 - lt) * 2.4, i)
                K.flash_overlay(cv, (0.25 - lt) * 2.8)
        elif t < 12.0:
            lt = t - 8.5
            _compose_single(cv, vig, m6.at(lt), zoom=1.06 + 0.08 * (lt / 3.5), border=K.AMBER)
            _header(cv, "NOW IN FULL 3D", "M6: BORDER TRAIN", col1=K.BONE, col2=K.AMBER, sz1=86, sz2=58, y2=286)
            _caption(cv, "OPENGL 3.3  ·  VOLUMETRIC BEAMS")
            if lt < 0.14:
                K.flash_overlay(cv, (0.14 - lt) * 4.0)
        elif t < 15.0:
            lt = t - 12.0
            _compose_single(cv, vig, m8c.at(lt), zoom=1.05 + 0.06 * (lt / 3.0), border=K.CRIMSON)
            _header(cv, "8 MISSIONS", "HIGHWAY CHASE 3D", col1=K.GOLD, col2=K.BONE, sz1=90, sz2=56, y2=286)
            _caption(cv, "20 OST TRACKS  ·  446+ VO LINES", border=K.CRIMSON)
        elif t < 17.8:
            lt = t - 15.0
            _compose_single(cv, vig, m8m.at(lt), zoom=1.08 + 0.06 * (lt / 2.8), border=K.AMBER)
            _header(cv, "551 PYTHON FILES", "317,775 LINES OF CODE", col1=K.GOLD, col2=K.BONE, sz1=84, sz2=52, y2=286)
            _caption(cv, "31 CUSTOM 3D MESH ASSETS")
        elif t < 20.8:
            lt = t - 17.8
            _compose_single(cv, vig, mp.at(lt), zoom=1.06, border=K.TEAL)
            _header(cv, "REAL P2P", "MULTIPLAYER", col1=K.BONE, col2=K.TEAL, sz1=90, sz2=88)
            _caption(cv, "5 ARENAS · BOMB DEFUSAL · FP/OTS", color=K.BONE, border=K.TEAL)
        else:
            lt = t - 20.8
            K.draw_end_card_safe(cv, K.bg_fill(m6.at(2.0), (42, 48, 58)), lt,
                                 "34 FILES  ->  551 FILES  IN 5 MONTHS",
                                 "PLAY NOW  ·  LINK IN BIO")
        if t < 20.8:
            K.draw_progress_bar(cv, t / dur)
            K.draw_brand_footer(cv)
        if not cover_saved and abs(t - 0.65) < 0.02:
            _save_cover(cv, 1)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


# ===========================================================================
# SHORT 2: 3D FPS IN PYTHON — NO UNITY / GODOT / UNREAL (22.0 s)
# ===========================================================================
def build_short_2() -> Path:
    dur = 22.0
    m6 = _clip("m6_train")
    m6sw = _clip("m6_train_sw")
    m7r = _clip("m7_raid")
    m8m = _clip("m8_mansion")
    mp = K.ClipReader(MP_TRAILER, fps=FPS, max_w=1080, start=0.0, duration=4.2)

    mix = K.new_mix(dur)
    ost = K.load_audio(K.OST_DIR / "13_wet_concrete.mp3")
    K.add_clip(mix, ost, 0.0, gain=0.60, src_start=8.0, src_dur=22.0, fade_in=0.08, fade_out=1.5)
    K.add_sfx(mix, "gunshot_rifle.ogg", 0.35, gain=0.48, max_dur=0.5)
    K.add_sfx(mix, "gunshot_rifle.ogg", 1.15, gain=0.42, max_dur=0.5)
    K.add_whoosh(mix, 4.4, dur=0.25, gain=0.30, seed=11)
    K.add_bass_hit(mix, 8.0, gain=0.70, f0=110.0, f1=34.0)
    K.add_sfx(mix, "shotgun_blast.ogg", 13.4, gain=0.48, max_dur=0.55)
    K.add_sfx(mix, "explosion.ogg", 16.0, gain=0.40, max_dur=0.9)
    K.add_bass_hit(mix, 18.8, gain=0.62, f0=96.0, f1=34.0)
    wav = K.save_wav(mix, OUT / "audio" / "s02.wav")

    out_mp4 = OUT / "02_3d_fps_in_python.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 4.5:
            _compose_single(cv, vig, m6.at(t + 0.5), zoom=1.10 + 0.06 * (t / 4.5))
            _header(cv, "I BUILT A 3D FPS", "IN PYTHON.", col1=K.BONE, col2=K.AMBER, sz1=84, sz2=102)
            _caption(cv, "NO UNITY.  NO GODOT.  NO UNREAL.", color=K.GOLD)
        elif t < 8.0:
            lt = t - 4.5
            _compose_single(cv, vig, mp.at(lt), zoom=1.08, border=K.TEAL)
            _header(cv, "PRESS [V]", "TPS  <->  FPS", col1=K.BONE, col2=K.TEAL, sz1=78, sz2=90)
            _caption(cv, "LIVE RECOIL  ·  RAGDOLLS  ·  ADS", color=K.BONE, border=K.TEAL)
            if lt < 0.12:
                K.flash_overlay(cv, (0.12 - lt) * 4.2)
        elif t < 13.0:
            lt = t - 8.0
            _compose_split(
                cv, vig, m6.at(lt), m6sw.at(lt),
                top_label="OPENGL 3.3", bot_label="CPU SOFTWARE",
                top_col=K.AMBER, bot_col=K.TEAL,
                top_zoom=1.06, bot_zoom=1.06,
            )
            _header(cv, "2 BACKENDS", "1 CUSTOM ENGINE", col1=K.GOLD, col2=K.BONE, sz1=84, sz2=64, y2=286)
            _caption(cv, "SILENT FALLBACK IF NO GPU!", color=K.BONE, border=K.TEAL)
        elif t < 16.0:
            lt = t - 13.0
            _compose_single(cv, vig, m7r.at(lt), zoom=1.10, border=K.CRIMSON)
            _header(cv, "REAL SHADERS", "SHADOWS & FOG", col1=K.BONE, col2=K.CRIMSON, sz1=82, sz2=72, y2=288)
            _caption(cv, "PUDDLES · VOLUMETRIC BEAMS · BLOOM", border=K.CRIMSON)
        elif t < 18.8:
            lt = t - 16.0
            _compose_single(cv, vig, m8m.at(lt), zoom=1.08, border=K.AMBER)
            _header(cv, "YES, PYGAME.", "60 FPS ON GPU", col1=K.GOLD, col2=K.BONE, sz1=90, sz2=66, y2=288)
            _caption(cv, "31 CUSTOM 3D MESHES FROM .GLB")
        else:
            lt = t - 18.8
            K.draw_end_card_safe(cv, K.bg_fill(m6.at(1.2), (42, 48, 58)), lt,
                                 "GUESS THE FRAME RATE IN COMMENTS",
                                 "CALL OF ACARISTAN  ·  LINK IN BIO")
        if t < 18.8:
            K.draw_progress_bar(cv, t / dur)
            K.draw_brand_footer(cv)
        if not cover_saved and abs(t - 1.2) < 0.02:
            _save_cover(cv, 2)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


# ===========================================================================
# SHORT 3: THIS GAME COULDN'T PICK ONE GENRE (22.0 s)
# ===========================================================================
def build_short_3() -> Path:
    dur = 22.0
    m1 = _clip("m1_25d")
    m2 = _clip("m2_sniper")
    m3 = _clip("m3_os", start=1.55, duration=4.2)
    m4 = K.ClipReader(M4_EXISTING, fps=FPS, max_w=1000, start=0.0, duration=4.0) if M4_EXISTING.exists() else _clip("m8_mansion")
    m6 = _clip("m6_train")
    m7g = _clip("m7_goat")
    m7c = _clip("m7_choice")

    segs = [
        (0.0, 2.7, m1, "M1: 2.5D STEALTH", "SILENT INFILTRATION", K.AMBER, 1.08),
        (2.7, 5.4, m2, "M2: SNIPER AMBUSH", "3D ROUTE 12 DUEL", K.CRIMSON, 1.05),
        (5.4, 8.1, m3, "M3: HACKING OS", "UPLOAD THE EVIDENCE", K.TEAL, 1.02),
        (8.1, 10.8, m4, "M4: STREET SIEGE", "48-HOUR CURFEW", K.AMBER, 1.06),
        (10.8, 13.5, m6, "M6: TRAIN FPS", "MOVING BORDER CARRIAGE", K.CRIMSON, 1.08),
        (13.5, 16.2, m7g, "M7: ...GOAT RESCUE?", "YES. REALLY.", K.GOLD, 1.42),
        (16.2, 19.0, m7c, "M8: PICK A CHANNEL", "NO SPOILERS HERE.", K.BONE, 1.02),
    ]

    mix = K.new_mix(dur)
    ost = K.load_audio(K.OST_DIR / "01_call_of_acaristan.mp3")
    K.add_clip(mix, ost, 0.0, gain=0.58, src_start=12.0, src_dur=19.0, fade_in=0.1, fade_out=0.4)
    K.add_clip(mix, ost, 19.0, gain=0.52, src_start=40.0, src_dur=3.0, fade_in=0.05, fade_out=1.2)
    for st, *_ in segs[1:]:
        K.add_whoosh(mix, st - 0.10, dur=0.22, gain=0.30, seed=int(st * 13))
    K.add_sfx(mix, "m6_switch_click.ogg", 16.4, gain=0.55)
    K.add_bass_hit(mix, 19.0, gain=0.72, f0=108.0, f1=32.0)
    wav = K.save_wav(mix, OUT / "audio" / "s03.wav")

    out_mp4 = OUT / "03_cant_pick_one_genre.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 19.0:
            seg = next(s for s in segs if s[0] <= t < s[1])
            st, en, clip, label, sub, col, zm = seg
            lt = t - st
            _compose_single(cv, vig, clip.at(lt), zoom=zm + 0.04 * (lt / (en - st)), border=col)
            _header(cv, "THIS GAME COULDN'T", "PICK ONE GENRE", col1=K.BONE, col2=K.AMBER, sz1=78, sz2=82)
            pop = 1.0 + 0.14 * (1.0 - K.ease_out(lt / 0.18))
            pill_surf = K.stroke_text(label, "jersey", 66, col, stroke=5)
            K.blit_centered(cv, pill_surf, 1385, scale=pop)
            _caption(cv, sub, y=1470, color=K.BONE, border=col, size=26)
            if lt < 0.10 and st > 0.1:
                K.flash_overlay(cv, (0.10 - lt) * 3.8)
            K.draw_progress_bar(cv, t / dur, color=col)
            K.draw_brand_footer(cv)
        else:
            lt = t - 19.0
            K.draw_end_card_safe(cv, K.bg_fill(m6.at(1.0), (42, 48, 58)), lt,
                                 "WHICH MISSION WOULD YOU TRY FIRST?",
                                 "8 MISSIONS  ·  2 ENDINGS")
        if not cover_saved and abs(t - 11.4) < 0.02:
            _save_cover(cv, 3)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


# ===========================================================================
# SHORT 4: SERIOUS SPY THRILLER... THEN A GOAT & PIG (22.0 s)
# ===========================================================================
def build_short_4() -> Path:
    dur = 22.0
    m2 = _clip("m2_sniper")
    m6 = _clip("m6_train")
    goat = _clip("m7_goat")
    pig = _clip("m7_pig")
    mg = _clip("m7_minigame")
    raid = _clip("m7_raid")

    mix = K.new_mix(dur)
    ost_noir = K.load_audio(K.OST_DIR / "03_quiet_on_route_12.mp3")
    ost_farm = K.load_audio(K.OST_DIR / "09_fallow_ground.mp3")
    ost_hit = K.load_audio(K.OST_DIR / "15_cold_iron.mp3")

    K.add_clip(mix, ost_noir, 0.0, gain=0.58, src_start=6.0, src_dur=5.15, fade_in=0.1, fade_out=0.05)
    K.add_vinyl_stop(mix, ost_noir, 11.15, 5.15, dur=0.55, gain=0.78)
    K.add_clip(mix, ost_farm, 5.75, gain=0.56, src_start=4.0, src_dur=9.85, fade_in=0.18, fade_out=0.15)
    K.add_bass_hit(mix, 15.6, gain=0.82, f0=122.0, f1=30.0)
    K.add_sfx(mix, "shotgun_blast.ogg", 15.72, gain=0.58, max_dur=0.6)
    K.add_clip(mix, ost_hit, 15.6, gain=0.60, src_start=42.0, src_dur=6.4, fade_in=0.05, fade_out=1.5)
    K.add_whoosh(mix, 8.9, dur=0.22, gain=0.26, seed=42)
    wav = K.save_wav(mix, OUT / "audio" / "s04.wav")

    out_mp4 = OUT / "04_spy_thriller_vs_goat.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 2.6:
            _compose_single(cv, vig, m2.at(t), zoom=1.08, border=K.ASH, bg_mult=(42, 46, 56))
            _header(cv, "A DARK", "SPY THRILLER.", col1=K.BONE, col2=K.ASH, family="oswald", sz1=84, sz2=92)
            _caption(cv, "POLITICAL CORRUPTION. BLACK SITES.", color=K.BONE, border=K.ASH, size=26)
        elif t < 5.2:
            lt = t - 2.6
            _compose_single(cv, vig, m6.at(lt), zoom=1.10, border=K.ASH, bg_mult=(42, 46, 56))
            _header(cv, "A DEAD-SERIOUS", "MANHUNT.", col1=K.BONE, col2=K.CRIMSON, family="oswald", sz1=78, sz2=94)
            _caption(cv, "NO JOKES. PURE SURVIVAL.", color=K.BONE, border=K.CRIMSON, size=26)
        elif t < 9.0:
            lt = t - 5.2
            _compose_single(cv, vig, goat.at(lt), zoom=1.38 + 0.06 * math.sin(lt * 1.4), focus_y=0.52, border=K.GOLD, bg_mult=(84, 72, 44))
            _header(cv, "...AND THEN", "GOAT RESCUE.", col1=K.BONE, col2=K.GOLD, sz1=76, sz2=92)
            _caption(cv, "MISSION 7: CATCH BODI'S GOAT", color=K.GOLD, border=K.GOLD, size=28)
            if lt < 0.28:
                cv = K.apply_glitch(cv, (0.28 - lt) * 2.2, i)
        elif t < 13.2:
            lt = t - 9.0
            # Full hero square panel for Bodi's 3D pig turntable (front snout stares right at viewer around t=3.9!)
            f = pig.at(lt + 0.8)
            cv.blit(K.bg_fill(f, (92, 76, 54)), (0, 0))
            cv.blit(vig, (0, 0))
            img = K.fit_cover(f, 920, 860, zoom=1.04 + 0.08 * math.sin(lt * 0.9))
            K.draw_panel(cv, img, 895, border=K.GOLD, thickness=5)
            _header(cv, "BODI'S PIG.", "32-FRAME WALK CYCLE.", col1=K.GOLD, col2=K.BONE, sz1=96, sz2=54, y2=288)
            _caption(cv, "YES, WE MODELED NOSTRILS.", color=K.GOLD, border=K.GOLD, size=30)
        elif t < 15.6:
            lt = t - 13.2
            # Tight exact bounding crop around the tractor minigame card
            f_mg = mg.at(lt)
            # Exact card_rect() bounds in m7/minigames (CARD_W=540 centered on 1000x700 at y=56)
            mg_w, mg_h = f_mg.get_size()
            x0_m = int(mg_w * 0.22)
            y0_m = int(mg_h * 0.068)
            cw_m = int(mg_w * 0.56)
            ch_m = int(mg_h * 0.215)
            card = f_mg.subsurface((x0_m, y0_m, cw_m, ch_m))
            cv.blit(K.bg_fill(f_mg, (76, 62, 42)), (0, 0))
            cv.blit(vig, (0, 0))
            scaled = K.fit_contain(card, W - 36, 560, nearest=False)
            K.draw_panel(cv, scaled, 880, border=K.AMBER, thickness=4)
            _header(cv, "ALSO:", "TRACTOR MINIGAME.", col1=K.BONE, col2=K.AMBER, sz1=72, sz2=76, y2=286)
            _caption(cv, "PREP THE FARM BEFORE NIGHTFALL", color=K.BONE, border=K.AMBER, size=26)
        elif t < 18.8:
            lt = t - 15.6
            _compose_single(cv, vig, raid.at(lt), zoom=1.12, border=K.CRIMSON, bg_mult=(68, 36, 32))
            _header(cv, "OKAY.", "BACK TO SHOOTING.", col1=K.CRIMSON, col2=K.BONE, sz1=84, sz2=76, y2=288)
            _caption(cv, "SAME MISSION. 20 MINUTES LATER.", color=K.BONE, border=K.CRIMSON, size=28)
            if lt < 0.16:
                K.flash_overlay(cv, (0.16 - lt) * 4.5, (255, 196, 150))
        else:
            lt = t - 18.8
            K.draw_end_card_safe(cv, K.bg_fill(pig.at(1.0), (54, 46, 34)), lt,
                                 "100% SERIOUS SPY THRILLER",
                                 "PLAY M7 FALLOW GROUND")
        if t < 18.8:
            K.draw_progress_bar(cv, t / dur, color=K.GOLD if 5.2 <= t < 15.6 else K.CRIMSON)
            K.draw_brand_footer(cv)
        if not cover_saved and abs(t - 12.1) < 0.02:
            _save_cover(cv, 4)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


# ===========================================================================
# SHORT 5: SECRET ROTARY PHONE IN THE MAIN MENU (24.0 s) — NO 0012 SPOILER!
# ===========================================================================
def build_short_5() -> Path:
    dur = 24.0
    phone = _clip("menu_phone", max_w=1000)

    # Map short timeline -> raw menu_phone.mp4 (15.0 s long)
    # raw 0.0..1.2  ringing idle
    # raw 1.2..2.85 open + dial 2019
    # raw 2.85..6.8 hold 2019 (Balaceanu!)
    # raw 7.0..8.5  dial 4471
    # raw 8.5..10.8 hold 4471 (Relay 07!)
    # raw 11.0..12.3 dial 0666
    # raw 12.3..15.0 hold 0666 (CORRUPTED CRT!)
    mix = K.new_mix(dur)
    ost = K.load_audio(K.OST_DIR / "19_paper_trail.mp3")
    K.add_clip(mix, ost, 0.0, gain=0.40, src_start=0.0, src_dur=20.2, fade_in=0.3, fade_out=0.2)
    K.add_sfx(mix, "phone_ring.ogg", 0.25, gain=0.72, max_dur=1.4)
    K.add_sfx(mix, "phone_pickup.ogg", 2.45, gain=0.76)
    K.add_rotary_dial(mix, "2019", 2.9, gain=0.62)
    K.add_sfx(mix, "radio_static.ogg", 4.7, gain=0.52, max_dur=0.6)
    K.add_rotary_dial(mix, "4471", 9.6, gain=0.62)
    K.add_sfx(mix, "menu_click.ogg", 11.4, gain=0.64)
    K.add_rotary_dial(mix, "0666", 14.8, gain=0.62)
    K.add_sfx(mix, "crt_whine.ogg", 16.8, gain=0.38, max_dur=3.4)
    K.add_glitch_burst(mix, 18.4, dur=0.55, gain=0.75, seed=66)
    K.add_glitch_burst(mix, 19.3, dur=0.75, gain=0.82, seed=67)
    K.add_bass_hit(mix, 20.2, gain=0.82, f0=92.0, f1=28.0)
    wav = K.save_wav(mix, OUT / "audio" / "s05.wav")

    out_mp4 = OUT / "05_secret_menu_phone.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    def _raw_t(t: float) -> float:
        if t < 2.6:
            return min(1.18, t * 0.45)
        if t < 9.2:
            return 1.2 + (t - 2.6) * ((6.75 - 1.2) / 6.6)
        if t < 14.6:
            return 7.0 + (t - 9.2) * ((10.75 - 7.0) / 5.4)
        return min(14.95, 11.0 + (t - 14.6) * ((14.9 - 11.0) / 5.6))

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 20.2:
            f = phone.at(_raw_t(t), loop=False)
            # Focus tightly on the phone dialpad card / Biribel / CRT on the right half
            if t < 2.6:
                _compose_single(cv, vig, f, zoom=1.08, focus_x=0.58, focus_y=0.52, border=K.AMBER)
                _header(cv, "HIDDEN IN OUR", "MAIN MENU", col1=K.BONE, col2=K.AMBER, sz1=80, sz2=88)
                _caption(cv, "PRESS [P] TO ANSWER THE PHONE", color=K.GOLD)
            elif t < 9.2:
                _compose_single(cv, vig, f, zoom=1.18, focus_x=0.66, focus_y=0.45, border=K.GOLD)
                _header(cv, "DIAL: 2019", "PRIME MINISTER", col1=K.GOLD, col2=K.BONE, sz1=96, sz2=58, y2=286)
                _caption(cv, "PRIVATE LINE  ·  WATCH HIS FACE", color=K.BONE, border=K.GOLD)
            elif t < 14.6:
                _compose_single(cv, vig, f, zoom=1.18, focus_x=0.66, focus_y=0.45, border=K.TEAL)
                _header(cv, "DIAL: 4471", "RELAY 07 CRT", col1=K.TEAL, col2=K.BONE, sz1=96, sz2=58, y2=286)
                _caption(cv, "SECRET DIAGNOSTIC LINE", color=K.BONE, border=K.TEAL)
            else:
                lt = t - 14.6
                _compose_single(cv, vig, f, zoom=1.22 + 0.08 * (lt / 5.6), focus_x=0.66, focus_y=0.45, border=K.CRIMSON)
                _header(cv, "DIAL: 0666", "DON'T CALL THIS.", col1=K.CRIMSON, col2=K.BONE, sz1=98, sz2=56, y2=286)
                _caption(cv, "UNKNOWN // DEAD CARRIER", color=K.CRIMSON, border=K.CRIMSON)
                if t > 18.2:
                    g = min(1.0, (t - 18.2) / 1.8)
                    cv = K.apply_glitch(cv, g * 0.95, i)
            K.draw_progress_bar(cv, t / dur, color=K.CRIMSON if t >= 14.6 else K.GOLD)
            K.draw_brand_footer(cv)
        else:
            lt = t - 20.2
            K.draw_end_card_safe(cv, K.bg_fill(phone.at(5.0, loop=False), (38, 42, 52)), lt,
                                 "MORE NUMBERS ON THE CORKBOARD",
                                 "WHAT DID YOU FIND? COMMENT BELOW")
        if not cover_saved and abs(t - 6.8) < 0.02:
            _save_cover(cv, 5)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


# ===========================================================================
# SHORT 6: PC vs ANDROID BUILD PREVIEW (22.0 s) — 100% HONEST LABELING
# ===========================================================================
def build_short_6() -> Path:
    dur = 22.0
    m1_pc = _clip("m1_25d")
    m1_mob = _clip("mobile_m1", max_w=1080)
    m6_pc = _clip("m6_train")
    m6_mob = _clip("mobile_m6", max_w=1080)

    mix = K.new_mix(dur)
    ost = K.load_audio(K.OST_DIR / "18_to_the_crossing.mp3")
    K.add_clip(mix, ost, 0.0, gain=0.58, src_start=8.0, src_dur=22.0, fade_in=0.1, fade_out=1.5)
    K.add_whoosh(mix, 4.9, dur=0.24, gain=0.28, seed=61)
    K.add_bass_hit(mix, 10.4, gain=0.70, f0=106.0, f1=34.0)
    K.add_sfx(mix, "gunshot_rifle.ogg", 11.2, gain=0.38, max_dur=0.45)
    K.add_whoosh(mix, 15.4, dur=0.24, gain=0.28, seed=62)
    K.add_bass_hit(mix, 18.8, gain=0.62, f0=96.0, f1=34.0)
    wav = K.save_wav(mix, OUT / "audio" / "s06.wav")

    out_mp4 = OUT / "06_android_mobile_port.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 5.0:
            _compose_split(
                cv, vig, m1_pc.at(t), m1_mob.at(t),
                top_label="PC BUILD", bot_label="ANDROID PREVIEW",
                top_col=K.AMBER, bot_col=K.TEAL,
                top_zoom=1.06, bot_zoom=1.00,
            )
            _header(cv, "YES, IT HAS AN", "ANDROID BUILD", col1=K.BONE, col2=K.TEAL, sz1=80, sz2=88)
            _caption(cv, "CUSTOM PYTHON + GLES 3.0 ENGINE", color=K.BONE, border=K.TEAL, size=26)
        elif t < 10.5:
            lt = t - 5.0
            f = m1_mob.at(lt + 0.5)
            _compose_single(cv, vig, f, panel_h=560, panel_y=870, zoom=1.0, border=K.TEAL)
            _header(cv, "TOUCH CONTROLS", "TWIN-STICK + AIM ASSIST", col1=K.TEAL, col2=K.BONE, sz1=80, sz2=48, y2=286)
            _caption(cv, "ANDROID BUILD PREVIEW  ·  LIVE HUD", color=K.BONE, border=K.TEAL, size=26)
        elif t < 15.5:
            lt = t - 10.5
            _compose_split(
                cv, vig, m6_pc.at(lt), m6_mob.at(lt),
                top_label="PC OPENGL 3.3", bot_label="MOBILE GLES 3.0",
                top_col=K.AMBER, bot_col=K.TEAL,
                top_zoom=1.06, bot_zoom=1.0,
            )
            _header(cv, "NOT A 2D", "DOWNGRADE.", col1=K.BONE, col2=K.GOLD, sz1=86, sz2=90)
            _caption(cv, "FULL 3D  ·  ADAPTIVE RESOLUTION", color=K.GOLD, border=K.TEAL, size=26)
            if lt < 0.12:
                K.flash_overlay(cv, (0.12 - lt) * 3.8)
        elif t < 18.8:
            lt = t - 15.5
            f = m6_mob.at(lt + 1.0)
            _compose_single(cv, vig, f, panel_h=560, panel_y=870, zoom=1.0, border=K.TEAL)
            _header(cv, "FULL CAMPAIGN", "446 VOICED LINES", col1=K.GOLD, col2=K.BONE, sz1=82, sz2=56, y2=286)
            _caption(cv, "ANDROID PREVIEW  ·  NOT PHONE FOOTAGE", color=K.ASH, border=K.TEAL, size=24)
        else:
            lt = t - 18.8
            K.draw_end_card_safe(cv, K.bg_fill(m6_mob.at(1.0), (42, 52, 62)), lt,
                                 "PC OR ANDROID  —  WHICH FIRST?",
                                 "DROP A COMMENT BELOW")
        if t < 18.8:
            K.draw_progress_bar(cv, t / dur, color=K.TEAL)
            K.draw_brand_footer(cv)
        if not cover_saved and abs(t - 11.4) < 0.02:
            _save_cover(cv, 6)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4} ({vw.count} frames)")
    return out_mp4


METADATA_MD = """# Call of Acaristan — YouTube Shorts Pack

6 vertical Shorts (1080x1920, 30 fps, H.264 + AAC 192 kbps). Zero major story spoilers.

> **Note on Short #6:** Uses authentic `ACA_PLATFORM=mobile` preview captures (`1516x700` aspect-matched Android canvas + real `TouchOverlay` + `mobile_en.json` strings), clearly labelled `ANDROID PREVIEW` — replace or splice phone-in-hand footage anytime once recorded on your device.

## 1. `01_5_months_vs_now.mp4` (cover: `thumb_01.jpg`)
- **Title:** 5 months ago vs NOW (custom Python game) #shorts #indiegame
- **Description:** July 20, 2026: 34 Python files, flat 2D, fake server browser. December 2026: 551 files, 317k lines, 8 missions, custom OpenGL 3.3 3D, real P2P multiplayer. #shorts #gamedev #indiegame #python #CallOfAcaristan
- **Pinned comment:** Which jump surprised you most — the 2.5D overhaul or full 3D?

## 2. `02_3d_fps_in_python.mp4` (cover: `thumb_02.jpg`)
- **Title:** I built a 3D FPS in Python (no Unity, no Godot, no Unreal) #shorts
- **Description:** Custom dual-backend engine: OpenGL 3.3 Core with silent CPU software fallback, shaders, ragdolls, and 31 custom 3D meshes. #shorts #gamedev #python #pygame #indiegame
- **Pinned comment:** Guess the FPS on a custom Python engine before checking!

## 3. `03_cant_pick_one_genre.mp4` (cover: `thumb_03.jpg`)
- **Title:** This indie game couldn't pick ONE genre #shorts #indiegame
- **Description:** Stealth, highway sniper, retro hacking OS, street siege, moving train FPS, goat rescue, and a branching radio finale. #shorts #gamedev #CallOfAcaristan
- **Pinned comment:** Which mission would you skip straight to?

## 4. `04_spy_thriller_vs_goat.mp4` (cover: `thumb_04.jpg`)
- **Title:** We made a serious spy thriller... then added a goat and pig #shorts
- **Description:** Dark Eastern-European noir meets Bodi's 32-frame walk-cycle pig (with nostrils). #shorts #indiegame #gamedev #CallOfAcaristan
- **Pinned comment:** Rate Bodi's pig 1-10.

## 5. `05_secret_menu_phone.mp4` (cover: `thumb_05.jpg`)
- **Title:** Hidden inside our main menu is a secret rotary phone #shorts
- **Description:** Press [P] in the safehouse menu and start dialing extensions. Don't call 0666. #shorts #indiegame #easteregg #CallOfAcaristan
- **Pinned comment:** There are more codes pinned on the corkboard — who's trying them?

## 6. `06_android_mobile_port.mp4` (cover: `thumb_06.jpg`)
- **Title:** Our custom Python 3D game has an Android build #shorts #indiegame
- **Description:** PC OpenGL 3.3 vs Android Preview build side-by-side with twin-stick touch controls, GLES 3.0 shaders, and adaptive resolution. #shorts #androidgaming #gamedev #CallOfAcaristan
- **Pinned comment:** PC build or Android APK — which one are you playing first?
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
    ap.add_argument("nums", nargs="*", type=int, help="Short numbers 1..6")
    ap.add_argument("--no-sheet", action="store_true")
    args = ap.parse_args()

    import os
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    OUT.mkdir(parents=True, exist_ok=True)
    targets = args.nums or [1, 2, 3, 4, 5, 6]
    built = []
    for k in targets:
        built.append(BUILDERS[k]())

    (OUT / "youtube_metadata.md").write_text(METADATA_MD, encoding="utf-8")
    if not args.no_sheet:
        all_mp4s = [OUT / f for f in (
            "01_5_months_vs_now.mp4",
            "02_3d_fps_in_python.mp4",
            "03_cant_pick_one_genre.mp4",
            "04_spy_thriller_vs_goat.mp4",
            "05_secret_menu_phone.mp4",
            "06_android_mobile_port.mp4",
        ) if (OUT / f).exists()]
        sheet = K.make_contact_sheet(all_mp4s, OUT / "contact_sheet.jpg")
        print(f"[SHEET] {sheet}")
    print("SHORTS PACK OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
