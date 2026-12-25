"""Mission 8 Revenge - the fight for the bridge over Route 12, one walkable scene.

It opens on the last frame of the intro and never leaves that road:
- ``barrier``: three floodlights, the Mission 2 sniper on the bridge, and only
  waist-high concrete.  Nobody has to die here; the lamps have to go out.
- ``dark``: the mains trip.  The Guard search by torch, the sniper answers muzzle
  flashes, and Bodi goes back for the tractor.
- ``tractor``: it drives at a walk and stops when nobody is behind it.
- ``sign``: Bodi, a chain and the biggest road sign in Acaristan (in-engine film).
- ``stand``: the old Guard at the foot of the ladder, the only fight to the last man.
- ``clear`` / ``climb`` / ``catwalk``: up to Vasile, as ``trap3d`` has it.

``trap3d.TrapScene`` supplies the walking, the guns and the climb; places come
from ``route12``, minds from ``fight_brain``.  Same module contract as ``trap3d``.
Checkpoints: 0 barrier, 1 dark, 2 tractor, 4 stand, 3 the ladder (the number the
gantry stage has always saved).
"""
import math

import pygame

from core.config import HEIGHT, SCENE_BOT, SCENE_TOP, WIDTH
from core.state import STATE
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes import m8films as F
from engine3d import Mesh, POSES, blend, clamp
from engine3d.core import m_mul, rot_x, rot_y, rot_z
from engine3d.hold import solve_arm_safe
from game import fpv3d as _fpv
from missions.m7 import raid3d as R

from . import bridge as B
from . import chase3d as C
from . import chase_set as CS
from . import fight_brain as FB
from . import fight_world as FW
from . import intro3d as I
from . import route12 as S
from . import route12_props as P
from . import trap3d as T
from . import trap_hud as HUD

CLIMB_S, LADDER_FOOT = T.CLIMB_S, T.LADDER_FOOT
_ease, _yaw = T._ease, T._yaw

LIGHT = {"barrier": 0.12, "dark": 0.02, "tractor": 0.14, "sign": 0.36, "stand": 0.48}      # time of morning; 0.60 after
HANDOFF_S = 1.1
WARN_S = 2.7                                    # his first round is a word, not a wound
TRACTOR_AT, TRACTOR_V = (0.0, -11.0), 1.95
COUGHS = (1.6, 4.6, 7.4)
CRANK_S = 9.6
_WAY = ((0, -11), (0, -4), (0.1, 1), (0.9, 4.5), (1.0, 8.5), (0.4, 11), (-1.5, 13.2), (-3.5, 15.6), (-4.7, 18), (-4.8, 24.5),
        (-5.7, 27), (-6.7, 29.2), (-7.2, 31), (-6.9, 33), (-5.0, 35), (-3.4, 37.4), (-3.5, 40.5), (-4.6, 43.0), (-5.6, 45.2))
STAND_AT = (-2.7, 40.4, 14.0)
START = {0: (S.START_AT[0], S.START_AT[2], 0.0), 1: (S.START_AT[0], S.START_AT[2], 0.0), 2: (-1.3, -14.4, 0.0), 3: (5.6, 50.0, 28.0), 4: STAND_AT}
NEXT = {"barrier": 0, "dark": 1, "tractor": 2}

# the sign: when each thing happens, seconds into the film
THROW, CATCH, CREAK, PULL, RIP, CALM, SIGN_S = 0.75, 1.45, 2.3, 4.1, 5.7, 9.0, 11.6
HOOK = (-6.3, 8.12, 57.86)
SWEPT = 0.62                                    # after RIP, the middle one reaches the sniper
REST = (2.2, 0.22, 63.6)                        # where he and it end up


def _way():
    """The drive, rounded off: (metres so far, x, z) down the road."""
    pts = [tuple(map(float, p)) for p in _WAY]
    for _ in range(3):
        cut = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            cut += [tuple(p + (q - p) * u for p, q in zip(a, b)) for u in (0.25, 0.75)]
        pts = cut + [pts[-1]]
    out, s = [(0.0,) + pts[0]], 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        s += math.dist(a, b)
        out.append((s,) + b)
    return out


WAY = _way()
WAY_M = WAY[-1][0]


def on_way(s):
    """x, z, yaw of the tractor ``s`` metres into the drive."""
    s = clamp(s, 0.0, WAY_M)

    def at(d):
        for a, b in zip(WAY[:-1], WAY[1:]):
            if d <= b[0]:
                u = (d - a[0]) / max(1e-6, b[0] - a[0])
                return a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u
        return WAY[-1][1:]
    (x, z), (xa, za), (xb, zb) = at(s), at(max(0.0, s - 1.1)), at(min(WAY_M, s + 1.1))
    return x, z, _yaw(xb - xa, zb - za)


def _ribbon(r, a, b, col, wide):
    """A thin glowing line in the world, hidden by whatever stands before it."""
    d = tuple(q - p for p, q in zip(a, b))
    n = math.sqrt(sum(c * c for c in d))
    if n < 0.05:
        return
    d = tuple(c / n for c in d)
    side = C._f_unit(C._f_cross(d, (0.0, 1.0, 0.0)))
    up = C._f_unit(C._f_cross(side, d))
    m, cam, k = Mesh(), getattr(r, "cam", a), max(1, int(n / 4.0))
    for i in range(k):
        p, q = (tuple(o + c * n * j / k for o, c in zip(a, d)) for j in (i, i + 1))
        wp, wq = (min(0.034, 0.004 + math.dist(cam, e) * wide) for e in (p, q))
        for ax in (side, up):
            m.face([tuple(c - o * wp for c, o in zip(p, ax)), tuple(c + o * wp for c, o in zip(p, ax)),
                    tuple(c + o * wq for c, o in zip(q, ax)), tuple(c - o * wq for c, o in zip(q, ax))], col, 2, True, True)
    _w.add(r, m)


def _sign_mesh(i):
    """A big sign with what is left of its two posts."""
    _x, w, lines, closed = S.SIGNS[i]
    m = Mesh().add(P.sign_panel(w, lines, closed))
    for sx in (-w / 2 + 0.7, w / 2 - 0.7):
        m.add(P.box(0.14, 3.1 + 0.5 * (sx > 0), 0.14, P.T("steel", P.STEEL_D), center=(sx, -0.75 - 0.25 * (sx > 0), 0.17)))
    return m


class _Keys:
    """The player's keys, with the crouch held for him while he is behind something."""

    def __init__(self, keys, duck):
        self.keys, self.duck = keys, duck

    def __getitem__(self, code):
        return self.duck if code == pygame.K_c and self.duck else self.keys[code]


class FightScene(T.TrapScene):
    BOUNDS = (-13.9, 13.9, -14.0, 66.0)
    LOCK_TEXT = "HE HAS YOU  -  GET DOWN"

    # -- lifecycle ------------------------------------------------------------
    def begin(self):
        self._from_film = True
        super().begin()

    def _warm(self):
        T.REV.warm()
        hum = _w.hum(("biribel", T.OUTFIT_GUARD), flags=("shotgun", "nopump"))
        for mode in ("ready", "aim"):
            R._sg_holds(hum, mode, ("m7player_sg", mode))
        R._wall_down_hold(hum, "shotgun", ("m7player_sg", "wall"))
        R._sg_reload_keys(hum)
        rhum = _w.hum(("biribel", T.OUTFIT_GUARD), flags=("os12", "nomag"))
        for mode in ("ready", "aim"):
            R._held(rhum, POSES["ready"], "os12", mode, ("m8_biri_os12", mode))
        R._wall_down_hold(rhum, "os12", ("m8_biri_os12", "wall"))
        T._os12_reload_keys(rhum)
        bhum = _w.hum(("ally", "bodi"), flags=("os12",))
        aim_st = dict(blend(POSES["stand"], "aim", 0.85), twist=R.AIM_TWIST, head_y=-0.8 * R.AIM_TWIST)
        low_st = dict(POSES["crouch"], twist=R.AIM_TWIST, head_y=-0.8 * R.AIM_TWIST)
        T._hold_cached(bhum, dict(POSES["ready"]), "os12", "ready", key=("m8_bodi_os12", "ready"))
        T._hold_cached(bhum, dict(POSES["crouch"]), "os12", "ready", key=("m8_bodi_os12", "crouch"))
        for i in range(-4, 5):
            sl = i / 10.0
            T._hold_cached(bhum, aim_st, "os12", "aim", aim=(0.0, 1.45 + 10.0 * sl, 10.0), key=("m8_bodi_os12", sl))
            T._hold_cached(bhum, low_st, "os12", "aim", aim=(0.0, 1.05 + 10.0 * sl, 10.0), key=("m8_bodi_os12", "crouch_aim", sl))
        from cutscenes import fire3d
        fire3d.prewarm()
        self._ensure_meshes()
        S.renderer()
        for down in (False, True):
            FW.World(down).nav()

    def warm(self):
        """Load step: draw every phase once, so the first shot, torch and falling sign cost nothing."""
        if getattr(self, "_warmed", False):
            return
        self._warmed = True
        self._warm()
        scratch = pygame.Surface((WIDTH, HEIGHT))
        cp_was, self._active, self.audio = getattr(STATE, "m8_trap_cp", 0), True, None
        self._from_film = False
        for cp in (0, 1, 2, 4, 3):
            self._setup(cp)
            for e in self.brain.enemies:
                e.update(spawn_at=self.t, live=True, torch=True)
            self.weapon = "rifle" if cp == 1 else "shotgun"
            self.draw(scratch)
        self._setup(2)
        self._begin_sign()
        for t in (0.5, 3.0, 5.0, 6.6, 9.8):
            self.sign_t = t
            self.draw(scratch)
        self._active = False
        self.lines = []
        STATE.m8_trap_cp = cp_was

    def _ensure_meshes(self):
        if not self._meshes:
            self._meshes = {"grenade": T._grenade_mesh()}

    def _place(self, cp, st):
        self.world = FW.World(signs_down=cp >= 3)
        self.px, self.pz, self.yaw = (st["px"], st["pz"], st["yaw"]) if st else START[cp]
        if self.world.blocked(self.px, self.pz):
            self.px, self.pz, self.yaw = START[cp]

    def _stage(self, cp, st):
        self.floods_on = self.fuse_alive = self.supply_left = False
        self.gate_open = self.radio_checked = self.vasile_out = True
        self.barrels = []
        self.flood_poles = [cp == 0] * 3
        self.phase = {0: "barrier", 1: "dark", 2: "tractor", 3: "clear", 4: "stand"}[cp]
        self.k = LIGHT.get(self.phase, 0.60)
        self.out_at = None if cp == 0 else self.t - 60.0       # when the mains went
        self.duck_k = 0.0
        self._cover, self._cover_at = False, -9.0
        self.glow = 0.0                         # how brightly his gun has been advertising him
        self.handoff = 0.0 if cp == 0 and getattr(self, "_from_film", False) else HANDOFF_S
        self._from_film = False
        if self.handoff < HANDOFF_S:
            self.pitch = -1.2
        self.said = set()
        self.warned = cp != 0
        self.sign_t = None
        self.rattle = -9.0
        self._ground = False
        s = {3: WAY_M, 4: WAY_M}.get(cp, 0.0)
        x, z, yaw = on_way(s)
        if cp >= 3:                             # it backed up with the sign on the hook
            x, z = x - math.sin(math.radians(yaw)) * 2.4, z - math.cos(math.radians(yaw)) * 2.4
        self.trac = dict(x=x, z=z, yaw=yaw, s=s, odo=0.0, v=0.0, on=cp in (2, 3, 4), crank=None, alone=0.0, horn=-9.0, end=None)
        self.world.park(x, z, yaw)
        side = self.on_tractor((-1.9, 0.0, -0.6))
        post = {0: (1.7, -7.0), 1: (3.4, 4.7), 2: (x, z), 3: T.B.BODI_FOOT, 4: (side[0], side[2])}[cp]
        self.brain = FB.Brain(self, post)
        b = self.brain.bodi
        b["yaw"] = 0.0
        if cp == 0:
            b["goal"] = (3.4, 4.7)
            self.brain.line_up()
        elif cp == 1:
            self._send_bodi()
            self.brain.search_party()
        elif cp == 2:
            b["mode"] = "drive"
            for x, z in ((-4.5, 16.0), (5.0, 24.5), (-9.0, 27.0)):
                self.brain.man("rifle", x, z, "hunt", torch=True)
        elif cp == 4:
            self._muster()
        if cp >= 3:
            self.brain.sniper["up"] = False

    def _save(self, cp):
        self.cp = cp
        self.cp_state = self._cp_snapshot()
        STATE.m8_trap_cp = cp
        self.cp_toast = self.t
        p = STATE.player
        if p is not None:
            p.hp = min(self.hp_max(), max(p.hp, self.hp_max() * 0.65))

    def _once(self, key, who, text, dur=3.0):
        if key not in self.said:
            self.said.add(key)
            self._pa(text, dur) if who == "VASILE" else self.say(who, text, dur)

    # -- where things are -------------------------------------------------------
    def on_tractor(self, p):
        tr = self.trac
        return CS._xf(p, (tr["x"], 0.0, tr["z"]), tr["yaw"], 0.0, 0.0)

    def _from_tractor(self, x, z):
        """(right, ahead) of a point, seen from the driver's seat."""
        tr = self.trac
        a = math.radians(tr["yaw"])
        dx, dz = x - tr["x"], z - tr["z"]
        return dx * math.cos(a) - dz * math.sin(a), dx * math.sin(a) + dz * math.cos(a)

    def behind_tractor(self):
        """Close in its lee, where the man on the bridge has only sheet metal to look at."""
        right, ahead = self._from_tractor(self.px, self.pz)
        to = _yaw(FB.SCOPE[0] - self.trac["x"], FB.SCOPE[2] - self.trac["z"])
        return self.phase == "tractor" and abs(right) < 1.35 and -4.6 < ahead < 0.0 and abs(R._wrap(to - self.trac["yaw"])) < 75.0

    def _floor(self, x, z):
        return self.world.site.floor(x, z, 0.0 if self._ground else self.py)

    def _ground_material(self):
        if self.phase == "catwalk":
            return "grate"
        return "metal" if self.world.signs_down and math.hypot(self.px - S.SIGNS_LAY[0][0], self.pz - S.SIGNS_LAY[0][2]) < 2.0 else "concrete"

    def in_floodlight(self, x, z):
        return False

    def power(self, z):
        """The mains at ``z``: the rows go out one by one from the bridge down."""
        if self.out_at is None:
            return 1.0
        a = self.t - self.out_at - (57.0 - z) / 22.0 * 0.17
        if a < 0.0:
            return 1.0
        return 0.35 if 0.05 < a < 0.10 else 0.0

    def sniper_needs(self):
        if self.phase == "barrier":
            return FB.LOCK_S.get(sum(self.flood_poles))
        if self.phase == "dark":
            return FB.LOCK_TORCH if any(e["alive"] and e["lit"] for e in self.brain.enemies) else None
        right, ahead = self._from_tractor(self.px, self.pz)
        return 1.0 if ahead > 2.0 and abs(right) < 5.0 else FB.LOCK_ROAD

    # -- the lamps ----------------------------------------------------------------
    def _lamp_targets(self):
        if self.phase != "barrier":
            return []
        return [(i, (x, y - 0.36, z - 0.1), 0.62) for i, ((x, y, z), on) in enumerate(zip(S.FLOODS, self.flood_poles)) if on]

    def _kill_power(self, idx=None):
        if idx is None or not self.flood_poles[idx]:
            return
        self.flood_poles[idx] = False
        x, y, z = S.FLOODS[idx]
        self._snd("spark_pop", self._pan(x, z))
        self.sparks.append((self.t, (x, y - 0.4, z - 0.4)))
        for i in range(3):
            self.sparks.append((self.t + 0.05 * i, (x + 0.3 * (i - 1), y - 0.5 - 0.7 * i, z - 0.5)))
        left = sum(self.flood_poles)
        if left:
            self.toast = (self.t, "%d TO GO" % left)
        else:                                   # three dead lamps on one cable: the box on the bridge gives up
            self.out_at = self.t + 1.15
            self._out_step = 0

    def _blackout(self):
        """Sparks in the junction box, then row after row of road, coming this way."""
        a = self.t - self.out_at
        if -1.0 < a < 0.0 and self.t > getattr(self, "_arc_at", -9.0) + 0.22:
            self._arc_at = self.t
            self.sparks.append((self.t, S.JUNCTION_AT))
            self._snd("elec_arc", self._pan(S.JUNCTION_AT[0], S.JUNCTION_AT[2]))
        while self._out_step < 7 and a >= 0.17 * self._out_step:
            z = 57.0 - 11.0 * self._out_step
            self._snd("breaker_pop", self._pan(-6.0 if self._out_step % 2 else 6.0, z))
            self._out_step += 1
        if a > 1.9:
            self._begin_dark()

    def _begin_dark(self):
        self.phase, self._phase_at = "dark", self.t
        self._save(1)
        self._send_bodi()
        self.brain.search_party()
        self._once("torches", "VASILE", "Torches. Slowly. He knows this road.", 3.0)

    def _send_bodi(self):
        b = self.brain.bodi
        b.update(mode="fetch", fetch=(-2.2, -11.6), goal=None, path=[], cover_t=None)
        if b["state"] == "down":                # he will not be left on the road for this
            b.update(state="up", hp=T.B.BODI_HP * 0.6)

    # -- hooks the brain calls ------------------------------------------------------
    def on_spotted(self, e):
        self.toast = (self.t, "SPOTTED")
        self._snd("pa_squelch")

    def on_near_round(self, end, steel=False):
        near = math.dist(end, (self.px, self.py + 1.0, self.pz))
        if steel:
            self.sparks.append((self.t, end))
            self._snd("hull_hit")
            self.rattle = self.t
        else:
            for i in range(3):
                self.impacts.append((self.t, (end[0] + 0.12 * (i - 1), end[1] + 0.05 * i, end[2]), "dust"))
            self._puff(end, 3, 1.1, 0.7)
            self._snd("impact", False, near)
        self.cam_kick = max(self.cam_kick, clamp(1.5 - near * 0.3, 0.0, 1.3))

    def _puff(self, at, n, speed, size, alpha=120, life=1.1):
        for i in range(n):
            if len(self.smoke_puffs) >= 72:
                return
            a = i * 2.399963 + at[0]
            self.smoke_puffs.append([-0.02 * i, life * (0.8 + 0.1 * (i % 4)), at[0], at[1] + 0.05, at[2], math.cos(a) * speed, 0.55, math.sin(a) * speed,
                                     0.30 * size, 1.25 * size, alpha, "dust", i % 4])

    def _fire(self):
        shot = self.last_flash
        super()._fire()
        if self.last_flash == shot:
            return
        loud = self.weapon == "shotgun"
        self.glow = min(1.5, self.glow + (1.0 if loud else 0.28))
        self.handoff = HANDOFF_S
        self.brain.hear(self.px, self.pz, 45.0 if loud else 15.0)
        o, d = self._aim_ray()
        to = tuple(a - b for a, b in zip((3.75, 7.05, 57.7), o))
        far = sum(a * b for a, b in zip(to, d))
        miss = math.sqrt(max(0.0, sum(c * c for c in to) - far * far)) if far > 0.0 else 9.0
        if miss < 1.6 and self.world.los3d(o, (3.75, 7.05, 57.2)):
            self.brain.head_down(clamp(1.7 - miss, 0.0, 1.0))
            self._puff((3.75 + 0.3 * math.sin(self.t * 40.0), 7.02, 57.9), 2, 0.5, 0.5)

    # -- update ---------------------------------------------------------------------
    def _bed(self):
        cue = {"barrier": "fight", "dark": "fight_dark", "tractor": "fight_drive", "sign": "fight_drive", "stand": "fight_idle"}.get(self.phase, "gantry")
        self._snd("bed", cue)

    def score(self):
        """What the band plays: it stops for the blackout, and for the sign."""
        if self.phase == "barrier" and self.out_at is not None and self.t > self.out_at - 0.4:
            return None
        if self.phase == "sign" and self.sign_t > RIP - 0.5:
            return None
        if self.phase == "clear" and self.t - self._phase_at < 3.0:
            return None
        return {"barrier": "rev_ambush", "dark": "rev_hunted", "tractor": "rev_tractor", "sign": "rev_tractor",
                "stand": "rev_stand"}.get(self.phase, "rev_ladder")

    def update(self, keys=None):
        if not self._active or self.paused:
            return
        dt = clamp(float(getattr(STATE, "dt", 1.0 / 60.0)), 0.0, 0.05)
        if self.phase == "sign":
            self._sign_tick(dt)
            return
        keys = keys if keys is not None else pygame.key.get_pressed()
        want = 0.0
        if not self.dying and self.phase in ("barrier", "dark", "tractor", "stand"):
            if self.t > self._cover_at:
                self._cover_at = self.t + 0.12
                self._cover = self._behind_something()
            still = math.hypot(*self.vel) < 0.9 and not self.aiming and not self.firing and self.t - self.last_fire > 0.45
            held = any(self._down(keys, c) for c in (pygame.K_c, pygame.K_LCTRL))
            want = 1.0 if (held or self._cover and still) and not self.sprint else 0.0
        self.duck_k = clamp(self.duck_k + (6.5 if want > self.duck_k else -7.5) * dt, 0.0, 1.0) if want != self.duck_k else want
        super().update(_Keys(keys, True) if want else keys)
        if not self._active or self.dying:
            return
        self.sniper_locked = self.brain.sniper["lock"] > 0.12
        if STATE.player is not None and STATE.player.hp < 0.3 * self.hp_max():
            self._snd("heartbeat")
        self.handoff = min(HANDOFF_S, self.handoff + dt)
        self.glow = max(0.0, self.glow - dt * 0.55)
        out = self.phase == "barrier" and self.out_at is not None and self.t > self.out_at
        target = LIGHT["dark" if out else self.phase] if self.phase in LIGHT else 0.60      # with the lamps gone the sky is all there is
        self.k += clamp(target - self.k, -dt * 0.08, dt * 0.012)
        if self.phase not in ("climb", "catwalk"):
            self.py = self.world.surface_y(self.px, self.pz)
        self._drive(dt)

    @staticmethod
    def _down(keys, code):
        try:
            return bool(keys[code])
        except Exception:
            return False

    def _behind_something(self):
        me = (self.px, self.pz)
        if self.phase != "stand" and self.brain.sniper["up"] and self.world.low_cover(me, (FB.SCOPE[0], FB.SCOPE[2])):
            return True
        men = sorted((math.hypot(e["x"] - self.px, e["z"] - self.pz), i) for i, e in enumerate(self.brain.enemies) if e["alive"] and e["live"])[:3]
        return any(d > 4.0 and self.world.low_cover(me, (self.brain.enemies[i]["x"], self.brain.enemies[i]["z"])) for d, i in men)

    def _drive(self, dt):
        """The tractor: a walk, while somebody is walking behind it."""
        tr = self.trac
        if self.phase == "tractor":
            right, ahead = self._from_tractor(self.px, self.pz)
            d = math.hypot(right, ahead)
            blocked = abs(right) < 1.9 and 1.8 < ahead < 7.0
            go = d < 7.5 and ahead < 2.8 and tr["s"] < WAY_M and self.t - self._phase_at > 1.6
            want = TRACTOR_V if go and not blocked else 0.0
            tr["v"] += clamp(want - tr["v"], -3.5 * dt, 1.3 * dt)
            if blocked and self.t - tr["horn"] > 2.6:
                tr["horn"] = self.t
                self._snd("horn", 0.40)
            tr["alone"] = 0.0 if go or blocked or tr["s"] >= WAY_M else tr["alone"] + dt
            if tr["alone"] > 5.0:
                tr["alone"] = -9.0
                self.say("BODI", "Get behind the tractor. Walk when I drive.", 2.8)
        else:
            tr["v"] = 0.0
        if tr["v"] > 0.0:
            tr["s"] = min(WAY_M, tr["s"] + tr["v"] * dt)
            tr["odo"] += tr["v"] * dt
            tr["x"], tr["z"], tr["yaw"] = on_way(tr["s"])
            self.world.park(tr["x"], tr["z"], tr["yaw"])
            self.px, self.pz = self.world.move(self.px, self.pz, 0.0, 0.0)
            for e in self.brain.enemies:
                right, ahead = self._from_tractor(e["x"], e["z"])
                if e["alive"] and e["live"] and abs(right) < 1.15 and 1.6 < ahead < 2.7 and tr["v"] > 0.9:
                    self.brain.hurt_enemy(e, 999.0, (tr["x"], tr["z"]))     # it does not brake for the Guard
                    self._snd("hull_hit")
        b = self.brain.bodi
        if b["mode"] == "drive":
            b["x"], _y, b["z"] = self.on_tractor((0.0, 0.0, -0.75))
            b["yaw"] = tr["yaw"]

    # -- the beats --------------------------------------------------------------------
    def _waves(self):
        now, br = self.t, self.brain
        age = now - self._phase_at
        if self.phase == "barrier":
            if age > 0.5:
                self._once("coffee", "VASILE", "You can put the gun down, Biribel. There's coffee.", 3.2)
            if not self.warned and age > WARN_S:
                self.warned = True              # into the concrete a hand from his face: he does not miss by accident
                br._round((self.px + 0.45, 0.80, S.BARRIER_Z - 0.30), False)
                br.sniper["next"] = now + 1.9
            if age > 4.4:
                self._once("lamps", "BODI", "Lights. He can only shoot what he can see.", 3.2)
            if self.out_at is not None:
                self._blackout()
        elif self.phase == "dark":
            if age > 3.4:
                self._once("fetch", "BODI", "I'll get the tractor. Don't let them find you.", 3.0)
            br.front = max(5.0, 21.0 - 1.1 * age)
            self._crank(age)
        elif self.phase == "tractor":
            if age > 0.4:
                self._once("walk", "BODI", "Get behind the tractor. Walk when I drive.", 3.0)
            s = self.trac["s"]
            while br.flanks < len(FB.FLANKS) and s >= FB.FLANKS[br.flanks][0]:
                room = 5 - br.alive_count()     # a crowd round the tractor is a wall, not a fight
                for i, (kind, x, z) in enumerate(FB.FLANKS[br.flanks][1][:max(1, room)]):
                    br.man(kind, x, z, "hunt", delay=0.4 * i, torch=True)
                br.flanks += 1
                if br.flanks == 1:
                    self._once("sides", "BODI", "Ditches, both sides - and the pillars!", 2.8)
            if s > WAY_M - 9.0:
                self._once("bolts", "BODI", "That sign's held up by four bolts. I counted.", 3.2)
            if s >= WAY_M:
                tr = self.trac
                tr["end"] = tr["end"] or now
                close = any(e["alive"] and e["live"] and math.hypot(e["x"] - self.px, e["z"] - self.pz) < 9.0 for e in br.enemies)
                if now - tr["end"] > (7.0 if close else 1.0):
                    self._begin_sign()
        elif self.phase == "stand":
            if not br.pending(1):
                self._road_clear()
        elif self.phase == "catwalk":
            if math.hypot(self.px - S.VASILE_AT[0], self.pz - S.VASILE_AT[2]) < T.VASILE_REACH:
                self.finish("win")

    def _crank(self, age):
        """Bodi reaches the seat; it catches on the fourth try, and everybody hears the first three."""
        b, tr = self.brain.bodi, self.trac
        if tr["crank"] is None:
            if math.hypot(b["x"] - b["fetch"][0], b["z"] - b["fetch"][1]) < 0.8 or age > 13.0:
                b["mode"] = "drive"
                tr["crank"] = self.t
                tr["tries"] = 0
            return
        a = self.t - tr["crank"]
        if tr["tries"] < len(COUGHS) and a > COUGHS[tr["tries"]]:
            tr["tries"] += 1
            self._snd("trac_stall")
            self._puff(self.on_tractor((0.35, 2.2, 1.0)), 4, 0.35, 0.8, 104, 1.8)
            self.brain.hear(self.trac["x"] * 0.5 + self.px * 0.5, 7.5, 60.0)
        if a > CRANK_S:
            tr["on"] = True
            self._snd("trac_rev")
            self.phase, self._phase_at = "tractor", self.t
            self._save(2)
            for e in self.brain.enemies:
                if e["alive"] and e["mode"] == "search":
                    e.update(mode="hunt", path=[], seen_at=self.t)
            self.brain.dazzle()

    def _muster(self):
        """The old Guard, at the only thing left to hold."""
        for e in self.brain.enemies:            # stragglers from the road fall in with them
            if e["alive"]:
                e.update(mode="hunt", x=11.5 if e["slot"] % 2 else -11.8, z=51.5, spawn_at=self.t + 3.0 + e["slot"] % 3, live=False, tele=0.0, left=0, path=[])
        for kind, x, z, delay, mode in FB.STAND:
            self.brain.man(kind, x, z, mode, delay=delay, yaw=_yaw(self.px - x, self.pz - z), next_burst=self.t + 1.6 + delay)

    def _road_clear(self):
        self.phase = "clear"
        self._phase_at = self.t
        self.cp = 3
        self.cp_state = None
        STATE.m8_trap_cp = 3
        self.cp_toast = self.t
        p = STATE.player
        if p is not None:
            p.hp = self.hp_max()
        b = self.brain.bodi
        if b["state"] == "up":
            b["goal"] = T.B.BODI_FOOT
        self._pa("Leave the ladder. Let him come up.", 2.8)
        self.say("BODI", "Road's clear. He's up there.", 2.6)
        self.say("BODI", "This part's yours.", 3.0)
        from .. import flow as _flow
        _flow.on_gantry_reached()

    # -- the sign -----------------------------------------------------------------------
    def _begin_sign(self):
        self.phase, self._phase_at = "sign", self.t
        self.sign_t = 0.0
        self._sign_done = set()
        self.firing = self.aiming = False
        self.ads = self.hurt = 0.0
        self.reloading = 0.0
        self._anim_ctl().cancel_reload()
        self.grenades, self.dropped_mags, self.dmg_marks = [], [], []
        self.px, self.pz, self.yaw = STAND_AT
        self.body_yaw, self.vel, self.pmoving = self.yaw, (0.0, 0.0), False
        self.pitch, self.duck_k, self.py = 4.0, 0.0, 0.0
        self.sniper_locked = False
        self._sign_from = (self.trac["x"], self.trac["z"])

    def _sign_tick(self, dt):
        self.t += dt
        self.sign_t += dt
        self._bed()
        self._snd("update", dt)
        self._update_grenades_and_debris(dt)
        now, tr = self.t, self.trac
        self.tracers, self.flashes = [], []
        self.sparks = [x for x in self.sparks if now - x[0] < 0.45]
        self.impacts = [x for x in self.impacts if now - x[0] < 0.6]
        self.cam_kick *= math.exp(-dt * 6.0)
        self.k += clamp(LIGHT["sign"] - self.k, 0.0, dt * 0.03)
        t = self.sign_t
        back = 2.4 * _ease(clamp((t - PULL) / (RIP - PULL + 0.4), 0.0, 1.0))
        a = math.radians(tr["yaw"])
        tr["x"], tr["z"] = self._sign_from[0] - math.sin(a) * back, self._sign_from[1] - math.cos(a) * back
        if PULL < t < RIP + 0.4:
            tr["odo"] -= dt * 5.5               # the wheels turn a good deal more than the tractor moves
            if int(t * 14.0) != int((t - dt) * 14.0):
                for side in (-0.9, 0.9):
                    self._puff(self.on_tractor((side, 0.1, -1.2)), 1, 0.8, 0.9, 128, 1.0)
        for at, key in ((THROW, "throw"), (CATCH, "catch"), (CREAK, "creak"), (CREAK + 0.8, "bolt"), (PULL, "pull"), (PULL + 0.7, "bolt2"), (RIP, "rip"),
                        (RIP + SWEPT, "swept"), (RIP + 1.30, "land0"), (RIP + 1.55, "land1"), (RIP + 1.75, "land2"), (CALM + 0.7, "calm")):
            if t >= at and key not in self._sign_done:
                self._sign_done.add(key)
                self._sign_cue(key)
        if t >= SIGN_S:
            self._end_sign()

    def _sign_cue(self, key):
        def one(name, vol):
            if self.audio is not None:
                try:
                    self.audio._one(name, vol)
                except Exception:
                    pass
        if key == "throw":
            self._snd("rifle_handle")
        elif key == "catch":
            self._snd("metal", -0.3, 0.6)
            self.sparks.append((self.t, HOOK))
        elif key in ("creak", "pull"):
            one("m8_creak", 0.62)
            if key == "pull":
                self._snd("trac_rev")
                self.say("BODI", "Hold on!", 1.6)
        elif key in ("bolt", "bolt2"):
            self._snd("metal", 0.1, 0.55)
            if key == "bolt2":
                self.sparks.append((self.t, (-5.1, S.CATWALK_Y + 0.08, 58.0)))
        elif key == "rip":
            self._snd("crash", -0.3)
            self._snd("collapse", -0.3)
            one("m8_creak", 0.75)
            for x in (-11.3, -5.1, -1.8, 3.0, 5.7, 10.1):
                self.sparks.append((self.t, (x, S.CATWALK_Y + 0.25, 58.1)))
            self.cam_kick = 1.4
        elif key == "swept":
            self.brain.sniper["up"] = False
            self._snd("body_fall")
        elif key.startswith("land"):
            i = int(key[-1])
            x, _y, z = S.SIGNS_LAY[i][:3]
            self._snd("barrel_boom" if i == 0 else "crash", (-0.3, 0.1, 0.5)[i], 9.0) if i == 0 else self._snd("crash", (0, 0.1, 0.5)[i])
            for off in (-2.8, 0.0, 2.8):
                self._puff((x + off, 0.1, z), 3 if i == 0 else 2, 2.6, 2.5, 150, 2.4)
            self._spawn_debris(x, 0.3, z, count=16 if i == 0 else 8, speed=5.0)
            self.cam_kick = 2.2 if i == 0 else 1.2
        elif key == "calm":
            self._pa("That was a road sign, Bodi.", 2.6)

    def _end_sign(self):
        """Down on the road again, and the ones who are left know there is nothing behind them."""
        self.sign_t = None
        self._sign_from = None
        self.brain.sniper["up"] = False
        self.world.drop_signs()
        self.world.park(self.trac["x"], self.trac["z"], self.trac["yaw"])
        x, _y, z = self.on_tractor((-1.9, 0.0, -0.6))
        b = self.brain.bodi
        b.update(mode="fight", state="up", hp=T.B.BODI_HP, x=x, z=z, yaw=10.0, goal=None, path=[], replan=0.0)
        self.phase, self._phase_at = "stand", self.t
        self.handoff = HANDOFF_S
        self._save(4)
        self._muster()

    def handle_event(self, event):
        if self._active and not self.paused and self.phase == "sign":
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_e) and self.sign_t > 0.6:
                tr = self.trac
                a = math.radians(tr["yaw"])
                tr["x"], tr["z"] = self._sign_from[0] - math.sin(a) * 2.4, self._sign_from[1] - math.cos(a) * 2.4
                self.smoke_puffs, self.debris = [], []
                self._end_sign()
            return
        super().handle_event(event)

    # -- guidance -----------------------------------------------------------------------
    def objective_point(self):
        b = self.brain.bodi
        if b["state"] != "down" and self.phase == "tractor":
            x, _y, z = self.on_tractor((0.0, 0.0, -2.9))
            return x, z
        return super().objective_point()

    def objective_text(self):
        if self.brain.bodi["state"] != "down":
            n = sum(self.flood_poles)
            text = {"barrier": "Shoot out the floodlights (%d left)" % n if n else "Stay down",
                    "dark": "Stay out of the torches - Bodi is getting the tractor",
                    "stand": "Break the old Guard at the ladder"}.get(self.phase)
            if text:
                return text, None
            if self.phase == "tractor":
                x, z = self.objective_point()
                d = math.hypot(x - self.px, z - self.pz)
                return "Walk behind the tractor", d if d > 3.0 else None
        return super().objective_text()

    def draw_minimap(self, surface):
        """The road, north up: a strip, because that is what it is."""
        w, h, z0, z1 = 78, 192, -16.0, 66.0
        k = h / (z1 - z0)
        ox, oy = WIDTH - w - 28, 28
        at = lambda x, z: (int(ox + w / 2 + x * k), int(oy + h - (clamp(z, z0, z1) - z0) * k))
        base = self._meshes.get(("map", self.world.signs_down))
        if base is None:
            base = pygame.Surface((w, h), pygame.SRCALPHA)
            base.fill((8, 12, 18, 196))
            base.fill((34, 36, 40, 220), (int(w / 2 - 14 * k), 0, int(28 * k), h))
            for b in self.world.boxes + [f for _m, f in self.world.solid]:
                if b[3] > z0 and b[1] < z1 and b[0] < 16.0 and b[2] > -16.0:
                    p, q = at(b[0], min(b[3], z1)), at(b[2], max(b[1], z0))
                    base.fill((96, 100, 108) if b[4] > 1.6 else (74, 74, 70), (p[0] - ox, p[1] - oy, max(1, q[0] - p[0]), max(1, q[1] - p[1])))
            y = at(0, S.CATWALK_Z)[1] - oy
            pygame.draw.line(base, (126, 132, 142), (int(w / 2 - 13 * k), y), (int(w / 2 + 9.6 * k), y), 2)
            pygame.draw.rect(base, (110, 118, 132), base.get_rect(), 1)
            self._meshes["map", self.world.signs_down] = base
        surface.blit(base, (ox, oy))
        for (x, _y, z), on in zip(S.FLOODS, self.flood_poles):
            if on:
                pygame.draw.circle(surface, (255, 224, 150), at(x, z), 2)
        for e in self.brain.enemies:
            if e["alive"] and e["live"] and (e["torch"] or self.t - e["aim"] < 2.5 or self.t - e["hit_t"] < 2.0):
                pygame.draw.circle(surface, (224, 70, 58), at(e["x"], e["z"]), 2)
        if self.brain.sniper["up"]:
            pygame.draw.circle(surface, (255, 62, 48), at(FB.SCOPE[0], 58.4), 3)
        p = at(self.trac["x"], self.trac["z"])
        pygame.draw.rect(surface, (74, 142, 80), (p[0] - 2, p[1] - 4, 5, 9))
        b = self.brain.bodi
        pygame.draw.circle(surface, HUD.SPEAKER["BODI"], at(b["x"], b["z"]), 2)
        x, z = self.objective_point()
        if x is not None:
            p = at(x, z)
            pygame.draw.rect(surface, HUD.U.OBJECTIVE_COL, (p[0] - 2, p[1] - 2, 5, 5))
        p, a = at(self.px, self.pz), math.radians(self.yaw)
        fx, fz = math.sin(a), math.cos(a)
        pygame.draw.polygon(surface, (240, 240, 232), [(p[0] + fx * 7, p[1] - fz * 7), (p[0] - fz * 3.5 - fx * 3, p[1] - fx * 3.5 + fz * 3),
                                                       (p[0] + fz * 3.5 - fx * 3, p[1] + fx * 3.5 + fz * 3)])

    # -- camera ---------------------------------------------------------------------------
    def camera(self):
        eye, tgt, fov, dist = super().camera()
        if self._fp_active() and self.duck_k > 0.0:
            low = 0.42 * _ease(self.duck_k) * (1.0 - self.ads)
            return (eye[0], eye[1] - low, eye[2]), (tgt[0], tgt[1] - low, tgt[2]), fov, dist
        if self.handoff < HANDOFF_S and not self.dying:
            u = _ease(self.handoff / HANDOFF_S)     # out of the film's last frame, over his shoulder
            d = tuple(b - a for a, b in zip(I.PLAY_EYE, I.PLAY_TGT))
            n = math.sqrt(sum(c * c for c in d))
            film = tuple(a + c * 10.0 / n for a, c in zip(I.PLAY_EYE, d))
            eye, tgt = F.mix(I.PLAY_EYE, eye, u), F.mix(film, tgt, u)
            fov = I.PLAY_FOV + (fov - I.PLAY_FOV) * u
        return eye, tgt, fov, dist

    # -- light ------------------------------------------------------------------------------
    def _lights(self):
        out = super()._lights()
        for (x, z), on in zip(((-9.0, 44.0), (-2.0, 34.0), (7.0, 44.0)), self.flood_poles):
            if on:
                out.append(I._pt((x, 5.6, z), (255, 224, 170), 2.9, 26.0))
        n = sum(self.flood_poles)
        if n:
            out.append(I._pt((self.px + 1.7, 2.9, self.pz + 0.5), (255, 226, 176), 0.55 * n, 4.2))
        for t0, p in self.sparks[-3:]:
            a = self.t - t0
            if 0.0 <= a < 0.30:
                out.append(I._pt(p, (190, 214, 255), 3.0 * (1.0 - a / 0.30), 11.0))
        if self.phase in ("dark", "tractor", "sign", "stand"):
            for e in self.brain.enemies:
                if e["alive"] and e["live"] and e["torch"]:
                    o, d = self._torch(e)
                    near = min(math.hypot(o[0] - x, o[2] - z) for x, z in ((self.px, self.pz), (self.trac["x"], self.trac["z"])))
                    out.append(dict(pos=o, color=(226, 236, 255), intensity=clamp(0.5 * near, 0.9, 7.0), range=27.0, kind="spot", dir=d, cone=math.cos(math.radians(15.0))))
        if self.trac["on"]:
            a = math.radians(self.trac["yaw"])
            out.append(dict(pos=self.on_tractor((0.0, 1.25, 2.15)), color=(255, 220, 158), intensity=1.7, range=34.0, kind="spot",
                            dir=(math.sin(a) * 0.995, -0.10, math.cos(a) * 0.995), cone=math.cos(math.radians(27.0))))
            out.append(I._pt(self.on_tractor((0.0, 2.6, -2.6)), (150, 172, 224), 0.55, 6.5))
        if self.phase in ("clear", "climb", "catwalk"):
            out.append(I._pt((3.4, S.CATWALK_Y + 1.6, 55.9), (255, 196, 138), 0.9, 5.5))
        return out

    def _torch(self, e):
        a = math.radians(self.brain.torch_yaw(e) if e["mode"] == "search" else e["yaw"])
        dip = -0.17 if e["mode"] == "search" else -0.05
        f = (math.sin(a), math.cos(a))
        n = math.sqrt(1.0 + dip * dip)
        return (e["x"] + f[0] * 0.62, e["y"] + 1.34 - 0.5 * e["duck_k"], e["z"] + f[1] * 0.62), (f[0] / n, dip / n, f[1] / n)

    # -- draw ---------------------------------------------------------------------------------
    def _size(self):
        return ((560, 392), (640, 448), (WIDTH, HEIGHT))[self.detail]

    def draw(self, surface):
        if not self._active:
            return
        self._ensure_meshes()
        if self.phase == "sign":
            self._draw_sign(surface)
            return
        tm = self.t * 1000.0
        eye, tgt, fov, _dist = self.camera()
        fp = self._fp_active()
        roll = self._fpv_ctl().camera_offsets()[3] if fp else 0.0
        lights = self._lights()
        r = S.frame(eye, tgt, fov, k=self.k, floods=tuple(self.flood_poles), signs=not self.world.signs_down, lights=lights, t=int(tm),
                    size=self._size(), roll=roll, power=self.power)
        if self.phase != "barrier":
            r.volumetrics = 0.07                # a dozen torches in full haze is a white wall
        del _w.LAST[:]
        vm = None
        if fp:
            swapping = self.swapping > 0.0
            u = clamp((self._swap_dur - self.swapping) / max(0.01, self._swap_dur), 0.0, 1.0) if swapping else 1.0
            gun = self._swap_from if swapping and u < 0.5 else self.weapon
            vm = self._fpv_ctl().compute_frame(eye, *_fpv.camera_basis(eye, tgt), self._fp_arms(), "shotgun" if gun == "shotgun" else "os12", ads=self.ads)
            self._muzzle, self._flash_basis = vm["muzzle_world"], None
        for (x, y, z), on in zip(S.FLOODS, self.flood_poles):
            if on:
                r.add_sprite((x, y - 0.4, z - 0.6), I._glare((255, 220, 164), 3.2, tm, 0.174, 84), layer=_fx.FX_LAYER)
        self._draw_loose(r, tm)
        self._draw_tractor(r, tm)
        b = self.brain.bodi
        if b["mode"] != "drive" and math.hypot(b["x"] - eye[0], b["z"] - eye[2]) > 1.1:      # never his head in the lens
            self._draw_bodi(r, tm)
        if vm is None:
            self._draw_player(r, tm)
        self._draw_vasile(r, tm)
        self._draw_bridge(r, tm)
        self._draw_enemies(r, tm)
        keep = r.wetness, r.height_fog, r.light_cap
        self._draw_blasts(r, tm)
        r.wetness, r.height_fog, r.light_cap = keep
        self._draw_fx(r, tm)
        age = self.t - self.last_flash
        if self._flash_basis is not None and 0.0 <= age < (T.FLASH_S if self.weapon == "shotgun" else T.FLASH_S_SUPP):
            T.handheld_flash(r, tm, *self._flash_basis, age, self.flash_seed, self.weapon)
        self.grenade_markers = [(self._project(r, g["pos"]), math.hypot(g["pos"][0] - self.px, g["pos"][2] - self.pz),
                                 clamp(1.0 - (self.t - g["t0"]) / g["fuse"], 0.0, 1.0)) for g in self.grenades]
        x, z = self.objective_point()
        self.marker_screen = self._project(r, (x, S.CATWALK_Y + 1.6 if self.phase == "catwalk" else 1.6, z)) if x is not None else None
        overlay = (lambda rr: _fpv.draw_overlay(rr, vm, tm, scene_lights=lights, ambient_tint=(0.70, 0.72, 0.90))) if vm is not None else None
        S.present(r, surface, overlay_fn=overlay)
        S.vignette(surface)
        if self.handoff >= 0.45:                # the film's last frame has no HUD on it
            HUD.draw(surface, self)

    def _draw_tractor(self, r, tm):
        tr = self.trac
        shake = (0.008 * math.sin(tm * 0.071) + 0.005 * math.sin(tm * 0.113)) if tr["on"] else 0.0
        at = (tr["x"], shake, tr["z"])
        put = lambda p: CS._xf(p, at, tr["yaw"], 0.0, 0.0)
        CS.put_wheeled(r, "tractor", at, tr["yaw"], 0.0, tr["odo"], 0.0)
        turn = rot_y(tr["yaw"])
        I._put(r, "wear", I._fender_wear, put(I.FENDER), turn)
        hop = math.exp(-(self.t - self.rattle) * 7.0) if self.t - self.rattle < 1.0 else 0.0
        for i in range(0 if self.phase in ("climb", "catwalk") else 3):       # they have come this far on a mudguard; now they are in his pocket
            up = 0.012 * hop * abs(math.sin(tm * 0.05 + i))
            I._put(r, ("shell", i), lambda i=i: P.shell(I.NAMES[i]), put((I.FENDER[0] + 0.052 * i, I.FENDER[1] + up, I.FENDER[2])), turn, bias=-1.0)
        if tr["on"]:
            for d in (-0.52, 0.52):
                r.add_sprite(put((d, 1.16, 2.0)), _fx.glow((255, 224, 160), 0.62, int(tm), core=(255, 250, 230), intensity=1.3, max_px=46), layer=_fx.FX_LAYER)
            F._searchlight_beam(r, put((0.0, 1.2, 2.3)), put((0.0, 0.5, 14.0)), (255, 218, 156), tm, steps=5, rad0=0.35, rad1=2.0, intensity=0.13)
        if self.brain.bodi["mode"] == "drive" and self.sign_t is None:
            busy = tr["crank"] is not None and not tr["on"]
            lean = 14.0 * abs(math.sin(self.t * 5.0)) if busy else 0.0
            down = 22.0 if self.t - self.brain.sniper["fired"] < 1.4 else 0.0        # he drives with his chin on the wheel
            _w.actor(r, F.BODI, dict(I._SEAT, spine=8 + lean + down, head_p=4 - down * 0.4), put((0.0, 0.88, -0.75)), tr["yaw"], int(tm), seed=61,
                     amp=0.25, mouth=0.0, expression="neutral")

    def _draw_bridge(self, r, tm):
        """The prone one, his red line, and the crate with two cups on it."""
        g = self.brain.sniper
        if g["up"]:
            want = _yaw(g["aim"][0] - S.NEST_AT[0], g["aim"][2] - S.NEST_AT[2])
            j = I._sniper(r, tm, 180.0 + clamp(R._wrap(want - 180.0), -30.0, 30.0))
            if g["lock"] > 0.02 and self.t - g["fired"] > 0.25:
                wob = (1.0 - g["lock"]) * 0.5
                aim = tuple(a + wob * w for a, w in zip(g["aim"], (math.sin(self.t * 7.0), 0.4 * math.cos(self.t * 5.6), 0.0)))
                o = j["muzzle"]
                d = tuple(b - a for a, b in zip(o, aim))
                n = math.sqrt(sum(c * c for c in d))
                way = tuple(c / n for c in d)
                past = self.world.ray_hit(FB.SCOPE, way, 110.0)
                n = min(n, past) if g["lock"] > 0.8 else past          # wide of him it runs on to the road
                hot = g["lock"] > 0.72
                pulse = 0.72 + 0.28 * math.sin(self.t * (30.0 if hot else 11.0))
                end = tuple(a + c * n for a, c in zip(o, way))
                _ribbon(r, o, end, (255, int(120 * pulse), int(105 * pulse)) if hot else (208, 44, 38), 0.0013 if hot else 0.0009)
                r.add_sprite(o, I._glare((255, 96, 80), 0.5, tm, 0.7 + 0.8 * g["lock"], 26), layer=_fx.FX_LAYER)
        elif self.sign_t is None and self.pz > 40.0:
            r.add_humanoid(I._sniper_hum(), dict(POSES["dead_front"]), REST, 150.0, rifle_on=False)
        cam = getattr(r, "cam", (0.0, 0.0, 0.0))
        if math.dist(cam, (I.CRATE[0], S.CATWALK_Y, I.CRATE[1])) < 16.0:
            if self.phase in ("climb", "catwalk"):       # poured, and on the rail between them
                B.crate(r)
                B.rail_things(r, tm)
                return
            top, (x, z) = S.CATWALK_Y + 0.46, I.CRATE
            I._put(r, "crate", lambda: S._asset("ammo_crate"), (x, S.CATWALK_Y, z), rot_y(94.0))
            I._put(r, ("cupB", 12), lambda: P.cup("BIRIBEL", 1.0), (x - 0.02, top, z - 0.13), rot_y(88.0))
            I._put(r, "flask", lambda: P.thermos(cap=False), (x + 0.10, top, z + 0.14))
            B.radio(r, (x - 0.13, top, z + 0.05))
            I._steam(r, (x - 0.02, top + 0.09, z - 0.13), tm, 41)

    def _watching(self):
        """Vasile's place: his spot at the rail, then the end of the deck where they will talk."""
        if self.phase in ("climb", "catwalk"):
            return S.VASILE_AT
        u = _ease(clamp((self.t - self._phase_at - 1.5) / 2.0, 0.0, 1.0)) if self.phase == "clear" else 0.0
        return F.mix(I.WATCH_AT, S.VASILE_AT, u)

    def _draw_vasile(self, r, tm):
        at = self._watching()
        hum = _w.hum("vasile")
        poses = self._meshes.get("sip")
        if poses is None:
            x, y, z = I.WATCH_AT
            base = dict(POSES["stand"], spine=1)
            poses = self._meshes["sip"] = tuple(
                solve_arm_safe(hum, dict(base, head_p=p), I.WATCH_AT, 180.0, "l", h, margin=0.0)
                for p, h in ((7, (x + 0.26, y + 1.16, z - 0.34)), (-2, (x + 0.03, y + 1.60, z - 0.27))))
        met = self.phase in ("climb", "catwalk")
        t = (self.sign_t - CALM) if self.phase == "sign" else (self.t - 5.0) % 11.0      # a sip every eleven seconds, whatever happens
        sip = _ease(clamp((t - 0.6) / 0.6, 0.0, 1.0)) * (1.0 - _ease(clamp((t - 2.0) / 0.6, 0.0, 1.0))) if not met else 0.0
        pose = dict(POSES["stand"]) if met else blend(poses[0], poses[1], sip)
        j = _w.actor(r, "vasile", pose, at, self.vasile_yaw, int(tm), seed=71, amp=0.12, rifle_on=False, mouth=0.0, shadow=(2, -0.30))
        if not met and j:
            h = j["lhand"]
            I._put(r, ("cup", 12), lambda: P.cup("", 1.0), (h[0], h[1] - 0.02, h[2] - 0.07), rot_x(34.0 * sip))

    def _player_pose(self):
        pose = super()._player_pose()
        k = _ease(self.duck_k)
        if k > 0.0:                             # right down behind it, gun and all
            low = POSES["crouch"]
            pose.update({q: pose.get(q, 0.0) + (low.get(q, 0.0) - pose.get(q, 0.0)) * k for q in ("lhip_p", "lkn", "lank", "rhip_p", "rkn", "rank", "spine")})
            pose["head_p"] = pose.get("head_p", 0.0) + (low.get("head_p", 0.0) - pose.get("head_p", 0.0)) * k
        return pose

    def _guard_pose(self, e):
        if e["mode"] == "search":               # the light goes where the gun goes
            lit = blend(POSES["stand"], "aim", 0.85)
            if e["moving"]:
                pose = super()._guard_pose(dict(e, kind="rifle", aim=self.t))
            else:
                pose = lit
            return dict(pose, twist=pose.get("twist", 0.0) + e["sweep"] * 0.8, head_y=pose.get("head_y", 0.0) + e["sweep"] * 0.2)
        if self.t < e["dazzled"]:               # an arm across the eyes
            return dict(POSES["stand"], spine=-6, head_p=14, head_y=16, lsh_p=128, lsh_r=-20, lel=104, rsh_p=16, rel=30)
        pose = super()._guard_pose(e)
        k = e["duck_k"]
        if k > 0.0:
            low = dict(pose, **{q: POSES["crouch"][q] for q in ("spine", "lhip_p", "lkn", "rhip_p", "rkn")})
            pose = blend(pose, low, _ease(k))
        return pose

    def _draw_enemies(self, r, tm):
        self._ground = True                     # their floor is the road, whatever the player stands on
        super()._draw_enemies(r, tm)
        self._ground = False
        cam = getattr(r, "cam", (0.0, 0.0, 0.0))
        for e in self.brain.enemies:
            if not (e["alive"] and e["live"] and e["torch"]):
                continue
            o, d = self._torch(e)
            to = tuple(a - b for a, b in zip(cam, o))
            n = math.sqrt(sum(c * c for c in to)) or 1.0
            facing = sum(a * b for a, b in zip(to, d)) / n
            far = min(9.0, self.world.ray_hit(o, d, 9.0))
            side = 1.0 - max(0.0, facing) ** 4  # a beam is seen from the side; down its axis there is only the lamp
            if side > 0.15:
                F._searchlight_beam(r, o, tuple(a + c * far for a, c in zip(o, d)), (206, 222, 255), tm, steps=5, rad0=0.12, rad1=1.05, intensity=0.24 * side)
            if facing > 0.80:                   # it is pointing at us
                r.add_sprite(o, I._glare((222, 234, 255), 1.0, tm, 1.5 * (facing - 0.80) / 0.20, 64), layer=_fx.FX_LAYER)

    # -- the film of the sign ------------------------------------------------------------------
    def _sign_eye(self, t):
        """eye, target, fov of the moment."""
        tr = self.trac
        if t < CREAK:                           # behind the wheel of the tractor, looking up at a very big sign
            u = _ease(t / CREAK)
            return F.mix((-3.9, 1.55, 38.6), (-4.2, 1.35, 39.3), u), F.mix((tr["x"] + 0.3, 2.7, tr["z"] + 1.0), (-5.9, 5.0, 54.0), u), 50.0
        if t < PULL:                            # up there, somebody hears a bolt
            u = (t - CREAK) / (PULL - CREAK)
            return F.mix((2.15, 7.42, 56.72), (2.30, 7.36, 56.80), u), (3.85, 6.92, 57.75), 52.0
        if t < RIP - 0.25:                      # wheels, chain, prayer
            u = (t - PULL) / (RIP - PULL)
            return F.mix((-1.3, 0.62, 41.2), (-1.0, 0.72, 40.9), u), F.mix((tr["x"] + 0.7, 1.5, tr["z"] + 0.8), (tr["x"] + 0.5, 2.4, tr["z"] + 1.4), u), 60.0
        if t < CALM:                            # the whole bridge
            u = _ease((t - RIP + 0.25) / (CALM - RIP + 0.25))
            return F.mix((0.9, 1.35, 37.4), (0.6, 1.20, 38.6), u), F.mix((-0.9, 7.0, 57.5), (-0.3, 4.6, 57.0), u), 56.0
        u = (t - CALM) / (SIGN_S - CALM)        # and one man, with his coffee
        return F.mix((2.9, 7.75, 53.3), (3.1, 7.80, 53.9), u), (4.30, S.CATWALK_Y + 1.36, 57.0), 40.0

    def _sign_pose(self, i, t):
        """Where sign ``i`` is ``t`` seconds into the film: hanging, leaning on its bolts, falling, down."""
        x = S.SIGNS[i][0]
        y, z = S.SIGNS_AT
        lx, ly, lz, lyaw, tip, tilt = S.SIGNS_LAY[i]
        a = clamp((t - RIP - (0.0, 0.10, 0.34)[i]) / (1.30, 1.45, 1.41)[i], 0.0, 1.0)
        lean = 6.0 * _ease(clamp((t - PULL - 0.3) / (RIP - PULL - 0.3), 0.0, 1.0)) * (1.0, 0.45, 0.25)[i]
        lean += 0.7 * math.sin(t * 31.0 + i) * (1.0 if PULL + 0.3 < t < RIP else 0.0)
        south = -1.0 if i == 0 else 1.0
        fall = a * a
        turn = m_mul(rot_y(lyaw * a), m_mul(rot_x(lean * south * -1.0 * (1.0 - a) + tip * a ** 1.25), rot_z(tilt * a + 9.0 * math.sin(a * math.pi) * south)))
        jolt = 0.05 * math.sin((t - RIP) * 40.0) * math.exp(-(t - RIP - 1.4) * 9.0) if a >= 1.0 else 0.0
        return (x + (lx - x) * a, y + (ly - y) * fall + jolt, z + (lz - z) * a ** 1.15 + south * lean * 0.018 * (1.0 - a)), turn

    def _draw_sign(self, surface):
        t, tm = self.sign_t, self.t * 1000.0
        eye, tgt, fov = self._sign_eye(t)
        shake, roll = F._handheld(tm, amp=0.012 + 0.05 * self.cam_kick, roll_amp=0.2 + 0.5 * self.cam_kick, seed=12)
        tr = self.trac
        near = I._pt((1.6, S.CATWALK_Y + 2.2, 54.6), (176, 194, 236), 1.0, 7.0) if CREAK <= t < PULL else \
            I._pt((2.4, S.CATWALK_Y + 1.9, 54.4), (255, 190, 132), 1.3, 6.5) if t >= CALM else \
            I._pt((tr["x"] + 2.6, 3.4, tr["z"] - 1.8), (170, 188, 232), 1.0, 9.0) if t < RIP - 0.25 else \
            I._pt((3.4, S.CATWALK_Y + 0.6, 55.2), (196, 208, 240), 1.6, 9.0)
        a = t - RIP - SWEPT
        if 0.0 <= a < 1.2:                      # somebody has to see him go
            x, y, z = self._sniper_falls(a)
            near = I._pt((x, y + 0.8, z - 1.8), (214, 222, 246), 2.4, 6.0)
        lights = [e for e in self._lights()] + [near, I._pt((tr["x"] + 1.4, 2.2, tr["z"] + 3.2), (255, 206, 140), 0.8, 6.0)]
        flying = t >= PULL + 0.3
        band = (WIDTH, SCENE_BOT - SCENE_TOP)
        r = S.frame(tuple(a + b for a, b in zip(eye, shake)), tgt, fov, k=self.k, floods=False, signs=None if flying else True, lights=lights,
                    t=int(tm), size=band if self.detail == 2 else (640, int(640 * band[1] / band[0])), roll=roll, power=self.power)
        del _w.LAST[:]
        if flying:
            for i in range(3):
                at, turn = self._sign_pose(i, t)
                I._put(r, ("bigsign", i), lambda i=i: _sign_mesh(i), at, turn)
        self._draw_loose(r, tm)
        self._draw_tractor(r, tm)
        self._draw_player(r, tm)
        self._draw_vasile(r, tm)
        self._hook_and_chain(r, t, tm)
        self._swept(r, t, tm)
        a = t - CREAK - 0.8
        if 0.0 <= a and t < PULL:               # one of the four, hopping along the deck past his nose
            hop = sum(h * math.sin(math.pi * clamp((a - t0) / n, 0.0, 1.0)) for t0, n, h in ((0.0, 0.42, 0.30), (0.42, 0.26, 0.10), (0.68, 0.16, 0.03)))
            u = 1.0 - (1.0 - clamp(a / 0.95, 0.0, 1.0)) ** 2
            I._put(r, "bolt", lambda: P.bar((0, 0, -0.055), (0, 0, 0.055), 0.026, col=P.T("steel", (172, 174, 178))).add(P.box(0.052, 0.052, 0.024, P.HAZ_Y, center=(0, 0, 0.06))),
                   (3.05 - 0.12 * u, S.CATWALK_Y + 0.045 + hop, 57.95 - 0.70 * u), m_mul(rot_y(900.0 * u), rot_x(700.0 * u * (1.0 - u))))
        self._draw_fx(r, tm)
        S.present(r, surface.subsurface((0, SCENE_TOP) + band))
        S.vignette(surface)
        surface.fill((0, 0, 0), (0, 0, WIDTH, SCENE_TOP))
        surface.fill((0, 0, 0), (0, SCENE_BOT, WIDTH, HEIGHT - SCENE_BOT))
        HUD.callouts(surface, self)

    def _hook_and_chain(self, r, t, tm):
        """Bodi on his feet, one good throw, and thirty links of chain."""
        tr = self.trac
        stand = self.on_tractor((0.0, 0.62, -0.85))
        wind = _ease(clamp(t / 0.55, 0.0, 1.0)) * (1.0 - _ease(clamp((t - THROW + 0.12) / 0.2, 0.0, 1.0)))
        thrown = _ease(clamp((t - THROW + 0.12) / 0.2, 0.0, 1.0)) * (1.0 - _ease(clamp((t - CATCH - 0.3) / 0.5, 0.0, 1.0)))
        if t < CREAK:
            pose = dict(POSES["stand"], spine=2 - 12 * wind + 16 * thrown, twist=-18 * wind + 22 * thrown, rsh_p=20 + 175 * wind + 120 * thrown,
                        rsh_r=14, rel=24 + 50 * wind, lsh_p=28 + 40 * wind, lsh_r=12, lel=36, head_p=-16)
            j = _w.actor(r, F.BODI, pose, stand, tr["yaw"] - 6.0, int(tm), seed=61, amp=0.15, expression="stern", mouth=0.0)
        else:
            gas = _ease(clamp((t - PULL) / 0.3, 0.0, 1.0))
            pose = dict(I._SEAT, spine=6 - 14 * gas, head_y=-150 * gas * 0.35, head_p=-8 * gas)
            j = _w.actor(r, F.BODI, pose, self.on_tractor((0.0, 0.88, -0.75)), tr["yaw"], int(tm), seed=61, amp=0.25, expression="angry" if gas else "stern",
                         mouth=F._talk(t * 1000.0, PULL * 1000.0, 700))
        hitch = self.on_tractor((0.0, 0.72, 2.25))
        if t < RIP + 1.4:
            hand = j["rhand"] if j else stand
            u = clamp((t - THROW) / (CATCH - THROW), 0.0, 1.0)
            if t < THROW:
                hook = tuple(a + b for a, b in zip(hand, (0.0, -0.10, 0.0)))
            elif t < PULL + 0.3:
                hook = F.mix(hand, HOOK, u)
                hook = (hook[0], hook[1] + 2.2 * math.sin(math.pi * u) * (1.0 - 0.35 * u), hook[2])
            else:                               # it rides on the bottom edge of the sign now
                at, m = self._sign_pose(0, t)
                p = (HOOK[0] - S.SIGNS[0][0], HOOK[1] - S.SIGNS_AT[0], HOOK[2] - S.SIGNS_AT[1])
                hook = tuple(at[i] + sum(m[i * 3 + c] * p[c] for c in range(3)) for i in range(3))
            slack = 1.5 * (1.0 - _ease(clamp((t - PULL) / 0.5, 0.0, 1.0))) + 0.06
            if t >= RIP:
                slack += 1.6 * clamp((t - RIP) / 0.5, 0.0, 1.0)
            links, m = 26, Mesh()
            steel = P.T("steel", (122, 124, 128))
            pts = []
            for i in range(links + 1):
                v = i / links
                p = F.mix(hitch, hook, v)
                pts.append((p[0], max(0.05, p[1] - slack * 4.0 * v * (1.0 - v)), p[2]))
            for i, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
                m.add(P.bar(a, b, 0.055 if i % 2 else 0.030, 0.030 if i % 2 else 0.055, col=steel))
            m.add(P.bar(hook, (hook[0], hook[1] + 0.26, hook[2] + 0.06), 0.07, col=P.HAZ_Y))
            m.add(P.bar((hook[0], hook[1] + 0.26, hook[2] + 0.06), (hook[0], hook[1] + 0.16, hook[2] + 0.22), 0.06, col=P.HAZ_Y))
            _w.add(r, m)

    @staticmethod
    def _sniper_falls(a):
        u = clamp(a / 1.15, 0.0, 1.0)
        x, _y, z = F.mix(S.NEST_AT, REST, u)
        return x, max(REST[1], S.NEST_AT[1] + 3.6 * a - 8.5 * a * a) if u < 1.0 else REST[1], z

    def _swept(self, r, t, tm):
        """The Mission 2 sniper never missed anything on that road.  He should have looked behind him."""
        a = t - RIP - SWEPT
        if a < 0.0:
            I._sniper(r, tm, 180.0, look=58.0 * _ease(clamp((t - CREAK - 0.55) / 0.35, 0.0, 1.0)))
            return
        u = clamp(a / 1.15, 0.0, 1.0)
        x, y, z = self._sniper_falls(a)
        flail = 1.0 - u
        pose = dict(POSES["dead_front"], lsh_p=POSES["dead_front"].get("lsh_p", 0) + 80 * flail * math.sin(a * 17.0),
                    rsh_p=POSES["dead_front"].get("rsh_p", 0) - 80 * flail * math.sin(a * 17.0 + 1.0), lkn=60 * flail, rkn=30 * flail)
        r.add_humanoid(I._sniper_hum(), pose, (x, y, z), 180.0 - 30.0 * u, rifle_on=False)


# -- module contract (as ``trap3d``) ---------------------------------------------
_SCENE = None


def scene():
    global _SCENE
    if _SCENE is None:
        _SCENE = FightScene()
    return _SCENE


def begin():
    scene().warm()                              # once; the intro has normally done it already
    return scene().begin()


def active():
    return _SCENE is not None and _SCENE.active()


def update(keys=None):
    return scene().update(keys)


def draw(surface):
    return scene().draw(surface)


def handle_event(event):
    return scene().handle_event(event)


def set_paused(paused):
    if _SCENE is not None:
        _SCENE.set_paused(paused)


def abort():
    """Drop the scene without finishing (mission restart, quit to menu)."""
    if active():
        _SCENE._active = False
        _SCENE.paused = False
        STATE.m8_trap_active = False
        _SCENE._grab(False)
        _SCENE._snd("stop_loops")


def force_finish(reason="fallback"):
    return _SCENE.finish(reason) if _SCENE is not None else False
