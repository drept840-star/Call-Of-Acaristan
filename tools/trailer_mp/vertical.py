"""v2 9:16 vertical Short (1080x1920 @ 60 fps, 33.68 s) & thumbnails for KRAPNET // MULTIPLAYER.

Usage:
    python tools/trailer_mp/vertical.py                # -> outputs/trailer_mp/short/krapnet_mp_short_60fps.mp4
    python tools/trailer_mp/vertical.py --thumbs       # -> thumb_16x9.png & thumb_9x16.png

Bar-aligned 16-bar slice (Bars 8..24 = 16.84 .. 50.53 s = 33.68 s @ 114 BPM):
  Buy Menu (1.8 s) -> Scoped Sniper 1-Tap & Bolt Cycle -> SZ-84 Plant & Live Countdown Wire-Snip
  -> Dead Silence -> Detonation -> Studio Outfitter Skins -> 1-Click Join -> 6-Kill Montage -> End Card.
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

import pygame               # noqa: E402
import render as R          # noqa: E402
import scenes as SC         # noqa: E402
import score as AU          # noqa: E402
import stage as ST          # noqa: E402

W, H = 1080, 1920
SHORT_DIR = os.path.join(R.OUT_DIR, "short")
SHORT_T0 = AU.bar_t(8.0)    # 16.84 s (Buy Menu -> Sniper -> Bomb -> Boom -> Montage -> End)
SHORT_T1 = AU.TOTAL         # 50.53 s
SHORT_TOTAL = SHORT_T1 - SHORT_T0  # 33.68 s

_FIT_WIDE_IDS = frozenset(("07_buy_menu", "13_krapnet_join", "20_end_card"))


def _stroke_text(txt: str, fnt: pygame.font.Font, col, stroke: int = 5) -> pygame.Surface:
    top = fnt.render(txt, False, col).convert_alpha()
    ink = fnt.render(txt, False, (6, 8, 12)).convert_alpha()
    out = pygame.Surface((top.get_width() + 2 * stroke, top.get_height() + 2 * stroke), pygame.SRCALPHA)
    for a in range(0, 360, 45):
        ox = stroke + int(round(stroke * math.cos(math.radians(a))))
        oy = stroke + int(round(stroke * math.sin(math.radians(a))))
        out.blit(ink, (ox, oy))
    out.blit(top, (stroke, stroke))
    return out


def _bg_fill(src_16x9: pygame.Surface) -> pygame.Surface:
    small = pygame.transform.smoothscale(src_16x9, (64, 36))
    cw = max(8, int(round(36 * W / H)))
    crop = small.subsurface(((64 - cw) // 2, 0, cw, 36))
    bg = pygame.transform.smoothscale(crop, (W, H))
    bg.fill((78, 84, 96), special_flags=pygame.BLEND_RGB_MULT)
    return bg


def render_vertical_frame(
    st_sec: float,
    out: pygame.Surface,
    buf_16x9: pygame.Surface,
    *,
    cta: str = R.DEFAULT_CTA,
) -> dict:
    T = SHORT_T0 + st_sec
    shot = R.render_frame(T, buf_16x9, cta=cta, draw_bug=False)
    out.blit(_bg_fill(buf_16x9), (0, 0))

    sid = shot["id"]
    if sid in _FIT_WIDE_IDS:
        ph = int(round(W * R.OUT_H / R.OUT_W))
        py = (H - ph) // 2
        out.blit(pygame.transform.smoothscale(buf_16x9, (W, ph)), (0, py))
        pygame.draw.line(out, SC.AMBER, (0, py), (W, py), 3)
        pygame.draw.line(out, SC.AMBER, (0, py + ph), (W, py + ph), 3)
    else:
        cw = 1080
        shift = int(shot.get("shift", 0))
        x0 = max(0, min(R.OUT_W - cw, (R.OUT_W - cw) // 2 + shift))
        py = 390
        out.blit(buf_16x9.subsurface((x0, 0, cw, R.OUT_H)), (0, py))
        pygame.draw.line(out, SC.AMBER, (0, py), (W, py), 3)
        pygame.draw.line(out, (54, 66, 82), (0, py + R.OUT_H), (W, py + R.OUT_H), 2)

    if sid != "20_end_card":
        s_top = _stroke_text("CALL OF ACARISTAN", SC.font("jersey", 84), SC.BONE, stroke=5)
        s_sub = _stroke_text("KRAPNET  //  MULTIPLAYER", SC.font("departure", 28), SC.AMBER, stroke=3)
        out.blit(s_top, ((W - s_top.get_width()) // 2, 175))
        out.blit(s_sub, ((W - s_sub.get_width()) // 2, 268))

        bug = shot.get("bug") or ("BOMB DETONATED" if sid == "11_sz84_boom" else "38 SKINS · EARN IN-MATCH")
        sub = shot.get("sub") or "7 MAPS  ·  3 MODES  ·  FREE P2P"
        sb = _stroke_text(bug, SC.font("jersey", 64), SC.BONE, stroke=4)
        ss = _stroke_text(sub, SC.font("departure", 24), SC.AMBER, stroke=3)
        out.blit(sb, ((W - sb.get_width()) // 2, 1540))
        out.blit(ss, ((W - ss.get_width()) // 2, 1616))

        sc = _stroke_text(cta, SC.font("departure", 24), SC.ASH, stroke=2)
        out.blit(sc, ((W - sc.get_width()) // 2, 1720))

    return shot


def build_thumbs(cta: str = R.DEFAULT_CTA) -> tuple[str, str]:
    os.makedirs(SHORT_DIR, exist_ok=True)
    hero_t = AU.bar_t(14.5) + 0.44  # Peak SZ-84 detonation shockwave + fireball!
    full = pygame.Surface((R.OUT_W, R.OUT_H))
    R.render_frame(hero_t, full, cta=cta, draw_bug=False)

    t16 = pygame.transform.smoothscale(full, (1280, 720))
    from ui import mp3d
    op = mp3d.portrait(ST.LOOK_NOIR_NVG, "os12", 520, yaw=336.0, focus="body", t=0.5)
    if op is not None:
        t16.blit(pygame.transform.scale(op, (580, 580)), (690, 145))

    s1 = _stroke_text("CALL OF ACARISTAN", SC.font("jersey", 118), SC.BONE, stroke=6)
    s2 = _stroke_text("MULTIPLAYER", SC.font("jersey", 84), SC.AMBER, stroke=5)
    s3 = _stroke_text("7 MAPS  ·  BOMB DEFUSAL  ·  TPS / FPS", SC.font("departure", 26), SC.BONE, stroke=3)
    t16.blit(s1, (54, 42))
    t16.blit(s2, (56, 152))
    t16.blit(s3, (58, 636))
    p16 = os.path.join(SHORT_DIR, "thumb_16x9.png")
    pygame.image.save(t16, p16)

    t9 = pygame.Surface((W, H))
    render_vertical_frame(hero_t - SHORT_T0, t9, full, cta=cta)
    if op is not None:
        t9.blit(pygame.transform.scale(op, (620, 620)), (230, 860))
    p9 = os.path.join(SHORT_DIR, "thumb_9x16.png")
    pygame.image.save(t9, p9)

    print(f"THUMBS V2 OK: {p16} & {p9}")
    return p16, p9


def encode_short(
    out_mp4: str,
    *,
    fps: int = R.DEFAULT_FPS,
    music_path: str | None = None,
    no_audio: bool = False,
    cta: str = R.DEFAULT_CTA,
) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    audio_wav = None
    if not no_audio:
        master_wav = os.path.join(R.OUT_DIR, "audio.wav")
        if music_path is not None or not os.path.exists(master_wav):
            AU.build_audio(master_wav, music_path=music_path)
        audio_wav = os.path.join(SHORT_DIR, "short_audio.wav")
        AU.slice_audio_window(master_wav, audio_wav, SHORT_T0, SHORT_T1)

    n_frames = max(1, int(round(SHORT_TOTAL * fps)))
    cmd = [
        AU.ffmpeg_exe(), "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
    ]
    if audio_wav:
        cmd += ["-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "320k", "-shortest"]
    else:
        cmd += ["-an"]
    cmd += [
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
        "-preset", "medium", "-movflags", "+faststart", out_mp4,
    ]

    buf16 = pygame.Surface((R.OUT_W, R.OUT_H))
    vsurf = pygame.Surface((W, H))
    t0_wall = time.perf_counter()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for i in range(n_frames):
            st_s = i / float(fps)
            render_vertical_frame(st_s, vsurf, buf16, cta=cta)
            proc.stdin.write(pygame.image.tobytes(vsurf, "RGB"))
            if (i + 1) % (fps * 5) == 0 or i + 1 == n_frames:
                el = time.perf_counter() - t0_wall
                rate = (i + 1) / max(1e-3, el)
                eta = (n_frames - i - 1) / max(1e-3, rate)
                print(f"  [SHORT {i + 1:4d}/{n_frames}] st={st_s:5.2f}s  {rate:5.1f} fps  ETA {eta:5.1f}s", flush=True)
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")
    el = time.perf_counter() - t0_wall
    print(f"VERTICAL SHORT V2 OK: {out_mp4} ({n_frames} frames @ {fps} fps in {el:.1f} s)")
    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render v2 9:16 vertical Short & thumbnails.")
    ap.add_argument("--thumbs", action="store_true")
    ap.add_argument("--at", nargs="+", type=float, default=None)
    ap.add_argument("--fps", type=int, default=R.DEFAULT_FPS)
    ap.add_argument("--noaudio", action="store_true")
    ap.add_argument("--music", default=None)
    ap.add_argument("--cta", default=R.DEFAULT_CTA)
    ap.add_argument("--out", default=os.path.join(SHORT_DIR, "krapnet_mp_short_60fps.mp4"))
    args = ap.parse_args()

    pygame.init()
    if args.thumbs:
        build_thumbs(cta=args.cta)
        return

    if args.at:
        os.makedirs(SHORT_DIR, exist_ok=True)
        buf16 = pygame.Surface((R.OUT_W, R.OUT_H))
        vsurf = pygame.Surface((W, H))
        for st_s in args.at:
            sh = render_vertical_frame(st_s, vsurf, buf16, cta=args.cta)
            p = os.path.join(SHORT_DIR, f"short_{st_s:05.2f}s_{sh['id']}.png")
            pygame.image.save(vsurf, p)
            print(f"SHORT STILL OK: {p}")
        return

    encode_short(args.out, fps=args.fps, music_path=args.music,
                 no_audio=args.noaudio, cta=args.cta)


if __name__ == "__main__":
    main()
