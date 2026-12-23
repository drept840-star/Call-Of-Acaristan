"""Shared 1080x1920 compositor, video encoder, and audio mixer for Shorts."""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "assets" / "fonts"
OST_DIR = ROOT / "assets" / "music" / "ost"
SFX_DIR = ROOT / "assets" / "sfx"
OUT_DIR = ROOT / "outputs" / "shorts_pack"
RAW_DIR = OUT_DIR / "raw"

W, H = 1080, 1920
FPS = 30
SR = 44100

# Shipped ZARYA-86 palette
BONE = (238, 233, 222)
AMBER = (242, 146, 52)
GOLD = (248, 206, 112)
CRIMSON = (224, 58, 48)
TEAL = (112, 218, 178)
ASH = (168, 166, 160)
INK = (8, 10, 14)

_FONT_FILES = {
    "jersey": "Jersey15-Regular.ttf",
    "departure": "DepartureMono-Regular.otf",
    "oswald": "Oswald.ttf",
    "plex": "IBMPlexMono-Bold.ttf",
}
_FONT_CACHE: dict[tuple[str, int], pygame.font.Font] = {}
_TEXT_CACHE: dict[tuple[str, str, int, tuple[int, int, int], int], pygame.Surface] = {}
_AUDIO_CACHE: dict[str, np.ndarray] = {}


def ffmpeg_exe() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found on PATH")


def ffprobe_exe() -> str:
    for cand in (os.environ.get("FFPROBE"), shutil.which("ffprobe")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffprobe not found on PATH")


def font(family: str, size: int) -> pygame.font.Font:
    key = (family, int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        if not pygame.font.get_init():
            pygame.font.init()
        path = FONT_DIR / _FONT_FILES.get(family, "Jersey15-Regular.ttf")
        f = pygame.font.Font(str(path), int(size))
        _FONT_CACHE[key] = f
    return f


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def stroke_text(
    text: str,
    family: str = "jersey",
    size: int = 72,
    color: tuple[int, int, int] = BONE,
    stroke: int = 5,
    max_w: int = W - 96,
) -> pygame.Surface:
    key = (text, family, size, color, stroke)
    cached = _TEXT_CACHE.get(key)
    if cached is not None:
        return cached
    aa = family not in ("jersey", "departure")
    f = font(family, size)
    top = f.render(text, aa, color).convert_alpha()
    if top.get_width() > max_w and max_w > 40:
        scale = max_w / float(top.get_width())
        new_sz = max(14, int(size * scale))
        f = font(family, new_sz)
        top = f.render(text, aa, color).convert_alpha()
    ink = f.render(text, aa, INK).convert_alpha()
    pad = stroke + 4
    out = pygame.Surface((top.get_width() + pad * 2, top.get_height() + pad * 2), pygame.SRCALPHA)
    # Soft drop shadow
    shd = f.render(text, aa, (0, 0, 0)).convert_alpha()
    shd.set_alpha(150)
    out.blit(shd, (pad + stroke // 2 + 2, pad + stroke + 3))
    for deg in range(0, 360, 30):
        ox = pad + int(round(stroke * math.cos(math.radians(deg))))
        oy = pad + int(round(stroke * math.sin(math.radians(deg))))
        out.blit(ink, (ox, oy))
    out.blit(top, (pad, pad))
    _TEXT_CACHE[key] = out
    return out


def blit_centered(
    dst: pygame.Surface,
    surf: pygame.Surface,
    cy: int,
    *,
    cx: int = W // 2,
    alpha: int = 255,
    scale: float = 1.0,
) -> None:
    img = surf
    if abs(scale - 1.0) > 0.01:
        nw = max(2, int(round(surf.get_width() * scale)))
        nh = max(2, int(round(surf.get_height() * scale)))
        img = pygame.transform.smoothscale(surf, (nw, nh))
    if alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, min(255, int(alpha))))
    dst.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2))


def draw_pill(
    dst: pygame.Surface,
    text: str,
    cy: int,
    *,
    cx: int = W // 2,
    bg: tuple[int, int, int, int] = (12, 15, 22, 222),
    border: tuple[int, int, int] = AMBER,
    color: tuple[int, int, int] = BONE,
    family: str = "departure",
    size: int = 30,
    pad_x: int = 28,
    pad_y: int = 12,
    alpha: int = 255,
) -> None:
    aa = family not in ("jersey", "departure")
    lbl = font(family, size).render(text, aa, color).convert_alpha()
    pw = lbl.get_width() + pad_x * 2
    ph = lbl.get_height() + pad_y * 2
    box = pygame.Surface((pw, ph), pygame.SRCALPHA)
    pygame.draw.rect(box, bg, (0, 0, pw, ph), border_radius=6)
    pygame.draw.rect(box, (*border, 240), (0, 0, pw, ph), width=3, border_radius=6)
    box.blit(lbl, (pad_x, pad_y))
    if alpha < 255:
        box.set_alpha(max(0, min(255, int(alpha))))
    dst.blit(box, (cx - pw // 2, cy - ph // 2))


def bg_fill(src: pygame.Surface, mult: tuple[int, int, int] = (64, 70, 82)) -> pygame.Surface:
    """Fast blurred darkened ambient portrait backdrop derived from a frame."""
    sw, sh = src.get_size()
    small = pygame.transform.smoothscale(src, (48, max(16, int(round(48 * sh / max(1, sw))))))
    tw, th = small.get_size()
    cw = max(8, int(round(th * W / H)))
    if cw <= tw:
        crop = small.subsurface(((tw - cw) // 2, 0, cw, th))
    else:
        ch = max(8, int(round(tw * H / W)))
        crop = small.subsurface((0, (th - ch) // 2, tw, ch))
    bg = pygame.transform.smoothscale(crop, (W, H))
    bg.fill(mult, special_flags=pygame.BLEND_RGB_MULT)
    return bg


def fit_cover(src: pygame.Surface, tw: int, th: int, *, focus_x: float = 0.5, focus_y: float = 0.5, zoom: float = 1.0, nearest: bool = False) -> pygame.Surface:
    """Scale+crop ``src`` to fill ``(tw, th)`` keeping aspect ratio."""
    sw, sh = src.get_size()
    src_ar = sw / float(max(1, sh))
    dst_ar = tw / float(max(1, th))
    if src_ar > dst_ar:
        cw = sh * dst_ar
        ch = sh
    else:
        cw = sw
        ch = sw / dst_ar
    cw = max(8.0, cw / max(0.5, zoom))
    ch = max(8.0, ch / max(0.5, zoom))
    cx = sw * focus_x
    cy = sh * focus_y
    x0 = max(0, min(sw - int(round(cw)), int(round(cx - cw * 0.5))))
    y0 = max(0, min(sh - int(round(ch)), int(round(cy - ch * 0.5))))
    sub = src.subsurface((x0, y0, min(sw - x0, max(1, int(round(cw)))), min(sh - y0, max(1, int(round(ch))))))
    if nearest:
        return pygame.transform.scale(sub, (tw, th))
    return pygame.transform.smoothscale(sub, (tw, th))


def fit_contain(src: pygame.Surface, max_w: int, max_h: int, *, nearest: bool = False) -> pygame.Surface:
    sw, sh = src.get_size()
    scale = min(max_w / float(max(1, sw)), max_h / float(max(1, sh)))
    nw = max(2, int(round(sw * scale)))
    nh = max(2, int(round(sh * scale)))
    return pygame.transform.scale(src, (nw, nh)) if nearest else pygame.transform.smoothscale(src, (nw, nh))


def draw_panel(
    dst: pygame.Surface,
    img: pygame.Surface,
    cy: int,
    *,
    cx: int = W // 2,
    border: tuple[int, int, int] = AMBER,
    thickness: int = 4,
) -> pygame.Rect:
    rect = img.get_rect(center=(cx, cy))
    dst.blit(img, rect.topleft)
    pygame.draw.line(dst, border, (rect.left, rect.top), (rect.right, rect.top), thickness)
    pygame.draw.line(dst, border, (rect.left, rect.bottom), (rect.right, rect.bottom), thickness)
    return rect


def draw_vignette_overlay() -> pygame.Surface:
    """Precomputed subtle top/bottom dark gradient for text readability."""
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    for y in range(440):
        a = int(175 * (1.0 - y / 440.0) ** 1.4)
        pygame.draw.line(ov, (5, 7, 11, a), (0, y), (W, y))
    for y in range(H - 640, H):
        k = (y - (H - 640)) / 640.0
        a = int(205 * (k ** 1.25))
        pygame.draw.line(ov, (5, 7, 11, a), (0, y), (W, y))
    return ov


def apply_glitch(surf: pygame.Surface, intensity: float, seed: int) -> pygame.Surface:
    """Fast RGB-channel shift + horizontal tear bands for glitch cuts."""
    if intensity <= 0.02:
        return surf
    arr = pygame.surfarray.array3d(surf).copy()
    w, h, _ = arr.shape
    shift = max(2, int(18 * intensity))
    arr[shift:, :, 0] = arr[:-shift, :, 0]
    arr[:-shift, :, 2] = arr[shift:, :, 2]
    rng = np.random.default_rng(seed)
    n_bands = max(2, int(9 * intensity))
    for _ in range(n_bands):
        y0 = int(rng.integers(0, max(1, h - 48)))
        bh = int(rng.integers(10, 48))
        dx = int(rng.integers(-int(46 * intensity), int(46 * intensity) + 1))
        if dx != 0:
            arr[:, y0:y0 + bh, :] = np.roll(arr[:, y0:y0 + bh, :], dx, axis=0)
    # Scanlines
    arr[:, ::4, :] = (arr[:, ::4, :] * (1.0 - 0.35 * intensity)).astype(np.uint8)
    return pygame.surfarray.make_surface(arr)


def flash_overlay(dst: pygame.Surface, amount: float, color: tuple[int, int, int] = (255, 246, 224)) -> None:
    if amount <= 0.01:
        return
    f = pygame.Surface((W, H), pygame.SRCALPHA)
    f.fill((*color, min(255, int(235 * amount))))
    dst.blit(f, (0, 0))


def draw_progress_bar(dst: pygame.Surface, frac: float, y: int = 86, color: tuple[int, int, int] = AMBER) -> None:
    bar_w = W - 120
    x0 = 60
    track = pygame.Surface((bar_w, 6), pygame.SRCALPHA)
    track.fill((255, 255, 255, 42))
    dst.blit(track, (x0, y))
    fw = max(0, int(bar_w * clamp(frac)))
    if fw > 0:
        pygame.draw.rect(dst, color, (x0, y, fw, 6))


def draw_brand_footer(dst: pygame.Surface, cta: str = "CALL OF ACARISTAN  ·  LINK IN BIO", cy: int = 1565) -> None:
    s = stroke_text(cta, "departure", 24, ASH, stroke=3)
    blit_centered(dst, s, cy)


def draw_end_card(dst: pygame.Surface, bg: pygame.Surface, local_t: float, tagline: str, cta: str = "PLAY FREE ON PC  ·  LINK IN BIO") -> None:
    dst.blit(bg, (0, 0))
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((6, 8, 12, 185))
    dst.blit(dim, (0, 0))
    k = ease_out(local_t / 0.25)
    sc = 1.12 - 0.12 * k
    t1 = stroke_text("CALL OF", "jersey", 148, BONE, stroke=8)
    t2 = stroke_text("ACARISTAN", "jersey", 148, AMBER, stroke=8)
    blit_centered(dst, t1, 790, alpha=int(255 * k), scale=sc)
    blit_centered(dst, t2, 920, alpha=int(255 * k), scale=sc)
    rw = int(420 * ease_out((local_t - 0.1) / 0.35))
    if rw > 4:
        pygame.draw.rect(dst, AMBER, (W // 2 - rw // 2, 1020, rw, 5))
    sub = stroke_text(tagline, "departure", 32, BONE, stroke=4, max_w=W - 120)
    blit_centered(dst, sub, 1085, alpha=int(255 * ease_out((local_t - 0.18) / 0.35)))
    draw_pill(dst, cta, 1210, border=AMBER, color=GOLD, size=30, alpha=int(255 * ease_out((local_t - 0.28) / 0.35)))
    sub2 = stroke_text("RETARDOVICI INC.  ·  RPE6 ENGINE", "departure", 22, ASH, stroke=2)
    blit_centered(dst, sub2, 1310, alpha=int(200 * ease_out((local_t - 0.35) / 0.35)))


def draw_end_card_safe(dst: pygame.Surface, bg: pygame.Surface, local_t: float, tagline: str, cta: str = "LINK IN BIO / PINNED COMMENT") -> None:
    dst.blit(bg, (0, 0))
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((6, 8, 12, 190))
    dst.blit(dim, (0, 0))
    k = ease_out(local_t / 0.25)
    sc = 1.12 - 0.12 * k
    t1 = stroke_text("CALL OF", "jersey", 148, BONE, stroke=8)
    t2 = stroke_text("ACARISTAN", "jersey", 148, AMBER, stroke=8)
    blit_centered(dst, t1, 790, alpha=int(255 * k), scale=sc)
    blit_centered(dst, t2, 920, alpha=int(255 * k), scale=sc)
    rw = int(420 * ease_out((local_t - 0.1) / 0.35))
    if rw > 4:
        pygame.draw.rect(dst, AMBER, (W // 2 - rw // 2, 1020, rw, 5))
    sub = stroke_text(tagline, "departure", 30, BONE, stroke=4, max_w=W - 120)
    blit_centered(dst, sub, 1090, alpha=int(255 * ease_out((local_t - 0.18) / 0.35)))
    draw_pill(dst, cta, 1215, border=AMBER, color=GOLD, size=28, alpha=int(255 * ease_out((local_t - 0.28) / 0.35)))
    sub2 = stroke_text("RETARDOVICI INC.  ·  CUSTOM PYTHON + GL ENGINE", "departure", 21, ASH, stroke=2)
    blit_centered(dst, sub2, 1315, alpha=int(200 * ease_out((local_t - 0.35) / 0.35)))


# ---------------------------------------------------------------------------
# Video reading (ffmpeg rawvideo pipe) & writing
# ---------------------------------------------------------------------------
def probe_video(path: str | Path) -> tuple[int, int, float, float]:
    out = subprocess.check_output([
        ffprobe_exe(), "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration",
        "-of", "csv=p=0:s=,", str(path),
    ], text=True).strip()
    w, h, fps_s, dur = out.split(",")
    num, den = fps_s.split("/") if "/" in fps_s else (fps_s, "1")
    return int(w), int(h), float(num) / max(1.0, float(den)), float(dur)


class ClipReader:
    """Random-enough sequential clip loader into RGB pygame surfaces."""

    def __init__(self, path: str | Path, *, fps: int = FPS, max_w: int = 1000, start: float = 0.0, duration: float | None = None):
        self.path = Path(path)
        w, h, _src_fps, src_dur = probe_video(self.path)
        if w > max_w:
            th = max(2, int(round(h * max_w / w)) // 2 * 2)
            tw = max_w // 2 * 2
        else:
            tw, th = w // 2 * 2, h // 2 * 2
        self.w, self.h = tw, th
        self.fps = fps
        cmd = [ffmpeg_exe(), "-v", "error"]
        if start > 0:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-i", str(self.path)]
        if duration is not None:
            cmd += ["-t", f"{duration:.3f}"]
        cmd += ["-vf", f"fps={fps},scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        fbytes = tw * th * 3
        n = len(raw) // fbytes
        self.frames = [pygame.image.frombuffer(raw[i * fbytes:(i + 1) * fbytes], (tw, th), "RGB").copy() for i in range(n)]
        if not self.frames:
            raise RuntimeError(f"No frames decoded from {self.path}")
        self.duration = len(self.frames) / float(fps)

    def at(self, t: float, *, loop: bool = True) -> pygame.Surface:
        idx = int(round(max(0.0, t) * self.fps))
        if loop:
            idx %= len(self.frames)
        else:
            idx = max(0, min(len(self.frames) - 1, idx))
        return self.frames[idx]


class VideoWriter:
    def __init__(self, out_mp4: str | Path, *, w: int = W, h: int = H, fps: int = FPS, audio_wav: str | Path | None = None, crf: int = 19):
        self.out_mp4 = Path(out_mp4)
        self.out_mp4.parent.mkdir(parents=True, exist_ok=True)
        self.w, self.h, self.fps = w, h, fps
        cmd = [
            ffmpeg_exe(), "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        ]
        if audio_wav is not None:
            cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(self.out_mp4),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.count = 0

    def write(self, surf: pygame.Surface) -> None:
        assert self.proc.stdin is not None
        if surf.get_size() != (self.w, self.h):
            surf = pygame.transform.smoothscale(surf, (self.w, self.h))
        self.proc.stdin.write(pygame.image.tobytes(surf, "RGB"))
        self.count += 1

    def close(self) -> Path:
        if self.proc.stdin is not None:
            self.proc.stdin.close()
        rc = self.proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}) for {self.out_mp4}")
        return self.out_mp4


# ---------------------------------------------------------------------------
# Audio mixing kit (44.1 kHz stereo float64 -> normalized 16-bit WAV)
# ---------------------------------------------------------------------------
def load_audio(path: str | Path) -> np.ndarray:
    key = str(Path(path).resolve())
    arr = _AUDIO_CACHE.get(key)
    if arr is None:
        raw = subprocess.run([
            ffmpeg_exe(), "-v", "error", "-i", key,
            "-ac", "2", "-ar", str(SR), "-f", "f32le", "-",
        ], capture_output=True, check=True).stdout
        arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64).T
        _AUDIO_CACHE[key] = arr
    return arr


def new_mix(duration_s: float) -> np.ndarray:
    return np.zeros((2, max(1, int(round(duration_s * SR)))), dtype=np.float64)


def add_clip(mix: np.ndarray, clip: np.ndarray, at_s: float, *, gain: float = 1.0, fade_in: float = 0.0, fade_out: float = 0.0, src_start: float = 0.0, src_dur: float | None = None) -> None:
    s0 = max(0, int(round(src_start * SR)))
    s1 = clip.shape[1] if src_dur is None else min(clip.shape[1], s0 + int(round(src_dur * SR)))
    seg = clip[:, s0:s1].copy()
    if seg.shape[1] <= 0:
        return
    if fade_in > 0:
        nf = min(seg.shape[1], int(round(fade_in * SR)))
        seg[:, :nf] *= np.linspace(0.0, 1.0, nf)
    if fade_out > 0:
        nf = min(seg.shape[1], int(round(fade_out * SR)))
        seg[:, -nf:] *= np.linspace(1.0, 0.0, nf)
    d0 = int(round(at_s * SR))
    if d0 >= mix.shape[1]:
        return
    if d0 < 0:
        seg = seg[:, -d0:]
        d0 = 0
    n = min(seg.shape[1], mix.shape[1] - d0)
    if n > 0:
        mix[:, d0:d0 + n] += seg[:, :n] * gain


def add_sfx(mix: np.ndarray, name: str, at_s: float, *, gain: float = 0.65, max_dur: float | None = None, fade_out: float = 0.05) -> None:
    p = SFX_DIR / name
    if not p.exists():
        return
    add_clip(mix, load_audio(p), at_s, gain=gain, src_dur=max_dur, fade_out=fade_out)


def add_whoosh(mix: np.ndarray, at_s: float, *, dur: float = 0.28, gain: float = 0.28, seed: int = 7) -> None:
    n = max(16, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    t = np.linspace(0.0, 1.0, n)
    env = np.sin(math.pi * t) ** 1.4
    # Simple sweeping low-pass filter
    out = np.zeros(n, dtype=np.float64)
    y = 0.0
    for i in range(n):
        alpha = 0.04 + 0.38 * (t[i] ** 1.2)
        y += alpha * (noise[i] - y)
        out[i] = y * env[i]
    out /= max(1e-6, np.max(np.abs(out)))
    stereo = np.vstack([out * 0.96, out])
    add_clip(mix, stereo, at_s, gain=gain)


def add_bass_hit(mix: np.ndarray, at_s: float, *, dur: float = 0.65, gain: float = 0.62, f0: float = 115.0, f1: float = 34.0) -> None:
    n = max(16, int(round(dur * SR)))
    t = np.arange(n, dtype=np.float64) / SR
    freqs = f0 * ((f1 / f0) ** (t / dur))
    phase = 2.0 * math.pi * np.cumsum(freqs) / SR
    env = np.exp(-t * 5.2)
    wave_s = np.sin(phase) * env
    stereo = np.vstack([wave_s, wave_s])
    add_clip(mix, stereo, at_s, gain=gain)


def add_vinyl_stop(mix: np.ndarray, ost: np.ndarray, src_start: float, at_s: float, *, dur: float = 0.55, gain: float = 0.72) -> None:
    """Authentic pitch-drop turntable brake on an audio segment."""
    s0 = max(0, int(round(src_start * SR)))
    n_out = max(16, int(round(dur * SR)))
    rates = np.linspace(1.0, 0.08, n_out) ** 1.35
    idx = s0 + np.cumsum(rates)
    idx = np.clip(idx, 0, ost.shape[1] - 2)
    i0 = idx.astype(np.int64)
    frac = idx - i0
    out = np.zeros((2, n_out), dtype=np.float64)
    env = np.linspace(1.0, 0.0, n_out) ** 0.75
    for ch in range(2):
        out[ch] = ((1.0 - frac) * ost[ch, i0] + frac * ost[ch, i0 + 1]) * env
    add_clip(mix, out, at_s, gain=gain)


def add_rotary_dial(mix: np.ndarray, digits: str, start_s: float, *, gain: float = 0.55) -> float:
    """Synthetic realistic mechanical rotary-phone wind + pulse clicks."""
    t_cur = start_s
    rng = np.random.default_rng(1337)
    for ch in digits:
        pulses = 10 if ch == "0" else int(ch)
        dur_p = min(0.55, 0.16 + pulses * 0.048)
        n = int(round(dur_p * SR))
        sig = np.zeros(n, dtype=np.float64)
        for p in range(pulses):
            pos = int(round((0.06 + p * (dur_p - 0.09) / max(1, pulses)) * SR))
            k = min(n - pos, int(0.014 * SR))
            if k > 0:
                tt = np.arange(k) / SR
                click = (np.sin(2.0 * math.pi * 1650 * tt) * 0.5 + rng.standard_normal(k) * 0.5) * np.exp(-tt * 280)
                sig[pos:pos + k] += click
        # Mechanical spring whirr
        whirr = rng.standard_normal(n) * 0.04
        sig += whirr
        stereo = np.vstack([sig, sig])
        add_clip(mix, stereo, t_cur, gain=gain)
        t_cur += dur_p + 0.09
    return t_cur


def add_glitch_burst(mix: np.ndarray, at_s: float, *, dur: float = 0.45, gain: float = 0.45, seed: int = 99) -> None:
    n = max(16, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / SR
    stutter = ((t * 28.0).astype(np.int64) % 2) * 0.7 + 0.3
    tone = np.sin(2.0 * math.pi * (880.0 + 420.0 * np.sign(np.sin(2.0 * math.pi * 19.0 * t))) * t)
    noise = rng.standard_normal(n)
    sig = (0.45 * tone + 0.55 * noise) * stutter * np.exp(-t * 1.4)
    stereo = np.vstack([sig, np.roll(sig, 180)])
    add_clip(mix, stereo, at_s, gain=gain)


def save_wav(mix: np.ndarray, out_wav: str | Path, *, target_peak: float = 0.92) -> Path:
    p = Path(out_wav)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Soft tanh ceiling for punchy phone loudness without harsh digital clipping
    rms = float(np.sqrt(np.mean(mix ** 2))) + 1e-9
    gain = min(target_peak / max(1e-6, float(np.max(np.abs(mix)))), 0.23 / rms)
    y = np.tanh(mix * gain * 1.15) / np.tanh(1.15)
    y = np.clip(y * target_peak, -0.99, 0.99)
    pcm = (y.T * 32767.0).astype(np.int16)
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return p


def make_contact_sheet(video_paths: list[Path], out_jpg: Path, cols: int = 4) -> Path:
    from PIL import Image, ImageDraw
    rows_imgs = []
    tw, th = 270, 480
    for vp in video_paths:
        if not vp.exists():
            continue
        _, _, _, dur = probe_video(vp)
        stamps = [dur * f for f in (0.08, 0.34, 0.62, 0.88)]
        tiles = []
        for s in stamps:
            raw = subprocess.run([
                ffmpeg_exe(), "-v", "error", "-ss", f"{s:.2f}", "-i", str(vp),
                "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ], capture_output=True, check=True).stdout
            if len(raw) == tw * th * 3:
                im = Image.frombytes("RGB", (tw, th), raw)
            else:
                im = Image.new("RGB", (tw, th), (20, 20, 20))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, tw, 24), fill=(0, 0, 0))
            d.text((6, 5), f"{vp.stem[:18]}  {s:.1f}s", fill=(242, 180, 70))
            tiles.append(im)
        rows_imgs.append(tiles)
    if not rows_imgs:
        raise RuntimeError("No videos to build contact sheet")
    sheet = Image.new("RGB", (tw * cols, th * len(rows_imgs)), (10, 10, 14))
    for r, tiles in enumerate(rows_imgs):
        for c, im in enumerate(tiles[:cols]):
            sheet.paste(im, (c * tw, r * th))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_jpg, quality=88)
    return out_jpg
