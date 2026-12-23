"""KRAPNET // MULTIPLAYER v2 — 1920x1080 @ 60 fps full-frame GL trailer renderer.

Usage:
    python tools/trailer_mp/render.py --sheet                 # 1 still per shot + _sheet.jpg
    python tools/trailer_mp/render.py --at 1.6 20.5 30.8      # render specific timestamps
    python tools/trailer_mp/render.py --from 16 --to 35 --fps 30 --noaudio --out preview.mp4
    python tools/trailer_mp/render.py                         # full 1080p60 master MP4 (50.53 s)
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np          # noqa: E402
import pygame               # noqa: E402
import scenes as SC         # noqa: E402
import score as AU          # noqa: E402
import stage as ST          # noqa: E402

OUT_W, OUT_H = SC.OUT_W, SC.OUT_H
DEFAULT_FPS = 60
TOTAL = AU.TOTAL
OUT_DIR = AU.OUT_DIR
DEFAULT_CTA = "IN DEVELOPMENT"

_VIG_SURF = None
_WORK_SURF = None


def _vig_overlay() -> pygame.Surface:
    global _VIG_SURF
    if _VIG_SURF is None:
        w, h = 480, 270
        dx = (np.arange(w, dtype=np.float32) - w * 0.5) / (w * 0.5)
        dy = (np.arange(h, dtype=np.float32) - h * 0.5) / (h * 0.5)
        r2 = dx[:, None] ** 2 * 0.42 + dy[None, :] ** 2 * 0.58
        a = np.clip((r2 - 0.34) * 0.56, 0.0, 0.52)
        small = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.surfarray.pixels3d(small)[:] = 0
        pygame.surfarray.pixels_alpha(small)[:] = (a * 255.0).astype(np.uint8)
        _VIG_SURF = pygame.transform.smoothscale(small, (OUT_W, OUT_H))
    return _VIG_SURF


def _kick(T: float) -> tuple[float, float]:
    sh = fl = 0.0
    for h in AU.BIG_HITS:
        d = T - h
        if 0.0 <= d < 0.48:
            sh += 11.0 * math.exp(-d * 9.5)
    for h in AU.FLASH_HITS:
        d = T - h
        if 0.0 <= d < 0.14:
            fl = max(fl, (1.0 - d / 0.14) ** 2.0 * 0.34)
    for h in AU.PULSES:
        d = T - h
        if 0.0 <= d < 0.22:
            sh += 3.2 * math.exp(-d * 14.0)
    return sh, fl


def _draw_feature_bug(surface: pygame.Surface, shot: dict, lt: float, dur: float) -> None:
    bug = shot.get("bug") or ""
    sub = shot.get("sub") or ""
    if not bug:
        return
    a_in = ST.smooth(ST.clamp((lt - 0.06) / 0.18))
    a_out = ST.smooth(ST.clamp((dur - lt - 0.05) / 0.16))
    alpha = a_in * a_out
    if alpha <= 0.02:
        return

    is_montage = shot["id"].startswith(("14_", "15_", "16_", "17_", "18_", "19_"))
    f_big = SC.font("jersey", 54 if not is_montage else 46)
    f_sub = SC.font("departure", 19)
    s_big = f_big.render(bug, False, SC.BONE).convert_alpha()
    s_sub = f_sub.render(sub, False, SC.AMBER).convert_alpha() if sub else None

    pad_x, pad_y = 20, 10
    bw = max(s_big.get_width(), s_sub.get_width() if s_sub else 0) + pad_x * 2 + 8
    bh = s_big.get_height() + (s_sub.get_height() + 4 if s_sub else 0) + pad_y * 2
    box = pygame.Surface((bw, bh), pygame.SRCALPHA)
    box.fill((8, 11, 16, int(186 * alpha)))
    pygame.draw.rect(box, (SC.AMBER[0], SC.AMBER[1], SC.AMBER[2], int(245 * alpha)), (0, 0, 5, bh))
    pygame.draw.rect(box, (52, 64, 80, int(160 * alpha)), (0, 0, bw, bh), 1)

    s_big.set_alpha(int(255 * alpha))
    box.blit(s_big, (pad_x + 4, pad_y - 4))
    if s_sub is not None:
        s_sub.set_alpha(int(255 * alpha))
        box.blit(s_sub, (pad_x + 4, pad_y + s_big.get_height() - 2))

    slide = int((1.0 - a_in) * 24)
    surface.blit(box, (48 - slide, OUT_H - bh - 44))


def render_frame(
    T: float,
    out: pygame.Surface,
    *,
    cta: str = DEFAULT_CTA,
    draw_bug: bool = True,
) -> dict:
    global _WORK_SURF
    if _WORK_SURF is None:
        _WORK_SURF = pygame.Surface((OUT_W, OUT_H))

    shot = SC.shot_at(T)
    lt = max(0.0, T - shot["t0"])
    dur = max(1e-3, shot["t1"] - shot["t0"])

    if shot["id"] == "20_end_card":
        shot["fn"](lt, dur, _WORK_SURF, cta=cta)
    else:
        shot["fn"](lt, dur, _WORK_SURF)

    sh, fl = _kick(T)
    is_ui = shot["id"] in ("02_title_sting", "07_buy_menu", "13_krapnet_join", "20_end_card")
    if sh > 0.6 and not is_ui:
        ox = int(round(math.sin(T * 88.0) * sh))
        oy = int(round(math.cos(T * 73.0 + 1.1) * sh * 0.7))
        out.fill((6, 8, 12))
        out.blit(_WORK_SURF, (ox, oy))
    else:
        out.blit(_WORK_SURF, (0, 0))

    if shot["id"] not in ("02_title_sting", "20_end_card"):
        out.blit(_vig_overlay(), (0, 0))

    if fl > 0.02 and not is_ui:
        f_s = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        f_s.fill((255, 240, 212, int(255 * fl)))
        out.blit(f_s, (0, 0))

    if draw_bug:
        _draw_feature_bug(out, shot, lt, dur)

    if T < 0.14:
        fi = 1.0 - ST.smooth(T / 0.14)
        bk = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        bk.fill((0, 0, 0, int(255 * fi)))
        out.blit(bk, (0, 0))

    return shot


def render_contact_sheet(cta: str = DEFAULT_CTA) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    stills_dir = os.path.join(OUT_DIR, "stills")
    os.makedirs(stills_dir, exist_ok=True)

    surf = pygame.Surface((OUT_W, OUT_H))
    cols = 4
    tw, th = 480, 270
    rows = math.ceil(len(SC.SHOTS) / cols)
    sheet = pygame.Surface((cols * tw, rows * th))
    sheet.fill((12, 14, 18))
    f_lbl = SC.font("departure", 15)

    custom_frac = {
        "01_hook_tps_fp": 0.58,    # FP K-9 headshot moment
        "03_border_rail": 0.56,    # squad firefight + kill
        "04_route12_ots": 0.56,    # OTS headshot on Mirela
        "05_fallow_sunset": 0.68,  # golden-hour Fallow 12 double kill
        "06_marble_kill": 0.60,    # Marble Hall lethal kill
        "08_sniper_mid": 0.54,     # 2.5x scoped headshot
        "09_sz84_plant": 0.72,     # 45-deg front TPV plant + covering fire
        "10_sz84_wire_run": 0.58,  # FPV wire-snips + LIVE countdown LCD!
        "11_sz84_boom": 0.14,      # Peak SZ-84 fireball + shockwave!
        "12_outfitter": 0.36,      # Clean studio pedestal Outfitter
        "20_end_card": 0.48,       # Animated end card lockup
    }

    for idx, sh in enumerate(SC.SHOTS):
        dur = sh["t1"] - sh["t0"]
        frac = custom_frac.get(sh["id"], 0.62)
        T = sh["t0"] + dur * frac
        render_frame(T, surf, cta=cta)

        pygame.image.save(surf, os.path.join(stills_dir, f"{sh['id']}.png"))
        thumb = pygame.transform.smoothscale(surf, (tw, th))
        r_i, c_i = divmod(idx, cols)
        sheet.blit(thumb, (c_i * tw, r_i * th))
        tag = f_lbl.render(f"{sh['id']}  @{T:05.2f}s", False, (255, 224, 130)).convert_alpha()
        bg = pygame.Surface((tag.get_width() + 10, tag.get_height() + 4), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 185))
        bg.blit(tag, (5, 2))
        sheet.blit(bg, (c_i * tw + 6, r_i * th + 6))

    sheet_path = os.path.join(OUT_DIR, "_sheet.jpg")
    pygame.image.save(sheet, sheet_path)
    print(f"CONTACT SHEET V2 OK: {sheet_path} ({len(SC.SHOTS)} shots)")
    return sheet_path


def encode_video(
    out_mp4: str,
    *,
    t_from: float = 0.0,
    t_to: float = TOTAL,
    fps: int = DEFAULT_FPS,
    music_path: str | None = None,
    no_audio: bool = False,
    cta: str = DEFAULT_CTA,
) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    audio_wav = None
    if not no_audio:
        master_wav = os.path.join(OUT_DIR, "audio.wav")
        AU.build_audio(master_wav, music_path=music_path)
        if t_from > 0.01 or t_to < TOTAL - 0.01:
            audio_wav = os.path.join(OUT_DIR, "audio_range.wav")
            AU.slice_audio_window(master_wav, audio_wav, t_from, t_to)
        else:
            audio_wav = master_wav

    n_frames = max(1, int(round((t_to - t_from) * fps)))
    cmd = [
        AU.ffmpeg_exe(), "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{OUT_W}x{OUT_H}", "-r", str(fps), "-i", "-",
    ]
    if audio_wav:
        cmd += ["-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "320k", "-shortest"]
    else:
        cmd += ["-an"]
    cmd += [
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "15",
        "-preset", "medium", "-movflags", "+faststart", out_mp4,
    ]

    surf = pygame.Surface((OUT_W, OUT_H))
    t0_wall = time.perf_counter()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for i in range(n_frames):
            T = t_from + i / float(fps)
            render_frame(T, surf, cta=cta)
            proc.stdin.write(pygame.image.tobytes(surf, "RGB"))
            if (i + 1) % (fps * 5) == 0 or i + 1 == n_frames:
                el = time.perf_counter() - t0_wall
                rate = (i + 1) / max(1e-3, el)
                eta = (n_frames - i - 1) / max(1e-3, rate)
                print(f"  [{i + 1:4d}/{n_frames}] T={T:5.2f}s  {rate:5.1f} fps  ETA {eta:5.1f}s", flush=True)
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")
    el = time.perf_counter() - t0_wall
    print(f"MASTER VIDEO V2 OK: {out_mp4} ({n_frames} frames @ {fps} fps in {el:.1f} s)")
    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render v2 KRAPNET // MULTIPLAYER 1080p60 trailer.")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--at", nargs="+", type=float, default=None)
    ap.add_argument("--from", dest="t_from", type=float, default=0.0)
    ap.add_argument("--to", dest="t_to", type=float, default=TOTAL)
    ap.add_argument("--fps", type=int, default=DEFAULT_FPS)
    ap.add_argument("--noaudio", action="store_true")
    ap.add_argument("--music", default=None)
    ap.add_argument("--cta", default=DEFAULT_CTA)
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "krapnet_multiplayer_1080p60.mp4"))
    args = ap.parse_args()

    pygame.init()
    if args.sheet:
        render_contact_sheet(cta=args.cta)
        return

    if args.at:
        os.makedirs(OUT_DIR, exist_ok=True)
        surf = pygame.Surface((OUT_W, OUT_H))
        for ts in args.at:
            sh = render_frame(ts, surf, cta=args.cta)
            p = os.path.join(OUT_DIR, f"at_{ts:05.2f}s_{sh['id']}.png")
            pygame.image.save(surf, p)
            print(f"STILL OK: {p}")
        return

    encode_video(
        args.out, t_from=args.t_from, t_to=args.t_to, fps=args.fps,
        music_path=args.music, no_audio=args.noaudio, cta=args.cta,
    )


if __name__ == "__main__":
    main()
