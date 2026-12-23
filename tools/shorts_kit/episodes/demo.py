"""Kit self-test: four short shots that use every part of the kit. Not for upload.

It borrows recordings from Short 02, so mouths, captions and the mix run on a real voice."""
from ..cast import steps, walk
from ..gfx import bump, ease
from ..sets import crate, dust, mug, table
from ..short import Short

SHORT = Short("00_Demo", "Kit test", "Test", "Kit test.", "Test.", voice="02_Enemy")
TIN = (1.15, .055, -.9)
CREEP = ("alex", (-1.9, 0, -.9), (.1, 0, -.9), 3.1, "tiptoe")
MARCH = ("volkov", (2.0, 0, -1.5), (.6, 0, -1.2), 1.5, "stomp")


@SHORT.shot("sneak", 3.2, still=.5, sky="night")
def sneak(f):
    f.camera((-.4 + .25 * f.k, 1.05, 3.5), (-.75 + .45 * f.k, 1.0, -.9), 44, -2, mood="night")
    f.depot(night=True)
    f.actor("alex", *walk(CREEP[0], f.u, *CREEP[1:]), "worried", gaze=round(2 * bump(f.u, 1.4, .8)))
    can(f)


def can(f, kick=0.0):
    p = f.prop("mug", (TIN[0] + 1.5 * kick, TIN[1] + .02 + .6 * kick * (1 - kick), TIN[2]))
    mug(f.m, p, None)
    crate(f.m, 2.6, .46, -1.9, .92)
    f.solid("crate", (2.6, .46, -1.9), (.95, .95, .95))


@SHORT.shot("face", 1.8, still=.75, sky="night")
def face(f):
    f.camera((.35, 1.5, 1.05 - .12 * f.k), (0, 1.47, -.9), 34, 3 - 2 * f.k, mood="night")
    f.depot(night=True)
    f.actor("alex", (0, 0, -.9), 8, [(0, "sneak"), (.35, "recoil", .22), (.95, "gag", .3)], "surprised" if f.u > .35 else "neutral",
            gaze=0)


@SHORT.shot("volkov", 2.6, still=.6, sky="night")
def volkov(f):
    f.camera((.15, 1.75, 2.5 - .2 * f.k), (0, 1.22, -.9), 42, -4, mood="alarm")
    f.depot(night=True)
    pos, yaw, p = walk(MARCH[0], f.u, *MARCH[1:])
    f.actor("volkov", pos, yaw, [(0, p), (1.45, "point", .25)], "stern")
    f.actor("alex", (-.5, 0, -.8), 25, [(0, "relax"), (1.55, "surrender", .2)], "yell" if f.u > 1.55 else "worried", jaw=.75)


@SHORT.shot("wide", 2.2, still=.7, sky="day")
def wide(f):
    f.camera((.9, 1.6, 3.6 - .3 * f.k), (0, 1.35, -1.0), 50, 1)
    f.depot()
    table(f.m, 0, .1)
    f.solid("table", (0, .42, .1), (2, .84, .72))
    f.must_read("safety first", (-4.12, 4.33, -7.4), (2.5, .44))
    f.actor("alex", (-.75, 0, -.6), 20, [(0, "hips"), (.6, "shrug", .3)], "smug")
    f.actor("bodi", (.7, 0, -.65), -15, [(0, "crossed"), (1.1, "facepalm", .35)], "neutral")
    dust(f.m, .1, .9, .1, ease(f.u, .3, 1.6))


SHORT.line("02", "sneak", .2, "According to|my training/I'm supposed to|stop the player.", "Conform|instruirii/ar trebui să|opresc jucătorul.")
SHORT.line("09", "volkov", .2, "Wait./Did he just|!!PAUSE?", "Stai./A pus|!!PAUZĂ?", who="alex")
SHORT.line("10", "wide", .3, "Oh, thank God.", "Slavă Domnului.", who="alex")
SHORT.sfx("face", .35, "m7_tin_clatter", .4, .7)
SHORT.sfx("sneak", 0, "elec_hum", .06, 7.6, fade=.2)
for shot, path, loud in (("sneak", CREEP, .16), ("volkov", MARCH, .5)):
    for k, at in enumerate(steps(path[0], *path[1:])):
        SHORT.sfx(shot, at, f"footstep_tile_{k % 3 + 1}", loud, .2)
SHORT.cover("volkov", 2.1)
