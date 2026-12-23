"""Call of Acaristan - Original Soundtrack. Twenty tracks, menu to outro.

Leitmotifs (offsets in semitones from the track root, lengths in beats):
- Biribel: a doina phrase in Romanian minor (raised 4th). CALL, ANSWER, HOME.
- Ucilev: Biribel's CALL inverted - the mirror, like his callsign.
- Vasile: a warm F-major hymn. Played straight as the state anthem; soured at the end.
- Volkov: a falling music-box figure that loses its last notes once the leaf gets wet.

The Vostral re-voices Biribel's phrases in maqam Hijaz, degree for degree (see `modal`).
"""
from .synth import (Track, SR, boom, braam, brass, chirp, chord, choir, cimbalom, clack, crowd, doum, drone, epiano,
                    fade, glass, hat, horn, hum, hz, kick, metal, midi, musicbox, ney, organ, oud, pad, pulse,
                    radio, rain, reed, rim, riq, riser, rotor, shot, snare, squelch, static, strings, taiko,
                    tek, timpani, wind, sine, env, fire, piano, accordion, fiddle, pluck, whistle,
                    power, reese, bell, tom, clap, tamb, whip, square,
                    cello, vibra, analog_lead, upright_bass, acoustic, noir_horn, violin, basso_choir,
                    sub_kick, ind_snare, brush, shaker, clave)

CALL = [(0, 1), (7, 1), (6, .5), (7, .5), (3, 1), (2, .5), (3, .5), (0, 3)]
ANSWER = [(7, 1), (10, 1), (9, .5), (7, .5), (6, 1), (7, 4)]
HOME = [(7, 1), (10, 1), (9, .5), (7, .5), (6, 1), (3, .5), (2, .5), (0, 3)]
DAWN = [(7, 1), (10, 1), (8, .5), (7, .5), (5, 1), (7, 4)]


def mirror(m):
    return [(-o, l) for o, l in m]


UCILEV, UCILEV_ANSWER, UCILEV_HOME = mirror(CALL), mirror(ANSWER), mirror(HOME)
VASILE = [(0, 1), (2, 1), (4, 1), (7, 1), (5, 1), (4, 1), (2, 2), (0, 1), (4, 1), (2, 1), (0, 1), (-1, 1), (0, 1), (2, 2)]
VASILE_CADENCE = VASILE[:7] + [(5, 1), (4, 1), (2, 1), (4, 1), (2, 1), (-1, 1), (0, 2)]
VASILE_TURN = VASILE[:7] + [(5, 1), (4, 1), (2, 1), (0, 1), (-1, 4)]
HYMN_CHORDS = ["F", "Bb", "Dm", "C", "F", "Bb", "C", "F"]
SOUR_CHORDS = ["F", "Bb", "Dm", "C", "F", "Bb", "Gm", "A"]
VOLKOV = [(7, .5), (3, .5), (2, .5), (0, .5), (2, .5), (-2, .5), (0, 1)]

PROG_A = ["Dm", "Dm", "Bb", "A", "Dm", "Gm", "Bb", "A"]
ARP = ("R", "5", "R", "9", "3", "9", "R", "5")

ROMANIAN = (0, 2, 3, 6, 7, 9, 10)
HIJAZ = (0, 1, 4, 5, 7, 8, 10)


def modal(m, src=ROMANIAN, dst=HIJAZ):
    """Move a motif into another mode, scale degree for scale degree; octaves kept."""
    out = []
    for o, l in m:
        q, r = divmod(o, 12)
        out.append((12 * q + dst[src.index(r)] if r in src else o, l))
    return out


HIJAZ_CALL, HIJAZ_ANSWER, HIJAZ_HOME = modal(CALL), modal(ANSWER), modal(HOME)
TAQSIM = ([(7, 3), (8, .25), (7, .25), (5, .5), (4, 1), (5, .5), (4, .5), (1, 1), (0, 5)],
          [(0, .5), (1, .5), (4, 1.5), (5, .5), (7, 2), (10, .5), (8, .5), (7, .5), (8, .25), (7, .25), (5, 1),
           (4, .5), (1, .5), (0, 4)])
OUD_RIFF = (0, 12, 1, 0, 4, 0, 1, 0, 5, 4, 1, 4, 1, 0, -2, 0)


# ---------------------------------------------------------------- score helpers

def motif(T, inst, notes, root, bar, beat=0.0, scale=1.0, gain=1.0, pan=0.0, verb=0.3, legato=1.0,
          human=0.004, **kw):
    b, r = beat, midi(root)
    for off, length in notes:
        if off is not None:
            T.add(inst(hz(r + off), T.dur(length * scale * legato), **kw), T.t(bar, b), gain, pan, verb, human)
        b += length * scale


def pads(T, inst, prog, bar, gain, verb=0.4, base=45, pan=0.0, **kw):
    """One chord per bar; repeated chords are held, not re-struck."""
    i = 0
    while i < len(prog):
        j = i
        while j + 1 < len(prog) and prog[j + 1] == prog[i]:
            j += 1
        notes = chord(prog[i], base)
        for m in notes:
            T.add(inst(hz(m), T.dur((j - i + 1) * T.beats), **kw), T.t(bar + i), gain / len(notes) ** 0.5, pan, verb)
        i = j + 1


def arp(T, inst, prog, bar, gain, pan=0.0, verb=0.3, step=0.5, pattern=ARP, base=45, length=None, **kw):
    for i, sym in enumerate(prog):
        c = chord(sym, base)
        r = c[0]
        tone = {"r": r, "5": r + 7, "R": r + 12, "9": r + 14, "3": c[1] + 12, "5^": r + 19}
        for k in range(int(T.beats / step)):
            m = tone[pattern[k % len(pattern)]]
            T.add(inst(hz(m), T.dur(length or step * 1.6), **kw), T.t(bar + i, k * step), gain, pan, verb, 0.004)


def bassline(T, inst, prog, bar, gain, hits=((0, 4),), shift=-12, base=45, verb=0.08, **kw):
    for i, sym in enumerate(prog):
        r = chord(sym, base)[0] + shift
        for beat, length in hits:
            T.add(inst(hz(r), T.dur(length), **kw), T.t(bar + i, beat), gain, 0, verb, 0.003)


def groove(T, bar, bars, parts, human=0.005):
    """parts: (drum, beats, gain, pan, verb). A beat may be (beat, accent)."""
    for b in range(bar, bar + bars):
        for drum, beats, gain, pan, verb in parts:
            for k, bt in enumerate(beats):
                g = gain
                if isinstance(bt, tuple):
                    bt, g = bt[0], gain * bt[1]
                T.add(drum((b * 7 + k) % 8), T.t(b, bt), g, pan, verb, human)


def radio_take(T, bars, build):
    """Score a passage on a scratch bus and return it as a field-radio signal."""
    sub = Track(bars, 60.0 / T.spb, T.beats, seed=int(T.rng.integers(1 << 30)), tail=1.0)
    build(sub)
    return radio(sub.dry, T.rng)


def hymn(T, bar, melody, chords, melody_inst=brass, march=False, gain=1.0):
    pads(T, organ, chords, bar, 0.35 * gain, verb=0.3, base=48)
    bassline(T, bass_long, chords, bar, 0.3 * gain)
    motif(T, melody_inst, melody, "F4", bar, gain=0.5 * gain, verb=0.3)
    if march:
        groove(T, bar, len(chords), [(snare, [0, (0.75, 0.5), 1, 2, (2.75, 0.5), 3, (3.5, 0.6)], 0.25 * gain, 0, 0.2),
                                    (lambda v: taiko(v, 55.0), [0, 2], 0.4 * gain, 0, 0.2)])


def bass_long(f, dur):
    return pulse(f, dur, 300.0)


def low_taiko(v):
    return taiko(v, 48.0)


def high_taiko(v):
    return taiko(v, 92.0)


def heartbeat(T, bar, bars, gain=0.35, beats=(0, 0.33)):
    for b in range(bar, bar + bars):
        T.add(kick(1), T.t(b, beats[0]), gain, 0, 0.1)
        T.add(kick(2), T.t(b, beats[1]), gain * 0.6, 0, 0.1)


def oud_riff(T, bar, bars, gain, root="E3", riff=OUD_RIFF):
    r = midi(root)
    for b in range(bar, bar + bars):
        for k, off in enumerate(riff):
            T.add(oud(hz(r + off), T.dur(0.4)), T.t(b, k * 0.25), gain * (1.0 if k % 4 == 0 else 0.7), -0.25, 0.25, 0.004)


def qanun_run(T, root, bar, n=15, step=0.125, gain=0.12, pan=0.3):
    """Hijaz scale run that lands on the next downbeat."""
    r, beat = midi(root), T.beats - n * step
    for i in range(n):
        T.add(cimbalom(hz(r + 12 * (i // 7) + HIJAZ[i % 7]), 0.25), T.t(bar, beat + i * step), gain, pan, 0.4, 0.002)


# ---------------------------------------------------------------- 1. Call of Acaristan (main theme)

def t1_call_of_acaristan():
    T = Track(48, 80, seed=11, verb_s=3.4, damp=4200)
    B = ["F", "Bb", "Dm", "C", "F", "Bb", "Gm", "A"]
    T.add(fade(wind(T.n, T.rng, 180, 650), 6, 8), 0, 0.10, verb=0.05)
    T.add(drone(hz("D2"), T.t(48)), 0, 0.22, verb=0.3)
    for bar in range(4):
        for k in range(16):
            T.add(cimbalom(hz("D4" if k % 2 == 0 else "A4"), 0.2), T.t(bar, k * 0.25), 0.05 + 0.05 * bar, 0.35, 0.6, 0.003)
    T.add(low_taiko(1), T.t(2), 0.5, 0, 0.6)
    T.add(low_taiko(2), T.t(3, 2), 0.6, 0, 0.6)

    for bar in (4, 12):
        arp(T, cimbalom, PROG_A, bar, 0.22, pan=-0.2, verb=0.35)
        pads(T, strings, PROG_A, bar, 0.28, a=1.2, r=1.5)
        bassline(T, bass_long, PROG_A, bar, 0.3)
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, reed, m, "D4", 12 + 2 * i, gain=0.5, pan=0.1, verb=0.45)
    groove(T, 16, 4, [(low_taiko, [0, 2.5], 0.4, 0, 0.5)])

    arp(T, cimbalom, PROG_A, 20, 0.2, pan=-0.2)
    pads(T, choir, PROG_A, 20, 0.32, base=50)
    pads(T, strings, PROG_A, 20, 0.2)
    bassline(T, bass_long, PROG_A, 20, 0.32)
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, brass, m, "D3", 20 + 2 * i, gain=0.45, verb=0.4)
    groove(T, 20, 8, [(low_taiko, [0, 1.5, 2, (3, 0.7)], 0.55, 0, 0.45), (high_taiko, [1, 3], 0.25, 0.3, 0.4)])

    motif(T, strings, VASILE, "F4", 28, gain=0.45, verb=0.45, a=0.15)
    motif(T, strings, VASILE_TURN, "F4", 32, gain=0.45, verb=0.45, a=0.15)
    pads(T, choir, B, 28, 0.2, vowel="o")
    arp(T, cimbalom, B, 28, 0.14, pan=-0.3)
    bassline(T, bass_long, B, 28, 0.3)
    groove(T, 28, 7, [(low_taiko, [0, (2.5, 0.6)], 0.45, 0, 0.5)])
    for k in range(16):
        T.add(timpani(hz("A2"), k % 4), T.t(35, k * 0.25), 0.1 + 0.03 * k, 0, 0.4)
    T.add(riser(T.dur(8)), T.t(34), 0.25, 0, 0.3)

    T.add(boom(0), T.t(36), 0.7, 0, 0.5)
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, brass, m, "D3", 36 + 2 * i, gain=0.5, verb=0.35)
        motif(T, reed, m, "D5", 36 + 2 * i, gain=0.35, pan=0.15, verb=0.4)
    pads(T, strings, PROG_A, 36, 0.3, trem=11.0)
    pads(T, choir, PROG_A, 36, 0.3, base=50)
    arp(T, cimbalom, PROG_A, 36, 0.18, pan=-0.25)
    bassline(T, bass_long, PROG_A, 36, 0.34)
    groove(T, 36, 8, [(low_taiko, [0, 0.75, 1.5, 2, 3, (3.5, 0.6)], 0.6, 0, 0.4), (high_taiko, [1, 3], 0.35, 0.3, 0.35),
                      (snare, [1, 3], 0.18, -0.1, 0.3), (hat, [0.5, 1.5, 2.5, 3.5], 0.05, 0.4, 0.1)])

    T.add(low_taiko(3), T.t(44), 0.8, 0, 0.7)
    T.add(boom(1), T.t(44), 0.5, 0, 0.6)
    for b in range(4):
        arp(T, cimbalom, ["Dm"], 44 + b, 0.18 - 0.04 * b, pan=-0.2, verb=0.5)
    for n in ("D3", "A3", "D4"):
        T.add(fade(strings(hz(n), T.dur(14), a=1.0, r=3.0), 0, 5), T.t(44), 0.15, 0, 0.6)
    return T


# ---------------------------------------------------------------- 2. Black Notebook (M1, Day 0)

def t2_black_notebook():
    T = Track(40, 72, seed=22, verb_s=2.2, damp=3800, tail=5.0)
    N = ["Am9", "Fmaj7", "Dm9", "E7b9"] * 10
    T.add(fade(rain(T.n, T.rng), 3, 6), 0, 0.17, verb=0.04)
    T.add(fade(hum(T.n, T.rng), 4, 4), 0, 0.02, verb=0)

    def comp(bar, bars, gain):
        for b in range(bar, bar + bars):
            for beat, g in ((0, 1.0), (2.5, 0.6)):
                for m in chord(N[b], 48):
                    T.add(epiano(hz(m), T.dur(2)), T.t(b, beat), gain * g, -0.15, 0.4, 0.006)

    comp(0, 24, 0.09)
    bassline(T, pulse, N[4:24], 4, 0.3, hits=[(k * 0.5, 0.4) for k in range(8)], cutoff=500.0)
    groove(T, 4, 20, [(rim, [1, 3], 0.12, 0.2, 0.3), (hat, [(k * 0.25, 1.0 if k % 2 == 0 else 0.5) for k in range(16)], 0.035, 0.45, 0.1)])
    for bar in (8, 10, 12, 14):
        motif(T, musicbox, VOLKOV, "A5", bar, gain=0.24, pan=0.4, verb=0.5)

    pads(T, strings, N[16:24], 16, 0.18, trem=10.0)
    groove(T, 16, 8, [(low_taiko, [0, 1.5], 0.35, 0, 0.4)])
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, brass, m, "A2", 16 + 2 * i, gain=0.35, verb=0.35, bright=900.0)

    bassline(T, pulse, N[24:32], 24, 0.32, hits=[(k * 0.25, 0.22) for k in range(16)], cutoff=900.0)
    groove(T, 24, 8, [(kick, [0, 0.75, 2, 2.75], 0.45, 0, 0.1), (snare, [1, 3], 0.3, 0, 0.3),
                      (hat, [k * 0.5 for k in range(8)], 0.07, 0.35, 0.1), (low_taiko, [0, 2], 0.4, 0, 0.4)])
    arp(T, strings, N[24:32], 24, 0.1, step=0.5, length=0.4, base=57, pan=0.2, a=0.02, r=0.15)
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, reed, m, "A4", 24 + 2 * i, gain=0.42, pan=-0.1, verb=0.4)
    T.add(riser(T.dur(8)), T.t(30), 0.2)

    T.add(boom(2), T.t(32), 0.55, 0, 0.6)
    comp(32, 6, 0.08)
    motif(T, musicbox, VOLKOV, "A5", 34, gain=0.22, pan=0.4, verb=0.6, wobble=35.0)
    motif(T, musicbox, VOLKOV[:-2], "A5", 37, gain=0.2, pan=0.4, verb=0.7, wobble=70.0)
    return T


# ---------------------------------------------------------------- 3. Quiet on Route 12 (M2, Day 1)

def t3_quiet_on_route_12():
    T = Track(52, 90, seed=33, verb_s=3.8, damp=5200, tail=5.0)
    T.add(fade(wind(T.n, T.rng, 400, 1400), 5, 8), 0, 0.08, verb=0.1)
    for n, start, bars in (("A5", 0, 20), ("E6", 2, 18), ("A5", 44, 8)):
        T.add(fade(glass(hz(n), T.dur(bars * 4)), 0, 3), T.t(start), 0.05, 0.3 if n == "E6" else -0.3, 0.6)

    def fifths(bar, bars, gain):
        for b in range(bar, bar + bars):
            r = "D4" if b % 4 < 2 else ("Bb3" if b % 4 == 2 else "C4")
            for beat, g in ((0, 1.0), (2.5, 0.55)):
                T.add(cimbalom(hz(r), 2.0, 0.5), T.t(b, beat), gain * g, -0.25, 0.55, 0.008)
                T.add(cimbalom(hz(midi(r) + 7), 2.0, 0.5), T.t(b, beat + 0.02), gain * g * 0.8, 0.25, 0.55)

    fifths(0, 20, 0.16)
    T.add(squelch(0), T.t(6), 0.1, -0.3)
    T.add(squelch(1), T.t(11, 3), 0.1, -0.3)

    T.add(squelch(2), T.t(12), 0.14, -0.3)
    take = radio_take(T, 8, lambda s: hymn(s, 0, VASILE + VASILE_CADENCE, HYMN_CHORDS))
    T.add(take, T.t(12), 0.16, -0.3, 0.2)
    T.add(squelch(3), T.t(20), 0.14, -0.3)

    heartbeat(T, 20, 10, 0.3)
    groove(T, 20, 10, [(rim, [k * 0.5 for k in range(8)], 0.04, 0.3, 0.2)])
    for n in ("D3", "A3"):
        T.add(strings(hz(n), T.dur(40), a=2.0, r=1.0, cutoff=1500.0), T.t(20), 0.13, 0, 0.5)
    T.add(shot(0), T.t(31, 3), 0.7, 0.1, 0.9)

    arp(T, cimbalom, PROG_A, 32, 0.18, pan=-0.2)
    bassline(T, pulse, PROG_A + PROG_A[:4], 32, 0.3, hits=[(0, .4), (0.5, .4), (1.5, .4), (2, .4), (3, .4), (3.5, .4)], cutoff=700.0)
    groove(T, 32, 12, [(low_taiko, [0, 1.5, 2, (2.5, 0.6), 3], 0.5, 0, 0.4), (snare, [1, 3], 0.25, 0, 0.3),
                       (hat, [k * 0.5 for k in range(8)], 0.07, 0.4, 0.1)])
    for i, m in enumerate((CALL, ANSWER, CALL, HOME)):
        motif(T, reed, m, "D4", 32 + 2 * i, gain=0.45, verb=0.4)
    arp(T, cimbalom, PROG_A[:4], 40, 0.18, pan=-0.2)
    pads(T, strings, PROG_A[:4], 40, 0.28)
    motif(T, brass, CALL, "D3", 40, gain=0.45)
    motif(T, reed, CALL, "D4", 40, gain=0.4)
    motif(T, brass, HOME, "D3", 42, gain=0.45)
    motif(T, reed, HOME, "D4", 42, gain=0.4)

    T.add(low_taiko(5), T.t(44), 0.6, 0, 0.6)
    fifths(44, 7, 0.14)
    T.add(squelch(4), T.t(50), 0.12, -0.3)
    return T


# ---------------------------------------------------------------- 4. The Vostral (M3, Day 4)

def t4_the_vostral():
    """Maqam Hijaz on E: oud and darbuka under the factory noise, the state hymn on the radio."""
    T = Track(64, 124, seed=44, verb_s=2.4, damp=4500, tail=5.0)
    V = ["E", "E", "F", "E"]
    V2 = ["Am", "Dm", "F", "E"]
    riq8 = (riq, [(k * 0.5, 1.0 if k % 2 == 0 else 0.55) for k in range(8)], 0.06, -0.35, 0.15)
    T.add(fade(static(int(T.t(8) * SR), T.rng), 1, 2), 0, 0.05, verb=0)
    T.add(drone(hz("E2"), T.t(40)), 0, 0.22, verb=0.3)
    for bar, beat, v in ((1, 2, 0), (3, 0.5, 1), (5, 3, 2), (6, 1, 3), (7, 2.5, 4)):
        T.add(metal(v), T.t(bar, beat), 0.22, (v - 2) * 0.3, 0.7)
    motif(T, ney, TAQSIM[0], "E4", 1, gain=0.4, verb=0.55, human=0.02)
    motif(T, ney, TAQSIM[1], "E4", 4, beat=2, gain=0.4, verb=0.55, human=0.02)
    bassline(T, pulse, ["E"] * 4, 4, 0.28, hits=[(k, 0.6) for k in range(4)], cutoff=400.0)
    groove(T, 4, 2, [(doum, [0], 0.35, 0, 0.3)])
    groove(T, 6, 2, [(doum, [0, 2], 0.35, 0, 0.2), (tek, [0.5, 1.5, 3], 0.2, 0.15, 0.2)])
    oud_riff(T, 6, 2, 0.08)

    oct16 = [(k * 0.25, 0.2) for k in range(16)]
    bassline(T, pulse, ["E"] * 16 + V * 2 + V2 * 2, 8, 0.28, hits=oct16, cutoff=700.0)
    groove(T, 8, 16, [(kick, [0, 2, 2.5], 0.45, 0, 0.1), (doum, [0, 2], 0.42, 0, 0.15),
                      (tek, [0.5, 1.5, 3, (3.5, 0.5)], 0.36, 0.15, 0.15), (metal, [1.5, 3.75], 0.12, 0.4, 0.4), riq8])
    oud_riff(T, 8, 16, 0.14)
    for b in range(12, 24):
        tone = "E5" if b % 2 == 0 else "F5"
        T.add(strings(hz(tone), T.dur(4), a=0.4), T.t(b), 0.07, 0.5, 0.5)
    for b, sym in enumerate(V * 2):
        for beat in (0, 1.5):
            for m in chord(sym, 52):
                T.add(strings(hz(m), 0.3, a=0.01, r=0.2), T.t(16 + b, beat), 0.08, 0, 0.3)
    for bar in (15, 19, 23):
        qanun_run(T, "E4", bar)

    groove(T, 24, 16, [(kick, [0, 2, 2.5], 0.45, 0, 0.1), (doum, [0, 1.5, 2], 0.42, 0, 0.15),
                       (tek, [0.5, 3, (3.5, 0.5)], 0.36, 0.15, 0.15), (snare, [1, 3], 0.22, 0, 0.25),
                       (metal, [1.5, 3.75], 0.12, 0.4, 0.4), riq8, (low_taiko, [0, 2], 0.4, 0, 0.4)])
    oud_riff(T, 24, 16, 0.14)
    for i, m in enumerate((HIJAZ_CALL, HIJAZ_ANSWER, HIJAZ_CALL, HIJAZ_HOME) * 2):
        motif(T, brass, m, "E3", 24 + 2 * i, gain=0.3, verb=0.3)
        motif(T, strings, m, "E4", 24 + 2 * i, gain=0.3, verb=0.35, a=0.04, r=0.3)
        motif(T, ney, m, "E4", 24 + 2 * i, gain=0.36, pan=0.15, verb=0.4)
    pads(T, choir, V2 * 2, 32, 0.28, base=52)
    for bar in (31, 39):
        qanun_run(T, "E4", bar)

    heartbeat(T, 40, 8, 0.35)
    T.add(fade(static(int(T.t(8) * SR), T.rng), 0.5, 1), T.t(40), 0.05, verb=0)
    take = radio_take(T, 8, lambda s: (pads(s, organ, ["G", "C", "Em", "D", "G", "C", "D", "G"], 0, 0.4, base=50),
                                       motif(s, brass, VASILE + VASILE_CADENCE, "G4", 0, gain=0.5)))
    T.add(take, T.t(40), 0.2, -0.2, 0.3)
    T.add(drone(hz("E1"), T.t(10)), T.t(40), 0.2, verb=0.2)
    T.add(riser(T.dur(8)), T.t(46), 0.3)

    T.add(boom(3), T.t(48), 0.7, 0, 0.5)
    bassline(T, pulse, (V + V2) * 2, 48, 0.3, hits=oct16, cutoff=900.0)
    groove(T, 48, 16, [(kick, [0, 1, 2, 2.5, 3], 0.5, 0, 0.1), (snare, [1, 3], 0.32, 0, 0.25),
                       (doum, [0, 2], 0.45, 0, 0.15),
                       (tek, [0.5, (1, 0.45), 1.5, (2.5, 0.5), 3, (3.5, 0.6), (3.75, 0.45)], 0.36, 0.15, 0.15),
                       (low_taiko, [0, 0.75, 1.5, 2.5, 3], 0.35, 0, 0.35), riq8])
    oud_riff(T, 48, 16, 0.15)
    pads(T, choir, (V + V2) * 2, 48, 0.3, base=52)
    pads(T, strings, (V + V2) * 2, 48, 0.22, trem=12.0)
    for i, m in enumerate((HIJAZ_CALL, HIJAZ_ANSWER, HIJAZ_CALL, HIJAZ_HOME) * 2):
        motif(T, brass, m, "E3", 48 + 2 * i, gain=0.36, verb=0.3)
        motif(T, strings, m, "E5", 48 + 2 * i, gain=0.28, verb=0.35, a=0.04, r=0.3)
        motif(T, ney, m, "E5", 48 + 2 * i, gain=0.38, pan=0.15, verb=0.4)
    for bar in (55, 63):
        qanun_run(T, "E4", bar)

    T.add(boom(4), T.t(64), 0.8, 0, 0.6)
    T.add(fade(static(int(4 * SR), T.rng), 0, 2), T.t(64), 0.06, verb=0)
    n = int(3.5 * SR)
    T.add(sine(1000.0, n) * env(n, 0.01, 0, 1, 1.5), T.t(64, 1), 0.04, 0, 0)
    return T


# ---------------------------------------------------------------- 5. Curfew Dawn (M4, Day 6 into Day 7)

def t5_curfew_dawn():
    T = Track(44, 76, seed=55, verb_s=3.0, damp=4800, tail=6.0)
    T.add(fade(crowd(int(T.t(14) * SR), T.rng), 3, 5), 0, 0.05, verb=0.3)
    T.add(squelch(0), T.t(1, 3), 0.1, 0.3)
    take = radio_take(T, 8, lambda s: hymn(s, 0, VASILE + VASILE_CADENCE, HYMN_CHORDS, march=True))
    T.add(take, T.t(2), 0.2, 0.3, 0.3)
    T.add(squelch(1), T.t(10), 0.1, 0.3)
    T.add(fade(strings(hz("D2"), T.dur(24), a=3.0), 0, 2), T.t(6), 0.12, 0, 0.3)

    pads(T, strings, PROG_A + PROG_A[:4], 12, 0.25, trem=8.0)
    bassline(T, pulse, PROG_A + PROG_A[:4], 12, 0.3, hits=[(k * 0.5, 0.4) for k in range(8)], cutoff=500.0)
    for b in range(12, 24):
        T.add(timpani(hz(chord(PROG_A[b % 8], 38)[0])), T.t(b), 0.3, 0, 0.4)
    groove(T, 12, 12, [(low_taiko, [0, 2.5], 0.4, 0, 0.5)])
    for b in range(12, 24, 2):
        for m in chord(PROG_A[b % 8], 50):
            T.add(brass(hz(m), T.dur(7), a=1.2, bright=1200.0, r=1.0), T.t(b), 0.1, 0, 0.4)

    for k, n in enumerate(("D4", "Eb4", "E4", "F4", "F#4", "G4", "G#4", "A4")):
        T.add(fade(strings(hz(n), T.dur(16 - 2 * k), a=0.3), 0, 0.05), T.t(24, 2 * k), 0.1, (k - 3.5) * 0.15, 0.4)
    T.add(riser(T.dur(16)), T.t(24), 0.25)
    T.add(boom(5), T.t(28), 0.6, 0, 0.6)

    dawn = ["Dm", "Bb", "F", "C"] * 3 + ["Bb", "C", "Fadd9", "Fadd9"]
    motif(T, cimbalom, CALL, "D5", 28, gain=0.4, verb=0.5)
    motif(T, cimbalom, DAWN, "D5", 30, gain=0.4, verb=0.5)
    pads(T, pad, dawn[:4], 28, 0.18, cutoff=900.0)
    pads(T, strings, dawn[4:], 32, 0.25, a=1.5)
    bassline(T, bass_long, dawn[4:], 32, 0.25)
    for i, m in enumerate((CALL, DAWN, CALL, DAWN)):
        motif(T, reed, m, "D4", 32 + 2 * i, gain=0.42, verb=0.45)
        motif(T, cimbalom, m, "D5", 32 + 2 * i, gain=0.2, pan=-0.3, verb=0.5)
    pads(T, choir, dawn[8:], 36, 0.22, vowel="o", base=50)
    arp(T, cimbalom, dawn[8:], 36, 0.1, pan=0.3, verb=0.5)
    for k in range(10):
        T.add(chirp(k), T.t(36 + k * 0.8, float(T.rng.uniform(0, 4))), 0.04, float(T.rng.uniform(-0.8, 0.8)), 0.5)
    T.add(cimbalom(hz("A5"), 3.0), T.t(42), 0.25, 0.2, 0.7)
    return T


# ---------------------------------------------------------------- 6. Not Tonight (M5, Day 8)

def t6_not_tonight():
    T = Track(56, 108, seed=66, verb_s=2.8, damp=4200, tail=5.0)
    M = ["Gm", "Gm", "Eb", "D"]
    T.add(fade(rotor(int(T.t(56) * SR), T.rng), T.t(8), T.t(4)), 0, 0.2, 0.1, 0.15)
    for n in ("G3", "D4"):
        T.add(fade(glass(hz(n), T.dur(32)), 0, 2), 0, 0.1, 0, 0.5)
    T.add(drone(hz("G1"), T.t(32)), 0, 0.2, verb=0.2)

    groove(T, 8, 16, [(snare, [0, (0.75, 0.5), 1, 2, (2.75, 0.5), 3, (3.25, 0.4), (3.5, 0.6)], 0.25, 0, 0.25),
                      (kick, [0, 2], 0.5, 0, 0.1)])
    bassline(T, pulse, M * 4, 8, 0.28, hits=[(k * 0.5, 0.35) for k in range(8)], cutoff=600.0)
    for bar in (8, 12, 16, 20):
        motif(T, brass, UCILEV, "G3", bar, gain=0.45, verb=0.35)
        for b in (bar + 2, bar + 3):
            for beat in (0, 1.5):
                for m in chord(M[b % 4], 50):
                    T.add(strings(hz(m), 0.35, a=0.01, r=0.25), T.t(b, beat), 0.1, 0, 0.3)

    groove(T, 24, 8, [(low_taiko, [(k * 0.5, 1.0 if k % 2 == 0 else 0.6) for k in range(8)], 0.45, 0, 0.35),
                      (metal, [1.5, 3.5], 0.14, -0.4, 0.4), (snare, [1, 3], 0.3, 0, 0.25),
                      (hat, [k * 0.25 for k in range(16)], 0.04, 0.4, 0.1)])
    bassline(T, pulse, M * 2, 24, 0.3, hits=[(k * 0.25, 0.2) for k in range(16)], cutoff=800.0)
    pads(T, strings, M * 2, 24, 0.25, trem=12.0)
    motif(T, brass, UCILEV, "G3", 24, gain=0.5)
    motif(T, brass, UCILEV_HOME, "G3", 28, gain=0.5)
    T.add(riser(T.dur(8)), T.t(30), 0.25)

    T.add(fade(strings(hz("G2"), T.dur(32), a=2.0), 0, 1), T.t(32), 0.12, 0, 0.4)
    for i, (b, u) in enumerate(((CALL, UCILEV), (ANSWER, UCILEV_ANSWER), (CALL, UCILEV), (HOME, UCILEV_HOME))):
        motif(T, musicbox, b, "G4", 32 + 2 * i, gain=0.25, pan=-0.6, verb=0.6)
        motif(T, musicbox, u, "G4", 32 + 2 * i, gain=0.25, pan=0.6, verb=0.6)

    T.add(boom(6), T.t(40), 0.6, 0, 0.5)
    parts = [(low_taiko, [0, 0.75, 1.5, 2, 3], 0.5, 0, 0.35), (snare, [1, 3], 0.3, 0, 0.25),
             (kick, [0, 2, 2.5], 0.45, 0, 0.1), (hat, [k * 0.5 for k in range(8)], 0.06, 0.4, 0.1)]
    groove(T, 40, 14, parts)
    bassline(T, pulse, M * 4, 40, 0.3, hits=[(k * 0.25, 0.2) for k in range(16)], cutoff=800.0)
    pads(T, strings, M * 4, 40, 0.22)
    pads(T, choir, M * 2, 48, 0.28, base=50)
    for i, (b, u) in enumerate(((CALL, UCILEV), (ANSWER, UCILEV_ANSWER), (CALL, UCILEV), (HOME, UCILEV_HOME)) * 2):
        motif(T, reed, b, "G4", 40 + 2 * i, gain=0.42, pan=-0.15, verb=0.35)
        motif(T, brass, u, "G2", 40 + 2 * i, gain=0.42, pan=0.15, verb=0.3)
    T.add(boom(7), T.t(48), 0.5, 0, 0.5)
    T.add(low_taiko(6), T.t(54), 0.7, 0, 0.7)
    T.add(fade(strings(hz("G3"), T.dur(8), a=0.5, r=2.0), 0, 3), T.t(54), 0.15, 0, 0.6)
    return T


# ---------------------------------------------------------------- 7. Whiteout (M6, Day 10)

def t7_whiteout():
    T = Track(60, 100, seed=77, verb_s=4.0, damp=3800, tail=6.0)
    T.add(fade(wind(T.n, T.rng, 300, 1200), 4, 8), 0, 0.14, verb=0.1)
    for n, pan_ in (("D4", -0.4), ("A4", 0.4), ("F5", 0.0)):
        T.add(fade(glass(hz(n), T.dur(80)), 0, 4), 0, 0.07, pan_, 0.6)
    for bar in (2, 6):
        motif(T, musicbox, VOLKOV, "D5", bar, scale=2.0, gain=0.25, pan=0.3, verb=0.6)

    S = ["Dm", "Dm", "Bb", "A"] * 3
    bassline(T, pulse, S, 8, 0.2, hits=[(k, 0.8) for k in range(4)], cutoff=300.0)
    pads(T, strings, S, 8, 0.16, cutoff=1800.0, a=1.5)
    for b in range(8, 20, 2):
        T.add(clack(b % 8), T.t(b), 0.08, 0.5, 0.7)
        T.add(clack((b + 1) % 8), T.t(b, 0.25), 0.07, 0.5, 0.7)
    for k in range(48):
        T.add(cimbalom(hz("A4"), 0.2), T.t(14, k * 0.25), 0.04, -0.3, 0.6, 0.003)

    H = ["Bb", "F", "C", "Dm"] * 3
    for b in range(20, 32):
        g = 0.1 + 0.3 * (b - 20) / 12
        for beat in (0, 0.25, 2, 2.25):
            T.add(clack((b + int(beat * 4)) % 8), T.t(b, beat), g, 0.2, 0.4)
    motif(T, strings, VOLKOV, "D4", 20, scale=2.0, gain=0.4, verb=0.5, a=0.2)
    motif(T, strings, VOLKOV, "D4", 24, scale=2.0, gain=0.4, verb=0.5, a=0.2)
    motif(T, strings, VOLKOV, "D5", 28, scale=2.0, gain=0.35, verb=0.5, a=0.2)
    pads(T, pad, H, 20, 0.16, cutoff=1100.0)
    pads(T, choir, H[4:], 24, 0.25, base=50)
    bassline(T, bass_long, H, 20, 0.28)
    groove(T, 24, 8, [(low_taiko, [0, 2.5], 0.4, 0, 0.5)])
    T.add(horn(3.0), T.t(28), 0.12, -0.4, 0.8)
    T.add(riser(T.dur(8)), T.t(30), 0.22)

    T.add(shot(1), T.t(32), 0.8, 0.2, 0.9)

    G = ["Dm", "Bb", "Gm", "A"] * 3
    pads(T, choir, G, 33, 0.25, vowel="u", base=50)
    pads(T, strings, G, 33, 0.22, a=2.0, r=2.0)
    bassline(T, bass_long, G, 33, 0.22)
    motif(T, musicbox, VOLKOV, "D5", 36, scale=2.0, gain=0.22, pan=0.3, verb=0.7, wobble=40.0)
    motif(T, musicbox, VOLKOV[:-2], "D5", 40, scale=2.0, gain=0.2, pan=0.3, verb=0.8, wobble=70.0)

    F = PROG_A + PROG_A[:4]
    T.add(boom(8), T.t(45), 0.6, 0, 0.5)
    groove(T, 45, 12, [(clack, [k * 0.5 for k in range(8)], 0.22, 0.2, 0.3),
                       (low_taiko, [0, 0.75, 1.5, 2, 3], 0.5, 0, 0.35), (snare, [1, 3], 0.3, 0, 0.25),
                       (kick, [0, 2], 0.45, 0, 0.1), (hat, [k * 0.5 + 0.25 for k in range(8)], 0.04, 0.4, 0.1)])
    bassline(T, pulse, F, 45, 0.3, hits=[(k * 0.5, 0.35) for k in range(8)], cutoff=700.0)
    pads(T, strings, F, 45, 0.22, trem=10.0)
    motif(T, brass, UCILEV, "D3", 45, gain=0.45)
    motif(T, reed, CALL, "D4", 47, gain=0.45)
    motif(T, brass, UCILEV_HOME, "D3", 49, gain=0.45)
    motif(T, reed, HOME, "D4", 51, gain=0.45)
    pads(T, choir, F[8:], 53, 0.28, base=50)
    motif(T, reed, CALL, "D4", 53, gain=0.45)
    motif(T, brass, UCILEV, "D3", 53, gain=0.4)
    motif(T, reed, HOME, "D4", 55, gain=0.45)
    motif(T, brass, UCILEV_HOME, "D3", 55, gain=0.4)

    T.add(boom(9), T.t(57), 0.7, 0, 0.6)
    T.add(horn(4.0), T.t(57, 2), 0.1, 0.5, 0.9)
    T.add(drone(hz("D2"), T.t(3) + 4), T.t(57), 0.2, verb=0.4)
    return T


# ---------------------------------------------------------------- 8. I Chose the Many (ending film)

def t8_i_chose_the_many():
    T = Track(44, 66, seed=88, verb_s=3.6, damp=4000, tail=7.0)
    T.add(fade(static(int(T.t(4) * SR), T.rng), 1, 1), 0, 0.05, verb=0)
    T.add(squelch(0), T.t(0, 1), 0.12, 0.2)
    T.add(fade(organ(hz("F2"), T.dur(14)), 2, 2), 0, 0.1, 0, 0.4)

    take = radio_take(T, 8, lambda s: (pads(s, organ, HYMN_CHORDS, 0, 0.4, base=48),
                                       motif(s, reed, VASILE + VASILE_CADENCE, "F4", 0, gain=0.5)))
    T.add(take, T.t(4), 0.18, 0.2, 0.3)
    T.add(squelch(1), T.t(12), 0.12, 0.2)

    pads(T, organ, HYMN_CHORDS, 12, 0.28, base=48)
    pads(T, strings, HYMN_CHORDS, 12, 0.18, a=1.5)
    pads(T, choir, HYMN_CHORDS, 12, 0.18, vowel="o", base=48)
    bassline(T, bass_long, HYMN_CHORDS, 12, 0.25)
    motif(T, strings, VASILE + VASILE_CADENCE, "F4", 12, gain=0.45, verb=0.45, a=0.2)

    pads(T, strings, SOUR_CHORDS, 20, 0.22, a=1.5)
    pads(T, organ, SOUR_CHORDS[:4], 20, 0.18, base=48)
    pads(T, choir, SOUR_CHORDS[4:], 24, 0.2, vowel="u", base=48)
    bassline(T, bass_long, SOUR_CHORDS, 20, 0.25)
    motif(T, strings, VASILE + VASILE_TURN, "F4", 20, gain=0.42, verb=0.5, a=0.2)
    motif(T, cimbalom, VASILE_TURN[7:], "F5", 26, gain=0.2, pan=-0.3, verb=0.5)

    D = ["Dm", "Dm", "Bb", "A"] * 3
    pads(T, pad, D, 28, 0.2, cutoff=900.0)
    bassline(T, bass_long, D, 28, 0.25)
    motif(T, cimbalom, CALL, "D4", 28, gain=0.45, verb=0.5)
    motif(T, cimbalom, ANSWER, "D4", 30, gain=0.45, verb=0.5)
    motif(T, reed, CALL, "D4", 32, gain=0.45, verb=0.5)
    motif(T, reed, HOME, "D4", 34, gain=0.45, verb=0.5)
    pads(T, strings, D[4:], 32, 0.22)
    pads(T, choir, D[8:], 36, 0.25, base=50)
    motif(T, brass, CALL, "D3", 36, gain=0.4)
    motif(T, reed, CALL, "D5", 36, gain=0.35, pan=0.15)
    motif(T, brass, HOME, "D3", 38, gain=0.4)
    motif(T, reed, HOME, "D5", 38, gain=0.35, pan=0.15)
    groove(T, 36, 4, [(low_taiko, [0, (2.5, 0.5)], 0.4, 0, 0.5)])

    T.add(fade(wind(int(T.t(9) * SR), T.rng, 200, 700), T.t(3), 4), T.t(38), 0.1, verb=0.1)
    for n in ("D3", "A3"):
        T.add(fade(strings(hz(n), T.dur(16), a=1.0, r=3.0), 0, 6), T.t(40), 0.14, 0, 0.6)
    motif(T, cimbalom, [(0, 1), (7, 1), (6, 2)], "D4", 41, gain=0.4, verb=0.7)
    T.add(fade(reed(hz("G#4"), T.dur(6), a=0.3, r=2.0), 0, 2.5), T.t(41, 2), 0.25, 0.1, 0.7)
    T.add(horn(3.5), T.t(42, 2), 0.08, -0.5, 0.9)
    return T


# ---------------------------------------------------------------- 9-12: the new cues
# These four carry their own themes, keys, meters and grooves on purpose: none of
# the leitmotifs above, no 16th pulse bass, no cimbalom 16ths, no taiko gallop.

def bars_of(*phrases):
    return [n for p in phrases for n in p]


def roots(T, inst, prog, bar, hits, gain, base=31, pan=0.0, verb=0.1, fifth_on=(), **kw):
    """Root (or fifth, on the listed hit indexes) of each bar's chord at the given beats."""
    for i, sym in enumerate(prog):
        r = chord(sym, base)[0]
        for k, (beat, length) in enumerate(hits):
            m = r + 7 if k in fifth_on else r
            T.add(inst(hz(m), T.dur(length), **kw), T.t(bar + i, beat), gain, pan, verb, 0.003)


def stabs(T, inst, prog, bar, hits, gain, base=40, pan=0.0, verb=0.2, **kw):
    """One voicing per hit: power chords take the root, anything else the whole chord."""
    for i, sym in enumerate(prog):
        notes = chord(sym, base)
        if inst is power:
            notes = notes[:1]
        for beat, length in hits:
            for m in notes:
                T.add(inst(hz(m), T.dur(length), **kw), T.t(bar + i, beat), gain / len(notes) ** 0.5, pan, verb, 0.003)


def keys(T, notes, root, bar, beat=0.0, gain=0.4, vel=0.7, pan=0.1, verb=0.4, scale=1.0):
    motif(T, piano, notes, root, bar, beat, scale, gain, pan, verb, 1.0, 0.008, vel=vel)


def lh(T, prog, bar, gain=0.2, pattern=("r", "5", "R", "3", "R", "5"), step=0.5, base=39, vel=0.5):
    """Left-hand broken chords, each note left ringing like the pedal is down."""
    for i, sym in enumerate(prog):
        c = chord(sym, base)
        r = c[0]
        tone = {"r": r, "5": r + 7, "R": r + 12, "9": r + 14, "3": c[1] + 12}
        for k in range(int(round(T.beats / step))):
            m = tone[pattern[k % len(pattern)]]
            T.add(piano(hz(m), T.dur(T.beats - k * step), vel), T.t(bar + i, k * step), gain, -0.25 + 0.05 * k, 0.45, 0.006)


def square_blip(f, dur):
    n = int(dur * SR)
    return square(f, n) * env(n, 0.002, 0.05, 0.4, 0.05)


# ---------------------------------------------------------------- 9. Fallow Ground (M7, the raid)
# 7/8 (2+2+3), G harmonic minor: accordion and fiddle over distorted guitar, the barn bell ringing.

AKSAK_A = [(7, 1), (8, .5), (7, .5), (3, .5), (2, .5), (0, .5)]
AKSAK_B = [(0, .5), (2, .5), (3, .5), (5, .5), (7, 1), (3, .5)]
AKSAK_C = [(8, 1), (7, .5), (6, .5), (7, 1.5)]
AKSAK_D = [(3, .5), (2, .5), (0, .5), (-1, .5), (0, 1.5)]
AKSAK_E = [(12, .5), (10, .5), (8, .5), (7, .5), (8, 1), (7, .5)]
AKSAK_F = [(5, .5), (3, .5), (2, 1), (0, 1.5)]
RAID = bars_of(AKSAK_A, AKSAK_B, AKSAK_C, AKSAK_D, AKSAK_E, AKSAK_C, AKSAK_F, AKSAK_D)
RAID_G = ["Gm", "Cm", "D", "Gm", "Eb", "Cm", "D7", "Gm"]
RAID_A = ["Am", "Dm", "E", "Am", "F", "Dm", "E7", "Am"]
GROUPS = ((0, 1), (1, 1), (2, 1.5))


def aksak_kit(T, bar, bars, gain=1.0, full=True):
    parts = [(kick, [0, 2, (3, 0.5)], 0.5 * gain, 0, 0.08), (snare, [1, (2.5, 0.7)], 0.3 * gain, 0, 0.25),
             (clap, [1], 0.12 * gain, 0.1, 0.3)]
    if full:
        parts.append((hat, [(k * 0.5, 1.0 if k in (0, 2, 4) else 0.5) for k in range(7)], 0.05 * gain, 0.4, 0.08))
        parts.append((tamb, [0.5, 1.5, 3], 0.05 * gain, -0.4, 0.15))
    groove(T, bar, bars, parts)


def tom_fill(T, bar, gain=0.4):
    for k, (beat, f0) in enumerate(((2, 150.0), (2.5, 125.0), (3, 100.0))):
        T.add(tom(k, f0), T.t(bar, beat), gain, (k - 1) * 0.4, 0.3)


def t9_fallow_ground():
    T = Track(76, 168, beats=3.5, seed=99, verb_s=2.4, damp=4800, tail=5.0)
    T.add(fade(fire(T.n, T.rng), 3, 6), 0, 0.1, verb=0.05)
    for b in range(0, 8, 2):
        T.add(bell(hz("G4"), b), T.t(b), 0.18, 0.3, 0.6)
    T.add(fade(reese(hz("G1"), T.dur(28), 300.0), 1.5, 0.5), 0, 0.22, verb=0.05)
    for b in range(4, 8):
        groove(T, b, 1, [(tom, [0, 1, 2], 0.25 + 0.06 * (b - 4), 0, 0.3)])
    tom_fill(T, 7, 0.5)

    def verse(bar, prog, root, fiddle_on, gain=1.0, mute=False):
        up = midi(root) - midi("G4")
        aksak_kit(T, bar, 8, gain)
        roots(T, reese, prog, bar, GROUPS, 0.3 * gain, base=31 + up, fifth_on=(2,))
        stabs(T, power, prog, bar, [(b, l * 0.8) for b, l in GROUPS], 0.2 * gain, base=40 + up, mute=mute)
        motif(T, accordion, RAID, root, bar, gain=0.36 * gain, pan=-0.1, verb=0.3)
        if fiddle_on:
            motif(T, fiddle, RAID, midi(root) + 12, bar, gain=0.26 * gain, pan=0.2, verb=0.35)
        tom_fill(T, bar + 7, 0.45 * gain)

    T.add(boom(10), T.t(8), 0.55, 0, 0.5)
    verse(8, RAID_G, "G4", False, mute=True)
    verse(16, RAID_G, "G4", True)

    # Half-time break: guitar rings, the fiddle takes the tune at half speed over the fire.
    for i, sym in enumerate(RAID_G):
        T.add(power(hz(chord(sym, 40)[0]), T.dur(3.4)), T.t(24 + i), 0.16, 0, 0.35)
    groove(T, 24, 8, [(kick, [0], 0.45, 0, 0.1), (snare, [2], 0.25, 0, 0.35)])
    motif(T, fiddle, RAID[:len(RAID) // 2], "G4", 24, scale=2.0, gain=0.34, verb=0.45)
    for b in (24, 28):
        T.add(bell(hz("G4"), b), T.t(b), 0.12, 0.3, 0.6)
    T.add(riser(T.dur(7)), T.t(30), 0.25)
    tom_fill(T, 31, 0.55)

    T.add(boom(11), T.t(32), 0.65, 0, 0.5)
    for bar in (32, 40):
        verse(bar, RAID_G, "G4", True, 1.05)
        motif(T, brass, RAID, "G3", bar, gain=0.3, verb=0.3)

    # Call and answer: one bar of accordion, one bar of guitar and toms.
    aksak_kit(T, 48, 8, 0.9, full=False)
    for b in range(48, 56, 2):
        motif(T, accordion, (AKSAK_E if b % 4 == 0 else AKSAK_B), "G4", b, gain=0.38)
        for beat, l in GROUPS:
            T.add(power(hz(chord(RAID_G[(b - 48 + 1) % 8], 40)[0]), T.dur(l * 0.7)), T.t(b + 1, beat), 0.24, 0, 0.2)
        groove(T, b + 1, 1, [(tom, [0, 0.5, 1, 1.5, 2, 2.5, 3], 0.3, 0, 0.25)])
    roots(T, reese, RAID_G, 48, GROUPS, 0.28, fifth_on=(2,))
    T.add(riser(T.dur(7)), T.t(54), 0.28)
    tom_fill(T, 55, 0.6)

    # Up a step to A: the last push out of the yard.
    T.add(boom(12), T.t(56), 0.75, 0, 0.5)
    for bar in (56, 64):
        verse(bar, RAID_A, "A4", True, 1.1)
        motif(T, brass, RAID, "A3", bar, gain=0.32, verb=0.3)
        pads(T, choir, RAID_A, bar, 0.2, base=52)

    for beat in (0, 1, 2):
        T.add(power(hz("A2"), T.dur(0.6)), T.t(72, beat), 0.3, 0, 0.3)
        T.add(tom(beat, 90.0), T.t(72, beat), 0.5, 0, 0.3)
    T.add(power(hz("A2"), T.dur(6)), T.t(73), 0.26, 0, 0.5)
    T.add(boom(13), T.t(73), 0.7, 0, 0.6)
    T.add(bell(hz("A4"), 9), T.t(73), 0.2, 0.3, 0.7)
    return T


# ---------------------------------------------------------------- 10. Head of State (M8 Duty)
# 12/8 shuffle in E minor: horn fanfare, growl bass, a ticking clock; the coronation in E major, ending on C.

TR = 1 / 3
FANFARE = bars_of([(0, 1), (7, 1), (12, 4 * TR), (10, 2 * TR)], [(8, 1), (7, 2 * TR), (5, TR), (7, 2)],
                  [(0, 1), (7, 1), (12, 1), (15, 1)], [(14, 4 * TR), (12, 2 * TR), (11, 2)])
FANFARE_MAJOR = modal(FANFARE, (0, 2, 3, 5, 7, 8, 10, 11), (0, 2, 4, 5, 7, 9, 11, 11))
STATE_E = ["Em", "C", "Am", "B", "Em", "C", "D", "B"]
CROWN = ["E", "A", "C#m", "B", "E", "A", "C", "C"]
SHUFFLE = (0, 4 * TR, 8 * TR)
SHUFFLE_BASS = [(0, 5 * TR), (5 * TR, TR), (2, 2)]


def tick(T, bar, bars, gain=0.08):
    for b in range(bar, bar + bars):
        for k in range(4):
            T.add(rim(k), T.t(b, k), gain * (1.0 if k == 0 else 0.6), 0.35, 0.2)


def shuffle_kit(T, bar, bars, gain=1.0):
    groove(T, bar, bars, [(kick, [0, 5 * TR, 2, (3 + 2 * TR, 0.6)], 0.5 * gain, 0, 0.08),
                          (snare, [1, 3], 0.32 * gain, 0, 0.25),
                          (hat, [(k * TR, 1.0 if k % 3 == 0 else 0.45) for k in range(12)], 0.045 * gain, 0.4, 0.08)])
    for b in range(bar + 3, bar + bars, 4):
        for k, beat in enumerate((3, 3 + TR, 3 + 2 * TR)):
            T.add(tom(k, 140.0 - 25 * k), T.t(b, beat), 0.35 * gain, (k - 1) * 0.4, 0.3)


def state_band(T, bar, gain=1.0):
    shuffle_kit(T, bar, 8, gain)
    roots(T, reese, STATE_E, bar, SHUFFLE_BASS, 0.3 * gain, base=28)
    stabs(T, brass, STATE_E, bar, [(b, 0.35) for b in SHUFFLE], 0.22 * gain, base=52, bright=2600.0, a=0.01, r=0.12)


def t10_head_of_state():
    T = Track(50, 100, seed=110, verb_s=3.2, damp=4400, tail=6.0)
    T.add(fade(rotor(int(T.t(22) * SR), T.rng, 5.8), 4, 3), 0, 0.13, 0.1, 0.12)
    tick(T, 0, 4)
    for b in range(4):
        T.add(timpani(hz("E2"), b), T.t(b), 0.25 + 0.05 * b, 0, 0.4)
    T.add(fade(reese(hz("E1"), T.dur(16), 300.0), 2, 0.3), 0, 0.22, verb=0.05)

    # The mansion: shuffle kit, brass stabs, the fanfare low in the strings, then on horns.
    T.add(boom(15), T.t(4), 0.6, 0, 0.5)
    state_band(T, 4)
    state_band(T, 12)
    for bar in (4, 8):
        motif(T, strings, FANFARE, "E3", bar, gain=0.34, verb=0.35, a=0.08)
    for bar in (12, 16):
        motif(T, brass, FANFARE, "E3", bar, gain=0.48, verb=0.3)
    motif(T, strings, FANFARE, "E5", 16, gain=0.24, verb=0.4, a=0.05)

    # The chase: rotor up front, the fanfare an octave up, choir, triplet square arp.
    T.add(boom(16), T.t(20), 0.7, 0, 0.5)
    T.add(fade(rotor(int(T.t(9) * SR), T.rng, 6.4), 0.5, 1), T.t(20), 0.14, -0.2, 0.12)
    state_band(T, 20, 1.1)
    arp(T, square_blip, STATE_E, 20, 0.04, step=TR, length=0.2, pattern=("R", "5", "3"), base=52, pan=0.3)
    pads(T, choir, STATE_E, 20, 0.26, base=52)
    for bar in (20, 24):
        motif(T, brass, FANFARE, "E4", bar, gain=0.42, verb=0.3)
        motif(T, strings, FANFARE, "E5", bar, gain=0.3, verb=0.35, a=0.05)
    T.add(riser(T.dur(4)), T.t(27), 0.25)

    # The crash, then the ridge: wind, the clock, the fanfare alone on the piano.
    T.add(boom(17), T.t(28), 0.6, 0, 0.6)
    T.add(shot(2), T.t(28), 0.35, 0.2, 0.7)
    T.add(fade(static(int(T.t(2) * SR), T.rng), 0.2, 3), T.t(28, 1), 0.05, verb=0)
    T.add(fade(wind(int(T.t(10) * SR), T.rng, 300, 1100), 3, 2), T.t(29), 0.14, verb=0.1)
    tick(T, 30, 8, 0.07)
    for nn in ("E2", "B2"):
        T.add(fade(strings(hz(nn), T.dur(32), a=2.5, r=1.0, cutoff=1300.0), 0, 2), T.t(30), 0.1, 0, 0.5)
    keys(T, FANFARE, "E4", 30, gain=0.3, vel=0.5, scale=2.0, verb=0.6)
    T.add(squelch(2), T.t(37, 3), 0.1, -0.3)

    T.add(shot(3), T.t(38), 0.9, 0.1, 0.9)
    T.add(boom(18), T.t(38), 0.55, 0, 0.6)

    # The coronation: the fanfare in E major on organ and horns, ending on a C chord that never comes home.
    T.add(fade(crowd(int(T.t(12) * SR), T.rng), 3, 6), T.t(39), 0.05, verb=0.3)
    pads(T, organ, CROWN, 39, 0.3, base=52)
    pads(T, strings, CROWN, 39, 0.2, a=1.0)
    roots(T, bass_long, CROWN, 39, [(0, 4)], 0.28, base=40, verb=0.1)
    motif(T, brass, FANFARE_MAJOR, "E3", 39, gain=0.46, verb=0.35)
    motif(T, brass, FANFARE_MAJOR[:8] + [(12, 4), (12, 4)], "E3", 43, gain=0.46, verb=0.35)
    groove(T, 39, 6, [(snare, [0, (2 * TR, 0.5), 1, 2, (2 + 2 * TR, 0.5), 3], 0.22, 0, 0.2),
                      (lambda v: timpani(hz("E2"), v), [0, 2], 0.3, 0, 0.3)])
    for nn in ("C3", "G3", "C4", "E4"):
        T.add(fade(strings(hz(nn), T.dur(18), a=0.8, r=3.0), 0, 6), T.t(45), 0.1, 0, 0.6)
    T.add(fade(organ(hz("C3"), T.dur(16)), 0, 5), T.t(45), 0.12, 0, 0.5)
    return T


# ---------------------------------------------------------------- 11. Old Friends (M8 Revenge)
# A western showdown in A minor: whistle, twangy guitar, trumpet, whip and bell; the chase up in B minor.

SHOWDOWN = bars_of([(7, 2), (8, .5), (7, .5), (5, .5), (3, .5)], [(5, 3), (None, 1)],
                   [(3, 1), (5, .5), (7, .5), (10, 2)], [(8, 1), (7, 1), (0, 2)])
RIFF = bars_of([(0, .5), (None, .25), (0, .25), (3, .5), (5, .5), (7, 1), (5, .5), (3, .5)],
               [(0, .5), (None, .25), (0, .25), (3, .5), (5, .5), (6, .5), (5, .5), (3, .5), (-2, .5)])
DUST_A = ["Am", "Am", "F", "E", "Dm", "Am", "E", "Am"]
DUST_B = ["Bm", "Bm", "G", "F#", "Em", "Bm", "F#", "Bm"]


def west_kit(T, bar, bars, gain=1.0, chase=False):
    kicks = [0, 1, 2, 3] if chase else [0, 1.5, 2.5]
    groove(T, bar, bars, [(kick, kicks, 0.48 * gain, 0, 0.08), (snare, [1, 3], 0.3 * gain, 0, 0.3),
                          (whip, [3], 0.1 * gain, 0.3, 0.4),
                          (tamb, [(k * 0.5, 1.0 if k % 2 else 0.5) for k in range(8)], 0.06 * gain, -0.35, 0.15)])


def t11_old_friends():
    T = Track(68, 120, seed=121, verb_s=3.4, damp=4200, tail=7.0)
    T.add(fade(wind(int(T.t(12) * SR), T.rng, 250, 900), 3, 3), 0, 0.12, verb=0.1)
    for b in range(0, 8, 2):
        T.add(bell(hz("A3"), b), T.t(b), 0.14, -0.3, 0.6)
    for b in range(8):
        T.add(pluck(hz("A2"), T.dur(3.5), 0.4, 0.35), T.t(b), 0.24, -0.2, 0.5)
    for nn in ("A2", "E3"):
        T.add(fade(strings(hz(nn), T.dur(32), a=3.0, r=1.0, cutoff=1300.0), 0, 2), 0, 0.08, 0, 0.5)
    motif(T, whistle, SHOWDOWN, "A5", 0, scale=2.0, gain=0.3, pan=0.15, verb=0.6, human=0.01)

    T.add(shot(4), T.t(8), 0.75, -0.2, 0.9)
    T.add(shot(5), T.t(8, 2.5), 0.55, 0.3, 0.9)

    # The trap: trumpet over twang riff and the western beat.
    T.add(boom(19), T.t(8), 0.55, 0, 0.5)
    for bar in (8, 16):
        west_kit(T, bar, 8)
        for k in range(0, 8, 2):
            motif(T, pluck, RIFF, "A2", bar + k, gain=0.3, pan=-0.25, verb=0.35, bright=0.7, twang=0.15)
        roots(T, bass_long, DUST_A, bar, [(0, 1.5), (1.5, 0.5), (2, 2)], 0.28, base=33)
        stabs(T, power, DUST_A, bar, [(0, 1.2), (2.5, 1.2)], 0.12, base=45, mute=True)
    motif(T, brass, SHOWDOWN + SHOWDOWN, "A4", 8, gain=0.42, verb=0.35, bright=2800.0)
    motif(T, fiddle, SHOWDOWN, "A4", 16, gain=0.24, pan=0.25, verb=0.4)
    for b in (8, 12, 16, 20):
        T.add(choir(hz("A3"), 0.25, "a", 0.01, 0.15), T.t(b), 0.2, 0, 0.4)

    # The gantry: six rounds, each one quieter; the whistle alone.
    T.add(boom(20), T.t(24), 0.5, 0, 0.6)
    for b in (24, 26, 28, 30):
        T.add(bell(hz("A3"), b), T.t(b), 0.14, -0.3, 0.6)
    for nn in ("A2", "E3", "C4"):
        T.add(fade(strings(hz(nn), T.dur(32), a=1.5, r=1.0, cutoff=1600.0), 0, 2), T.t(24), 0.08, 0, 0.5)
    for k, (bar, beat) in enumerate(((26, 0), (26, 2.5), (27, 2), (28, 1), (29, 0), (30, 2))):
        T.add(shot(6 + k), T.t(bar, beat), 0.72 - 0.08 * k, 0.1, 0.8)
    motif(T, whistle, SHOWDOWN[:5], "A5", 28, gain=0.26, verb=0.7)
    T.add(riser(T.dur(6)), T.t(30, 2), 0.25)

    # The tractor chase: four on the floor, riff doubled by fiddle, trumpet melody, up to B minor.
    def chase(bar, prog, root, gain=1.0):
        up = midi(root + "2") - midi("A2")
        west_kit(T, bar, 8, gain, chase=True)
        for k in range(0, 8, 2):
            motif(T, pluck, RIFF, root + "2", bar + k, gain=0.3 * gain, pan=-0.25, verb=0.3, bright=0.8, twang=0.1)
            motif(T, fiddle, RIFF, root + "4", bar + k, gain=0.14 * gain, pan=0.3, verb=0.3)
        roots(T, bass_long, prog, bar, [(0, 1), (1, 1), (2, 1), (3, 1)], 0.28 * gain, base=33 + up)
        stabs(T, power, prog, bar, [(0, 0.4), (1.5, 0.4), (2.5, 1.2)], 0.16 * gain, base=45 + up)
        motif(T, brass, SHOWDOWN + SHOWDOWN, root + "4", bar, gain=0.4 * gain, verb=0.3, bright=2800.0)
        motif(T, whistle, SHOWDOWN + SHOWDOWN, root + "5", bar, gain=0.16 * gain, pan=0.2, verb=0.4)
        for b in range(bar, bar + 8, 4):
            T.add(choir(hz(midi(root + "3")), 0.25, "a", 0.01, 0.15), T.t(b), 0.22, 0, 0.4)

    T.add(boom(21), T.t(32), 0.7, 0, 0.5)
    chase(32, DUST_A, "A")
    T.add(horn(2.0), T.t(38), 0.1, 0.5, 0.8)
    T.add(boom(22), T.t(40), 0.75, 0, 0.5)
    chase(40, DUST_B, "B", 1.05)
    chase(48, DUST_B, "B", 1.1)
    T.add(horn(3.0), T.t(52), 0.12, 0.5, 0.8)
    T.add(riser(T.dur(6)), T.t(54, 2), 0.3)

    # The barrier, then the train: rail clacks slowing, the whistle tune slow over bell and strings.
    T.add(boom(23), T.t(56), 0.85, 0, 0.6)
    T.add(metal(3), T.t(56), 0.45, 0.2, 0.6)
    for b in range(56, 66):
        g = 0.2 * max(0.15, 1 - (b - 56) / 10)
        T.add(clack(b % 8), T.t(b), g, 0.3, 0.5)
        T.add(clack((b + 3) % 8), T.t(b, 0.25), g * 0.9, 0.3, 0.5)
    T.add(horn(4.5), T.t(57), 0.12, -0.3, 0.9)
    pads(T, strings, ["Am", "F", "C", "E", "Am", "F", "E", "Am"], 58, 0.16, a=2.0, r=2.0)
    motif(T, whistle, SHOWDOWN, "A5", 58, scale=2.0, gain=0.28, verb=0.65)
    for b in (58, 62):
        T.add(bell(hz("A3"), b), T.t(b), 0.12, -0.3, 0.6)
    T.add(pluck(hz("A2"), T.dur(8), 0.5, 0.35), T.t(66), 0.26, -0.2, 0.6)
    T.add(pluck(hz("B3"), T.dur(8), 0.5, 0.35), T.t(66, 0.1), 0.18, 0.2, 0.6)
    return T


# ---------------------------------------------------------------- 12. Gabi, Seby, Darius (outro)
# Solo piano in 3/4, E-flat major turning to C minor and back. Strings only under the fullest pass.

OUT_A = bars_of([(4, 1.5), (2, .5), (0, 1)], [(7, 1.5), (4, .5), (2, 1)], [(9, 1.5), (7, .5), (4, 1)], [(5, 2), (0, 1)],
                [(5, 1.5), (4, .5), (2, 1)], [(2, 1), (7, 1), (5, 1)], [(4, 2), (2, .5), (0, .5)], [(0, 3)])
OUT_B = bars_of([(7, 1), (8, 1), (7, 1)], [(3, 2), (2, 1)], [(0, 1), (2, 1), (3, 1)], [(2, 3)],
                [(8, 1), (10, 1), (8, 1)], [(7, 2), (5, 1)], [(3, 1), (2, 1), (-1, 1)], [(0, 3)])
OUT_A_CH = ["Eb", "Gm", "Cm", "Ab", "Fm", "Bb", "Eb", "Eb"]
OUT_B_CH = ["Cm", "Ab", "Eb", "Bb", "Ab", "Fm", "G", "Cm"]


def t12_gabi_seby_darius():
    T = Track(48, 72, beats=3, seed=132, verb_s=3.8, damp=3600, tail=8.0, target_db=-16.0)
    lh(T, OUT_A_CH, 0, 0.2)
    keys(T, OUT_A, "Eb5", 0, gain=0.38, vel=0.6)

    lh(T, OUT_A_CH, 8, 0.2, vel=0.55)
    keys(T, OUT_A, "Eb5", 8, gain=0.36, vel=0.65)
    keys(T, OUT_A, "Eb4", 8, gain=0.16, vel=0.5, pan=-0.05)

    lh(T, OUT_B_CH, 16, 0.2, base=36)
    keys(T, OUT_B, "C5", 16, gain=0.38, vel=0.62)

    lh(T, OUT_A_CH, 24, 0.2, vel=0.6)
    keys(T, OUT_A, "Eb5", 24, gain=0.38, vel=0.7)
    keys(T, OUT_A, "Eb6", 24, gain=0.18, vel=0.6, pan=0.25)

    # The fullest pass: chords on every beat, melody in octaves, strings and a soft timpani.
    T.add(timpani(hz("C2")), T.t(32), 0.22, 0, 0.6)
    lh(T, OUT_B_CH, 32, 0.22, base=36, vel=0.7)
    for i, sym in enumerate(OUT_B_CH):
        for beat in (1, 2):
            for m in chord(sym, 55):
                T.add(piano(hz(m), T.dur(1), 0.5), T.t(32 + i, beat), 0.06, 0.15, 0.4, 0.006)
    keys(T, OUT_B, "C5", 32, gain=0.4, vel=0.8)
    keys(T, OUT_B, "C6", 32, gain=0.2, vel=0.7, pan=0.25)
    pads(T, strings, OUT_B_CH, 32, 0.14, a=1.2, r=2.0)
    roots(T, bass_long, OUT_B_CH, 32, [(0, 3)], 0.12, base=36)

    # Alone again: the first line once more, slower, and an A-flat chord left hanging.
    lh(T, OUT_A_CH[:6], 40, 0.17, vel=0.45)
    keys(T, OUT_A[:14], "Eb5", 40, gain=0.32, vel=0.5, scale=1.1)
    for m in (44, 51, 58, 63, 70):
        T.add(piano(hz(m), T.dur(14), 0.4), T.t(46), 0.12, 0.1, 0.55, 0.01)
    return T


# ---------------------------------------------------------------- 13-20: expanded campaign cues
# Written to match 01-12's craft: full multi-act arcs, chord-locked melodies, stereo staging,
# and Acaristan's signature acoustic/orchestral/industrial palette.

def fill4(T, bar, gain=0.42):
    """4/4 tom turnaround into a downbeat."""
    for k, (beat, f0) in enumerate(((2.5, 150.0), (3.0, 125.0), (3.5, 98.0))):
        T.add(tom(k, f0), T.t(bar, beat), gain, (k - 1) * 0.35, 0.32)


def acoustic_arp(T, prog, bar, gain=0.20, pattern=("r", "5", "R", "3", "R", "5"),
                 step=0.5, base=43, length=1.35, bright=0.50, pan=-0.18, verb=0.40):
    """Fingerpicked acoustic guitar broken chords with natural panning drift."""
    for i, sym in enumerate(prog):
        c = chord(sym, base)
        r = c[0]
        tone = {"r": r, "5": r + 7, "R": r + 12, "9": r + 14, "3": c[1] + 12, "5^": r + 19}
        for k in range(int(round(T.beats / step))):
            m = tone[pattern[k % len(pattern)]]
            p = pan + 0.04 * (k % 4 - 1.5)
            g = gain * (1.0 if k == 0 else (0.88 if k % 2 == 0 else 0.72))
            T.add(acoustic(hz(m), T.dur(length), bright), T.t(bar + i, k * step), g, p, verb, 0.006)


# ---------------------------------------------------------------- 13. Wet Concrete (Early Combat, M1-M3 / M8 Trap)
# Gritty 4/4 Eastern-European urban ambush in C# minor: rain, taut pulse/reese, power chugs, cello, fiddle & brass.

CONC_A = ["C#m", "C#m", "A", "G#7", "C#m", "F#m", "A", "G#"]
CONC_B = ["A", "B", "C#m", "C#m", "F#m", "C#m", "A", "G#7"]
CONC_MEL_A = bars_of(
    [(0, 1.0), (3, .5), (7, 1.0), (5, .5), (3, 1.0)],
    [(2, .5), (3, .5), (0, 2.0), (None, 1.0)],
    [(8, 1.0), (7, .5), (8, .5), (12, 1.5), (8, .5)],
    [(7, 1.5), (5, .5), (2, 1.0), (None, 1.0)],
    [(0, 1.0), (3, .5), (7, 1.0), (8, .5), (7, 1.0)],
    [(12, 1.0), (10, .5), (8, 1.0), (5, 1.5)],
    [(8, 1.0), (7, .5), (5, .5), (3, 1.5), (2, .5)],
    [(2, 1.0), (-1, 1.0), (2, .5), (7, 1.5)],
)
CONC_MEL_B = bars_of(
    [(12, 1.5), (15, .5), (12, 1.0), (8, 1.0)],
    [(14, 1.5), (12, .5), (10, 2.0)],
    [(15, 1.0), (14, .5), (12, .5), (7, 1.5), (10, .5)],
    [(12, 2.5), (None, 1.5)],
    [(12, 1.0), (10, .5), (8, 1.0), (5, 1.5)],
    [(7, 1.5), (5, .5), (3, 1.0), (0, 1.0)],
    [(3, 1.5), (5, .5), (8, 1.5), (7, .5)],
    [(7, 2.0), (11, 1.0), (None, 1.0)],
)


def t13_wet_concrete():
    T = Track(56, 114, seed=133, verb_s=2.6, damp=4400, tail=6.0)
    T.add(fade(rain(T.n, T.rng), 2, 6), 0, 0.14, verb=0.04)
    T.add(fade(hum(T.n, T.rng), 3, 5), 0, 0.018, verb=0)
    T.add(drone(hz("C#2"), T.t(32)), 0, 0.18, verb=0.25)

    # Bars 0-7: rain on concrete, taut pulsing bass, cimbalom tension ticks, industrial hits.
    pulse8 = [(k * 0.5, 0.42) for k in range(8)]
    pulse16 = [(k * 0.25, 0.22) for k in range(16)]
    bassline(T, pulse, CONC_A, 0, 0.26, hits=pulse8, base=37, cutoff=480.0)
    for b in range(8):
        for k in range(8):
            T.add(cimbalom(hz("C#5" if k % 2 == 0 else "G#4"), 0.18, 0.7),
                  T.t(b, k * 0.5), 0.04 + 0.008 * b, 0.32, 0.45, 0.003)
    groove(T, 0, 4, [(sub_kick, [0, 2.5], 0.36, 0, 0.12), (rim, [1, 3], 0.07, -0.3, 0.3)])
    groove(T, 4, 4, [(sub_kick, [0, 1.5, 2.5], 0.44, 0, 0.1),
                     (low_taiko, [0, 2], 0.34, 0, 0.4),
                     (metal, [3.5], 0.10, -0.45, 0.45),
                     (hat, [k * 0.5 for k in range(8)], 0.04, 0.38, 0.08)])
    fill4(T, 7, 0.46)

    def combat_kit(bar, bars, gain=1.0, heavy=False):
        parts = [
            (sub_kick, [0, 1.5, 2, (2.75, 0.65)], 0.50 * gain, 0, 0.08),
            (ind_snare, [1, 3], 0.36 * gain, 0, 0.24),
            (low_taiko, [0, 2, (3.5, 0.65)], (0.44 if heavy else 0.34) * gain, 0, 0.38),
            (hat, [(k * 0.25, 1.0 if k % 2 == 0 else 0.45) for k in range(16)] if heavy
             else [(k * 0.5, 1.0 if k % 2 == 0 else 0.55) for k in range(8)], 0.048 * gain, 0.38, 0.08),
        ]
        if heavy:
            parts.append((metal, [1.5, 3.75], 0.10 * gain, -0.42, 0.38))
        groove(T, bar, bars, parts)

    # Bars 8-15: contact — full groove, muted power chugs, cello & warm stereo analog lead.
    T.add(boom(0), T.t(8), 0.62, 0, 0.5)
    combat_kit(8, 8, 1.0)
    bassline(T, pulse, CONC_A, 8, 0.28, hits=pulse8, base=37, cutoff=720.0)
    roots(T, reese, CONC_A, 8, [(0, 2.2), (2.5, 1.4)], 0.22, base=25, cutoff=560.0)
    stabs(T, power, CONC_A, 8, [(0, 0.5), (1.5, 0.5), (2, 0.5), (3.5, 0.4)], 0.16, base=37, mute=True)
    motif(T, cello, CONC_MEL_A, "C#3", 8, gain=0.38, pan=-0.16, verb=0.35)
    motif(T, analog_lead, CONC_MEL_A, "C#4", 8, gain=0.22, pan=0.14, verb=0.35, bright=1350.0)

    # Bars 16-23: firefight intensifies — strings tremolo, brass low octave, fiddle slashing above.
    combat_kit(16, 8, 1.05, heavy=True)
    bassline(T, pulse, CONC_A, 16, 0.30, hits=pulse16, base=37, cutoff=860.0)
    roots(T, reese, CONC_A, 16, [(0, 2.2), (2.5, 1.4)], 0.24, base=25, cutoff=680.0)
    stabs(T, power, CONC_A, 16, [(0, 0.6), (1.5, 0.5), (2, 0.6)], 0.18, base=37, mute=True)
    pads(T, strings, CONC_A, 16, 0.22, base=49, trem=10.5)
    motif(T, brass, CONC_MEL_A, "C#3", 16, gain=0.40, pan=-0.08, verb=0.32, bright=2000.0)
    motif(T, fiddle, CONC_MEL_A, "C#4", 16, gain=0.26, pan=0.24, verb=0.38)
    fill4(T, 23, 0.48)

    # Bars 24-31: smoke & reload — dramatic drop to heartbeat, icy glass fifths, brooding solo cello.
    T.add(boom(1), T.t(24), 0.52, 0, 0.6)
    for n, p_ in (("C#5", -0.35), ("G#5", 0.35)):
        T.add(fade(glass(hz(n), T.dur(32)), 0.5, 2.0), T.t(24), 0.05, p_, 0.6)
    heartbeat(T, 24, 6, 0.32)
    groove(T, 24, 6, [(rim, [k * 0.5 for k in range(8)], 0.035, 0.32, 0.22)])
    pads(T, strings, CONC_A, 24, 0.18, base=49, a=1.0, r=1.4, cutoff=1800.0)
    motif(T, cello, CONC_MEL_A, "C#3", 24, gain=0.36, pan=-0.12, verb=0.48)
    for k in range(16):
        T.add(ind_snare(k % 8), T.t(31, k * 0.25), 0.06 + 0.018 * k, 0, 0.25)
    T.add(riser(T.dur(8)), T.t(30), 0.26, 0, 0.3)

    # Bars 32-39: counterattack (CONC_B) — open power chords, soaring fiddle & brass theme B.
    T.add(boom(2), T.t(32), 0.72, 0, 0.5)
    combat_kit(32, 8, 1.08, heavy=True)
    bassline(T, pulse, CONC_B, 32, 0.30, hits=pulse16, base=37, cutoff=920.0)
    roots(T, reese, CONC_B, 32, [(0, 2.4), (2.5, 1.4)], 0.26, base=25, cutoff=760.0)
    stabs(T, power, CONC_B, 32, [(0, 1.8), (2, 1.8)], 0.20, base=37)
    pads(T, strings, CONC_B, 32, 0.24, base=49, trem=11.0)
    motif(T, brass, CONC_MEL_B, "C#3", 32, gain=0.42, verb=0.32, bright=2300.0)
    motif(T, fiddle, CONC_MEL_B, "C#4", 32, gain=0.28, pan=0.22, verb=0.38)
    motif(T, analog_lead, CONC_MEL_B, "C#4", 32, gain=0.18, pan=-0.20, verb=0.35, bright=1600.0)
    fill4(T, 39, 0.52)

    # Bars 40-47: climax — full ensemble + choir + octave brass/fiddle/strings back on CONC_A.
    T.add(boom(3), T.t(40), 0.75, 0, 0.5)
    combat_kit(40, 8, 1.12, heavy=True)
    bassline(T, pulse, CONC_A, 40, 0.32, hits=pulse16, base=37, cutoff=960.0)
    roots(T, reese, CONC_A, 40, [(0, 2.4), (2.5, 1.4)], 0.26, base=25, cutoff=820.0)
    stabs(T, power, CONC_A, 40, [(0, 1.8), (2, 1.8)], 0.22, base=37)
    pads(T, choir, CONC_A, 40, 0.26, base=49)
    pads(T, strings, CONC_A, 40, 0.24, base=49, trem=11.5)
    arp(T, cimbalom, CONC_A, 40, 0.13, pan=-0.28, verb=0.35, base=49)
    motif(T, brass, CONC_MEL_A, "C#3", 40, gain=0.44, verb=0.32, bright=2400.0)
    motif(T, fiddle, CONC_MEL_A, "C#5", 40, gain=0.26, pan=0.22, verb=0.38)
    motif(T, cello, CONC_MEL_A, "C#3", 40, gain=0.26, pan=-0.18, verb=0.35)

    # Bars 48-55: aftermath coda — big impact, rain returns, dying cimbalom and distant shot.
    T.add(boom(4), T.t(48), 0.78, 0, 0.65)
    T.add(low_taiko(2), T.t(48), 0.65, 0, 0.65)
    for n in ("C#3", "G#3", "C#4"):
        T.add(fade(strings(hz(n), T.dur(28), a=0.8, r=3.5, cutoff=1800.0), 0, 5), T.t(48), 0.13, 0, 0.55)
    for b in range(48, 53):
        arp(T, cimbalom, ["C#m"], b, 0.14 - 0.025 * (b - 48), pan=-0.22, verb=0.5, base=49)
    T.add(shot(0), T.t(52, 2), 0.34, 0.35, 0.85)
    return T


# ---------------------------------------------------------------- 14. After Hours (M5 Quiet - Martial Law)
# Rain-soaked 4/4 Eastern-European neo-noir ballad in F# minor: epiano, stereo vibra, woody upright bass,
# silky brush snare, smoky noir_horn & expressive solo cello.

AH_A = ["F#m9", "Dmaj7", "Bm7", "C#7b9", "F#m9", "Emaj7", "Dmaj7", "C#7"]
AH_B = ["Bm7", "E", "A", "F#m9", "Dmaj7", "Bm7", "G#dim", "C#7"]
AH_MEL_A = bars_of(
    [(7, 2.0), (3, 1.0), (2, 1.0)],
    [(7, 1.5), (3, .5), (2, 1.0), (0, 1.0)],
    [(5, 1.5), (3, 1.0), (2, .5), (0, 1.0)],
    [(2, 1.5), (0, .5), (-1, 1.5), (None, .5)],
    [(0, 1.0), (3, 1.0), (7, 1.5), (10, .5)],
    [(10, 1.5), (9, 1.0), (7, .5), (5, 1.0)],
    [(8, 1.5), (7, 1.0), (3, 1.0), (2, .5)],
    [(2, 1.5), (5, .5), (2, 1.0), (-1, 1.0)],
)
AH_MEL_B = bars_of(
    [(12, 1.5), (10, .5), (8, 1.5), (5, .5)],
    [(10, 2.0), (7, 1.0), (5, 1.0)],
    [(10, 1.5), (7, 1.5), (3, 1.0)],
    [(2, 1.0), (3, 1.0), (7, 1.5), (None, .5)],
    [(12, 1.5), (10, .5), (8, 1.0), (7, 1.0)],
    [(8, 1.5), (5, 1.0), (3, 1.5)],
    [(8, 1.5), (5, 1.5), (2, 1.0)],
    [(7, 2.0), (5, .5), (2, .5), (-1, 1.0)],
)


def t14_after_hours():
    T = Track(44, 68, seed=144, verb_s=3.5, damp=3600, tail=7.0, target_db=-16.0)
    T.add(fade(rain(T.n, T.rng), 3, 6), 0, 0.14, verb=0.04)
    T.add(fade(hum(T.n, T.rng), 2, 4), 0, 0.016, verb=0)

    def noir_comp(prog, bar, gain):
        for i, sym in enumerate(prog):
            c = chord(sym, 54)
            for beat, g in ((0, 1.0), (2.5, 0.62)):
                for m in c[:4]:
                    T.add(epiano(hz(m), T.dur(2.2)), T.t(bar + i, beat), gain * g * 0.72, -0.22, 0.45, 0.008)
                    T.add(vibra(hz(m), T.dur(2.4)), T.t(bar + i, beat + 0.03), gain * g * 0.48, 0.24, 0.55, 0.008)

    def jazz_kit(bar, bars, gain=1.0):
        groove(T, bar, bars, [
            (brush, [1, (2.5, 0.65), 3], 0.16 * gain, 0.24, 0.32),
            (sub_kick, [0, (2.75, 0.7)], 0.26 * gain, 0, 0.12),
            (rim, [(1.5, 0.55), (3.5, 0.45)], 0.045 * gain, -0.28, 0.35),
        ])

    # Bars 0-7: midnight rain, smoky Rhodes/vibra chords, woody upright bass, brush entering bar 4.
    noir_comp(AH_A, 0, 0.095)
    roots(T, upright_bass, AH_A, 0, [(0, 1.9), (2, 1.0), (3, 0.9)], 0.28, base=30, fifth_on=(1,))
    jazz_kit(4, 4, 0.85)

    # Bars 8-15: smoky solo noir_horn over the rhythm section.
    noir_comp(AH_A, 8, 0.095)
    roots(T, upright_bass, AH_A, 8, [(0, 1.9), (2, 1.0), (3, 0.9)], 0.30, base=30, fifth_on=(1,))
    jazz_kit(8, 8, 1.0)
    motif(T, noir_horn, AH_MEL_A, "F#4", 8, gain=0.38, pan=0.14, verb=0.52)

    # Bars 16-23: strings swell in; solo cello takes the melody low while piano replies with delicate rain fills.
    noir_comp(AH_A, 16, 0.088)
    roots(T, upright_bass, AH_A, 16, [(0, 1.9), (2, 1.0), (3, 0.9)], 0.30, base=30, fifth_on=(1,))
    jazz_kit(16, 8, 1.0)
    pads(T, strings, AH_A, 16, 0.17, base=54, a=1.3, r=1.8, cutoff=2400.0)
    motif(T, cello, AH_MEL_A, "F#3", 16, gain=0.40, pan=-0.16, verb=0.48)
    for b in range(16, 24):
        c = chord(AH_A[b - 16], 66)
        for k, beat in enumerate((2.5, 3.0, 3.5)):
            T.add(piano(hz(c[k % len(c)]), T.dur(1.4), 0.45), T.t(b, beat), 0.09, 0.32, 0.58, 0.008)

    # Bars 24-31: the Printworks — emotional bridge AH_B, noir_horn & cello duet over lush strings & piano.
    noir_comp(AH_B, 24, 0.092)
    roots(T, upright_bass, AH_B, 24, [(0, 1.9), (2, 1.0), (3, 0.9)], 0.32, base=30, fifth_on=(1,))
    jazz_kit(24, 8, 1.05)
    pads(T, strings, AH_B, 24, 0.22, base=54, a=1.2, r=1.8)
    lh(T, AH_B, 24, 0.12, pattern=("r", "5", "R", "3", "R", "5", "R", "3"), step=0.5, base=42, vel=0.45)
    motif(T, noir_horn, AH_MEL_B, "F#4", 24, gain=0.38, pan=0.18, verb=0.52)
    motif(T, cello, AH_MEL_B, "F#3", 24, gain=0.30, pan=-0.20, verb=0.48)

    # Bars 32-39: last watch — warmest full pass of AH_A with gentle timpani swells and octave melodies.
    T.add(timpani(hz("F#2")), T.t(32), 0.22, 0, 0.6)
    T.add(timpani(hz("C#2")), T.t(35), 0.20, 0, 0.6)
    noir_comp(AH_A, 32, 0.092)
    roots(T, upright_bass, AH_A, 32, [(0, 1.9), (2, 1.0), (3, 0.9)], 0.32, base=30, fifth_on=(1,))
    jazz_kit(32, 8, 1.0)
    pads(T, strings, AH_A, 32, 0.24, base=54, a=1.2, r=2.0)
    motif(T, noir_horn, AH_MEL_A, "F#4", 32, gain=0.36, pan=0.16, verb=0.52)
    motif(T, cello, AH_MEL_A, "F#3", 32, gain=0.34, pan=-0.16, verb=0.48)
    motif(T, piano, AH_MEL_A, "F#5", 32, gain=0.16, pan=0.28, verb=0.60, vel=0.52)

    # Bars 40-43: fade back into the rain.
    noir_comp(AH_A[:2], 40, 0.075)
    roots(T, upright_bass, AH_A[:2], 40, [(0, 3.8)], 0.22, base=30)
    for k, m in enumerate(chord("F#m9", 54)):
        T.add(piano(hz(m), T.dur(10), 0.42), T.t(42, k * 0.14), 0.11, -0.1 + 0.08 * k, 0.65, 0.008)
        T.add(vibra(hz(m + 12), T.dur(9)), T.t(42, 0.5 + k * 0.16), 0.05, 0.2, 0.7)
    for n in ("F#3", "C#4"):
        T.add(fade(strings(hz(n), T.dur(14), a=1.0, r=3.5, cutoff=1600.0), 0, 5), T.t(41), 0.10, 0, 0.65)
    return T


# ---------------------------------------------------------------- 15. Cold Iron (M6 Combat & Insertion)
# Relentless 6/8 winter rail-yard assault in B minor -> C# minor: wind, rail clacks, power guitars,
# pounding 6/8 drums, brass, fiddle, strings & choir.

IRON_A_CH = ["Bm", "G", "Em", "F#7", "Bm", "A", "G", "F#"]
IRON_B_CH = ["G", "A", "Bm", "Bm", "Em", "Bm", "G", "F#7"]
IRON_UP_CH = ["C#m", "A", "F#m", "G#7", "C#m", "B", "A", "G#"]
IRON_MEL_A = bars_of(
    [(0, 2), (3, 1), (7, 2), (5, 1)],
    [(3, 2), (2, 1), (0, 2), (None, 1)],
    [(5, 2), (7, 1), (8, 2), (5, 1)],
    [(7, 3), (5, 1), (2, 2)],
    [(12, 2), (10, 1), (7, 2), (3, 1)],
    [(10, 2), (7, 1), (5, 2), (2, 1)],
    [(3, 2), (5, 1), (8, 2), (7, 1)],
    [(7, 3), (11, 2), (None, 1)],
)
IRON_MEL_B = bars_of(
    [(12, 2), (10, 1), (8, 2), (7, 1)],
    [(10, 2), (12, 1), (14, 2), (10, 1)],
    [(15, 2), (14, 1), (12, 2), (7, 1)],
    [(12, 4), (None, 2)],
    [(12, 2), (10, 1), (8, 2), (5, 1)],
    [(7, 2), (5, 1), (3, 2), (0, 1)],
    [(3, 2), (7, 1), (8, 2), (7, 1)],
    [(7, 3), (11, 2), (None, 1)],
)


def t15_cold_iron():
    T = Track(60, 162, beats=6, seed=155, verb_s=3.2, damp=4200, tail=6.0)
    T.add(fade(wind(T.n, T.rng, 300, 1250), 2, 6), 0, 0.13, verb=0.1)
    for n, p_ in (("B4", -0.38), ("F#5", 0.38)):
        T.add(fade(glass(hz(n), T.dur(48)), 0, 4), 0, 0.055, p_, 0.6)

    def iron_kit(bar, bars, gain=1.0, heavy=False):
        parts = [
            (sub_kick, [0, 3], 0.52 * gain, 0, 0.08),
            (low_taiko, [0, (2, 0.6), 3, (5, 0.55)], (0.48 if heavy else 0.36) * gain, 0, 0.38),
            (ind_snare, [3], 0.38 * gain, 0, 0.26),
            (clack, [0, 1.5, 3, 4.5], 0.14 * gain, 0.28, 0.30),
            (hat, [(k, 1.0 if k in (0, 3) else 0.45) for k in range(6)], 0.055 * gain, 0.40, 0.08),
        ]
        if heavy:
            parts.append((metal, [0, 4.5], 0.11 * gain, -0.38, 0.38))
        groove(T, bar, bars, parts)

    def iron_fill(bar, gain=0.48):
        for k, (beat, f0) in enumerate(((3, 155.0), (4, 125.0), (5, 95.0))):
            T.add(tom(k, f0), T.t(bar, beat), gain, (k - 1) * 0.4, 0.32)

    # Bars 0-7: frozen rail yard — wind, clacks, icy cimbalom 6/8 ostinato, low reese swell.
    groove(T, 0, 8, [
        (clack, [0, 0.5, 3, 3.5], 0.14, 0.3, 0.45),
        (low_taiko, [0, 3], 0.34, 0, 0.45),
        (metal, [0], 0.09, -0.42, 0.50),
    ])
    roots(T, reese, IRON_A_CH, 0, [(0, 2.7), (3, 2.7)], 0.24, base=35, cutoff=440.0)
    arp(T, cimbalom, IRON_A_CH, 0, 0.12, step=1.0, pattern=("r", "5", "R", "3", "R", "5"), base=47, pan=-0.26, verb=0.45)
    iron_fill(7, 0.50)

    # Bars 8-15: contact — full 6/8 gallop, muted power guitars, cello & strings launch IRON_MEL_A.
    T.add(boom(10), T.t(8), 0.65, 0, 0.5)
    iron_kit(8, 8, 1.0)
    roots(T, reese, IRON_A_CH, 8, [(0, 2.6), (3, 1.8), (5, 0.9)], 0.28, base=35, cutoff=680.0)
    stabs(T, power, IRON_A_CH, 8, [(0, 1.6), (3, 1.6)], 0.17, base=35, mute=True)
    pads(T, strings, IRON_A_CH, 8, 0.20, base=47)
    motif(T, cello, IRON_MEL_A, "B2", 8, gain=0.38, pan=-0.16, verb=0.38)
    motif(T, strings, IRON_MEL_A, "B4", 8, gain=0.28, pan=0.16, verb=0.42, a=0.06)

    # Bars 16-23: full ambush — brass & fiddle double the melody, urgent string arps.
    iron_kit(16, 8, 1.05, heavy=True)
    roots(T, reese, IRON_A_CH, 16, [(0, 2.6), (3, 1.8), (5, 0.9)], 0.30, base=35, cutoff=780.0)
    stabs(T, power, IRON_A_CH, 16, [(0, 2.4), (3, 2.4)], 0.19, base=35)
    pads(T, strings, IRON_A_CH, 16, 0.22, base=47, trem=10.5)
    motif(T, brass, IRON_MEL_A, "B3", 16, gain=0.42, verb=0.32, bright=2200.0)
    motif(T, fiddle, IRON_MEL_A, "B4", 16, gain=0.28, pan=0.22, verb=0.38)
    iron_fill(23, 0.52)

    # Bars 24-31: whiteout lull — stripped down to rail clacks, distant horn, solo cello & cimbalom on IRON_B_CH.
    T.add(boom(11), T.t(24), 0.55, 0, 0.6)
    groove(T, 24, 6, [(clack, [0, 0.5, 3, 3.5], 0.16, 0.28, 0.5),
                      (lambda v: timpani(hz("B1"), v), [0], 0.30, 0, 0.45)])
    pads(T, strings, IRON_B_CH, 24, 0.20, base=47, a=1.2, r=1.6, cutoff=1800.0)
    arp(T, cimbalom, IRON_B_CH, 24, 0.14, step=1.0, pattern=("r", "5", "R", "3", "R", "5"), base=47, pan=-0.28, verb=0.52)
    motif(T, cello, IRON_MEL_B, "B2", 24, gain=0.38, pan=0.1, verb=0.48)
    T.add(horn(3.2), T.t(28), 0.11, -0.45, 0.85)
    T.add(riser(T.dur(12)), T.t(30), 0.26)
    iron_fill(31, 0.55)

    # Bars 32-39: breakthrough on IRON_B_CH — choir, brass, fiddle, open power chords.
    T.add(boom(12), T.t(32), 0.72, 0, 0.5)
    iron_kit(32, 8, 1.08, heavy=True)
    roots(T, reese, IRON_B_CH, 32, [(0, 2.6), (3, 1.8), (5, 0.9)], 0.30, base=35, cutoff=840.0)
    stabs(T, power, IRON_B_CH, 32, [(0, 2.5), (3, 2.5)], 0.20, base=35)
    pads(T, choir, IRON_B_CH, 32, 0.25, base=47)
    pads(T, strings, IRON_B_CH, 32, 0.22, base=47, trem=11.0)
    motif(T, brass, IRON_MEL_B, "B3", 32, gain=0.42, verb=0.32, bright=2400.0)
    motif(T, fiddle, IRON_MEL_B, "B4", 32, gain=0.28, pan=-0.22, verb=0.38)

    # Bars 40-47: rail yard climax on IRON_A_CH.
    iron_kit(40, 8, 1.10, heavy=True)
    roots(T, reese, IRON_A_CH, 40, [(0, 2.6), (3, 1.8), (5, 0.9)], 0.31, base=35, cutoff=860.0)
    stabs(T, power, IRON_A_CH, 40, [(0, 2.5), (3, 2.5)], 0.21, base=35)
    pads(T, choir, IRON_A_CH, 40, 0.26, base=47)
    pads(T, strings, IRON_A_CH, 40, 0.24, base=47, trem=11.5)
    motif(T, brass, IRON_MEL_A, "B3", 40, gain=0.44, verb=0.32)
    motif(T, fiddle, IRON_MEL_A, "B5", 40, gain=0.24, pan=0.22, verb=0.38)
    motif(T, analog_lead, IRON_MEL_A, "B4", 40, gain=0.18, pan=-0.20, verb=0.35, bright=1650.0)
    iron_fill(47, 0.56)

    # Bars 48-55: final push — step up to C# minor!
    T.add(boom(13), T.t(48), 0.78, 0, 0.5)
    iron_kit(48, 8, 1.14, heavy=True)
    roots(T, reese, IRON_UP_CH, 48, [(0, 2.6), (3, 1.8), (5, 0.9)], 0.32, base=37, cutoff=900.0)
    stabs(T, power, IRON_UP_CH, 48, [(0, 2.5), (3, 2.5)], 0.22, base=37)
    pads(T, choir, IRON_UP_CH, 48, 0.28, base=49)
    pads(T, strings, IRON_UP_CH, 48, 0.24, base=49, trem=12.0)
    motif(T, brass, IRON_MEL_A, "C#3", 48, gain=0.45, verb=0.32, bright=2500.0)
    motif(T, fiddle, IRON_MEL_A, "C#5", 48, gain=0.26, pan=0.24, verb=0.38)
    motif(T, strings, IRON_MEL_A, "C#4", 48, gain=0.24, pan=-0.18, verb=0.38, a=0.05)

    # Bars 56-59: frozen coda — impact, horn in the blizzard, sustained C#m strings & glass.
    T.add(boom(14), T.t(56), 0.80, 0, 0.65)
    T.add(low_taiko(4), T.t(56), 0.68, 0, 0.65)
    T.add(horn(4.0), T.t(56, 3), 0.12, 0.42, 0.90)
    for n in ("C#3", "G#3", "C#4"):
        T.add(fade(strings(hz(n), T.dur(22), a=0.6, r=3.5, cutoff=1700.0), 0, 5), T.t(56), 0.14, 0, 0.6)
    return T


# ---------------------------------------------------------------- 16. Mending Wire (M7 Daytime Farm)
# Sunlit 3/4 Carpathian pastoral folk waltz in G major / E minor: fingerpicked acoustic guitar,
# woody upright bass, shepherd ney, accordion, fiddle, cello, piano & morning birdsong.

WIRE_A_CH = ["G", "D", "Em", "C", "G", "D", "Am7", "D"]
WIRE_B_CH = ["Em", "C", "G", "D", "Am7", "Em", "C", "G"]
WIRE_MEL_A = bars_of(
    [(4, 1.5), (7, .5), (9, 1.0)],
    [(11, 1.5), (9, .5), (7, 1.0)],
    [(4, 1.5), (2, .5), (0, 1.0)],
    [(2, 2.0), (0, 1.0)],
    [(4, 1.5), (7, .5), (12, 1.0)],
    [(11, 2.0), (7, 1.0)],
    [(9, 1.5), (7, .5), (5, .5), (4, .5)],
    [(2, 2.5), (None, .5)],
)
WIRE_MEL_B = bars_of(
    [(12, 1.5), (11, .5), (9, 1.0)],
    [(7, 2.0), (4, 1.0)],
    [(4, 1.5), (7, .5), (9, 1.0)],
    [(7, 2.5), (None, .5)],
    [(5, 1.5), (4, .5), (2, 1.0)],
    [(4, 2.0), (7, 1.0)],
    [(5, 1.5), (4, .5), (2, 1.0)],
    [(0, 2.5), (None, .5)],
)


def t16_mending_wire():
    T = Track(52, 84, beats=3, seed=166, verb_s=2.8, damp=4400, tail=7.0, target_db=-16.0)
    T.add(fade(wind(T.n, T.rng, 180, 680), 3, 6), 0, 0.07, verb=0.1)
    for k in range(9):
        T.add(chirp(k), T.t(k * 5 + 1, float(T.rng.uniform(0, 2.2))), 0.038, float(T.rng.uniform(-0.75, 0.75)), 0.5)

    # Bars 0-7: morning dew — fingerpicked acoustic guitar + woody upright bass + soft sunlit piano from bar 4.
    acoustic_arp(T, WIRE_A_CH, 0, 0.22, pattern=("r", "5", "R", "3", "R", "5"), base=43, bright=0.48)
    roots(T, upright_bass, WIRE_A_CH, 0, [(0, 2.7)], 0.24, base=31)
    for b in range(4, 8):
        c = chord(WIRE_A_CH[b], 67)
        T.add(piano(hz(c[0]), T.dur(2.0), 0.45), T.t(b, 0), 0.11, 0.22, 0.52, 0.008)
        T.add(piano(hz(c[1]), T.dur(1.2), 0.42), T.t(b, 2.0), 0.09, 0.26, 0.52, 0.008)

    # Bars 8-15: Bodi's yard — shepherd ney flute sings WIRE_MEL_A over acoustic guitar & contrabass.
    acoustic_arp(T, WIRE_A_CH, 8, 0.21, pattern=("r", "5", "R", "3", "5", "R"), base=43, bright=0.52)
    roots(T, upright_bass, WIRE_A_CH, 8, [(0, 2.6), (2.5, 0.4)], 0.25, base=31, fifth_on=(1,))
    motif(T, ney, WIRE_MEL_A, "G4", 8, gain=0.34, pan=0.16, verb=0.48)

    # Bars 16-23: the pasture (WIRE_B_CH) — warm accordion + cello counter-voice + gentle brush waltz.
    acoustic_arp(T, WIRE_B_CH, 16, 0.20, pattern=("r", "3", "5", "R", "5", "3"), base=43, bright=0.50)
    roots(T, upright_bass, WIRE_B_CH, 16, [(0, 2.6), (2.5, 0.4)], 0.26, base=31, fifth_on=(1,))
    groove(T, 16, 8, [(brush, [1, 2], 0.10, -0.22, 0.28)])
    motif(T, accordion, WIRE_MEL_B, "G4", 16, gain=0.28, pan=-0.16, verb=0.38)
    motif(T, cello, WIRE_MEL_B, "G3", 16, gain=0.24, pan=0.20, verb=0.44)

    # Bars 24-31: sun over the hills — warm full ensemble on WIRE_A_CH with fiddle, accordion, strings & piano.
    acoustic_arp(T, WIRE_A_CH, 24, 0.19, pattern=("r", "5", "R", "3", "R", "5"), base=43, bright=0.55)
    roots(T, upright_bass, WIRE_A_CH, 24, [(0, 2.6), (2.5, 0.4)], 0.28, base=31, fifth_on=(1,))
    groove(T, 24, 16, [(brush, [1, 2], 0.11, -0.22, 0.28), (tamb, [2], 0.032, 0.36, 0.20)])
    pads(T, strings, WIRE_A_CH, 24, 0.18, base=43, a=0.9, r=1.4, cutoff=2400.0)
    lh(T, WIRE_A_CH, 24, 0.12, base=43, vel=0.50)
    motif(T, fiddle, WIRE_MEL_A, "G4", 24, gain=0.28, pan=0.20, verb=0.42)
    motif(T, accordion, WIRE_MEL_A, "G4", 24, gain=0.20, pan=-0.20, verb=0.38)

    # Bars 32-39: golden afternoon peak on WIRE_B_CH — ney + fiddle + cello + warm strings.
    acoustic_arp(T, WIRE_B_CH, 32, 0.19, pattern=("r", "3", "5", "R", "5", "3"), base=43, bright=0.55)
    roots(T, upright_bass, WIRE_B_CH, 32, [(0, 2.6), (2.5, 0.4)], 0.28, base=31, fifth_on=(1,))
    pads(T, strings, WIRE_B_CH, 32, 0.20, base=43, a=0.9, r=1.5, cutoff=2600.0)
    lh(T, WIRE_B_CH, 32, 0.13, base=43, vel=0.52)
    motif(T, ney, WIRE_MEL_B, "G4", 32, gain=0.30, pan=0.14, verb=0.48)
    motif(T, fiddle, WIRE_MEL_B, "G5", 32, gain=0.18, pan=-0.22, verb=0.45)
    motif(T, cello, WIRE_MEL_B, "G3", 32, gain=0.26, pan=-0.12, verb=0.44)

    # Bars 40-47: quiet evening return — stripped back to acoustic guitar, contrabass & intimate piano.
    acoustic_arp(T, WIRE_A_CH, 40, 0.19, pattern=("r", "5", "R", "3", "R", "5"), base=43, bright=0.44)
    roots(T, upright_bass, WIRE_A_CH, 40, [(0, 2.7)], 0.22, base=31)
    keys(T, WIRE_MEL_A, "G5", 40, gain=0.28, vel=0.54, pan=0.12, verb=0.52)

    # Bars 48-51: sunset coda — warm ringing Gadd9 on acoustic guitar, piano & solo cello.
    for k, m in enumerate(chord("Gadd9", 43)):
        T.add(acoustic(hz(m), T.dur(10), 0.45), T.t(48, k * 0.12), 0.16, -0.18 + 0.10 * k, 0.55, 0.006)
        T.add(piano(hz(m + 12), T.dur(10), 0.42), T.t(48, 0.4 + k * 0.14), 0.10, 0.12, 0.62, 0.008)
    T.add(fade(cello(hz("G3"), T.dur(10), a=0.5, r=2.5), 0, 3.5), T.t(48), 0.18, -0.1, 0.55)
    T.add(chirp(11), T.t(50, 1.2), 0.036, 0.55, 0.6)
    return T


# ---------------------------------------------------------------- 17. Cold Marble (M8 Duty - The Mansion)
# Monumental 4/4 gothic-orchestral assault in G# minor: pipe organ, dark choir, iron bell, braam,
# timpani, slashing strings, cello & imperial brass.

MARB_A_CH = ["G#m", "E", "C#m", "D#7", "G#m", "F#", "E", "D#"]
MARB_B_CH = ["C#m", "G#m", "E", "D#7", "E", "F#", "G#m", "D#7"]
MARB_MEL_A = bars_of(
    [(0, 1.5), (3, .5), (7, 1.5), (3, .5)],
    [(8, 2.0), (7, 1.0), (3, 1.0)],
    [(5, 1.5), (3, .5), (2, 1.0), (0, 1.0)],
    [(2, 1.5), (-1, 1.5), (None, 1.0)],
    [(12, 1.5), (10, .5), (8, 1.0), (7, 1.0)],
    [(10, 2.0), (5, 1.0), (2, 1.0)],
    [(8, 1.5), (7, .5), (3, 1.5), (2, .5)],
    [(7, 2.5), (11, 1.0), (None, .5)],
)
MARB_MEL_B = bars_of(
    [(12, 1.5), (8, .5), (12, 1.0), (15, 1.0)],
    [(14, 1.0), (12, 1.5), (7, 1.5)],
    [(8, 1.5), (12, .5), (15, 1.5), (12, .5)],
    [(11, 2.0), (7, 1.5), (None, .5)],
    [(8, 1.5), (10, .5), (12, 2.0)],
    [(10, 1.5), (12, .5), (14, 2.0)],
    [(15, 1.5), (14, .5), (12, 1.0), (7, 1.0)],
    [(11, 2.5), (7, 1.0), (None, .5)],
)


def t17_cold_marble():
    T = Track(52, 96, seed=177, verb_s=3.6, damp=4000, tail=7.0)
    T.add(fade(wind(T.n, T.rng, 180, 620), 4, 6), 0, 0.06, verb=0.1)

    # Bars 0-7: the gates & marble foyer — solemn pipe organ, bell, deep braam, low cello.
    pads(T, organ, MARB_A_CH, 0, 0.24, base=44, verb=0.48)
    for b in (0, 4):
        T.add(bell(hz("G#3"), b), T.t(b), 0.14, -0.32, 0.65)
        T.add(braam(hz(chord(MARB_A_CH[b], 32)[0]), T.dur(3.5)), T.t(b), 0.26, 0, 0.45)
    for b in range(8):
        T.add(timpani(hz(chord(MARB_A_CH[b], 32)[0]), b % 4), T.t(b), 0.22 + 0.015 * b, 0, 0.45)
    motif(T, cello, MARB_MEL_A[:len(MARB_MEL_A) // 2], "G#2", 4, gain=0.38, pan=-0.12, verb=0.48)
    fill4(T, 7, 0.44)

    def marble_kit(bar, bars, gain=1.0, heavy=False):
        parts = [
            (kick, [0, 1.5, 2.5], 0.48 * gain, 0, 0.08),
            (low_taiko, [0, 2, (3.5, 0.6)], (0.48 if heavy else 0.36) * gain, 0, 0.40),
            (snare, [1, 3] if heavy else [2], 0.32 * gain, 0, 0.30),
            (hat, [(k * 0.5, 1.0 if k % 2 == 0 else 0.45) for k in range(8)], 0.048 * gain, 0.38, 0.10),
        ]
        if heavy:
            parts.append((high_taiko, [1, 3], 0.24 * gain, -0.32, 0.38))
        groove(T, bar, bars, parts)

    # Bars 8-15: breach of the foyer — deliberate heavy march, organ + dark choir, cello & brass.
    T.add(boom(15), T.t(8), 0.65, 0, 0.55)
    marble_kit(8, 8, 1.0)
    roots(T, reese, MARB_A_CH, 8, [(0, 2.2), (2.5, 1.4)], 0.24, base=32, cutoff=560.0)
    bassline(T, pulse, MARB_A_CH, 8, 0.22, hits=[(k * 0.5, 0.38) for k in range(8)], base=32, cutoff=520.0)
    pads(T, organ, MARB_A_CH, 8, 0.20, base=44, verb=0.42)
    pads(T, choir, MARB_A_CH, 8, 0.20, vowel="o", base=44)
    motif(T, cello, MARB_MEL_A, "G#2", 8, gain=0.36, pan=-0.16, verb=0.42)
    motif(T, brass, MARB_MEL_A, "G#3", 8, gain=0.38, pan=0.10, verb=0.36, bright=1950.0)

    # Bars 16-23: grand staircase — soaring strings octave + brass + choir.
    marble_kit(16, 8, 1.06, heavy=True)
    roots(T, reese, MARB_A_CH, 16, [(0, 2.2), (2.5, 1.4)], 0.26, base=32, cutoff=660.0)
    bassline(T, pulse, MARB_A_CH, 16, 0.24, hits=[(k * 0.5, 0.38) for k in range(8)], base=32, cutoff=620.0)
    pads(T, organ, MARB_A_CH, 16, 0.20, base=44, verb=0.42)
    pads(T, choir, MARB_A_CH, 16, 0.24, vowel="o", base=44)
    pads(T, strings, MARB_A_CH, 16, 0.20, base=44, trem=10.0)
    motif(T, strings, MARB_MEL_A, "G#4", 16, gain=0.34, pan=0.18, verb=0.44, a=0.06)
    motif(T, brass, MARB_MEL_A, "G#3", 16, gain=0.42, pan=-0.10, verb=0.35, bright=2200.0)
    fill4(T, 23, 0.48)

    # Bars 24-31: the portrait gallery — eerie architectural calm, cold piano arps, glass, solo cello.
    T.add(boom(16), T.t(24), 0.55, 0, 0.65)
    for n, p_ in (("G#4", -0.35), ("D#5", 0.35)):
        T.add(fade(glass(hz(n), T.dur(32)), 0.5, 2.0), T.t(24), 0.05, p_, 0.65)
    groove(T, 24, 6, [(rim, [0, 2], 0.055, 0.35, 0.45)])
    pads(T, organ, MARB_A_CH, 24, 0.16, base=44, verb=0.52)
    lh(T, MARB_A_CH, 24, 0.14, pattern=("r", "5", "R", "3", "R", "5", "R", "3"), step=0.5, base=44, vel=0.52)
    motif(T, cello, MARB_MEL_A, "G#2", 24, gain=0.38, pan=-0.12, verb=0.50)
    for k in range(16):
        T.add(timpani(hz("D#2"), k % 4), T.t(31, k * 0.25), 0.09 + 0.025 * k, 0, 0.45)
    T.add(riser(T.dur(8)), T.t(30), 0.26)

    # Bars 32-39: ballroom gunfight (MARB_B_CH) — full gothic-orchestral fury!
    T.add(boom(17), T.t(32), 0.74, 0, 0.55)
    for b in (32, 36):
        T.add(braam(hz(chord(MARB_B_CH[b - 32], 32)[0]), T.dur(3.5)), T.t(b), 0.28, 0, 0.45)
    marble_kit(32, 8, 1.10, heavy=True)
    roots(T, reese, MARB_B_CH, 32, [(0, 2.4), (2.5, 1.4)], 0.28, base=32, cutoff=740.0)
    pads(T, organ, MARB_B_CH, 32, 0.22, base=44, verb=0.42)
    pads(T, choir, MARB_B_CH, 32, 0.28, vowel="a", base=44)
    pads(T, strings, MARB_B_CH, 32, 0.24, base=44, trem=11.0)
    motif(T, brass, MARB_MEL_B, "G#3", 32, gain=0.44, verb=0.35, bright=2400.0)
    motif(T, strings, MARB_MEL_B, "G#4", 32, gain=0.32, pan=0.20, verb=0.42, a=0.05)
    motif(T, cello, MARB_MEL_B, "G#2", 32, gain=0.30, pan=-0.18, verb=0.42)
    fill4(T, 39, 0.54)

    # Bars 40-47: the study — final imperial reckoning on MARB_A_CH with bell tolling.
    T.add(boom(18), T.t(40), 0.76, 0, 0.55)
    for b in (40, 44):
        T.add(bell(hz("G#3"), b), T.t(b), 0.16, -0.32, 0.65)
        T.add(braam(hz(chord(MARB_A_CH[b - 40], 32)[0]), T.dur(3.5)), T.t(b), 0.26, 0, 0.45)
    marble_kit(40, 8, 1.12, heavy=True)
    roots(T, reese, MARB_A_CH, 40, [(0, 2.4), (2.5, 1.4)], 0.28, base=32, cutoff=780.0)
    pads(T, organ, MARB_A_CH, 40, 0.24, base=44, verb=0.42)
    pads(T, choir, MARB_A_CH, 40, 0.28, vowel="o", base=44)
    pads(T, strings, MARB_A_CH, 40, 0.24, base=44, trem=11.5)
    motif(T, brass, MARB_MEL_A, "G#3", 40, gain=0.45, verb=0.35, bright=2500.0)
    motif(T, strings, MARB_MEL_A, "G#4", 40, gain=0.34, pan=0.20, verb=0.42, a=0.05)

    # Bars 48-51: cold silence — monumental final chord & iron bell ringing across the marble hall.
    T.add(boom(19), T.t(48), 0.80, 0, 0.70)
    T.add(bell(hz("G#3"), 9), T.t(48), 0.18, -0.25, 0.75)
    for n in ("G#2", "D#3", "G#3", "B3"):
        T.add(fade(organ(hz(n), T.dur(14)), 0, 5), T.t(48), 0.11, 0, 0.55)
        T.add(fade(strings(hz(n), T.dur(16), a=0.6, r=3.5, cutoff=1800.0), 0, 5.5), T.t(48), 0.10, 0, 0.60)
    return T


# ---------------------------------------------------------------- 18. To the Crossing (M8 Revenge - Tractor Chase)
# High-octane 140 BPM diesel highway pursuit in F minor -> G minor: pounding drums, stereo power guitars,
# galloping reese/pulse, fierce fiddle, accordion, brass, gunship rotor & border crossing barrier smash.

XING_F = ["Fm", "Db", "Bbm", "C7", "Fm", "Eb", "Db", "C7"]
XING_F_B = ["Db", "Eb", "Fm", "Fm", "Bbm", "Fm", "Db", "C7"]
XING_G = ["Gm", "Eb", "Cm", "D7", "Gm", "F", "Eb", "D7"]
XING_MEL_A = bars_of(
    [(0, 1.0), (3, .5), (5, .5), (7, 1.5), (3, .5)],
    [(8, 1.5), (7, .5), (3, 2.0)],
    [(5, 1.0), (7, .5), (8, .5), (12, 1.5), (8, .5)],
    [(7, 2.0), (11, 1.0), (None, 1.0)],
    [(12, 1.0), (10, .5), (8, .5), (7, 1.5), (8, .5)],
    [(10, 1.5), (7, .5), (5, 2.0)],
    [(8, 1.0), (7, .5), (5, .5), (3, 1.5), (5, .5)],
    [(7, 2.5), (11, 1.0), (None, .5)],
)
XING_MEL_B = bars_of(
    [(8, 2.0), (12, 1.0), (8, 1.0)],
    [(10, 2.0), (14, 1.0), (10, 1.0)],
    [(12, 1.5), (15, .5), (12, 1.0), (7, 1.0)],
    [(12, 3.0), (None, 1.0)],
    [(12, 1.5), (10, .5), (8, 1.0), (5, 1.0)],
    [(7, 1.5), (5, .5), (3, 1.0), (0, 1.0)],
    [(3, 1.5), (5, .5), (8, 2.0)],
    [(7, 2.0), (11, 1.5), (None, .5)],
)


def t18_to_the_crossing():
    T = Track(60, 140, seed=188, verb_s=2.8, damp=4400, tail=6.0)
    T.add(fade(wind(T.n, T.rng, 260, 1050), 2, 5), 0, 0.09, verb=0.1)

    def chase_kit(bar, bars, gain=1.0, heavy=False):
        parts = [
            (kick, [0, 1, 2, 3], 0.50 * gain, 0, 0.08),
            (snare, [1, 3], 0.34 * gain, 0, 0.25),
            (low_taiko, [0, (1.5, 0.65), 2, (3.5, 0.6)], (0.44 if heavy else 0.32) * gain, 0, 0.35),
            (hat, [(k * 0.5, 1.0 if k % 2 == 0 else 0.5) for k in range(8)], 0.052 * gain, 0.38, 0.08),
            (tamb, [0.5, 1.5, 2.5, 3.5], 0.045 * gain, -0.38, 0.14),
        ]
        if heavy:
            parts.append((metal, [1.5, 3.5], 0.09 * gain, -0.40, 0.35))
        groove(T, bar, bars, parts)

    def pursuit_band(bar, prog, root, gain=1.0, heavy=False, choir_on=False, acc_on=False):
        b_base = 29 if root == "F" else 31
        chase_kit(bar, 8, gain, heavy=heavy)
        bassline(T, pulse, prog, bar, 0.28 * gain, hits=[(k * 0.5, 0.40) for k in range(8)], base=b_base, cutoff=760.0)
        roots(T, reese, prog, bar, [(0.5, 0.45), (1.5, 0.45), (2.5, 0.45), (3.5, 0.45)],
              0.24 * gain, base=b_base, cutoff=680.0)
        stabs(T, power, prog, bar, [(0, 0.8), (1.5, 0.5), (2.5, 1.0)], 0.18 * gain, base=b_base + 12, mute=not heavy)
        pads(T, strings, prog, bar, 0.20 * gain, base=b_base + 12, trem=11.0 if heavy else 0.0)
        if choir_on:
            pads(T, choir, prog, bar, 0.24 * gain, base=b_base + 12)
        motif(T, fiddle, XING_MEL_A, root + "4", bar, gain=0.28 * gain, pan=0.22, verb=0.35)
        if acc_on:
            motif(T, accordion, XING_MEL_A, root + "4", bar, gain=0.22 * gain, pan=-0.22, verb=0.32)

    # Bars 0-3: diesel ignition — accelerating pulse, building kick & toms.
    bassline(T, pulse, XING_F[:4], 0, 0.26, hits=[(k * 0.5, 0.40) for k in range(8)], base=29, cutoff=500.0)
    groove(T, 0, 4, [(kick, [0, 2], 0.42, 0, 0.10), (hat, [k * 0.5 for k in range(8)], 0.04, 0.35, 0.08)])
    fill4(T, 3, 0.48)

    # Bars 4-11: out of the farm — full pursuit groove, fiddle + stereo analog lead.
    T.add(boom(20), T.t(4), 0.64, 0, 0.5)
    pursuit_band(4, XING_F, "F", 1.0)
    motif(T, analog_lead, XING_MEL_A, "F4", 4, gain=0.22, pan=-0.18, verb=0.32, bright=1550.0)

    # Bars 12-19: Guard trucks close in — brass joins below, open power guitars.
    pursuit_band(12, XING_F, "F", 1.04, heavy=True)
    motif(T, brass, XING_MEL_A, "F3", 12, gain=0.40, verb=0.30, bright=2200.0)
    fill4(T, 19, 0.52)

    # Bars 20-27: gunship overhead (XING_F_B) — dramatic half-time heavy stomp + rotor + soaring brass/choir!
    T.add(boom(21), T.t(20), 0.68, 0, 0.55)
    T.add(fade(rotor(int(T.t(12) * SR), T.rng, 6.2), 1.5, 2.0), T.t(20), 0.15, 0.18, 0.12)
    groove(T, 20, 8, [
        (low_taiko, [0, 1.5, 2, 3.5], 0.52, 0, 0.40),
        (kick, [0, 2], 0.48, 0, 0.10),
        (snare, [2], 0.36, 0, 0.32),
        (hat, [k * 0.5 for k in range(8)], 0.045, 0.38, 0.08),
    ])
    roots(T, reese, XING_F_B, 20, [(0, 3.6)], 0.28, base=29, cutoff=680.0)
    stabs(T, power, XING_F_B, 20, [(0, 3.4)], 0.18, base=41)
    pads(T, choir, XING_F_B, 20, 0.26, base=41)
    pads(T, strings, XING_F_B, 20, 0.24, base=41, trem=11.0)
    motif(T, brass, XING_MEL_B, "F3", 20, gain=0.44, verb=0.35, bright=2400.0)
    motif(T, strings, XING_MEL_B, "F4", 20, gain=0.30, pan=0.20, verb=0.40, a=0.05)
    T.add(riser(T.dur(8)), T.t(26), 0.26)
    fill4(T, 27, 0.56)

    # Bars 28-35: full throttle — step UP to G minor!
    T.add(boom(22), T.t(28), 0.76, 0, 0.55)
    pursuit_band(28, XING_G, "G", 1.08, heavy=True, acc_on=True)
    motif(T, brass, XING_MEL_A, "G3", 28, gain=0.42, verb=0.30, bright=2400.0)

    # Bars 36-43: the roadblock — choir + high fiddle + brass + accordion roaring!
    pursuit_band(36, XING_G, "G", 1.12, heavy=True, choir_on=True, acc_on=True)
    motif(T, brass, XING_MEL_A, "G3", 36, gain=0.44, verb=0.30, bright=2500.0)
    motif(T, fiddle, XING_MEL_A, "G5", 36, gain=0.22, pan=0.26, verb=0.38)
    fill4(T, 43, 0.56)

    # Bars 44-51: final sprint to the crossing — horn blaring ahead, maximum momentum!
    T.add(boom(23), T.t(44), 0.76, 0, 0.55)
    pursuit_band(44, XING_G, "G", 1.15, heavy=True, choir_on=True, acc_on=True)
    motif(T, brass, XING_MEL_A, "G3", 44, gain=0.46, verb=0.30, bright=2600.0)
    motif(T, analog_lead, XING_MEL_A, "G4", 44, gain=0.20, pan=-0.18, verb=0.35, bright=1700.0)
    T.add(horn(3.2), T.t(48), 0.13, -0.35, 0.85)
    T.add(riser(T.dur(8)), T.t(50), 0.28)

    # Bars 52-59: smashing through the border barrier — boom, metal crash, slowing rail clacks & fading fiddle echo.
    T.add(boom(24), T.t(52), 0.85, 0, 0.65)
    T.add(metal(3), T.t(52), 0.42, 0.22, 0.60)
    T.add(horn(4.0), T.t(53), 0.12, 0.40, 0.90)
    for b in range(52, 59):
        g = 0.20 * max(0.15, 1.0 - (b - 52) / 7.5)
        T.add(clack(b % 8), T.t(b), g, 0.30, 0.50)
        T.add(clack((b + 3) % 8), T.t(b, 0.5), g * 0.85, 0.30, 0.50)
    for n in ("G2", "D3", "G3"):
        T.add(fade(strings(hz(n), T.dur(28), a=0.8, r=3.5, cutoff=1700.0), 0, 5), T.t(52), 0.13, 0, 0.6)
    motif(T, fiddle, XING_MEL_A[:8], "G4", 54, scale=1.5, gain=0.24, pan=-0.15, verb=0.65)
    return T


# ---------------------------------------------------------------- 19. Paper Trail (Debrief / Boxcar / Aftermath)
# Extreme Dostoevsky / Tolstoy Russian-Romantic winter elegy in 3/4 D minor:
# tolling grand piano octaves, Neapolitan Eb->A7 grief, weeping solo cello & concert violin counterpoint,
# distant Orthodox cathedral bells, liturgical basso_choir ("u"/"o"), feverish conscience crisis & devastated coda.

DOST_A_CH = ["Dm", "Gm", "Dm", "A7", "Bb", "Gm", "Eb", "A7"]
DOST_B_CH = ["Bb", "C", "F", "Dm", "Gm", "Dm", "Eb", "A7"]
DOST_CRISIS_CH = ["Gm", "Dm", "Eb", "A7", "Bb", "Edim", "Eb", "A7"]

DOST_MEL_A = bars_of(
    [(7, 1.5), (8, .5), (7, .5), (5, .5)],
    [(5, 1.5), (3, .5), (5, .5), (8, .5)],
    [(7, 1.5), (5, .5), (3, 1.0)],
    [(2, 1.5), (-1, 1.0), (None, .5)],
    [(8, 1.5), (10, .5), (12, 1.0)],
    [(10, .5), (8, 1.5), (5, 1.0)],
    [(8, 1.5), (5, .5), (1, 1.0)],
    [(2, 1.5), (-1, 1.5)],
)
DOST_MEL_B = bars_of(
    [(12, 1.5), (10, .5), (8, 1.0)],
    [(10, 1.5), (12, .5), (14, 1.0)],
    [(15, 1.5), (14, .5), (12, 1.0)],
    [(12, 2.0), (7, 1.0)],
    [(8, 1.5), (7, .5), (5, 1.0)],
    [(7, 1.5), (5, .5), (3, 1.0)],
    [(5, 1.5), (8, .5), (1, 1.0)],
    [(2, 1.5), (-1, 1.0), (None, .5)],
)
DOST_CELLO_B = bars_of(
    [(3, 2.0), (8, 1.0)],
    [(5, 2.0), (2, 1.0)],
    [(3, 2.0), (7, 1.0)],
    [(7, 1.5), (5, .5), (3, 1.0)],
    [(5, 2.0), (8, 1.0)],
    [(3, 2.0), (0, 1.0)],
    [(1, 2.0), (5, 1.0)],
    [(2, 1.5), (-1, 1.0), (None, .5)],
)
DOST_MEL_CRISIS = bars_of(
    [(12, 1.5), (15, .5), (17, 1.0)],
    [(19, 1.5), (17, .5), (15, 1.0)],
    [(20, 1.5), (17, .5), (13, 1.0)],
    [(14, 1.5), (11, 1.0), (None, .5)],
    [(15, 1.5), (14, .5), (12, 1.0)],
    [(14, 1.5), (17, .5), (8, 1.0)],
    [(13, 1.5), (8, .5), (5, 1.0)],
    [(7, 1.5), (11, 1.5)],
)


def t19_paper_trail():
    T = Track(56, 66, beats=3, seed=199, verb_s=4.4, damp=3100, tail=9.0, target_db=-15.5)
    T.add(fade(wind(T.n, T.rng, 160, 560), 4, 8), 0, 0.065, verb=0.14)

    def russian_piano(prog, bar, gain=1.0, vel=0.58, heavy=False):
        """3/4 Slavonic concert grand: deep tolling bass octaves on beat 1, dark rolling chords on 2 & 3."""
        for i, sym in enumerate(prog):
            c_low = chord(sym, 38)
            r = c_low[0]
            # Deep tolling bass octaves (Rachmaninoff weight)
            T.add(piano(hz(r - 12), T.dur(2.9), min(0.95, vel + 0.14)), T.t(bar + i, 0), 0.17 * gain, -0.22, 0.55, 0.008)
            T.add(piano(hz(r), T.dur(2.9), vel), T.t(bar + i, 0.015), 0.18 * gain, -0.16, 0.55, 0.008)
            # Rolling inner-voice triad on beats 2 & 3 (or fierce hammering chords when heavy)
            voicing = chord(sym, 50)[:3]
            if heavy:
                for beat, bg in ((0, 0.9), (1, 1.0), (2, 0.85)):
                    for k, m in enumerate(voicing):
                        T.add(piano(hz(m), T.dur(1.05), min(0.95, vel + 0.18)),
                              T.t(bar + i, beat + 0.012 * k), 0.085 * gain * bg, -0.10 + 0.08 * k, 0.48, 0.007)
            else:
                for beat, bg in ((1, 0.92), (2, 0.72)):
                    for k, m in enumerate(voicing):
                        T.add(piano(hz(m), T.dur(1.6), vel * 0.85),
                              T.t(bar + i, beat + 0.025 * k), 0.075 * gain * bg, -0.10 + 0.09 * k, 0.54, 0.009)
                # Subtle mournful broken 8th pickup on beat 2.5
                T.add(piano(hz(voicing[-1]), T.dur(1.1), vel * 0.75),
                      T.t(bar + i, 2.5), 0.060 * gain, 0.12, 0.58, 0.009)

    # Act I: Snow Over Petersburg (Bars 0-15)
    # Distant Orthodox cathedral bells, lone Russian grand piano, weeping solo cello entering bar 8.
    T.add(bell(hz("D3"), 0), T.t(0), 0.15, -0.35, 0.80)
    T.add(bell(hz("A2"), 1), T.t(4), 0.12, 0.35, 0.80)
    russian_piano(DOST_A_CH, 0, gain=0.92, vel=0.52)
    keys(T, DOST_MEL_A[:len(DOST_MEL_A) // 2], "D5", 0, gain=0.22, vel=0.46, pan=0.14, verb=0.62)
    motif(T, cello, DOST_MEL_A[len(DOST_MEL_A) // 2:], "D3", 4, gain=0.30, pan=-0.16, verb=0.58)

    russian_piano(DOST_A_CH, 8, gain=1.0, vel=0.58)
    pads(T, strings, DOST_A_CH, 8, 0.14, base=38, a=1.5, r=2.0, cutoff=1700.0)
    motif(T, cello, DOST_MEL_A, "D3", 8, gain=0.42, pan=-0.16, verb=0.55)

    # Act II: The Sky of Austerlitz & The Confession (Bars 16-31)
    # Noble Tolstoy string sweep (DOST_B_CH): concert violin sings high, solo cello answers in chamber counterpoint.
    russian_piano(DOST_B_CH, 16, gain=1.04, vel=0.64)
    pads(T, strings, DOST_B_CH, 16, 0.22, base=50, a=1.3, r=2.0, cutoff=2400.0)
    roots(T, upright_bass, DOST_B_CH, 16, [(0, 2.8)], 0.20, base=26)
    motif(T, violin, DOST_MEL_B, "D4", 16, gain=0.38, pan=0.20, verb=0.56)
    motif(T, cello, DOST_CELLO_B, "D3", 16, gain=0.32, pan=-0.22, verb=0.54)

    # Bars 24-31: Russian Orthodox basso_choir ("u") drifts out of the snow; violin & cello weep in octaves.
    T.add(bell(hz("D3"), 2), T.t(24), 0.13, -0.35, 0.78)
    russian_piano(DOST_A_CH, 24, gain=1.06, vel=0.68)
    pads(T, strings, DOST_A_CH, 24, 0.24, base=50, a=1.2, r=2.0)
    pads(T, basso_choir, DOST_A_CH, 24, 0.24, vowel="u", base=38)
    roots(T, bass_long, DOST_A_CH, 24, [(0, 2.9)], 0.18, base=38)
    motif(T, violin, DOST_MEL_A, "D4", 24, gain=0.36, pan=0.20, verb=0.55)
    motif(T, cello, DOST_MEL_A, "D3", 24, gain=0.36, pan=-0.20, verb=0.54)
    for k in range(6):
        T.add(timpani(hz("A1"), k % 4), T.t(31, k * 0.5), 0.08 + 0.032 * k, 0, 0.55)

    # Act III: Fever & Conscience — The Dostoevskian Crisis (Bars 32-47)
    # Hammering piano octaves, shivering string tremolos, soaring violin+cello octaves, liturgical choir & timpani.
    T.add(boom(19), T.t(32), 0.56, 0, 0.65)
    T.add(bell(hz("G3"), 3), T.t(32), 0.16, -0.30, 0.75)
    T.add(bell(hz("Eb3"), 4), T.t(34), 0.16, 0.30, 0.75)
    T.add(bell(hz("A2"), 5), T.t(39), 0.16, -0.30, 0.75)
    russian_piano(DOST_CRISIS_CH, 32, gain=1.15, vel=0.78, heavy=True)
    pads(T, strings, DOST_CRISIS_CH, 32, 0.28, base=50, trem=10.8)
    pads(T, basso_choir, DOST_CRISIS_CH, 32, 0.28, vowel="o", base=38)
    roots(T, bass_long, DOST_CRISIS_CH, 32, [(0, 2.9)], 0.24, base=38)
    for b in range(32, 40):
        T.add(timpani(hz(chord(DOST_CRISIS_CH[b - 32], 38)[0]), b % 4), T.t(b), 0.30, 0, 0.55)
    motif(T, violin, DOST_MEL_CRISIS, "D4", 32, gain=0.40, pan=0.18, verb=0.52)
    motif(T, cello, DOST_MEL_CRISIS, "D3", 32, gain=0.36, pan=-0.18, verb=0.50)
    motif(T, brass, DOST_MEL_CRISIS, "D2", 32, gain=0.28, verb=0.48, bright=1150.0)
    T.add(riser(T.dur(6)), T.t(38), 0.20, 0, 0.45)

    # Bars 40-47: Grand tragic catharsis on DOST_A_CH — full Russian orchestra, cathedral choir, bells & grand piano.
    T.add(boom(20), T.t(40), 0.68, 0, 0.70)
    for b in (40, 44, 46):
        T.add(bell(hz("D3" if b == 40 else ("Bb2" if b == 44 else "Eb3")), b), T.t(b), 0.18, -0.28 if b != 44 else 0.28, 0.78)
    russian_piano(DOST_A_CH, 40, gain=1.18, vel=0.82, heavy=True)
    pads(T, strings, DOST_A_CH, 40, 0.30, base=50, trem=10.5)
    pads(T, basso_choir, DOST_A_CH, 40, 0.30, vowel="o", base=38)
    pads(T, choir, DOST_A_CH, 40, 0.20, vowel="u", base=50)
    roots(T, bass_long, DOST_A_CH, 40, [(0, 2.9)], 0.26, base=38)
    for b in range(40, 48):
        T.add(timpani(hz(chord(DOST_A_CH[b - 40], 38)[0]), b % 4), T.t(b), 0.34, 0, 0.55)
        if b in (43, 47):
            T.add(timpani(hz("A1"), 3), T.t(b, 2), 0.28, 0, 0.55)
    motif(T, violin, DOST_MEL_A, "D5", 40, gain=0.36, pan=0.22, verb=0.54)
    motif(T, violin, DOST_MEL_A, "D4", 40, gain=0.26, pan=-0.12, verb=0.52)
    motif(T, cello, DOST_MEL_A, "D3", 40, gain=0.38, pan=-0.22, verb=0.50)
    motif(T, brass, DOST_MEL_A, "D3", 40, gain=0.30, verb=0.45, bright=1350.0)

    # Act IV: Ashes & Forgiveness (Bars 48-55)
    # Devastated collapse into winter silence: lone piano, dying cello sigh, faint monastery hum, bare D-A fifth & bell.
    T.add(timpani(hz("D2"), 5), T.t(48), 0.36, 0, 0.75)
    T.add(bell(hz("D3"), 8), T.t(48), 0.16, -0.32, 0.85)
    russian_piano(DOST_A_CH[:4], 48, gain=0.76, vel=0.44)
    keys(T, DOST_MEL_A[:len(DOST_MEL_A) // 2], "D5", 48, gain=0.24, vel=0.44, pan=0.14, verb=0.68)
    motif(T, cello, DOST_MEL_A[:len(DOST_MEL_A) // 2], "D3", 48, gain=0.26, pan=-0.16, verb=0.66)
    T.add(fade(basso_choir(hz("D2"), T.dur(14), vowel="u", a=1.4, r=3.0), 0, 5.5), T.t(50), 0.16, 0, 0.70)

    # Bars 52-55: final monastery bell and an unresolved, freezing open fifth (D-A) vanishing into snow.
    T.add(bell(hz("D3"), 9), T.t(52), 0.17, -0.30, 0.88)
    for k, m in enumerate((38, 45, 50, 57, 62)):
        T.add(piano(hz(m), T.dur(14), 0.38), T.t(52, k * 0.16), 0.12, -0.14 + 0.08 * k, 0.72, 0.01)
    for n in ("D2", "A2", "D3", "A3"):
        T.add(fade(strings(hz(n), T.dur(16), a=1.5, r=4.5, cutoff=1500.0), 0, 6.5), T.t(52), 0.11, 0, 0.72)
    return T


# ---------------------------------------------------------------- 20. Dust on the Road (M7 Prep - After the Warning)
# Gathering storm in 7/4 (4+3) G minor: bridges 16_mending_wire (3/4 G major) into 09_fallow_ground (7/8 G harm. minor).
# Taut acoustic guitar & cimbalom 7/4 ostinato, low taiko + darbuka heartbeat, cello, ney, accordion, fiddle & bell.

PREP_A_CH = ["Gm", "Eb", "Cm", "D7", "Gm", "F", "Eb", "D"]
PREP_B_CH = ["Eb", "Cm", "Gm", "D7", "Cm", "Gm", "Eb", "D7"]
PREP_MEL_A = bars_of(
    [(0, 2), (3, 1), (2, 1), (7, 2), (3, 1)],
    [(8, 2), (7, 1), (3, 2), (None, 2)],
    [(5, 2), (3, 1), (2, 1), (3, 2), (0, 1)],
    [(2, 2.5), (-1, 2.5), (None, 2)],
    [(0, 2), (3, 1), (7, 1), (10, 2), (7, 1)],
    [(10, 2), (7, 1), (5, 2), (2, 2)],
    [(3, 2), (5, 1), (7, 1), (8, 2), (7, 1)],
    [(7, 3), (11, 2), (None, 2)],
)
PREP_MEL_B = bars_of(
    [(8, 2), (10, 1), (12, 1), (10, 2), (8, 1)],
    [(12, 2), (10, 1), (8, 2), (5, 2)],
    [(7, 2), (5, 1), (3, 1), (7, 2), (None, 1)],
    [(7, 2.5), (5, 1.5), (2, 2), (None, 1)],
    [(8, 2), (7, 1), (5, 1), (3, 2), (5, 1)],
    [(7, 2), (3, 1), (2, 1), (0, 2), (None, 1)],
    [(3, 2), (7, 1), (8, 1), (7, 2), (3, 1)],
    [(2, 2.5), (-1, 2.5), (None, 2)],
)


def t20_dust_on_the_road():
    T = Track(36, 114, beats=7, seed=207, verb_s=3.0, damp=4200, tail=6.5, target_db=-15.0)
    T.add(fade(wind(T.n, T.rng, 220, 920), 2, 6), 0, 0.11, verb=0.1)
    for n, p_ in (("G4", -0.35), ("D5", 0.35)):
        T.add(fade(glass(hz(n), T.dur(56)), 1, 4), 0, 0.04, p_, 0.6)

    def guitar7(prog, bar, gain=0.19, bright=0.48):
        """Taut 4+3 (7/4) acoustic guitar picking pattern."""
        pat = ((0, 0), (1.0, 2), (1.5, 1), (2.5, 2), (3.0, 1), (4.0, 0), (5.0, 2), (5.5, 1), (6.5, 2))
        for i, sym in enumerate(prog):
            c = chord(sym, 43)
            for beat, idx in pat:
                g = gain * (1.0 if beat in (0, 4.0) else 0.78)
                T.add(acoustic(hz(c[idx % len(c)]), T.dur(1.1), bright),
                      T.t(bar + i, beat), g, -0.22, 0.38, 0.005)

    bass7 = [(0, 1.8), (2, 1.7), (4, 1.4), (5.5, 1.3)]

    # Bars 0-7: dust on the valley road — distant barn bell, acoustic 7/4 ostinato, contrabass, brooding cello.
    for b in (0, 4):
        T.add(bell(hz("G4"), b), T.t(b), 0.13, 0.32, 0.65)
    guitar7(PREP_A_CH, 0, 0.19, 0.44)
    roots(T, upright_bass, PREP_A_CH, 0, bass7, 0.28, base=31)
    groove(T, 0, 8, [
        (sub_kick, [0, 4], 0.34, 0, 0.10),
        (rim, [2, 5.5], 0.055, 0.32, 0.30),
        (brush, [1, 3, 5], 0.085, -0.26, 0.25),
    ])
    motif(T, cello, PREP_MEL_A[:len(PREP_MEL_A) // 2], "G3", 4, gain=0.34, pan=-0.12, verb=0.48)

    # Bars 8-15: barricading the yard — low_taiko & cimbalom enter; cello & haunted ney state PREP_MEL_A.
    guitar7(PREP_A_CH, 8, 0.19, 0.50)
    roots(T, upright_bass, PREP_A_CH, 8, bass7, 0.30, base=31)
    arp(T, cimbalom, PREP_A_CH, 8, 0.10, step=1.0, pattern=("r", "5", "R", "3", "R", "5", "3"),
        base=43, pan=0.28, verb=0.42)
    groove(T, 8, 8, [
        (low_taiko, [0, 4, (5.5, 0.65)], 0.38, 0, 0.42),
        (sub_kick, [0, 4], 0.42, 0, 0.08),
        (doum, [0, 2, 4], 0.24, -0.15, 0.22),
        (tek, [1, 3, 5.5], 0.14, 0.25, 0.20),
        (brush, [2, 5.5], 0.12, 0.20, 0.28),
    ])
    pads(T, strings, PREP_A_CH, 8, 0.16, base=43, a=0.8, r=1.2, cutoff=2000.0)
    motif(T, cello, PREP_MEL_A, "G3", 8, gain=0.34, pan=-0.14, verb=0.44)
    motif(T, ney, PREP_MEL_A, "G4", 8, gain=0.26, pan=0.18, verb=0.48)

    # Bars 16-23: headlights in the valley (PREP_B_CH) — accordion & fiddle foreshadowing 09_fallow_ground!
    guitar7(PREP_B_CH, 16, 0.18, 0.54)
    roots(T, upright_bass, PREP_B_CH, 16, bass7, 0.30, base=31)
    roots(T, reese, PREP_B_CH, 16, [(0, 3.6), (4, 2.6)], 0.16, base=31, cutoff=460.0)
    arp(T, cimbalom, PREP_B_CH, 16, 0.11, step=1.0, pattern=("r", "5", "R", "3", "R", "5", "3"),
        base=43, pan=0.28, verb=0.42)
    groove(T, 16, 8, [
        (low_taiko, [0, (2, 0.65), 4, (5.5, 0.7)], 0.44, 0, 0.40),
        (sub_kick, [0, 2, 4], 0.44, 0, 0.08),
        (doum, [0, 2, 4], 0.28, -0.15, 0.20),
        (tek, [1, 3, 5, 6], 0.16, 0.25, 0.20),
        (hat, [k * 0.5 for k in range(14)], 0.036, 0.38, 0.08),
    ])
    pads(T, strings, PREP_B_CH, 16, 0.22, base=43, trem=9.5)
    motif(T, accordion, PREP_MEL_B, "G4", 16, gain=0.26, pan=-0.16, verb=0.38)
    motif(T, fiddle, PREP_MEL_B, "G4", 16, gain=0.24, pan=0.20, verb=0.42)

    # Bars 24-31: lock & load — peak pre-raid tension with dark brass, strings, timpani & riser!
    T.add(boom(25), T.t(24), 0.60, 0, 0.55)
    guitar7(PREP_A_CH, 24, 0.18, 0.58)
    roots(T, upright_bass, PREP_A_CH, 24, bass7, 0.30, base=31)
    roots(T, reese, PREP_A_CH, 24, [(0, 3.6), (4, 2.6)], 0.22, base=31, cutoff=600.0)
    arp(T, cimbalom, PREP_A_CH, 24, 0.12, step=1.0, pattern=("r", "5", "R", "3", "R", "5", "3"),
        base=43, pan=0.28, verb=0.40)
    groove(T, 24, 8, [
        (low_taiko, [0, (2, 0.7), 4, 5.5], 0.50, 0, 0.38),
        (sub_kick, [0, 2, 4, 5.5], 0.48, 0, 0.08),
        (snare, [2, 5.5], 0.24, 0, 0.28),
        (doum, [0, 2, 4], 0.30, -0.15, 0.20),
        (tek, [1, 3, 5, 6], 0.18, 0.25, 0.18),
        (hat, [k * 0.5 for k in range(14)], 0.044, 0.38, 0.08),
    ])
    pads(T, strings, PREP_A_CH, 24, 0.24, base=43, trem=11.0)
    motif(T, brass, PREP_MEL_A, "G3", 24, gain=0.36, verb=0.35, bright=1650.0)
    motif(T, fiddle, PREP_MEL_A, "G4", 24, gain=0.26, pan=0.22, verb=0.40)
    motif(T, cello, PREP_MEL_A, "G3", 24, gain=0.28, pan=-0.16, verb=0.40)
    for k in range(14):
        T.add(timpani(hz("D2"), k % 4), T.t(31, k * 0.5), 0.10 + 0.028 * k, 0, 0.45)
    T.add(riser(T.dur(10)), T.t(30, 4), 0.26)

    # Bars 32-35: calm before the raid — boom, lone barn bell (leading into 09_fallow_ground!), low G1 rumble.
    T.add(boom(26), T.t(32), 0.72, 0, 0.65)
    T.add(bell(hz("G4"), 4), T.t(32), 0.18, 0.30, 0.75)
    T.add(bell(hz("G4"), 5), T.t(34), 0.14, 0.30, 0.75)
    T.add(fade(reese(hz("G1"), T.dur(26), 280.0), 0.5, 4.0), T.t(32), 0.20, 0, 0.20)
    for k, m in enumerate(chord("Gm", 43)):
        T.add(acoustic(hz(m), T.dur(14), 0.42), T.t(32, k * 0.12), 0.15, -0.20 + 0.10 * k, 0.58)
    for n in ("G3", "D4"):
        T.add(fade(strings(hz(n), T.dur(24), a=0.8, r=4.0, cutoff=1500.0), 0, 5.5), T.t(32), 0.12, 0, 0.65)
    return T


ALBUM = [
    ("Call of Acaristan", "Main Theme", t1_call_of_acaristan),
    ("Black Notebook", "Mission 1 - Day 0", t2_black_notebook),
    ("Quiet on Route 12", "Mission 2 - Day 1", t3_quiet_on_route_12),
    ("The Vostral", "Mission 3 - Day 4", t4_the_vostral),
    ("Curfew Dawn", "Mission 4 - The Aftermath", t5_curfew_dawn),
    ("Not Tonight", "Mission 5 - Martial Law", t6_not_tonight),
    ("Whiteout", "Mission 6 - Day 10", t7_whiteout),
    ("I Chose the Many", "Ending", t8_i_chose_the_many),
    ("Fallow Ground", "Mission 7 - The Raid", t9_fallow_ground),
    ("Head of State", "Mission 8 - Duty Ending", t10_head_of_state),
    ("Old Friends", "Mission 8 - Revenge Ending", t11_old_friends),
    ("Gabi, Seby, Darius", "Outro", t12_gabi_seby_darius),
    ("Wet Concrete", "Early Combat", t13_wet_concrete),
    ("After Hours", "Mission 5 - Martial Law", t14_after_hours),
    ("Cold Iron", "Mission 6 - Combat", t15_cold_iron),
    ("Mending Wire", "Mission 7 - The Farm", t16_mending_wire),
    ("Cold Marble", "Mission 8 - The Mansion", t17_cold_marble),
    ("To the Crossing", "Mission 8 - The Chase", t18_to_the_crossing),
    ("Paper Trail", "Debrief & Aftermath", t19_paper_trail),
    ("Dust on the Road", "Mission 7 - The Warning", t20_dust_on_the_road),
]
