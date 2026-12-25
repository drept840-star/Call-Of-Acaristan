"""Compose the Mission 8 Revenge score (assets/music/m8/rev_*.ogg) and layer its one-shots.

    python tools/m8_revenge_score.py [name ... | sfx | siren]

Everything is "Old Friends" (OST track 11) turned violent: its guitar riff and its
showdown tune, on distorted bass, low brass and choir.  The drums are the road's own
steel: the crash, hull and explosion recordings in assets/sfx.  Loops wrap their own
tail, so the seam is silent; ``rev_trigger`` is a one-way build as long as the kill's wait.
``sfx`` stacks recordings already in assets/sfx into the sounds that used to be synthesised.
Requires numpy, scipy and ffmpeg.
"""
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from ost import album as A  # noqa: E402
from ost import synth as S  # noqa: E402

SR = S.SR
TAIL = 5.0
_SFX = {}


def real(name, dur=None, semis=0.0, fc=None):
    """A recording from assets/sfx as an instrument."""
    key = (name, dur, semis, fc)
    if key not in _SFX:
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(ROOT / "assets/sfx" / (name + ".ogg")),
                                       "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"])
        x = np.frombuffer(raw, "<f4").astype(float)
        if semis:
            at = np.arange(0, len(x) - 1, 2 ** (semis / 12))
            x = np.interp(at, np.arange(len(x)), x)
        if fc:
            x = S.lp(x, fc)
        if dur:
            x = S.fade(x[:int(dur * SR)], 0, dur * 0.5)
        _SFX[key] = S.norm(x)
    return _SFX[key]


class Score(S.Track):
    """A Track whose drums have a bus of their own, so everything else can step back for them."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.hits = np.zeros((2, self.n))

    def beat(self, sig, t, gain=1.0, pan=0.0, verb=0.25, human=0.0):
        rest, self.dry = self.dry, self.hits
        self.add(sig, t, gain, pan, verb, human)
        self.dry = rest

    def groove(self, bar, bars, parts):
        rest, self.dry = self.dry, self.hits
        A.groove(self, bar, bars, parts)
        self.dry = rest


def slam(v):
    return real("m8_barrel_boom", 1.1, -3, 3500)


def plate(v):
    return real(("m8_hull_1", "m8_hull_2", "m8_hull_3")[v % 3], 0.35, -4)


def crack(v):
    """Snare with a door being kicked in under it."""
    k = real("m8_door_kick", 0.28, 2)
    s = S.ind_snare(v % 8)
    s = s if s.ndim == 1 else s.mean(0)
    out = np.zeros(max(len(k), len(s)))
    out[:len(s)] += s
    out[:len(k)] += 0.55 * k
    return S.norm(out)


def kick(v):
    return np.tanh(2.2 * S.kick(v))


def grind(f, dur):
    return np.tanh(2.6 * S.reese(f, dur, 1100.0))


def chug(f, dur):
    return S.power(f, dur, True)


def ring(f, dur):
    return S.power(f, dur, False)


def low_brass(f, dur):
    y = S.brass(f, dur, bright=3200.0, a=0.02, r=0.15) + 0.7 * S.brass(f / 2, dur, bright=2400.0, a=0.02, r=0.15)
    return S.norm(np.tanh(1.8 * y))


def slide(f0, f1, dur, seed, bright=4200.0):
    """Bowed at the bridge, leaning from one pitch into the next."""
    n = int(dur * SR)
    rng = np.random.default_rng(seed)
    u = np.linspace(0, 1, n)
    f = f0 * (f1 / f0) ** (u * u * (3 - 2 * u))
    y = sum(S.saw(f * d, n, rng.uniform()) for d in (0.992, 1.0, 1.007))
    y = S.bp(y, 250, bright) + 0.35 * S.bp(S.noise(n, rng), 1200, 4800)
    return S.norm(y * (0.6 + 0.4 * np.sin(2 * np.pi * 11.0 * u * dur))) * S.env(n, dur * 0.35, 0, 1, dur * 0.25)


def sixteenths(T, bar, bars, root, pattern, gain, inst=chug, pan=0.0, prog=None):
    r = S.midi(root)
    for b in range(bars):
        off = prog[b % len(prog)] if prog else 0
        for k, ch in enumerate(pattern):
            if ch != ".":
                T.add(inst(S.hz(r + off), T.dur(0.22)), T.t(bar + b, k * 0.25), gain * (1.0 if ch == "X" else 0.68), pan, 0.06, 0.002)


def roll(T, bar, beats, gain, drum=None):
    """A sixteenth roll into the next bar line."""
    n = int(beats * 4)
    for k in range(n):
        T.beat((drum or crack)(k), T.t(bar, T.beats - beats + k * 0.25), gain * (0.35 + 0.65 * k / n), 0, 0.25)


def riff(T, bar, bars, root, gain, inst=grind):
    for k in range(0, bars, 2):
        A.motif(T, inst, A.RIFF, root, bar + k, gain=gain, verb=0.06, legato=0.92, human=0.002)


# ---------------------------------------------------------------- the pieces

def ambush():
    """The lights come on.  144 to the minute, one note, and it does not let go."""
    T = Score(32, 144, seed=1201, verb_s=2.0, damp=3600, tail=TAIL)
    step = [0, 0, 1, 0, 0, 0, -4, 1]                       # Phrygian: always leaning on the semitone
    T.beat(slam(0), 0, 0.95, 0, 0.6)
    T.add(S.braam(S.hz("A1"), 3.2), 0, 0.55, 0, 0.4)
    sixteenths(T, 0, 32, "A1", "X.xxX.xxX.xxX.xx", 0.30, grind, prog=step)
    for b in range(0, 32, 8):
        for i, (n0, n1) in enumerate((("E5", "F5"), ("Bb4", "A4"))):
            T.add(slide(S.hz(n0), S.hz(n1), T.dur(30), 40 + b + i), T.t(b), 0.13, -0.5 + i, 0.35)
    T.groove(0, 32, [(A.low_taiko, [0, (0.75, 0.7), 1.5, (2.5, 0.8), 3, (3.5, 0.7)], 0.50, 0, 0.25),
                        (A.high_taiko, [(1, 0.8), 2.25, (3.25, 0.6)], 0.26, 0.35, 0.25),
                        (plate, [(1.75, 0.8), 3.75], 0.24, -0.45, 0.25),
                        (S.hat, [(k * 0.25, 1.0 if k % 4 == 2 else 0.45) for k in range(16)], 0.05, 0.4, 0.05)])
    for b in range(32):
        if b % 8 == 7:
            roll(T, b, 2, 0.36)
    for bar in (8, 24):
        T.groove(bar, 7, [(kick, [0, 0.75, 1.5, 2.5], 0.52, 0, 0.04), (crack, [1, 3], 0.42, 0, 0.2)])
        sixteenths(T, bar, 8, "A2", "X..X..X.X..X..X.", 0.20, chug, prog=step)
        A.motif(T, low_brass, A.SHOWDOWN, "A2", bar, gain=0.40, verb=0.3)
        A.motif(T, low_brass, A.SHOWDOWN, "A3", bar + 4, gain=0.40, verb=0.3)
    for b in range(16, 24):                                 # the drums alone, and brass falling on the off-beats
        T.groove(b, 1, [(kick, [0, 1, 2, 3], 0.46, 0, 0.04), (plate, [0.5, 1.25, 2.75], 0.3, 0.3, 0.3)])
        for beat in ((0, 1.5, 3) if b % 2 == 0 else (0.5, 2)):
            for n in ("A2", "Eb3", "Bb3"):
                T.add(S.brass(S.hz(n), T.dur(0.4), bright=3000.0, a=0.01, r=0.1), T.t(b, beat), 0.17, 0, 0.35)
    for b in (8, 16, 24):
        T.beat(slam(b), T.t(b), 0.75, 0, 0.5)
    for b in (15, 23, 31):
        T.add(S.riser(T.dur(8)), T.t(b - 1), 0.26, 0, 0.2)
    return T


def hunted():
    """Power out: a pulse, torches, and strings that will not settle on a note."""
    T = Score(16, 84, seed=1202, verb_s=4.2, damp=3000, tail=TAIL, target_db=-17.0)
    T.beat(slam(0), 0, 0.55, 0, 0.9)
    for b in range(16):
        for beat, g in ((0, 1.0), (0.42, 0.62), (2, 0.9), (2.42, 0.55)):
            T.beat(S.sub_kick(b % 4), T.t(b, beat), 0.62 * g, 0, 0.12)
        sixteenths(T, b, 1, "A1", "x.x.x.x.x.x.x.xx" if b % 4 == 3 else "x.x.x.x.x.x.x.x.", 0.13 + 0.006 * b, S.pulse)
        for k in range(8):
            T.beat(S.rim(k), T.t(b, k * 0.5 + (0.25 if k == 5 else 0)), 0.05 + 0.03 * (k % 3 == 0), 0.7 if k % 2 else -0.7, 0.4, 0.004)
    for i, (bar, n0, n1, pan) in enumerate(((0, "E4", "F4", -0.6), (2, "Bb4", "A4", 0.6), (4, "F4", "E4", -0.3), (6, "D#5", "E5", 0.5),
                                            (8, "Bb3", "B3", -0.6), (9, "F5", "E5", 0.6), (11, "A4", "Bb4", -0.4), (13, "D#5", "F5", 0.3))):
        T.add(slide(S.hz(n0), S.hz(n1), T.dur(11), 80 + i), T.t(bar), 0.24, pan, 0.6)
    for bar, beat, name, semis, pan in ((3, 1.5, "m8_creak", -5, -0.7), (6, 3, "m8_hull_2", -9, 0.7), (9, 0.5, "m8_creak", -9, 0.6),
                                        (12, 2, "m8_hull_1", -7, -0.6), (14, 3, "m6_boxcar_door", -6, 0.2)):
        T.beat(real(name, 1.8, semis, 2600), T.t(bar, beat), 0.32, pan, 0.8)
    for b in (4, 8, 12):
        T.add(S.braam(S.hz("A1"), 2.6), T.t(b), 0.24, 0, 0.6)
    T.add(S.riser(T.dur(8)), T.t(14), 0.30, 0, 0.4)
    return T


def tractor():
    """The Old Friends riff with an engine in it: every man walks when it walks."""
    T = Score(32, 126, seed=1203, verb_s=1.9, damp=3600, tail=TAIL)
    T.beat(slam(0), 0, 0.95, 0, 0.5)
    T.add(S.braam(S.hz("A1"), 3.0), 0, 0.5, 0, 0.4)
    riff(T, 0, 32, "A1", 0.52)
    for bar in (0, 8, 24):
        riff(T, bar, 8, "A2", 0.24, chug)
    T.groove(0, 32, [(kick, [0, (0.75, 0.8), 2, (2.5, 0.8)], 0.56, 0, 0.04), (crack, [1, 3], 0.46, 0, 0.22),
                        (A.low_taiko, [0, 1.5, 2, 3.5], 0.38, 0, 0.25), (plate, [0.5, (1.75, 0.6), 2.5, 3.75], 0.24, 0.4, 0.2),
                        (S.hat, [(k * 0.5, 1.0 if k % 2 else 0.6) for k in range(8)], 0.07, -0.35, 0.05)])
    for bar in (8, 24):
        A.motif(T, low_brass, A.SHOWDOWN + A.SHOWDOWN, "A3", bar, gain=0.42, verb=0.28)
        A.pads(T, S.choir, A.DUST_A, bar, 0.26, base=48, verb=0.35, a=0.05, r=0.4)
        A.stabs(T, ring, A.DUST_A, bar, [(0, 1.2), (2.5, 1.2)], 0.16, base=40)
    A.motif(T, S.fiddle, A.SHOWDOWN + A.SHOWDOWN, "A4", 24, gain=0.22, pan=0.25, verb=0.3)
    for b in range(16, 24):                                 # his theme goes under and the strings saw at it
        sixteenths(T, b, 1, ("A4", "Bb4", "A4", "G#4")[b // 2 % 4], "XxxXxxXxXxxXxxXx", 0.17, lambda f, d: S.strings(f, d, a=0.01, r=0.06), 0.3)
        T.add(low_brass(S.hz(("A2", "F2", "D2", "E2")[(b - 16) // 2]), T.dur(3.5)), T.t(b), 0.36, 0, 0.35)
    for b in (8, 16, 24):
        T.beat(slam(b), T.t(b), 0.8, 0, 0.45)
    for b in (7, 15, 23, 31):
        roll(T, b, 2, 0.4)
        T.add(S.riser(T.dur(4)), T.t(b), 0.22, 0, 0.2)
    return T


def stand():
    """Up a tone, twenty beats faster, and all of them at once."""
    T = Score(48, 164, seed=1204, verb_s=2.0, damp=4000, tail=TAIL, target_db=-13.0)
    T.beat(slam(0), 0, 1.0, 0, 0.6)
    T.add(S.braam(S.hz("B1"), 3.0), 0, 0.6, 0, 0.4)
    up = [0, 0, 8, 7, 5, 0, 7, 0]
    low = [0, 0, -4, -5, 5, 0, -5, 0]
    sixteenths(T, 0, 48, "B1", "X.xxX.xxX.xxX.xx", 0.31, grind, prog=low)
    T.groove(0, 48, [(A.low_taiko, [0, 0.75, 1.5, 2, (2.75, 0.8), 3.5], 0.44, 0, 0.22),
                        (plate, [(1.25, 0.8), 2.25, 3.75], 0.24, -0.4, 0.2), (S.hat, [k * 0.5 for k in range(8)], 0.07, 0.4, 0.05)])
    for bar in (0, 8, 16, 32, 40):
        T.groove(bar, 7, [(kick, [0, 0.5, 1.25, 2, 2.5, 3.25], 0.50, 0, 0.03), (crack, [1, 3], 0.46, 0, 0.2)])
        sixteenths(T, bar, 8, "B2", "X.xX.xX.X.xX.xX.", 0.19, chug, prog=low)
    for bar in (8, 16, 32, 40):
        A.motif(T, low_brass, A.SHOWDOWN + A.SHOWDOWN, "B3", bar, gain=0.44, verb=0.28)
        A.pads(T, S.choir, A.DUST_B, bar, 0.36, base=50, verb=0.4, a=0.04, r=0.3)
    for bar in (16, 40):
        A.motif(T, S.strings, A.SHOWDOWN + A.SHOWDOWN, "B4", bar, gain=0.26, pan=0.2, verb=0.3, a=0.03, r=0.15)
    for b in range(48):
        if b // 8 != 3:
            sixteenths(T, b, 1, S.midi("B4") + up[b % 8], "XxxxXxxxXxxxXxxx", 0.085, lambda f, d: S.strings(f, d, a=0.008, r=0.05), 0.35)
    for b in range(24, 32):                                 # half time: everybody reloads, and then it comes back
        T.groove(b, 1, [(kick, [0, 0.25], 0.6, 0, 0.05), (crack, [2], 0.55, 0, 0.4), (A.high_taiko, [1, 1.5, 3, 3.25, 3.5], 0.32, 0.3, 0.3)])
        for i, m in enumerate(S.chord(A.DUST_B[b - 24], 50)):
            T.add(S.choir(S.hz(m), T.dur(3.8), "a", 0.03, 0.2), T.t(b), 0.24, (i - 1) * 0.4, 0.45)
        T.add(low_brass(S.hz(S.midi("B1") + low[b - 24] + 12), T.dur(3.6)), T.t(b), 0.44, 0, 0.35)
    for b in (8, 16, 24, 32, 40):
        T.beat(slam(b), T.t(b), 0.85, 0, 0.45)
    for b in (7, 15, 23, 31, 39, 47):
        roll(T, b, 4 if b == 31 else 2, 0.42)
        T.add(S.riser(T.dur(8)), T.t(b - 1), 0.24, 0, 0.2)
    return T


def ladder():
    """He is up there.  The tune has slowed to a walk; the pulse under it has not."""
    T = Score(32, 100, seed=1205, verb_s=3.4, damp=3000, tail=TAIL, target_db=-16.0)
    T.beat(slam(0), 0, 0.6, 0, 0.9)
    prog = [0, 0, 0, 0, -4, -4, 1, 1]
    for b in range(32):
        g = 0.8 + 0.2 * (b % 16) / 15
        sixteenths(T, b, 1, "A1", "X.x.x.x.X.x.x.xx", 0.30 * g, grind, prog=[prog[b % 8]])
        for beat, a in ((0, 1.0), (0.4, 0.6)):
            T.beat(S.sub_kick(b % 4), T.t(b, beat), 0.62 * a, 0, 0.1)
        T.beat(A.low_taiko(b % 8), T.t(b, 2), 0.42 * g, 0, 0.5)
        if b % 2:
            T.beat(A.low_taiko(3), T.t(b, 3.5), 0.30 * g, -0.2, 0.5)
        if b >= 16:
            T.beat(plate(b), T.t(b, 1.5), 0.20, 0.5, 0.5)
            T.beat(A.high_taiko(b % 8), T.t(b, 3), 0.24, 0.3, 0.5)
    for bar in (4, 12, 20, 28):
        A.motif(T, S.cello, A.SHOWDOWN, "A2", bar, gain=0.42, pan=-0.15, verb=0.45)
    for bar in (16, 24):
        A.motif(T, low_brass, A.SHOWDOWN, "A2", bar, gain=0.26, verb=0.4)
    for i, bar in enumerate(range(0, 32, 4)):
        a, b = (("E4", "F4"), ("Bb4", "A4"), ("D#4", "E4"), ("F4", "E4"))[i % 4]
        T.add(slide(S.hz(a), S.hz(b), T.dur(17), 120 + i, 3000.0), T.t(bar), 0.17, (-0.5, 0.5)[i % 2], 0.5)
    for b in (8, 16, 24):
        T.add(S.braam(S.hz(("F1", "A1", "Bb1")[b // 8 - 1]), 3.0), T.t(b), 0.34, 0, 0.5)
    T.add(S.riser(T.dur(8)), T.t(30), 0.22, 0, 0.3)
    return T


TRIGGER_S = 14.0            # kill3d: the line, plus the seconds Bodi gives him


def trigger():
    """The kill's wait.  It only goes up; whoever fires cuts it off."""
    T = Score(1, 60, beats=int(TRIGGER_S), seed=1206, verb_s=2.6, damp=3400, tail=TAIL, target_db=-13.0)
    n = int(TRIGGER_S * SR)
    u = np.linspace(0, 1, n)
    T.beat(slam(0), 0, 0.5, 0, 0.8)
    beat, k = 0.0, 0                                        # a heart, from 66 to 170
    while beat < TRIGGER_S:
        w = beat / TRIGGER_S
        gap = 60.0 / (66 + 104 * w ** 1.4)
        T.beat(S.sub_kick(k % 4), beat, 0.55 + 0.25 * w, 0, 0.08)
        T.beat(S.sub_kick(2), beat + gap * 0.36, 0.34 + 0.2 * w, 0, 0.08)
        if w > 0.35:
            T.beat(A.low_taiko(k % 8), beat, 0.5 * w, 0, 0.3)
        if w > 0.6:
            T.beat(plate(k), beat + gap * 0.5, 0.34 * w, 0.4 if k % 2 else -0.4, 0.3)
        beat, k = beat + gap, k + 1
    t, k = 0.0, 0                                           # the ostinato closes up the same way
    while t < TRIGGER_S - 0.1:
        w = t / TRIGGER_S
        T.add(grind(S.hz("A1") * (2 ** (1 / 12) if k % 8 == 7 else 1), 0.14), t, 0.13 + 0.24 * w, 0, 0.06)
        t, k = t + 0.227 - 0.125 * w, k + 1
    for i in range(4):                                      # a scale that never arrives
        x = (i / 4 + u * 1.5) % 1.0
        f = 110.0 * 2 ** (x * 3)
        y = S.saw(f, n, i * 0.2) + S.saw(f * 1.006, n, 0.5)
        T.add(S.bp(y * np.sin(np.pi * x) ** 2 * (0.10 + 0.9 * u ** 1.5), 120, 4500), 0, 0.17, -0.6 + 0.4 * i, 0.3)
    for i, m in enumerate(("A3", "Bb3", "E4", "F4", "B4")):
        y = S.strings(S.hz(m), TRIGGER_S - 0.5 - i * 2.2, a=3.0, r=0.4, trem=12.0)
        T.add(y, 0.5 + i * 2.2, 0.17, -0.6 + 0.3 * i, 0.4)
    A.motif(T, S.cello, A.SHOWDOWN[:7], "A2", 0, beat=1.0, scale=1.5, gain=0.34, verb=0.4)
    T.add(S.riser(7.0), TRIGGER_S - 7.0, 0.42, 0, 0.2)
    return T


def after():
    """He did it.  The tune with everything taken out from under it but a heart and a very low floor."""
    T = Score(24, 72, seed=1207, verb_s=5.0, damp=2600, tail=TAIL, target_db=-15.0)
    T.beat(slam(0), 0, 0.7, 0, 1.0)
    T.add(S.braam(S.hz("A1"), 5.0), 0, 0.42, 0, 0.6)
    floor = [0, 0, -4, -4, 1, 1, 0, 0]
    for b in range(24):
        T.beat(S.sub_kick(b % 4), T.t(b), 0.62, 0, 0.12)
        T.beat(S.sub_kick(2), T.t(b, 0.45), 0.36, 0, 0.12)
        T.beat(A.low_taiko(b % 8), T.t(b, 2), 0.30 + 0.12 * (b % 8 == 7), 0, 0.7)
        T.add(S.fade(grind(S.hz(S.midi("A1") + floor[b % 8]), T.dur(3.9)), 0.5, 0.6), T.t(b), 0.20, 0, 0.3)
    for i, bar in enumerate((0, 8, 16)):
        A.motif(T, S.cello, A.SHOWDOWN + A.SHOWDOWN, "A2", bar, gain=0.62, pan=-0.12, verb=0.5)
        A.pads(T, S.choir, A.DUST_A, bar, (0.20, 0.30, 0.38)[i], base=45, verb=0.6, a=0.6, r=1.0)
        T.add(slide(S.hz("E5"), S.hz("F5"), T.dur(15), 200 + i, 3200.0), T.t(bar, 2), 0.13, 0.5, 0.6)
        T.add(slide(S.hz("Bb4"), S.hz("A4"), T.dur(15), 210 + i, 3200.0), T.t(bar + 4), 0.13, -0.5, 0.6)
        if i:
            T.beat(slam(i), T.t(bar), 0.6, 0, 0.9)
    A.motif(T, S.fiddle, A.SHOWDOWN + A.SHOWDOWN, "A4", 16, gain=0.20, pan=0.25, verb=0.5)
    return T


def reserve():
    """Lights on the road.  Ten bars from the first headlamp to "Get on."; then it runs."""
    T = Score(26, 132, seed=1208, verb_s=2.4, damp=3600, tail=TAIL, target_db=-14.0)
    T.beat(slam(0), 0, 0.9, 0, 0.6)
    T.add(S.braam(S.hz("A1"), 3.6), 0, 0.5, 0, 0.5)
    step = [0, 0, 1, 1, 0, 0, -4, -4, 1, 1]
    for b in range(26):
        w = min(1.0, 0.45 + b / 16)
        sixteenths(T, b, 1, "A1", "X.xxX.xxX.xxX.xx", 0.34 * w, grind, prog=[step[b % 10]])
        T.groove(b, 1, [(A.low_taiko, [0, (0.75, 0.7), 1.5, (2.5, 0.8), 3], 0.50 * w, 0, 0.25)])
        for beat, (n0, n1) in ((0, ("E5", "Bb4")), (2, ("Bb4", "E5"))):       # their two-tone, in the strings
            T.add(S.strings(S.hz(n0), T.dur(1.9), a=0.03, r=0.12, trem=11.0), T.t(b, beat), 0.09 + 0.07 * w, 0.4 if beat else -0.4, 0.35)
            T.add(S.strings(S.hz(n1) / 2, T.dur(1.9), a=0.03, r=0.12), T.t(b, beat), 0.06 + 0.05 * w, -0.2, 0.35)
        if b >= 3:
            T.groove(b, 1, [(kick, [0, 1, 2, 3], 0.46 * w, 0, 0.04), (plate, [0.5, (1.75, 0.6), 2.5], 0.24, 0.4, 0.25)])
        if b >= 5:
            T.groove(b, 1, [(crack, [1, 3], 0.40, 0, 0.2)])
    for bar in (2, 6, 10, 18):
        A.motif(T, low_brass, A.SHOWDOWN, "A2" if bar < 6 else "A3", bar, gain=0.40, verb=0.3)
    for b in (3, 10, 18):
        T.beat(slam(b), T.t(b), 0.75, 0, 0.5)
    for b in (2, 9, 17, 25):
        roll(T, b, 2, 0.40)
        T.add(S.riser(T.dur(4)), T.t(b), 0.24, 0, 0.2)
    return T


PIECES = {"ambush": ambush, "hunted": hunted, "tractor": tractor, "stand": stand, "ladder": ladder, "trigger": trigger, "after": after, "reserve": reserve}


def render(name):
    T = PIECES[name]()
    secs, damp, seed = T.verb
    wet = np.vstack([S.signal.fftconvolve(T.send[c], ir)[:T.n] for c, ir in enumerate(S._ir(secs, damp, seed))])
    hit = np.abs(T.hits).max(0)
    hit = S.lp(np.maximum(hit, 0), 9.0, 1)
    duck = 1.0 - 0.42 * np.clip(hit / (np.percentile(hit, 97) + 1e-9), 0, 1)
    rest = T.dry * duck
    rest = rest - 0.55 * S.lp(rest, 95, 1) + 0.9 * S.bp(rest, 500, 3500, 1)       # small speakers have no floor to shake
    mix = S.hp(rest + 1.15 * T.hits + 0.9 * wet, 34)
    mix = mix + 0.55 * S.hp(mix, 2800, 1)
    n = int(round(T.t(T.bars) * SR))
    loop = mix[:, :n].copy()
    if name != "trigger":
        loop[:, :T.n - n] += mix[:, n:]                     # what rang past the last bar line rings on over the first
    w = int(0.4 * SR)
    rms = np.sqrt((loop[:, :n // w * w] ** 2).mean(0).reshape(-1, w).mean(1))
    loop *= 10 ** (T.target_db / 20) / np.percentile(rms, 90)
    loop = np.tanh(loop * 1.05) * 0.95
    dest = ROOT / "assets/music/m8" / ("rev_%s.ogg" % name)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ar", str(SR), "-ac", "2", "-f", "f32le", "-i", "-",
                    "-c:a", "libvorbis", "-q:a", "5", str(dest)], input=loop.T.astype("<f4").tobytes(), check=True)
    print("%-8s %5.1f s  %d KB" % (name, n / SR, dest.stat().st_size // 1024), flush=True)


# one-shot -> layers: (recording, at s, gain, semitones, low-pass Hz, seconds)
LAYERS = {
    "m8_kill_blast": (("shotgun_blast", 0, 1.0, -2, None, None), ("m8_sniper_1", 0, 0.7, -4, None, None), ("rig_low_boom", 0.01, 0.8, 0, 400, 1.6),
                      ("m8_flesh_1", 0.02, 0.6, -3, None, None), ("gunshot_distant", 0.34, 0.34, -5, 1500, None), ("gunshot_distant", 0.78, 0.16, -8, 900, None)),
    "m8_skull_crack": (("m8_head_1", 0, 1.0, -2, None, None), ("m8_head_2", 0.01, 1.0, -4, None, None), ("m8_flesh_2", 0.02, 0.8, -5, None, None),
                       ("melee_hit", 0, 0.6, -6, None, None)),
    "m8_shell_clink": (("m6_tink", 0, 1.0, 2, None, 0.3), ("m6_tink", 0.17, 0.55, 4, None, 0.3), ("m6_tink", 0.28, 0.3, 3, None, 0.3)),
    "m8_body_slump": (("m8_fall_heavy", 0, 1.0, -2, None, None), ("footstep_grate_1", 0.01, 0.8, -7, None, None), ("m8_hull_2", 0.01, 0.4, -9, 1800, None),
                      ("m8_flesh_3", 0.05, 0.4, -3, None, None), ("m6_body_thud", 0.17, 0.5, -1, None, None), ("footstep_grate_2", 0.18, 0.4, -5, None, None)),
    "m8_spark_pop": (("m8_breaker_pop", 0, 1.0, 0, None, None), ("glass_shatter", 0.02, 0.8, 1, None, None), ("rig_impact_crack", 0, 0.5, 3, None, 0.5)),
}
for _i in (1, 2, 3):
    LAYERS["m8_bodi_shot_%d" % _i] = (("m8_lmg_%d" % _i, 0, 1.0, -1, None, None), ("gunshot_rifle", 0, 0.7, -_i, None, None),
                                      ("m8_flesh_%d" % _i, 0.03, 0.4, 0, None, None), ("m8_rifle_far_%d" % _i, 0.12, 0.35, -3, 2000, None))
    LAYERS["m8_grate_drip_%d" % _i] = (("water_drip", 0, 1.0, (-3, 0, 2)[_i - 1], None, None), ("footstep_grate_%d" % _i, 0.004, 0.10, 7, None, 0.15))
    LAYERS["m8_elec_arc_%d" % _i] = (("m8_breaker_pop", 0, 1.0, 4 * _i, None, 0.12), ("m8_breaker_pop", 0.05 + 0.01 * _i, 0.8, 9 - _i, None, 0.1),
                                     ("m8_breaker_pop", 0.12, 0.5, 6 + _i, None, 0.1))


def siren_far():
    """A Guard jeep's two-tone, a long way down a wet road."""
    dur = 3.6
    n = int(dur * SR)
    at = np.arange(n) / SR
    f = np.where((at % 1.1) < 0.55, 440.0, 585.0)
    x = np.tanh(3.0 * np.sin(2 * np.pi * np.cumsum(f) / SR)) + 0.5 * np.tanh(3.0 * np.sin(2 * np.pi * np.cumsum(f * 1.012) / SR + 1.0))
    x = S.bp(x, 380, 1900)
    out = x + 0.5 * np.concatenate((np.zeros(int(0.21 * SR)), x))[:n] + 0.3 * np.concatenate((np.zeros(int(0.43 * SR)), x))[:n]
    out = S.fade(S.norm(out), 0.7, 1.4) * 0.8
    late = np.concatenate((np.zeros(int(0.013 * SR)), out))[:n]
    write_sfx("m8_siren_far", np.column_stack((out, 0.7 * out + 0.3 * late)))


def write_sfx(name, pcm):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ar", str(SR), "-ac", "2", "-f", "f32le", "-i", "-", "-c:a", "libvorbis", "-q:a", "5",
                    str(ROOT / "assets/sfx" / (name + ".ogg"))], input=pcm.astype("<f4").tobytes(), check=True)


def layered(name):
    out = np.zeros(int(3.2 * SR))
    for rec, at, gain, semis, fc, dur in LAYERS[name]:
        x = real(rec, dur, semis, fc) * gain
        i = int(at * SR)
        x = x[:len(out) - i]
        out[i:i + len(x)] += x
    out = np.tanh(1.6 * S.norm(out))
    out = out[:np.flatnonzero(np.abs(out) > 0.002)[-1] + 1]
    out = S.fade(out, 0, 0.03) * 0.9 / np.max(np.abs(out))
    late = np.concatenate((np.zeros(int(0.011 * SR)), out))[:len(out)]      # a little width, as the other takes have
    write_sfx(name, np.column_stack((out, 0.85 * out + 0.15 * late)))


if __name__ == "__main__":
    for key in sys.argv[1:] or list(PIECES) + ["sfx"]:
        if key == "siren":
            siren_far()
        elif key == "sfx":
            siren_far()
            for one in LAYERS:
                layered(one)
            print("sfx      %d layered one-shots" % len(LAYERS))
        else:
            render(key)
