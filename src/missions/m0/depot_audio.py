"""Mission 0 (Depot 114) procedural survival-horror soundscape and foley engine.

Pure ``numpy`` + ``pygame.mixer`` deterministic synthesis:
- All buffers are generated once in ``warm()`` using fixed ``default_rng(seed)``
  streams, converted to read-only stereo ``int16`` arrays (22050 Hz) and wrapped
  in in-memory WAV ``pygame.mixer.Sound`` objects so pitch stays accurate even
  when the mixer runs at 44100 Hz or 48000 Hz.
- Zero per-frame synthesis or buffer allocation in ``update()`` / ``play()``.
- Gracefully no-ops when ``pygame.mixer`` is uninitialized or dummy/headless.
- Respects ``core.config.audio`` volume/mute and ``core.state.STATE`` mute flags
  via lazy safe ``getattr`` lookups. Never touches unrelated mixer channels.
"""
from __future__ import annotations

import io
import math
import sys
import time
import wave

import numpy as np

try:
    import pygame
except Exception:  # pragma: no cover - headless import safety
    pygame = None  # type: ignore[assignment]

RATE = 22050

BED_CUES = ("drone", "lamp_buzz", "heartbeat")
LOOP_CUES = ("drone", "lamp_buzz")
FOLEY_CUES = (
    "witness_scrape",
    "witness_shriek",
    "witness_step",
    "witness_lunge",
    "witness_banish",
    "lamp_pop",
    "door_rattle",
    "pipe_groan",
    "breaker_slam",
    "flash_click",
    "flash_fizzle",
    "breath_panic",
    "tape_dropout",
    "whisper_static",
    "scare_hit",
)
ALL_CUES = BED_CUES + FOLEY_CUES

_MAX_PEAK = 0.88
_MAX_ONE_SHOTS = 10
_LOOP_FADE_RATE = 2.6

# Per-cue base playback gain (trimmed so beds and stingers sit cohesively).
_CUE_GAIN = {
    "drone": 0.29,  # trimmed ~35% so OST 21_depot_114.mp3 breathes cleanly
    "lamp_buzz": 0.24,
    "heartbeat": 0.72,
    "witness_scrape": 0.62,
    "witness_shriek": 0.74,
    "witness_step": 0.58,
    "witness_lunge": 0.86,
    "witness_banish": 0.78,
    "lamp_pop": 0.68,
    "door_rattle": 0.64,
    "pipe_groan": 0.48,
    "breaker_slam": 0.88,
    "flash_click": 0.52,
    "flash_fizzle": 0.44,
    "breath_panic": 0.48,
    "tape_dropout": 0.50,
    "whisper_static": 0.30,
    "scare_hit": 0.78,
}

# Minimum seconds between consecutive triggers of the same cue.
_COOLDOWNS = {
    "drone": 0.50,
    "lamp_buzz": 0.50,
    "heartbeat": 0.28,
    "witness_scrape": 1.35,
    "witness_shriek": 1.65,
    "witness_step": 0.30,
    "witness_lunge": 0.55,
    "witness_banish": 1.15,
    "lamp_pop": 0.22,
    "door_rattle": 1.75,
    "pipe_groan": 2.10,
    "breaker_slam": 1.50,
    "flash_click": 0.06,
    "flash_fizzle": 0.42,
    "breath_panic": 1.80,
    "tape_dropout": 0.60,
    "whisper_static": 2.40,
    "scare_hit": 1.50,
}

# Higher priority cues can evict lower priority one-shots when voices are full.
_PRIORITY = {
    "breaker_slam": 5,
    "witness_lunge": 5,
    "witness_banish": 4,
    "witness_shriek": 4,
    "scare_hit": 4,
    "lamp_pop": 3,
    "witness_step": 3,
    "flash_click": 3,
    "breath_panic": 2,
    "tape_dropout": 2,
    "door_rattle": 2,
    "witness_scrape": 2,
    "flash_fizzle": 2,
    "pipe_groan": 1,
    "whisper_static": 1,
    "heartbeat": 3,
    "drone": 5,
    "lamp_buzz": 4,
}


# ── deterministic DSP helpers ───────────────────────────────────────────────

def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _time(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / RATE


def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).standard_normal(n)


def _rfft_shape(x: np.ndarray, gain_fn, periodic: bool = False) -> np.ndarray:
    n = len(x)
    if n < 8:
        return x.copy()
    # Pad non-periodic signals to next power of two to avoid O(N^2) prime FFTs.
    n_fft = n if periodic else (1 << (n - 1).bit_length())
    freqs = np.fft.rfftfreq(n_fft, 1.0 / RATE)
    resp = gain_fn(freqs)
    y = np.fft.irfft(np.fft.rfft(x, n=n_fft) * resp, n=n_fft)
    return y[:n] if n_fft != n else y


def _lowpass(x: np.ndarray, cutoff: float, poles: int = 2, periodic: bool = False) -> np.ndarray:
    c = max(1.0, float(cutoff))
    p = 2 * max(1, int(poles))
    return _rfft_shape(x, lambda f: 1.0 / np.sqrt(1.0 + (f / c) ** p), periodic=periodic)


def _highpass(x: np.ndarray, cutoff: float, poles: int = 1, periodic: bool = False) -> np.ndarray:
    c = max(1.0, float(cutoff))
    p = 2 * max(1, int(poles))
    return _rfft_shape(x, lambda f: 1.0 - 1.0 / np.sqrt(1.0 + (f / c) ** p), periodic=periodic)


def _bandpass(x: np.ndarray, lo: float, hi: float, poles: int = 2, periodic: bool = False) -> np.ndarray:
    lo_c = max(1.0, float(lo))
    hi_c = max(lo_c + 1.0, float(hi))
    p = 2 * max(1, int(poles))
    return _rfft_shape(
        x,
        lambda f: (1.0 - 1.0 / np.sqrt(1.0 + (f / lo_c) ** p))
        * (1.0 / np.sqrt(1.0 + (f / hi_c) ** p)),
        periodic=periodic,
    )


def _soft_clip(x: np.ndarray, drive: float = 1.6) -> np.ndarray:
    d = max(0.1, float(drive))
    return np.tanh(x * d) / math.tanh(d)


def _fade_edges(x: np.ndarray, attack_s: float = 0.004, release_s: float = 0.012) -> np.ndarray:
    n = len(x)
    if n < 4:
        return x
    a = min(n // 2, max(1, int(attack_s * RATE)))
    r = min(n // 2, max(1, int(release_s * RATE)))
    if a > 1:
        x[:a] *= np.linspace(0.0, 1.0, a)
    if r > 1:
        x[-r:] *= np.linspace(1.0, 0.0, r)
    return x


def _sweep(freq_hz: np.ndarray) -> np.ndarray:
    return np.sin(2.0 * math.pi * np.cumsum(freq_hz) / RATE)


def _concrete_verb(x: np.ndarray, taps, wet: float = 0.36, damp_hz: float = 1850.0) -> np.ndarray:
    """Multi-tap damped concrete depot reflections (fast, zero scipy)."""
    n = len(x)
    tail = np.zeros(n, dtype=np.float64)
    for delay_s, gain in taps:
        k = int(delay_s * RATE)
        if 0 < k < n:
            tail[k:] += x[:-k] * gain
    tail = _lowpass(tail, damp_hz, 1)
    return x + tail * wet


def _stereo_decorrelate(left: np.ndarray, delay_ms: float = 13.0, width: float = 0.34,
                        invert_mix: float = 0.0) -> np.ndarray:
    n = len(left)
    d = max(1, int(delay_ms * 0.001 * RATE))
    shifted = np.roll(left, d)
    if invert_mix:
        shifted = shifted * (1.0 - invert_mix) - np.roll(left, d * 2 + 17) * invert_mix
    right = (1.0 - width) * left + width * shifted
    return np.column_stack((left, right))


def _stereo_concrete(mono: np.ndarray, wet: float = 0.32, damp_hz: float = 1650.0) -> np.ndarray:
    """Slightly asymmetric L/R concrete reflections for cavernous depot width."""
    l_taps = ((0.041, 0.42), (0.089, 0.30), (0.163, 0.22), (0.271, 0.15), (0.419, 0.09))
    r_taps = ((0.053, 0.40), (0.107, 0.28), (0.181, 0.21), (0.311, 0.14), (0.467, 0.08))
    left = _concrete_verb(mono, l_taps, wet=wet, damp_hz=damp_hz)
    right = _concrete_verb(mono, r_taps, wet=wet, damp_hz=damp_hz * 0.92)
    return np.column_stack((left, right))


def _finalize_i16(pcm: np.ndarray, peak_target: float = 0.82,
                  fade: bool = True, loop: bool = False) -> np.ndarray:
    arr = np.asarray(pcm, dtype=np.float64)
    if arr.ndim == 1:
        arr = np.column_stack((arr, arr))
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    ceiling = min(_MAX_PEAK, max(0.05, float(peak_target)))
    if peak > 1e-6:
        arr = arr * (ceiling / peak)
    if fade and not loop and len(arr) > 4:
        a = min(len(arr) // 2, max(1, int(0.003 * RATE)))
        r = min(len(arr) // 2, max(1, int(0.012 * RATE)))
        ramp_a = np.linspace(0.0, 1.0, a)[:, None]
        ramp_r = np.linspace(1.0, 0.0, r)[:, None]
        arr[:a] *= ramp_a
        arr[-r:] *= ramp_r
        arr[0] = 0.0
        arr[-1] = 0.0
    elif loop and len(arr) > 64:
        # Periodic beds are already exact-cycle + circularly filtered; apply only
        # a gentle linear residual correction if any transient drifted the seam.
        diff = arr[-1] - arr[0]
        if float(np.max(np.abs(diff))) > 1e-4:
            ramp = np.linspace(0.0, 1.0, len(arr))[:, None]
            arr = arr - (ramp - 0.5) * diff
    out = np.ascontiguousarray(np.rint(np.clip(arr, -_MAX_PEAK, _MAX_PEAK) * 32767.0), dtype="<i2")
    out.setflags(write=False)
    return out


def _encode_wav(pcm_i16: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm_i16.tobytes())
    return buf.getvalue()


def _add_at(dst: np.ndarray, offset_s: float, src: np.ndarray, gain: float = 1.0,
            wrap: bool = False) -> None:
    n = len(dst)
    i0 = int(offset_s * RATE) % n if wrap else int(offset_s * RATE)
    if i0 < 0:
        return
    m = len(src)
    if wrap:
        idx = (i0 + np.arange(m)) % n
        dst[idx] += src * gain
    else:
        end = min(n, i0 + m)
        if end > i0:
            dst[i0:end] += src[:end - i0] * gain


# ── individual cue synthesizers (deterministic seeds) ───────────────────────

def _synth_drone() -> np.ndarray:
    dur = 10.0  # Exact integer cycles for 42.0 / 44.3 / 63.0 / 21.0 Hz!
    n = int(RATE * dur)
    t = _time(n)
    # Slow periodic breathing envelopes (0.1 Hz, 0.2 Hz, 0.3 Hz).
    breath_a = 0.72 + 0.28 * np.sin(2.0 * math.pi * 0.1 * t)
    breath_b = 0.65 + 0.35 * np.sin(2.0 * math.pi * 0.2 * t + 1.3)
    # Oppressive beating Soviet-concrete sub-bass tones (42/44.3 Hz -> 2.3 Hz throb).
    sub = (
        np.sin(2.0 * math.pi * 42.0 * t) * 0.38
        + np.sin(2.0 * math.pi * 44.3 * t + 0.4) * 0.34
        + np.sin(2.0 * math.pi * 63.0 * t + 1.1) * 0.16 * breath_a
        + np.sin(2.0 * math.pi * 21.0 * t) * 0.18
    )
    sub = _soft_clip(sub, 1.35) * 0.56
    # Cavernous air rumble (circular rfft filtering = seamless loop).
    air_low = _bandpass(_noise(n, 11401), 24.0, 140.0, poles=2, periodic=True) * 1.10 * breath_a
    air_mid = _bandpass(_noise(n, 11402), 190.0, 420.0, poles=2, periodic=True) * 0.24 * breath_b
    # Subtle bowed-metal tension shimmer (exact integer cycles over 10 s).
    fm = 0.004 * np.sin(2.0 * math.pi * 0.3 * t)
    metal = (
        np.sin(2.0 * math.pi * (314.0 * t + fm * 12.0)) * 0.032
        + np.sin(2.0 * math.pi * (332.0 * t - fm * 9.0)) * 0.022
        + np.sin(2.0 * math.pi * (467.0 * t + fm * 15.0)) * 0.018
        + np.sin(2.0 * math.pi * (691.0 * t)) * 0.008
    )
    shimmer_env = 0.25 + 0.75 * (0.5 + 0.5 * np.sin(2.0 * math.pi * 0.1 * t - 1.1)) ** 2
    metal *= shimmer_env
    # Decorrelate air/metal while keeping sub anchored near center.
    left = sub + air_low * 0.88 + air_mid * 0.90 + metal * 0.95
    air_r = _bandpass(_noise(n, 11403), 24.0, 140.0, poles=2, periodic=True) * 0.95 * breath_a
    metal_r = np.roll(metal, int(0.029 * RATE))
    right = sub + air_r * 0.88 + np.roll(air_mid, int(0.019 * RATE)) * 0.90 + metal_r * 0.95
    return _finalize_i16(np.column_stack((left, right)), peak_target=0.80, loop=True)


def _synth_lamp_buzz() -> np.ndarray:
    dur = 4.0  # Exact cycles for 50 / 100 / 150 / 250 / 350 Hz mains hum.
    n = int(RATE * dur)
    t = _time(n)
    # Dirty rectified 50 Hz fluorescent ballast core.
    raw = (
        np.sin(2.0 * math.pi * 50.0 * t) * 0.42
        + np.sin(2.0 * math.pi * 100.0 * t + 0.3) * 0.48
        + np.sin(2.0 * math.pi * 150.0 * t + 0.9) * 0.24
        + np.sin(2.0 * math.pi * 250.0 * t) * 0.14
        + np.sin(2.0 * math.pi * 350.0 * t + 0.6) * 0.08
    )
    hum = _soft_clip(raw + 0.08 * np.abs(np.sin(2.0 * math.pi * 50.0 * t)), 1.9) * 0.46
    # Subtle coil whine texture (quiet, aged ballast).
    whine = (
        np.sin(2.0 * math.pi * 1850.0 * t) * 0.022
        + np.sin(2.0 * math.pi * 3100.0 * t) * 0.010
    ) * (0.65 + 0.35 * np.sin(2.0 * math.pi * 0.5 * t))
    # Microscopic sputter/crackle bursts with slight starter sag.
    rng = np.random.default_rng(11404)
    crackle = np.zeros(n, dtype=np.float64)
    sag = np.ones(n, dtype=np.float64)
    for _ in range(11):
        at = float(rng.uniform(0.0, dur))
        m = int(rng.uniform(0.008, 0.045) * RATE)
        seg = _bandpass(rng.standard_normal(m), 900.0, 5600.0, poles=1)
        seg *= np.exp(-np.arange(m) / max(1.0, m * 0.32))
        _add_at(crackle, at, seg, gain=float(rng.uniform(0.10, 0.26)), wrap=True)
        if rng.random() < 0.45:
            dip_n = int(rng.uniform(0.015, 0.06) * RATE)
            dip = np.linspace(0.55, 1.0, dip_n)
            idx = (int(at * RATE) + np.arange(dip_n)) % n
            sag[idx] = np.minimum(sag[idx], dip)
    hiss = _bandpass(_noise(n, 11405), 1400.0, 6200.0, poles=1, periodic=True) * 0.032
    mono = (hum + whine) * sag + crackle + hiss
    pcm = _stereo_decorrelate(mono, delay_ms=4.5, width=0.20)
    return _finalize_i16(pcm, peak_target=0.72, loop=True)


def _synth_heartbeat() -> np.ndarray:
    dur = 0.46  # Clean silence tail before 148 BPM interval (~0.405 s).
    n = int(RATE * dur)
    t = _time(n)
    # Lub: deep chest thump.
    lub_f = 68.0 - 34.0 * np.clip(t / 0.11, 0.0, 1.0)
    lub = _sweep(lub_f) * np.clip(t / 0.012, 0.0, 1.0) * np.exp(-t * 21.0) * 1.0
    lub_body = _lowpass(_noise(n, 11406), 145.0, 2) * np.exp(-t * 26.0) * 0.55
    # Dub: slightly tighter/higher follow-up beat.
    t2 = np.maximum(0.0, t - 0.195)
    m2 = (t >= 0.195).astype(np.float64)
    dub_f = 82.0 - 39.0 * np.clip(t2 / 0.09, 0.0, 1.0)
    dub = _sweep(dub_f) * m2 * np.clip(t2 / 0.010, 0.0, 1.0) * np.exp(-t2 * 25.0) * 0.76
    dub_body = _lowpass(_noise(n, 11407), 165.0, 2) * m2 * np.exp(-t2 * 30.0) * 0.36
    mono = _lowpass(_soft_clip(lub + lub_body + dub + dub_body, 1.45), 210.0, 2)
    return _finalize_i16(mono, peak_target=0.86)


def _synth_witness_scrape() -> np.ndarray:
    dur = 1.65
    n = int(RATE * dur)
    t = _time(n)
    env = np.clip(t / 0.14, 0.0, 1.0) * np.clip((dur - t) / 0.38, 0.0, 1.0)
    # Stick-slip dragging steel-on-concrete chatter.
    slip = 0.55 + 0.45 * np.sin(2.0 * math.pi * (9.5 + 3.5 * np.sin(2.0 * math.pi * 1.3 * t)) * t)
    grit_lo = _bandpass(_noise(n, 11408), 520.0, 1450.0, poles=2)
    grit_hi = _bandpass(_noise(n, 11409), 1450.0, 3400.0, poles=2)
    fade_band = np.clip(t / 1.1, 0.0, 1.0)
    scrape = ((1.0 - 0.5 * fade_band) * grit_lo + (0.35 + 0.65 * fade_band) * grit_hi) * slip * 0.78
    # Metallic harmonic drag resonance.
    f1 = 680.0 + 190.0 * np.sin(2.0 * math.pi * 0.55 * t)
    f2 = 1045.0 + 280.0 * np.sin(2.0 * math.pi * 0.45 * t + 0.8)
    ring = (_sweep(f1) * 0.09 + _sweep(f2) * 0.06) * slip
    # Wet raspy breath layered beneath late in the drag.
    br_env = np.exp(-((t - 1.02) ** 2) / 0.10)
    breath = _bandpass(_noise(n, 11410), 400.0, 1750.0, poles=2) * br_env * 0.90
    breath *= (0.70 + 0.30 * np.sin(2.0 * math.pi * 19.0 * t))
    mono = (scrape + ring) * env + breath
    return _finalize_i16(_stereo_concrete(mono, wet=0.38, damp_hz=1700.0), peak_target=0.80)


def _synth_witness_shriek() -> np.ndarray:
    dur = 1.45
    n = int(RATE * dur)
    t = _time(n)
    # Brutal sub-drop slam.
    sub_f = 115.0 * np.exp(-t * 3.1) + 28.0
    sub = _sweep(sub_f) * np.clip(t / 0.008, 0.0, 1.0) * np.exp(-t * 2.6) * 0.95
    # Discordant bowed-metal screech (minor second + tritone cluster with bow jitter).
    jitter = np.sin(2.0 * math.pi * 23.0 * t) * 14.0 + _lowpass(_noise(n, 11411), 28.0, 1) * 45.0
    bend = 1.0 - 0.18 * np.clip(t / 1.25, 0.0, 1.0)
    s1 = _sweep((918.0 * bend) + jitter)
    s2 = _sweep((987.0 * bend) - jitter * 0.7)
    s3 = _sweep((1485.0 * bend) + jitter * 1.4)
    s4 = _sweep((2110.0 * bend) - jitter * 1.1)
    metal = _soft_clip(s1 * 0.34 + s2 * 0.32 + s3 * 0.24 + s4 * 0.14, 2.3)
    bow_env = np.clip(t / 0.032, 0.0, 1.0) * np.exp(-t * 2.15)
    scrape = _bandpass(_noise(n, 11412), 1100.0, 4800.0, poles=2) * bow_env * 0.48
    mono = sub + metal * bow_env * 0.62 + scrape
    return _finalize_i16(_stereo_concrete(mono, wet=0.40, damp_hz=2400.0), peak_target=0.84)


def _synth_witness_step() -> np.ndarray:
    dur = 0.62
    n = int(RATE * dur)
    t = _time(n)
    # Heavy uneven wet thud.
    thud_f = 76.0 - 46.0 * np.clip(t / 0.09, 0.0, 1.0)
    thud = _sweep(thud_f) * np.clip(t / 0.005, 0.0, 1.0) * np.exp(-t * 15.0) * 0.92
    slap = _bandpass(_noise(n, 11413), 140.0, 920.0, poles=2) * np.exp(-t * 19.0) * 0.65
    # Wet trailing foot-drag.
    td = np.maximum(0.0, t - 0.12)
    md = (t >= 0.12).astype(np.float64)
    drag_env = md * np.clip(td / 0.04, 0.0, 1.0) * np.exp(-td * 7.2)
    drag = _bandpass(_noise(n, 11414), 480.0, 2200.0, poles=2) * drag_env * 0.48
    squelch = _bandpass(_noise(n, 11415), 1800.0, 4200.0, poles=1) * drag_env * 0.18
    mono = _soft_clip(thud + slap + drag + squelch, 1.35)
    return _finalize_i16(_stereo_concrete(mono, wet=0.26, damp_hz=1200.0), peak_target=0.82)


def _synth_witness_lunge() -> np.ndarray:
    dur = 0.85
    n = int(RATE * dur)
    t = _time(n)
    # Close-range snap + shockwave sub.
    snap = _highpass(_noise(n, 11416), 1400.0, poles=1) * np.exp(-t * 36.0) * 0.95
    sub_f = 94.0 * np.exp(-t * 8.0) + 26.0
    sub = _sweep(sub_f) * np.clip(t / 0.004, 0.0, 1.0) * np.exp(-t * 6.5) * 1.15
    # Guttural close-range roar rasp.
    rasp = 0.55 + 0.45 * np.sign(np.sin(2.0 * math.pi * (34.0 + 9.0 * np.exp(-t * 5.0)) * t))
    roar_src = _sweep(108.0 - 54.0 * np.clip(t / 0.55, 0.0, 1.0)) * 0.50
    roar_src += _bandpass(_noise(n, 11417), 240.0, 1050.0, poles=2) * 0.95
    roar = _soft_clip(roar_src * rasp, 2.5) * np.clip(t / 0.015, 0.0, 1.0) * np.exp(-t * 3.8) * 0.72
    bite = _bandpass(_noise(n, 11418), 1600.0, 5200.0, poles=2) * np.exp(-t * 14.0) * 0.34
    mono = _soft_clip(snap + sub + roar + bite, 1.6)
    return _finalize_i16(_stereo_concrete(mono, wet=0.22, damp_hz=1500.0), peak_target=0.86)


def _synth_witness_banish() -> np.ndarray:
    dur = 1.75
    n = int(RATE * dur)
    t = _time(n)
    # Choked metallic recoil impact at t=0.
    clang = (
        np.sin(2.0 * math.pi * 290.0 * t) * 0.45
        + np.sin(2.0 * math.pi * 437.0 * t) * 0.30
        + _bandpass(_noise(n, 11419), 650.0, 3200.0, poles=2) * 0.85
    ) * np.exp(-t * 14.0)
    # Hollow retreating scream sucked backward into darkness.
    f_a = 840.0 * np.exp(-t * 1.15) + 190.0
    f_b = 1360.0 * np.exp(-t * 1.25) + 270.0
    vib = 18.0 * np.sin(2.0 * math.pi * 11.0 * t)
    wail_env = np.clip(t / 0.05, 0.0, 1.0) * np.exp(-t * 1.75)
    choke = 0.65 + 0.35 * np.sin(2.0 * math.pi * (28.0 - 12.0 * np.clip(t / 1.2, 0.0, 1.0)) * t)
    wail = _soft_clip((_sweep(f_a + vib) * 0.55 + _sweep(f_b - vib * 0.8) * 0.35) * choke, 2.0)
    air = _bandpass(_noise(n, 11420), 380.0, 2200.0, poles=2) * wail_env * 0.55
    sub = _sweep(82.0 * np.exp(-t * 2.2) + 29.0) * np.exp(-t * 2.4) * 0.52
    mono = clang + wail * wail_env * 0.58 + air + sub
    return _finalize_i16(_stereo_concrete(mono, wet=0.48, damp_hz=1750.0), peak_target=0.84)


def _synth_lamp_pop() -> np.ndarray:
    dur = 0.95
    n = int(RATE * dur)
    t = _time(n)
    # Pressurized filament/glass burst pop.
    pop = (
        _sweep(260.0 - 170.0 * np.clip(t / 0.04, 0.0, 1.0)) * np.exp(-t * 44.0) * 0.82
        + _bandpass(_noise(n, 11421), 500.0, 3600.0, poles=1) * np.exp(-t * 48.0) * 0.95
    )
    # Brief 100 Hz electrical arc sizzle.
    arc_gate = (np.sin(2.0 * math.pi * 100.0 * t) > -0.15).astype(np.float64)
    arc = _highpass(_noise(n, 11422), 2100.0, poles=1) * arc_gate * np.exp(-t * 11.5) * 0.42
    # Deterministic glass shard tinkles hitting concrete below.
    shards = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(11423)
    for _ in range(14):
        at = float(rng.uniform(0.08, 0.78))
        m = int(rng.uniform(0.045, 0.14) * RATE)
        ts = _time(m)
        f = float(rng.uniform(3300.0, 8600.0))
        ping = (
            np.sin(2.0 * math.pi * f * ts)
            + 0.45 * np.sin(2.0 * math.pi * f * 1.43 * ts)
        ) * np.exp(-ts * rng.uniform(38.0, 75.0))
        _add_at(shards, at, ping, gain=float(rng.uniform(0.08, 0.24)))
    mono = _soft_clip(pop + arc + shards, 1.4)
    return _finalize_i16(_stereo_concrete(mono, wet=0.25, damp_hz=2600.0), peak_target=0.80)


def _synth_door_rattle() -> np.ndarray:
    dur = 1.65
    n = int(RATE * dur)
    t = _time(n)
    out = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(11424)
    for slam_t, amp in ((0.05, 0.85), (0.43, 1.00)):
        m = int(0.62 * RATE)
        ts = _time(m)
        # Corrugated steel shutter slam + rattle modes.
        thump = _sweep(86.0 - 44.0 * np.clip(ts / 0.12, 0.0, 1.0)) * np.exp(-ts * 12.0) * 0.90
        plate = (
            np.sin(2.0 * math.pi * 138.0 * ts) * 0.35
            + np.sin(2.0 * math.pi * 211.0 * ts) * 0.28
            + np.sin(2.0 * math.pi * 342.0 * ts) * 0.18
        ) * np.exp(-ts * 7.5) * (0.6 + 0.4 * np.sin(2.0 * math.pi * 24.0 * ts))
        burst = _bandpass(rng.standard_normal(m), 180.0, 1450.0, poles=2) * np.exp(-ts * 9.5) * 0.65
        clatter = _bandpass(rng.standard_normal(m), 1200.0, 3600.0, poles=1) * np.exp(-ts * 16.0) * 0.25
        _add_at(out, slam_t, thump + plate + burst + clatter, gain=amp)
    # Distant hollow hall low-pass + deep warehouse slapback.
    out = _lowpass(out, 1900.0, 2)
    return _finalize_i16(_stereo_concrete(out, wet=0.52, damp_hz=1150.0), peak_target=0.82)


def _synth_pipe_groan() -> np.ndarray:
    dur = 2.15
    n = int(RATE * dur)
    t = _time(n)
    env = np.clip(t / 0.32, 0.0, 1.0) * np.clip((dur - t) / 0.65, 0.0, 1.0)
    # Stick-slip hull/pipe stress bend.
    sag = np.sin(math.pi * np.clip(t / dur, 0.0, 1.0))
    stick = 0.65 + 0.35 * np.sin(2.0 * math.pi * (8.5 + 3.5 * sag) * t)
    f0 = 62.0 - 11.0 * sag
    f1 = 129.0 - 21.0 * sag
    f2 = 197.0 - 29.0 * sag
    groan = _soft_clip(
        _sweep(f0) * 0.50 + _sweep(f1) * 0.35 + _sweep(f2) * 0.20,
        2.4,
    ) * stick
    creak_nz = _bandpass(_noise(n, 11425), 90.0, 520.0, poles=2) * stick * 0.42
    mono = _lowpass((groan + creak_nz) * env, 720.0, 2)
    return _finalize_i16(_stereo_concrete(mono, wet=0.45, damp_hz=900.0), peak_target=0.78)


def _synth_breaker_slam() -> np.ndarray:
    dur = 1.95
    n = int(RATE * dur)
    t = _time(n)
    # Heavy cast-iron relay latch + main slam.
    latch = _bandpass(_noise(n, 11426), 900.0, 4200.0, poles=1) * np.exp(-t * 58.0) * 0.55
    ts = np.maximum(0.0, t - 0.085)
    ms = (t >= 0.085).astype(np.float64)
    slam_thud = _sweep(98.0 - 66.0 * np.clip(ts / 0.16, 0.0, 1.0)) * ms * np.exp(-ts * 11.0) * 1.15
    slam_iron = (
        np.sin(2.0 * math.pi * 175.0 * ts) * 0.45
        + np.sin(2.0 * math.pi * 418.0 * ts) * 0.26
    ) * ms * np.exp(-ts * 18.0)
    slam_nz = _bandpass(_noise(n, 11427), 220.0, 2600.0, poles=2) * ms * np.exp(-ts * 16.0) * 0.90
    # Brief high-voltage arc crackle when contacts break.
    arc_env = ms * np.exp(-ts * 22.0) * (ts < 0.12).astype(np.float64)
    arc = _highpass(_noise(n, 11428), 2200.0, poles=1) * arc_env * 0.65
    # Falling substation transformer power-down whine.
    tp = np.maximum(0.0, t - 0.10)
    mp = (t >= 0.10).astype(np.float64)
    base_f = 205.0 * np.exp(-tp * 1.38) + 20.0
    whine = (
        _sweep(base_f) * 0.36
        + _sweep(base_f * 2.0) * 0.20
        + _sweep(base_f * 3.0) * 0.09
    ) * mp * np.exp(-tp * 1.25)
    mono = _soft_clip(latch + slam_thud + slam_iron + slam_nz + arc + whine, 1.65)
    return _finalize_i16(_stereo_concrete(mono, wet=0.40, damp_hz=1550.0), peak_target=0.86)


def _synth_flash_click() -> np.ndarray:
    dur = 0.14
    n = int(RATE * dur)
    t = _time(n)
    # Rubber button thump + crisp two-stage mechanical switch detent.
    body = _sweep(290.0 - 160.0 * np.clip(t / 0.018, 0.0, 1.0)) * np.exp(-t * 95.0) * 0.55
    c1 = _bandpass(_noise(n, 11429), 1800.0, 5600.0, poles=1) * np.exp(-t * 140.0) * 0.85
    c1 += np.sin(2.0 * math.pi * 2450.0 * t) * np.exp(-t * 130.0) * 0.26
    t2 = np.maximum(0.0, t - 0.036)
    m2 = (t >= 0.036).astype(np.float64)
    c2 = _bandpass(_noise(n, 11430), 2200.0, 6200.0, poles=1) * m2 * np.exp(-t2 * 165.0) * 0.62
    c2 += np.sin(2.0 * math.pi * 1950.0 * t2) * m2 * np.exp(-t2 * 150.0) * 0.20
    mono = _soft_clip(body + c1 + c2, 1.3)
    return _finalize_i16(mono, peak_target=0.76)


def _synth_flash_fizzle() -> np.ndarray:
    dur = 0.58
    n = int(RATE * dur)
    t = _time(n)
    rng = np.random.default_rng(11431)
    # Stuttering dying-battery contact dropout gate.
    gate = np.zeros(n, dtype=np.float64)
    for start, width, lvl in (
        (0.01, 0.06, 1.0), (0.10, 0.035, 0.75), (0.17, 0.09, 0.90),
        (0.31, 0.04, 0.60), (0.39, 0.11, 0.50),
    ):
        i0 = int(start * RATE)
        i1 = min(n, int((start + width) * RATE))
        gate[i0:i1] = lvl
    gate = _lowpass(gate, 120.0, 1)
    sputter = _bandpass(rng.standard_normal(n), 2100.0, 7400.0, poles=1) * gate * 0.65
    whine = _sweep(1880.0 - 650.0 * np.clip(t / dur, 0.0, 1.0)) * gate * 0.22
    ticks = np.zeros(n, dtype=np.float64)
    for _ in range(9):
        at = float(rng.uniform(0.01, dur - 0.03))
        m = int(0.012 * RATE)
        tk = rng.standard_normal(m) * np.exp(-np.arange(m) / (0.0025 * RATE))
        _add_at(ticks, at, _highpass(tk, 2500.0, 1), gain=float(rng.uniform(0.25, 0.55)))
    mono = (sputter + whine + ticks) * np.exp(-t * 1.4)
    return _finalize_i16(mono, peak_target=0.72)


def _synth_breath_panic() -> np.ndarray:
    dur = 1.35
    n = int(RATE * dur)
    t = _time(n)
    # Ragged trembling inhale.
    in_env = np.exp(-((t - 0.28) ** 2) / 0.032) * (t < 0.60).astype(np.float64)
    trem = 0.78 + 0.22 * np.sin(2.0 * math.pi * 17.0 * t)
    nz_in = _noise(n, 11432)
    inhale = (
        _bandpass(nz_in, 500.0, 1200.0, poles=2) * 0.65
        + _bandpass(nz_in, 1550.0, 3200.0, poles=2) * 0.42
    ) * in_env * trem
    # Shaky caught exhale.
    ex_env = np.exp(-((t - 0.88) ** 2) / 0.055) * (t >= 0.58).astype(np.float64)
    nz_ex = _noise(n, 11433)
    exhale = (
        _bandpass(nz_ex, 340.0, 920.0, poles=2) * 0.75
        + _bandpass(nz_ex, 1200.0, 2600.0, poles=2) * 0.30
    ) * ex_env * (0.82 + 0.18 * np.sin(2.0 * math.pi * 12.0 * t))
    mono = _soft_clip(inhale + exhale, 1.25)
    return _finalize_i16(_stereo_decorrelate(mono, delay_ms=2.2, width=0.14), peak_target=0.74)


def _synth_tape_dropout() -> np.ndarray:
    dur = 0.85
    n = int(RATE * dur)
    t = _time(n)
    # Capstan pitch-sagging magnetic tape tone.
    wow = 1.0 - 0.38 * np.sin(math.pi * np.clip(t / dur, 0.0, 1.0)) + 0.04 * np.sin(2.0 * math.pi * 14.0 * t)
    ghost = (_sweep(940.0 * wow) * 0.22 + _sweep(235.0 * wow) * 0.28)
    # Oxide hiss + abrupt magnetic dropout silences.
    hiss = _bandpass(_noise(n, 11434), 900.0, 5600.0, poles=1) * 0.52
    mask = np.ones(n, dtype=np.float64)
    for s0, s1 in ((0.18, 0.23), (0.37, 0.44), (0.61, 0.65)):
        mask[int(s0 * RATE):int(s1 * RATE)] = 0.08
    mask = _lowpass(mask, 220.0, 1)
    # Tiny mechanical pinch-roller clicks at dropouts.
    clicks = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(11435)
    for s0 in (0.18, 0.23, 0.37, 0.44, 0.61):
        m = int(0.008 * RATE)
        ck = _highpass(rng.standard_normal(m), 1800.0, 1) * np.exp(-np.arange(m) / (0.0018 * RATE))
        _add_at(clicks, s0, ck, gain=0.65)
    env = np.clip(t / 0.02, 0.0, 1.0) * np.clip((dur - t) / 0.14, 0.0, 1.0)
    mono = (ghost + hiss) * mask * env + clicks
    return _finalize_i16(_stereo_decorrelate(mono, delay_ms=8.0, width=0.28), peak_target=0.76)


def _synth_whisper_static() -> np.ndarray:
    dur = 1.85
    n = int(RATE * dur)
    t = _time(n)
    nz = _noise(n, 11436)
    # Three vowel-like radio bands crossfaded gently to suggest buried voice without cheese.
    b_lo = _bandpass(nz, 420.0, 920.0, poles=2)
    b_mid = _bandpass(nz, 900.0, 1750.0, poles=2)
    b_hi = _bandpass(nz, 1700.0, 2900.0, poles=2)
    w1 = 0.5 + 0.5 * np.sin(2.0 * math.pi * 1.45 * t + 0.2)
    w2 = 0.5 + 0.5 * np.sin(2.0 * math.pi * 2.15 * t + 1.8)
    w3 = 0.5 + 0.5 * np.sin(2.0 * math.pi * 3.10 * t + 0.9)
    cadence = (0.35 + 0.65 * np.sin(math.pi * np.clip((t - 0.12) / 1.48, 0.0, 1.0)) ** 2)
    cadence *= np.clip(t / 0.25, 0.0, 1.0) * np.clip((dur - t) / 0.42, 0.0, 1.0)
    voice_bed = (b_lo * w1 * 0.62 + b_mid * w2 * 0.52 + b_hi * w3 * 0.30) * cadence
    carrier = np.sin(2.0 * math.pi * np.cumsum(1420.0 + 38.0 * np.sin(2.0 * math.pi * 0.7 * t)) / RATE)
    static = _bandpass(_noise(n, 11437), 1100.0, 4800.0, poles=1) * 0.18 * cadence
    mono = voice_bed + carrier * 0.025 * cadence + static
    return _finalize_i16(_stereo_decorrelate(mono, delay_ms=17.0, width=0.45), peak_target=0.68)


def _synth_scare_hit() -> np.ndarray:
    dur = 2.05
    n = int(RATE * dur)
    t = _time(n)
    # Restrained dark cinematic sub-boom.
    sub_f = 78.0 * np.exp(-t * 3.2) + 29.0
    sub = _sweep(sub_f) * np.clip(t / 0.010, 0.0, 1.0) * np.exp(-t * 1.45) * 1.05
    # Cold minor-second low-brass swell (55.0 Hz / 58.27 Hz sawtooth harmonics).
    brass_a = np.zeros(n, dtype=np.float64)
    brass_b = np.zeros(n, dtype=np.float64)
    for k in range(1, 7):
        w = 1.0 / (k ** 1.08)
        brass_a += np.sin(2.0 * math.pi * 55.0 * k * t) * w
        brass_b += np.sin(2.0 * math.pi * 58.27 * k * t + 0.5) * w
    brass_env = np.clip(t / 0.055, 0.0, 1.0) * np.exp(-t * 1.55)
    brass = _soft_clip((brass_a * 0.55 + brass_b * 0.45) * 0.52, 2.2)
    # Darken tail dynamically by crossfading bright attack into deep lowpass.
    bright = _lowpass(brass, 920.0, 2)
    dark = _lowpass(brass, 240.0, 2)
    alpha = np.exp(-t * 2.2)
    brass = (bright * alpha + dark * (1.0 - alpha)) * brass_env
    # Faint cold metallic puff at transient.
    hit_nz = _bandpass(_noise(n, 11438), 110.0, 720.0, poles=2) * np.exp(-t * 8.0) * 0.45
    mono = sub + brass * 0.85 + hit_nz
    return _finalize_i16(_stereo_concrete(mono, wet=0.44, damp_hz=1100.0), peak_target=0.86)


_SYNTHS = {
    "drone": _synth_drone,
    "lamp_buzz": _synth_lamp_buzz,
    "heartbeat": _synth_heartbeat,
    "witness_scrape": _synth_witness_scrape,
    "witness_shriek": _synth_witness_shriek,
    "witness_step": _synth_witness_step,
    "witness_lunge": _synth_witness_lunge,
    "witness_banish": _synth_witness_banish,
    "lamp_pop": _synth_lamp_pop,
    "door_rattle": _synth_door_rattle,
    "pipe_groan": _synth_pipe_groan,
    "breaker_slam": _synth_breaker_slam,
    "flash_click": _synth_flash_click,
    "flash_fizzle": _synth_flash_fizzle,
    "breath_panic": _synth_breath_panic,
    "tape_dropout": _synth_tape_dropout,
    "whisper_static": _synth_whisper_static,
    "scare_hit": _synth_scare_hit,
}


# ── safe runtime integration helpers ────────────────────────────────────────

def _mixer_ready() -> bool:
    if pygame is None:
        return False
    try:
        return pygame.mixer.get_init() is not None
    except Exception:
        return False


def _mixer_channels() -> int:
    if pygame is None:
        return 0
    try:
        info = pygame.mixer.get_init()
        return int(info[2]) if info else 0
    except Exception:
        return 0


def _mixlock():
    try:
        from audio import mixlock
        return mixlock
    except Exception:
        return None


def _master_gain() -> float:
    """Read master/SFX scale & mute state lazily without triggering side-effect imports."""
    gain = 1.0
    cfg_mod = sys.modules.get("core.config")
    game_audio = getattr(cfg_mod, "audio", None) if cfg_mod is not None else None
    if game_audio is not None:
        if getattr(game_audio, "muted", False) or getattr(game_audio, "_music_muted", False):
            return 0.0
        gain *= float(getattr(game_audio, "master_volume", 1.0))
        gain *= float(getattr(game_audio, "sfx_volume", 1.0))
    st_mod = sys.modules.get("core.state")
    state = getattr(st_mod, "STATE", None) if st_mod is not None else None
    if state is not None:
        if (
            getattr(state, "muted", False)
            or getattr(state, "audio_muted", False)
            or getattr(state, "sfx_muted", False)
        ):
            return 0.0
        st_master = getattr(state, "master_volume", None)
        if st_master is not None:
            gain *= float(st_master)
        st_sfx = getattr(state, "sfx_volume", None)
        if st_sfx is not None:
            gain *= float(st_sfx)
    return _clamp(gain, 0.0, 1.0)


def _set_channel_volume(ch, vol: float, pan: float = 0.0, stereo: bool = True) -> None:
    v = _clamp(vol, 0.0, 1.0)
    try:
        if stereo:
            p = _clamp(pan, -1.0, 1.0)
            ang = (p + 1.0) * (math.pi * 0.25)
            # Constant-power pan; mild boost preserves center presence without clipping.
            ch.set_volume(_clamp(v * math.cos(ang), 0.0, 1.0), _clamp(v * math.sin(ang), 0.0, 1.0))
        else:
            ch.set_volume(v)
    except Exception:
        pass


# ── public engine class ─────────────────────────────────────────────────────

class M0HorrorAudio:
    """Self-contained M0 Depot 114 horror ambience and foley controller."""

    def __init__(self) -> None:
        self._pcm: dict[str, np.ndarray] = {}
        self._wav: dict[str, bytes] = {}
        self._sounds: dict[str, object] = {}
        self._beds: dict[str, tuple[object, object]] = {}
        self._one_shots: list[tuple[object, object, int]] = []
        self._cooldowns: dict[str, float] = {}
        self._rng = np.random.default_rng(11400)
        self._clock = 0.0
        self._hb_accum = 0.0
        self._amb_timer = 9.0
        self._breath_timer = 3.0
        self._drone_vol = 0.0
        self._buzz_vol = 0.0
        self._buzz_phase = 0.0
        self._stereo = True
        self.dread = 0.0
        self.heartbeat_bpm = 62.0
        self.paused = False
        self.warmed = False
        self.warm_time_s = 0.0

    def warm(self) -> None:
        """Deterministically synthesize and cache every M0 horror buffer once."""
        t0 = time.perf_counter()
        if not self.warmed:
            for name in ALL_CUES:
                pcm = _SYNTHS[name]()
                self._pcm[name] = pcm
                self._wav[name] = _encode_wav(pcm)
            self.warmed = True
            self.warm_time_s = time.perf_counter() - t0
        self._ensure_sounds()

    def _ensure_sounds(self) -> None:
        if not _mixer_ready():
            return
        self._stereo = _mixer_channels() >= 2
        for name in ALL_CUES:
            if name in self._sounds:
                continue
            raw = self._wav.get(name)
            if not raw:
                continue
            try:
                self._sounds[name] = pygame.mixer.Sound(file=io.BytesIO(raw))
            except Exception:
                pass

    def _prune_one_shots(self) -> None:
        alive: list[tuple[object, object, int]] = []
        for ch, snd, prio in self._one_shots:
            try:
                if ch.get_busy() and ch.get_sound() is snd:
                    alive.append((ch, snd, prio))
            except Exception:
                pass
        self._one_shots = alive

    def _ensure_bed(self, name: str, initial_vol: float) -> None:
        if not _mixer_ready():
            return
        cur = self._beds.get(name)
        if cur is not None:
            ch, snd = cur
            try:
                if ch.get_busy() and ch.get_sound() is snd:
                    return
            except Exception:
                pass
            self._beds.pop(name, None)
        snd = self._sounds.get(name)
        if snd is None:
            return
        try:
            ch = snd.play(loops=-1)
        except Exception:
            ch = None
        if ch is not None:
            _set_channel_volume(ch, initial_vol, 0.0, self._stereo)
            self._beds[name] = (ch, snd)

    def _update_bed_volume(self, name: str, vol: float) -> None:
        pair = self._beds.get(name)
        if pair is None:
            return
        ch, snd = pair
        try:
            if ch.get_sound() is not snd:
                self._beds.pop(name, None)
                return
        except Exception:
            self._beds.pop(name, None)
            return
        _set_channel_volume(ch, vol, 0.0, self._stereo)

    def play(self, cue: str, volume: float = 1.0, pan: float = 0.0) -> bool:
        """Play a stereo-panned one-shot cue with cooldown and voice safety."""
        if not self.warmed or self.paused:
            return False
        name = str(cue or "")
        if name not in _SYNTHS:
            return False
        cd = _COOLDOWNS.get(name, 0.0)
        last = self._cooldowns.get(name)
        if last is not None and (self._clock - last) < cd:
            return False
        master = _master_gain()
        gain = _clamp(_CUE_GAIN.get(name, 0.65) * float(volume) * master, 0.0, 1.0)
        if gain <= 0.001:
            return False
        if not _mixer_ready():
            return False
        if name not in self._sounds:
            self._ensure_sounds()
        snd = self._sounds.get(name)
        if snd is None:
            return False

        self._prune_one_shots()
        prio = _PRIORITY.get(name, 1)
        if len(self._one_shots) >= _MAX_ONE_SHOTS:
            # Evict the lowest-priority active one-shot if this cue matters more.
            victim_i = -1
            victim_p = prio
            for i, (_c, _s, p) in enumerate(self._one_shots):
                if p <= victim_p:
                    victim_p = p
                    victim_i = i
            if victim_i < 0:
                return False
            vc, vs, _vp = self._one_shots.pop(victim_i)
            try:
                if vc.get_sound() is vs:
                    vc.stop()
            except Exception:
                pass

        try:
            ch = snd.play()
        except Exception:
            return False
        if ch is None:
            return False
        _set_channel_volume(ch, gain, pan, self._stereo)
        self._one_shots.append((ch, snd, prio))
        self._cooldowns[name] = self._clock
        return True

    def update(
        self,
        dt: float,
        *,
        dread: float = 0.0,
        witness_dist: float = 999.0,
        hunted: bool = False,
        lights_dim: float = 0.0,
        lamp_near: bool | float = False,
        low_hp: bool = False,
        paused: bool = False,
    ) -> None:
        """Advance looping beds, heartbeat BPM pulses, and distant dread stingers."""
        if paused != self.paused:
            self.set_paused(paused)
        if self.paused or not self.warmed:
            return

        step = _clamp(float(dt), 0.0, 0.25)
        self._clock += step
        if step <= 0.0:
            return

        dread_in = _clamp(float(dread), 0.0, 1.0)
        dim = _clamp(float(lights_dim), 0.0, 1.0)
        lamp_w = _clamp(float(lamp_near), 0.0, 1.0)
        wdist = max(0.0, float(witness_dist))
        closeness = _clamp((16.0 - wdist) / 13.5, 0.0, 1.0)
        stress = _clamp(
            max(dread_in, closeness, 0.72 if hunted else 0.0, 0.52 if low_hp else 0.0),
            0.0,
            1.0,
        )

        alpha = 1.0 - math.exp(-step * _LOOP_FADE_RATE)
        self.dread += (stress - self.dread) * alpha
        self.heartbeat_bpm = 62.0 + 86.0 * (self.dread ** 1.15)

        master = _master_gain()
        # Subtle ballast wobble when lights are failing/dimmed.
        self._buzz_phase += step * 11.7
        flicker = 1.0
        if 0.04 < dim < 0.96:
            flicker = 0.80 + 0.20 * math.sin(self._buzz_phase + math.sin(self._buzz_phase * 0.37) * 2.0)

        drone_target = _clamp(
            (0.24 + 0.36 * dread_in + 0.18 * dim + 0.20 * closeness + (0.16 if hunted else 0.0))
            * _CUE_GAIN["drone"]
            * master,
            0.0,
            0.90,
        )
        buzz_target = _clamp(
            (0.14 + 0.86 * lamp_w)
            * (1.0 - 0.88 * dim)
            * flicker
            * _CUE_GAIN["lamp_buzz"]
            * master,
            0.0,
            0.70,
        )
        self._drone_vol += (drone_target - self._drone_vol) * alpha
        self._buzz_vol += (buzz_target - self._buzz_vol) * alpha

        if _mixer_ready() and master > 0.001:
            if not self._sounds:
                self._ensure_sounds()
            self._ensure_bed("drone", self._drone_vol)
            self._ensure_bed("lamp_buzz", self._buzz_vol)
        self._update_bed_volume("drone", self._drone_vol)
        self._update_bed_volume("lamp_buzz", self._buzz_vol)

        # Heartbeat pulse scheduler (62 BPM idle -> 148 BPM close/hunted).
        hb_interval = 60.0 / max(45.0, self.heartbeat_bpm)
        self._hb_accum += step
        if self._hb_accum >= hb_interval:
            self._hb_accum = math.fmod(self._hb_accum, hb_interval)
            if self.dread > 0.12 or low_hp or hunted or wdist < 15.0:
                hb_strength = _clamp((self.dread - 0.08) * 1.15, 0.12, 1.0)
                if low_hp:
                    hb_strength = max(hb_strength, 0.62)
                if hunted:
                    hb_strength = max(hb_strength, 0.78)
                self.play("heartbeat", volume=hb_strength, pan=0.0)

        # Periodic ragged breathing when hurt or actively hunted up close.
        if low_hp or (hunted and wdist < 10.5):
            self._breath_timer -= step
            if self._breath_timer <= 0.0:
                self.play("breath_panic", volume=0.72 if low_hp else 0.56, pan=0.0)
                self._breath_timer = float(self._rng.uniform(4.6, 8.2))
        else:
            self._breath_timer = min(self._breath_timer, 3.0)

        # Subtle distant depot tension stingers (zero spam, deterministic RNG).
        self._amb_timer -= step
        if self._amb_timer <= 0.0:
            pan = float(self._rng.uniform(-0.72, 0.72))
            if self.dread > 0.52 or (dim > 0.6 and wdist < 16.0):
                roll = float(self._rng.random())
                if roll < 0.42:
                    self.play("witness_scrape", volume=0.46, pan=pan)
                elif roll < 0.72:
                    self.play("pipe_groan", volume=0.58, pan=pan)
                elif roll < 0.90:
                    self.play("whisper_static", volume=0.55, pan=pan)
                else:
                    self.play("door_rattle", volume=0.42, pan=pan)
                self._amb_timer = float(self._rng.uniform(8.5, 16.5))
            else:
                roll = float(self._rng.random())
                if roll < 0.55:
                    self.play("pipe_groan", volume=0.50, pan=pan)
                elif roll < 0.82:
                    self.play("door_rattle", volume=0.38, pan=pan)
                else:
                    self.play("whisper_static", volume=0.42, pan=pan)
                self._amb_timer = float(self._rng.uniform(14.0, 26.0))

        self._prune_one_shots()

    def set_paused(self, paused: bool) -> None:
        want = bool(paused)
        if want == self.paused:
            return
        self.paused = want
        ml = _mixlock()
        active = list(self._beds.values()) + [(c, s) for c, s, _p in self._one_shots]
        if want:
            for ch, snd in active:
                try:
                    if ch.get_sound() is not snd:
                        continue
                    cid = getattr(ch, "id", None)
                    if ml is not None and cid is not None:
                        ml.pause(cid)
                    else:
                        ch.set_volume(0.0)
                except Exception:
                    pass
        else:
            focus_muted = _master_gain() <= 0.0
            for ch, snd in active:
                try:
                    if ch.get_sound() is not snd:
                        continue
                    cid = getattr(ch, "id", None)
                    if ml is not None and cid is not None and not focus_muted:
                        ml.resume(cid)
                except Exception:
                    pass
            # Immediately sync looping bed gains on resume.
            self._update_bed_volume("drone", self._drone_vol if not focus_muted else 0.0)
            self._update_bed_volume("lamp_buzz", self._buzz_vol if not focus_muted else 0.0)

    def stop_all(self) -> None:
        """Stop every M0-owned channel and reset dynamic state for clean restart."""
        self.paused = False
        for ch, snd in list(self._beds.values()):
            try:
                if ch.get_sound() is snd:
                    ch.stop()
            except Exception:
                pass
        for ch, snd, _p in self._one_shots:
            try:
                if ch.get_sound() is snd:
                    ch.stop()
            except Exception:
                pass
        self._beds.clear()
        self._one_shots.clear()
        self._cooldowns.clear()
        self._clock = 0.0
        self._hb_accum = 0.0
        self._amb_timer = 9.0
        self._breath_timer = 3.0
        self._drone_vol = 0.0
        self._buzz_vol = 0.0
        self.dread = 0.0
        self.heartbeat_bpm = 62.0


_INSTANCE: M0HorrorAudio | None = None


def get_audio() -> M0HorrorAudio:
    """Return the process-wide ``M0HorrorAudio`` singleton."""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = M0HorrorAudio()
    return _INSTANCE


__all__ = [
    "RATE",
    "BED_CUES",
    "LOOP_CUES",
    "FOLEY_CUES",
    "ALL_CUES",
    "M0HorrorAudio",
    "get_audio",
]
