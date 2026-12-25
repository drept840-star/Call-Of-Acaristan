"""Mission 8 Revenge - the bridge over Route 12 after the fight.

One stage for everything between the ladder and the chase: Old Friends, the
kill and the way down (``cutscenes.m8films``, ``kill3d``).  ``frame`` opens
``route12`` the way ``fight3d`` left it: signs on the road, floodlights dead,
Bodi's tractor where it stopped, the men who held the ladder where they fell,
and two cups on the rail between the two who are left.
"""
import math

from core.config import HEIGHT, WIDTH
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from engine3d import POSES
from engine3d.core import rot_y

from . import chase_set as CS
from . import intro3d as I
from . import route12 as S
from . import route12_props as P

CY, CZ = S.CATWALK_Y, S.CATWALK_Z
RAIL_Y, RAIL_Z = CY + 1.038, CZ - S.DECK_D / 2.0 + 0.03    # the shelf on the south handrail
CUPS = ((4.79, "", 0.55, 152.0), (4.98, "BIRIBEL", 1.0, -18.0))   # x, name, coffee, handle; his is half gone
RADIO = (2.47, CY + 0.46, 57.66)                # his radio, on the crate
SHELLS_X = 5.082                                # where Biribel stands the three of them
SHELL_GAP = 0.044

# time of morning: the fight ends at 0.60; the street lamps give up at 0.72
K_TALK, K_KILL, K_AFTER, K_DOWN = 0.61, 0.66, 0.76, 0.80

# the old Guard, when no fight was played this session: x, z, yaw, face up
FALLEN = ((5.2, 52.4, 200.0, True), (-1.4, 53.2, 150.0, False), (3.1, 49.0, 260.0, True), (-6.4, 55.0, 95.0, False),
          (12.4, 54.6, 20.0, True), (1.0, 46.2, 320.0, False))


def parked():
    """((x, y, z), yaw) of the tractor when the sign had come down."""
    from . import fight3d as X  # lazy: it imports the films, which open this stage
    x, z, yaw = X.on_way(X.WAY_M)
    a = math.radians(yaw)
    return (x - math.sin(a) * 2.4, 0.0, z - math.cos(a) * 2.4), yaw


def play_size():
    """The buffer the fight plays in, so walking into the kill changes nothing."""
    from cutscenes import m8stage as director  # lazy: numpy stack
    return ((560, 392), S.RES, (WIDTH, HEIGHT))[director.quality()]


def lights():
    """A warm key from the road side and the morning behind them."""
    return [I._pt((5.0, CY + 1.9, 53.9), (255, 204, 152), 0.95, 7.0),
            I._pt((3.0, CY + 2.6, 59.4), (255, 150, 112), 0.85, 7.5),
            I._pt((7.4, CY + 2.4, 58.9), (255, 160, 118), 0.75, 7.0)]


def _fallen(r, t, lane):
    from . import fight3d as X  # lazy: see parked
    fight = X._SCENE
    dead = [e for e in fight.brain.enemies if not e["alive"] and e.get("fall") is not None] if fight is not None else []
    for e in dead[-10:]:
        pose, root, yaw = e["fall"].at(60.0, fight.world.floor)
        if not lane and 9.0 < root[0] < 13.5 and root[2] < 52.0:
            continue                            # Bodi is about to stop there
        if r.visible_sphere((root[0], root[1], root[2]), 1.6):
            _w.actor(r, ("guard", X.R.GUARD_VIEW[e["slot"] % len(X.R.GUARD_VIEW)]), pose, root, yaw, int(t), seed=100 + e["slot"], amp=0.0,
                     rifle_on=False, hd=True, flags=("os12",), expression="closed")
    for i, (x, z, yaw, back) in enumerate(() if dead else FALLEN):
        if r.visible_sphere((x, 0.3, z), 1.6):
            _w.actor(r, ("guard", "rifle" if i % 2 else "officer"), dict(POSES["dead_back" if back else "dead_front"]), (x, 0.0, z), yaw, int(t),
                     seed=100 + i, amp=0.0, rifle_on=False, hd=True, flags=("os12",), expression="closed")
    from .fight3d import REST  # lazy: see parked
    if r.visible_sphere(REST, 1.6):
        r.add_humanoid(I._sniper_hum(), dict(POSES["dead_front"]), REST, 150.0, rifle_on=False)


def headlamps(r, at, yaw, t):
    put = lambda p: CS._xf(p, at, yaw, 0.0, 0.0)
    for d in (-0.52, 0.52):
        r.add_sprite(put((d, 1.16, 2.0)), _fx.glow((255, 224, 160), 0.62, int(t), core=(255, 250, 230), intensity=1.3, max_px=46), layer=_fx.FX_LAYER)


def rail_things(r, t, shells=0, turn=0.0):
    """Two cups on the handrail, still steaming, and as many shells as he has put down."""
    I._put(r, "rail_shelf", P.rail_shelf, (5.0, RAIL_Y, RAIL_Z))
    for i, (x, name, full, yaw) in enumerate(CUPS):
        I._put(r, ("cup", "rail", i), lambda name=name, full=full: P.cup(name, full), (x, RAIL_Y, RAIL_Z), rot_y(yaw + turn))
        I._steam(r, (x, RAIL_Y + 0.09, RAIL_Z), t, 41 + i)
    for i in range(shells):
        I._put(r, ("shell", i), lambda i=i: P.shell(I.NAMES[i]), (SHELLS_X + SHELL_GAP * i, RAIL_Y, RAIL_Z))


def radio(r, at=RADIO, live=False):
    I._put(r, ("handset", live), lambda: P.handset(live), at, rot_y(98.0))


def crate(r, live=False):
    """What the coffee was poured on, now only the flask and his radio (``live``: somebody is calling)."""
    x, z = I.CRATE
    I._put(r, "crate", lambda: S._asset("ammo_crate"), (x, CY, z + 0.16), rot_y(94.0))
    I._put(r, "flask", lambda: P.thermos(cap=False), (x + 0.10, CY + 0.46, z + 0.30))
    radio(r, live=live)


def frame(eye, tgt, fov, t, k=K_TALK, extra=(), size=None, roll=0.0, tractor=True, shells=0, key=1.0, turn=0.0, call=False):
    """Open a frame of the bridge after the fight; queue actors, then ``S.present``.
    ``key`` dims the bridge's own light, for shots taken somewhere else;
    ``turn`` shows another side of the cups; ``call`` lights his radio."""
    own = [dict(q, intensity=q["intensity"] * key) for q in lights()] if key > 0.0 else []
    r = S.frame(eye, tgt, fov, k=k, floods=False, signs=False, lights=own + list(extra), t=int(t), size=size, roll=roll)
    del _w.LAST[:]
    near = math.dist(eye, (4.5, CY, CZ))
    if near < 45.0:
        crate(r, call)
        if near < 24.0:
            rail_things(r, t, shells, turn)
    if tractor:
        at, yaw = parked()
        CS.put_wheeled(r, "tractor", (at[0], 0.008 * math.sin(t * 0.071), at[2]), yaw, 0.0, 0.0, 0.0)
        headlamps(r, at, yaw, t)
    _fallen(r, t, tractor)
    return r
