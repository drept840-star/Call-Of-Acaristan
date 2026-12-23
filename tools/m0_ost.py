"""Compose and render M0 Depot 114's bespoke survival-horror OST track.

Track 21: "Depot 114" (FILE 00 // DEPOT 114)
- Key: D Phrygian / Locrian (D, Eb, F, G, Ab, Bb, C), 66 BPM, 44 bars = 160.0 s.
- Reuses deterministic numpy/scipy DSP primitives from ``tools/ost/synth.py``.
- Renders ``build/ost/21_depot_114.wav`` and encodes 192 kbps 44.1 kHz stereo MP3
  with ID3 tags to ``assets/music/ost/21_depot_114.mp3`` via ``ffmpeg``.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import wave

import numpy as np
from scipy import signal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OST_DIR = os.path.join(ROOT, "tools", "ost")
if OST_DIR not in sys.path:
    sys.path.insert(0, OST_DIR)

import synth as S  # noqa: E402

SR = S.SR
BPM = 66.0
BEATS = 4
BARS = 44
SPB = 60.0 / BPM
BAR_S = SPB * BEATS
LOOP_S = BARS * BAR_S  # 160.000 s exact at 66 BPM
XFADE_S = 2.5
TARGET_PEAK_DB = -1.5
TARGET_PEAK = 10.0 ** (TARGET_PEAK_DB / 20.0)

WAV_OUT = os.path.join(ROOT, "build", "ost", "21_depot_114.wav")
MP3_OUT = os.path.join(ROOT, "assets", "music", "ost", "21_depot_114.mp3")

MOVEMENTS = (
    ("Archive Reel 00", 0.0, 7 * BAR_S),
    ("Cold Stacks", 7 * BAR_S, 18 * BAR_S),
    ("Manifest 114", 18 * BAR_S, 28 * BAR_S),
    ("The Witness", 28 * BAR_S, 38 * BAR_S),
    ("Loop Tail", 38 * BAR_S, LOOP_S),
)


# ── bespoke horror instruments & textures ──────────────────────────────────

def _prepared_piano(note: str, dur: float = 3.2, vel: float = 0.65, detune_c: float = -7.0) -> np.ndarray:
    """Detuned upright piano with metallic bolt-on-string damper rattle."""
    f = S.hz(note) * (2.0 ** (detune_c / 1200.0))
    base = S.piano(round(f, 2), dur=dur, vel=vel)
    n = len(base)
    t = S._t(n)
    # Subtle metallic prepared partial ring (muted steel bolt near agraffe).
    rng = S._rng("prep", note, round(dur, 2))
    ring = (
        np.sin(2.0 * math.pi * f * 2.71 * t) * 0.16
        + np.sin(2.0 * math.pi * f * 4.19 * t) * 0.10
    ) * np.exp(-t / 1.15)
    knock = S.bp(S.noise(n, rng), 180.0, 1400.0) * np.exp(-t / 0.032) * 0.22
    y = S.lp(base + ring + knock, 4600.0)
    return S.norm(y)


def _bowed_pipe(freq: float, dur: float, seed: int = 0, bright: float = 1100.0) -> np.ndarray:
    """Cavernous bowed rusted-pipe harmonic drone with slow organic wobble."""
    n = max(64, int(dur * SR))
    t = S._t(n)
    rng = np.random.default_rng(seed)
    wob = 1.0 + 0.0055 * S.smooth_random(n, 0.35, rng)
    amp_w = 0.72 + 0.28 * S.smooth_random(n, 0.28, rng)
    y = (
        S.sine(freq * wob, n) * 0.52
        + S.sine(freq * 2.004 * wob, n, 0.25) * 0.26
        + S.sine(freq * 2.987 * wob, n, 0.61) * 0.14
        + S.bp(S.noise(n, rng), max(120.0, freq * 1.4), min(4200.0, bright * 1.6)) * 0.08
    ) * amp_w
    y = S.lp(y, bright, order=2)
    return S.norm(y) * S.env(n, min(2.2, dur * 0.28), 0.0, 1.0, min(2.6, dur * 0.32))


def _sul_pont_slide(f0: float, f1: float, dur: float, seed: int = 0,
                    rosin: float = 0.14) -> np.ndarray:
    """Eerie sul-ponticello bowed string cluster sliding between two pitches."""
    n = max(64, int(dur * SR))
    t = S._t(n)
    rng = np.random.default_rng(seed)
    u = np.clip(t / max(0.01, dur), 0.0, 1.0)
    # Slow smooth S-curve glide rather than rigid linear sweep.
    glide = u * u * (3.0 - 2.0 * u)
    pitch = f0 * ((f1 / f0) ** glide)
    vib = 1.0 + 0.0045 * np.sin(2.0 * math.pi * 4.4 * t + rng.uniform(0, 6.28)) * np.clip(t / 0.8, 0, 1)
    y = np.zeros(n, dtype=np.float64)
    for det, ph in ((0.995, 0.0), (1.0, 0.33), (1.006, 0.67)):
        y += S.saw(pitch * det * vib, n, ph) * 0.34
    # Bridge-edge sul-ponticello glassy hollow formant, capped below 5.6 kHz.
    y = S.bp(y, 260.0, 4600.0, order=2) + 0.55 * S.bp(y, 1500.0, 3800.0, order=2)
    bow = S.bp(S.noise(n, rng), 1200.0, 4900.0, order=2) * rosin
    swell = 0.78 + 0.22 * S.smooth_random(n, 0.9, rng)
    out = S.lp((y + bow) * swell, 5400.0, order=2)
    return S.norm(out) * S.env(n, min(0.95, dur * 0.24), 0.1, 0.90, min(1.2, dur * 0.28))


def _musicbox_warped(note: str, dur: float = 1.8, wobble_c: float = 28.0,
                     sag_c: float = -22.0, seed: int = 0) -> np.ndarray:
    """Pitch-warped reel-to-reel music-box / celesta tine with tape flutter."""
    f = S.hz(note)
    n = int(min(dur + 2.0, 4.2) * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    flutter = wobble_c * np.sin(2.0 * math.pi * 0.85 * t + rng.uniform(0, 6.28))
    jitter = 7.0 * np.sin(2.0 * math.pi * 5.6 * t)
    bend = 2.0 ** ((flutter + jitter + sag_c * np.clip(t / max(0.3, dur), 0.0, 1.0)) / 1200.0)
    y = np.zeros(n, dtype=np.float64)
    for ratio, amp, tau in ((1.0, 1.0, 1.9), (2.0, 0.24, 0.75), (3.01, 0.11, 0.42), (4.09, 0.13, 0.24)):
        y += amp * np.exp(-t / tau) * S.sine(f * ratio * bend, n)
    # Soft tine felt ping + faint oxide dust.
    h = int(0.009 * SR)
    y[:h] += 0.22 * S.bp(S.noise(h, rng), 1400.0, 4400.0) * np.linspace(1.0, 0.0, h)
    return S.norm(S.lp(y, 5200.0)) * np.clip(t / 0.002, 0.0, 1.0)


def _reverse_ghost(sig: np.ndarray, keep_s: float = 0.75) -> np.ndarray:
    """Subtle reversed pre-echo swell for haunting reel-to-reel bleed."""
    k = min(len(sig), int(keep_s * SR))
    seg = sig[:k][::-1].copy()
    return S.fade(S.lp(seg, 2800.0), fin=keep_s * 0.75, fout=0.04)


def _heartbeat_pulse(strength: float = 1.0, double_t: float = 0.245, seed: int = 0) -> np.ndarray:
    """Muffled sub-bass lub-dub pulse (chest pressure, never muddy boom)."""
    dur = 0.56
    n = int(dur * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    lub = S.sine(64.0 - 30.0 * np.clip(t / 0.12, 0.0, 1.0), n) * np.exp(-t / 0.055)
    t2 = np.maximum(0.0, t - double_t)
    m2 = (t >= double_t).astype(np.float64)
    dub = S.sine(74.0 - 34.0 * np.clip(t2 / 0.10, 0.0, 1.0), n) * m2 * np.exp(-t2 / 0.045) * 0.72
    thump = S.lp(S.noise(n, rng), 130.0) * (np.exp(-t / 0.045) + 0.55 * m2 * np.exp(-t2 / 0.04)) * 0.45
    y = S.lp(np.tanh(1.4 * (lub + dub + thump)), 165.0, order=2)
    return S.norm(y) * strength * np.clip(t / 0.008, 0.0, 1.0)


def _relay_tick(kind: int = 0, seed: int = 0) -> np.ndarray:
    """Brittle fluorescent-ballast / magnetic relay tick."""
    n = int(0.095 * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    if kind % 2 == 0:
        click = S.bp(S.noise(n, rng), 1600.0, 4800.0) * np.exp(-t / 0.0045)
        ping = S.sine(2180.0 + rng.uniform(-160, 160), n) * np.exp(-t / 0.011) * 0.35
    else:
        click = S.bp(S.noise(n, rng), 900.0, 3200.0) * np.exp(-t / 0.0065)
        ping = S.sine(1180.0 + rng.uniform(-90, 90), n) * np.exp(-t / 0.016) * 0.42
    return S.norm(click + ping)


def _bowed_iron_swell(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    """Scraping industrial iron resonance swell."""
    n = max(64, int(dur * SR))
    t = S._t(n)
    rng = np.random.default_rng(seed)
    u = np.clip(t / dur, 0.0, 1.0)
    scrape = S.bp(S.noise(n, rng), 650.0, 2900.0, order=2) * (0.6 + 0.4 * np.sin(2.0 * math.pi * 6.5 * t))
    tone = (
        S.sine(freq * (1.0 - 0.04 * u), n) * 0.45
        + S.sine(freq * 1.48 * (1.0 + 0.03 * u), n) * 0.34
        + S.sine(freq * 2.31 * (1.0 - 0.05 * u), n) * 0.22
    )
    y = np.tanh(1.9 * (tone * 0.68 + scrape * 0.52))
    y = S.bp(y, 160.0, 4400.0, order=2)
    shape = np.sin(math.pi * u) ** 1.6
    return S.norm(y * shape)


def _bowed_cymbal(dur: float = 5.5, seed: int = 0) -> np.ndarray:
    """Dark bowed-cymbal horror shriek, gently rolled off below 5.8 kHz."""
    n = int(dur * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    shimmer = np.zeros(n, dtype=np.float64)
    for k in range(11):
        f = float(rng.uniform(760.0, 4400.0))
        fm = 1.0 + 0.008 * np.sin(2.0 * math.pi * rng.uniform(0.3, 1.2) * t + k)
        shimmer += S.sine(f * fm, n, rng.uniform()) * (0.65 + 0.35 * S.smooth_random(n, 1.3, rng))
    hiss = S.bp(S.noise(n, rng), 1300.0, 5200.0, order=2) * 2.2
    y = S.lp(shimmer * 0.16 + hiss, 5700.0, order=2)
    return S.norm(y) * S.env(n, 0.28, 0.6, 0.65, 2.4)


def _steel_door_hit(heavy: bool = True, seed: int = 0) -> np.ndarray:
    """Distant slamming steel shutter / industrial anvil strike."""
    n = int(2.1 * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    f0 = 58.0 if heavy else 74.0
    thud = S.sine(f0 + 48.0 * np.exp(-t / 0.045), n) * np.exp(-t / (0.34 if heavy else 0.22))
    clank = S.metal(seed % 16)
    m = min(n, len(clank))
    out = np.zeros(n, dtype=np.float64)
    out += thud * (1.2 if heavy else 0.85)
    out[:m] += S.lp(clank[:m], 3200.0) * (0.62 if heavy else 0.78)
    out += S.bp(S.noise(n, rng), 180.0, 1800.0) * np.exp(-t / 0.09) * 0.72
    return S.norm(np.tanh(1.5 * out))


def _bass_pressure(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    """Dark breathing D1/Eb1 sub + muted gritty harmonic pressure."""
    n = int(dur * SR)
    t = S._t(n)
    rng = np.random.default_rng(seed)
    wob = 1.0 + 0.002 * np.sin(2.0 * math.pi * 0.35 * t)
    sub = S.sine(freq * wob, n) * 0.85
    grit = S.lp_sweep(
        S.saw(freq * 1.003 * wob, n) + S.saw(freq * 2.0 * wob, n, 0.4) * 0.4,
        210.0 + 95.0 * (0.5 + 0.5 * S.smooth_random(n, 0.4, rng)),
    )
    y = np.tanh(1.5 * (sub + grit * 0.48))
    return S.norm(y) * S.env(n, min(1.2, dur * 0.2), 0.0, 1.0, min(1.5, dur * 0.25))


def _tape_bed(n: int, seed: int = 11421) -> np.ndarray:
    """Worn stereo magnetic reel-to-reel hiss + subtle 50 Hz mains ghost."""
    rng = np.random.default_rng(seed)
    t = S._t(n)
    out = np.zeros((2, n), dtype=np.float64)
    for ch in range(2):
        hiss = S.bp(S.noise(n, rng), 750.0, 4600.0, order=2) * 0.42
        air = S.lp(S.noise(n, rng), 160.0, order=2) * 0.55
        flutter = 0.86 + 0.14 * np.sin(2.0 * math.pi * 0.22 * t + ch * 1.1)
        hum = (S.sine(50.0, n) * 0.045 + S.sine(100.0, n) * 0.022) * (0.75 + 0.25 * S.smooth_random(n, 0.4, rng))
        # Subtle worn-splice micro-crackles.
        crackle = np.zeros(n, dtype=np.float64)
        idx = rng.integers(0, n, int(n / SR * 1.4))
        crackle[idx] = rng.uniform(-0.35, 0.35, len(idx))
        crackle = S.bp(crackle, 1100.0, 3800.0, order=1) * 1.8
        out[ch] = (hiss + air + crackle) * flutter + hum
    return S.norm(out)


def _horn_braam(note: str, dur: float = 4.6, detune: float = 0.008) -> np.ndarray:
    """Massive dark subterranean brass/horn braam (filtered softly <= 1.8 kHz)."""
    f = S.hz(note)
    n = int((dur + 1.0) * SR)
    t = S._t(n)
    y = (
        S.saw(f * (1.0 - detune), n)
        + S.saw(f, n, 0.2)
        + S.saw(f * (1.0 + detune), n, 0.5)
        + 0.65 * S.saw(f * 1.5, n, 0.7)
        + 0.45 * S.sine(f * 0.5, n)
    )
    fc = 140.0 + 1150.0 * np.exp(-((t - 0.32) / 0.52) ** 2) + 190.0 * np.exp(-t / 2.2)
    y = np.tanh(2.3 * S.norm(S.lp_sweep(y, fc)))
    return S.norm(y) * S.env(n, 0.08, 0.15, 0.85, 1.2)


# ── full composition ───────────────────────────────────────────────────────

def build_track() -> S.Track:
    total_tail = XFADE_S + 0.5
    tr = S.Track(
        bars=BARS,
        bpm=BPM,
        beats=BEATS,
        seed=11421,
        verb_s=4.2,
        damp=2900.0,
        tail=total_tail,
        target_db=-14.0,
    )

    def at(bar: float, beat: float = 0.0) -> float:
        return tr.t(bar, beat)

    # Full-length magnetic tape hiss + room air bed (subtle, continuous across wrap).
    tape = _tape_bed(tr.n, seed=11421)
    tr.dry += tape * 0.030

    # ── Movement 1 (0:00–0:25.5, bars 0..7): "Archive Reel 00" ─────────────
    tr.add(_bowed_pipe(S.hz("D2"), at(9.0), seed=101, bright=640.0), at(0.0), gain=0.20, pan=-0.22, verb=0.58)
    tr.add(_bowed_pipe(S.hz("A2"), at(7.5), seed=102, bright=780.0), at(1.2), gain=0.11, pan=0.28, verb=0.62)
    tr.add(_bowed_pipe(S.hz("Eb2"), at(5.5), seed=103, bright=520.0), at(3.8), gain=0.10, pan=0.14, verb=0.60)

    m1_piano = (
        (0.4, "D2", 3.6, 0.48, -9.0, -0.18),
        (1.6, "Eb2", 2.8, 0.44, -12.0, 0.16),
        (2.5, "Ab3", 2.6, 0.36, 8.0, 0.24),
        (3.8, "D3", 3.2, 0.42, -6.0, -0.12),
        (4.7, "F2", 2.9, 0.38, -11.0, 0.10),
        (5.5, "Ab3", 2.2, 0.34, 11.0, 0.28),
        (6.0, "G3", 1.8, 0.32, -8.0, -0.22),
        (6.6, "D2", 3.8, 0.50, -9.5, -0.05),
    )
    for b_pos, note, dur, vel, det, pan in m1_piano:
        tr.add(_prepared_piano(note, dur=dur, vel=vel, detune_c=det), at(b_pos), gain=0.28, pan=pan, verb=0.68)

    # ── Movement 2 (0:25.5–1:05.5, bars 7..18): "Cold Stacks" ──────────────
    # Slow muffled 66 BPM heartbeat sub pulse.
    for bar in range(7, 18):
        amp = 0.26 + 0.015 * (bar - 7)
        tr.add(_heartbeat_pulse(strength=amp, seed=200 + bar), at(bar, 0.0), gain=0.62, pan=0.0, verb=0.10)
        if bar >= 11:
            tr.add(_heartbeat_pulse(strength=amp * 0.72, seed=240 + bar), at(bar, 2.0), gain=0.52, pan=0.0, verb=0.10)

    # Eerie sul-ponticello semitone-sliding string clusters (D3<->Eb3, Ab3<->G3).
    clusters = (
        (7.0, "D3", "Eb3", 14.5, -0.45, 0.19, 301),
        (7.4, "Ab3", "G3", 14.0, 0.48, 0.16, 302),
        (10.8, "Eb3", "D3", 14.5, 0.38, 0.22, 303),
        (11.2, "F3", "E3", 13.0, -0.42, 0.15, 304),
        (14.0, "Ab3", "G3", 15.0, -0.36, 0.24, 305),
        (14.6, "D3", "Eb3", 14.5, 0.44, 0.23, 306),
        (16.0, "D4", "Eb4", 8.5, 0.0, 0.11, 307),
    )
    for b_pos, n0, n1, dur, pan, gain, sd in clusters:
        tr.add(_sul_pont_slide(S.hz(n0), S.hz(n1), dur, seed=sd, rosin=0.16), at(b_pos), gain=gain, pan=pan, verb=0.55)

    # Brittle L/R relay & fluorescent ballast ticks + sparse piano answers.
    tick_rng = np.random.default_rng(333)
    for bar in range(7, 18):
        for beat in (0.5, 1.75, 2.5, 3.25):
            if tick_rng.random() < (0.48 if bar < 12 else 0.72):
                pan = float(tick_rng.choice([-0.78, -0.48, 0.48, 0.78]))
                tr.add(_relay_tick(int(bar * 4 + beat), seed=int(bar * 100 + beat * 10)),
                       at(bar, beat), gain=float(tick_rng.uniform(0.055, 0.105)), pan=pan, verb=0.45)

    tr.add(_bass_pressure(S.hz("D1"), at(11.5), seed=350), at(7.0), gain=0.22, pan=0.0, verb=0.12)
    tr.add(_prepared_piano("D2", 3.5, 0.50, -10.0), at(10.0), gain=0.24, pan=-0.20, verb=0.64)
    tr.add(_prepared_piano("Eb2", 3.0, 0.48, -13.0), at(13.0), gain=0.25, pan=0.22, verb=0.64)
    tr.add(_prepared_piano("Ab3", 2.4, 0.36, 9.0), at(15.5), gain=0.22, pan=-0.26, verb=0.68)

    # ── Movement 3 (1:05.5–1:41.8, bars 18..28): "Manifest 114" ────────────
    # Deep D1 / Eb1 bass pressure.
    bass_plan = (
        (18.0, "D1", 11.2, 0.30, 401),
        (21.0, "Eb1", 11.0, 0.32, 402),
        (24.0, "D1", 7.8, 0.34, 403),
        (26.0, "Ab1", 6.2, 0.30, 404),
    )
    for b_pos, note, dur, gain, sd in bass_plan:
        tr.add(_bass_pressure(S.hz(note), dur, seed=sd), at(b_pos), gain=gain, pan=0.0, verb=0.14)

    # Haunted pitch-warped reel-to-reel music-box motif (A4-Ab4-F4-Eb4-D4).
    motif_a = (
        (18.2, "A4", -0.20), (19.0, "Ab4", 0.14), (19.75, "F4", -0.10),
        (20.5, "Eb4", 0.22), (21.25, "D4", 0.0),
    )
    motif_b = (
        (22.4, "Bb4", 0.24), (23.15, "Ab4", -0.18), (23.9, "G4", 0.12),
        (24.65, "Eb4", -0.24), (25.4, "D4", 0.05),
    )
    motif_c = (
        (26.2, "A4", -0.28), (26.75, "Ab4", 0.26), (27.25, "Eb4", -0.12),
    )
    for idx, (b_pos, note, pan) in enumerate(motif_a + motif_b + motif_c):
        box = _musicbox_warped(note, dur=2.2, wobble_c=26.0 + idx * 1.4, sag_c=-20.0 - idx * 1.1, seed=420 + idx)
        tr.add(box, at(b_pos), gain=0.22, pan=pan, verb=0.66)
        if idx in (0, 4, 5, 9, 10):
            ghost = _reverse_ghost(box, keep_s=0.85)
            tr.add(ghost, at(b_pos) - 0.72, gain=0.095, pan=-pan * 0.8, verb=0.72)

    # Scraping bowed-iron swells building unease toward the drop.
    tr.add(_bowed_iron_swell(92.0, 9.5, seed=450), at(18.5), gain=0.17, pan=-0.52, verb=0.52)
    tr.add(_bowed_iron_swell(110.0, 8.8, seed=451), at(21.5), gain=0.19, pan=0.50, verb=0.54)
    tr.add(_bowed_iron_swell(131.0, 8.0, seed=452), at(24.8), gain=0.23, pan=-0.38, verb=0.50)

    # Subtle heartbeat accelerates feel with off-beats inside bar 24..27.
    for bar in range(18, 27):
        tr.add(_heartbeat_pulse(strength=0.38, seed=470 + bar), at(bar, 0.0), gain=0.58, pan=0.0, verb=0.08)
        tr.add(_heartbeat_pulse(strength=0.30, seed=480 + bar), at(bar, 2.0), gain=0.52, pan=0.0, verb=0.08)
        if bar >= 25:
            tr.add(_heartbeat_pulse(strength=0.34, seed=490 + bar), at(bar, 3.0), gain=0.50, pan=0.0, verb=0.08)

    # Riser cuts sharply right at bar 28.0 for the dread drop.
    tr.add(S.lp(S.riser(dur=5.2), 4800.0), at(28.0) - 5.2, gain=0.28, pan=0.0, verb=0.30)

    # ── Movement 4 (1:41.8–2:18.2, bars 28..38): "The Witness" ─────────────
    # Sudden ~1.2 s dread drop: near-silence at 28.0..28.33 (only room hiss/reverb tail)!
    drop_t = at(28.0) + 1.25

    # Massive climax impact: low brass/horn braam + bowed-cymbal shriek + boom.
    tr.add(S.lp(S.boom(0), 2600.0), drop_t, gain=0.58, pan=0.0, verb=0.45)
    tr.add(_horn_braam("D1", dur=4.9, detune=0.009), drop_t, gain=0.50, pan=0.0, verb=0.46)
    tr.add(_horn_braam("Eb1", dur=4.2, detune=0.011), at(30.0), gain=0.46, pan=-0.16, verb=0.48)
    tr.add(_horn_braam("Ab1", dur=4.4, detune=0.010), at(32.0), gain=0.48, pan=0.16, verb=0.48)
    tr.add(_horn_braam("D1", dur=5.6, detune=0.012), at(34.5), gain=0.54, pan=0.0, verb=0.52)
    tr.add(_horn_braam("Eb2", dur=3.8, detune=0.014), at(36.0), gain=0.36, pan=0.22, verb=0.54)

    tr.add(_bowed_cymbal(dur=6.2, seed=501), drop_t, gain=0.30, pan=0.30, verb=0.60)
    tr.add(_bowed_cymbal(dur=5.8, seed=502), at(33.2), gain=0.32, pan=-0.34, verb=0.62)

    # Pounding distant steel-door / anvil industrial hits.
    hit_pattern = (
        (29.0, 0.0, True, -0.35), (29.0, 2.5, False, 0.42),
        (30.0, 0.0, True, 0.28), (30.0, 1.5, False, -0.45), (30.0, 3.0, True, 0.35),
        (31.0, 0.5, True, -0.25), (31.0, 2.0, False, 0.48),
        (32.0, 0.0, True, 0.0), (32.0, 2.5, True, -0.40), (32.0, 3.5, False, 0.40),
        (33.0, 0.0, True, 0.32), (33.0, 1.75, False, -0.38), (33.0, 3.0, True, 0.20),
        (34.0, 0.0, True, -0.22), (34.0, 2.0, True, 0.36),
        (35.0, 0.0, True, 0.0), (35.0, 1.5, False, -0.50), (35.0, 2.75, True, 0.44),
        (36.0, 0.0, True, 0.0),
    )
    for idx, (bar, beat, hvy, pan) in enumerate(hit_pattern):
        tr.add(_steel_door_hit(heavy=hvy, seed=520 + idx), at(bar, beat),
               gain=0.40 if hvy else 0.28, pan=pan, verb=0.58)

    # Erratic double-pulse tension heartbeats through the chase climax.
    for bar in range(29, 37):
        tr.add(_heartbeat_pulse(strength=0.60, double_t=0.21, seed=560 + bar), at(bar, 0.0), gain=0.65, pan=0.0, verb=0.06)
        tr.add(_heartbeat_pulse(strength=0.54, double_t=0.20, seed=570 + bar), at(bar, 1.5), gain=0.58, pan=0.0, verb=0.06)
        tr.add(_heartbeat_pulse(strength=0.58, double_t=0.19, seed=580 + bar), at(bar, 2.75), gain=0.62, pan=0.0, verb=0.06)

    # Dissonant rising string glissandi across bars 29..36.
    tr.add(_sul_pont_slide(S.hz("D3"), S.hz("Ab4"), at(7.0), seed=601, rosin=0.22), at(29.2), gain=0.28, pan=-0.46, verb=0.56)
    tr.add(_sul_pont_slide(S.hz("Eb3"), S.hz("A4"), at(6.8), seed=602, rosin=0.24), at(29.6), gain=0.26, pan=0.46, verb=0.56)
    tr.add(_sul_pont_slide(S.hz("Ab3"), S.hz("D5"), at(4.8), seed=603, rosin=0.20), at(32.5), gain=0.22, pan=0.0, verb=0.62)

    # Final climax bell-boom decay into bar 37..38.
    tr.add(S.lp(S.boom(1), 2400.0), at(36.0), gain=0.52, pan=0.0, verb=0.58)
    tr.add(S.lp(S.bell(S.hz("D2"), 1), 3200.0), at(36.0), gain=0.22, pan=-0.25, verb=0.72)

    # ── Movement 5 (2:18.2–2:40.0 + wrap tail, bars 38..44): "Loop Tail" ──
    # Trembling solitary D harmonic fading seamlessly into Mvt 1's D2 pipe + hiss.
    tr.add(_bowed_pipe(S.hz("D3"), at(6.8), seed=701, bright=760.0), at(38.0), gain=0.19, pan=0.0, verb=0.66)
    tr.add(_bowed_pipe(S.hz("D2"), at(7.0), seed=702, bright=620.0), at(39.4), gain=0.17, pan=-0.18, verb=0.64)

    # Dying slowed music-box fragment (F4 -> Eb4 -> D4) + one pale piano D2.
    for idx, (b_pos, note, pan) in enumerate(((39.0, "F4", 0.22), (40.3, "Eb4", -0.20), (41.6, "D4", 0.05))):
        mb = _musicbox_warped(note, dur=2.6, wobble_c=38.0 + idx * 8.0, sag_c=-32.0 - idx * 12.0, seed=720 + idx)
        tr.add(mb, at(b_pos), gain=0.19 - idx * 0.02, pan=pan, verb=0.74)
    tr.add(_prepared_piano("D2", dur=4.0, vel=0.40, detune_c=-10.0), at(42.2), gain=0.22, pan=-0.12, verb=0.72)

    return tr


def render_seamless(tr: S.Track) -> np.ndarray:
    """Render wet concrete reverb, dark analog master, and seamless 2.5 s loop wrap."""
    secs, damp, seed = tr.verb
    irs = S._ir(secs, damp, seed)
    wet = np.vstack([signal.fftconvolve(tr.send[c], irs[c])[:tr.n] for c in range(2)])
    mix = S.hp(tr.dry + wet, 26.0, order=2)
    # Roll off harsh digital top end (> 6 kHz) for warm worn Soviet tape character.
    mix = S.lp(mix, 6200.0, order=2)

    # Preserve strong dynamic contrast while adding subtle warm tape saturation.
    rms = float(np.sqrt(np.mean(mix ** 2)))
    if rms > 1e-6:
        mix = mix * (0.14 / rms)
    mix = np.tanh(mix * 1.35) / math.tanh(1.35)

    # Wrap tail seamlessly over head using equal-power crossfade -> exact LOOP_S.
    loop_n = int(round(LOOP_S * SR))
    xfade_n = min(int(round(XFADE_S * SR)), tr.n - loop_n)
    out = mix[:, :loop_n].copy()
    if xfade_n > 64:
        tail = mix[:, loop_n:loop_n + xfade_n]
        u = np.linspace(0.0, 1.0, xfade_n)
        w_in = np.sin(u * (math.pi * 0.5))
        w_out = np.cos(u * (math.pi * 0.5))
        out[:, :xfade_n] = out[:, :xfade_n] * w_in + tail * w_out

    # Normalize cleanly to -1.5 dBFS peak without squashing quiet creeping bars.
    out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)
    peak = float(np.max(np.abs(out)))
    if peak > 1e-6:
        out = out * (TARGET_PEAK / peak)
    # Ensure mathematically clean seam between final sample and sample 0.
    diff = out[:, -1] - out[:, 0]
    if float(np.max(np.abs(diff))) > 1e-4:
        ramp = np.linspace(0.0, 1.0, loop_n)[None, :]
        out = out - (ramp - 0.5) * diff[:, None]
    return np.clip(out, -TARGET_PEAK, TARGET_PEAK)


def write_wav(path: str, audio_2n: np.ndarray) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = np.rint(audio_2n.T * 32767.0).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def encode_mp3(wav_path: str, mp3_path: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    os.makedirs(os.path.dirname(mp3_path), exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-i", wav_path,
        "-ar", str(SR),
        "-ac", "2",
        "-codec:a", "libmp3lame",
        "-b:a", "192k",
        "-id3v2_version", "3",
        "-metadata", "title=Depot 114",
        "-metadata", "artist=Retardovici Inc.",
        "-metadata", "album=Call of Acaristan (Original Soundtrack)",
        "-metadata", "track=21/21",
        "-metadata", "genre=Survival Horror Soundtrack",
        mp3_path,
    ]
    subprocess.run(cmd, check=True)


def report(audio_2n: np.ndarray) -> None:
    peak = float(np.max(np.abs(audio_2n)))
    peak_db = 20.0 * math.log10(max(1e-9, peak))
    corr = float(np.corrcoef(audio_2n[0], audio_2n[1])[0, 1])
    seam = float(np.max(np.abs(audio_2n[:, -1] - audio_2n[:, 0])))
    print(f"Duration: {audio_2n.shape[1] / SR:.3f} s  Peak: {peak:.4f} ({peak_db:.2f} dBFS)  "
          f"Stereo corr: {corr:.4f}  Seam: {seam:.6f}")
    for name, s0, s1 in MOVEMENTS:
        seg = audio_2n[:, int(s0 * SR):int(s1 * SR)]
        rms = float(np.sqrt(np.mean(seg ** 2)))
        rms_db = 20.0 * math.log10(max(1e-9, rms))
        m_pk = 20.0 * math.log10(max(1e-9, float(np.max(np.abs(seg)))))
        print(f"  {name:18s} {s0:5.1f}-{s1:5.1f}s  RMS={rms_db:6.2f} dBFS  Peak={m_pk:6.2f} dBFS")


def main() -> int:
    tr = build_track()
    audio_2n = render_seamless(tr)
    assert np.isfinite(audio_2n).all(), "Non-finite samples generated!"
    write_wav(WAV_OUT, audio_2n)
    encode_mp3(WAV_OUT, MP3_OUT)
    report(audio_2n)
    size_mb = os.path.getsize(MP3_OUT) / (1024 * 1024)
    print(f"Wrote {WAV_OUT} and {MP3_OUT} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
