"""v2 Bar-aligned 50.53 s (24-bar @ 114 BPM) score + ambience + radio VO + real studio SFX.

Usage:
    python tools/trailer_mp/score.py                          # outputs/trailer_mp/audio.wav
    python tools/trailer_mp/score.py --music custom_track.mp3 # override music bed

24-bar surgical trailer architecture from ``assets/music/ost/13_wet_concrete.mp3``:
  - Bars  0.0..2.0  (OST  6.0..8.0 ): Instant Hook (Print Works TPS->FPS kill) + bar-7 fill -> Title
  - Bars  2.0..10.5 (OST  8.0..16.5): boom(0) + heavy groove (4 active firefights + Buy Menu + Sniper)
  - Bars 10.5..14.5 (OST 24.0..28.0): boom(1) heartbeat breakdown (Bomb Plant + Live Countdown Defuse)
      * HARD DEAD SILENCE on music bed at bars 14.22..14.50 (0.58 s): frantic beep-beep + sharp riser!
  - Bars 14.5..21.5 (OST 40.0..47.0): boom(3) FULL CHOIR + BRASS CLIMAX (Detonation + Skins + 6-Kill Montage)
  - Bars 21.5..24.0 (OST 48.0..50.5): boom(4) + taiko End Card slam (5.26 s punchy outro)
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

SR = 44100
BPM = 114.0
BEAT_S = 60.0 / BPM                # 0.52631579 s
BAR_S = BEAT_S * 4.0               # 2.10526316 s
TOTAL_BARS = 24
TOTAL = TOTAL_BARS * BAR_S         # 50.52631579 s

OUT_DIR = os.path.join(ROOT, "outputs", "trailer_mp")
DEFAULT_MUSIC = os.path.join(ROOT, "assets", "music", "ost", "13_wet_concrete.mp3")
SFX_DIR = os.path.join(ROOT, "assets", "sfx")
RADIO_DIR = os.path.join(ROOT, "assets", "voice", "_radio_cache")

# Exact 24-bar bar-aligned slices of 13_wet_concrete.mp3 (2 + 8.5 + 4 + 7 + 2.5 = 24 bars)
OST_SLICES = (
    (6.0, 8.0),    # Trailer bars  0.0..2.0   (Instant Hook + Title fill)
    (8.0, 16.5),   # Trailer bars  2.0..10.5  (Active Combat + Buy Menu + Sniper)
    (24.0, 28.0),  # Trailer bars 10.5..14.5  (Bomb Plant + Wire Countdown -> Dead Silence)
    (40.0, 47.0),  # Trailer bars 14.5..21.5  (Detonation + Skins + Join + 6-Kill Montage)
    (48.0, 50.5),  # Trailer bars 21.5..24.0  (End Card slam + dark strings)
)


def bar_t(bar: float) -> float:
    return float(bar) * BAR_S


# Dead musical silence before detonation: 0.58 s of pure frantic beeps + riser!
SILENCE_T0 = bar_t(14.5) - 0.58
SILENCE_T1 = bar_t(14.5)

BIG_HITS = (
    bar_t(2.0),    # Act I drop — Border Rail
    bar_t(8.0),    # Buy Menu slam
    bar_t(10.5),   # Bomb arc drop
    bar_t(14.5),   # SZ-84 DETONATION!
    bar_t(21.5),   # End Card slam
)

FLASH_HITS = (
    bar_t(2.0),
    bar_t(14.5),
)

_M_START = bar_t(18.5)
_M_STEP = (bar_t(21.5) - _M_START) / 6.0  # 1.0526 s = 2 exact beats per kill!

PULSES = (
    1.15,          # Hook TPS -> FPS snap
    bar_t(1.5),    # Title card
    bar_t(3.5),
    bar_t(5.0),
    bar_t(6.5),
    bar_t(8.88),   # Sniper shot cut
    bar_t(12.25),  # Defuse cut
    bar_t(16.5),   # Outfitter 1
    bar_t(16.5) + 0.70,
    bar_t(16.5) + 1.40,
    bar_t(16.5) + 2.10,
    bar_t(17.83),  # 1-Click Join
    _M_START + 0 * _M_STEP,
    _M_START + 1 * _M_STEP,
    _M_START + 2 * _M_STEP,
    _M_START + 3 * _M_STEP,
    _M_START + 4 * _M_STEP,
    _M_START + 5 * _M_STEP,
)


def ffmpeg_exe() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found in PATH")


def _decode_audio(path: str) -> np.ndarray:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Audio asset missing: {path}")
    raw = subprocess.run(
        [ffmpeg_exe(), "-v", "error", "-i", path,
         "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True,
    ).stdout
    arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)
    return arr.T


def _slice_ost(music_path: str) -> np.ndarray:
    src = _decode_audio(music_path)
    n_out = int(round(TOTAL * SR))
    is_default = os.path.basename(music_path).lower() == "13_wet_concrete.mp3"

    if not is_default:
        out = np.zeros((2, n_out), dtype=np.float64)
        n_copy = min(n_out, src.shape[1])
        out[:, :n_copy] = src[:, :n_copy]
        fade_n = int(1.2 * SR)
        if n_out > fade_n:
            out[:, -fade_n:] *= np.linspace(1.0, 0.0, fade_n)
        return out

    xf = int(0.012 * SR)
    out = np.zeros((2, n_out), dtype=np.float64)
    cursor = 0
    for idx, (b0, b1) in enumerate(OST_SLICES):
        s0 = int(round(b0 * BAR_S * SR))
        s1 = int(round(b1 * BAR_S * SR))
        seg_len = s1 - s0
        pre = xf if (idx > 0 and s0 >= xf) else 0
        chunk = src[:, s0 - pre:min(src.shape[1], s1)].copy()
        if pre > 0:
            ramp = np.linspace(0.0, 1.0, pre)
            in_g = np.sin(ramp * math.pi * 0.5)
            out_g = np.cos(ramp * math.pi * 0.5)
            ov_start = max(0, cursor - pre)
            ov_len = min(pre, n_out - ov_start, chunk.shape[1])
            out[:, ov_start:ov_start + ov_len] = (
                out[:, ov_start:ov_start + ov_len] * out_g[:ov_len]
                + chunk[:, :ov_len] * in_g[:ov_len]
            )
            body = chunk[:, pre:]
        else:
            body = chunk
        take = min(body.shape[1], n_out - cursor)
        if take > 0:
            out[:, cursor:cursor + take] = body[:, :take]
        cursor += seg_len

    # HARD DEAD SILENCE right before the SZ-84 detonation for maximum impact!
    a0 = max(0, int((SILENCE_T0 - 0.04) * SR))
    a1 = int(SILENCE_T0 * SR)
    b0 = int(SILENCE_T1 * SR)
    if a1 > a0:
        out[:, a0:a1] *= np.linspace(1.0, 0.0, a1 - a0)
    out[:, a1:b0] = 0.0

    # Subtle 25 ms head fade-in and 0.9 s tail fade-out
    fi = int(0.025 * SR)
    fo = int(0.90 * SR)
    out[:, :fi] *= np.linspace(0.0, 1.0, fi)
    out[:, -fo:] *= np.linspace(1.0, 0.0, fo)
    return out


_CLIP_CACHE: dict[str, np.ndarray] = {}


def _load_clip(path: str) -> np.ndarray:
    if path not in _CLIP_CACHE:
        arr = _decode_audio(path)
        peak = float(np.max(np.abs(arr))) if arr.size else 1.0
        if peak > 1e-6:
            arr = arr / peak
        _CLIP_CACHE[path] = arr
    return _CLIP_CACHE[path]


def _load_sfx(name: str) -> np.ndarray:
    fname = name if name.endswith((".ogg", ".wav")) else f"{name}.ogg"
    return _load_clip(os.path.join(SFX_DIR, fname))


def _add_clip(
    bus: np.ndarray,
    clip: np.ndarray,
    t_s: float,
    gain: float = 0.7,
    pan: float = 0.0,
    rate: float = 1.0,
    max_s: float | None = None,
    fade_in: float = 0.0,
    fade_out: float = 0.025,
) -> None:
    if abs(rate - 1.0) > 1e-3:
        n_new = max(8, int(round(clip.shape[1] / rate)))
        idx = np.linspace(0.0, clip.shape[1] - 1, n_new)
        clip = np.vstack([
            np.interp(idx, np.arange(clip.shape[1]), clip[0]),
            np.interp(idx, np.arange(clip.shape[1]), clip[1]),
        ])
    else:
        clip = clip.copy()

    if max_s is not None:
        m = int(round(max_s * SR))
        if clip.shape[1] > m:
            clip = clip[:, :m]
    if fade_in > 0.0:
        fi = min(int(fade_in * SR), clip.shape[1])
        if fi > 1:
            clip[:, :fi] *= np.linspace(0.0, 1.0, fi)
    if fade_out > 0.0:
        fo = min(int(fade_out * SR), clip.shape[1])
        if fo > 1:
            clip[:, -fo:] *= np.linspace(1.0, 0.0, fo)

    ang = (max(-1.0, min(1.0, pan)) + 1.0) * math.pi * 0.25
    gl = gain * math.cos(ang) * 1.4142
    gr = gain * math.sin(ang) * 1.4142

    i0 = int(round(t_s * SR))
    if i0 >= bus.shape[1] or i0 + clip.shape[1] <= 0:
        return
    c0 = 0
    if i0 < 0:
        c0 = -i0
        i0 = 0
    n = min(bus.shape[1] - i0, clip.shape[1] - c0)
    if n <= 0:
        return
    bus[0, i0:i0 + n] += clip[0, c0:c0 + n] * gl
    bus[1, i0:i0 + n] += clip[1, c0:c0 + n] * gr


def _add_riser(bus: np.ndarray, t0: float, dur: float, gain: float = 0.52) -> None:
    """Sharp rising pitch tension sweep + filtered noise into the detonation."""
    n = max(16, int(round(dur * SR)))
    u = np.linspace(0.0, 1.0, n)
    freq = 160.0 + 1480.0 * (u ** 2.6)
    phase = np.cumsum(2.0 * math.pi * freq / SR)
    rng = np.random.default_rng(114)
    noise = rng.standard_normal(n) * 0.28 * (u ** 1.8)
    env = (u ** 2.1) * np.clip((1.0 - u) * 35.0, 0.0, 1.0)
    sig = (np.sin(phase) * 0.65 + np.sin(phase * 1.5) * 0.25 + noise) * env * gain
    i0 = max(0, int(round(t0 * SR)))
    m = min(n, bus.shape[1] - i0)
    if m > 0:
        bus[0, i0:i0 + m] += sig[:m]
        bus[1, i0:i0 + m] += sig[:m]


def _duck_env(n: int, windows: list[tuple[float, float, float]]) -> np.ndarray:
    env = np.ones(n, dtype=np.float64)
    for t0, t1, depth in windows:
        att, rel = 0.03, 0.24
        a0 = max(0, int((t0 - att) * SR))
        a1 = max(a0 + 1, int(t0 * SR))
        b0 = max(a1, int(t1 * SR))
        b1 = min(n, int((t1 + rel) * SR))
        if a1 > a0:
            env[a0:a1] = np.minimum(env[a0:a1], np.linspace(1.0, depth, a1 - a0))
        if b0 > a1:
            env[a1:b0] = np.minimum(env[a1:b0], depth)
        if b1 > b0:
            env[b0:b1] = np.minimum(env[b0:b1], np.linspace(depth, 1.0, b1 - b0))
    return env


def build_sfx_cues() -> list[tuple]:
    """(t_s, name, gain, pan, rate, max_s) — every combat cue locked to action & beat."""
    cues: list[tuple] = []

    def add(t: float, name: str, gain: float = 0.78, pan: float = 0.0,
            rate: float = 1.0, max_s: float | None = None):
        cues.append((t, name, gain, pan, rate, max_s))

    # ── 01 Instant Hook (0.00..3.16 s): Print Works peek + TPS->FPS snap + K-9 kill + reload
    add(0.02, "rain", 0.28, 0.0, 1.0, 3.15)
    add(0.18, "footstep_wet_1", 0.50, -0.12)
    add(0.55, "footstep_wet_2", 0.50, 0.08)
    add(0.75, "gunshot_rifle", 0.65, 0.34, 1.02)             # enemy shoots first!
    add(0.92, "concrete_impact", 0.55, -0.22)
    add(1.12, "menu_click", 0.68, 0.0, 1.28)                 # [V] snap into FP!
    for k in range(4):
        add(1.38 + k * 0.105, "trailer_gun_suppressed", 0.84, -0.03 + 0.02 * k, 0.99 + 0.02 * (k % 2))
    add(1.78, "m6_headshot", 0.90, 0.08)
    add(2.05, "reload", 0.80, -0.06, 1.04, 0.95)

    # ── 02 Title Sting (3.16..4.21 s): hard impact into drop
    add(bar_t(1.5) + 0.02, "rig_low_boom", 0.88, 0.0, 0.94, 1.1)
    add(bar_t(1.5) + 0.14, "m8_safety_click", 0.72, 0.0, 0.90)

    # ── 03 Border Rail (4.21..7.37 s): winter wind + squad firefight
    t3 = bar_t(2.0)
    add(t3, "m6_wind_bed", 0.26, 0.0, 1.0, 3.15)
    add(t3 + 0.18, "gunshot_rifle", 0.82, -0.32, 0.98)
    add(t3 + 0.34, "gunshot_rifle", 0.78, -0.28, 1.02)
    add(t3 + 0.58, "m8_shot_1", 0.80, 0.34, 1.00)            # enemy fires back
    add(t3 + 0.76, "m8_shot_2", 0.76, 0.30, 1.04)
    add(t3 + 1.45, "gunshot_rifle", 0.88, -0.12, 0.96)
    add(t3 + 1.52, "m8_hit_2", 0.78, 0.20)
    add(t3 + 1.98, "m8_shot_3", 0.82, 0.36, 0.98)            # surviving enemy ducks & shoots back!
    add(t3 + 2.18, "m8_shot_4", 0.80, 0.32, 1.02)

    # ── 04 Route 12 OTS Duel (7.37..10.53 s): strafing exchange + incoming hit + headshot
    t4 = bar_t(3.5)
    add(t4 + 0.30, "m8_shot_2", 0.72, 0.28, 1.04)            # Mirela shoots first
    add(t4 + 0.42, "bullet_impact", 0.65, -0.18)             # damage arc grazes us!
    add(t4 + 0.68, "m8_shot_1", 0.88, -0.06, 0.98)
    add(t4 + 0.86, "m8_shot_3", 0.88, -0.04, 1.02)
    add(t4 + 1.04, "m8_shot_4", 0.90, -0.02, 0.96)
    add(t4 + 1.48, "m8_shot_1", 0.94, 0.0, 1.00)
    add(t4 + 1.54, "m6_headshot", 0.92, 0.10)

    # ── 05 Fallow Yard Golden Sunset (10.53..13.68 s): shotgun breach vs 2 moving enemies
    t5 = bar_t(5.0)
    add(t5 + 0.20, "footstep_dirt_1", 0.50, -0.12)
    add(t5 + 0.45, "gunshot_rifle", 0.70, 0.34, 1.02)        # enemy 1 shoots
    add(t5 + 0.72, "shotgun_blast", 1.00, 0.0, 0.95)         # boom 1!
    add(t5 + 0.78, "m8_hit_3", 0.88, -0.14)
    add(t5 + 1.18, "shotgun_pump", 0.86, -0.08, 1.02)
    add(t5 + 1.52, "gunshot_rifle", 0.76, 0.38, 0.96)        # enemy 2 flanks & fires back!
    add(t5 + 1.72, "bullet_impact", 0.62, 0.22)
    add(t5 + 1.98, "shotgun_blast", 1.00, 0.06, 1.00)        # boom 2!
    add(t5 + 2.05, "m6_headshot", 0.92, 0.12)

    # ── 06 Marble Hall Lethal Firefight (13.68..16.84 s)
    t6 = bar_t(6.5)
    add(t6 + 0.25, "footstep_tile_1", 0.56, -0.22)
    add(t6 + 0.48, "gunshot_rifle", 0.82, -0.28, 0.96)
    add(t6 + 0.66, "gunshot_rifle", 0.80, 0.30, 1.03)
    add(t6 + 0.88, "glass_shatter", 0.68, 0.22, 1.00, 1.0)
    add(t6 + 1.38, "m8_shot_2", 0.90, -0.12, 0.98)
    add(t6 + 1.56, "m8_shot_4", 0.92, -0.08, 1.00)
    add(t6 + 1.64, "m6_headshot", 0.88, 0.18)

    # ── 07 Buy Menu Ultra-Fast (16.84..18.68 s = 1.84 s!)
    t7 = bar_t(8.0)
    add(t7 + 0.04, "menu_click", 0.72, -0.12, 1.10)
    add(t7 + 0.52, "m6_switch_click", 0.78, 0.08, 1.05)      # buy Bolt Sniper
    add(t7 + 1.05, "m8_safety_click", 0.86, 0.0, 0.94)       # lock & load -> cut to sniper!

    # ── 08 Press House Scoped Sniper + Visible Bolt Cycle (18.68..22.11 s)
    t8 = bar_t(8.88)
    add(t8, "rain", 0.26, 0.0, 1.0, 3.40)
    add(t8 + 0.25, "m8_safety_click", 0.62, 0.0, 1.24)       # ADS snap
    add(t8 + 1.62, "m8_sniper_1", 1.04, 0.0, 0.96)           # 1-TAP CRACK!
    add(t8 + 1.68, "sniper_crack", 0.88, 0.14, 1.00)
    add(t8 + 1.74, "m6_headshot", 0.96, 0.08)
    add(t8 + 2.42, "m8_bolt_cycle", 0.92, -0.08, 1.00)       # REAL bolt-action cycle while visible!

    # ── 09 SZ-84 Plant + Covering Fire (22.11..25.79 s)
    t9 = bar_t(10.5)
    add(t9, "m6_wind_bed", 0.24, 0.0, 1.0, 3.65)
    for k in range(5):
        add(t9 + 0.45 + k * 0.22, "m6_keyclick", 0.78, -0.06 + 0.03 * k, 0.96 + 0.03 * k)
    add(t9 + 1.65, "m6_switch_click", 0.84, 0.06, 0.96)
    add(t9 + 1.95, "m6_terminal_beep", 0.84, 0.0, 1.02, 0.35)
    add(t9 + 2.25, "gunshot_rifle", 0.72, 0.42, 0.98)        # squadmate covering fire
    add(t9 + 2.45, "gunshot_rifle", 0.70, 0.40, 1.02)
    add(t9 + 2.80, "m8_shot_2", 0.62, -0.42, 1.04)           # enemy return fire

    # ── 10 Wire-Snip Countdown -> DEAD SILENCE (25.79..30.53 s)
    t10 = bar_t(12.25)
    add(t10 + 0.15, "footstep_snow_1", 0.62, -0.20)
    add(t10 + 0.48, "m6_switch_click", 0.82, 0.05, 1.12)     # wire-snips open
    # Live countdown beeps accelerating directly into the 0.58 s DEAD SILENCE before 30.53 s!
    beep_times = (
        26.05, 26.85, 27.55, 28.15, 28.65, 29.08, 29.42, 29.70,
        29.96, 30.12, 30.25, 30.36, 30.45,
    )
    for idx_b, bt in enumerate(beep_times):
        add(bt, "terminal_beep", 0.62 + 0.032 * idx_b, 0.0, 1.00 + 0.032 * idx_b, 0.16)

    # ── 11 VIOLENT SZ-84 DETONATION (30.53..34.74 s)
    t11 = bar_t(14.5)
    add(t11 + 0.00, "explosion", 1.15, 0.0, 0.90)
    add(t11 + 0.02, "rig_low_boom", 1.05, 0.0, 0.88)
    add(t11 + 0.14, "m8_barrel_boom", 0.96, -0.14, 0.96)
    add(t11 + 0.40, "rig_metal_collapse", 0.78, 0.22, 0.95, 2.6)

    # ── 12 Studio Outfitter 4x 0.70s Beat Snaps (34.74..37.54 s)
    t12 = bar_t(16.5)
    for k, sfx_n in enumerate(("m8_safety_click", "menu_click", "reload", "m6_switch_click")):
        add(t12 + k * 0.70 + 0.02, sfx_n, 0.76, (-0.20, 0.20, -0.16, 0.16)[k], 1.04 + 0.04 * k, 0.45)

    # ── 13 1-Click Room Code Join (37.54..38.95 s = 1.41 s!)
    t13 = bar_t(17.83)
    add(t13 + 0.08, "m6_radio_static", 0.50, 0.0, 1.04, 0.35)
    add(t13 + 0.35, "m6_keyclick", 0.72, -0.10, 1.08)
    add(t13 + 0.55, "m6_keyclick", 0.72, 0.08, 1.14)
    add(t13 + 0.82, "m6_terminal_beep", 0.86, 0.0, 1.08, 0.30)

    # ── 14..19 6-Kill Drum-Locked Montage (38.95..45.26 s, 1.053 s = 2 beats each!)
    m0 = _M_START
    # 14: Tactical LMG (Route 12)
    for k in range(4):
        add(m0 + 0.08 + k * 0.12, f"m8_lmg_{(k % 4) + 1}", 0.92, -0.08 + 0.04 * k, 1.02)
    add(m0 + 0.56, "m6_headshot", 0.88, 0.12)
    # 15: KG-74U (Press House)
    m1 = m0 + _M_STEP
    for k in range(3):
        add(m1 + 0.08 + k * 0.13, "gunshot_rifle", 0.90, 0.10, 1.05 - 0.03 * k)
    add(m1 + 0.46, "m6_headshot", 0.90, -0.10)
    # 16: AKM 1-tap (Marble Hall)
    m2 = m0 + 2 * _M_STEP
    add(m2 + 0.18, "m8_shot_1", 0.98, -0.04, 0.92)
    add(m2 + 0.26, "m6_headshot", 0.96, 0.12)
    # 17: Fallow 12 blast (Print Works)
    m3 = m0 + 3 * _M_STEP
    add(m3 + 0.14, "shotgun_blast", 1.04, 0.0, 0.96)
    add(m3 + 0.22, "m8_hit_3", 0.90, -0.12)
    add(m3 + 0.62, "shotgun_pump", 0.78, 0.08)
    # 18: Field LMG (Border Rail)
    m4 = m0 + 4 * _M_STEP
    for k in range(4):
        add(m4 + 0.08 + k * 0.125, f"m8_lmg_{((k + 2) % 4) + 1}", 0.94, 0.08 - 0.04 * k, 0.94)
    add(m4 + 0.58, "m8_hit_2", 0.84, -0.10)
    # 19: Crimson OS-12 (Fallow Yard Sunset)
    m5 = m0 + 5 * _M_STEP
    add(m5 + 0.10, "gunshot_rifle", 0.94, -0.04, 1.00)
    add(m5 + 0.28, "gunshot_rifle", 0.96, 0.04, 0.98)
    add(m5 + 0.36, "m6_headshot", 1.00, 0.0)

    # ── 20 Punchy End Card (45.26..50.53 s)
    t20 = bar_t(21.5)
    add(t20 + 0.00, "rig_low_boom", 0.94, 0.0, 0.82, 2.2)
    add(t20 + 0.10, "rain", 0.24, 0.0, 1.0, 5.10)
    add(t20 + 3.60, "gunshot_distant", 0.44, 0.32, 0.94)

    return cues


def build_audio(out_wav: str, music_path: str | None = None) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    mpath = music_path or DEFAULT_MUSIC
    music = _slice_ost(mpath)
    n = music.shape[1]

    sfx = np.zeros((2, n), dtype=np.float64)
    for t_s, name, gain, pan, rate, max_s in build_sfx_cues():
        _add_clip(sfx, _load_sfx(name), t_s, gain=gain, pan=pan, rate=rate, max_s=max_s)

    # Sharp tension riser right across the 0.58 s dead silence into detonation!
    _add_riser(sfx, SILENCE_T0 - 0.35, 0.92, gain=0.62)

    # Authentic recorded Soviet-radio VO callouts (if present on disk)
    vo_lines = (
        (bar_t(2.0) + 0.10, "VO_058_8f071d83366d925e.wav", 0.76, -0.15),  # "On your six. Move."
        (bar_t(8.0) + 0.72, "VO_178_83b68b4d0840794b.wav", 0.80, 0.10),   # "Mag up, move!"
    )
    for t_v, fname, g_v, pan_v in vo_lines:
        vp = os.path.join(RADIO_DIR, fname)
        if os.path.exists(vp):
            _add_clip(sfx, _load_clip(vp), t_v, gain=g_v, pan=pan_v, fade_out=0.05)

    # Sidechain duck music cleanly around VO, sniper shot, and detonation
    duck = _duck_env(n, [
        (bar_t(2.0) + 0.05, bar_t(2.0) + 1.35, 0.68),    # VO "On your six. Move."
        (bar_t(8.0) + 0.65, bar_t(8.0) + 1.75, 0.65),    # VO "Mag up, move!"
        (bar_t(8.88) + 1.56, bar_t(8.88) + 2.35, 0.48),  # Bolt Sniper crack
        (bar_t(14.5) - 0.02, bar_t(14.5) + 1.65, 0.45),  # SZ-84 DETONATION!
    ])

    mix = music * (0.82 * duck) + sfx * 0.74
    mix = np.tanh(mix * 1.06) * 0.95

    raw_wav = out_wav + ".raw.wav"
    pcm = np.clip(mix.T * 32767.0, -32768.0, 32767.0).astype(np.int16)
    with wave.open(raw_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    subprocess.run(
        [ffmpeg_exe(), "-y", "-v", "error", "-i", raw_wav,
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav],
        check=True,
    )
    try:
        os.remove(raw_wav)
    except OSError:
        pass
    return out_wav


def slice_audio_window(src_wav: str, out_wav: str, t0: float, t1: float) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    dur = max(0.1, t1 - t0)
    subprocess.run(
        [ffmpeg_exe(), "-y", "-v", "error",
         "-ss", f"{t0:.6f}", "-t", f"{dur:.6f}", "-i", src_wav,
         "-af", f"afade=t=in:st=0:d=0.04,afade=t=out:st={max(0.0, dur - 0.5):.3f}:d=0.5",
         "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav],
        check=True,
    )
    return out_wav


def main() -> None:
    ap = argparse.ArgumentParser(description="Build v2 KRAPNET // MULTIPLAYER trailer audio.")
    ap.add_argument("--music", default=None)
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "audio.wav"))
    args = ap.parse_args()
    out = build_audio(args.out, music_path=args.music)
    with wave.open(out, "rb") as wf:
        dur = wf.getnframes() / float(wf.getframerate())
    print(f"AUDIO V2 OK: {out} ({dur:.2f} s, {len(build_sfx_cues())} cues + dead-silence drop + radio VO)")


if __name__ == "__main__":
    main()
