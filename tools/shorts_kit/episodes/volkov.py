"""Short 09: Volkov had to bring the getaway van. He has been selling it, one part at a time.

The van in the first half is a painted sheet of cardboard with two chairs behind it. Every shot before "reveal"
looks at it from the front, so nothing gives it away. George drives the real one in at the end.
Waived checks: Volkov and George are deadpan, "wheels" hides their feet, and "lights" shows their backs."""
import math

from .. import gfx, outro, sets
from ..cast import run
from ..gfx import block, column, ease, glow, mixed
from ..score import Score
from ..short import Short

SHORT = Short("09_Volkov", "He Sold the Getaway Van", "A vândut mașina de evadare",
              "Volkov had one job: bring the getaway van. He found a buyer first.\n\n"
              "An original in-engine short from Call of Acaristan, made with AI assistance. "
              "The related video shows how the game came together.\n\n#GameDev #IndieGame #CallOfAcaristan",
              "Volkov avea o singură treabă: să aducă duba de evadare. Înainte de asta, i-a găsit un cumpărător.\n\n"
              "O scenetă originală făcută în motorul jocului Call of Acaristan, cu ajutorul AI. "
              "Videoclipul asociat arată cum a apărut jocul.\n\n#GameDev #IndieGame #CallOfAcaristan")
SEAT = -.78                     # both chairs stand on this z, the cardboard on z 0
AX, VX = -.43, .43              # Alex drives (screen right), Volkov sits beside him
CLICK = (150, 206, 255)
TURNS = (.5, .9, 1.3)              # he tries the key
HIDE = ((-.74, .32), (.74, .32))   # crates in front of the paint cans, until somebody asks about the wheels
SLAP, POP, EGG, SLAM, ON = 2.35, 3.1, 4.75, 4.4, 1.65       # he pats the van, a can pops out, the egg lets go, the van lands, the headlights come on


WARM, HEAD = (255, 205, 140), (255, 236, 200)
# One just inside the windscreen, so it lights the faces and not the roof, and a weak one far off for the paint.
CAB = (glow(.08, 1.5, -.14, WARM, .9, 1.7), glow(0, 1.4, 2.7, WARM, .45, 5))


def scene(f, eye, look, lens, roll=0, alarm=1.0, lum=1.0, lamps=(), push=.06, cones=True, **kw):
    """The depot at night. alarm: how strong the red lamp is that sweeps round behind them. push: how far the camera creeps in."""
    eye = mixed(eye, look, push * f.k)
    a, beat = f.t * 3.7, .6 + .4 * math.sin(f.t * 7.5)
    red = [glow(2.6 * math.cos(a), 2.7, -3.6 + 1.2 * math.sin(a), (255, 44, 30), 2.6 * alarm * beat, 5.5)] if alarm else []
    docks = [glow(x, 3.7, -5.0, WARM, 1.3, 4.5) for x in (-1.75, 1.95)]      # the two lamps that are on
    f.camera(eye, look, lens, roll, mood="hand", lum=lum, lamps=(*docks, *red, *lamps), **kw)
    f.depot(night=True, cones=cones)


def stand_in(f, fall=0, roll=0, cans=(2, 2), drop=0, sheet=0, top=0, wide=2.1, aside=0, crates=None):
    """The cardboard van on its paint cans, the chairs behind it, and a bedsheet to hide the empty depot.

    top, wide, aside: hang the sheet for a view into the cab. crates: where the two that hide the paint cans stand."""
    sets.van_cutout(f.m, 0, -drop, 0, fall, roll)
    for x, n in zip((-.72, .72), cans):
        sets.cans(f.m, x, -.18, n)
    sets.bedsheet(f.m, SEAT - .62, wide, sheet, top, aside)
    for k, (x, z) in enumerate(crates or ()):
        sets.crate(f.m, x, .24, z, .48, sets.CRATES[k])
    for x in (AX, VX):
        sets.chair(f.m, x, SEAT - .06, 0)
    for k, c in enumerate(((150, 52, 40), (44, 84, 120))):         # Alex is short, so he sits on two phone books
        block(f.m, AX, .515 + .05 * k, SEAT - .04, .34, .048, .3, c, 0)


def drive(f, who, x, pose=None, face="neutral", **kw):
    """Someone sitting on a chair behind the windscreen."""
    return f.actor(who, (x, .1 if who == "alex" else 0, SEAT), 0, pose or ("sit", {}), face, **kw)


@SHORT.shot("job", 4.0, still=.6, sky="night")
def job(f):
    scene(f, (.24, 1.42, 4.6), (.4, 1.06, 0), 39, alarm=0, lum=1.1, lamps=[glow(.6, 2.3, 2.3, WARM, 1.5, 3.6)], push=.08)
    wobble = 13 * math.exp(-3.2 * (f.u - SLAP)) * math.sin(15 * (f.u - SLAP)) if f.u > SLAP else 0
    stand_in(f, max(0, wobble), .4 * wobble, top=2.3, wide=2.5, aside=-.06, crates=HIDE)
    pat = mixed((.84, 2.05, .5), (.8, 1.9, .16), ease(f.u, SLAP - .13, SLAP))      # on the cream roof, where a black glove shows
    f.actor("volkov", (1.0, 0, .68), -22, [(0, "tall"), (.35, "shrug", .3), (1.3, "hips", .35), (1.9, "relax", .3), (2.65, "hands_up", .2), (3.2, "relax", .35)],
            "smug" if f.u < 2.5 else "surprised", reach={"l": pat}, hold=ease(f.u, 1.95, 2.2) * (1 - ease(f.u, 2.5, 2.75)))


@SHORT.shot("run", 1.8, still=.5, sky="night", allow=("skate",))
def go(f):
    z = -9.2 + 3.9 * f.u
    scene(f, (.75, 1.05, z + 2.5), (.05, 1.18, z), 44, 5, lum=1.1, lamps=(glow(.7, 1.9, z + 1.4, WARM, 1.5, 3.0),), push=0)
    f.actor("alex", (0, .02, z), 0, run(3.9 * f.u, lean=16), "yell", jaw=None)


@SHORT.shot("key", 3.9, still=.62, sky="night", allow=("jump_cut", "stiff"))
def key(f):
    eye = (-.03, 1.5, 2.2)
    scene(f, eye, (0, 1.29, -.4), 35, lamps=CAB, push=.07)
    stand_in(f, top=2.3, wide=3.2, crates=HIDE)
    jolt = max((math.exp(-14 * (f.u - t)) for t in TURNS if f.u >= t), default=0)
    hand = (AX + .3, 1.04 - .04 * jolt, SEAT + .42)
    drive(f, "alex", AX, [(0, ("sit", dict(spine=12, head_p=6))), (1.7, ("sit", dict(spine=1, head_y=38)), .25)],
          "worried" if f.u < 1.7 else "surprised", gaze=0 if f.u < 1.7 else 2,
          reach={"r": hand, "l": (AX - .16, 1.05, SEAT + .4)}, hold=1 - ease(f.u, 1.6, 1.85))
    drive(f, "volkov", VX, [(0, ("sit", dict(head_y=-26))), (1.5, ("sit", dict(head_y=34, spine_r=5)), .35)], "neutral",
          gaze=0 if f.u < 2.4 else -2)                              # asked about the engine, he studies the wall
    for j, t in enumerate(TURNS):                                 # against the dark sheet between them, one at a time
        q = (f.u - t) / .38
        if 0 < q < 1:
            sets.word(f.m, "click", (-.035, 1.3 + .1 * q + .05 * j, -.05), .085 + .03 * ease(q, 0, .3), eye, CLICK, (-9, 7, -4)[j])


@SHORT.shot("engine", 2.0, still=.65, sky="night")
def engine(f):
    scene(f, (.66, 1.44, 1.35), (VX + .06, 1.2, SEAT), 27, -3, lamps=CAB, push=.09)
    stand_in(f, top=2.3, wide=3.2)
    up = ease(f.u, .75, 1.05)
    at = mixed((VX + .2, .58, SEAT + .3), (VX + .19, 1.03, SEAT + .36), up)
    drive(f, "volkov", VX, [(0, ("sit", dict(head_y=0))), (.1, ("sit", dict(head_y=24)), .25)], "smug", reach={"r": at})
    drive(f, "alex", AX, ("sit", dict(head_y=40)), "surprised", gaze=2)
    sets.cash(f.m, (at[0], at[1] + .02, at[2] + .05), 3, 0, .17)


@SHORT.shot("wheels", 4.3, still=.76, sky="night", allow=("skate",))
def wheels(f):
    slip = ease(f.u, POP, POP + .15)
    scene(f, (.08, .4, 2.05), (0, .84, 0), 54, 2, lamps=(glow(.08, 1.05, .95, WARM, 1.5, 1.8),))
    stand_in(f, 0, -8 * slip, (2, 1 if f.u > POP else 2), .09 * slip, top=2.85, wide=3.1, aside=.35 * slip)
    if f.u > POP:                                                 # the top can on that side pops out and rolls away along the bumper
        q = f.u - POP
        a = sets.Mesh()
        column(a, 0, -.09, 0, .15, .18, (161, 178, 180))
        column(a, 0, -.055, 0, .154, .1, (222, 170, 40))
        block(a, 0, .092, 0, .2, .006, .05, (60, 70, 84))          # a stripe on the lid, or nobody sees it roll
        hop = max(.15, .28 - 2 * q * q) + .05 * max(0, math.sin(9 * (q - .25))) * math.exp(-3 * q) * (q > .25)
        a, b = a, sets.Mesh()
        b.add(a, gfx.m_mul(gfx.rot_z(math.degrees(1.75 * q / .15)), gfx.rot_x(90 * ease(q, 0, .12))), (.74 - 1.75 * q, hop, .02 + .32 * ease(q, 0, .2)))
        f.m.add(b, gfx.rot_y(0), (0, 0, 0))
    out = ease(f.u, .05, .4)
    for who, x, turn, face in (("alex", AX - .05, 40 * ease(f.u, 1.3, 1.6), "worried" if f.u < 1.3 else "surprised"),
                               ("volkov", VX, -34 * ease(f.u, 1.75, 2.0), "neutral" if f.u < 1.8 else "smug")):
        down = .09 * slip * (1.8 if x > 0 else .2)                # they hang out over the bonnet to look
        lean = dict(spine=40 + 14 * out - (6 if x > 0 else 0), head_p=-20 * out - .15 * abs(turn), head_y=turn, lkn=4, rkn=4)
        f.actor(who, (x, (.07 if x < 0 else -.04) - down, -.42), 0, ("relax", lean), face,
                reach={k: (x + e * .19, 1.04 - down, .06) for k, e in (("r", 1), ("l", -1))})


@SHORT.shot("plate", 5.5, still=.42, sky="night")
def dish(f):
    scene(f, (-.4, 1.56, 1.55), (.02, 1.095, SEAT + .1), 37, 3, lamps=(*CAB, glow(-.35, 1.3, .3, WARM, .8, 1.2)), push=.05)
    stand_in(f, top=2.3, wide=3.6)
    lift, flip = ease(f.u, .65, .95), ease(f.u, .95, 1.3)
    c = mixed((AX, 1.09, SEAT + .5), (AX + .02, 1.145, SEAT + .52), lift)
    a = math.radians(30 * math.sin(10 * f.u) * (1 - ease(f.u, .45, .7)))
    grip = {k: (c[0] + e * .17 * math.cos(a), c[1] + e * .17 * math.sin(a), c[2] - .03) for k, e in (("r", 1), ("l", -1))}
    f.actor("alex", (AX, .14, SEAT), 0, [(0, ("sit", dict(spine=5))), (.7, ("sit", dict(spine=-4, head_p=12)), .25), (3.0, ("sit", dict(spine=-2, head_y=36)), .25)],
            "worried" if f.u < .8 else "neutral", reach=grip, gaze=0 if f.u < 3.0 else 2)
    tilt = mixed(-62, 90, flip)                                   # it leans like a wheel, then he tips it over toward us between his hands
    sets.dish(f.m, c, tilt)
    gfx.post(f.m, (AX, .8, -.12), (AX, 1.05 - .1 * lift, SEAT + .54), .035, sets.WOOD)          # the broomstick it was sitting on
    if f.u > .6:                                                  # breakfast is still on it, until it is not
        s, n = math.sin(math.radians(tilt)), math.cos(math.radians(tilt))
        free = max(0, f.u - EGG)
        up, down = .022 - .025 * max(0, min(f.u, EGG) - 2.3), 5 * free ** 2
        sets.egg(f.m, (c[0] - .01, c[1] + .003 * n + up * s - down, c[2] + .003 * s - up * n + .06 * ease(free, 0, .12)), tilt, 0, 0, .074)
    count = .03 * abs(math.sin(8 * f.u)) if f.u < 2.6 else 0      # he counts the wheel money until there is a sale to make
    at = (VX - .03, 1.08, SEAT + .36)
    drive(f, "volkov", VX, [(0, ("sit", dict(head_p=14))), (2.7, ("sit", dict(head_y=-36, head_p=0, spine_r=-5)), .3)],
          "neutral" if f.u < 2.8 else "smug", reach={"r": (at[0] + .1, at[1] - .03, at[2]), "l": (at[0] - .1 - count, at[1] + count, at[2])})
    sets.cash(f.m, (at[0], at[1] - .04, at[2] + .05), 6, 0, .17)


@SHORT.shot("reveal", 5.1, still=.5, sky="night", allow=("stiff",))
def reveal(f):
    q = ease(f.u, .2, 1.6)
    a, r = -math.radians(14 + 91 * q), 3.7 - .35 * q - .3 * ease(f.u, 1.5, 5.1)
    eye = (r * math.sin(a), 1.5 + .95 * q, SEAT * .5 + r * math.cos(a))
    scene(f, eye, (0, 1.05 - .05 * q, SEAT * .5), 44, 0, alarm=.3, lamps=(glow(-2.0, 2.1, .2, WARM, 1.25, 3.6),), push=0)
    fall = 0 if f.u < SLAM - .5 else min(89, 89 * ((f.u - SLAM + .5) / .5) ** 2)
    stand_in(f, fall, sheet=ease(f.u, SLAM + .2, SLAM + .45), crates=((2.1, .5), (1.75, 1.3)))      # and then the sheet gives up too
    if f.u > SLAM:
        for k, (x, z) in enumerate(((-.95, .3), (-.95, 1.0), (-.95, 1.8), (-.3, 2.2), (.4, 2.2), (.95, 1.6), (.95, .7))):    # out from under the edges
            sets.dust(f.m, x, .03, z, min(1, .12 + (f.u - SLAM) / .7), 11 + k % 3, .9, (178, 168, 150))
    drive(f, "alex", AX, [(0, ("sit", dict(head_y=30))), (1.3, ("sit", dict(head_y=-66, twist=-14)), .4), (SLAM - .1, ("sit", dict(head_y=0, spine=-8)), .12)],
          "neutral" if f.u < 1.4 else "surprised")
    drive(f, "volkov", VX, [(0, ("sit", dict(head_y=-8))), (2.2, ("sit", dict(head_y=-70, twist=-12)), .4)], "neutral" if f.u < 2.6 else "smug")


@SHORT.shot("who", 2.3, still=.2, sky="night", allow=("same_pose",))
def who(f):
    on = ease(f.u, ON, ON + .1)
    shake = .012 * math.sin(60 * f.u) if f.u < 1.0 else 0
    scene(f, (-.16, 1.42, 2.95), (-.08, 1.06, SEAT), 38, -3, alarm=.7, push=.03, lamps=(glow(.55, 1.8, 1.0, WARM, 1.7 - .8 * on, 3.2),
                                                                                *(glow(x, 1.1, -4.3, HEAD, .01 + 1.5 * on, 6) for x in (-.7, .7))))
    stand_in(f, 89, sheet=1)
    f.actor("alex", (-.35 + shake, 0, -.42), 0, [(0, ("hands_up", dict(head_y=38))), (.45, ("cheer", dict(head_y=30, head_p=4)), .2),
                                                 (1.05, ("lean_in", dict(head_y=42)), .25), (ON + .05, ("recoil", dict(head_y=0)), .15)],
            "yell" if f.u < 1.1 else "surprised", jaw=None if f.u < 1.1 else 0)
    drive(f, "volkov", VX, [(0, ("sit", dict(head_y=-20, spine=-8))), (1.1, ("sit", dict(spine=0, head_y=16)), .25)], "neutral" if f.u < ON else "surprised")


@SHORT.shot("lights", 2.6, still=.62, sky="night", allow=("stiff", "jump_cut"))
def lights(f):
    z = -13.5 + 8.6 * ease(f.u, -.5, 2.0)
    scene(f, (0, 1.42, 2.4), (0, 1.2, -4), 40, 1, alarm=.6, cones=False, lamps=(glow(0, .55, max(z + 2.0, -9), HEAD, 1.0, 4.2),))
    stand_in(f, 89, sheet=1)
    buzz(f, z)
    f.actor("alex", (-.6, 0, -.42), 180, [(0, ("recoil", dict(lhip_p=3, rhip_p=-3, lkn=3, rkn=3))), (.7, "relax", .4), (1.8, ("relax", dict(head_y=-62)), .3)], "surprised")
    f.actor("volkov", (.62, 0, -.42), 180, [(0, "tall"), (1.0, ("relax", {}), .4)], "neutral")


def buzz(f, z):
    """George in the real van, with the engine shaking it."""
    y = .006 * math.sin(f.t * 60)
    sets.van(f.m, 0, y, z)
    return y


@SHORT.shot("george", 3.4, still=.62, sky="night", allow=("stiff",))
def george(f):
    z = -4.1
    scene(f, (.12, 1.4, z + 2.1), (-.27, 1.18, z - .4), 32, 0, alarm=0, lum=1.05,
          lamps=[glow(-.25, 1.5, z - .14, WARM, .72, 1.7)], push=.1)
    y = buzz(f, z)
    at = mixed((-.21, 1.13, z - .43), (-.38, 1.22, z - .43), ease(f.u, 2.3, 2.7))
    f.actor("george", (-.43, y, z - .78), 0, [(0, ("sit", dict(head_p=0))), (2.3, ("sit", dict(head_p=-4)), .3)], "neutral",
            reach={"r": (at[0] + .07, at[1], at[2] - .02)})
    sets.mug(f.m, at)


@SHORT.shot("refund", 3.5, still=.6, sky="night")
def refund(f):
    scene(f, (.08, 1.5, -4.75), (.02, 1.22, -1.9), 38, 0, alarm=0, lum=1.1, lamps=[glow(.1, 1.0, -4.9, HEAD, 1.4, 5.0)])
    stand_in(f, 89, sheet=1)
    f.actor("alex", (-.44, 0, -2.0), 180, [(0, "relax"), (.35, ("relax", dict(head_y=-46)), .35), (2.35, ("facepalm", {}), .35)], "neutral")
    out = ease(f.u, .8, 1.05)                                     # the money comes out of his coat
    at = mixed((.44, 1.02, -2.0), (.44, 1.26, -2.42), out)
    f.actor("volkov", (.44, 0, -2.0), 180, [(0, ("relax", {})), (.8, ("tall", dict(spine=-7)), .3)], "surprised" if f.u < .75 else "smug",
            reach={"r": (at[0] - .1, at[1] + .04, at[2] + .04), "l": (at[0] + .12, at[1] - .01, at[2] + .06)}, hold=ease(f.u, .55, .85))
    if out > 0:
        sets.cash(f.m, at, 9, 180, .06 + .14 * out)


SHORT.line("01", "job", .15, "Volkov had|one job./Bring the|!!GETAWAY VAN.", "Volkov avea|o singură treabă./Să aducă duba|!!DE EVADARE.", turns=(2.15,))
SHORT.line("02", "run", .1, "!!GO GO GO!", "!!HAI HAI HAI!", who="alex")
SHORT.line("03", "key", 1.75, "Where's|the engine?", "Unde e|motorul?", who="alex")
SHORT.line("04", "engine", .4, "Sold it.", "L-am vândut.", who="volkov")
SHORT.line("05", "wheels", .4, "And the wheels?", "Și roțile?", who="alex")
SHORT.line("06", "wheels", 2.0, "Sold them.", "Le-am vândut.", who="volkov")
SHORT.line("07", "plate", 1.35, "This is|a plate.", "Asta e|o farfurie.", who="alex")
SHORT.line("08", "plate", 3.55, "Ten dollars.", "Zece dolari.", who="volkov")
SHORT.line("09", "reveal", 1.6, "He sold|the whole van.", "A vândut|toată duba.")
SHORT.line("10", "who", .1, "!!WHO BOUGHT IT?!", "!!CINE A CUMPĂRAT-O?!", who="alex")
SHORT.line("11", "george", .5, "Runs great.", "Merge perfect.", who="george")
SHORT.line("12", "refund", 1.1, "No refunds.", "Nu dau|banii înapoi.", who="volkov")

SHORT.sfx("job", SLAP, "melee_hit", .3, .4)                       # the slap, and the van answering it
SHORT.sfx("job", SLAP + .05, "door_rattle", .22, 1.0)
for k in range(2):
    SHORT.sfx("run", .9 * k, "m8_klaxon", .2, fade=.03)
for k in range(7):
    SHORT.sfx("run", .05 + .243 * k, f"footstep_tile_{k % 3 + 1}", .32, .2)
for k in range(4):
    SHORT.sfx("key", .95 * k, "m8_klaxon", .035, fade=.1)         # the alarm goes on, further away
for t in TURNS:
    SHORT.sfx("key", t, "empty_click", .5, .3)
    SHORT.sfx("key", t + .03, "m8_creak", .1, .22, fade=.02)
SHORT.sfx("engine", .78, "m6_paper", .5, .5)
SHORT.sfx("wheels", .1, "m8_creak", .2, .6)
SHORT.sfx("wheels", POP, "m7_tin_clatter", .6, 1.1)
SHORT.sfx("wheels", POP + .12, "m6_land", .5, .5)
for k in range(4):
    SHORT.sfx("plate", .05 + .16 * k, "m8_creak", .1, .14, fade=.02)
SHORT.sfx("plate", .78, "m6_tink", .4, .6)
SHORT.sfx("plate", 1.02, "melee_swing", .25, .25)
SHORT.sfx("plate", EGG + .3, "squelch_head", .6, .5)              # out of sight, below the bonnet
SHORT.sfx("reveal", .2, "wind_gust", .22, 1.5, fade=.3)
SHORT.sfx("reveal", SLAM - .45, "m8_creak", .25, .45)
SHORT.sfx("reveal", SLAM, "m8_fall_heavy", .75, 1.2)
SHORT.sfx("reveal", SLAM + .2, "m8_cloth_1", .5, .5)
SHORT.sfx("who", 1.2, "drip_echo", .3, 1.0)                       # the whole depot thinks about it
SHORT.sfx("who", ON, "m8_breaker_pop", .5, .5)
SHORT.sfx("who", ON + .05, "m8_engine", .14, .6, fade=.05)
SHORT.sfx("lights", 0, "m8_engine", .34, 2.6, fade=.08)
SHORT.sfx("lights", 1.75, "m8_creak", .25, .4)
for k in range(2):
    SHORT.sfx("george", 2.6 * k, "m8_engine", .1, 2.8 if k == 0 else .8, fade=.2)
    SHORT.sfx("refund", 2.6 * k, "m8_engine", .045, 2.8 if k == 0 else .9, fade=.2)
SHORT.sfx("refund", .85, "m6_paper", .5, .5)
SHORT.sfx("refund", 2.55, "melee_hit", .16, .3)
outro.add(SHORT)


def band():
    """A heist band that Volkov sells off with the van: every "sold" costs it players. George drives up with all of them."""
    m, at = Score(SHORT.seconds), SHORT.when
    bass = (40, 40, 43, 40, 45, 43, 40, 38)
    tune = (76, None, 79, 78, None, 76, 71, None, 74, None, 76, None, 71, 69, 71, None)

    def groove(a, b, players, beat=.5, loud=1.0, first=0):
        """players: any of bass, drums, shaker, tune, brass."""
        for k in range(int((b - a) / (beat / 4) + .01)):
            t, n = a + k * beat / 4, k + first
            if "bass" in players and n % 2 == 0:
                m.note(t, bass[n // 2 % 8], beat * .5, (.34 if n % 4 == 0 else .24) * loud)
            if "drums" in players and n % 4 == 0:
                (m.kick if n % 8 == 0 else m.snare)(t, (.42 if n % 8 == 0 else .24) * loud)
            if "shaker" in players:
                m.shaker(t, (.16 if n % 4 == 2 else .08) * loud)
            if "tune" in players and n % 2 == 0 and tune[n // 2 % 16]:
                m.note(t, tune[n // 2 % 16], beat * .6, .13 * loud, "bell")
            if "brass" in players and n % 16 in (0, 3, 6):
                m.chord(t, (64, 67, 71) if n % 32 < 16 else (62, 66, 69), .13, .07 * loud, "brass")

    def till(t):
        """A cash register."""
        for k, key in enumerate((88, 95)):
            m.note(t + .07 * k, key, .6, .16, "bell")

    def power_down(t):
        m.slide(t, 52, 38, .55, .13)
    everyone = ("bass", "drums", "shaker", "tune", "brass")
    groove(at("job", 0), at("run", 0), ("bass", "shaker", "tune", "drums"), loud=.85)
    m.roll(at("job", 3.5), at("run", 0), .04, .2)
    m.cymbal(at("run", 0), .35)
    groove(at("run", 0), at("key", 0), everyone, .4, 1.1)
    groove(at("key", 0), at("engine", .4), everyone, loud=.8)
    for t in TURNS:                                               # the band waits for the engine every time
        m.stop(at("key", t), at("key", t + .22))
    m.stop(at("engine", .3), at("engine", 1.05))
    till(at("engine", 1.0))
    power_down(at("engine", 1.15))
    groove(at("wheels", 0), at("wheels", 1.95), ("bass", "tune"), loud=.9)
    m.stop(at("wheels", 1.9), at("wheels", POP))
    power_down(at("wheels", POP + .35))
    for k in range(4):                                            # one player left, and he is not sure either
        m.note(at("plate", .1 + .3 * k), (76, 79, 78, 71)[k], .4, .13, "bell")
    m.stop(at("plate", 1.3), at("plate", 4.6))
    till(at("plate", 4.62))
    # nobody left: only the camera moves
    for k in range(3):
        m.chord(at("reveal", .15 + .45 * k), (40 + k, 47 + k, 52 + k), .5, .05 + .012 * k, "strings")
    m.stop(at("reveal", 1.55), at("lights", 0))
    for k in range(8):                                            # something is coming
        m.chord(at("lights", .3 * k), (40 + k, 47 + k), .32, .035 + .009 * k, "strings")
        m.kick(at("lights", .3 * k), .16 + .04 * k)
    m.stop(at("lights", 2.35), at("george", 0))
    m.cymbal(at("george", 0), .4)
    groove(at("george", 0), at("refund", 0), everyone, loud=1.05)
    m.chord(at("refund", 0), (52, 59, 64, 67), .5, .12, "brass")
    m.kick(at("refund", 0), .5)
    m.stop(at("refund", .5), at("refund", 2.3))
    m.snare(at("refund", 2.62), .35)
    m.kick(at("refund", 2.8), .55)
    m.cymbal(at("refund", 2.98), .45, .5)
    till(at("refund", 3.05))
    outro.tune(m, at)
    return m.a


SHORT.music("job", 0, band(), .72, SHORT.seconds)
SHORT.cover("plate", 2.2)
