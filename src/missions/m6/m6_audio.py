"""Mission 6 sound design: film stems, foley and the interactive-train bed.

Mission-owned audio (same contract as ``missions.m5.finale_audio``): this
module registers its lazy generators with the shared AudioManager when
``M6FilmAudio`` is created, and never imports the shared audio package at
module scope.  Every sound is synthesised deterministically with numpy; the
repo ships no recorded M6 takes.

``M6FilmAudio`` owns only its own channels.  It reads the current film shot
from ``core.cutscene_registry`` so scene changes drive the stem, and it is
compatible with the app's CutscenePlayer hooks
(``prepare/track/update/pause/resume/stop``).
"""
from functools import lru_cache
import io
import math
import wave

import numpy as np

RATE = 22050

STEMS = ("m6_wind_bed", "m6_heli_bed", "m6_train_idle", "m6_room_tone")
FOLEY = (
    "m6_rotor_away", "m6_jump", "m6_wind_gust", "m6_land",
    "m6_heli_away", "m6_boxcar_door", "m6_breath", "m6_paper",
    "m6_page_turn", "m6_snow_step", "m6_notebook_close", "m6_terminal_beep",
    "m6_radio_static", "m6_rifle_crack", "m6_train_depart", "m6_doors_close",
    "m6_tinnitus", "m6_report_far", "m6_body_thud",
    "m6_whiz", "m6_headshot", "m6_tink",
    "m6_door_creak", "m6_truck_arrive", "m6_tailgate",
    "m6_keyclick", "m6_switch_click", "m6_heli_land", "m6_heli_door",
    "m6_rifle_rack",
    "m6_barrel_boom", "m6_flare_pop", "m6_train_horn", "m6_steam_hiss",
    "m6_cover_hit", "m6_heavy_shot", "m6_marksman_crack", "m6_glass_pop",
)

# Scene -> looping stems.  Every film scene is listed; unlisted scenes (the
# title card) stay silent.
SCENE_STEMS = {
    "m6_insert_chase": ("m6_heli_bed", "m6_wind_bed"),
    "m6_insert_cabin": ("m6_heli_bed",),
    "m6_insert_valley": ("m6_heli_bed", "m6_wind_bed"),
    "m6_insert_jump": ("m6_heli_bed", "m6_wind_bed"),
    "m6_insert_ground": ("m6_wind_bed",),
    "m6_boxcar_wide": ("m6_room_tone",),
    "m6_boxcar_notebook": ("m6_room_tone",),
    "m6_boxcar_volkov": ("m6_room_tone",),
    "m6_boxcar_biribel": ("m6_room_tone",),
    "m6_boxcar_exit": ("m6_room_tone",),
    "m6_customs_return": ("m6_wind_bed",),
    "m6_customs_terminal": ("m6_room_tone",),
    "m6_radio_vasile": ("m6_room_tone",),
    "m6_radio_silence": ("m6_room_tone",),
    "m6_radio_maru": ("m6_room_tone",),
    "m6_cut_line": ("m6_room_tone", "m6_wind_bed"),
    "m6_helicopter": ("m6_wind_bed", "m6_heli_bed"),
}

_STEM_GAIN = {
    "m6_wind_bed": 0.55, "m6_heli_bed": 0.52,
    "m6_train_idle": 0.50, "m6_room_tone": 0.32,
}
_FOLEY_GAIN = {
    "m6_rotor_away": 0.7, "m6_jump": 0.65, "m6_wind_gust": 0.5,
    "m6_land": 0.8, "m6_heli_away": 0.7,
    "m6_boxcar_door": 0.7, "m6_breath": 0.4, "m6_paper": 0.55,
    "m6_page_turn": 0.5, "m6_snow_step": 0.5, "m6_notebook_close": 0.6,
    "m6_terminal_beep": 0.5, "m6_radio_static": 0.55,
    "m6_rifle_crack": 0.85, "m6_train_depart": 0.75, "m6_doors_close": 0.7,
    "m6_tinnitus": 0.32, "m6_report_far": 0.7, "m6_body_thud": 0.8,
    "m6_whiz": 0.5, "m6_headshot": 0.6, "m6_tink": 0.35,
    "m6_door_creak": 0.5, "m6_truck_arrive": 0.6, "m6_tailgate": 0.6,
    "m6_keyclick": 0.4, "m6_switch_click": 0.55,
    "m6_heli_land": 0.7, "m6_heli_door": 0.65, "m6_rifle_rack": 0.6,
    "m6_barrel_boom": 0.88, "m6_flare_pop": 0.65, "m6_train_horn": 0.62,
    "m6_steam_hiss": 0.48, "m6_cover_hit": 0.65, "m6_heavy_shot": 0.72,
    "m6_marksman_crack": 0.82, "m6_glass_pop": 0.55,
}


# ── tiny deterministic synth helpers ────────────────────────────────────────

def _mixlock():
    """GIL-free channel pause/resume (alt-tab deadlock); imported lazily, like the
    rest of the shared audio package."""
    from audio import mixlock
    return mixlock


def _t(n):
    return np.arange(n, dtype=np.float64) / RATE


def _noise(n, seed):
    return np.random.default_rng(seed).standard_normal(n)


def _lowpass(x, cutoff, poles=2):
    n = len(x)
    if n < 8:
        return x.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / RATE)
    resp = 1.0 / np.sqrt(1.0 + (freqs / max(1.0, cutoff)) ** (2 * poles))
    return np.fft.irfft(np.fft.rfft(x) * resp, n)


def _highpass(x, cutoff):
    return x - _lowpass(x, cutoff, 1)


def _env(n, attack=0.02, release=0.2, peak=1.0):
    t = _t(n)
    dur = max(1e-3, n / RATE)
    a = np.clip(t / max(1e-4, attack), 0.0, 1.0)
    r = np.clip((dur - t) / max(1e-4, release), 0.0, 1.0)
    return peak * a * r


def _fade_edges(x, edge=0.02):
    n = len(x)
    k = max(1, int(edge * RATE))
    if n > 2 * k:
        x[:k] *= np.linspace(0.0, 1.0, k)
        x[-k:] *= np.linspace(1.0, 0.0, k)
    return x


def _stereo(x, width=0.12, seed=1):
    d = int(0.011 * RATE)
    delayed = np.zeros_like(x)
    delayed[d:] = x[:-d]
    r = (1.0 - width) * x + width * delayed
    return np.column_stack((x, r))


def _mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def _wav(pcm):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        frames = np.rint(np.clip(pcm, -0.92, 0.92) * 32767).astype("<i2")
        w.writeframes(frames.tobytes())
    return out.getvalue()


# ── stems ───────────────────────────────────────────────────────────────────
@lru_cache(maxsize=8)
def stem_pcm(name):
    if name == "m6_wind_bed":
        dur = 6.0
        n = int(RATE * dur)
        t = _t(n)
        base = _lowpass(_noise(n, 11), 420.0, 2) * 0.55
        gust = 0.6 + 0.4 * np.sin(2 * math.pi * t / dur * 2 + 0.4)
        whistle = _highpass(_noise(n, 12), 900.0) * 0.05 * \
            (0.5 + 0.5 * np.sin(2 * math.pi * t / dur * 3 + 1.2))
        x = (base * gust + whistle) * _env(n, 0.8, 1.1)
        pcm = _stereo(x, 0.30, 11)
    elif name == "m6_heli_bed":
        dur = 3.0
        n = int(RATE * dur)
        t = _t(n)
        chop = 0.55 + 0.45 * np.sign(np.sin(2 * math.pi * 13.0 * t))
        body = _lowpass(_noise(n, 21), 300.0, 2) * chop * 0.8
        turbine = (np.sin(2 * math.pi * 118 * t) * 0.05
                   + np.sin(2 * math.pi * 236 * t) * 0.025)
        x = (body + turbine) * _env(n, 0.35, 0.55)
        pcm = _stereo(x, 0.22, 21)
    elif name == "m6_train_idle":
        dur = 4.0
        n = int(RATE * dur)
        t = _t(n)
        rumble = _lowpass(_noise(n, 31), 150.0, 3) * 1.4
        diesel = np.sin(2 * math.pi * 42.0 * t) * 0.10 * \
            (0.7 + 0.3 * np.sin(2 * math.pi * 0.7 * t))
        clank = np.zeros(n)
        rng = np.random.default_rng(31)
        for ms in (0.6, 2.4, 3.3):
            i = int(ms * RATE)
            seg = _lowpass(_noise(int(0.18 * RATE), int(ms * 10)), 1800.0) * \
                np.exp(-np.arange(int(0.18 * RATE)) / (0.035 * RATE))
            clank[i:i + len(seg)] += seg * 0.35
        x = (rumble + diesel + clank) * _env(n, 0.4, 0.6)
        pcm = _stereo(x, 0.16, 31)
    elif name == "m6_room_tone":
        dur = 4.0
        n = int(RATE * dur)
        t = _t(n)
        hum = np.sin(2 * math.pi * 50.0 * t) * 0.035 + \
            np.sin(2 * math.pi * 100.0 * t) * 0.018
        hiss = _highpass(_noise(n, 41), 2400.0) * 0.03
        x = (hum + hiss) * _env(n, 0.3, 0.4)
        pcm = _stereo(x, 0.10, 41)
    else:
        raise ValueError("Unknown M6 stem: " + name)
    pcm[0] = 0.0
    pcm[-1] = 0.0
    pcm.setflags(write=False)
    return pcm


# ── foley ───────────────────────────────────────────────────────────────────
def _crunch(seed, dur=0.22, amp=0.8):
    n = int(dur * RATE)
    x = _highpass(_noise(n, seed), 700.0) * 0.7
    x *= np.exp(-np.arange(n) / (dur * RATE * 0.30))
    return x * amp


@lru_cache(maxsize=32)
def foley_pcm(name):
    if name == "m6_rotor_away":
        n = int(2.2 * RATE); t = _t(n)
        chop = 0.45 + 0.55 * np.abs(np.sin(2 * math.pi * 11.0 * t))
        x = _lowpass(_noise(n, 51), 260.0) * chop * np.exp(-t * 1.1)
        x += np.sin(2 * math.pi * (92 - t * 12) * t) * 0.05 * np.exp(-t * 1.4)
    elif name == "m6_jump":
        n = int(0.6 * RATE); t = _t(n)
        whoosh = _highpass(_noise(n, 61), 500.0) * np.exp(-t * 5.0) * 0.8
        thump = np.sin(2 * math.pi * (70 - t * 30) * t) * np.exp(-t * 8.0) * 0.5
        x = whoosh + thump
    elif name == "m6_wind_gust":
        n = int(1.6 * RATE); t = _t(n)
        x = _lowpass(_noise(n, 71), 520.0) * np.exp(-((t - 0.7) ** 2) / 0.16) * 1.1
    elif name == "m6_land":
        n = int(0.5 * RATE); t = _t(n)
        thump = np.sin(2 * math.pi * (60 - t * 25) * t) * np.exp(-t * 9.0)
        x = _mix(thump * 0.9, _crunch(82, 0.18, 0.6))
    elif name == "m6_heli_away":
        n = int(2.6 * RATE); t = _t(n)
        chop = 0.5 + 0.5 * np.abs(np.sin(2 * math.pi * 10.0 * t))
        x = (_lowpass(_noise(n, 91), 220.0) * chop
             + np.sin(2 * math.pi * 80 * t) * 0.04) * np.exp(-t * 0.9)
    elif name == "m6_boxcar_door":
        n = int(0.9 * RATE); t = _t(n)
        slide = _lowpass(_noise(n, 101), 1200.0) * np.exp(-t * 1.8) * 0.5
        clang = np.sin(2 * math.pi * 180 * t) * np.exp(-t * 9.0) * 0.55
        x = slide + clang
    elif name == "m6_breath":
        n = int(0.7 * RATE); t = _t(n)
        x = _lowpass(_noise(n, 111), 900.0) * np.exp(-((t - 0.22) ** 2) / 0.02) * 0.7
    elif name == "m6_paper":
        n = int(0.35 * RATE); t = _t(n)
        x = _highpass(_noise(n, 121), 1500.0) * np.exp(-t * 8.0) * 0.5
    elif name == "m6_page_turn":
        n = int(0.5 * RATE); t = _t(n)
        x = _highpass(_noise(n, 131), 1100.0) * \
            (np.exp(-((t - 0.15) ** 2) / 0.01) + 0.6 * np.exp(-((t - 0.3) ** 2) / 0.012))
    elif name == "m6_snow_step":
        x = _crunch(141, 0.26, 0.7)
        n = len(x)
        x[:int(0.03 * RATE)] *= np.linspace(0.0, 1.0, int(0.03 * RATE))
    elif name == "m6_notebook_close":
        n = int(0.35 * RATE); t = _t(n)
        x = np.sin(2 * math.pi * 120 * t) * np.exp(-t * 14.0) * 0.6 + \
            _lowpass(_noise(n, 151), 800.0) * np.exp(-t * 16.0) * 0.4
    elif name == "m6_terminal_beep":
        n = int(0.5 * RATE); t = _t(n)
        x = np.zeros(n)
        for on, dur, f in ((0.02, 0.09, 980.0), (0.17, 0.07, 1320.0)):
            i = int(on * RATE); k = int(dur * RATE)
            seg = np.sin(2 * math.pi * f * _t(k)) * _env(k, 0.004, 0.03)
            x[i:i + k] += seg * 0.5
        x *= np.exp(-t * 2.0)
    elif name == "m6_radio_static":
        n = int(0.8 * RATE); t = _t(n)
        nz = _highpass(_noise(n, 161), 1200.0)
        gate = (np.sin(2 * math.pi * 7.0 * t) > -0.2).astype(np.float64)
        x = nz * (0.5 + 0.5 * gate) * np.exp(-t * 2.1) * 0.6
        x += np.sin(2 * math.pi * 1400 * t) * np.exp(-t * 30.0) * 0.2
    elif name == "m6_rifle_crack":
        n = int(0.5 * RATE); t = _t(n)
        x = _lowpass(_noise(n, 171), 5200.0) * np.exp(-t * 28.0) * 1.2
        x += np.sin(2 * math.pi * 90 * t) * np.exp(-t * 12.0) * 0.5
    elif name == "m6_train_depart":
        n = int(3.5 * RATE); t = _t(n)
        x = _lowpass(_noise(n, 181), 180.0, 3) * \
            (0.35 + 0.65 * np.clip(t / 1.6, 0.0, 1.0)) * np.exp(-t * 0.28) * 1.3
        x += np.sin(2 * math.pi * (38 + 3 * t) * t) * 0.06
    elif name == "m6_doors_close":
        n = int(1.2 * RATE); t = _t(n)
        hiss = _highpass(_noise(n, 191), 1600.0) * np.exp(-t * 2.6) * 0.4
        clunk = np.sin(2 * math.pi * 95 * t) * np.exp(-((t - 0.75) ** 2) / 0.004) * 0.7
        x = hiss + clunk
    elif name == "m6_tinnitus":
        # The ring after the round: two close high partials that beat, swelling
        # in fast and bleeding off over about a second and a half.
        n = int(1.8 * RATE); t = _t(n)
        ring = np.sin(2 * math.pi * 6100 * t) * 0.20             + np.sin(2 * math.pi * 6350 * t) * 0.12
        x = ring * np.clip(t / 0.05, 0.0, 1.0) * np.exp(-t * 1.5)
    elif name == "m6_report_far":
        # The rifle's report arriving late over the yard: dull, with a tail.
        n = int(1.8 * RATE); t = _t(n)
        body = _lowpass(_noise(n, 201), 1500.0) * np.exp(-t * 4.0)
        boom = np.sin(2 * math.pi * (68 - t * 10) * t) * np.exp(-t * 5.0) * 0.5
        x = body + boom
        for delay, gain in ((0.23, 0.42), (0.51, 0.24), (0.86, 0.12)):
            k = int(delay * RATE)
            x[k:] += x[:-k] * gain
    elif name == "m6_body_thud":
        n = int(0.55 * RATE); t = _t(n)
        thump = np.sin(2 * math.pi * (58 - t * 26) * t) * np.exp(-t * 11.0) * 0.8
        x = _mix(thump, _crunch(211, 0.22, 0.45))
    elif name == "m6_whiz":
        # A round passing close: a fast rising-then-falling whistle with a snap.
        n = int(0.28 * RATE); t = _t(n)
        f = 3400 - 2200 * np.clip(t / 0.22, 0.0, 1.0)
        x = np.sin(2 * math.pi * np.cumsum(f) / RATE) * 0.30 * np.exp(-t * 11.0)
        x += _highpass(_noise(n, 221), 2200.0) * np.exp(-t * 26.0) * 0.5
    elif name == "m6_headshot":
        # A short bright tick for a head hit.
        n = int(0.20 * RATE); t = _t(n)
        x = np.sin(2 * math.pi * 1760 * t) * np.exp(-t * 28.0) * 0.5
        x += np.sin(2 * math.pi * 2640 * t) * np.exp(-t * 36.0) * 0.3
    elif name == "m6_tink":
        # A brass casing on concrete.
        n = int(0.22 * RATE); t = _t(n)
        x = (np.sin(2 * math.pi * 4300 * t) * 0.35
             + np.sin(2 * math.pi * 5750 * t) * 0.22) * np.exp(-t * 34.0)
    elif name == "m6_door_creak":
        # A station door: the latch, a dry hinge sweep, the bar hitting stop.
        n = int(0.9 * RATE); t = _t(n)
        latch = _highpass(_noise(n, 211), 2200.0) * np.exp(-t * 60.0) * 0.6
        f = 380 + 260 * np.sin(math.pi * np.clip(t / 0.55, 0.0, 1.0))
        creak = (np.sign(np.sin(2 * math.pi * np.cumsum(f) / RATE)) * 0.12
                 * np.exp(-((t - 0.30) ** 2) / 0.03))
        stop = np.sin(2 * math.pi * 140 * t) * np.exp(-((t - 0.62) ** 2) / 0.002) * 0.5
        x = latch + _lowpass(creak, 1800.0) + stop
    elif name == "m6_truck_arrive":
        # A diesel coming up out of the yard: engine swells in, gears down,
        # air brakes hiss as it parks.
        n = int(3.6 * RATE); t = _t(n)
        rpm = 34 + 10 * np.clip(1.0 - t / 3.2, 0.0, 1.0)
        ph = 2 * math.pi * np.cumsum(rpm) / RATE
        engine = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * 0.35
        engine += _lowpass(_noise(n, 221), 300.0) * 0.5
        engine *= np.clip(t / 1.6, 0.0, 1.0) ** 1.5
        brake = (_highpass(_noise(n, 223), 2500.0)
                 * np.exp(-np.maximum(t - 3.15, 0.0) * 4.0) * (t > 3.15) * 0.45)
        x = engine + brake
    elif name == "m6_keyclick":
        # A terminal key: plastic down-click, a quieter release.
        n = int(0.12 * RATE); t = _t(n)
        down = _highpass(_noise(n, 241), 1800.0) * np.exp(-t * 90.0) * 0.7
        ping = np.sin(2 * math.pi * 2400 * t) * np.exp(-t * 120.0) * 0.18
        up = (_highpass(_noise(n, 243), 2400.0)
              * np.exp(-np.maximum(t - 0.045, 0.0) * 140.0)
              * (t > 0.045) * 0.25)
        x = down + ping + up
    elif name == "m6_switch_click":
        # A toggle: hard click, then the smaller latch of the contact.
        n = int(0.28 * RATE); t = _t(n)
        a = (np.sin(2 * math.pi * 1750 * t)
             + 0.5 * np.sin(2 * math.pi * 2900 * t)) * np.exp(-t * 80.0) * 0.6
        b = (np.sin(2 * math.pi * 1200 * t)
             + 0.4 * np.sin(2 * math.pi * 2100 * t))
        b = b * np.exp(-np.maximum(t - 0.10, 0.0) * 70.0) * (t > 0.10) * 0.45
        x = a + b + _highpass(_noise(n, 245), 2600.0) * np.exp(-t * 55.0) * 0.2
    elif name == "m6_heli_land":
        # Rotor wash closing on the camera: chop swelling out of the wind.
        n = int(3.4 * RATE); t = _t(n)
        chop = 0.35 + 0.65 * np.abs(np.sin(2 * math.pi * (8.0 + 3.0 * t) * t))
        body = _lowpass(_noise(n, 251), 340.0) * chop
        body += np.sin(2 * math.pi * (58 + 8 * t) * t) * 0.10
        env = np.clip(t / 2.8, 0.0, 1.0) ** 1.6
        x = body * env
    elif name == "m6_heli_door":
        # The cabin door: rail hiss, then the leaf slamming into its stop.
        n = int(1.1 * RATE); t = _t(n)
        rail = _highpass(_noise(n, 261), 1400.0) * np.exp(-t * 2.2) * 0.35
        slam = (np.sin(2 * math.pi * 78 * t)
                + 0.5 * np.sin(2 * math.pi * 150 * t))
        slam = slam * np.exp(-np.maximum(t - 0.62, 0.0) * 22.0) * (t > 0.62) * 0.8
        latch = (_highpass(_noise(n, 263), 2600.0)
                 * np.exp(-np.maximum(t - 0.68, 0.0) * 90.0)
                 * (t > 0.68) * 0.35)
        x = rail + slam + latch
    elif name == "m6_rifle_rack":
        # The charging handle: steel back on its spring, then home.
        n = int(0.35 * RATE); t = _t(n)
        back = (_highpass(_noise(n, 271), 2200.0)
                * np.exp(-t * 60.0) * 0.6)
        home = (_highpass(_noise(n, 273), 1600.0)
                * np.exp(-np.maximum(t - 0.16, 0.0) * 70.0) * (t > 0.16) * 0.8)
        ring = (np.sin(2 * math.pi * 2350 * t) * 0.18
                * np.exp(-np.maximum(t - 0.16, 0.0) * 40.0) * (t > 0.16))
        x = back + home + ring
    elif name == "m6_tailgate":
        # Pins pulled, the gate swings down and bangs on its chains.
        n = int(0.8 * RATE); t = _t(n)
        pins = _highpass(_noise(n, 231), 2600.0) * np.exp(-t * 40.0) * 0.4
        bang = (np.sin(2 * math.pi * 120 * t) + 0.5 * np.sin(2 * math.pi * 330 * t))             * np.exp(-np.maximum(t - 0.32, 0.0) * 14.0) * (t > 0.32) * 0.7
        chain = _highpass(_noise(n, 233), 3200.0) * np.exp(-np.maximum(t - 0.34, 0.0) * 9.0)             * (t > 0.34) * 0.25
        x = pins + bang + chain
    elif name == "m6_barrel_boom":
        # Fuel drum detonation: sub-bass punch, metallic rupture, roaring flame tail.
        n = int(1.95 * RATE); t = _t(n)
        sub = np.sin(2 * math.pi * (82.0 - 44.0 * np.clip(t / 0.35, 0.0, 1.0)) * t) \
            * np.exp(-t * 5.2) * 1.15
        crack = _lowpass(_noise(n, 281), 3600.0) * np.exp(-t * 16.0) * 0.95
        roar = _lowpass(_noise(n, 283), 680.0) * np.exp(-t * 2.0) * 0.85
        shrap = _highpass(_noise(n, 285), 2400.0) \
            * np.exp(-np.maximum(t - 0.08, 0.0) * 7.5) * (t > 0.08) * 0.28
        x = sub + crack + roar + shrap
    elif name == "m6_flare_pop":
        # Signal pistol thump + whistling climb + airy magnesium crackle.
        n = int(1.45 * RATE); t = _t(n)
        thump = np.sin(2 * math.pi * (135.0 - 65.0 * np.clip(t / 0.14, 0.0, 1.0)) * t) \
            * np.exp(-t * 18.0) * 0.85
        whistle = np.sin(2 * math.pi * (780.0 + 420.0 * np.clip(t / 0.55, 0.0, 1.0)) * t) \
            * 0.14 * np.exp(-t * 3.8)
        sizzle = _highpass(_noise(n, 291), 1900.0) \
            * np.clip(t / 0.18, 0.0, 1.0) * np.exp(-t * 1.7) * 0.38
        x = thump + whistle + sizzle
    elif name == "m6_train_horn":
        # Distant Eastern-bloc diesel horn: cold minor-third chord with yard echo.
        n = int(2.6 * RATE); t = _t(n)
        env = np.clip(t / 0.16, 0.0, 1.0) * np.clip((1.65 - t) / 0.45, 0.0, 1.0)
        env = np.maximum(env, 0.0)
        f1, f2 = 212.0, 252.0
        horn = (np.sin(2 * math.pi * f1 * t) + 0.45 * np.sin(2 * math.pi * 2 * f1 * t)
                + 0.22 * np.sin(2 * math.pi * 3 * f1 * t)
                + 0.85 * np.sin(2 * math.pi * f2 * t)
                + 0.35 * np.sin(2 * math.pi * 2 * f2 * t)) * 0.24 * env
        horn = _lowpass(horn, 1300.0, 2)
        x = horn.copy()
        for delay, gain in ((0.32, 0.35), (0.68, 0.18)):
            k = int(delay * RATE)
            x[k:] += horn[:-k] * gain
    elif name == "m6_steam_hiss":
        # Pressurized carriage brake/steam vent release.
        n = int(1.65 * RATE); t = _t(n)
        hiss = _highpass(_noise(n, 301), 1100.0) \
            * np.clip(t / 0.09, 0.0, 1.0) * np.exp(-t * 1.85) * 0.65
        body = _lowpass(_noise(n, 303), 900.0) \
            * np.clip(t / 0.05, 0.0, 1.0) * np.exp(-t * 2.4) * 0.35
        x = hiss + body
    elif name == "m6_cover_hit":
        # Round slamming into the timber/sandbag cover right in front of Biribel.
        n = int(0.32 * RATE); t = _t(n)
        thud = np.sin(2 * math.pi * (140.0 - 75.0 * np.clip(t / 0.08, 0.0, 1.0)) * t) \
            * np.exp(-t * 24.0) * 0.90
        splint = _highpass(_noise(n, 311), 1400.0) * np.exp(-t * 32.0) * 0.72
        x = thud + splint
    elif name == "m6_heavy_shot":
        # Deep heavy-calibre Guard burst report.
        n = int(0.58 * RATE); t = _t(n)
        punch = np.sin(2 * math.pi * (78.0 - 24.0 * np.clip(t / 0.14, 0.0, 1.0)) * t) \
            * np.exp(-t * 10.5) * 0.95
        bark = _lowpass(_noise(n, 321), 2800.0) * np.exp(-t * 18.0) * 1.05
        x = punch + bark
    elif name == "m6_marksman_crack":
        # High-velocity supersonic whip-crack + cold yard tail.
        n = int(0.75 * RATE); t = _t(n)
        whip = _highpass(_noise(n, 331), 1600.0) * np.exp(-t * 42.0) * 1.10
        body = _lowpass(_noise(n, 333), 2400.0) * np.exp(-t * 9.5) * 0.75
        x = whip + body
    elif name == "m6_glass_pop":
        # Shattering sodium lamp / truck headlight glass + brief arc zap.
        n = int(0.48 * RATE); t = _t(n)
        pop = _lowpass(_noise(n, 341), 1600.0) * np.exp(-t * 48.0) * 0.65
        shards = _highpass(_noise(n, 343), 3000.0) * np.exp(-t * 13.0) * 0.68
        buzz = np.sin(2 * math.pi * 180.0 * t) * np.exp(-t * 19.0) * 0.22
        x = pop + shards + buzz
    else:
        raise ValueError("Unknown M6 foley: " + name)

    x = np.asarray(x, dtype=np.float64)
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if peak > 0.85:
        x = x * (0.85 / peak)
    x = _fade_edges(x, 0.006)
    x = np.column_stack((x, x))
    x[0] = 0.0
    x[-1] = 0.0
    x.setflags(write=False)
    return x


GENERATORS = [(name, lambda name=name: _wav(stem_pcm(name))) for name in STEMS]
GENERATORS += [(name, lambda name=name: _wav(foley_pcm(name))) for name in FOLEY]


def scene_stems(scene):
    return SCENE_STEMS.get(str(scene or ""), ())


def _current_scene():
    try:
        from core.cutscene_registry import current_shot
        shot = current_shot() or {}
        return str(shot.get("scene") or "")
    except Exception:
        return ""


class M6FilmAudio:
    """Own only this film's channels; never touch unrelated music or VO."""

    def __init__(self, manager):
        self.manager = manager
        manager.register_lazy_generators(GENERATORS)
        self.channels = {}
        self.foley_channels = []
        self.scene = None
        self.closed = False
        self.paused = False

    def prepare(self):
        for name in STEMS + FOLEY:
            self.manager.get_sound(name)

    def track(self, channel):
        if channel is not None:
            self.foley_channels.append((channel, channel.get_sound()))

    def _stop_stems(self):
        for ch in self.channels.values():
            try:
                ch.stop()
            except Exception:
                pass
        self.channels.clear()

    def _start_scene(self, scene):
        self._stop_stems()
        for name in scene_stems(scene):
            sound = self.manager.get_sound(name)
            if sound is None:
                continue
            sound.set_volume(1.0)
            try:
                ch = sound.play(loops=-1)
            except Exception:
                ch = None
            if ch is not None:
                self.channels[name] = ch
        self.scene = scene

    def update(self, elapsed_ms):
        if self.closed or self.paused:
            return
        self.foley_channels = [(c, s) for c, s in self.foley_channels
                               if c.get_busy() and c.get_sound() is s]
        scene = _current_scene()
        if scene != self.scene:
            self._start_scene(scene)
        master = float(getattr(self.manager, "master_volume", 0.8))
        sfx = float(getattr(self.manager, "sfx_volume", 1.0))
        trim_fn = getattr(self.manager, "_sfx_asset_trim", None)
        for name, ch in self.channels.items():
            trim = trim_fn(name) if trim_fn is not None else 1.0
            ch.set_volume(max(0.0, min(1.0, master * sfx * trim * _STEM_GAIN.get(name, 0.4))))

    def pause(self):
        self.paused = True
        for ch in list(self.channels.values()) + [c for c, s in self.foley_channels
                                                   if c.get_sound() is s]:
            if ch.get_busy():
                _mixlock().pause(ch.id)

    def resume(self):
        self.paused = False
        for ch in list(self.channels.values()) + [c for c, s in self.foley_channels
                                                   if c.get_sound() is s]:
            _mixlock().resume(ch.id)

    def stop(self):
        if self.closed:
            return
        self.closed = True
        for ch in list(self.channels.values()) + [c for c, s in self.foley_channels
                                                   if c.get_sound() is s]:
            try:
                ch.stop()
            except Exception:
                pass
        self.channels.clear()
        self.foley_channels.clear()


class M6TrainAudio:
    """Interactive train scene: two loops plus shared weapon/foley one-shots.

    Same silent-safe contract as the film audio - every call is a no-op when
    the mixer has no device, and the scene owns only the channels it starts.
    """

    _LOOPS = (("m6_train_idle", 0.26), ("m6_wind_bed", 0.30))

    # Every one-shot the train scene or the yard fight can fire.  They are
    # synthesised on first use (numpy), so a name that is not warmed before
    # the fight pops the frame it first plays - the truck arriving (16 ms),
    # the train departing (8 ms), a round whizzing past (7 ms).
    WARM = ("gunshot", "gunshot_rifle", "gunshot_suppressed",
            "bullet_impact", "bullet_impact_enemy", "empty_click",
            "reload", "m6_rifle_crack", "m6_breath", "m6_tink", "m6_whiz",
            "m6_headshot", "m6_body_thud", "m6_truck_arrive", "m6_tailgate",
            "m6_door_creak", "m6_tinnitus", "m6_report_far", "m6_doors_close",
            "m6_train_depart", "m6_train_idle", "m6_wind_bed", "m6_heli_bed",
            "m6_barrel_boom", "m6_flare_pop", "m6_train_horn", "m6_steam_hiss",
            "m6_cover_hit", "m6_heavy_shot", "m6_marksman_crack", "m6_glass_pop",
            "sniper_crack", "m8_cloth_1", "m8_bolt_cycle", "m6_rifle_rack",
            "footstep_snow_1", "footstep_snow_2", "footstep_snow_3",
            "footstep_gravel_1", "footstep_gravel_2", "footstep_gravel_3",
            "footstep_wood_1", "footstep_wood_2", "footstep_wood_3")

    def __init__(self, manager):
        self.manager = manager
        manager.register_lazy_generators(GENERATORS)
        self.loops = {}
        self.one_shots = []
        self.paused = False
        self.closed = False

    def warm(self):
        """Synthesise every sound this scene can play (called from the
        scene's load-time warm-up, never during the fight)."""
        # the ending film cuts in on a live frame: its sounds load here too
        for name in dict.fromkeys(self.WARM + STEMS + FOLEY):
            try:
                self.manager.get_sound(name)
            except Exception:
                pass

    def start(self):
        if self.closed:
            return
        for name, gain in self._LOOPS:
            sound = self.manager.get_sound(name)
            if sound is None:
                continue
            try:
                ch = sound.play(loops=-1)
            except Exception:
                ch = None
            if ch is not None:
                self._apply_loop_gain(name, gain)
                self.loops[name] = ch

    def loop(self, name, gain):
        """Keep loop ``name`` running at ``gain``; cheap enough per frame."""
        if self.closed or self.paused:
            return
        ch = self.loops.get(name)
        sound = self.manager.get_sound(name)
        if sound is None:
            return
        if ch is None or not ch.get_busy() or ch.get_sound() is not sound:
            try:
                ch = sound.play(loops=-1)
            except Exception:
                ch = None
            if ch is None:
                self.loops.pop(name, None)
                return
            self.loops[name] = ch
        self._apply_loop_gain(name, gain)

    def end_loop(self, name):
        ch = self.loops.pop(name, None)
        if ch is not None:
            try:
                ch.stop()
            except Exception:
                pass

    def _apply_loop_gain(self, name, gain):
        ch = self.loops.get(name)
        if ch is None:
            return
        master = float(getattr(self.manager, "master_volume", 0.8))
        sfx = float(getattr(self.manager, "sfx_volume", 1.0))
        trim_fn = getattr(self.manager, "_sfx_asset_trim", None)
        trim = trim_fn(name) if trim_fn is not None else 1.0
        try:
            ch.set_volume(max(0.0, min(1.0, master * sfx * trim * gain)))
        except Exception:
            pass

    def _one(self, name, volume):
        try:
            ch = self.manager.play(name, volume=volume)
        except Exception:
            return
        if ch is not None:
            self.one_shots.append((ch, ch.get_sound()))
        if len(self.one_shots) > 24:
            self.one_shots = [(c, s) for c, s in self.one_shots
                              if c.get_busy() and c.get_sound() is s]

    def shot(self, suppressed=True):
        if suppressed:
            self._one("gunshot_suppressed", 0.58)
        else:
            self._one("gunshot_rifle", 0.78)

    def guard_shot(self):
        self._one("m6_rifle_crack", 0.42)

    def heavy_shot(self):
        self._one("m6_heavy_shot", 0.52)

    def marksman_crack(self):
        self._one("m6_marksman_crack", 0.60)

    def barrel_boom(self):
        self._one("m6_barrel_boom", 0.88)

    def flare_pop(self):
        self._one("m6_flare_pop", 0.62)

    def train_horn(self):
        self._one("m6_train_horn", 0.64)

    def steam_hiss(self):
        self._one("m6_steam_hiss", 0.48)

    def cover_hit(self):
        self._one("m6_cover_hit", 0.65)

    def glass_pop(self):
        self._one("m6_glass_pop", 0.54)

    def impact(self, on_enemy=False):
        self._one("bullet_impact_enemy" if on_enemy else "bullet_impact",
                  0.5 if on_enemy else 0.32)

    def dry(self):
        self._one("empty_click", 0.5)

    def reload(self):
        self._one("reload", 0.55)

    def crack(self):
        self._one("m6_rifle_crack", 0.95)

    def sniper_crack(self):
        self._one("sniper_crack", 0.95)

    def cloth(self):
        self._one("m8_cloth_1", 0.55)

    def bolt_cycle(self):
        self._one("m8_bolt_cycle", 0.78)

    def rifle_rack(self):
        self._one("m6_rifle_rack", 0.72)

    def duck_for_shot(self):
        self._apply_loop_gain("m6_train_idle", 0.05)
        self._apply_loop_gain("m6_wind_bed", 0.36)

    def restore_depart_bed(self):
        self._apply_loop_gain("m6_train_idle", 0.22)
        self._apply_loop_gain("m6_wind_bed", 0.30)

    def doors(self):
        self._one("m6_doors_close", 0.7)

    def depart(self):
        self._one("m6_train_depart", 0.85)

    def door_creak(self):
        self._one("m6_door_creak", 0.5)

    def truck_arrive(self):
        self._one("m6_truck_arrive", 0.55)

    def tailgate(self):
        self._one("m6_tailgate", 0.5)

    def breath(self):
        self._one("m6_breath", 0.5)

    def whiz(self):
        self._one("m6_whiz", 0.4)

    def headshot(self):
        self._one("m6_headshot", 0.5)

    def tink(self):
        self._one("m6_tink", 0.28)

    def tinnitus(self):
        self._one("m6_tinnitus", 0.55)

    def report(self):
        self._one("m6_report_far", 0.7)

    def thud(self):
        self._one("m6_body_thud", 0.7)

    def step(self, material="snow", volume=0.28):
        if self.closed:
            return
        try:
            play_fs = getattr(self.manager, "play_footstep", None)
            if play_fs is not None:
                ch = play_fs(material, volume=volume)
                if ch is not None:
                    self.one_shots.append((ch, ch.get_sound()))
            else:
                self._one("m6_snow_step", volume)
        except Exception:
            pass
        if len(self.one_shots) > 24:
            self.one_shots = [(c, s) for c, s in self.one_shots
                              if c.get_busy() and c.get_sound() is s]

    def pause(self):
        if self.paused or self.closed:
            return
        self.paused = True
        for ch in list(self.loops.values()):
            try:
                _mixlock().pause(ch.id)
            except Exception:
                pass

    def resume(self):
        if not self.paused or self.closed:
            return
        self.paused = False
        for ch in list(self.loops.values()):
            try:
                _mixlock().resume(ch.id)
            except Exception:
                pass

    def stop(self):
        if self.closed:
            return
        self.closed = True
        for ch in list(self.loops.values()):
            try:
                ch.stop()
            except Exception:
                pass
        for ch, _s in self.one_shots:
            try:
                ch.stop()
            except Exception:
                pass
        self.loops.clear()
        self.one_shots.clear()
