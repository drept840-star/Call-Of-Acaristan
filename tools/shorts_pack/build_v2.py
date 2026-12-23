"""Call of Acaristan YouTube Shorts v2 — choreographed gameplay, cinema audio, honest pre-release CTAs.

Usage:
    python tools/shorts_pack/build_v2.py           # build all 6
    python tools/shorts_pack/build_v2.py 1 2 5     # build selected shorts
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pygame  # noqa: E402
import kit as K  # noqa: E402
import audio_v2 as A  # noqa: E402

W, H, FPS = K.W, K.H, K.FPS
ROOT = K.ROOT
OUT = K.OUT_DIR
RAW = K.RAW_DIR

# Choreographed, human-feeling existing masters
CALL_MP4 = ROOT / "outputs" / "trailer_call" / "the_call_trailer.mp4"
MP_MP4 = ROOT / "outputs" / "trailer_mp" / "krapnet_multiplayer_1080p60.mp4"
MP_WAV = ROOT / "outputs" / "trailer_mp" / "audio.wav"
M1_3D = ROOT / "trailers" / "announce_25d" / "clips" / "m1_3d.mp4"
M1_3D_FOLEY = ROOT / "trailers" / "announce_25d" / "clips" / "m1_3d.foley.json"

# Pre-mastered VO recordings
VO_BALACEANU_007 = ROOT / "assets" / "voice" / "Balaceanu" / "VO_007.wav"
VO_BODI_221 = ROOT / "assets" / "voice" / "Bodi" / "VO_221.wav"


def _crop_letterbox(src: pygame.Surface, frac_y: float = 0.128) -> pygame.Surface:
    """Strip 2.39:1 top/bottom black bars from the_call_trailer.mp4."""
    w, h = src.get_size()
    bar = int(round(h * frac_y))
    return src.subsurface((0, bar, w, max(16, h - 2 * bar)))


def _call_clip(start: float, duration: float) -> tuple[K.ClipReader, bool]:
    return K.ClipReader(CALL_MP4, fps=FPS, max_w=1280, start=start, duration=duration), True


def _raw(name: str, *, max_w: int = 1000, start: float = 0.0, duration: float | None = None) -> K.ClipReader:
    return K.ClipReader(RAW / f"{name}.mp4", fps=FPS, max_w=max_w, start=start, duration=duration)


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
    strip_lb: bool = False,
) -> pygame.Rect:
    if strip_lb:
        frame = _crop_letterbox(frame)
    dst.blit(K.bg_fill(frame, bg_mult), (0, 0))
    dst.blit(vig, (0, 0))
    img = K.fit_cover(frame, panel_w, panel_h, focus_x=focus_x, focus_y=focus_y, zoom=zoom)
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
    top_zoom: float = 1.0,
    bot_zoom: float = 1.0,
) -> None:
    dst.blit(K.bg_fill(top_frame, (44, 48, 58)), (0, 0))
    dst.blit(vig, (0, 0))
    pw, ph = W, 456
    t_img = K.fit_cover(top_frame, pw, ph, zoom=top_zoom)
    b_img = K.fit_cover(bot_frame, pw, ph, zoom=bot_zoom)
    r_top = K.draw_panel(dst, t_img, 635, border=top_col, thickness=4)
    r_bot = K.draw_panel(dst, b_img, 1135, border=bot_col, thickness=4)
    K.draw_pill(dst, top_label, r_top.top + 38, cx=205, border=top_col, color=K.BONE, size=24, pad_x=18, pad_y=8)
    K.draw_pill(dst, bot_label, r_bot.top + 38, cx=245, border=bot_col, color=K.BONE, size=24, pad_x=18, pad_y=8)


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
    K.blit_centered(dst, K.stroke_text(line1, family, sz1, col1, stroke=6), y1)
    if line2:
        K.blit_centered(dst, K.stroke_text(line2, family, sz2, col2, stroke=6), y2)


def _caption(dst: pygame.Surface, text: str, *, y: int = 1410, color: tuple[int, int, int] = K.GOLD, border: tuple[int, int, int] = K.AMBER, size: int = 29) -> None:
    K.draw_pill(dst, text, y, border=border, color=color, size=size, pad_x=26, pad_y=12)


def _footer(dst: pygame.Surface, text: str = "COMING SOON  ·  FOLLOW FOR UPDATES") -> None:
    K.blit_centered(dst, K.stroke_text(text, "departure", 24, K.ASH, stroke=3), 1565)


# ===========================================================================
# SHORT 1: 5 MONTHS AGO vs NOW (24.0 s)
# ===========================================================================
def build_short_1() -> Path:
    dur = 24.0
    jul = _raw("jul20")
    m1 = K.ClipReader(M1_3D, fps=FPS, max_w=1000, start=2.0, duration=6.0)
    call_chase, _ = _call_clip(42.0, 3.8)
    call_heli, _ = _call_clip(47.8, 3.4)
    call_mansion, _ = _call_clip(24.0, 3.2)
    mp_shot = K.ClipReader(MP_MP4, fps=FPS, max_w=1080, start=41.6, duration=3.5)

    # Cinema-grade audio: muffled lo-fi July -> silence + sharp riser -> HUGE sub-drop -> synced foley + trailer hits!
    mix = K.new_mix(dur)
    ost = K.load_audio(A.OST / "15_cold_iron.mp3")
    july_bed = ost[:, int(2.0 * A.SR):int(6.4 * A.SR)]
    july_lp = A.lowpass_hz(july_bed, 920.0, order=3)
    A.add_pan_clip(mix, july_lp, 0.0, gain=0.45, fade_in=0.12, fade_out=0.05)
    A.add_foley_json(mix, RAW / "jul20.foley.json", at_s=1.5, src_start=2.0, src_dur=2.8, weapon="pistol", gain=0.45, seed=10)
    # Silence pocket + sharp tension riser into the DEC 2026 drop!
    A.add_silence_pocket(mix, 4.35, 5.00, fade=0.05)
    A.add_trailer_riser(mix, 4.10, 0.90, gain=0.88, seed=11)
    A.add_impact_boom(mix, 5.00, gain=1.05, f0=132.0, f1=26.0, layer_rig=True)
    # Full-bandwidth blazing OST from 5.0 -> 24.0
    A.add_pan_clip(mix, ost, 5.00, gain=0.72, src_start=34.0, src_dur=19.0, fade_in=0.03, fade_out=1.4)
    # Exact frame-synced M1 2.5D gunfight foley (A* bot 41 shots, 7 kills!)
    A.add_loop_bed(mix, "rain.ogg", 5.0, 8.5, gain=0.22, fade=0.2)
    A.add_foley_json(mix, M1_3D_FOLEY, at_s=5.0, src_start=2.0, src_dur=3.5, weapon="pistol", gain=0.78, seed=12)
    # Real synced trailer cinema audio accents on the 3D setpieces
    A.add_video_audio(mix, CALL_MP4, 8.5, src_start=42.0, src_dur=3.5, gain=0.58)
    A.add_video_audio(mix, CALL_MP4, 12.0, src_start=47.8, src_dur=3.0, gain=0.65)
    A.add_video_audio(mix, CALL_MP4, 15.0, src_start=24.0, src_dur=2.8, gain=0.58)
    A.add_video_audio(mix, MP_WAV, 17.8, src_start=41.6, src_dur=3.0, gain=0.70)
    for t in (8.5, 12.0, 15.0, 17.8):
        K.add_whoosh(mix, t - 0.14, dur=0.26, gain=0.38, seed=int(t * 7))
    A.add_impact_boom(mix, 20.8, gain=0.88, f0=102.0, f1=30.0, layer_rig=True)
    wav = A.master_wav(mix, OUT / "audio" / "s01_v2.wav")

    out_mp4 = OUT / "01_5_months_vs_now.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 1.6:
            f_old = K.fit_cover(jul.at(2.0 + t), W, 756, focus_x=0.56, focus_y=0.45, zoom=1.18)
            f_new = K.fit_cover(m1.at(t), W, 756, zoom=1.08)
            cv.blit(K.bg_fill(f_new, (52, 58, 70)), (0, 0))
            cv.blit(vig, (0, 0))
            split_x = int(W * (0.28 + 0.44 * (0.5 + 0.5 * math.sin(t * 3.5))))
            comp = f_new.copy()
            comp.blit(f_old.subsurface((0, 0, split_x, 756)), (0, 0))
            pygame.draw.line(comp, K.GOLD, (split_x, 0), (split_x, 756), 6)
            K.draw_panel(cv, comp, 900, border=K.AMBER, thickness=4)
            _header(cv, "5 MONTHS AGO", "VS  NOW", col2=K.GOLD, sz1=90, sz2=92)
            K.draw_pill(cv, "JULY 2026", 575, cx=190, border=K.ASH, color=K.BONE, size=24)
            K.draw_pill(cv, "DEC 2026", 575, cx=W - 190, border=K.AMBER, color=K.GOLD, size=24)
            _caption(cv, "SAME PYTHON GAME. SAME MISSION.", size=28)
        elif t < 5.0:
            lt = t - 1.6
            _compose_single(cv, vig, jul.at(2.2 + lt * 0.9), focus_x=0.56, focus_y=0.45, zoom=1.16 + 0.04 * (lt / 3.4), border=K.ASH, bg_mult=(42, 44, 52))
            _header(cv, "JULY 20, 2026", "THE FIRST COMMIT", col1=K.BONE, col2=K.ASH, sz1=88, sz2=52, y2=282)
            if lt < 1.1:
                _caption(cv, "34 PYTHON FILES  ·  FLAT 2D", color=K.BONE, border=K.ASH)
            elif lt < 2.2:
                _caption(cv, "3 MISSIONS  ·  ZERO 3D ENGINE", color=K.BONE, border=K.ASH)
            else:
                _caption(cv, "FAKE MP SERVER BROWSER", color=K.CRIMSON, border=K.CRIMSON)
        elif t < 8.5:
            lt = t - 5.0
            _compose_single(cv, vig, m1.at(lt), zoom=1.08 + 0.05 * K.ease_out(lt / 3.5), border=K.AMBER)
            _header(cv, "DECEMBER 2026", "SAME MISSION  ·  2.5D", col1=K.GOLD, col2=K.BONE, sz1=88, sz2=56, y2=286)
            _caption(cv, "REAL WALLS · SHADOWS · LIGHTING", color=K.GOLD)
            if lt < 0.24:
                cv = K.apply_glitch(cv, (0.24 - lt) * 2.5, i)
                K.flash_overlay(cv, (0.24 - lt) * 3.0)
        elif t < 12.0:
            lt = t - 8.5
            _compose_single(cv, vig, call_chase.at(lt), zoom=1.08 + 0.05 * (lt / 3.5), border=K.AMBER, strip_lb=True)
            _header(cv, "NOW IN FULL 3D", "HIGHWAY CHASE", col1=K.BONE, col2=K.AMBER, sz1=86, sz2=62, y2=286)
            _caption(cv, "OPENGL 3.3  ·  VOLUMETRIC BEAMS")
            if lt < 0.12:
                K.flash_overlay(cv, (0.12 - lt) * 4.2)
        elif t < 15.0:
            lt = t - 12.0
            _compose_single(cv, vig, call_heli.at(lt), zoom=1.06 + 0.06 * (lt / 3.0), border=K.CRIMSON, strip_lb=True)
            _header(cv, "8 MISSIONS", "HELI DOOR-GUNNER", col1=K.GOLD, col2=K.BONE, sz1=90, sz2=56, y2=286)
            _caption(cv, "20 OST TRACKS  ·  446+ VO LINES", border=K.CRIMSON)
        elif t < 17.8:
            lt = t - 15.0
            _compose_single(cv, vig, call_mansion.at(lt), zoom=1.06 + 0.05 * (lt / 2.8), border=K.AMBER, strip_lb=True)
            _header(cv, "551 PYTHON FILES", "317,775 LINES OF CODE", col1=K.GOLD, col2=K.BONE, sz1=84, sz2=52, y2=286)
            _caption(cv, "31 CUSTOM 3D MESH ASSETS")
        elif t < 20.8:
            lt = t - 17.8
            _compose_single(cv, vig, mp_shot.at(lt), zoom=1.06, border=K.TEAL)
            _header(cv, "REAL P2P", "MULTIPLAYER", col1=K.BONE, col2=K.TEAL, sz1=90, sz2=88)
            _caption(cv, "5 ARENAS · BOMB DEFUSAL · FP/OTS", color=K.BONE, border=K.TEAL)
        else:
            K.draw_end_card_safe(cv, K.bg_fill(_crop_letterbox(call_heli.at(1.2)), (42, 48, 58)), t - 20.8,
                                 "34 FILES  ->  551 FILES  IN 5 MONTHS",
                                 "COMING SOON  ·  FOLLOW FOR UPDATES")
        if t < 20.8:
            K.draw_progress_bar(cv, t / dur)
            _footer(cv)
        if not cover_saved and abs(t - 0.65) < 0.02:
            _save_cover(cv, 1)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


# ===========================================================================
# SHORT 2: 3D FPS IN PYTHON — NO UNITY / GODOT / UNREAL (23.0 s)
# ===========================================================================
def build_short_2() -> Path:
    dur = 23.0
    mp_hook = K.ClipReader(MP_MP4, fps=FPS, max_w=1080, start=0.8, duration=5.2)
    mp_bomb = K.ClipReader(MP_MP4, fps=FPS, max_w=1080, start=28.0, duration=4.0)
    m6 = _raw("m6_train")
    m6sw = _raw("m6_train_sw")
    mp_frag = K.ClipReader(MP_MP4, fps=FPS, max_w=1080, start=41.8, duration=3.8)
    call_mansion, _ = _call_clip(24.0, 3.5)

    # Real pre-mastered trailer combat audio + frame-locked m6_train.foley.json!
    mix = K.new_mix(dur)
    A.add_video_audio(mix, MP_WAV, 0.0, src_start=0.8, src_dur=5.0, gain=0.92, fade_in=0.04, fade_out=0.08)
    A.add_video_audio(mix, MP_WAV, 5.0, src_start=28.0, src_dur=3.8, gain=0.96, fade_in=0.04, fade_out=0.10)
    A.add_impact_boom(mix, 8.8, gain=0.92, f0=118.0, f1=28.0, layer_rig=True)
    # Synced M6 border-train gunplay under GL vs Software split
    ost = K.load_audio(A.OST / "13_wet_concrete.mp3")
    A.add_pan_clip(mix, ost, 8.8, gain=0.48, src_start=24.0, src_dur=10.8, fade_in=0.08, fade_out=0.4)
    A.add_loop_bed(mix, "m6_train_idle.ogg", 8.8, 12.8, gain=0.28, fade=0.2)
    A.add_loop_bed(mix, "m6_wind_bed.ogg", 8.8, 12.8, gain=0.20, fade=0.2)
    A.add_foley_json(mix, RAW / "m6_train.foley.json", at_s=8.8, src_start=0.0, src_dur=4.0, weapon="rifle", gain=0.85, seed=22)
    # Real synced shotgun + crimson OS-12 kill!
    A.add_video_audio(mix, MP_WAV, 12.8, src_start=41.8, src_dur=3.6, gain=0.94, fade_in=0.05, fade_out=0.08)
    A.add_video_audio(mix, CALL_MP4, 16.4, src_start=24.0, src_dur=3.2, gain=0.85, fade_in=0.05, fade_out=0.12)
    A.add_impact_boom(mix, 19.6, gain=0.90, f0=98.0, f1=28.0, layer_rig=True)
    A.add_pan_clip(mix, ost, 19.6, gain=0.52, src_start=48.0, src_dur=3.4, fade_in=0.04, fade_out=1.2)
    wav = A.master_wav(mix, OUT / "audio" / "s02_v2.wav")

    out_mp4 = OUT / "02_3d_fps_in_python.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 5.0:
            _compose_single(cv, vig, mp_hook.at(t), zoom=1.06)
            _header(cv, "I BUILT A 3D FPS", "IN PYTHON.", col1=K.BONE, col2=K.AMBER, sz1=84, sz2=102)
            _caption(cv, "NO UNITY.  NO GODOT.  NO UNREAL.", color=K.GOLD)
        elif t < 8.8:
            lt = t - 5.0
            _compose_single(cv, vig, mp_bomb.at(lt), zoom=1.06, border=K.CRIMSON)
            _header(cv, "LIVE 3D PHYSICS", "BOMB DEFUSAL", col1=K.BONE, col2=K.CRIMSON, sz1=78, sz2=86)
            _caption(cv, "REAL RECOIL  ·  SHOCKWAVES  ·  RAGDOLLS", color=K.BONE, border=K.CRIMSON)
            if lt < 0.12:
                K.flash_overlay(cv, (0.12 - lt) * 4.2)
        elif t < 12.8:
            lt = t - 8.8
            _compose_split(
                cv, vig, m6.at(lt), m6sw.at(lt),
                top_label="OPENGL 3.3", bot_label="CPU SOFTWARE",
                top_col=K.AMBER, bot_col=K.TEAL,
                top_zoom=1.06, bot_zoom=1.06,
            )
            _header(cv, "2 BACKENDS", "1 CUSTOM ENGINE", col1=K.GOLD, col2=K.BONE, sz1=84, sz2=64, y2=286)
            _caption(cv, "SAME TRACE  ·  SILENT CPU FALLBACK", color=K.BONE, border=K.TEAL)
        elif t < 16.4:
            lt = t - 12.8
            _compose_single(cv, vig, mp_frag.at(lt), zoom=1.08, border=K.CRIMSON)
            _header(cv, "TPS  <->  FPS", "PRESS [V] LIVE", col1=K.GOLD, col2=K.BONE, sz1=90, sz2=62, y2=288)
            _caption(cv, "HIT-LOCATION GORE  ·  31 3D MESHES", border=K.CRIMSON)
        elif t < 19.6:
            lt = t - 16.4
            _compose_single(cv, vig, call_mansion.at(lt), zoom=1.08, border=K.AMBER, strip_lb=True)
            _header(cv, "YES, PYGAME.", "60 FPS ON GPU", col1=K.GOLD, col2=K.BONE, sz1=90, sz2=66, y2=288)
            _caption(cv, "SHADOWS · VOLUMETRIC BEAMS · BLOOM")
        else:
            K.draw_end_card_safe(cv, K.bg_fill(mp_hook.at(2.0), (42, 48, 58)), t - 19.6,
                                 "GUESS THE FPS IN THE COMMENTS",
                                 "IN DEVELOPMENT  ·  FOLLOW FOR UPDATES")
        if t < 19.6:
            K.draw_progress_bar(cv, t / dur)
            _footer(cv)
        if not cover_saved and abs(t - 1.6) < 0.02:
            _save_cover(cv, 2)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


# ===========================================================================
# SHORT 3: THIS GAME COULDN'T PICK ONE GENRE (22.0 s)
# ===========================================================================
def build_short_3() -> Path:
    dur = 22.0
    m1 = K.ClipReader(M1_3D, fps=FPS, max_w=1000, start=2.0, duration=3.5)
    m2, _ = _call_clip(74.2, 3.0)
    m3 = _raw("m3_os", start=1.55, duration=4.2)
    m4h, _ = _call_clip(47.8, 3.0)
    m6 = _raw("m6_train")
    m7g = _raw("m7_goat")
    m7c = _raw("m7_choice")

    segs = [
        (0.0, 2.7, m1, False, "M1: 2.5D STEALTH", "SILENT INFILTRATION", K.AMBER, 1.08),
        (2.7, 5.4, m2, True, "M2: SNIPER AMBUSH", "ROUTE 12 CHECKPOINT", K.CRIMSON, 1.06),
        (5.4, 8.1, m3, False, "M3: HACKING OS", "UPLOAD THE EVIDENCE", K.TEAL, 1.02),
        (8.1, 10.8, m4h, True, "M8: HELI GUNSHIP", "DOOR-GUNNER RUN", K.AMBER, 1.06),
        (10.8, 13.5, m6, False, "M6: TRAIN FPS", "MOVING BORDER CARRIAGE", K.CRIMSON, 1.08),
        (13.5, 16.2, m7g, False, "M7: ...GOAT RESCUE?", "YES. REALLY.", K.GOLD, 1.38),
        (16.2, 19.0, m7c, False, "M8: PICK A CHANNEL", "NO SPOILERS HERE.", K.BONE, 1.02),
    ]

    mix = K.new_mix(dur)
    ost = K.load_audio(A.OST / "01_call_of_acaristan.mp3")
    A.add_pan_clip(mix, ost, 0.0, gain=0.52, src_start=12.0, src_dur=19.0, fade_in=0.08, fade_out=0.25)
    # Unique diegetic SFX signature per genre!
    A.add_loop_bed(mix, "rain.ogg", 0.0, 2.7, gain=0.22, fade=0.1)
    A.add_foley_json(mix, M1_3D_FOLEY, at_s=0.0, src_start=2.0, src_dur=2.7, weapon="pistol", gain=0.72, seed=31)
    A.add_loop_bed(mix, "m6_wind_bed.ogg", 2.7, 5.4, gain=0.24, fade=0.1)
    A.add_sfx(mix, "sniper_crack.ogg", 3.4, gain=0.90, max_dur=0.9)
    A.add_sfx(mix, "m8_bolt_cycle.ogg", 4.15, gain=0.70, max_dur=0.8)
    for k in range(14):
        A.add_sfx(mix, f"type_tick_{(k % 3) + 1}.ogg", 5.55 + k * 0.14, gain=0.50)
    A.add_sfx(mix, "m6_terminal_beep.ogg", 7.45, gain=0.68)
    A.add_loop_bed(mix, "m8_heli.ogg", 8.1, 10.8, gain=0.38, fade=0.15)
    for k in range(5):
        A.add_sfx(mix, f"m8_lmg_{(k % 4) + 1}.ogg", 8.5 + k * 0.24, gain=0.58, max_dur=0.3)
    A.add_sfx(mix, "m8_barrel_boom.ogg", 9.6, gain=0.85, max_dur=1.1)
    A.add_loop_bed(mix, "m6_train_idle.ogg", 10.8, 13.5, gain=0.28, fade=0.12)
    A.add_foley_json(mix, RAW / "m6_train.foley.json", at_s=10.8, src_start=0.0, src_dur=2.7, weapon="rifle", gain=0.78, seed=35)
    A.add_loop_bed(mix, "m7_farm_bed.ogg", 13.5, 16.2, gain=0.34, fade=0.12)
    A.add_sfx(mix, "m7_bird.ogg", 13.7, gain=0.45, max_dur=1.2)
    A.add_sfx(mix, "m7_pig_squeal.ogg", 14.5, gain=0.58, max_dur=1.1)
    A.add_sfx(mix, "squelch_head.ogg", 16.25, gain=0.62)
    A.add_sfx(mix, "m6_switch_click.ogg", 17.0, gain=0.72)
    A.add_heartbeat(mix, 16.4, 19.0, bpm=96.0, gain=0.62)
    A.add_trailer_riser(mix, 18.2, 0.80, gain=0.78, seed=39)
    for st, *_ in segs[1:]:
        K.add_whoosh(mix, st - 0.12, dur=0.24, gain=0.36, seed=int(st * 13))
    A.add_impact_boom(mix, 19.0, gain=0.95, f0=112.0, f1=28.0, layer_rig=True)
    A.add_pan_clip(mix, ost, 19.0, gain=0.58, src_start=40.0, src_dur=3.0, fade_in=0.04, fade_out=1.1)
    wav = A.master_wav(mix, OUT / "audio" / "s03_v2.wav")

    out_mp4 = OUT / "03_cant_pick_one_genre.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 19.0:
            st, en, clip, slb, label, sub, col, zm = next(s for s in segs if s[0] <= t < s[1])
            lt = t - st
            _compose_single(cv, vig, clip.at(lt), zoom=zm + 0.04 * (lt / (en - st)), border=col, strip_lb=slb)
            _header(cv, "THIS GAME COULDN'T", "PICK ONE GENRE", col1=K.BONE, col2=K.AMBER, sz1=78, sz2=82)
            pop = 1.0 + 0.14 * (1.0 - K.ease_out(lt / 0.18))
            K.blit_centered(cv, K.stroke_text(label, "jersey", 66, col, stroke=5), 1385, scale=pop)
            _caption(cv, sub, y=1470, color=K.BONE, border=col, size=26)
            if lt < 0.10 and st > 0.1:
                K.flash_overlay(cv, (0.10 - lt) * 3.8)
            K.draw_progress_bar(cv, t / dur, color=col)
            _footer(cv)
        else:
            K.draw_end_card_safe(cv, K.bg_fill(m6.at(1.0), (42, 48, 58)), t - 19.0,
                                 "WHICH MISSION WOULD YOU TRY FIRST?",
                                 "8 MISSIONS  ·  COMING SOON")
        if not cover_saved and abs(t - 8.8) < 0.02:
            _save_cover(cv, 3)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


# ===========================================================================
# SHORT 4: SERIOUS SPY THRILLER... THEN A GOAT & PIG (23.0 s)
# ===========================================================================
def build_short_4() -> Path:
    dur = 23.0
    call_open, _ = _call_clip(51.8, 3.0)
    call_noir, _ = _call_clip(2.6, 2.8)
    goat = _raw("m7_goat")
    pig = _raw("m7_pig")
    mg = _raw("m7_minigame")
    call_raid, _ = _call_clip(6.0, 3.8)

    mix = K.new_mix(dur)
    ost_noir = K.load_audio(A.OST / "03_quiet_on_route_12.mp3")
    ost_farm = K.load_audio(A.OST / "09_fallow_ground.mp3")
    ost_hit = K.load_audio(A.OST / "15_cold_iron.mp3")

    # Dead-serious noir opener -> vinyl stop -> awkward silence -> pig squeal + Bodi VO -> MASSIVE raid drop!
    A.add_pan_clip(mix, ost_noir, 0.0, gain=0.58, src_start=6.0, src_dur=5.10, fade_in=0.1, fade_out=0.04)
    A.add_loop_bed(mix, "rain.ogg", 0.0, 5.10, gain=0.22, fade=0.1)
    A.add_sfx(mix, "sniper_crack.ogg", 1.15, gain=0.82, max_dur=0.85)
    A.add_sfx(mix, "m8_bolt_cycle.ogg", 2.0, gain=0.62, max_dur=0.7)
    K.add_vinyl_stop(mix, ost_noir, 11.10, 5.10, dur=0.52, gain=0.90)
    A.add_silence_pocket(mix, 5.62, 5.95, fade=0.02)

    A.add_pan_clip(mix, ost_farm, 5.95, gain=0.52, src_start=4.0, src_dur=10.2, fade_in=0.15, fade_out=0.12)
    A.add_loop_bed(mix, "m7_farm_bed.ogg", 5.95, 13.8, gain=0.35, fade=0.2)
    A.add_sfx(mix, "m7_bird.ogg", 6.2, gain=0.52, max_dur=1.4)
    # Pig squeal + REAL Bodi VO ("I grow potatoes. I don't do politics.")!!
    A.add_sfx(mix, "m7_pig_squeal.ogg", 9.35, gain=0.78, max_dur=1.15)
    bodi_vo = A._load_norm(VO_BODI_221)
    if bodi_vo is not None:
        A.duck_range(mix, 10.1, 13.9, depth=0.22, ramp=0.10)
        A.add_pan_clip(mix, bodi_vo, 10.15, gain=1.05, fade_in=0.03, fade_out=0.08)
    # Tractor engine rev on minigame!
    A.add_sfx(mix, "m7_trac_rev.ogg", 13.9, gain=0.68, max_dur=2.1)
    A.add_silence_pocket(mix, 15.95, 16.20, fade=0.04)

    # Smash cut back to shooting!
    A.add_impact_boom(mix, 16.20, gain=1.08, f0=132.0, f1=26.0, layer_rig=True)
    A.add_sfx(mix, "shotgun_blast.ogg", 16.32, gain=0.92, max_dur=0.65)
    A.add_sfx(mix, "shotgun_pump.ogg", 16.92, gain=0.72, max_dur=0.55)
    A.add_sfx(mix, "m8_shot_2.ogg", 17.55, gain=0.78, max_dur=0.55)
    A.add_sfx(mix, "m8_barrel_boom.ogg", 18.2, gain=0.80, max_dur=1.0)
    A.add_pan_clip(mix, ost_hit, 16.20, gain=0.66, src_start=42.0, src_dur=6.8, fade_in=0.03, fade_out=1.4)
    wav = A.master_wav(mix, OUT / "audio" / "s04_v2.wav")

    out_mp4 = OUT / "04_spy_thriller_vs_goat.mp4"
    vw = K.VideoWriter(out_mp4, audio_wav=wav)
    cv = pygame.Surface((W, H))
    vig = K.draw_vignette_overlay()
    cover_saved = False

    for i in range(int(round(dur * FPS))):
        t = i / float(FPS)
        cv.fill((8, 10, 14))
        if t < 2.6:
            _compose_single(cv, vig, call_open.at(t), zoom=1.08, border=K.ASH, bg_mult=(42, 46, 56), strip_lb=True)
            _header(cv, "A DARK", "SPY THRILLER.", col1=K.BONE, col2=K.ASH, family="oswald", sz1=84, sz2=92)
            _caption(cv, "POLITICAL CORRUPTION. BLACK SITES.", color=K.BONE, border=K.ASH, size=26)
        elif t < 5.2:
            lt = t - 2.6
            _compose_single(cv, vig, call_noir.at(lt), zoom=1.08, border=K.ASH, bg_mult=(42, 46, 56), strip_lb=True)
            _header(cv, "A DEAD-SERIOUS", "MANHUNT.", col1=K.BONE, col2=K.CRIMSON, family="oswald", sz1=78, sz2=94)
            _caption(cv, "NO JOKES. PURE SURVIVAL.", color=K.BONE, border=K.CRIMSON, size=26)
        elif t < 9.2:
            lt = t - 5.2
            _compose_single(cv, vig, goat.at(lt), zoom=1.36 + 0.06 * math.sin(lt * 1.4), focus_y=0.52, border=K.GOLD, bg_mult=(84, 72, 44))
            _header(cv, "...AND THEN", "GOAT RESCUE.", col1=K.BONE, col2=K.GOLD, sz1=76, sz2=92)
            _caption(cv, "MISSION 7: CATCH BODI'S GOAT", color=K.GOLD, border=K.GOLD, size=28)
            if lt < 0.25:
                cv = K.apply_glitch(cv, (0.25 - lt) * 2.2, i)
        elif t < 13.8:
            lt = t - 9.2
            f = pig.at(lt + 0.7)
            cv.blit(K.bg_fill(f, (92, 76, 54)), (0, 0))
            cv.blit(vig, (0, 0))
            img = K.fit_cover(f, 920, 860, zoom=1.04 + 0.08 * math.sin(lt * 0.9))
            K.draw_panel(cv, img, 895, border=K.GOLD, thickness=5)
            _header(cv, "BODI'S PIG.", "32-FRAME WALK CYCLE.", col1=K.GOLD, col2=K.BONE, sz1=96, sz2=54, y2=288)
            _caption(cv, "YES, WE MODELED NOSTRILS." if lt < 2.2 else '"I GROW POTATOES." - BODI', color=K.GOLD, border=K.GOLD, size=29)
        elif t < 16.2:
            lt = t - 13.8
            f_mg = mg.at(lt)
            mg_w, mg_h = f_mg.get_size()
            card = f_mg.subsurface((int(mg_w * 0.22), int(mg_h * 0.068), int(mg_w * 0.56), int(mg_h * 0.215)))
            cv.blit(K.bg_fill(f_mg, (76, 62, 42)), (0, 0))
            cv.blit(vig, (0, 0))
            K.draw_panel(cv, K.fit_contain(card, W - 36, 560), 880, border=K.AMBER, thickness=4)
            _header(cv, "ALSO:", "TRACTOR MINIGAME.", col1=K.BONE, col2=K.AMBER, sz1=72, sz2=76, y2=286)
            _caption(cv, "PREP THE FARM BEFORE NIGHTFALL", color=K.BONE, border=K.AMBER, size=26)
        elif t < 19.6:
            lt = t - 16.2
            _compose_single(cv, vig, call_raid.at(lt), zoom=1.08, border=K.CRIMSON, bg_mult=(68, 36, 32), strip_lb=True)
            _header(cv, "OKAY.", "BACK TO SHOOTING.", col1=K.CRIMSON, col2=K.BONE, sz1=84, sz2=76, y2=288)
            _caption(cv, "SAME MISSION. 20 MINUTES LATER.", color=K.BONE, border=K.CRIMSON, size=28)
            if lt < 0.16:
                K.flash_overlay(cv, (0.16 - lt) * 4.5, (255, 196, 150))
        else:
            K.draw_end_card_safe(cv, K.bg_fill(pig.at(3.9), (54, 46, 34)), t - 19.6,
                                 "100% SERIOUS SPY THRILLER",
                                 "RATE BODI'S PIG  ·  COMING SOON")
        if t < 19.6:
            K.draw_progress_bar(cv, t / dur, color=K.GOLD if 5.2 <= t < 16.2 else K.CRIMSON)
            _footer(cv)
        if not cover_saved and abs(t - 12.4) < 0.02:
            _save_cover(cv, 4)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


# ===========================================================================
# SHORT 5: SECRET ROTARY PHONE (24.0 s) — REAL BALACEANU VO_007 THROUGH PHONE EQ!
# ===========================================================================
def build_short_5() -> Path:
    dur = 24.0
    phone = _raw("menu_phone", max_w=1000)

    mix = K.new_mix(dur)
    ost = K.load_audio(A.OST / "19_paper_trail.mp3")
    A.add_pan_clip(mix, ost, 0.0, gain=0.42, src_start=0.0, src_dur=20.2, fade_in=0.2, fade_out=0.2)
    A.add_loop_bed(mix, "rain_inside.ogg", 0.0, 20.2, gain=0.22, fade=0.25)
    # Double ring -> pickup -> dial 2019 -> REAL BALACEANU VO_007 THROUGH TELEPHONE BANDPASS!
    A.add_sfx(mix, "phone_ring.ogg", 0.20, gain=0.88, max_dur=1.15)
    A.add_sfx(mix, "phone_ring.ogg", 1.45, gain=0.88, max_dur=0.85)
    A.add_sfx(mix, "phone_pickup.ogg", 2.45, gain=0.88)
    K.add_rotary_dial(mix, "2019", 2.85, gain=0.72)
    A.add_sfx(mix, "squelch_head.ogg", 4.75, gain=0.72)
    bal = A._load_norm(VO_BALACEANU_007)
    if bal is not None:
        bal_phone = A.bandpass_phone(bal)
        A.duck_range(mix, 4.75, 8.85, depth=0.18, ramp=0.08)
        A.add_pan_clip(mix, bal_phone, 4.88, gain=1.15, fade_in=0.02, fade_out=0.06)
    A.add_sfx(mix, "squelch_tail.ogg", 8.62, gain=0.65)

    # Dial 4471 -> Relay 07 CRT chime
    K.add_rotary_dial(mix, "4471", 9.55, gain=0.72)
    A.add_sfx(mix, "m6_terminal_beep.ogg", 11.45, gain=0.85)
    A.add_sfx(mix, "menu_click.ogg", 11.85, gain=0.68)
    A.add_sfx(mix, "crt_whine.ogg", 12.1, gain=0.32, max_dur=8.0)

    # Dial 0666 -> Dead silence beat -> brutal rising terror glitch!
    K.add_rotary_dial(mix, "0666", 14.80, gain=0.72)
    A.add_silence_pocket(mix, 16.55, 16.85, fade=0.03)
    A.add_sfx(mix, "m8_dead_carrier.ogg", 16.85, gain=0.68, max_dur=3.2)
    A.add_trailer_riser(mix, 16.85, 1.85, gain=0.78, seed=66)
    K.add_glitch_burst(mix, 18.45, dur=0.58, gain=0.92, seed=66)
    K.add_glitch_burst(mix, 19.30, dur=0.85, gain=0.98, seed=67)
    A.add_impact_boom(mix, 20.20, gain=1.02, f0=96.0, f1=26.0, layer_rig=True)
    A.add_pan_clip(mix, ost, 20.20, gain=0.48, src_start=40.0, src_dur=3.8, fade_in=0.06, fade_out=1.2)
    wav = A.master_wav(mix, OUT / "audio" / "s05_v2.wav", target_rms_db=-13.8)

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
            if t < 2.6:
                _compose_single(cv, vig, f, zoom=1.08, focus_x=0.58, focus_y=0.52, border=K.AMBER)
                _header(cv, "HIDDEN IN OUR", "MAIN MENU", col1=K.BONE, col2=K.AMBER, sz1=80, sz2=88)
                _caption(cv, "PRESS [P] TO ANSWER THE PHONE", color=K.GOLD)
            elif t < 9.2:
                _compose_single(cv, vig, f, zoom=1.18, focus_x=0.66, focus_y=0.45, border=K.GOLD)
                _header(cv, "DIAL: 2019", "PRIME MINISTER", col1=K.GOLD, col2=K.BONE, sz1=96, sz2=58, y2=286)
                _caption(cv, "PRIVATE LINE  ·  FULL VOICE ACTING", color=K.BONE, border=K.GOLD)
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
                    cv = K.apply_glitch(cv, min(1.0, (t - 18.2) / 1.8) * 0.95, i)
            K.draw_progress_bar(cv, t / dur, color=K.CRIMSON if t >= 14.6 else K.GOLD)
            _footer(cv)
        else:
            K.draw_end_card_safe(cv, K.bg_fill(phone.at(13.5, loop=False), (38, 42, 52)), t - 20.2,
                                 "MORE CODES ON THE CORKBOARD",
                                 "COMING SOON  ·  FOLLOW FOR UPDATES")
        if not cover_saved and abs(t - 6.8) < 0.02:
            _save_cover(cv, 5)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


# ===========================================================================
# SHORT 6: PC vs ANDROID BUILD PREVIEW (22.0 s) — 100% HONEST PRE-RELEASE
# ===========================================================================
def build_short_6() -> Path:
    dur = 22.0
    m1_pc = K.ClipReader(M1_3D, fps=FPS, max_w=1000, start=2.0, duration=5.5)
    m1_mob = _raw("mobile_m1", max_w=1080)
    m6_pc = _raw("m6_train")
    m6_mob = _raw("mobile_m6", max_w=1080)

    mix = K.new_mix(dur)
    ost = K.load_audio(A.OST / "18_to_the_crossing.mp3")
    A.add_pan_clip(mix, ost, 0.0, gain=0.58, src_start=8.0, src_dur=22.0, fade_in=0.1, fade_out=1.4)
    A.add_loop_bed(mix, "rain.ogg", 0.0, 10.5, gain=0.20, fade=0.2)
    A.add_foley_json(mix, M1_3D_FOLEY, at_s=0.0, src_start=2.0, src_dur=5.0, weapon="pistol", gain=0.72, seed=61)
    A.add_sfx(mix, "m6_keyclick.ogg", 5.0, gain=0.78)
    A.add_foley_json(mix, RAW / "mobile_m1.foley.json", at_s=5.0, src_start=0.5, src_dur=5.0, weapon="pistol", gain=0.72, seed=62)
    A.add_impact_boom(mix, 10.5, gain=0.92, f0=112.0, f1=28.0, layer_rig=True)
    A.add_loop_bed(mix, "m6_train_idle.ogg", 10.5, 18.8, gain=0.26, fade=0.2)
    A.add_foley_json(mix, RAW / "m6_train.foley.json", at_s=10.5, src_start=0.0, src_dur=5.0, weapon="rifle", gain=0.82, seed=63)
    A.add_sfx(mix, "m6_keyclick.ogg", 15.5, gain=0.78)
    A.add_foley_json(mix, RAW / "m6_train.foley.json", at_s=15.5, src_start=1.0, src_dur=3.3, weapon="rifle", gain=0.78, seed=64)
    A.add_impact_boom(mix, 18.8, gain=0.88, f0=96.0, f1=30.0, layer_rig=True)
    wav = A.master_wav(mix, OUT / "audio" / "s06_v2.wav")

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
            _compose_single(cv, vig, m1_mob.at(lt + 0.5), panel_h=560, panel_y=870, zoom=1.0, border=K.TEAL)
            _header(cv, "TOUCH CONTROLS", "TWIN-STICK + AIM ASSIST", col1=K.TEAL, col2=K.BONE, sz1=80, sz2=48, y2=286)
            _caption(cv, "ANDROID BUILD PREVIEW  ·  IN DEV", color=K.BONE, border=K.TEAL, size=26)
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
            _compose_single(cv, vig, m6_mob.at(lt + 1.0), panel_h=560, panel_y=870, zoom=1.0, border=K.TEAL)
            _header(cv, "FULL CAMPAIGN", "446 VOICED LINES", col1=K.GOLD, col2=K.BONE, sz1=82, sz2=56, y2=286)
            _caption(cv, "ANDROID PREVIEW  ·  NOT PHONE FOOTAGE", color=K.ASH, border=K.TEAL, size=24)
        else:
            K.draw_end_card_safe(cv, K.bg_fill(m6_mob.at(1.0), (42, 52, 62)), t - 18.8,
                                 "PC OR ANDROID  —  WHICH FIRST?",
                                 "IN DEVELOPMENT  ·  FOLLOW FOR UPDATES")
        if t < 18.8:
            K.draw_progress_bar(cv, t / dur, color=K.TEAL)
            _footer(cv, "IN DEVELOPMENT  ·  FOLLOW FOR UPDATES")
        if not cover_saved and abs(t - 11.4) < 0.02:
            _save_cover(cv, 6)
            cover_saved = True
        vw.write(cv)
    vw.close()
    print(f"[DONE] {out_mp4}")
    return out_mp4


METADATA_MD = """# Call of Acaristan — YouTube Shorts Pack (v2, Pre-Release)

6 vertical Shorts (1080x1920, 30 fps, H.264 + AAC 192 kbps, mastered ~-14 dB RMS). Zero major story spoilers. **Game is currently in development / not yet released** — all CTAs reflect that.

> **Note on Short #6:** Uses authentic `ACA_PLATFORM=mobile` preview captures (`1516x700` aspect-matched Android canvas + real `TouchOverlay` + `mobile_en.json` strings), clearly labelled `ANDROID PREVIEW` — replace with phone-in-hand footage once captured on hardware.

## 1. `01_5_months_vs_now.mp4` (cover: `thumb_01.jpg`)
- **Title:** 5 months ago vs NOW (custom Python game — coming soon) #shorts #indiegame
- **Description:** July 20, 2026: 34 Python files, flat 2D, fake server browser. December 2026: 551 files, 317k lines, 8 missions, custom OpenGL 3.3 3D, real P2P multiplayer. Not out yet — follow to catch release! #shorts #gamedev #indiegame #python #CallOfAcaristan
- **Pinned comment:** Which jump surprised you most — the 2.5D overhaul or full 3D?

## 2. `02_3d_fps_in_python.mp4` (cover: `thumb_02.jpg`)
- **Title:** I built a 3D FPS in Python (no Unity, no Godot, no Unreal) #shorts
- **Description:** Custom dual-backend engine: OpenGL 3.3 Core with silent CPU software fallback, shaders, ragdolls, and 31 custom 3D meshes. Still in development — follow for updates! #shorts #gamedev #python #pygame #indiegame
- **Pinned comment:** Guess the FPS on a custom Python engine before we drop the benchmark!

## 3. `03_cant_pick_one_genre.mp4` (cover: `thumb_03.jpg`)
- **Title:** This upcoming indie game couldn't pick ONE genre #shorts #indiegame
- **Description:** Stealth, highway sniper, retro hacking OS, helicopter door-gunner, moving train FPS, goat rescue, and a branching radio finale. Coming soon! #shorts #gamedev #CallOfAcaristan
- **Pinned comment:** Which mission would you skip straight to on day one?

## 4. `04_spy_thriller_vs_goat.mp4` (cover: `thumb_04.jpg`)
- **Title:** We made a serious spy thriller... then added a goat and pig #shorts
- **Description:** Dark Eastern-European noir meets Bodi's 32-frame walk-cycle pig (with nostrils). Game not out yet — follow for updates! #shorts #indiegame #gamedev #CallOfAcaristan
- **Pinned comment:** Rate Bodi's pig 1-10.

## 5. `05_secret_menu_phone.mp4` (cover: `thumb_05.jpg`)
- **Title:** Hidden inside our main menu is a secret rotary phone #shorts
- **Description:** Press [P] in the safehouse menu when it launches and start dialing extensions. Don't call 0666. #shorts #indiegame #easteregg #CallOfAcaristan
- **Pinned comment:** There are more codes pinned on the corkboard — which one are you dialing first?

## 6. `06_android_mobile_port.mp4` (cover: `thumb_06.jpg`)
- **Title:** Our upcoming Python 3D game has an Android build #shorts #indiegame
- **Description:** PC OpenGL 3.3 vs Android Preview build side-by-side with twin-stick touch controls, GLES 3.0 shaders, and adaptive resolution. Both in development! #shorts #androidgaming #gamedev #CallOfAcaristan
- **Pinned comment:** PC build or Android APK — which one do you want first?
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
    ap.add_argument("--no-sheet", action="store_true")
    args = ap.parse_args()

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    OUT.mkdir(parents=True, exist_ok=True)
    for k in (args.nums or [1, 2, 3, 4, 5, 6]):
        BUILDERS[k]()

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
    print("SHORTS PACK V2 OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
