"""Short 08: Alex has to stay quiet for 20 seconds, so his words try to get out on their own.

The countdown runs in real time from "creep" to the middle of "done". George is asleep and never raises his voice.
Shots that waive "stiff" have Bodi or George in them: they are deadpan on purpose."""
import math

from .. import captions, gfx, outro, sets
from ..cast import pose, rig, steps, walk
from ..gfx import CREAM, INK, Mesh, block, bump, ease, mixed
from ..score import Score
from ..short import Short

SHORT = Short("08_Alex", "This NPC Can't Stay Quiet for 20 Seconds", "NPC-ul ăsta nu poate să tacă 20 de secunde",
              "Alex had one job: walk past George without making a sound. He thought of a joke instead.\n\n"
              "An original in-engine short from Call of Acaristan, made with AI assistance. "
              "The related video shows how the game came together.\n\n#GameDev #IndieGame #CallOfAcaristan",
              "Alex avea o singură treabă: să treacă de George fără să scoată un sunet. I-a venit o glumă.\n\n"
              "O scenetă originală făcută în motorul jocului Call of Acaristan, cu ajutorul AI. "
              "Videoclipul asociat arată cum a apărut jocul.\n\n#GameDev #IndieGame #CallOfAcaristan")
NAP = (.35, 0, -2.2)            # George's chair
LANE = -.95                     # Alex walks along this z, toward +x (screen left)
LINE = 2.55                     # the finish line
CREEP = ("alex", (-3.0, 0, LANE), (-1.05, 0, LANE), 4.2, "tiptoe")
PAST = ("alex", (-1.0, 0, LANE), (.55, 0, LANE), 3.2, "tiptoe")
RUSH = ("alex", (-1.95, 0, -2.05), (-.78, 0, -2.05), .75, "walk")
LAST = ("alex", (1.95, 0, LANE), (2.85, 0, LANE), 1.5, "tiptoe")
GASP = .43                      # take 09 breathes in for this long before the shout
ASLEEP = ("sit", dict(spine=-3, head_p=25, l="fold_l", r="fold_r"))
WORD, LAUGH, PALE = (255, 178, 20), (255, 92, 36), (250, 240, 214)


def word(f, text, at, height, eye, c=WORD, roll=0.0):
    """A spoken word as a solid thing in the room, turned toward the camera."""
    a = Mesh()
    gfx.letters(a, text, 0, 0, 0, height * 1.03, INK)
    a.verts = [(x * 1.02 + .02 * height, y - .07 * height, z - .035 * height) for x, y, z in a.verts]
    gfx.letters(a, text, 0, 0, 0, height, tuple(round(v * .8) for v in c), emit=True)
    sets.turned(f.m, a, *at, math.degrees(math.atan2(eye[0] - at[0], eye[2] - at[2])), 0, roll)


def countdown(f):
    """Seconds left, top of the frame. It lives in the picture's quiet corner and turns red near the end."""
    left = max(0, math.ceil(20 - (f.t - SHORT.when("creep", 0)) - 1e-6))
    left = min(20, left)
    since = (f.t - SHORT.when("creep", 0)) % 1
    hot = left <= 5

    def draw(pic):
        k = pic.get_width() / 1080
        big = round((250 if hot else 220) * k * (1 + (.12 if hot else .05) * max(0, 1 - since / .18)))
        font = captions._font(big)
        for dx, dy, c in [(a * 10 * k, b * 10 * k, INK) for a in (-1, 0, 1) for b in (-1, 0, 1, 1.8)] + [
                (0, 0, (120, 226, 120) if left == 0 else (244, 74, 56) if hot else CREAM)]:
            g = font.render(str(left), False, c)
            pic.blit(g, g.get_rect(center=(500 * k + dx, 330 * k + dy)))
    f.overlays.append(draw)


def mouth(joints, yaw, out=.2):
    """Just in front of a character's lips."""
    x, y, z = joints["head"]
    return x + out * math.sin(math.radians(yaw)), y - .07, z + out * math.cos(math.radians(yaw))


def george(f, awake=False):
    x, y, z = NAP
    sets.chair(f.m, x, z - .06, 0)
    f.actor("george", (x, y, z), 0, ASLEEP, "neutral" if awake else "closed")


def snore(f, eye, n=3):
    """Zs that leave George's cap, drift up and shrink."""
    for j in range(n):
        q = (f.t * .42 + j / n) % 1
        size = .1 + .16 * math.sin(math.pi * min(1, q * 1.15))
        word(f, "Z", (NAP[0] - .12 - .34 * q + .06 * math.sin(6 * q + j), 1.52 + .85 * q, NAP[2] + .12), size, eye,
             (150, 206, 255), 14 * math.sin(5 * q + j))


def finish(f):
    """Chequered line on the floor and a box sign that reads from the lane and from the front."""
    for i in range(2):
        for j in range(8):
            block(f.m, LINE + i * .2, .008, -2.1 + j * .28, .2, .012, .28, CREAM if (i + j) % 2 else INK)
    x, z = 3.55, -2.4
    block(f.m, x, 1.0, z, .09, 2.0, .09, gfx.IRON)
    for yaw in (0, -90):
        board = Mesh()
        sets.sign(board, "FINISH", 0, 0, .6, 1.15, .4, (28, 112, 74), CREAM)
        sets.turned(f.m, board, x, 2.15, z, yaw)


def night(f, eye, look, lens, roll=0, mood="night", **kw):
    f.camera(eye, look, lens, roll, mood=mood, **kw)
    f.depot(night=True)
    finish(f)


@SHORT.shot("yap", 3.0, still=.6, allow=("stiff",))
def yap(f):
    eye = (.55, 1.5, 3.35 - .25 * f.k)
    f.camera(eye, (.95, 1.36, .4), 41, -3)
    f.depot()
    beats = [(0, "shrug"), (.45, "point_up", .2), (.95, "cheer", .22), (1.5, "shrug", .2), (1.95, "hands_up", .2), (2.45, "point", .2)]
    f.actor("alex", (.5, 0, .45), 38, beats, "grin", jaw=abs(math.sin(f.u * 13)))
    f.actor("bodi", (1.5, 0, .75), -14, [(0, "crossed"), (1.7, ("crossed", dict(head_p=9)), .3)], "stern")
    for j in range(14):
        q = (f.u - .27 * j + 1.0) / 1.15
        if 0 < q < 1:
            a = 2.4 * j
            at = (.62 + 1.25 * q, 1.6 + .8 * q * (.45 + .55 * abs(math.sin(1.3 * j))), .62 - .55 * q)   # over his head and past him
            word(f, "BLA", at, .08 + .15 * q, eye, (WORD, PALE, LAUGH)[j % 3], 20 * math.sin(a))


@SHORT.shot("job", 4.6, still=.74, sky="night", allow=("stiff",))
def job(f):
    eye = (-4.95 + .25 * f.k, 2.45, -.5)
    night(f, eye, (.2, .95, -1.42), 47)
    george(f)
    snore(f, eye)
    f.actor("alex", (-2.95, 0, LANE), 82, [(0, "relax"), (1.3, "hips", .3), (3.0, "salute", .25)], "smile")


@SHORT.shot("ready", 2.0, still=.36, sky="night")
def ready(f):
    night(f, (-1.7, 1.25, -.1), (-2.95, 1.3, LANE + .02), 42, 4)
    p = [(0, "tall"), (.2, ("tall", dict(r="zip_a", spine=5)), .22), (.5, ("tall", dict(r="zip_b", spine=5)), .4),
         (1.1, ("tall", dict(rsh_r=118, rel=24, spine=-2)), .2), (1.5, "tiptoe", .3)]     # zips his lips, throws the key away
    f.actor("alex", (-3.0, 0, LANE), 58, p, "stern" if f.u > .35 else "neutral")
    if f.u > .15:
        countdown(f)


@SHORT.shot("creep", 4.4, still=.62, sky="night")
def creep(f):
    x = walk(CREEP[0], f.u, *CREEP[1:])[0][0]
    eye = (x * .8 - .2, .5, 1.75)
    night(f, eye, (x * .8 + .12, 1.02, LANE), 47)
    george(f)
    snore(f, eye)
    f.actor("alex", *walk(CREEP[0], f.u, *CREEP[1:]), "worried", gaze=2 if 1.6 < f.u < 2.8 else 0)
    countdown(f)


@SHORT.shot("slip", 2.0, still=.62, sky="night")
def slip(f):
    eye = (.5, 1.42, .22)
    night(f, eye, (-.84, 1.4, LANE + .06), 42, -4)
    out = ease(f.u, .55, 1.9)
    j = f.actor("alex", (-1.05, 0, LANE), 52, [(0, "tiptoe"), (.95, ("recoil", dict(lsh_p=8, rsh_p=8, lsh_r=52, rsh_r=52, lel=62, rel=62)), .22)],
            "surprised" if f.u > .55 else "worried", jaw=.75 * bump(f.u, .7, .4))
    if f.u > .5:
        at = mixed(mouth(j, 52), (-.42, 1.66, -.98), out)
        word(f, "bla", at, .06 + .13 * out, eye, roll=12 * math.sin(4 * f.u))
    countdown(f)


@SHORT.shot("grab", 2.4, still=.72, sky="night", allow=("stiff",))
def grab(f):
    eye = (1.35, 1.36, -1.22)
    night(f, eye, (-.1, 1.27, -2.14), 45, 3)
    ear = (NAP[0] - .33, 1.36, NAP[2] + .17)
    caught = f.u > 1.5
    at = mixed((-1.35, 1.62, -1.45), ear, min(1, f.u / 1.5) ** .8)
    if caught:
        at = (ear[0] - .1 * ease(f.u, 1.55, 2.0), ear[1], ear[2])
    george(f)
    pos, yaw, p = walk(RUSH[0], f.u - .6, *RUSH[1:])
    lunge = dict(spine=20, head_p=-12, lhip_p=26, lkn=26, rhip_p=-18, rkn=12, lsh_p=-30, lsh_r=30, lel=40)
    f.actor("alex", pos, yaw - 4, [(0, p), (1.35, lunge, .15)], "yell" if .15 < f.u < 1.5 else "surprised", jaw=0 if caught else .25,
            reach={"r": (at[0] - .1, at[1] - .02, at[2])} if caught else None, touch=("george",))
    word(f, "bla", at, .19 if not caught else .15, eye, roll=0 if caught else 10 * math.sin(5 * f.u))
    countdown(f)


@SHORT.shot("idea", 3.6, still=.8, sky="night")
def idea(f):
    eye = (-1.5, 1.42, .95 - .6 * ease(f.u, 1.2, 3.4))
    night(f, eye, (-.98, 1.44, LANE), 40, 2 * f.k)
    f.actor("alex", (-1.0, 0, LANE), -4, [(0, "gag"), (.7, "relax", .3), (1.7, "think", .35)],
            "closed" if f.u < .75 else "neutral" if f.u < 1.75 else "smug", gaze=0 if f.u < 1.8 else 2)
    countdown(f)


@SHORT.shot("hold", 2.8, still=.72, sky="night", allow=("stiff",))
def hold(f):
    shake = .016 * ease(f.u, .3, 2.2)
    dx, dy = shake * math.sin(71 * f.u), shake * math.sin(57 * f.u + 1)
    eye = (-.42, 1.5, .02)
    night(f, eye, (-.98, 1.56, LANE), 40, -9, lum=1.1)
    joints = f.actor("alex", (-1.0 + dx, 0, LANE + dy), 30, ("gag", dict(spine=2, spine_r=7 * math.sin(5 * f.u), head_p=-3)), "surprised",
            gaze=2 if f.u % 1.1 < .5 else -2, jaw=0)
    for j, (x, y, h) in enumerate([(-.17, 1.42, .07), (.23, 1.53, .085), (-.2, 1.6, .085), (.17, 1.75, .1), (-.1, 1.86, .1)]):
        q = ease(f.u, .3 + .33 * j, .75 + .33 * j)
        if q > 0:      # each one squeezes out between the fingers and hangs there, shaking
            at = mixed(mouth(joints, 30, .3), (-1.0 + x, y, -.78 if x > 0 else -.95), q)
            word(f, "HA", (at[0] + dx, at[1] + dy, at[2]), h * (.3 + .7 * q), eye, LAUGH if j % 2 else WORD,
                 (-14 if x > 0 else 14) + 500 * shake * math.sin(40 * f.u + 2 * j))
    countdown(f)


@SHORT.shot("past", 3.4, still=.72, sky="night", allow=("stiff",))
def past(f):
    eye = (2.75, 1.32, -3.55)
    night(f, eye, (.2, 1.15, -1.5), 39, -2, lum=1.25)
    george(f)
    snore(f, eye, 2)
    pos, yaw, p = walk(PAST[0], f.u, *PAST[1:])
    hands = {k: v for k, v in pose(rig("alex"), "gag").items() if k[1:] in ("sh_p", "sh_r", "sh_y", "el")}
    f.actor("alex", (pos[0], 0, pos[2] + .01 * math.sin(60 * f.u)), yaw + 12, {**p, **hands}, "surprised", jaw=0, gaze=2)
    countdown(f)


@SHORT.shot("done", 2.6, still=.8, sky="night")
def done(f):
    night(f, (3.3, .55, 1.4), (2.68, 1.24, LANE), 52, 6)
    pos, yaw, p = walk(LAST[0], f.u, *LAST[1:])
    f.actor("alex", pos, yaw - 55 * ease(f.u, 1.5, 1.75), [(0, p), (1.5, "cheer", .2)], "worried" if f.u < 1.5 else "yell",
            jaw=0 if f.u < 1.5 else .75)
    countdown(f)


@SHORT.shot("burst", 2.8, still=.62, sky="night")
def burst(f):
    eye = (3.12, 1.2, .16 + .12 * f.k)
    night(f, eye, (2.85, 1.42, LANE), 52, -7)
    f.actor("alex", (2.85, 0, LANE), 14, [(0, "cheer"), (GASP - .1, "hands_up", .15)], "yell" if f.u > GASP else "surprised",
            jaw=max(.35, SHORT.mouth(f.t, "alex")[0]) if f.u > GASP else .15)
    for j in range(30):
        q = (f.u - GASP - .07 * j) / 1.3
        if 0 < q < 1:
            a, r = 2.4 * j, .16 + .95 * q ** .7
            at = (2.85 + .8 * r * math.cos(a), 1.5 + r * abs(math.sin(a)), LANE + .2 + .3 * q)    # up and out, clear of the caption
            word(f, ("BLA", "HA", "BLA")[j % 3], at, .05 + .12 * q, eye, (WORD, LAUGH, PALE)[j % 3], 40 * math.sin(a) + 60 * q)


@SHORT.shot("behind", 3.2, still=.55, sky="night", allow=("stiff",))
def behind(f):
    night(f, (3.42, 1.5, 1.05), (2.42, 1.44, -1.2), 43, 0, lum=1.1)
    f.actor("alex", (2.85, 0, LANE), 30, [(0, "cheer"), (.45, ("relax", dict(spine=-3)), .5)], "grin" if f.u < 1.1 else "surprised",
            gaze=0 if f.u < 1.1 else -2)
    f.actor("george", (1.98, 0, -1.5), 42, [(0, "tall"), (1.0, ("tall", dict(head_p=4)), .3)], "neutral")


@SHORT.shot("better", 3.4, still=.55, sky="night", allow=("stiff",))
def better(f):
    night(f, (.98, 1.72, -.38), (2.4, 1.38, -1.02), 43, 0, lum=1.1)
    f.actor("alex", (2.85, 0, LANE), -78, [(0, ("relax", dict(spine=-3))), (.55, "think", .4), (2.3, "point", .3)],
            "surprised" if f.u < .5 else "neutral" if f.u < 1.9 else "smug")
    f.actor("george", (1.92, 0, -1.2), 78, [(0, "crossed"), (2.5, ("crossed", dict(head_p=7)), .25)], "neutral")


SHORT.line("01", "yap", .15, "Alex has never|!!SHUT UP.", "Alex nu a tăcut|!!NICIODATĂ.")
SHORT.line("02", "job", .1, "So he gets|one job./Get past George/without|!!A SOUND.",
           "Așa că are|o singură treabă./Să treacă de George/fără|!!NICIUN SUNET.")
SHORT.line("03", "ready", .2, "Twenty seconds.|Go.", "20 de secunde.|Start.")
SHORT.line("04", "grab", .1, "No, no, no, no...", "Nu, nu, nu, nu...")
SHORT.line("05", "idea", .75, "Oh no./He thought of|a joke.", "O, nu./I-a venit|o glumă.")
SHORT.line("06", "hold", .5, "Alex.../Don't.", "Alex.../Nu.")
SHORT.line("07", "past", .9, "It's not even|a good joke.", "Nici măcar nu e|o glumă bună.")
SHORT.line("08", "done", 1.5, "!!HE DID IT!", "!!A REUȘIT!")
SHORT.line("09", "burst", 0, "WHAT DO YOU CALL/A SLEEPING|!!GUARD?!", "CUM ÎI ZICI/UNUI PAZNIC|!!ADORMIT?!", who="alex")
SHORT.line("10", "behind", 1.0, "George.", "George.", who="george")
SHORT.line("11", "better", .7, "...That's better|than mine.", "...E mai bună|decât a mea.", who="alex")

for shot, path in (("creep", CREEP), ("past", PAST), ("done", LAST)):
    for k, at in enumerate(steps(path[0], *path[1:])):
        SHORT.sfx(shot, at, f"footstep_tile_{k % 3 + 1}", .1, .2)
for k, at in enumerate(steps(RUSH[0], *RUSH[1:])):
    SHORT.sfx("grab", .6 + at, f"footstep_tile_{k % 3 + 1}", .16, .2)
for j in range(9):
    SHORT.sfx("yap", .1 + .27 * j, f"type_tick_{j % 3 + 1}", .1, .2)          # the letters piling up
for j in range(20):
    SHORT.sfx("creep", j, "m6_switch_click", .1 if j < 15 else .2, .2)         # the countdown
SHORT.sfx("ready", .3, "m8_cloth_1", .3, .5)
SHORT.sfx("ready", 1.15, "melee_swing", .25, .2)                               # throwing the key away
SHORT.sfx("slip", .6, "m6_tink", .4, .6)
SHORT.sfx("slip", .95, "melee_swing", .25, .2)
SHORT.sfx("grab", 1.45, "m8_cloth_2", .4, .5)
for j in range(5):
    SHORT.sfx("hold", .3 + .33 * j, "m6_tink", .14 + .03 * j, .4)
SHORT.sfx("done", 1.0, "m8_bell", .2, 1.5, fade=.02)
SHORT.sfx("burst", GASP, "rig_low_boom", .42, 1.8, start=.45, fade=.02)   # the file swells for half a second first
SHORT.sfx("behind", .35, "boot_step_tile", .55, .5)
outro.add(SHORT)


def band():
    """Bouncy while he talks, tiptoe pizzicato on the countdown's grid, dead silence on every joke."""
    m, at = Score(SHORT.seconds), SHORT.when
    # he will not shut up
    for k in range(20):
        t = .15 * k
        m.note(t, (72, 76, 79, 76, 74, 77, 81, 77, 72, 76, 79, 84, 83, 79, 77, 74, 76, 79, 77, 74)[k], .16, .15)
        if k % 2 == 0:
            m.note(t, (48, 55, 50, 55, 48, 55, 48, 43, 48, 43)[k // 2], .22, .24)
            (m.kick if k % 4 == 0 else m.snare)(t, .3 if k % 4 == 0 else .16)
    m.stop(at("yap", 2.92), at("job", 0))

    def sneak(a, b, beat, up=0, loud=1.0):
        """Tiptoe theme in D minor: bass on the beat, a cheeky answer off it."""
        bass = (38, 45, 41, 45, 38, 45, 40, 37)
        tune = (62, None, 65, 64, 62, None, 68, 69, None, 65, 62, None, 61, 62, 61, None)
        for k in range(int((b - a) / (beat / 2) + .01)):
            t = a + k * beat / 2
            if k % 2 == 0:
                m.note(t, bass[k // 2 % 8] + up, beat * .8, .3 * loud)
            else:
                m.shaker(t, .12 * loud)
            if tune[k % 16]:
                m.note(t, tune[k % 16] + up, beat * .55, .17 * loud)
                m.note(t, tune[k % 16] + 12 + up, beat * .3, .05 * loud, "bell")
    sneak(at("job", 0), at("ready", 0) - .1, .5, loud=.8)
    m.roll(at("ready", .2), at("ready", 1.5))
    m.kick(at("ready", 1.5), .5)
    m.chord(at("ready", 1.5), (38, 50, 57, 62), .5, .13)
    sneak(at("creep", 0), at("slip", .5), .5)
    # the word is loose
    m.stop(at("slip", .5), at("slip", 1.0))
    m.slide(at("slip", 1.0), 62, 74, .9, .11)
    for k in range(19):
        m.note(at("grab", .08 * k), 57 + k, .12, .16)
        if k % 2 == 0:
            m.kick(at("grab", .08 * k), .22)
    m.chord(at("grab", 1.52), (50, 57, 62, 68), .5, .15)
    # the idea
    for k in range(5):
        m.note(at("idea", .2 + .5 * k), (38, 37, 38, 41, 44)[k], .45, .2)
    for k, key in enumerate((74, 78, 81, 86)):
        m.note(at("idea", 2.35 + .09 * k), key, .8, .13, "bell")
    # holding it in
    for k in range(7):
        m.chord(at("hold", .4 * k), (50 + k, 56 + k, 62 + k), .42, .035 + .008 * k, "strings")
    for k in range(6):
        m.kick(at("hold", .47 * k), .38)
        m.kick(at("hold", .47 * k + .14), .2)
    sneak(at("past", 0), at("done", 1.0), .4, 2)
    m.roll(at("done", .2), at("done", 1.45), .03, .2)
    # he did it
    for t, keys in ((1.5, (62, 66, 69)), (1.68, (62, 66, 69)), (1.86, (66, 69, 74))):
        m.chord(at("done", t), keys, .16 if t < 1.8 else .7, .13, "brass")
        m.kick(at("done", t), .4)
    m.cymbal(at("done", 1.86), .3)
    # everything comes out
    go = at("burst", GASP)
    m.stop(at("burst", 0), go)
    m.cymbal(go, .5, 2)
    for k in range(15):
        t = go + .13 * k
        m.chord(t, (74 - k % 5, 62 + k % 3), .13, .09, "brass")
        m.note(t, (38, 50)[k % 2], .15, .28)
        (m.kick if k % 2 == 0 else m.snare)(t, .4 if k % 2 == 0 else .25)
    m.stop(at("behind", 0), at("behind", 1.9))
    m.slide(at("behind", 2.1), 50, 44, .9, .1)
    # ba dum tss, on the finger
    m.snare(at("better", 2.3), .4)
    m.kick(at("better", 2.48), .6)
    m.cymbal(at("better", 2.66), .5, .9)
    # outro: the first tune comes back
    for k in range(18):
        t = at("outro", .15 * k)
        m.note(t, (72, 76, 79, 76, 74, 77, 81, 77, 76, 79, 84, 79, 77, 81, 79, 77, 74, 71)[k], .16, .15)
        if k % 2 == 0:
            m.note(t, (48, 55, 50, 55, 48, 55, 50, 43, 43)[k // 2], .22, .24)
            (m.kick if k % 4 == 0 else m.snare)(t, .3 if k % 4 == 0 else .16)
    m.chord(at("outro", 2.7), (48, 60, 64, 67, 72), .45, .13)
    m.kick(at("outro", 2.7), .4)
    return m.a


SHORT.music("yap", 0, band(), .72, SHORT.seconds)
SHORT.cover("grab", 1.8)
