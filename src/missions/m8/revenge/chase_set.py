"""Mission 8 Revenge - the tractor chase set: the back roads from Route 12 to
the Kim Kim rail crossing, baked once.

The road runs along +z on a gentle curve (``road_x``); the five sections sit
end to end: farm track, hay bales and the ditch, the Route 12 wrecks, the
gunship's border approach, the crossing.  Moving things (tractor, trailer, Guard cars, gun truck, barrier
arm, train) are cached meshes queued per frame through ``put``.

The look is the M7 farm's dawn: its textures, light and sky, patchwork fields,
hedgerows, poplar rows, farmsteads, villages and far ridges along the route.
The Guard cars are the ``car_m2`` model repainted, the gun truck is the M7
``truck_m7`` with a gun on the bed.

Axes: x east, y up, z north (the direction of travel).
"""
import math
import os
import random

from engine3d import Mesh, box, quad_xz
from engine3d.core import Light, rot_y
from engine3d.textures import tex
from cutscenes import m7world3d as W7
from cutscenes import m7palette3d as P

RES = (640, 448)
LOOK = W7.LOOKS["dawn"]
FOG = LOOK["fog"]
FOG_START, FOG_END = 45.0, 270.0
SET_Z0 = -520.0    # the set runs this far back down the road: chasers spawn ~350 m behind the eye

SECTIONS = (0.0, 380.0, 960.0, 1540.0, 2180.0)   # farm, ditch, wrecks, gunship, crossing
DITCH_Z = 700.0
CROSSING_Z = 2600.0                      # the rails cross the road here
BARRIER_Z = CROSSING_Z - 9.0
END_Z = CROSSING_Z
ROAD_W = 7.0
# Each chase section has its own near-road silhouettes, visible from the
# rear-facing trailer camera.  The distant villages/field patches alone read
# as the same scenery repeated when travelling at 11 m/s.
ROADSIDE_SITES = (
    ("farm_gate", 135.0, 1, 16.0), ("orchard", 315.0, -1, 20.0),
    ("hay_yard", 490.0, 1, 19.0), ("pump_house", 830.0, -1, 19.0),
    ("guard_post", 1050.0, 1, 18.0), ("memorial", 1410.0, -1, 19.0),
    ("signal_bunker", 1710.0, 1, 18.5), ("wrecked_convoy", 1980.0, -1, 17.5),
    ("freight_depot", 2310.0, 1, 21.0), ("watchtower", 2480.0, -1, 20.0),
)
# Near-road set pieces, one stretch each, so no two minutes of the chase look
# alike: (name, z0, z1).  The power line skips the woods and the cutting.
ZONES = (
    ("hamlet", 150.0, 260.0), ("woods", 420.0, 600.0), ("pond", 615.0, 690.0),
    ("kolkhoz", 760.0, 900.0), ("petrol", 1000.0, 1080.0), ("cutting", 1150.0, 1300.0),
    ("bus_stop", 1340.0, 1460.0), ("siding", 2195.0, 2285.0), ("border_fence", 2340.0, 2540.0),
)
NO_POLES = ((410.0, 610.0), (1140.0, 1310.0))
NO_VERGE = ((420.0, 600.0), (1150.0, 1300.0), (1340.0, 1460.0), (2340.0, 2540.0))
CUT_H = 5.5                              # cutting depth below the fields
OVERPASS_Z = 1232.0
TRAIN_LAST_X = 6.5                       # the last car's rear, east of the road
ASPHALT_FROM = SECTIONS[2] - 40.0        # Route 12 tarmac from here on

# Guard car (car_m2 at CAR_S), local forward +z
CAR_S = 1.4
CAR_TYRES = tuple((sx, 0.39, sz) for sz in (1.25, -1.25) for sx in (-0.82, 0.82))
CAR_TYRE_R = 0.42
CAR_SEAT = (-0.42, 0.12, -0.2)           # driver pelvis
CAR_DRIVER = (-0.42, 1.0, -0.2)          # driver head/chest hit point
# gun truck (truck_m7), local forward +z
TRUCK_TYRES = tuple((sx, 0.45, sz) for sz in (1.9, -1.0, -2.0) for sx in (-0.85, 0.85))
TRUCK_TYRE_R = 0.48
TRUCK_SEAT = (-0.5, 1.45, 0.55)
TRUCK_DRIVER = (-0.5, 2.3, 0.55)
TRUCK_BED = (0.0, 1.29, -1.9)            # gunner's feet
TRUCK_GUN = (0.0, 2.45, 0.45)            # muzzle end, over the cab

# Collision footprints in the x/z plane (metres).  Circles sized from the body
# hit spheres in chase3d.targets() and the tyre spans above: a jeep is ~2.5 m
# long and ~2.4 m wide, the truck a little longer.  Used for the push-out so
# cars, the tractor/trailer and the burned wrecks read as solid.
CAR_R = 1.35
TRUCK_R = 1.70
TRACTOR_R = 1.60
TRAILER_R = 1.60
WRECK_R = 1.50

# Biribel's LMG rides a pintle post bolted through the trailer bed; the gun
# swings on a yoke at its top and Biribel walks round the post with it.
MOUNT = (0.0, -0.85)                     # trailer-local x, z of the post
POST_TOP = 2.22                          # trailer-local height of the swivel collar
# gun space (right, up, forward; origin on the pistol grip), tools/ae_import_lmg.py
LMG_PIVOT = (0.0, 0.035, 0.31)           # trunnion pin under the handguard root
LMG_CAN = (0.0, -0.059, 0.192)           # centre of the belt can under the receiver
LMG_HINGE = (0.0, 0.125, 0.255)          # feed cover hinge, front of the receiver
LMG_MUZZLE = (0.0, 0.0877, 0.7932)
STOCK_CUT_Z = -0.10                 # faces wholly behind this are the shoulder
                                    # stock: cut, the gun rides a pintle
RACK = (-0.34, -0.14, (-0.09, 0.09))     # yoke-local spare can tray: x, top y, can z

GUARD_PAINT = (66, 74, 56)

_cache = {}


def road_x(z):
    if z >= CROSSING_Z - 120.0:
        k = min(1.0, (z - (CROSSING_Z - 120.0)) / 80.0)
        return _curve(z) * (1.0 - k)
    return _curve(z)


def _curve(z):
    return 7.0 * math.sin(z / 95.0) + 3.0 * math.sin(z / 41.0 + 1.3)


def road_yaw(z):
    dx = road_x(z + 1.0) - road_x(z - 1.0)
    return math.degrees(math.atan2(dx, 2.0))


def ditch_y(z):
    """The ditch jump: the track climbs the culvert embankment over the
    drainage ditch and the tractor flies off the far side.  Never below the
    fields."""
    d = z - DITCH_Z
    if -16.0 < d < -6.0:
        return 1.0 * math.sin(0.5 * math.pi * (d + 16.0) / 10.0)
    if -6.0 <= d < 0.0:
        return 1.0 - 1.0 * ((d + 6.0) / 6.0) ** 2
    return 0.0


def ditch_pitch(z):
    """Nose-up degrees for a body on the track at ``z``."""
    return math.degrees(math.atan2(ditch_y(z + 0.8) - ditch_y(z - 0.8), 1.6))


def surface_y(x, z):
    """Ground / road surface height at world ``(x, z)``, matching ``_road``."""
    y = ditch_y(z)
    if y <= 0.0:
        return 0.0
    d = abs(x - road_x(z))
    s = ROAD_W / 2.0 + 0.9
    if d <= s:
        return y
    f = ROAD_W / 2.0 + 2.6 + (y + 0.04) * 2.0
    if d >= f:
        return 0.0
    return y * (1.0 - (d - s) / max(0.1, f - s))


# --- meshes ------------------------------------------------------------------


def _asset(ref, scale=1.0, paint=None, burned=0.0, emissive=True):
    """A GLB-imported mesh turned so its +x nose points +z, scaled,
    optionally repainted (group 3) and charred."""
    from game.render3d_bridge import load_mesh_asset
    verts, faces = load_mesh_asset(ref)
    m = Mesh()
    rot = rot_y(-90)
    for x, y, z in verts:
        m.verts.append((rot[0] * x + rot[2] * z, y, rot[6] * x + rot[8] * z))
    if scale != 1.0:
        m.verts = [(x * scale, y * scale, z * scale) for x, y, z in m.verts]
    base = 1.0
    if paint is not None:
        p = [sum(f[1]) for f in faces if f[2] == 3]
        base = (sum(p) / float(len(p))) if p else 1.0
    char = (26, 22, 20)
    for idx, col, grp in faces:
        col = tuple(col)
        if paint is not None and grp == 3:
            k = sum(col) / base
            col = tuple(max(0, min(255, int(c * k))) for c in paint)
        lit = emissive and grp in (1, 2) and not burned
        if burned:
            col = tuple(int(a + (b - a) * 0.85 * burned) for a, b in zip(col, char))
        m.faces.append((tuple(idx), col, 2, True, lit))
    return m


def tractor():
    """Bodi's tractor, local forward +z."""
    m = _cache.get("tractor")
    if m is None:
        m = _cache["tractor"] = Mesh()
        m.add(W7.tractor(lit=True), rot_y(-90), (0.0, 0.0, 0.0))
    return m


def trailer():
    """The hay trailer Biribel rides, local forward +z (hitch at +z)."""
    m = _cache.get("trailer")
    if m is None:
        m = _cache["trailer"] = Mesh()
        wood = W7._t("plank", P.WOOD_MID)
        side = W7._t("barnboard", W7.BARN)
        dark, steel = (34, 32, 30), (70, 72, 70)
        m.add(box(2.3, 0.14, 3.8, wood, center=(0, 0.92, 0)))
        m.add(box(2.1, 0.16, 3.6, dark, center=(0, 0.78, 0)))             # chassis
        for sx in (-1.12, 1.12):
            m.add(box(0.08, 0.42, 3.8, side, center=(sx, 1.2, 0)))
            for z in (-1.85, -0.6, 0.6, 1.85):
                m.add(box(0.12, 0.6, 0.12, wood, center=(sx, 1.12, z)))
        m.add(box(2.3, 0.42, 0.08, side, center=(0, 1.2, -1.88)))
        m.add(box(2.3, 0.42, 0.08, side, center=(0, 1.2, 1.88)))
        m.add(box(0.16, 0.16, 1.7, steel, center=(0, 0.74, 2.6)))         # drawbar
        m.add(box(0.8, 0.12, 0.12, steel, center=(0, 0.74, 1.95)))
        for sx in (-1.0, 1.0):       # the wheels turn: see TRAILER_WHEELS / wheeled()
            m.add(box(0.5, 0.06, 1.1, dark, center=(sx * 1.02, 0.9, -0.3)))  # mudguard
        m.add(box(0.2, 0.1, 0.06, (200, 30, 26), center=(-0.85, 0.95, -1.93), emissive=True))
        m.add(box(0.2, 0.1, 0.06, (200, 30, 26), center=(0.85, 0.95, -1.93), emissive=True))
        m.add(W7.hay(1), rot_y(90), (0.6, 0.99, 1.15))
        m.add(W7.hay(1), rot_y(90), (-0.62, 0.99, 1.2))
        m.add(W7.hay(1), rot_y(88), (0.0, 1.69, 1.18))
        plate = tex("steel", like=(62, 66, 60), tint=True)
        mx, mz = MOUNT        # the LMG pintle: base plate, gussets, post to the collar
        m.add(box(0.52, 0.04, 0.52, plate, center=(mx, 1.01, mz)))
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            m.add(box(0.03 if dz else 0.15, 0.22, 0.15 if dz else 0.03, steel,
                      center=(mx + 0.12 * dx, 1.14, mz + 0.12 * dz)))
        m.add(box(0.11, POST_TOP - 1.03, 0.11, steel, center=(mx, (POST_TOP + 1.03) / 2.0, mz)))
        m.add(box(0.15, 0.06, 0.15, dark, center=(mx, POST_TOP - 0.03, mz)))
        hose = (26, 26, 28)
        px, py, pz = RIG_PUMP_AT
        m.add(box(0.38, 0.03, 0.32, (42, 46, 50), center=(px, py + 0.015, pz)))          # mounting plate
        m.add(box(0.24, 0.14, 0.22, (74, 84, 66), center=(px, py + 0.10, pz)))           # pump housing
        m.add(box(0.26, 0.03, 0.24, (96, 100, 104), center=(px, py + 0.185, pz)))        # steel flange cap
        m.add(box(0.07, 0.05, 0.07, (172, 134, 62), center=(px - 0.07, py + 0.19, pz - 0.05)))  # brass valve
        m.add(box(0.055, 0.045, 1.44, hose, center=(0.05, 1.015, 1.16)))                 # deck line forward
        m.add(box(0.055, 0.16, 0.055, hose, center=(0.0, 0.92, 1.90)))                   # drop to drawbar
        m.add(box(0.055, 0.05, 1.65, hose, center=(0.0, 0.845, 2.65)))                   # line to tractor hitch
    return m


TOOLBOX_AT = (0.68, 0.99, 0.28)        # trailer-local bed position, clear of pintle & hay
TOOLBOX_HINGE = (0.0, 0.185, 0.135)    # lid pivot (rear top edge of base)
RIG_PUMP_AT = (0.12, 0.99, 0.34)       # trailer-local hydraulic coupling housing
RIG_PUMP_STRIKE = (0.12, 1.19, 0.34)   # hammer strike & spark point


def toolbox_base():
    """Lower half of the mechanic's toolbox + dark tool interior."""
    m = _cache.get("toolbox_base")
    if m is None:
        m = _cache["toolbox_base"] = Mesh()
        red = tex("steel", like=(178, 40, 34), tint=True)
        seam = (84, 20, 18)
        chrome = (196, 198, 204)
        m.add(box(0.48, 0.175, 0.26, red, center=(0.0, 0.0875, 0.0)))
        m.add(box(0.44, 0.015, 0.22, (34, 34, 38), center=(0.0, 0.176, 0.0)))   # dark tray
        m.add(box(0.28, 0.02, 0.04, (130, 134, 140), center=(-0.03, 0.182, -0.02)))  # spare bar
        m.add(box(0.50, 0.02, 0.28, seam, center=(0.0, 0.18, 0.0)))
        for sx in (-0.14, 0.14):
            m.add(box(0.05, 0.06, 0.02, chrome, center=(sx, 0.18, -0.142)))
    return m


def toolbox_lid():
    """Hinged toolbox lid, origin on the rear hinge (+z edge)."""
    m = _cache.get("toolbox_lid")
    if m is None:
        m = _cache["toolbox_lid"] = Mesh()
        red = tex("steel", like=(178, 40, 34), tint=True)
        chrome = (196, 198, 204)
        m.add(box(0.49, 0.07, 0.27, red, center=(0.0, 0.04, -0.135)))
        for sx in (-0.14, 0.14):
            m.add(box(0.025, 0.04, 0.025, chrome, center=(sx * 0.8, 0.09, -0.135)))
        m.add(box(0.24, 0.025, 0.025, (34, 34, 36), center=(0.0, 0.115, -0.135)))
    return m


def toolbox():
    """Combined closed toolbox."""
    m = _cache.get("toolbox")
    if m is None:
        m = _cache["toolbox"] = Mesh()
        m.add(toolbox_base())
        m.add(toolbox_lid(), t=TOOLBOX_HINGE)
    return m


def _lmg_split():
    """The imported LMG cut into the parts the reload moves: body (origin on
    the trunnion), belt can (origin at its centre) and feed cover (origin on
    its hinge).

    The shoulder stock is cut (``STOCK_CUT_Z`` and behind): the gun rides a
    pintle, and the stock's 24 cm tail behind the grip is what ran through
    Biribel's chest at every yaw - no stance clears it with the grip in reach
    of the hands.  A pintle gun is a stockless gun (M240D-style); the
    receiver's own rear plate (at the cut plane) stays and seals the body
    part, so the gun reads closed from behind."""
    got = _cache.get("lmg_split")
    if got is None:
        from cutscenes import m6world3d as _w
        src = _w._gun_mesh("lmg")[0]
        parts = {k: Mesh() for k in ("body", "can", "cover")}
        origin = {"body": LMG_PIVOT, "can": LMG_CAN, "cover": LMG_HINGE}
        for k, m in parts.items():
            o = origin[k]
            m.verts = [(v[0] - o[0], v[1] - o[1], v[2] - o[2]) for v in src.verts]
            m.faces = []
        for f in src.faces:
            vs = [src.verts[i] for i in f[0]]
            cy = sum(v[1] for v in vs) / 3.0
            cz = sum(v[2] for v in vs) / 3.0
            if cz < STOCK_CUT_Z:
                continue
            if 0.105 < cz < 0.285 and cy < 0.03:
                k = "can"
            elif min(v[1] for v in vs) >= 0.115 and -0.15 < cz < 0.26:
                k = "cover"
            else:
                k = "body"
            parts[k].faces.append(f)
        got = _cache["lmg_split"] = parts
    return got


def lmg_body():
    return _lmg_split()["body"]


def lmg_can():
    return _lmg_split()["can"]


def lmg_cover():
    return _lmg_split()["cover"]


def lmg_yoke(h):
    """The swivel head on the trailer post, local forward +z with the gun: the
    collar, a U-cradle up to the trunnion ``h`` m above it and, on its left, the
    tray the spare belt cans ride in."""
    key = ("lmg_yoke", round(h, 2))
    m = _cache.get(key)
    if m is None:
        m = _cache[key] = Mesh()
        plate = tex("steel", like=(62, 66, 60), tint=True)
        steel, dark = (70, 72, 70), (30, 30, 32)
        m.add(box(0.17, 0.09, 0.17, dark, center=(0.0, 0.045, 0.0)))           # collar
        m.add(box(0.26, 0.05, 0.12, steel, center=(0.0, 0.115, 0.0)))          # cradle base
        arm = max(0.04, h - 0.12)
        for sx in (-1.0, 1.0):
            m.add(box(0.035, arm, 0.08, steel, center=(sx * 0.11, 0.14 + arm / 2.0, 0.0)))
        m.add(box(0.27, 0.035, 0.035, dark, center=(0.0, h, 0.0)))             # trunnion pin
        tx, ty, tz = RACK
        m.add(box(abs(tx) - 0.06, 0.04, 0.05, steel, center=(tx / 2.0 - 0.02, 0.06, 0.0)))  # tray arm
        m.add(box(0.05, 0.2, 0.05, steel, center=(tx + 0.09, -0.04, 0.0)))
        m.add(box(0.18, 0.03, 0.42, plate, center=(tx, ty - 0.015, 0.0)))     # tray
        for sz in (-1.0, 1.0):
            m.add(box(0.18, 0.08, 0.02, plate, center=(tx, ty + 0.04, sz * 0.2)))
        m.add(box(0.02, 0.08, 0.42, plate, center=(tx - 0.09, ty + 0.04, 0.0)))
    return m


def jeep(col=GUARD_PAINT):
    """A Guard car (car_m2 repainted), local forward +z."""
    key = ("car", col)
    m = _cache.get(key)
    if m is None:
        try:
            m = _asset("car_m2", CAR_S, paint=col)
        except (OSError, ValueError):
            m = _car_blocks(col)
        _cache[key] = m
        m.add(box(0.5, 0.1, 0.24, (18, 36, 78), center=(-0.3, 1.58, -0.1)))   # unlit blue lens
        m.add(box(0.5, 0.1, 0.24, (84, 20, 20), center=(0.3, 1.58, -0.1)))    # unlit red lens
        m.add(box(1.0, 0.06, 0.3, (40, 40, 42), center=(0.0, 1.53, -0.1)))
        _armour(m)
    return m


def jeep_beacon(side="blue"):
    """Emissive strobe shell for the active half of a Guard car's lightbar."""
    key = ("jeep_beacon", side)
    m = _cache.get(key)
    if m is None:
        if side == "blue":
            m = box(0.51, 0.11, 0.25, (86, 154, 255), center=(-0.3, 1.58, -0.1), emissive=True)
        else:
            m = box(0.51, 0.11, 0.25, (255, 62, 50), center=(0.3, 1.58, -0.1), emissive=True)
        _cache[key] = m
    return m


def put_jeep_beacon(r, pos, yaw=0.0, pitch=0.0, roll=0.0, blue=True):
    """Draw the currently flashing half of the Guard car roof lightbar."""
    side = "blue" if blue else "red"
    put(r, ("jeep_beacon", side), lambda s=side: jeep_beacon(s), pos, yaw, pitch, roll)


def _armour(m):
    """Bolt-on steel for the Guard cars (they chase a machine gun now): a
    windscreen shield with a vision slit, door plates and a ram bar."""
    steel = tex("steel", like=(62, 66, 60), tint=True)
    edge = (44, 46, 42)
    # the windscreen runs from (z 0.87, y 1.02) up to (z 0.42, y 1.47)
    for (k0, k1) in ((0.0, 0.52), (0.68, 1.0)):
        za, ya = 0.90 - 0.47 * k0, 1.0 + 0.47 * k0
        zb, yb = 0.90 - 0.47 * k1, 1.0 + 0.47 * k1
        m.face([(-0.78, ya, za), (0.78, ya, za), (0.78, yb, zb), (-0.78, yb, zb)], steel, 2, True)
    for sx in (-1.0, 1.0):
        m.add(box(0.05, 0.42, 1.5, steel, center=(sx * 1.04, 0.84, -0.05)))
        for z in (-0.7, 0.0, 0.62):
            m.add(box(0.06, 0.05, 0.05, edge, center=(sx * 1.07, 1.0, z)))       # bolt heads
        m.add(box(0.1, 0.5, 0.1, edge, center=(sx * 0.62, 0.62, 2.12)))          # ram bar posts
    for y in (0.5, 0.78):
        m.add(box(1.7, 0.09, 0.09, edge, center=(0.0, y, 2.18)))


def _car_blocks(col):
    m = Mesh()
    m.add(box(1.9, 0.7, 4.1, col, center=(0, 0.75, 0)))
    m.add(box(1.7, 0.6, 2.0, (40, 48, 56), center=(0, 1.35, -0.2)))
    for sx, y, sz in CAR_TYRES:
        m.add(box(0.3, 0.8, 0.8, (24, 24, 26), center=(sx, y, sz)))
    return m


def _tyre(rad, wid, rubber=(26, 26, 28), rim=P.HAY_MID, n=14):
    """A round tyre on axis x, centred on its hub: tread lugs and three painted
    rim spokes, so the wheel reads as turning."""
    m = Mesh()
    ang = [math.tau * k / n for k in range(n)]
    ring = [(math.cos(a), math.sin(a)) for a in ang]
    h = wid / 2.0
    for k in range(n):
        (ya, za), (yb, zb) = ring[k], ring[(k + 1) % n]
        col = rubber if k % 2 else tuple(min(255, c + 34) for c in rubber)
        m.face([(-h, ya * rad, za * rad), (h, ya * rad, za * rad),
                (h, yb * rad, zb * rad), (-h, yb * rad, zb * rad)], col, 2, True)
        for sx in (-1.0, 1.0):
            x = sx * h
            for r0, r1, c in ((1.0, 0.62, rubber), (0.62, 0.0, (64, 62, 58))):
                m.face([(x, ya * rad * r0, za * rad * r0), (x, yb * rad * r0, zb * rad * r0),
                        (x, yb * rad * r1, zb * rad * r1), (x, ya * rad * r1, za * rad * r1)], c, 2, True)
    _spokes(m, rad * 0.62, h + 0.006, rim)
    return m


def _spokes(m, rad, x, col):
    """Three painted spokes on both hub faces at +-``x`` (axis x).  A dark
    under-stroke wider than the light core keeps the turning star readable on
    both light and dark hub faces."""
    w = 0.10 * rad
    for sx in (-1.0, 1.0):
        for k in range(3):
            a = math.tau * k / 3.0
            dy, dz = math.cos(a), math.sin(a)
            for ww, xx, c in ((w * 2.0, x, (38, 36, 34)), (w, x + sx * 0.006, col)):
                ny, nz = -dz * ww, dy * ww
                m.face([(sx * xx, ny, nz), (sx * xx, dy * rad + ny, dz * rad + nz),
                        (sx * xx, dy * rad - ny, dz * rad - nz), (sx * xx, -ny, -nz)], c, 2, True)


TRAILER_WHEELS = tuple(((sx * 1.02, 0.42, -0.3), 0.42) for sx in (-1.0, 1.0))


def _components(m):
    par = list(range(len(m.verts)))

    def root(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for f in m.faces:
        idx = f[0]
        for j in idx[1:]:
            a, b = root(idx[0]), root(j)
            if a != b:
                par[a] = b
    out = {}
    for k, f in enumerate(m.faces):
        out.setdefault(root(f[0][0]), []).append(k)
    return list(out.values())


def _split_wheels(m):
    """(body, ((hub, radius, wheel mesh centred on the hub), ...)): the round
    parts touching the ground (tyre, rim and hub caps inside its cylinder) cut
    out of an imported vehicle so they can turn.  Axis x, forward +z."""
    comps = []
    for fl in _components(m):
        vs = sorted({i for k in fl for i in m.faces[k][0]})
        lo = [min(m.verts[i][a] for i in vs) for a in range(3)]
        hi = [max(m.verts[i][a] for i in vs) for a in range(3)]
        comps.append((fl, vs, lo, hi))
    wheels = []
    for fl, vs, lo, hi in sorted(comps, key=lambda c: c[3][1] - c[2][1], reverse=True):
        ey, ez, ex = hi[1] - lo[1], hi[2] - lo[2], hi[0] - lo[0]
        if ey > 0.3 and abs(ey - ez) < 0.15 * ey and ex < 0.7 and lo[1] < 0.15:
            hub = tuple((lo[a] + hi[a]) / 2.0 for a in range(3))
            if not any(abs(hub[0] - w[0][0]) < 0.5 and abs(hub[2] - w[0][2]) < w[1] for w in wheels):
                wheels.append((hub, ey / 2.0, ex / 2.0, []))
    taken = set()
    for ci, (fl, vs, lo, hi) in enumerate(comps):
        for hub, rad, hw, got in wheels:
            # Rim discs, hub caps and lug nuts sit a little outboard of the
            # tread, and the tread lugs (small blocks) stand proud of it: take
            # them too, so the whole wheel turns as one piece.
            reach = rad + (0.11 if len(fl) <= 12 else 0.03)
            if all(abs(m.verts[i][0] - hub[0]) <= hw + 0.16
                   and math.hypot(m.verts[i][1] - hub[1], m.verts[i][2] - hub[2]) <= reach
                   for i in vs):
                got.append(ci)
                taken.add(ci)
                break
    body = Mesh()
    body.verts = list(m.verts)
    body.faces = [m.faces[k] for ci, c in enumerate(comps) if ci not in taken for k in c[0]]
    out = []
    for hub, rad, hw, got in wheels:
        w = Mesh()
        remap = {}
        for ci in got:
            for k in comps[ci][0]:
                f = m.faces[k]
                idx = []
                for i in f[0]:
                    if i not in remap:
                        remap[i] = len(w.verts)
                        v = m.verts[i]
                        w.verts.append((v[0] - hub[0], v[1] - hub[1], v[2] - hub[2]))
                    idx.append(remap[i])
                w.faces.append((tuple(idx),) + tuple(f[1:]))
        # Coarse two-tone sectors on the tread (6) and the rim face (4): few
        # enough that the turn does not alias into a standstill at chase speed.
        recol = []
        for idx, c, lay, dbl, emi in w.faces:
            ys = [w.verts[i][1] for i in idx]
            zs = [w.verts[i][2] for i in idx]
            rs = [math.hypot(y, z) for y, z in zip(ys, zs)]
            a = math.atan2(sum(zs), sum(ys)) % math.tau
            xs = [w.verts[i][0] for i in idx]
            if max(rs) > rad + 0.03:
                pass                                   # a tread lug: keeps its own rubber
            elif min(rs) >= rad * 0.78:
                c = (72, 70, 66) if int(a / math.tau * 6) % 2 else (28, 28, 30)
            elif max(xs) - min(xs) < 0.01 and max(rs) <= rad * 0.7 and max(rs) > rad * 0.2:
                if int(a / math.tau * 4) % 2:
                    c = tuple(int(v * 0.62) for v in c)
            recol.append((idx, c, lay, dbl, emi))
        w.faces = recol
        out.append((hub, rad, w))
    return body, tuple(out)


def _charred(m, k):
    """A copy of ``m`` scorched ``k`` of the way to char, lamps out."""
    char = (26, 22, 20)
    out = Mesh()
    out.verts = m.verts
    out.faces = [(f[0], tuple(int(a + (b - a) * k) for a, b in zip(f[1], char))) + tuple(f[2:4])
                 + (False,) + tuple(f[5:]) for f in m.faces]
    return out


def wheeled(key):
    """(body, ((hub, radius, wheel), ...)) for ``key`` in tractor / trailer /
    jeep / gun_truck; built once."""
    got = _cache.get(("wheeled", key))
    if got is None:
        if key == "trailer":
            tyre = _tyre(0.42, 0.3)
            got = (trailer(), tuple((hub, rad, tyre) for hub, rad in TRAILER_WHEELS))
        elif key.endswith("_burnt"):       # engine blew, paint scorched (tractor, jeep, gun_truck)
            body, wheels = wheeled(key[:-6])
            got = (_charred(body, 0.8), tuple((hub, rad, _charred(w, 0.5)) for hub, rad, w in wheels))
        elif key.endswith("_dark"):        # lamps out, paint as is: a car still deep in the fog
            body, wheels = wheeled(key[:-5])
            got = (_charred(body, 0.0), wheels)
        else:
            got = _split_wheels({"tractor": tractor, "jeep": jeep, "gun_truck": gun_truck}[key]())
        _cache[("wheeled", key)] = got
    return got


def _xf(p, pos, yaw, pitch, roll=0.0):
    """``p`` (local) to world, as ``put`` turns a mesh: roll, pitch, then yaw."""
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    x, y, z = p
    if roll:
        cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        x, y = x * cr - y * sr, x * sr + y * cr
    y, z = y * cp + z * sp, z * cp - y * sp
    return (x * cy + z * sy + pos[0], y + pos[1], z * cy - x * sy + pos[2])


WHEEL_SPIN = 0.45    # drawn turn rate vs true roll: keeps the pattern under the strobe limit


def put_wheeled(r, key, pos, yaw=0.0, pitch=0.0, odo=0.0, roll=0.0):
    """``put`` for a vehicle whose wheels roll ``odo`` metres (the body and
    each wheel are their own cached rows)."""
    body, wheels = wheeled(key)
    put(r, (key, "body"), lambda: body, pos, yaw, pitch, roll)
    if getattr(r, "_mobile_fast", False):
        cam = getattr(r, "cam", None)
        if cam is not None:
            dx = pos[0] - cam[0]
            dy = pos[1] - cam[1]
            dz = pos[2] - cam[2]
            if (dx * dx + dy * dy + dz * dz) > (42.0 * 42.0):
                return
    for i, (hub, rad, w) in enumerate(wheels):
        # shortcut: a rolled body (a wreck, wheels locked) drops the tread turn, which
        # would need spin applied before roll.
        spin = 0.0 if roll else math.degrees(WHEEL_SPIN * odo / rad) % 360.0
        put(r, (key, "wheel", i), lambda w=w: w, _xf(hub, pos, yaw, pitch, roll), yaw, pitch - spin, roll)


# --- the Guard gunship -------------------------------------------------------
HELI_LEN = 12.0
HELI_RAW_YAW = None   # None = auto-orient tail rotor to -z; or set 0 / 90 / -90 / 180
# Local overrides (metres, after normalization: +z forward, +y up, skids at y=0).
# Measured from the GLB fuselage: cabin floor ~0.55, roof ~2.75.  The anchors
# are actor roots (feet for the standing door gunner, seat top for the pilot).
HELI_ANCHORS = {
    "pilot_seat": (0.35, 0.70, 2.45),
    "gunner_seat": (-0.85, 0.55, 0.80),
    "chin_gun": (0.0, 0.65, 5.76),
    "pods": ((-0.95, 0.78, 0.95), (0.95, 0.78, 0.95)),
    "rocket_pylon": (-1.22, 0.76, 1.15),
}


def _resolve_asset_path(rel_path):
    if os.path.isfile(rel_path):
        return rel_path
    here = os.path.dirname(os.path.abspath(__file__))
    for up in (".", "..", "../..", "../../.."):
        cand = os.path.normpath(os.path.join(here, up, rel_path))
        if os.path.isfile(cand):
            return cand
    return None


def _load_glb(path, return_paths=False):
    """Load a binary glTF 2.0 (.glb) -> (Mesh, face_node_names)."""
    import base64
    import io
    import json
    import struct
    import pygame

    with open(path, "rb") as fh:
        raw = fh.read()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError(f"{path}: not a binary GLB")

    off = 12
    gltf = None
    bin_buf = b""
    while off + 8 <= len(raw):
        clen, ctype = struct.unpack_from("<II", raw, off)
        off += 8
        chunk = raw[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
        elif ctype == 0x004E4942:
            bin_buf = chunk
    if gltf is None:
        raise ValueError(f"{path}: missing JSON chunk")

    buffers = []
    for b in gltf.get("buffers", []):
        uri = b.get("uri")
        if not uri:
            buffers.append(bin_buf)
        elif uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            with open(os.path.join(os.path.dirname(path), uri), "rb") as bf:
                buffers.append(bf.read())
    if not buffers:
        buffers = [bin_buf]

    comp_info = {
        5120: ("b", 1, 127.0),
        5121: ("B", 1, 255.0),
        5122: ("h", 2, 32767.0),
        5123: ("H", 2, 65535.0),
        5125: ("I", 4, 4294967295.0),
        5126: ("f", 4, 1.0),
    }
    type_n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def read_acc(idx):
        acc = gltf["accessors"][idx]
        count = int(acc["count"])
        ncomp = type_n[acc["type"]]
        if "bufferView" not in acc:
            return [(0.0,) * ncomp] * count
        bv = gltf["bufferViews"][acc["bufferView"]]
        buf = buffers[bv.get("buffer", 0)]
        base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        fmt, csz, div = comp_info[acc["componentType"]]
        stride = bv.get("byteStride") or (ncomp * csz)
        norm = bool(acc.get("normalized")) and acc["componentType"] != 5126
        pack_fmt = "<" + fmt * ncomp
        out = []
        for i in range(count):
            vals = struct.unpack_from(pack_fmt, buf, base + i * stride)
            if norm:
                vals = tuple(max(-1.0, v / div) for v in vals)
            out.append(vals)
        return out

    def mat_mul(a, b):
        out = [0.0] * 16
        for r in range(4):
            ar0, ar1, ar2, ar3 = a[r * 4:r * 4 + 4]
            for c in range(4):
                out[r * 4 + c] = ar0 * b[c] + ar1 * b[4 + c] + ar2 * b[8 + c] + ar3 * b[12 + c]
        return out

    def node_mat(node):
        if "matrix" in node:
            cm = node["matrix"]
            return [cm[c * 4 + r] for r in range(4) for c in range(4)]
        tx, ty, tz = node.get("translation", (0.0, 0.0, 0.0))
        qx, qy, qz, qw = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
        sx, sy, sz = node.get("scale", (1.0, 1.0, 1.0))
        xx, yy, zz = qx * qx, qy * qy, qz * qz
        xy, xz, yz = qx * qy, qx * qz, qy * qz
        wx, wy, wz = qw * qx, qw * qy, qw * qz
        return [
            (1.0 - 2.0 * (yy + zz)) * sx, 2.0 * (xy - wz) * sy, 2.0 * (xz + wy) * sz, tx,
            2.0 * (xy + wz) * sx, (1.0 - 2.0 * (xx + zz)) * sy, 2.0 * (yz - wx) * sz, ty,
            2.0 * (xz - wy) * sx, 2.0 * (yz + wx) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz,
            0.0, 0.0, 0.0, 1.0,
        ]

    tex_cache = {}

    def get_tex(tex_idx):
        if tex_idx in tex_cache:
            return tex_cache[tex_idx]
        surf = None
        try:
            src_idx = gltf["textures"][tex_idx]["source"]
            img = gltf["images"][src_idx]
            ibytes = None
            if "bufferView" in img:
                bv = gltf["bufferViews"][img["bufferView"]]
                buf = buffers[bv.get("buffer", 0)]
                b0 = bv.get("byteOffset", 0)
                ibytes = buf[b0:b0 + bv["byteLength"]]
            elif "uri" in img:
                uri = img["uri"]
                if uri.startswith("data:"):
                    ibytes = base64.b64decode(uri.split(",", 1)[1])
                else:
                    with open(os.path.join(os.path.dirname(path), uri), "rb") as f2:
                        ibytes = f2.read()
            if ibytes:
                from engine.assets import load_image as _load_image
                surf = _load_image(io.BytesIO(ibytes))
        except Exception:
            surf = None
        tex_cache[tex_idx] = surf
        return surf

    mesh = Mesh()
    face_nodes = []
    mats = gltf.get("materials", [])

    def emit_node(node_idx, parent_m, parent_name="", path_prefix=""):
        node = gltf["nodes"][node_idx]
        cur_m = mat_mul(parent_m, node_mat(node))
        raw_name = (node.get("name") or "").strip()
        name = (raw_name or parent_name).lower()
        cur_path = (f"{path_prefix}/{raw_name}" if (path_prefix and raw_name) else (raw_name or path_prefix)).lower()
        if "mesh" in node:
            gmesh = gltf["meshes"][node["mesh"]]
            mname = (name or gmesh.get("name", "")).lower()
            for prim in gmesh.get("primitives", []):
                mode = prim.get("mode", 4)
                if mode not in (4, 5):
                    continue
                attrs = prim["attributes"]
                if "POSITION" not in attrs:
                    continue
                pos = read_acc(attrs["POSITION"])
                uvs = read_acc(attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else None
                cols = read_acc(attrs["COLOR_0"]) if "COLOR_0" in attrs else None
                if "indices" in prim:
                    idx = [x[0] for x in read_acc(prim["indices"])]
                else:
                    idx = list(range(len(pos)))

                tris = []
                if mode == 4:
                    for k in range(0, len(idx) - 2, 3):
                        tris.append((idx[k], idx[k + 1], idx[k + 2]))
                else:
                    for k in range(len(idx) - 2):
                        a, b, c = idx[k], idx[k + 1], idx[k + 2]
                        tris.append((a, c, b) if k % 2 else (a, b, c))

                mat = mats[prim["material"]] if "material" in prim and prim["material"] < len(mats) else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                bcf = pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))
                em = mat.get("emissiveFactor", (0.0, 0.0, 0.0))
                tex = get_tex(pbr["baseColorTexture"]["index"]) if "baseColorTexture" in pbr else None
                tw, th = tex.get_size() if tex is not None else (0, 0)

                base_v = len(mesh.verts)
                for x, y, z in pos:
                    mesh.verts.append((
                        cur_m[0] * x + cur_m[1] * y + cur_m[2] * z + cur_m[3],
                        cur_m[4] * x + cur_m[5] * y + cur_m[6] * z + cur_m[7],
                        cur_m[8] * x + cur_m[9] * y + cur_m[10] * z + cur_m[11],
                    ))

                srgb_bcf = tuple(max(0.0, min(1.0, c)) ** (1.0 / 2.2) for c in bcf[:3])
                is_em = max(em) > 0.25
                for a, b, c in tris:
                    rgb = [255.0, 255.0, 255.0]
                    if tex is not None and uvs is not None:
                        u = (uvs[a][0] + uvs[b][0] + uvs[c][0]) / 3.0
                        v = (uvs[a][1] + uvs[b][1] + uvs[c][1]) / 3.0
                        uw = u if 0.0 <= u <= 1.0 else (u % 1.0)
                        vw = v if 0.0 <= v <= 1.0 else (v % 1.0)
                        px = min(tw - 1, max(0, int(uw * (tw - 1))))
                        py = min(th - 1, max(0, int(vw * (th - 1))))
                        tc = tex.get_at((px, py))
                        rgb = [tc[0], tc[1], tc[2]]
                    if cols is not None:
                        for ch in range(3):
                            vc = max(0.0, (cols[a][ch] + cols[b][ch] + cols[c][ch]) / 3.0)
                            rgb[ch] *= vc ** (1.0 / 2.2)
                    col = tuple(max(0, min(255, int(rgb[ch] * srgb_bcf[ch]))) for ch in range(3))
                    mesh.faces.append(((base_v + a, base_v + b, base_v + c), col, 2, True, is_em))
                    face_nodes.append(cur_path if return_paths else mname)
        for ch in node.get("children", []):
            emit_node(ch, cur_m, name, cur_path)

    ident = [1.0, 0.0, 0.0, 0.0,
             0.0, 1.0, 0.0, 0.0,
             0.0, 0.0, 1.0, 0.0,
             0.0, 0.0, 0.0, 1.0]
    scene_idx = gltf.get("scene", 0)
    roots = gltf.get("scenes", [{"nodes": list(range(len(gltf.get("nodes", []))))}])[scene_idx].get("nodes", [])
    for rn in roots:
        emit_node(rn, ident)
    return mesh, face_nodes


def _load_heli_raw():
    """Try pre-baked ae.mesh/1 first, then load assets/3D/army-helicopter-ipa.glb directly."""
    try:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset("army-helicopter-ipa")
        m = Mesh()
        m.verts = [tuple(v) for v in verts]
        for idx, col, grp in faces:
            m.faces.append((tuple(idx), tuple(col), 2, True, grp in (1, 2)))
        return m, [""] * len(m.faces)
    except Exception:
        pass

    glb_path = _resolve_asset_path(os.path.join("assets", "3D", "army-helicopter-ipa.glb"))
    if glb_path is not None:
        return _load_glb(glb_path)

    m = Mesh()
    m.add(box(2.0, 2.2, 7.0, (44, 48, 46), center=(0, 1.4, 0.5)))
    m.add(box(0.5, 0.6, 5.0, (44, 48, 46), center=(0, 1.7, -4.5)))
    m.add(box(6.4, 0.18, 0.8, (44, 48, 46), center=(0, 1.4, 0.6)))
    m.add(box(9.0, 0.08, 0.3, (28, 28, 30), center=(0, 3.0, 0.4)))
    m.add(box(0.08, 1.6, 0.25, (28, 28, 30), center=(-0.35, 2.0, -6.8)))
    return m, [""] * len(m.faces)


def _components_welded(m):
    """Connected face groups welding vertices by position (handles flat-shaded GLBs)."""
    pos_id = {}
    v_to_pid = []
    for x, y, z in m.verts:
        key = (round(x, 4), round(y, 4), round(z, 4))
        pid = pos_id.get(key)
        if pid is None:
            pid = pos_id[key] = len(pos_id)
        v_to_pid.append(pid)

    par = list(range(len(pos_id)))

    def root(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for f in m.faces:
        idx = f[0]
        r0 = root(v_to_pid[idx[0]])
        for j in idx[1:]:
            rj = root(v_to_pid[j])
            if r0 != rj:
                par[rj] = r0

    out = {}
    for k, f in enumerate(m.faces):
        out.setdefault(root(v_to_pid[f[0][0]]), []).append(k)
    return list(out.values())


def _bounds(verts):
    lo = [min(v[a] for v in verts) for a in range(3)]
    hi = [max(v[a] for v in verts) for a in range(3)]
    return lo, hi


def _submesh(src, face_indices, origin=(0.0, 0.0, 0.0)):
    out = Mesh()
    remap = {}
    for k in face_indices:
        f = src.faces[k]
        idx = []
        for i in f[0]:
            if i not in remap:
                remap[i] = len(out.verts)
                v = src.verts[i]
                out.verts.append((v[0] - origin[0], v[1] - origin[1], v[2] - origin[2]))
            idx.append(remap[i])
        out.faces.append((tuple(idx),) + tuple(f[1:]))
    return out


def helicopter_parts():
    """Cached (body, main_rotor, tail_rotor, info) for the Guard gunship."""
    got = _cache.get("heli_parts")
    if got is not None:
        return got

    raw, face_nodes = _load_heli_raw()
    glo, ghi = _bounds(raw.verts)
    H = max(1e-3, ghi[1] - glo[1])

    comps = []
    for fl in _components_welded(raw):
        vs = sorted({i for k in fl for i in raw.faces[k][0]})
        lo = [min(raw.verts[i][a] for i in vs) for a in range(3)]
        hi = [max(raw.verts[i][a] for i in vs) for a in range(3)]
        names = {face_nodes[k] for k in fl if face_nodes[k]}
        comps.append((fl, vs, lo, hi, names))

    # Main rotor: node-named or top-band flat wide blades/hub/tips
    main_comp = {
        ci for ci, c in enumerate(comps)
        if any("main" in n and ("rotor" in n or "blade" in n) for n in c[4])
    }
    if not main_comp:
        top_blades = [
            c for c in comps
            if c[3][1] >= glo[1] + 0.78 * H and (c[3][1] - c[2][1]) < 0.24 * H
            and max(c[3][0] - c[2][0], c[3][2] - c[2][2]) > 0.35 * H
        ]
        y_cut = min((c[2][1] for c in top_blades), default=ghi[1] - 0.14 * H) - 0.02 * H
        main_comp = {
            ci for ci, c in enumerate(comps)
            if c[2][1] >= y_cut and (c[3][1] - c[2][1]) < 0.28 * H
        }

    body_vs = [i for ci, c in enumerate(comps) if ci not in main_comp for i in c[1]] or list(range(len(raw.verts)))
    blo, bhi = _bounds([raw.verts[i] for i in body_vs])
    bx, bz = bhi[0] - blo[0], bhi[2] - blo[2]
    long_axis = 0 if bx > bz else 2
    lat_axis = 2 - long_axis
    mid_long = 0.5 * (blo[long_axis] + bhi[long_axis])
    span_long = max(bx, bz, 1e-3)

    # Tail rotor: node-named or small vertical disc clustered at far tail end
    tail_comp = {
        ci for ci, c in enumerate(comps)
        if ci not in main_comp and any("tail" in n and ("rotor" in n or "blade" in n or "prop" in n) for n in c[4])
    }
    if tail_comp:
        tc_vals = [0.5 * (comps[ci][2][long_axis] + comps[ci][3][long_axis]) for ci in tail_comp]
        tail_sign = 1.0 if (sum(tc_vals) / len(tc_vals)) > mid_long else -1.0
    else:
        tail_cands = [
            (ci, c) for ci, c in enumerate(comps)
            if ci not in main_comp
            and abs(0.5 * (c[2][long_axis] + c[3][long_axis]) - mid_long) > 0.32 * span_long
            and c[2][1] > glo[1] + 0.28 * H
            and (c[3][lat_axis] - c[2][lat_axis]) < 0.16 * span_long
            and max(c[3][1] - c[2][1], c[3][long_axis] - c[2][long_axis]) < 0.32 * span_long
        ]
        if tail_cands:
            tc = sum(0.5 * (c[2][long_axis] + c[3][long_axis]) for _, c in tail_cands) / len(tail_cands)
            tail_sign = 1.0 if tc > mid_long else -1.0
            tx = sum(0.5 * (c[2][0] + c[3][0]) for _, c in tail_cands) / len(tail_cands)
            ty = sum(0.5 * (c[2][1] + c[3][1]) for _, c in tail_cands) / len(tail_cands)
            tz = sum(0.5 * (c[2][2] + c[3][2]) for _, c in tail_cands) / len(tail_cands)
            tail_comp = {
                ci for ci, c in enumerate(comps)
                if ci not in main_comp
                and (c[3][lat_axis] - c[2][lat_axis]) < 0.16 * span_long
                and math.dist(
                    (0.5 * (c[2][0] + c[3][0]), 0.5 * (c[2][1] + c[3][1]), 0.5 * (c[2][2] + c[3][2])),
                    (tx, ty, tz),
                ) < 0.16 * span_long
            }
        else:
            # Fallback: compare cross-section width of the two outer quarters (tail boom is narrower)
            neg_w = [v[lat_axis] for i in body_vs for v in (raw.verts[i],) if v[long_axis] < mid_long - 0.22 * span_long]
            pos_w = [v[lat_axis] for i in body_vs for v in (raw.verts[i],) if v[long_axis] > mid_long + 0.22 * span_long]
            span_n = (max(neg_w) - min(neg_w)) if neg_w else 0.0
            span_p = (max(pos_w) - min(pos_w)) if pos_w else 0.0
            tail_sign = 1.0 if span_p < span_n else -1.0

    # 2. Orient nose -> +z, tail -> -z, skids -> y=0, scale to HELI_LEN
    if HELI_RAW_YAW is not None:
        yaw_deg = HELI_RAW_YAW
    elif long_axis == 2:
        yaw_deg = 0.0 if tail_sign < 0 else 180.0
    else:
        yaw_deg = -90.0 if tail_sign < 0 else 90.0

    rot = rot_y(yaw_deg)
    raw.verts = [(rot[0] * x + rot[2] * z, y, rot[6] * x + rot[8] * z) for x, y, z in raw.verts]

    body_vs = [i for ci, c in enumerate(comps) if ci not in main_comp for i in c[1]] or list(range(len(raw.verts)))
    blo, bhi = _bounds([raw.verts[i] for i in body_vs])
    scale = HELI_LEN / max(bhi[2] - blo[2], 1e-3)
    cx = 0.5 * (blo[0] + bhi[0])
    cy = blo[1]
    cz = 0.5 * (blo[2] + bhi[2])
    raw.verts = [((x - cx) * scale, (y - cy) * scale, (z - cz) * scale) for x, y, z in raw.verts]

    blo, bhi = _bounds([raw.verts[i] for i in body_vs])
    W, HH, L = bhi[0] - blo[0], bhi[1] - blo[1], bhi[2] - blo[2]

    main_faces = [k for ci in main_comp for k in comps[ci][0]]
    tail_faces = [k for ci in tail_comp for k in comps[ci][0]]
    body_faces = [k for ci, c in enumerate(comps) if ci not in main_comp and ci not in tail_comp for k in c[0]]

    def hub_of(f_idx, fallback):
        vs = [raw.verts[i] for k in f_idx for i in raw.faces[k][0]]
        if not vs:
            return fallback
        lo, hi = _bounds(vs)
        return tuple(0.5 * (lo[a] + hi[a]) for a in range(3))

    main_hub = hub_of(main_faces, (0.0, HH * 1.05, L * 0.04))
    tail_hub = hub_of(tail_faces, (-0.35, HH * 0.72, -L * 0.45))

    body = _submesh(raw, body_faces)
    main_rotor = _submesh(raw, main_faces, main_hub)
    tail_rotor = _submesh(raw, tail_faces, tail_hub)

    info = {
        "main_hub": main_hub,
        "tail_hub": tail_hub,
        "pilot_seat": HELI_ANCHORS["pilot_seat"] or (0.35, HH * 0.34, L * 0.22),
        "gunner_seat": HELI_ANCHORS["gunner_seat"] or (-0.75, HH * 0.28, L * 0.04),
        "chin_gun": HELI_ANCHORS["chin_gun"] or (0.0, HH * 0.16, L * 0.48),
        "pods": HELI_ANCHORS["pods"] or ((-W * 0.28, HH * 0.30, L * 0.08), (W * 0.28, HH * 0.30, L * 0.08)),
        "rocket_pylon": HELI_ANCHORS["rocket_pylon"] or (-W * 0.36, HH * 0.26, L * 0.12),
        "bounds": (blo, bhi),
    }
    got = _cache["heli_parts"] = (body, main_rotor, tail_rotor, info)
    return got


def _rot_rt(yaw, pitch, roll):
    import numpy as np
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    rt = np.array(((cy, 0.0, -sy),
                   (-sy * sp, cp, -cy * sp),
                   (sy * cp, sp, cy * cp)), dtype=np.float32)
    if roll:
        cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        rt = np.array(((cr, sr, 0.0), (-sr, cr, 0.0), (0.0, 0.0, 1.0)), dtype=np.float32) @ rt
    return rt


def _put_spun(r, key, mesh, pos, yaw, pitch, roll, spin_y=0.0, spin_x=0.0):
    """Put a spinning part in its own tilted plane: the rotor turns about the
    hub, so it must spin before the airframe's yaw/pitch/roll are applied."""
    if hasattr(r, "add_packed"):
        rows = _cache.get(("rows", key))
        if rows is None:
            rows = _cache[("rows", key)] = r.pack(
                mesh.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces])
        if rows is None:
            return
        import numpy as np
        rt = _rot_rt(yaw, pitch, roll).astype(rows.dtype)
        if spin_y:
            ca, sa = math.cos(math.radians(spin_y)), math.sin(math.radians(spin_y))
            sy_m = np.array(((ca, 0.0, -sa), (0.0, 1.0, 0.0), (sa, 0.0, ca)), dtype=rows.dtype)
            rt = sy_m @ rt
        if spin_x:
            cb, sb = math.cos(math.radians(spin_x)), math.sin(math.radians(spin_x))
            sx_m = np.array(((1.0, 0.0, 0.0), (0.0, cb, -sb), (0.0, sb, cb)), dtype=rows.dtype)
            rt = sx_m @ rt
        out = rows.copy()
        out[:, 0:3] = rows[:, 0:3] @ rt
        out[:, 0:3] += np.asarray(pos, dtype=rows.dtype)
        out[:, 6:9] = rows[:, 6:9] @ rt
        r.add_packed(out)
        return
    from cutscenes import m6world3d as _w
    s = Mesh()
    verts = []
    ca, sa = math.cos(math.radians(spin_y)), math.sin(math.radians(spin_y))
    cb, sb = math.cos(math.radians(spin_x)), math.sin(math.radians(spin_x))
    for x, y, z in mesh.verts:
        if spin_y:
            x, z = x * ca + z * sa, z * ca - x * sa
        if spin_x:
            y, z = y * cb + z * sb, z * cb - y * sb
        verts.append(_xf((x, y, z), pos, yaw, pitch, roll))
    s.verts = verts
    s.faces = list(mesh.faces)
    _w.add(r, s)


def put_helicopter(r, pos, yaw, pitch, roll, main_spin, tail_spin, burned=False):
    body, main_r, tail_r, info = helicopter_parts()
    tag = "_burnt" if burned else ""
    if burned and "heli_body_burnt" not in _cache:
        _cache["heli_body_burnt"] = _charred(body, 0.75)
        _cache["heli_main_burnt"] = _charred(main_r, 0.75)
        _cache["heli_tail_burnt"] = _charred(tail_r, 0.75)
    put(r, "heli_body" + tag, lambda: _cache.get("heli_body_burnt", body) if burned else body,
        pos, yaw, pitch, roll)
    if main_r.faces:
        mh = _xf(info["main_hub"], pos, yaw, pitch, roll)
        _put_spun(r, "heli_main" + tag, _cache.get("heli_main_burnt", main_r) if burned else main_r,
                  mh, yaw, pitch, roll, spin_y=main_spin)
    if tail_r.faces:
        th = _xf(info["tail_hub"], pos, yaw, pitch, roll)
        _put_spun(r, "heli_tail" + tag, _cache.get("heli_tail_burnt", tail_r) if burned else tail_r,
                  th, yaw, pitch, roll, spin_x=tail_spin)


def maru_gunship_parts():
    """Cached (fuselage, tail_boom, main_rotor, tail_rotor, info) from maru_gunship.glb."""
    got = _cache.get("maru_parts")
    if got is not None:
        return got
    glb_path = _resolve_asset_path(os.path.join("assets", "3D", "maru_gunship.glb"))
    if glb_path is None:
        from missions.m8.duty import flight_fx as _ffx
        info = {"main_hub": (0.0, 2.22, 0.20), "tail_hub": (-0.22, 2.0, -5.5),
                "pilot_seat": (-0.42, 0.08, 1.38), "floor_y": 0.0,
                "pintle_top": (0.94, 1.22, 0.30), "roof_beacon": (0.0, 2.38, 0.20)}
        got = _cache["maru_parts"] = (_ffx.cabin_mesh(), Mesh(), _ffx.rotor_mesh(), Mesh(), info)
        return got

    raw, face_paths = _load_glb(glb_path, return_paths=True)
    fuse_idx, boom_idx, main_idx, tail_idx = [], [], [], []
    for k, fp in enumerate(face_paths):
        root = fp.split("/", 1)[0]
        if root == "heli_tail_boom":
            boom_idx.append(k)
        elif root == "main_rotor":
            main_idx.append(k)
        elif root == "tail_rotor":
            tail_idx.append(k)
        else:
            fuse_idx.append(k)

    def _hub(f_idx, fallback):
        vs = [raw.verts[i] for k in f_idx for i in raw.faces[k][0]]
        if not vs:
            return fallback
        lo, hi = _bounds(vs)
        return tuple(0.5 * (lo[a] + hi[a]) for a in range(3))

    main_hub = _hub(main_idx, (0.0, 3.03, 0.25))
    tail_hub = _hub(tail_idx, (-0.22, 2.68, -6.05))
    fuselage = _submesh(raw, fuse_idx)
    tail_boom = _submesh(raw, boom_idx)
    main_rotor = _submesh(raw, main_idx, main_hub)
    tail_rotor = _submesh(raw, tail_idx, tail_hub)
    info = {
        "main_hub": main_hub,
        "tail_hub": tail_hub,
        "pilot_seat": (-0.42, 0.62, 1.92),
        "floor_y": 0.574,
        "pintle_top": (0.94, 1.22, 0.30),
        "roof_beacon": (0.0, 3.09, -6.18),
    }
    got = _cache["maru_parts"] = (fuselage, tail_boom, main_rotor, tail_rotor, info)
    return got


_MARU_FPV_DROP = {
    "pintle_base_flange", "pintle_pedestal_post", "pintle_swivel_head",
    "sliding_door_aft_stbd", "sliding_door_front_stbd",
    "sliding_door_handle_stbd", "sliding_door_low_stbd", "sliding_door_top_stbd",
    "rocket_pod_body_stbd", "rocket_pod_nose_stbd", "rocket_pod_tail_stbd",
    "weapon_pylon_stbd",
    "cabin_b_pillar_stbd", "quarter_mullion_stbd",
}
_MARU_FPV_DROP_PREFIX = ("rocket_tube_stbd_",)
_MARU_FPV_GUNMETAL_PREFIX = (
    "cockpit_cheek_", "cabin_roof_", "cabin_aft_wall_",
    "bulkhead_", "aft_stern_", "overhead_rib_", "cant_rail_",
)


def maru_gunship_fpv_parts():
    """Cached intact starboard-door FPV fuselage of ``maru_gunship.glb``.

    Keeps the cabin roof, overhead ribs, port fuselage wall, and rear engine
    bulkhead intact while opening the starboard doorway cleanly (slim steel
    jambs are added by ``flight_fx._maru_interior_accents``).
    """
    got = _cache.get("maru_fpv_parts")
    if got is not None:
        return got
    fuse_full, boom, main_r, tail_r, info = maru_gunship_parts()
    glb_path = _resolve_asset_path(os.path.join("assets", "3D", "maru_gunship.glb"))
    if glb_path is None:
        got = _cache["maru_fpv_parts"] = (fuse_full, boom, main_r, tail_r, info)
        return got

    raw, face_paths = _load_glb(glb_path, return_paths=True)
    m = Mesh()
    for k, fp in enumerate(face_paths):
        parts = fp.split("/", 1)
        root = parts[0]
        if root in ("heli_tail_boom", "main_rotor", "tail_rotor"):
            continue
        leaf = parts[1] if len(parts) > 1 else ""
        if leaf in _MARU_FPV_DROP or leaf.startswith(_MARU_FPV_DROP_PREFIX):
            continue
        f = raw.faces[k]
        poly = [raw.verts[i] for i in f[0]]
        col = f[1]
        em = f[4]
        if leaf.startswith("avionics_"):
            em = True
            if isinstance(col, (tuple, list)) and len(col) >= 3:
                col = (min(255, int(col[0] * 1.45 + 32)),
                       min(255, int(col[1] * 1.55 + 48)),
                       min(255, int(col[2] * 1.45 + 36)))
        elif (not em and leaf.startswith(_MARU_FPV_GUNMETAL_PREFIX)
              and isinstance(col, (tuple, list)) and len(col) >= 3):
            col = (int(col[0] * 0.56),
                   int(col[1] * 0.58),
                   int(col[2] * 0.68))
        tail_meta = (col, f[2], f[3], em) + tuple(f[5:])
        base = len(m.verts)
        m.verts.extend(poly)
        for j in range(1, len(poly) - 1):
            m.faces.append(((base, base + j, base + j + 1),) + tail_meta)
    got = _cache["maru_fpv_parts"] = (m, boom, main_r, tail_r, info)
    return got


def put_maru_gunship(r, pos, yaw, pitch, roll, main_spin, tail_spin, *,
                     tail_on=True, main_on=True, burned=False, fpv=False):
    """Submit Maru's open-bay gunship; ``fpv=True`` uses the intact starboard-door
    interior and omits the hard solid main rotor planks above the roof."""
    fuse, boom, main_r, tail_r, info = maru_gunship_fpv_parts() if fpv else maru_gunship_parts()
    tag = "_burnt" if burned else ""
    ftag = ("_fpv" if fpv else "") + tag
    if burned and "maru_fuse_burnt" not in _cache:
        efuse, eboom, emain, etail, _ = maru_gunship_parts()
        _cache["maru_fuse_burnt"] = _charred(efuse, 0.72)
        _cache["maru_boom_burnt"] = _charred(eboom, 0.72)
        _cache["maru_main_burnt"] = _charred(emain, 0.72)
        _cache["maru_tail_burnt"] = _charred(etail, 0.72)
    if burned and fpv and "maru_fuse_fpv_burnt" not in _cache:
        _cache["maru_fuse_fpv_burnt"] = _charred(fuse, 0.72)
    fuse_src = _cache.get("maru_fuse" + ftag, fuse) if burned else fuse
    put(r, "maru_fuse" + ftag, lambda: fuse_src,
        pos, yaw, pitch, roll)
    if tail_on and boom.faces:
        put(r, "maru_boom" + tag, lambda: _cache.get("maru_boom_burnt", boom) if burned else boom,
            pos, yaw, pitch, roll)
    if main_on and not fpv and main_r.faces:
        mh = _xf(info["main_hub"], pos, yaw, pitch, roll)
        _put_spun(r, "maru_main" + tag, _cache.get("maru_main_burnt", main_r) if burned else main_r,
                  mh, yaw, pitch, roll, spin_y=main_spin)
    if tail_on and tail_r.faces:
        th = _xf(info["tail_hub"], pos, yaw, pitch, roll)
        _put_spun(r, "maru_tail" + tag, _cache.get("maru_tail_burnt", tail_r) if burned else tail_r,
                  th, yaw, pitch, roll, spin_x=tail_spin)


ROCKET_LEN = 1.65


def _load_rocket_raw():
    """Try pre-baked ae.mesh/1 first, then load assets/3D/lowpoly-missile-12s-black.glb."""
    try:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset("lowpoly-missile-12s-black")
        m = Mesh()
        m.verts = [tuple(v) for v in verts]
        for idx, col, grp in faces:
            m.faces.append((tuple(idx), tuple(col), 2, True, grp in (1, 2)))
        return m
    except Exception:
        pass

    for folder in ("3D", "3d"):
        glb_path = _resolve_asset_path(os.path.join("assets", folder, "lowpoly-missile-12s-black.glb"))
        if glb_path is not None:
            m, _nodes = _load_glb(glb_path)
            return m
    return None


def _orient_missile(m):
    """Orient a loaded missile mesh so nose points +z, tail is -z, centred at
    (0, 0, 0) and scaled to ROCKET_LEN."""
    if not m.verts:
        return m
    lo, hi = _bounds(m.verts)
    spans = [hi[a] - lo[a] for a in range(3)]
    long_ax = max(range(3), key=lambda a: spans[a])
    span_l = max(spans[long_ax], 1e-4)
    t0, t1 = [a for a in range(3) if a != long_ax]

    mid_vs = [
        v for v in m.verts
        if lo[long_ax] + 0.25 * span_l <= v[long_ax] <= hi[long_ax] - 0.25 * span_l
    ] or m.verts
    c0 = 0.5 * (min(v[t0] for v in mid_vs) + max(v[t0] for v in mid_vs))
    c1 = 0.5 * (min(v[t1] for v in mid_vs) + max(v[t1] for v in mid_vs))

    def rad(v):
        return math.hypot(v[t0] - c0, v[t1] - c1)

    pos_24 = [v for v in m.verts if v[long_ax] >= hi[long_ax] - 0.24 * span_l]
    neg_24 = [v for v in m.verts if v[long_ax] <= lo[long_ax] + 0.24 * span_l]
    pos_12 = [v for v in m.verts if v[long_ax] >= hi[long_ax] - 0.12 * span_l]
    neg_12 = [v for v in m.verts if v[long_ax] <= lo[long_ax] + 0.12 * span_l]

    # The tail end has wider fins / nozzle; the nose cone tapers toward 0.
    pos_score = (max((rad(v) for v in pos_24), default=0.0)
                 + 1.5 * sum(rad(v) for v in pos_12) / max(1, len(pos_12)))
    neg_score = (max((rad(v) for v in neg_24), default=0.0)
                 + 1.5 * sum(rad(v) for v in neg_12) / max(1, len(neg_12)))
    nose_pos = neg_score >= pos_score

    if long_ax == 2:
        verts = [(x, y, z) if nose_pos else (-x, y, -z) for x, y, z in m.verts]
    elif long_ax == 0:
        verts = [(-z, y, x) if nose_pos else (z, y, -x) for x, y, z in m.verts]
    else:
        verts = [(x, -z, y) if nose_pos else (x, z, -y) for x, y, z in m.verts]

    lo2, hi2 = _bounds(verts)
    scale = ROCKET_LEN / max(hi2[2] - lo2[2], 1e-3)
    cx = 0.5 * (lo2[0] + hi2[0])
    cy = 0.5 * (lo2[1] + hi2[1])
    cz = 0.5 * (lo2[2] + hi2[2])
    m.verts = [((x - cx) * scale, (y - cy) * scale, (z - cz) * scale) for x, y, z in verts]
    return m


def rocket():
    """Incoming QTE missile (lowpoly-missile-12s-black.glb), local forward +z."""
    m = _cache.get("rocket")
    if m is None:
        loaded = _load_rocket_raw()
        if loaded is not None and loaded.verts and loaded.faces:
            m = _cache["rocket"] = _orient_missile(loaded)
        else:
            m = _cache["rocket"] = Mesh()
            body, tip, fin = (62, 70, 58), (190, 46, 36), (34, 36, 38)
            m.add(box(0.18, 0.18, 1.15, body, center=(0.0, 0.0, 0.0)))
            m.add(box(0.20, 0.20, 0.22, tip, center=(0.0, 0.0, 0.56)))
            m.add(box(0.12, 0.12, 0.16, (210, 204, 188), center=(0.0, 0.0, 0.72)))
            m.add(box(0.46, 0.04, 0.26, fin, center=(0.0, 0.0, -0.45)))
            m.add(box(0.04, 0.46, 0.26, fin, center=(0.0, 0.0, -0.45)))
            m.add(box(0.14, 0.14, 0.06, (255, 196, 110), center=(0.0, 0.0, -0.60), emissive=True))
    return m


def gun_truck():
    """The Guard truck (truck_m7) with a pintle gun on the bed, local forward +z."""
    m = _cache.get("gun_truck")
    if m is None:
        try:
            from missions.m7 import raid_world as RW
            src = RW.truck()
            m = Mesh()
            m.add(src, rot_y(-90))
        except Exception:
            m = Mesh()
            m.add(box(2.4, 2.4, 6.0, GUARD_PAINT, center=(0, 1.4, 0)))
        steel, dark = (64, 68, 66), (26, 26, 28)
        bx, by, bz = TRUCK_BED
        m.add(box(0.16, 1.0, 0.16, steel, center=(bx, by + 0.5, bz + 1.0)))     # post
        m.add(box(0.6, 0.4, 0.06, steel, center=(bx, by + 1.1, bz + 0.85)))     # shield
        m.add(box(0.14, 0.16, 1.5, dark, center=(bx, by + 1.16, bz + 1.6)))     # barrel over the cab
        m.add(box(0.26, 0.26, 0.5, dark, center=(bx, by + 1.12, bz + 0.85)))    # receiver
        m.add(box(0.3, 0.3, 0.4, (80, 86, 60), center=(bx + 0.3, by + 0.95, bz + 0.85)))  # ammo can
        plate = tex("steel", like=(62, 66, 60), tint=True)
        for sx in (-1.0, 1.0):       # bed walls raised with steel: the gunner fights from cover
            m.add(box(0.06, 0.7, 3.0, plate, center=(sx * 1.2, by + 0.75, bz - 0.1)))
        m.add(box(2.4, 0.7, 0.06, plate, center=(0.0, by + 0.75, bz - 1.6)))
        _cache["gun_truck"] = m
    return m


def barrier_arm():
    m = _cache.get("barrier_arm")
    if m is None:
        m = _cache["barrier_arm"] = Mesh()
        for i in range(8):
            col = (210, 40, 36) if i % 2 == 0 else (230, 226, 216)
            m.add(box(1.0, 0.14, 0.14, col, center=(-0.5 - i * 1.0, 0.0, 0.0)))
        m.add(box(0.06, 0.4, 0.06, (40, 40, 42), center=(-7.6, -0.22, 0.0)))   # drop leg
    return m


def train():
    """Four carriages along +x, the last car's rear at local x 0: a passenger
    car with an open rear vestibule, then three box cars."""
    m = _cache.get("train")
    if m is None:
        m = _cache["train"] = Mesh()
        green = tex("metal_rib", like=(58, 78, 66), tint=True)
        boxcar = tex("boxcar", like=(108, 62, 44))
        roof = tex("steel", like=(78, 80, 82))
        dark, steel = (30, 30, 32), (86, 88, 90)
        win = (220, 200, 140)
        for i in range(4):
            x0 = i * 21.0
            cx = x0 + 10.0
            body = green if i == 0 else boxcar
            m.add(box(19.4, 2.9, 3.0, body, center=(cx, 2.55, 0.0)))
            m.add(box(19.6, 0.3, 3.1, roof, center=(cx, 4.12, 0.0)))
            m.add(box(19.0, 0.5, 2.4, dark, center=(cx, 0.95, 0.0)))        # underframe
            for bx in (x0 + 3.0, x0 + 17.0):                                  # bogies
                m.add(box(2.6, 0.5, 2.2, dark, center=(bx, 0.55, 0.0)))
                for wx in (-0.75, 0.75):
                    for sz in (-0.78, 0.78):
                        m.add(box(0.8, 0.8, 0.12, (20, 20, 22), center=(bx + wx, 0.42, sz)))
            m.add(box(0.5, 0.3, 0.3, steel, center=(x0 + 20.6, 1.1, 0.0)))   # coupler
            if i == 0:
                for k in range(6):
                    for sz in (-1.52, 1.52):
                        m.add(box(1.2, 0.8, 0.04, win, center=(x0 + 3.4 + k * 2.6, 3.0, sz), emissive=True))
                m.add(box(19.4, 0.12, 0.05, (200, 186, 120), center=(cx, 2.2, -1.53)))
                m.add(box(19.4, 0.12, 0.05, (200, 186, 120), center=(cx, 2.2, 1.53)))
            else:
                for sz in (-1.52, 1.52):
                    m.add(box(3.0, 2.4, 0.06, tex("rust", like=(90, 54, 40)), center=(cx, 2.4, sz)))
        # the rear vestibule: platform, rails, steps and a red tail lamp
        m.add(box(1.2, 0.12, 2.6, steel, center=(-0.3, 1.2, 0.0)))
        for sz in (-1.2, 1.2):
            m.add(box(1.2, 0.06, 0.06, steel, center=(-0.3, 2.2, sz)))
            m.add(box(0.06, 1.0, 0.06, steel, center=(-0.88, 1.7, sz)))
        m.add(box(0.06, 0.06, 2.4, steel, center=(-0.88, 2.2, 0.0)))
        m.add(box(0.5, 0.08, 0.6, steel, center=(-0.6, 0.8, 1.45)))
        m.add(box(0.14, 0.14, 0.14, (230, 50, 40), center=(-0.05, 3.4, 1.2), emissive=True))
        m.add(box(0.14, 0.14, 0.14, (230, 50, 40), center=(-0.05, 3.4, -1.2), emissive=True))
        m.add(box(0.06, 2.0, 1.0, (38, 40, 44), center=(0.02, 2.3, 0.0)))  # rear door
    return m


# --- the baked set -------------------------------------------------------------


def _span(z0, z1):
    xs = [road_x(z0 + (z1 - z0) * i / 6.0) for i in range(7)]
    return min(xs), max(xs)


def _ground(m, rng):
    """Base grass, then a patchwork of fields both sides of the road with
    hedgerows and poplar rows on their edges."""
    grass = W7._t("grass", W7.GRASS)
    m.add(quad_xz(-320.0, SET_Z0 - 20.0, 320.0, END_Z + 300.0, 0.0, grass, layer=0, seg=20.0,
                  colfn=_mottle(grass, 5, 1)))
    m.add(quad_xz(320.0, CROSSING_Z - 160.0, 580.0, CROSSING_Z + 160.0, 0.0, grass, layer=0, seg=20.0,
                  colfn=_mottle(grass, 5, 1)))
    detail = random.Random(5150)     # rows and mottling: the main stream stays as it was
    # The road passes distinct land uses; otherwise every field reads as the
    # same stubble/grass strip for the entire three-minute chase.
    fields = (
        (("stubble", W7.STUBBLE), ("furrow", P.TRACK_D), ("grass", W7._v(W7.GRASS, -10)),
         ("stubble", W7._v(W7.STUBBLE, 8)), ("furrow", W7.FURROW)),
        (("grass", W7._v(W7.GRASS, -18)), ("furrow", W7._v(P.TRACK_D, -18)),
         ("stubble", W7._v(W7.STUBBLE, -14)), ("grass", W7._v(W7.GRASS, -24))),
        (("furrow", W7._v(W7.DIRT, -24)), ("stubble", W7._v(W7.STUBBLE, -25)),
         ("grass", W7._v(W7.GRASS, -28)), ("furrow", W7._v(P.TRACK_D, -24))),
        (("grass", W7._v(W7.GRASS, -8)), ("ballast", (126, 120, 108)),
         ("stubble", W7._v(W7.STUBBLE, 4)), ("grass", W7._v(W7.GRASS, -14))),
    )
    hay_spots = []
    z = -100.0
    while z < END_Z + 260.0:
        z1 = z + rng.uniform(55.0, 95.0)
        section = min(
            len(fields) - 1,
            max(i for i, start in enumerate(SECTIONS) if start <= max(0.0, (z + z1) / 2.0)),
        )
        kinds = fields[section]
        lo, hi = _span(z, z1)
        for side in (-1, 1):
            x = (hi + 9.0) if side > 0 else (lo - 9.0)
            first = True
            while abs(x) < 250.0:
                w = rng.uniform(28.0, 70.0)
                x1 = x + side * w
                if rng.random() < 0.82 and not (CROSSING_Z - 8.0 < z1 and z < CROSSING_Z + 8.0):
                    name, col = kinds[rng.randrange(len(kinds))]
                    a, b = sorted((x, x1))
                    tcol = W7._t(name, col)
                    m.add(quad_xz(a, z + 0.6, b, z1 - 0.6, 0.02, tcol, layer=1, seg=12.0,
                                  colfn=_mottle(tcol, 4, detail.randrange(997))))
                    _field_rows(m, detail, name, tcol, a, b, z + 0.6, z1 - 0.6)
                    if name == "stubble" and abs(x) < 110.0 and rng.random() < 0.7 and section < 2:
                        hay_spots.append((a, b, z, z1))
                if first and rng.random() < 0.3 and z > -40.0 and not _near_crossing(z, z1):
                    m.add(W7._hedgerow(x - side * 1.2, z, x - side * 1.2, z1, seed=int(z) % 97))
                elif abs(x) < 120.0 and rng.random() < 0.28 and not _near_crossing(z, z1):
                    m.add(W7._hedgerow(x, z, x, z1, seed=int(z * 3) % 89))
                first = False
                x = x1
            reach = rng.uniform(60.0, 170.0)
            xa = (hi + 9.0) if side > 0 else (lo - 9.0)
            if _near_crossing(z, z + 1.0):
                continue
            roll = rng.random()
            if roll < 0.45:
                m.add(W7._hedgerow(xa, z, xa + side * reach, z, seed=int(z) % 53))
            elif roll < 0.68:
                k = 0
                xp = xa + side * 3.0
                while abs(xp - xa) < reach:
                    h = rng.uniform(9.0, 16.5)
                    m.add(W7._poplar(rng.randrange(1000), h), rot_y(rng.uniform(0.0, 360.0)), (xp, 0.0, z))
                    xp += side * rng.uniform(5.5, 7.5)
                    k += 1
        z = z1
    for a, b, z0, z1 in hay_spots:
        n = rng.randint(2, 6)
        for _ in range(n):
            m.add(W7.hay(rng.choice((1, 1, 2, 3))), rot_y(rng.choice((0, 90)) + rng.uniform(-8, 8)),
                  (rng.uniform(a + 4, b - 4), 0.02, rng.uniform(z0 + 5, z1 - 5)))


def _mottle(base, amp, seed):
    """Per-cell colour: brightness and a warm/cool shift, so a field reads as
    patchy ground past the distance where its texture mips away."""
    def f(i, j):
        h = (((i + 31 * seed) * 73856093) ^ ((j + 17 * seed) * 19349663)) & 0xFFFF
        k = (h % 7 - 3) * amp
        w = ((h >> 5) % 5 - 2) * amp * 0.7
        rgb = tuple(max(0, min(255, int(c + k + d))) for c, d in zip(base, (w, w * 0.4, -w * 0.4)))
        return base.with_rgb(rgb) if hasattr(base, "with_rgb") else rgb
    return f


def _field_rows(m, rng, name, col, x0, x1, z0, z1):
    """Plough furrows and stubble swathes as long strips: they hold their
    contrast at range and stream past the trailer."""
    if name == "furrow":
        gap, wid, k = rng.uniform(1.5, 2.1), rng.uniform(0.55, 0.8), -22
    elif name == "stubble" and rng.random() < 0.7:
        gap, wid, k = rng.uniform(3.0, 4.2), rng.uniform(0.7, 1.1), 16
    else:
        return
    dark = W7._v(col, k)
    if rng.random() < 0.6:                     # rows parallel to the road
        x = x0 + gap * 0.5
        while x + wid < x1:
            m.face([(x, 0.035, z0), (x, 0.035, z1), (x + wid, 0.035, z1), (x + wid, 0.035, z0)], dark, 1)
            x += gap
    else:
        z = z0 + gap * 0.5
        while z + wid < z1:
            m.face([(x0, 0.035, z), (x0, 0.035, z + wid), (x1, 0.035, z + wid), (x1, 0.035, z)], dark, 1)
            z += gap


_TUFT_COLS = ((58, 78, 40), (66, 86, 42), (76, 90, 44), (92, 92, 48), (52, 70, 38), (104, 98, 56))
_FLOWER_COLS = ((196, 48, 36), (232, 226, 206), (92, 110, 188), (214, 184, 64))


def _verge_y(z, d):
    """Ground height ``d`` metres off the road centre line at ``z``."""
    h = ROAD_W / 2.0
    y0 = ditch_y(z) + 0.04
    if d < h + 0.9:
        return y0 - 0.06
    f = h + 2.6 + y0 * 2.0
    if d < f:
        k = (d - h - 0.9) / max(0.1, f - h - 0.9)
        return (y0 - 0.06) * (1.0 - k) + 0.02 * k
    return 0.02


def _tuft(m, rng, x, y, z, hgt, col):
    """Three to five thin blades fanned from one root, each its own lean."""
    n = rng.randint(3, 5)
    a0 = rng.uniform(0.0, math.pi)
    for i in range(n):
        a = a0 + math.pi * i / n
        ca, sa = math.cos(a), math.sin(a)
        w = hgt * rng.uniform(0.07, 0.12)
        lean = hgt * rng.uniform(0.15, 0.45)
        h = hgt * rng.uniform(0.7, 1.0)
        tip = (x - sa * lean, y + h, z + ca * lean)
        m.face([(x - ca * w, y, z - sa * w), (x + ca * w, y, z + sa * w), tip],
               col if i % 2 else W7._v(col, -8), 2, True)
    return (x, y + hgt * 0.85, z)


_NO_TUFT = tuple((z0, z1) for n, z0, z1 in ZONES if n in ("petrol", "pond", "siding", "kolkhoz"))


def _verge_grass(m):
    """Grass tufts, weeds and the odd wildflower along both verges: thin
    fanned blades, cheap, so the near ground has something on it."""
    rng = random.Random(7243)
    zc = DITCH_Z - 11.0
    z = -60.0
    while z < CROSSING_Z - 30.0:
        z += rng.uniform(0.6, 1.3)
        if _in(z, NO_VERGE) or _in(z, _NO_TUFT) or abs(z - zc) < 3.2:
            continue
        tar = z >= ASPHALT_FROM
        rx = road_x(z)
        for side in (-1, 1):
            if any(abs(z - sz) < r + 4.0 and side == ss for _n, sz, ss, r in ROADSIDE_SITES):
                continue
            # clumps: a few tufts round one spot, the way verge grass grows
            cd = ROAD_W / 2.0 + (1.0 if tar else 0.3) + rng.random() ** 1.4 * 8.0
            for _ in range(rng.choice((1, 2, 2, 3, 4))):
                d = cd + rng.uniform(-0.5, 0.5)
                x, zz = rx + side * d, z + rng.uniform(-0.5, 0.5)
                y = _verge_y(zz, d)
                hgt = rng.uniform(0.14, 0.42) * (1.5 if d > ROAD_W / 2.0 + 4.0 else 1.0)
                col = _TUFT_COLS[rng.randrange(len(_TUFT_COLS))]
                tx, ty, tz = _tuft(m, rng, x, y, zz, hgt, col)
                if rng.random() < 0.06:
                    fc = _FLOWER_COLS[rng.randrange(len(_FLOWER_COLS))]
                    s = 0.05
                    m.face([(tx - s, ty, tz - s), (tx - s, ty, tz + s), (tx + s, ty, tz + s),
                            (tx + s, ty, tz - s)], fc, 2, True)


# Dawn cloud banks: (azimuth, elevation, width, rows) in degrees.  Long thin
# stratus streaks, lit peach underneath toward the sun, fading into the haze.
_CLOUD_BANKS = (
    (8, 3.0, 46, 3), (34, 6.5, 28, 2), (62, 4.0, 54, 4), (96, 8.5, 22, 2),
    (128, 5.0, 40, 3), (166, 2.6, 60, 3), (190, 7.5, 30, 3), (214, 4.4, 36, 2),
    (246, 9.5, 26, 2), (272, 3.4, 50, 3), (300, 6.0, 34, 3), (334, 8.0, 24, 2),
    (182, 11.0, 20, 2), (350, 5.0, 30, 2))
DAWN_CLOUDS = dict(key="dawn", hor=LOOK["sky_bot"], sun=LOOK["light"]["direction"],
                   rim=((214, 150, 132), (255, 216, 174)), body=(184, 155, 164))


def _cloud_img(i, wpx, px_deg, pal):
    key = ("cloud", pal["key"], i, wpx)
    img = _cache.get(key)
    if img is not None:
        return img
    import pygame
    az, el, _cw, rows = _CLOUD_BANKS[i]
    sd = pal["sun"]
    sun = 0.5 + 0.5 * math.cos(math.radians(az - math.degrees(math.atan2(sd[0], sd[2]))))
    haze = _clamp01(1.0 - el / 11.0)
    hor = pal["hor"]

    def mix(c, k):
        return tuple(int(a + (b - a) * k) for a, b in zip(c, hor))
    lo, hi = pal["rim"]
    rim = mix(tuple(int(a + (b - a) * sun) for a, b in zip(lo, hi)), haze * 0.45)
    body = mix(pal["body"], haze * 0.5)
    rng = random.Random(900 + i)
    bar = max(2, int(px_deg * rng.uniform(0.45, 0.7)))
    hpx = rows * (bar + 1) + bar
    surf = pygame.Surface((wpx, hpx), pygame.SRCALPHA)
    for k in range(rows):                      # bottom row first, widest
        frac = 1.0 - 0.22 * k * rng.uniform(0.7, 1.3)
        L = int(wpx * max(0.25, frac))
        x0 = int((wpx - L) * rng.uniform(0.2, 0.8))
        y = hpx - (k + 1) * (bar + 1)
        rad = bar // 2
        pygame.draw.rect(surf, body + (255,), (x0, y, L, bar), border_radius=rad)
        if k == 0:                              # the lit underside
            pygame.draw.rect(surf, rim + (255,), (x0 + bar, y + bar - max(1, bar // 3), L - 2 * bar,
                                                  max(1, bar // 3)))
        if rng.random() < 0.6:                  # a short broken piece off the end
            L2 = int(L * rng.uniform(0.12, 0.3))
            x2 = x0 + L + bar if rng.random() < 0.5 else x0 - L2 - bar
            if 0 <= x2 and x2 + L2 <= wpx:
                pygame.draw.rect(surf, body + (255,), (x2, y, L2, bar), border_radius=rad)
    surf.set_alpha(int(110 + 90 * (1.0 - haze)))
    _cache[key] = surf
    return surf


def stratus(r, buf, t, pal=DAWN_CLOUDS):
    """Thin stratus streaks round the horizon, hard-edged, lit underneath
    toward ``pal["sun"]``.  Shared with the Route 12 trap's dusk sky."""
    w = buf.get_width()
    hy = r.horizon_y()
    yaw = math.degrees(math.atan2(r.fwd[0], r.fwd[2]))
    px_deg = w / max(1.0, r.fov)
    for i, (az, el, cw, _rows) in enumerate(_CLOUD_BANKS):
        wpx = int(cw * px_deg)
        x = w / 2 + ((az + t * 0.00004 - yaw + 180) % 360 - 180) * px_deg
        if x + wpx < 0 or x - wpx > w:
            continue
        img = _cloud_img(i, wpx, px_deg, pal)
        buf.blit(img, (int(x - wpx / 2), int(hy - el * px_deg - img.get_height())))


def _near_crossing(z0, z1):
    return z1 > CROSSING_Z - 30.0 and z0 < CROSSING_Z + 30.0


def _road(m):
    z = SET_Z0
    track = W7._t("dirt", W7.TRACK)
    rut = W7._t("dirt", W7._v(W7.TRACK, -26))
    ditch_track = W7._t("dirt", W7._v(W7.TRACK, -15))
    ditch_rut = W7._t("dirt", W7._v(W7.TRACK, -37))
    asphalt = tex("pavement", like=(78, 76, 74), tint=True)
    verge = W7._t("grass", W7._v(W7.GRASS, -6))
    gravel = tex("ballast", like=(112, 104, 92), tint=True)
    line = (214, 210, 196)
    while z < END_Z + 260.0:
        step = 1.0 if DITCH_Z - 20.0 <= z < DITCH_Z + 4.0 else 4.0
        z1 = z + step
        a0, a1 = road_x(z), road_x(z1)
        y0, y1 = ditch_y(z) + 0.04, ditch_y(z1) + 0.04
        tar = z >= ASPHALT_FROM
        wet = SECTIONS[1] <= z < ASPHALT_FROM
        h = ROAD_W / 2.0
        m.face([(a0 - h, y0, z), (a0 + h, y0, z), (a1 + h, y1, z1), (a1 - h, y1, z1)],
               asphalt if tar else ditch_track if wet else track, 1, True)
        for side in (-1, 1):
            e0, e1 = a0 + side * h, a1 + side * h
            s0, s1 = a0 + side * (h + 0.9), a1 + side * (h + 0.9)
            f0, f1 = a0 + side * (h + 2.6 + y0 * 2.0), a1 + side * (h + 2.6 + y1 * 2.0)
            m.face([(e0, y0 - 0.005, z), (s0, y0 - 0.06, z), (s1, y1 - 0.06, z1), (e1, y1 - 0.005, z1)],
                   gravel if tar else verge, 1, True)
            m.face([(s0, y0 - 0.06, z), (f0, 0.02, z), (f1, 0.02, z1), (s1, y1 - 0.06, z1)], verge, 1, True)
        if not tar:
            for c in (-1.05, 1.05):
                w = 0.32
                m.face([(a0 + c - w, y0 + 0.006, z), (a0 + c + w, y0 + 0.006, z),
                        (a1 + c + w, y1 + 0.006, z1), (a1 + c - w, y1 + 0.006, z1)],
                       ditch_rut if wet else rut, 1, True)
        if tar:
            n = int(round(z / step))
            mx0, mx1 = (a0 + a1) / 2.0, (a0 + a1) / 2.0
            if n % 3 == 0:
                m.add(box(0.14, 0.01, step * 0.6, line, center=(mx0, max(y0, y1) + 0.005, z + step / 2.0), layer=1))
            for side in (-1, 1):
                m.add(box(0.12, 0.01, step, (190, 186, 172),
                          center=(mx1 + side * (h - 0.25), max(y0, y1) + 0.005, z + step / 2.0), layer=1))
        z = z1


def _road_wear(m):
    """Puddles and potholes on the farm track, tar patches and cracks on
    Route 12: the road surface stops reading as one flat strip."""
    rng = random.Random(3307)
    track = W7._t("dirt", W7._v(W7.TRACK, -30))
    sky = (152, 134, 130)
    tar = (34, 34, 36)
    crack = (24, 24, 26)
    z = -40.0
    while z < CROSSING_Z - 12.0:
        z += rng.uniform(5.0, 13.0)
        if abs(z - (DITCH_Z - 11.0)) < 9.0:
            continue
        rx = road_x(z)
        y = ditch_y(z) + 0.052
        if z < ASPHALT_FROM:
            wet = SECTIONS[1] <= z
            cx = rx + rng.choice((-1.05, 1.05, 0.0, rng.uniform(-2.6, 2.6)))
            rw, rd = rng.uniform(0.35, 1.0), rng.uniform(0.5, 1.6)
            pts = [(cx + math.cos(a) * rw * rng.uniform(0.8, 1.15), y, z + math.sin(a) * rd * rng.uniform(0.8, 1.15))
                   for a in (-2 * math.pi * i / 7 for i in range(7))]
            if rng.random() < (0.55 if wet else 0.2):
                m.face(pts, sky, 1, False, True)            # puddle: holds the dawn sky
                m.face([(p[0] + (p[0] - cx) * 0.25, y - 0.004, p[2] + (p[2] - z) * 0.2) for p in pts], track, 1)
            else:
                m.face(pts, track, 1)
        else:
            cx = rx + rng.uniform(-2.8, 2.8)
            if rng.random() < 0.5:
                w, d = rng.uniform(0.8, 2.6), rng.uniform(0.8, 3.5)
                m.face([(cx - w, y, z - d), (cx - w, y, z + d), (cx + w, y, z + d), (cx + w, y, z - d)], tar, 1)
            else:
                x0, z0 = cx, z
                for _ in range(rng.randint(3, 6)):
                    x1, z1 = x0 + rng.uniform(-0.6, 0.6), z0 + rng.uniform(0.4, 1.1)
                    m.face([(x0 - 0.03, y, z0), (x1 - 0.03, y, z1), (x1 + 0.03, y, z1), (x0 + 0.03, y, z0)], crack, 1)
                    x0, z0 = x1, z1


def _ditch(m, rng):
    """The drainage ditch across the fields and the culvert embankment the
    track climbs over it: flat water and mud, reeds, concrete headwalls."""
    zc = DITCH_Z - 11.0
    rx = road_x(zc)
    mud = W7._t("dirt", W7._v(W7.DIRT, -30))
    water = (52, 62, 66)
    for side in (-1, 1):
        x0, x1 = sorted((rx + side * (ROAD_W / 2.0 + 3.0), rx + side * 240.0))
        m.add(quad_xz(x0, zc - 2.6, x1, zc + 2.6, 0.03, mud, layer=1, seg=20.0))
        m.add(quad_xz(x0, zc - 1.2, x1, zc + 1.2, 0.045, water, layer=1, seg=40.0))
        for bank in (-1, 1):
            x = x0
            while x < x1 and abs(x - rx) < 130.0:
                if rng.random() < 0.6:
                    h = rng.uniform(0.7, 1.3)
                    m.add(box(0.08, h, 0.08, (118, 112, 64), center=(x, h / 2.0, zc + bank * 1.6)))
                    m.add(box(0.06, h * 0.8, 0.06, (96, 100, 54), center=(x + 0.3, h * 0.4, zc + bank * 1.75)))
                x += rng.uniform(0.6, 2.2)
        hx = rx + side * (ROAD_W / 2.0 + 2.2)
        m.add(box(0.5, 1.2, 5.6, tex("concrete", like=(150, 146, 136)), center=(hx, 0.45, zc)))
        m.add(box(0.06, 0.5, 1.6, (20, 22, 24), center=(hx + side * 0.27, 0.35, zc)))  # pipe mouth
    for side in (-1, 1):                     # warning posts on the embankment
        for dz in (-5.0, 5.0):
            px = road_x(zc + dz) + side * (ROAD_W / 2.0 + 0.5)
            m.add(box(0.14, 1.0, 0.14, (230, 228, 220), center=(px, ditch_y(zc + dz) + 0.5, zc + dz)))
            m.add(box(0.15, 0.16, 0.15, (200, 40, 34), center=(px, ditch_y(zc + dz) + 0.86, zc + dz)))


def _in(z, spans):
    return any(a <= z <= b for a, b in spans)


def _clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _poles(m):
    """Power line with sagging wires: west verge to the ditch, east verge after,
    and none through the woods or the cutting."""
    z = SET_Z0         # on the same 46 m grid as the old -60 start
    tops = []
    runs = []
    while z < CROSSING_Z - 20.0:
        side = -1.0 if z < DITCH_Z else 1.0
        if _in(z, NO_POLES) or (tops and (tops[-1][0] - road_x(tops[-1][2])) * side < 0.0):
            runs.append(tops)            # a gap, or the line crosses the road: new run
            tops = []
        if not _in(z, NO_POLES):
            x = road_x(z) + side * (ROAD_W / 2.0 + 5.5)
            m.add(W7._pole(), rot_y(road_yaw(z)), (x, 0.0, z))
            tops.append((x, W7.POLE_H - 0.06, z))
        z += 46.0
    runs.append(tops)
    wire = (34, 34, 36)
    for a, b in ((a, b) for run in runs for a, b in zip(run[:-1], run[1:])):
        for dx in (-0.7, 0.7):
            pa, pb = (a[0] + dx, a[1], a[2]), (b[0] + dx, b[1], b[2])
            mid = ((pa[0] + pb[0]) / 2.0, pa[1] - 0.9, (pa[2] + pb[2]) / 2.0)
            for p, q in ((pa, mid), (mid, pb)):
                m.face([p, q, (q[0], q[1] - 0.035, q[2]), (p[0], p[1] - 0.035, p[2])], wire, 2, True)


def _verge_trees(m, rng):
    z = -60.0
    while z < CROSSING_Z - 40.0:
        rx = road_x(z)
        for side in (-1, 1):
            if rng.random() < 0.32:
                pick = rng.random()
                pos = (rx + side * rng.uniform(9.0, 24.0), 0.0, z + rng.uniform(-6, 6))
                if _in(pos[2], NO_VERGE):    # a set piece owns this stretch (draws kept)
                    continue
                if pick < 0.4:
                    m.add(W7.tree(rng.randrange(7)), rot_y(rng.uniform(0, 360)), pos)
                elif pick < 0.75:
                    m.add(W7._shelter_tree(rng.randrange(9)), rot_y(rng.uniform(0, 360)), pos)
                else:
                    m.add(W7._walnut(rng.randrange(9)), rot_y(rng.uniform(0, 360)), pos)
        z += 14.0


def _backstretch(m):
    """Verge trees on the road behind the farm, where the chasers enter.  Own
    RNG, so the main stream (fields, wrecks) stays as it was."""
    rng = random.Random(4417)
    z = SET_Z0
    while z < -60.0:
        rx = road_x(z)
        for side in (-1, 1):
            if rng.random() < 0.32:
                pos = (rx + side * rng.uniform(9.0, 24.0), 0.0, z + rng.uniform(-6, 6))
                m.add(W7.tree(rng.randrange(7)), rot_y(rng.uniform(0, 360)), pos)
        z += 14.0


def _farm(lit, seed, burn=False):
    """One farmstead, front (local -z) toward the road."""
    rng = random.Random(seed)
    m = Mesh()
    m.add(quad_xz(-16.0, -13.0, 30.0, 19.0, 0.03, W7._t("dirt", W7.DIRT), layer=1, seg=8.0))
    m.add(W7.house_ruin() if burn else W7.house(lit=lit))
    m.add(W7.barn_ruin() if burn else W7.barn(), rot_y(rng.choice((0, 90))), (17.0, 0.0, 8.0))
    m.add(W7.shed(), rot_y(180), (-10.5, 0.0, 6.5))
    m.add(W7._farm_silo(), t=(26.0, 0.0, -4.0))
    if rng.random() < 0.6:
        m.add(W7._farm_windpump(), t=(-9.0, 0.0, -8.5))
    m.add(W7.hay(3), rot_y(90), (9.5, 0.0, -6.0))
    m.add(W7.hay(2), rot_y(rng.uniform(-10, 10)), (22.0, 0.0, 15.5))
    m.add(W7._fence(-16.0, -13.0, 30.0, -13.0, gap=(-2.0, 3.0)))
    m.add(W7._fence(-16.0, -13.0, -16.0, 19.0))
    m.add(W7._fence(30.0, -13.0, 30.0, 19.0))
    m.add(W7._fence(-16.0, 19.0, 30.0, 19.0))
    for i, (x, z) in enumerate(((-13.0, 14.0), (3.5, 16.5), (-14.0, -9.0))):
        m.add(W7._walnut(seed + i), rot_y(i * 97), (x, 0.0, z))
    return m


def _farmsteads(m, rng):
    z = 110.0
    side = 1
    while z < CROSSING_Z - 110.0:
        d = rng.uniform(42.0, 70.0)
        rx = road_x(z)
        fx = rx + side * d
        lit = rng.random() < 0.5
        # Farmyards belong to the dirt-road stretch, not every section of the
        # highway and border approach.  Still consume the seeded layout draw
        # for each site even when its buildings are left out.
        if z < SECTIONS[2] - 80.0:
            # The first farmstead is Bodi's, burned by the Guard in M7.
            m.add(_farm(lit, int(z), burn=z == 110.0), rot_y(90 if side > 0 else -90), (fx, 0.0, z))
            a, b = sorted((rx + side * (ROAD_W / 2.0 + 2.4), fx - side * 13.0))
            m.add(quad_xz(a, z - 2.1, b, z + 1.1, 0.035,
                          W7._t("track", W7.TRACK), layer=1, seg=8.0))
        z += rng.uniform(190.0, 260.0)
        side = -side


def _house_small(col, lit):
    m = Mesh()
    wall = W7._t("plaster", col)
    m.add(box(6.0, 2.8, 5.0, wall, center=(0, 1.4, 0)))
    m.add(W7._gable_z(5.0, 6.0, 2.8, 1.7, W7._t("tile", W7.TILE), wall), rot_y(90))
    for x in (-1.6, 1.6):
        m.add(box(0.9, 0.8, 0.06, W7.WIN_LIT if lit else W7.WIN, center=(x, 1.6, -2.53), emissive=lit))
    return m


def _church():
    m = Mesh()
    wall = W7._t("plaster", (196, 188, 170))
    m.add(box(7.0, 6.0, 14.0, wall, center=(0, 3.0, 0)))
    m.add(W7._gable_z(7.0, 14.0, 6.0, 3.0, W7._t("tin", W7.ROOF_METAL), wall))
    m.add(box(3.6, 11.0, 3.6, wall, center=(0, 5.5, -8.2)))
    m.add(W7._bipyr(0, 11.0, -8.2, 2.6, 5.5, 0.01, W7._t("tin", P.GALV), n=4))
    m.add(box(0.16, 1.6, 0.16, (200, 176, 90), center=(0, 17.2, -8.2)))
    m.add(box(0.9, 0.16, 0.16, (200, 176, 90), center=(0, 17.4, -8.2)))
    return m


def _villages(m, rng):
    cols = ((214, 200, 170), (196, 176, 140), (170, 182, 176), (206, 186, 160), (188, 160, 130))
    for z, side, d in ((260.0, -1, 135.0), (720.0, 1, 150.0), (1180.0, -1, 125.0), (2290.0, 1, 140.0),
                       (2780.0, -1, 120.0)):
        cx = road_x(min(z, CROSSING_Z)) + side * d
        # A farm village and a border town, not five copies of the same church.
        keep = z in (260.0, 2290.0)
        if keep:
            m.add(_church(), rot_y(90 if side > 0 else -90), (cx + side * 10.0, 0.0, z))
        for i in range(12):
            a = rng.uniform(0, math.tau)
            r = rng.uniform(14.0, 42.0)
            lit = rng.random() < 0.4
            yaw = rng.choice((0, 90, 180, 270))
            if keep:
                m.add(_house_small(cols[i % len(cols)], lit), rot_y(yaw),
                      (cx + math.cos(a) * r, 0.0, z + math.sin(a) * r * 1.4))
        for i in range(8):
            a = rng.uniform(0, math.tau)
            r = rng.uniform(10.0, 50.0)
            h = rng.uniform(10.0, 15.0)
            if keep:
                m.add(W7._poplar(i, h), t=(cx + math.cos(a) * r, 0.0, z + math.sin(a) * r))


def _roadside_site(name):
    """One recognisable silhouette at trailer-camera distance, not a tile loop."""
    m = Mesh()
    stone = W7._t("stone", (128, 126, 112))
    timber = W7._t("plank", P.WOOD_MID)
    steel = W7._t("steel", (94, 100, 98))
    if name == "farm_gate":
        for x in (-5.0, 5.0):
            m.add(box(0.8, 2.2, 0.8, stone, center=(x, 1.1, -2.0)))
            m.add(box(1.0, 0.16, 1.0, timber, center=(x, 2.28, -2.0)))
        m.add(box(9.0, 0.28, 0.25, timber, center=(0, 1.65, -2.0)))
        m.add(W7._farm_windpump(), t=(3.0, 0, 6.0))
    elif name == "orchard":
        for row in range(3):
            for col in range(3):
                m.add(W7.tree(210 + row * 3 + col), t=(-6.0 + col * 5.5, 0, -8.0 + row * 6.5))
        m.add(W7._fence(-9.0, -11.0, 9.0, -11.0, gap=(-2.5, 2.5)))
        m.add(W7._fence(9.0, -11.0, 9.0, 9.0))
    elif name == "hay_yard":
        m.add(W7.barn(), rot_y(90), (1.0, 0, 7.0))
        for i, (x, z) in enumerate(((-6, -7), (-3, -7), (0, -8), (4, -6), (-5, -3))):
            m.add(W7.hay(1 + i % 3), rot_y(90 if i % 2 else 0), (x, 0, z))
        m.add(W7._fence(-9.0, -11.0, 8.0, -11.0, gap=(-3.0, 3.0)))
    elif name == "pump_house":
        brick = W7._t("brick", (128, 103, 86))
        m.add(box(5.0, 3.2, 4.2, brick, center=(1.0, 1.6, 1.0)))
        m.add(box(5.8, 0.25, 4.8, steel, center=(1.0, 3.3, 1.0)))
        for x in (-1.0, 2.8):
            m.add(box(0.2, 5.0, 0.2, steel, center=(x, 2.5, -5.0)))
        m.add(box(5.0, 1.6, 2.8, steel, center=(0.9, 5.3, -5.0)))
        m.add(box(0.8, 0.8, 0.2, (36, 52, 58), center=(1.0, 1.3, -1.12)))
    elif name == "guard_post":
        concrete = tex("concrete", like=(134, 133, 127))
        m.add(box(6.0, 2.8, 3.8, concrete, center=(0, 1.4, 2.0)))
        m.add(box(7.0, 0.3, 4.8, steel, center=(0, 3.0, 2.0)))
        m.add(box(2.4, 0.8, 0.08, (38, 62, 52), center=(0, 2.1, -0.02)))
        for x in (-4.5, 4.5):
            m.add(box(0.7, 0.9, 2.8, concrete, center=(x, 0.45, -5.0)))
        m.add(box(0.18, 7.0, 0.18, steel, center=(3.0, 3.5, 4.0)))
        m.add(box(1.1, 0.3, 0.5, (184, 42, 38), center=(3.0, 6.7, 4.0)))
    elif name == "memorial":
        m.add(quad_xz(-6, -9, 7, 8, 0.035, stone, layer=1, seg=8.0))
        m.add(box(8.0, 0.8, 1.2, stone, center=(0, 0.4, 5.0)))
        for i, x in enumerate((-4.0, -1.4, 1.4, 4.0)):
            h = 2.2 + 0.35 * (i % 2)
            m.add(box(0.85, h, 0.6, stone, center=(x, h / 2, 0)))
            m.add(box(0.5, 0.55, 0.03, (44, 47, 46), center=(x, 1.5, -0.32)))
        m.add(box(0.6, 0.12, 0.6, (144, 56, 42), center=(-2.0, 0.13, -2.0)))
    elif name == "freight_depot":
        wall = W7._t("brick", (135, 122, 105))
        m.add(box(11.0, 5.2, 9.0, wall, center=(1.0, 2.6, 3.0)))
        m.add(box(12.0, 0.4, 10.0, steel, center=(1.0, 5.4, 3.0)))
        for x in (-2.5, 1.0, 4.5):
            m.add(box(2.5, 3.2, 0.12, (50, 62, 62), center=(x, 1.6, -1.55)))
        for x, z in ((-6, -5), (-3, -6), (7, -6), (8, -3)):
            m.add(box(1.8, 1.5, 1.8, timber, center=(x, 0.75, z)))
        m.add(W7._farm_silo(), t=(9.0, 0, 8.0))
    elif name == "signal_bunker":
        concrete = tex("concrete", like=(126, 128, 120))
        bunk = W7._t("steel", (78, 84, 82))
        m.add(box(5.8, 2.5, 4.2, concrete, center=(0.0, 1.25, 0.0)))
        m.add(box(6.4, 0.32, 4.8, concrete, center=(0.0, 2.62, 0.0)))
        m.add(box(4.2, 0.35, 0.14, (30, 36, 36), center=(0.0, 1.85, -2.14)))
        for sx in (-2.6, 0.0, 2.6):
            m.add(box(0.85, 0.55, 0.7, timber, center=(sx, 0.28, -3.4)))
        for ax in (-1.4, 1.6):
            m.add(box(0.16, 5.2, 0.16, bunk, center=(ax, 5.3, 0.8)))
        m.add(box(2.8, 0.14, 0.14, steel, center=(0.1, 7.6, 0.8)))
    elif name == "wrecked_convoy":
        char = W7._t("charcoal", (52, 54, 56))
        rust = W7._t("rust", (102, 72, 58))
        for kx, kz, ry in ((-3.4, -2.5, 14.0), (2.8, 3.0, -22.0)):
            sub = Mesh()
            sub.add(box(2.2, 1.1, 4.6, char, center=(0.0, 0.9, 0.0)))
            sub.add(box(2.0, 1.1, 1.6, rust, center=(0.0, 1.45, 1.5)))
            for wx in (-1.05, 1.05):
                for wz in (-1.4, 1.4):
                    sub.add(box(0.32, 0.72, 0.72, (34, 34, 36), center=(wx, 0.36, wz)))
            m.add(sub, rot_y(ry), (kx, 0.0, kz))
        for cx, cz in ((-5.8, 1.5), (5.2, -2.0)):
            m.add(box(1.1, 0.75, 0.9, timber, center=(cx, 0.38, cz)))
    elif name == "watchtower":
        concrete = tex("concrete", like=(151, 145, 130))
        for x in (-1.7, 1.7):
            for z in (-1.7, 1.7):
                m.add(box(0.4, 6.5, 0.4, steel, center=(x, 3.25, z)))
        m.add(box(4.5, 0.35, 4.5, concrete, center=(0, 6.5, 0)))
        m.add(box(3.4, 2.2, 3.4, concrete, center=(0, 7.8, 0)))
        m.add(box(4.4, 0.24, 4.4, steel, center=(0, 9.05, 0)))
        for x in (-1.0, 1.0):
            m.add(box(0.9, 0.7, 0.06, (45, 63, 73), center=(x, 7.8, -1.74)))
        m.add(box(0.18, 2.8, 0.18, steel, center=(1.4, 10.5, 0)))
        m.add(box(1.4, 0.6, 0.08, (190, 43, 40), center=(0.7, 11.4, 0)))
    else:
        raise ValueError("Unknown chase landmark: " + name)
    return m


def _roadside_landmarks(m):
    for name, z, side, distance in ROADSIDE_SITES:
        m.add(_roadside_site(name), rot_y(180 if side < 0 else 0),
              (road_x(z) + side * distance, 0.0, z))


def _zone_hamlet(m, rng, z0, z1):
    """A lane-side hamlet: small houses both sides behind front-garden fences."""
    cols = ((214, 200, 170), (176, 186, 168), (206, 172, 150), (190, 190, 200))
    z, side = z0, 1
    while z < z1:
        rx = road_x(z)
        d = rng.uniform(15.0, 19.0)
        m.add(_house_small(cols[int(z) % len(cols)], rng.random() < 0.5),
              rot_y(90 if side > 0 else -90), (rx + side * d, 0.0, z))
        fx = rx + side * (d - 5.5)
        m.add(W7._fence(fx, z - 6.0, fx, z + 6.0, h=0.9, every=1.6, gap=(z - 1.0, z + 1.0)))
        if rng.random() < 0.6:
            m.add(W7.tree(int(z) % 7), t=(rx + side * (d + 7.0), 0.0, z + 4.0))
        z += rng.uniform(16.0, 24.0)
        side = -side if rng.random() < 0.7 else side


def _zone_woods(m, rng, z0, z1):
    """A woodland corridor close on both verges: the sky narrows to the road."""
    z = z0
    while z < z1:
        rx = road_x(z)
        for side in (-1, 1):
            for _ in range(2):
                pos = (rx + side * rng.uniform(8.0, 34.0), 0.0, z + rng.uniform(-2.5, 2.5))
                k = rng.random()
                if k < 0.45:
                    m.add(W7.tree(rng.randrange(7)), rot_y(rng.uniform(0, 360)), pos)
                elif k < 0.8:
                    m.add(W7._shelter_tree(rng.randrange(9)), rot_y(rng.uniform(0, 360)), pos)
                else:
                    m.add(W7._poplar(rng.randrange(9), rng.uniform(11.0, 16.0)), t=pos)
        z += 5.0
    for side in (-1, 1):
        a, b = sorted((road_x(z0) + side * 6.5, road_x(z0) + side * 40.0))
        m.add(quad_xz(a, z0, b, z1, 0.02, W7._t("dirt", W7._v(W7.DIRT, -30)), layer=1, seg=10.0))


def _zone_pond(m, rng, z0, z1):
    """A wet meadow with a pond, reeds and willows on the west side."""
    cx, cz = road_x((z0 + z1) / 2.0) - 24.0, (z0 + z1) / 2.0
    m.add(quad_xz(cx - 15.0, cz - 30.0, cx + 15.0, cz + 30.0, 0.03,
                  W7._t("grass", W7._v(W7.GRASS, -30)), layer=1, seg=10.0))
    m.add(quad_xz(cx - 12.0, cz - 26.0, cx + 12.0, cz + 26.0, 0.04, P.WATER, layer=1, seg=12.0))
    reed = (96, 104, 58)
    for _ in range(70):
        a = rng.uniform(0.0, math.tau)
        x, z = cx + math.cos(a) * rng.uniform(11.0, 14.0), cz + math.sin(a) * rng.uniform(24.0, 29.0)
        h = rng.uniform(0.8, 1.6)
        m.add(box(0.08, h, 0.08, reed, center=(x, h / 2.0, z)))
    for i, (dx, dz) in enumerate(((-15.0, -18.0), (14.0, 6.0), (-13.0, 22.0))):
        m.add(W7._shelter_tree(30 + i), t=(cx + dx, 0.0, cz + dz))
    m.add(box(1.2, 0.12, 6.0, W7._t("plank", P.WOOD_MID), center=(cx + 11.0, 0.35, cz - 4.0)))


def _shed_long(length, wall, roof):
    m = Mesh()
    m.add(box(9.0, 3.2, length, wall, center=(0, 1.6, 0)))
    m.add(W7._gable_z(9.0, length, 3.2, 2.2, roof, wall))
    for z in range(int(-length / 2) + 3, int(length / 2) - 2, 5):
        m.add(box(0.06, 0.7, 1.6, W7.WIN, center=(-4.53, 2.3, z)))
    return m


def _zone_kolkhoz(m, rng, z0, z1):
    """The collective farm east of the road: two long cow sheds, a water tower, silos."""
    zc = (z0 + z1) / 2.0
    rx = road_x(zc)
    wall = W7._t("plaster", (184, 178, 160))
    roof = W7._t("tin", W7.ROOF_METAL)
    m.add(quad_xz(rx + 14.0, z0, rx + 60.0, z1, 0.03, W7._t("dirt", W7.DIRT), layer=1, seg=10.0))
    m.add(_shed_long(56.0, wall, roof), t=(rx + 26.0, 0.0, z0 + 40.0))
    m.add(_shed_long(48.0, wall, roof), t=(rx + 44.0, 0.0, z0 + 92.0))
    m.add(W7._landscape_water_tower(), t=(rx + 22.0, 0.0, z0 + 92.0))
    for k in range(3):
        m.add(W7._farm_silo(), t=(rx + 50.0 + k * 4.5, 0.0, z0 + 22.0))
    m.add(W7._fence(rx + 13.0, z0, rx + 13.0, z1, gap=(zc - 3.0, zc + 3.0)))
    m.add(box(0.2, 3.4, 0.2, (90, 94, 96), center=(rx + 12.0, 1.7, zc - 4.0)))
    m.add(box(0.1, 1.0, 3.2, (150, 46, 40), center=(rx + 12.0, 3.0, zc - 4.0)))


def _zone_petrol(m, rng, z0, z1):
    """A roadside petrol station on the west side, the canopy lit at dawn."""
    zc = (z0 + z1) / 2.0
    rx = road_x(zc) - 15.0
    conc = tex("concrete", like=(150, 148, 140))
    steel = W7._t("steel", (94, 100, 98))
    red = (170, 42, 36)
    m.add(quad_xz(rx - 10.0, zc - 22.0, rx + 10.5, zc + 22.0, 0.04, conc, layer=1, seg=8.0))
    for x in (rx - 4.0, rx + 4.0):
        for z in (zc - 5.0, zc + 5.0):
            m.add(box(0.35, 4.4, 0.35, steel, center=(x, 2.2, z)))
    m.add(box(11.0, 0.7, 14.0, (214, 210, 196), center=(rx, 4.75, zc)))
    m.add(box(11.2, 0.25, 14.2, red, center=(rx, 4.5, zc)))
    m.add(box(9.6, 0.06, 12.6, (255, 236, 196), center=(rx, 4.38, zc), emissive=True))
    for z in (zc - 2.5, zc + 2.5):
        m.add(box(0.8, 1.6, 1.2, (200, 196, 184), center=(rx, 0.8, z)))
        m.add(box(0.82, 0.4, 1.0, red, center=(rx, 1.3, z)))
    m.add(box(7.0, 3.0, 5.0, W7._t("plaster", (206, 200, 186)), center=(rx - 4.0, 1.5, zc + 15.0)))
    m.add(box(0.06, 1.2, 3.6, W7.WIN_LIT, center=(rx - 0.47, 1.5, zc + 15.0), emissive=True))
    m.add(box(0.3, 7.0, 0.3, steel, center=(rx + 9.5, 3.5, zc - 16.0)))
    m.add(box(0.2, 2.0, 2.6, red, center=(rx + 9.5, 7.6, zc - 16.0)))


def _zone_cutting(m, rng, z0, z1):
    """Route 12 drops into a cutting: grass banks both sides and a concrete
    overpass, the only stretch where the horizon disappears."""
    turf = W7._v(W7.GRASS, -12)
    top = W7._v(W7.GRASS, -4)
    ramp, step = 30.0, 10.0
    z = z0
    while z < z1:
        za, zb = z, min(z1, z + step)
        ha = CUT_H * _clamp01(min(za - z0, z1 - za) / ramp)
        hb = CUT_H * _clamp01(min(zb - z0, z1 - zb) / ramp)
        for side in (-1.0, 1.0):
            ia = road_x(za) + side * (ROAD_W / 2.0 + 2.5)
            ib = road_x(zb) + side * (ROAD_W / 2.0 + 2.5)
            oa, ob = ia + side * (2.0 * ha + 0.5), ib + side * (2.0 * hb + 0.5)
            fa, fb = oa + side * 30.0, ob + side * 30.0
            m.face([(ia, 0.0, za), (ib, 0.0, zb), (ob, hb, zb), (oa, ha, za)], turf, 2, True)
            m.face([(oa, ha, za), (ob, hb, zb), (fb, hb, zb), (fa, ha, za)], top, 2, True)
        z = zb
    conc = tex("concrete", like=(156, 152, 142))
    rx = road_x(OVERPASS_Z)
    span = ROAD_W / 2.0 + 2.5 + 2.0 * CUT_H + 4.0
    m.add(box(span * 2.0, 0.9, 7.0, conc, center=(rx, CUT_H + 0.45, OVERPASS_Z)))
    for side in (-1.0, 1.0):
        m.add(box(1.0, CUT_H, 6.0, conc, center=(rx + side * (ROAD_W / 2.0 + 1.6), CUT_H / 2.0, OVERPASS_Z)))
        m.add(box(span * 2.0, 1.0, 0.25, conc, center=(rx, CUT_H + 1.4, OVERPASS_Z + side * 3.4)))
    m.add(box(4.5, 0.9, 0.08, (40, 92, 60), center=(rx, CUT_H - 0.2, OVERPASS_Z - 3.55)))


def _panel_block(floors, length):
    m = Mesh()
    wall = tex("concrete", like=(170, 166, 156))
    h = floors * 2.8
    m.add(box(11.0, h, length, wall, center=(0, h / 2.0, 0)))
    m.add(box(11.4, 0.4, length + 0.4, (110, 108, 104), center=(0, h + 0.2, 0)))
    for f in range(floors):
        for k in range(int(length // 3.2)):
            z = -length / 2.0 + 1.6 + k * 3.2
            lit = (f * 7 + k * 3) % 11 == 0
            m.add(box(0.06, 1.2, 1.5, W7.WIN_LIT if lit else W7.WIN,
                      center=(-5.53, 1.4 + f * 2.8, z), emissive=lit))
    return m


def _zone_bus_stop(m, rng, z0, z1):
    """Edge of a town: a concrete bus shelter and panel blocks east of the road."""
    zc = (z0 + z1) / 2.0
    rx = road_x(zc)
    conc = tex("concrete", like=(150, 146, 138))
    sx = rx + ROAD_W / 2.0 + 2.6
    sz = zc - 30.0
    m.add(box(0.25, 2.4, 4.6, conc, center=(sx + 1.4, 1.2, sz)))
    m.add(box(1.8, 0.2, 5.0, conc, center=(sx + 0.7, 2.5, sz)))
    m.add(box(0.6, 0.45, 3.6, W7._t("plank", P.WOOD_MID), center=(sx + 0.9, 0.45, sz)))
    m.add(box(0.1, 2.6, 0.1, (200, 196, 184), center=(sx - 0.4, 1.3, sz - 5.0)))
    m.add(box(0.06, 0.6, 0.6, (230, 200, 60), center=(sx - 0.4, 2.7, sz - 5.0)))
    for i, (dz, floors, length) in enumerate(((-34.0, 5, 30.0), (6.0, 9, 22.0), (40.0, 5, 34.0))):
        m.add(_panel_block(floors, length), t=(rx + 34.0 + 6.0 * (i % 2), 0.0, zc + dz))


def _zone_siding(m, rng, z0, z1):
    """A rail siding west of the road: a spur track and parked boxcars."""
    rx = road_x(z0) - 20.0
    m.add(quad_xz(rx - 4.0, z0, rx + 4.0, z1, 0.05, W7._t("track", (120, 114, 102)), layer=1, seg=6.0))
    for dx in (-0.72, 0.72):
        m.add(box(0.1, 0.16, z1 - z0, (72, 70, 66), center=(rx + dx, 0.18, (z0 + z1) / 2.0)))
    z = z0 + 0.5
    while z < z1:
        m.add(box(2.4, 0.1, 0.25, (70, 56, 44), center=(rx, 0.08, z)))
        z += 0.9
    cols = ((110, 62, 44), (96, 74, 52), (88, 94, 84))
    for k in range(4):
        zc = z0 + 14.0 + k * 14.5
        car = cols[k % len(cols)]
        m.add(box(3.0, 3.0, 13.0, W7._t("plank", car), center=(rx, 2.3, zc)))
        m.add(box(3.2, 0.25, 13.2, (60, 60, 58), center=(rx, 3.9, zc)))
        m.add(box(0.06, 2.4, 3.0, W7._v(car, -26), center=(rx + 1.53, 2.2, zc)))
        for dz in (-4.5, 4.5):
            m.add(box(2.0, 0.6, 1.6, (36, 36, 38), center=(rx, 0.55, zc + dz)))


def _zone_border_fence(m, rng, z0, z1):
    """The border fence on the east verge: posts, wire, floodlights."""
    steel = (96, 100, 100)
    wire = (120, 126, 124)
    z = z0
    prev = None
    while z <= z1:
        x = road_x(z) + 13.0
        m.add(box(0.14, 3.4, 0.14, steel, center=(x, 1.7, z)))
        m.add(box(0.5, 0.08, 0.08, steel, center=(x - 0.2, 3.45, z)))
        if prev is not None:
            px, pz = prev
            for y in (0.4, 1.3, 2.2, 3.1):
                m.face([(px, y, pz), (x, y, z), (x, y + 0.04, z), (px, y + 0.04, pz)], wire, 2, True)
        if int(z - z0) % 40 == 0:
            m.add(box(0.22, 8.0, 0.22, steel, center=(x + 1.5, 4.0, z)))
            m.add(box(1.2, 0.5, 0.6, (230, 230, 214), center=(x + 1.0, 8.0, z), emissive=True))
        prev = (x, z)
        z += 4.0
    m.add(quad_xz(road_x(z0) + 11.0, z0, road_x(z0) + 15.0, z1, 0.03,
                  W7._t("track", (120, 114, 102)), layer=1, seg=6.0))


_ZONE_BUILDERS = {
    "hamlet": _zone_hamlet, "woods": _zone_woods, "pond": _zone_pond, "kolkhoz": _zone_kolkhoz,
    "petrol": _zone_petrol, "cutting": _zone_cutting, "bus_stop": _zone_bus_stop,
    "siding": _zone_siding, "border_fence": _zone_border_fence,
}


def _zones(m):
    rng = random.Random(2024)            # own stream: the wreck and spawn layout stays put
    for name, z0, z1 in ZONES:
        _ZONE_BUILDERS[name](m, rng, z0, z1)


def _ridges(m, rng):
    """Far wooded ridges both sides, and low hills nearer in."""
    for side in (-1, 1):
        z = -200.0
        while z < END_Z + 420.0:
            r = rng.uniform(70.0, 110.0)
            cx = side * rng.uniform(250.0, 300.0)
            h = rng.uniform(26.0, 46.0)
            col = W7._v(W7.HILL_F, rng.randint(-6, 6))
            if abs(z - CROSSING_Z) > r + 24.0:
                m.add(W7._bipyr(cx, 0.0, z, r, h, 1.0, col, n=7))
            z += rng.uniform(70.0, 110.0)
        z = -100.0
        while z < END_Z + 300.0:
            if rng.random() < 0.55:
                r = rng.uniform(35.0, 60.0)
                cx = side * rng.uniform(185.0, 225.0)
                h = rng.uniform(8.0, 16.0)
                if abs(z - CROSSING_Z) > r + 24.0:
                    m.add(W7._bipyr(cx, 0.0, z, r, h, 1.0,
                                    W7._t("grass", W7._v(W7.HILL_N, 30)), n=8))
                for k in range(rng.randint(3, 7)):
                    tx = side * rng.uniform(170.0, 200.0)
                    tz = z + rng.uniform(-30, 30)
                    if abs(tz - CROSSING_Z) > 22.0:
                        m.add(W7._shelter_tree(k), t=(tx, 0.0, tz))
            z += rng.uniform(80.0, 140.0)
    # the hills that close the view north, over the border
    for k in range(9):
        m.add(W7._bipyr(-240.0 + k * 60.0, 0.0, END_Z + 360.0 + rng.uniform(-20, 20), rng.uniform(70, 100),
                        rng.uniform(30.0, 55.0), 1.0, W7._v(W7.HILL_F, -6), n=7))


def _wrecks(m, rng):
    """Burned squad cars along Route 12; returns their (x, z) for the scene."""
    out = []
    try:
        shell = _asset("car_m2", CAR_S, paint=(70, 76, 86), burned=1.0)
    except (OSError, ValueError):
        shell = _car_blocks((40, 40, 44))
    scorch = tex("scorch", like=(40, 34, 30))
    z = SECTIONS[2] + 40.0
    while z < SECTIONS[3] - 30.0:
        side = rng.choice((-1, 1))
        x = road_x(z) + side * rng.uniform(2.6, 4.8)
        yaw = rng.uniform(-40, 40) + (90 if rng.random() < 0.3 else 0)
        m.add(quad_xz(x - 3.2, z - 3.6, x + 3.2, z + 3.6, 0.055, scorch, layer=1, seg=8.0))
        m.add(shell, rot_y(yaw), (x, 0.0, z))
        for _ in range(rng.randint(2, 4)):
            m.add(box(rng.uniform(0.2, 0.6), 0.06, rng.uniform(0.2, 0.7), (30, 28, 26),
                      center=(x + rng.uniform(-3, 3), 0.07, z + rng.uniform(-3, 3))))
        out.append((x, z))
        z += rng.uniform(34.0, 52.0)
    # Route 12 furniture: jersey barriers, km posts, a sign gantry
    conc = tex("concrete", like=(160, 156, 146))
    z = ASPHALT_FROM + 10.0
    while z < CROSSING_Z - 40.0:
        rx = road_x(z)
        if rng.random() < 0.35:
            side = rng.choice((-1, 1))
            m.add(box(0.6, 0.82, 3.2, conc, center=(rx + side * (ROAD_W / 2.0 + 1.6), 0.41, z)), )
        if int(z) % 5 == 0:
            m.add(box(0.12, 0.9, 0.12, (230, 228, 220), center=(rx + ROAD_W / 2.0 + 1.0, 0.45, z)))
        z += 20.0
    zs = SECTIONS[2] + 10.0
    rx = road_x(zs)
    for side in (-1, 1):
        m.add(box(0.2, 5.4, 0.2, (90, 94, 96), center=(rx + side * (ROAD_W / 2.0 + 1.0), 2.7, zs)))
    m.add(box(ROAD_W + 2.4, 1.4, 0.1, (40, 92, 60), center=(rx, 5.2, zs)))
    m.add(box(ROAD_W + 2.0, 0.1, 0.06, (220, 220, 210), center=(rx, 5.1, zs - 0.06)))
    return out


def _crossing(m, rng):
    rx = road_x(CROSSING_Z)
    ballast = tex("ballast", like=(96, 92, 88))
    sleeper = tex("sleeper", like=(70, 56, 44))
    rail = tex("steel", like=(120, 122, 126))
    m.add(quad_xz(-320.0, CROSSING_Z - 2.6, 560.0, CROSSING_Z + 2.6, 0.05, ballast, layer=1, seg=20.0))
    for dz in (-0.75, 0.75):
        m.add(box(880.0, 0.14, 0.1, rail, center=(120.0, 0.17, CROSSING_Z + dz), seg=40.0))
    x = -300.0
    while x < 540.0:
        if abs(x - rx) > ROAD_W / 2.0:
            m.add(box(0.26, 0.08, 2.6, sleeper, center=(x, 0.09, CROSSING_Z)))
        x += 1.3
    m.add(box(ROAD_W, 0.08, 3.0, W7._t("plank", P.WOOD_MID), center=(rx, 0.1, CROSSING_Z)))
    # barrier posts and warning lamps
    for side in (-1, 1):
        px = rx + side * (ROAD_W / 2.0 + 0.8)
        m.add(box(0.4, 1.1, 0.4, (200, 196, 186), center=(px, 0.55, BARRIER_Z)))
        m.add(box(0.12, 3.2, 0.12, (40, 40, 42), center=(px, 1.6, BARRIER_Z + 1.5)))
        m.add(box(0.9, 0.12, 0.08, (230, 228, 220), center=(px, 2.6, BARRIER_Z + 1.5)))
        m.add(box(0.5, 0.5, 0.1, (220, 40, 30), center=(px, 3.1, BARRIER_Z + 1.5), emissive=True))
    # the border post: hut (the epilogue films keep its footprint), flag, sign
    hx, hz = rx - 10.0, CROSSING_Z - 12.0
    wall = W7._t("plaster", (178, 174, 160))
    m.add(box(3.0, 2.6, 2.4, wall, center=(hx, 1.3, hz)))
    m.add(box(3.1, 0.3, 2.5, W7._t("stone", P.STONE_D), center=(hx, 0.15, hz)))
    m.add(box(3.6, 0.16, 3.0, W7._t("tin", W7.ROOF_METAL), center=(hx, 2.72, hz)))
    m.add(box(1.2, 0.8, 0.06, W7.WIN_LIT, center=(hx + 0.5, 1.6, hz + 1.23), emissive=True))
    m.add(box(1.0, 0.8, 0.06, W7.WIN_LIT, center=(hx + 1.53, 1.6, hz), emissive=True))
    m.add(box(0.06, 1.9, 0.9, W7._t("plank", W7.WOOD_D), center=(hx - 1.53, 0.95, hz)))
    for i in range(6):
        col = (210, 40, 36) if i % 2 == 0 else (236, 232, 222)
        m.add(box(0.3, 0.42, 0.3, col, center=(hx + 2.2, 0.21 + 0.42 * i, hz + 1.8)))
    m.add(box(0.1, 7.0, 0.1, (180, 180, 176), center=(hx - 2.6, 3.5, hz - 1.0)))
    for i, col in enumerate(((30, 60, 150), (230, 196, 40), (196, 36, 40))):
        m.add(box(0.03, 0.9, 0.5, col, center=(hx - 2.6, 6.4, hz - 1.0 + 0.3 + i * 0.5)), )
    m.add(box(2.4, 1.0, 0.08, (36, 70, 140), center=(rx + ROAD_W / 2.0 + 2.4, 2.2, CROSSING_Z - 18.0)))
    m.add(box(2.2, 0.08, 0.1, (230, 230, 220), center=(rx + ROAD_W / 2.0 + 2.4, 2.0, CROSSING_Z - 18.05)))
    for side in (-1, 1):
        m.add(box(0.12, 2.6, 0.12, (90, 94, 96), center=(rx + ROAD_W / 2.0 + 2.4 + side * 1.0, 1.3, CROSSING_Z - 18.0)))
    # border fence north of the line, with the road gap
    steel = (88, 92, 94)
    x = -160.0
    while x < 160.0:
        if abs(x - rx) > ROAD_W / 2.0 + 2.0:
            m.add(box(0.1, 2.4, 0.1, steel, center=(x, 1.2, CROSSING_Z + 7.0)))
            nx = x + 3.0
            if abs(nx - rx) > ROAD_W / 2.0 + 2.0:
                for y in (0.6, 1.4, 2.2):
                    m.add(box(3.0, 0.03, 0.03, steel, center=(x + 1.5, y, CROSSING_Z + 7.0)))
        x += 3.0
    # telegraph poles along the line
    x = -280.0
    while x < 520.0:
        if abs(x - rx) > 12.0:
            m.add(W7._pole(), rot_y(90), (x, 0.0, CROSSING_Z - 5.0))
        x += 48.0


def renderer():
    """(renderer, None, 0, wreck spots), built on first use."""
    got = _cache.get("r")
    if got is not None:
        return got
    from engine3d import Renderer  # lazy: the caller owns renderer import errors
    r = Renderer(RES[0], RES[1], fog=FOG, fog_start=FOG_START, fog_end=FOG_END)
    r.light = Light(**LOOK["light"])
    rng = random.Random(812)
    m = Mesh()
    _ground(m, rng)
    _road(m)
    _road_wear(m)
    _ditch(m, rng)
    _poles(m)
    _verge_trees(m, rng)
    _farmsteads(m, rng)
    _villages(m, rng)
    _ridges(m, rng)
    wrecks = _wrecks(m, rng)
    _crossing(m, rng)
    _roadside_landmarks(m)  # static detail, no extra RNG in the wreck/spawn path
    _zones(m)
    _verge_grass(m)
    _backstretch(m)
    _cache["faces"] = len(m.faces)
    r.bake(m)
    _cache["r"] = (r, None, 0, wrecks)
    return _cache["r"]


def wrecks():
    return renderer()[3]


def frame(eye, tgt, fov, t=0, size=None, look="dawn", lights=()):
    """Camera, light and sky (dawn, or ``look`` night for the epilogue's
    estate); static set queued.  ``t`` in ms.  ``size`` is the films'
    letterbox buffer; play frames go back to ``RES``."""
    r = renderer()[0]
    r.resize(*(size or RES))
    r.set_camera(eye, tgt, fov, 0.0)
    lk = W7.LOOKS[look]
    if look == "dawn":
        r.fog, r.fog_start, r.fog_end = FOG, FOG_START, FOG_END
    else:
        r.fog, r.fog_start, r.fog_end = lk["fog"], 30.0, 220.0
    r.light = Light(**lk["light"])
    try:
        all_l = list(lights)
        r.set_lights(all_l[:8] if getattr(r, "_mobile_fast", False) else all_l)
    except Exception:
        pass
    if look == "dawn":
        p = W7.LOOKS["dawn"]
        from cutscenes import m5fx3d as _sky
        _sky.night_sky(r, r.surface, t, p["sky_top"], p["sky_bot"], stars=0, moon=False,
                       clouds=0, sodium=p["sodium"], mist=None, seed=0, gpu=False)
        stratus(r, r.surface, t)
    else:
        W7.sky(r, r.surface, t, look)
    r.begin()
    ld = r.light.dir
    r.set_sun_shadow((-ld[0], -ld[1], -ld[2]), (tgt[0], 0.0, tgt[2]), 34.0,
                     k=0.58 if look == "dawn" else 0.52,
                     col=(0.24, 0.18, 0.26) if look == "dawn" else (0.12, 0.16, 0.28),
                     depth_span=65.0)
    r.wind_strength = 0.85
    r.sun_volumetrics = 0.28 if look == "dawn" else 0.18
    r.ground_bounce = (0.56, 0.48, 0.40) if look == "dawn" else (0.30, 0.34, 0.42)
    r.fog_scatter = ((ld[0], max(0.18, ld[1]), ld[2]),
                     (74, 50, 32) if look == "dawn" else (30, 40, 64))
    r.add_static()
    if look != "dawn":
        return r
    ex, ey, ez = eye
    d = LOOK["light"]["direction"]
    try:
        from cutscenes import m6fx3d as _fx
        r.add_sprite((ex + d[0] * 400.0, ey + 40.0, ez + d[2] * 400.0),
                     _fx.glow((255, 196, 128), 70, t, intensity=0.8, core=(255, 232, 190), max_px=120),
                     layer=_fx.FX_LAYER)
    except Exception:
        pass
    return r


def put(r, key, build, pos, yaw=0.0, pitch=0.0, roll=0.0):
    """Queue a cached rigid mesh at ``pos`` turned by ``yaw`` (nosed by
    ``pitch``, rolled over its long axis by ``roll``): GL packs it once and
    transforms the columns; software copies."""
    m = _cache.get(key)
    if m is None:
        m = _cache[key] = build()
    if hasattr(r, "add_packed"):
        rows = _cache.get(("rows", key))
        if rows is None:
            faces_c = [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces]
            try:
                rows = _cache[("rows", key)] = r.pack(m.verts, faces_c, smooth_deg=42.0)
            except TypeError:
                rows = _cache[("rows", key)] = r.pack(m.verts, faces_c)
            if rows is not None and len(rows):
                import numpy as np
                rad = float(np.sqrt((rows[:, 0:3] ** 2).sum(axis=1).max())) + 0.35
                _cache[("rad", key)] = rad
        if rows is None:
            return
        if getattr(r, "frustum_cull", True):
            rad = _cache.get(("rad", key), 8.0)
            vis = getattr(r, "visible_sphere", None)
            if vis is not None and not vis(pos, rad):
                return
        # Reuse transformed vertex arrays for stationary/repeated placements
        # (parked trucks, crashed helis, roadside wrecks) without copying/matmul.
        xf_cache = _cache.get("put_xf")
        if xf_cache is None:
            xf_cache = _cache["put_xf"] = {}
        qkey = (
            key,
            round(float(pos[0]), 2), round(float(pos[1]), 2), round(float(pos[2]), 2),
            round(float(yaw), 1), round(float(pitch), 1), round(float(roll), 1),
        )
        out = xf_cache.get(qkey)
        if out is not None:
            r.add_packed(out)
            return
        import numpy as np
        cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
        rt = np.array(((cy, 0.0, -sy),
                       (-sy * sp, cp, -cy * sp),
                       (sy * cp, sp, cy * cp)), dtype=rows.dtype)   # pitch then yaw, transposed
        if roll:
            cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
            rt = np.array(((cr, sr, 0.0), (-sr, cr, 0.0), (0.0, 0.0, 1.0)), dtype=rows.dtype) @ rt
        out = rows.copy()
        out[:, 0:3] = rows[:, 0:3] @ rt
        out[:, 0:3] += np.asarray(pos, dtype=rows.dtype)
        out[:, 6:9] = rows[:, 6:9] @ rt
        if len(xf_cache) >= 256:
            xf_cache.clear()
        xf_cache[qkey] = out
        r.add_packed(out)
        return
    from cutscenes import m6world3d as _w
    s = Mesh()
    verts = []
    for p in m.verts:
        verts.append(_xf(p, pos, yaw, pitch, roll))
    s.verts = verts
    s.faces = list(m.faces)
    _w.add(r, s)


def present(r, surface):
    from cutscenes import m6fx3d as _fx  # lazy: numpy stack
    if getattr(r, "backend", "") == "gl":
        from game import grade3d_luts as _luts
        r.hdr = True
        r.flush_to(surface, post={
            "bloom": 0.26, "bloom_knee": 0.96,
            "lut": _fx.cine_curve(), "lut3d": _luts.preset("amber_dawn"),
            "dither_step": _fx.DITHER_STEP,
        })
        return
    surf = r.surface
    r.flush(surf)
    try:
        _fx.grade_cine(surf)
    except Exception:
        pass
    _fx.present_crisp(surf, surface)
