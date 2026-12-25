"""Mission 8 Revenge - who fights Biribel on Route 12, and how.

``trap_brain.Brain`` with this road under it.  A Guard is in one of three moods:
- ``post``: holds the place he was given at the lights, down behind his concrete
  between bursts;
- ``search``: the power is out, he walks with a torch and only sees what it hits;
- ``hunt``: he has him, and fights as ``trap_brain`` always did.

The Mission 2 sniper lies on the bridge the whole time.  He is not one of the
``enemies``: rounds only put his head down, and it takes a road sign to move him.
"""
import math

from missions.m7 import raid_brain as RB

from . import intro3d as I
from . import trap_brain as B

SCOPE = (3.70, 7.10, 56.90)                     # where his rounds leave from
SNIPER_DMG, SNIPER_GAP = 46.0, 2.0
LOCK_S = {3: 1.25, 2: 1.75, 1: 2.40}            # seconds on target, by floodlights still burning
LOCK_TORCH, LOCK_ROAD = 1.6, 1.7                # lit by a torch; seen past the tractor
BLIND_S = 1.05                                  # from a muzzle flash in the dark to his answer
TORCH_R, TORCH_DEG = 20.0, 13.0
LOST_S = 4.5
TOKENS = {"barrier": 3}                        # how many may shoot at once; elsewhere two

_yaw, _clamp = RB._yaw, RB._clamp

# the tractor's metre -> who comes over the edge of the road
FLANKS = (
    (17.0, (("rifle", -12.6, 24.5), ("rifle", 12.8, 25.5))),
    (31.0, (("breacher", 12.6, 33.5), ("rifle", -12.4, 37.6), ("rifle", 5.8, 44.5))),
    (45.0, (("rifle", 12.4, 49.5), ("breacher", -10.4, 53.0))),
)
# the old Guard: they trained with him, and the bridge is all that is left to hold
STAND = (
    ("officer", 4.2, 55.95, 0.0, "post"), ("rifle", -6.6, 55.5, 0.4, "post"), ("rifle", 8.4, 53.0, 1.2, "hunt"),
    ("breacher", 0.4, 60.0, 5.5, "hunt"), ("rifle", 12.4, 58.5, 9.0, "hunt"), ("breacher", -12.6, 57.6, 13.0, "hunt"),
)


class Brain(B.Brain):
    CAMP_PHASES = ("stand",)

    def __init__(self, scene, post):
        super().__init__(scene, post)
        self.bodi["mode"] = "fight"
        self._grenade_cd = scene.t + 7.0        # nobody opens with one
        self.sniper = dict(up=True, lock=0.0, need=1.0, next=scene.t + 4.4, sees=False, fired=-9.0, down=-9.0, aim=(scene.px, 1.2, scene.pz),
                           blind=None, clang=scene.t + 6.0)
        self.heard = None                       # (x, z, when): the last thing worth walking towards
        self.front = 24.0                       # how far down the road the search has come
        self.flanks = 0

    # -- cast -----------------------------------------------------------------
    def man(self, kind, x, z, mode, delay=0.0, yaw=180.0, **kw):
        e = self.add(kind, x, z, [], delay, 1, mode=mode, torch=False, seen=0.0, seen_at=-9.0, lit=False, wp_at=None, wait=0.0,
                     sweep=0.0, hurry=0.0, dazzled=-9.0, duck_k=0.0, covered=False, look=-9.0, stuck=0.0, yaw=yaw)
        e.update(kw)
        return e

    def line_up(self):
        for x, z, yaw in I.GUARDS:
            self.man("rifle", x, z, "post", yaw=float(yaw), live=True, next_burst=self.s.t + 1.4 + self.rng.random() * 2.2)

    def search_party(self):
        """The power is gone.  Whoever is left lights a torch; two more come down off the bridge."""
        men = [e for e in self.enemies if e["alive"]]
        spare = [(-6.4, 34.0), (1.0, 38.0), (8.6, 31.5), (-10.5, 39.0), (6.0, 42.0), (-2.0, 44.5)]
        while len(men) < 6:
            x, z = spare.pop(0)
            men.append(self.man("rifle", x, z, "search", delay=0.5 * len(men)))
        for i, e in enumerate(men):
            e.update(mode="search", tele=0.0, left=0, duck_k=0.0, wait=self.s.t + 0.9 + 0.35 * i, wp_at=None)
            e["torch_at"] = self.s.t + 0.7 + 0.4 * i

    def dazzle(self):
        """The tractor's headlights, after ten minutes of dark: nobody shoots straight into that."""
        for e in self.enemies:
            if e["alive"]:
                e.update(dazzled=self.s.t + 2.6 + 0.3 * (e["slot"] % 4), tele=0.0, left=0)
        self.sniper.update(lock=0.0, blind=None, next=self.s.t + 6.5)      # time to run back to it

    def pending_count(self):
        return 0

    # -- what they know ---------------------------------------------------------
    def hear(self, x, z, reach):
        self.heard = (x, z, self.s.t)
        for e in self.enemies:
            if e["alive"] and e["mode"] == "search" and math.hypot(e["x"] - x, e["z"] - z) < reach:
                e["wp_at"], e["wait"], e["hurry"] = None, min(e["wait"], self.s.t + 0.35), self.s.t + 5.0

    def alert(self, e):
        fresh = e["mode"] != "hunt"
        for o in self.enemies:
            if o["alive"] and o["mode"] == "search" and (o is e or math.hypot(o["x"] - e["x"], o["z"] - e["z"]) < 13.0):
                o.update(mode="hunt", seen_at=self.s.t, seen=1.0, path=[])
        if fresh:
            self.s.on_spotted(e)

    def hurt_enemy(self, e, dmg, src=None, hit_ctx=None):
        dead = super().hurt_enemy(e, dmg, src, hit_ctx)
        if not dead and e["alive"] and e["mode"] == "search":
            self.alert(e)
        return dead

    def torch_yaw(self, e):
        return e["yaw"] + e["sweep"]

    def _spot(self, e, dt):
        """Does this one have him?  Only the torch sees, or an elbow in the ribs."""
        s = self.s
        dx, dz = s.px - e["x"], s.pz - e["z"]
        d = math.hypot(dx, dz)
        e["lit"] = False
        rate = 0.0
        if not s.dying and d < TORCH_R:
            off = abs(RB._wrap(_yaw(dx, dz) - self.torch_yaw(e)))
            low = s.duck_k > 0.5
            if e["torch"] and off < TORCH_DEG and not (low and s.world.low_cover((s.px, s.pz), (e["x"], e["z"]))) \
                    and s.world.los3d((e["x"], 1.40, e["z"]), (s.px, 0.80 if low else 1.35, s.pz)):
                e["lit"] = True
                rate = 2.6 * (1.0 - d / 27.0) * (0.6 if low else 1.0)
            elif d < 2.6 and off < 95.0 or d < 4.5 and s.sprint:
                rate = 1.6
        e["seen"] = _clamp(e["seen"] + (rate if rate else -0.45) * dt, 0.0, 1.0)
        if e["seen"] >= 1.0:
            self.alert(e)

    # -- per frame ----------------------------------------------------------------
    def _nav(self):
        return self.s.world.nav()

    def update(self, dt):
        w = self.s.world
        self._dyn_boxes = [w.tractor.world_box()] if w.tractor is not None else []
        self.busy = sum(1 for e in self.enemies if e["alive"] and (e["tele"] > 0.0 or e["left"] > 0))
        super().update(dt)
        self._sniper(dt, self.s.t)
        self._boots()
        for e in [e for e in self.enemies if not e["alive"]][:-10]:       # the road keeps its last ten
            if math.hypot(e["x"] - self.s.px, e["z"] - self.s.pz) > 14.0:
                self.enemies.remove(e)

    def _boots(self):
        """A step for every 0.8 m a man near him has walked."""
        s = self.s
        for e in self.enemies:
            if not (e["alive"] and e["live"]):
                continue
            x, z = e.get("trod") or (e["x"], e["z"])
            gone = math.hypot(e["x"] - x, e["z"] - z)
            if gone >= 0.8 or "trod" not in e:
                e["trod"] = (e["x"], e["z"])
                d = math.hypot(e["x"] - s.px, e["z"] - s.pz)
                if 0.8 <= gone < 2.0 and d < (18.0 if s.phase == "dark" else 7.0):
                    s._snd("guard_step", s._pan(e["x"], e["z"]), d)

    def _cands(self):
        out = super()._cands()
        return out if self.bodi["mode"] == "fight" else [c for c in out if c[0] == "player"]

    def _enemy(self, e, dt, now):
        if now < e["spawn_at"]:
            e["live"] = False
            return
        e["live"] = True
        e["y"] = self.s.world.surface_y(e["x"], e["z"])
        if now >= e.get("torch_at", 1e9) and not e["torch"]:
            e["torch"] = True
            self.s._snd("safety_click")
        if e["mode"] == "hunt":
            e["duck_k"] = max(0.0, e["duck_k"] - dt * 5.0)
            e["sweep"] *= max(0.0, 1.0 - dt * 6.0)
            if now < e["dazzled"]:
                e["moving"] = False
                return
            if self.busy >= TOKENS.get(self.s.phase, 2) and e["tele"] <= 0.0 and e["left"] == 0:
                e["next_burst"] = max(e["next_burst"], now + 0.35)      # they take turns
            was = e["tele"] > 0.0 or e["left"] > 0
            super()._enemy(e, dt, now)
            self.busy += (e["tele"] > 0.0 or e["left"] > 0) and not was
            if self.s.phase == "dark":
                near = math.hypot(e["x"] - self.s.px, e["z"] - self.s.pz)
                if near < 22.0 and self.s.world.los((e["x"], e["z"]), (self.s.px, self.s.pz)):
                    e["seen_at"] = now
                    e["lit"] = e["torch"] and near < TORCH_R
                elif now - e["seen_at"] > LOST_S:
                    e.update(mode="search", seen=0.35, wp_at=None, tele=0.0, left=0, lit=False)
                    self.heard = (self.s.px, self.s.pz, now)
            return
        e["moving"] = False
        if now - e["hit_t"] < B.FLINCH_S:
            return
        (self._post if e["mode"] == "post" else self._search)(e, dt, now)

    def _post(self, e, dt, now):
        tgt = self._pick(e)
        if tgt is None:
            return
        if now > e["look"]:                     # sight lines are looked up a few times a second, not every frame
            e["look"] = now + 0.15 + 0.05 * (e["slot"] % 3)
            e["los"] = self.s.world.los((e["x"], e["z"]), (tgt[1], tgt[2]))
            e["covered"] = self.s.world.low_cover((e["x"], e["z"]), (tgt[1], tgt[2]))
        if e["los"] or self.s.phase != "stand":
            e["seen_at"] = now
        elif now - max(e["seen_at"], e["spawn_at"]) > 7.0:      # nobody to shoot at from here: he goes and looks
            e["mode"] = "hunt"
        want = _yaw(tgt[1] - e["x"], tgt[2] - e["z"])
        e["yaw"] = RB._yaw_mix(e["yaw"], want, min(1.0, dt * 7.0))
        busy = e["tele"] > 0.0 or e["left"] > 0
        if e["los"] and (busy or self.busy < TOKENS["barrier"]):
            self._fire_ctl(e, tgt, now, B.KINDS[e["kind"]])
        up = busy or now - e["aim"] < 0.8 or not e["covered"]
        e["duck_k"] = _clamp(e["duck_k"] + (-5.5 if up else 3.0) * dt, 0.0, 1.0)

    def _search(self, e, dt, now):
        self._spot(e, dt)
        if e["mode"] != "search":
            return
        slow = now < e["wait"]
        e["sweep"] = (38.0 if slow else 20.0) * math.sin(now * (1.5 if slow else 1.1) + e["slot"] * 1.9)
        if e["seen"] > 0.25:                    # something there: he stops, and the light stops with him
            e["yaw"] = RB._yaw_mix(e["yaw"], _yaw(self.s.px - e["x"], self.s.pz - e["z"]), min(1.0, dt * 3.0))
            e["sweep"] *= 0.35
            return
        if slow:
            return
        if e["wp_at"] is None:
            e["wp_at"] = self._somewhere(e, now)
            e["path"] = []
        x, z = e["wp_at"]
        if math.hypot(x - e["x"], z - e["z"]) < 0.9:
            e["wp_at"], e["wait"] = None, now + 1.2 + 1.4 * self.rng.random()
            return
        self._go(e, x, z, 2.9 if now < e["hurry"] else 1.7, dt, now)
        self._spread(e, dt)

    def _somewhere(self, e, now):
        n, r = self._nav(), self.rng
        fresh = self.heard is not None and now - self.heard[2] < 9.0
        cx, cz = self.heard[:2] if fresh else ((-9.0, -4.0, 1.0, 5.0, 9.5)[e["slot"] % 5], self.front)
        wide = 4.5 if fresh else 5.5
        for _ in range(12):
            x, z = cx + r.uniform(-wide, wide), cz + r.uniform(-wide, wide)
            if abs(x) < 12.8 and self._free(*self._cell(x, z)):
                return x, z
        return r.choice(n["spots"])

    def _shoot(self, e, tgt, now):
        s = self.s
        name, tx, tz, _w, moving, ty = tgt
        k = B.KINDS[e["kind"]]
        d = math.hypot(tx - e["x"], tz - e["z"])
        yaw = math.radians(e["yaw"])
        muzzle = (e["x"] + math.sin(yaw) * 0.55, e["y"] + 1.35, e["z"] + math.cos(yaw) * 0.55)
        p = _clamp(k["acc"] - d * 0.012 - (0.14 if moving else 0.0), 0.12, 0.85)
        if e["mode"] == "post":
            p *= 0.6
        if name == "player" and s.behind_tractor():
            p *= 0.6                            # wheels, axle and a good deal of drawbar
        low = (s.duck_k if name == "player" else self.bodi["duck_k"]) > 0.5
        if s.world.low_cover((tx, tz), (e["x"], e["z"])):
            p *= 0.10 if low else 0.45
        r = self.rng
        if r.random() < p:
            end = (tx, ty, tz)
            self._damage(name, k["dmg"], (e["x"], e["z"]))
        else:
            end = (tx + (r.random() - 0.5) * 2.2, ty + (r.random() - 0.5) * 1.2, tz + (r.random() - 0.5) * 2.2)
            n = math.dist(muzzle, end) or 1.0
            way = tuple((b - a) / n for a, b in zip(muzzle, end))
            far = s.world.ray_hit(muzzle, way, 80.0)
            end = tuple(a + c * far for a, c in zip(muzzle, way))
            if far < 79.0:
                s.impacts.append((now, end, "dust"))
            if name == "player":
                s._snd("whiz", s._pan(e["x"], e["z"]))
        s.tracer(muzzle, end)
        s.flash(muzzle)
        e["aim"] = now

    def spheres(self, e):
        out = super().spheres(e)
        k = e["duck_k"]
        return out if k < 0.05 else [((c[0], e["y"] + (c[1] - e["y"]) * (1.0 - 0.40 * k), c[2]), rad, head) for c, rad, head in out]

    # -- the bridge -----------------------------------------------------------------
    def head_down(self, near):
        """A round into his sandbags: ``near`` 0..1, how close."""
        g = self.sniper
        if g["up"] and near > 0.0:
            g["lock"] *= 1.0 - near
            if near > 0.5:
                g["down"] = self.s.t
                g["next"] = max(g["next"], self.s.t + 1.5)

    def _sniper(self, dt, now):
        g, s = self.sniper, self.s
        g["sees"] = False
        if not g["up"] or s.dying or s.phase not in ("barrier", "dark", "tractor"):
            g["lock"] = 0.0
            return
        chest = (s.px, 0.85 if s.duck_k > 0.55 else 1.28, s.pz)
        need = s.sniper_needs()                 # None: he has no light to see by
        if need is not None:
            covered = s.duck_k > 0.55 and s.world.low_cover((s.px, s.pz), (SCOPE[0], SCOPE[2]))
            g["sees"] = not covered and not s.behind_tractor() and s.world.los3d(SCOPE, chest)
        g["need"] = need or 1.0
        if g["sees"]:
            g["aim"] = chest
            if now >= g["next"]:
                g["lock"] += dt / g["need"] * (0.6 if s.sprint else 1.0)
            if g["lock"] >= 1.0:
                miss = s.sprint and self.rng.random() < 0.6
                self._round(chest if not miss else (chest[0] - s.vel[0] * 0.25, 0.4, chest[2] - s.vel[1] * 0.25), not miss)
        else:
            g["lock"] = max(0.0, g["lock"] - dt * 1.7)
        if s.phase == "dark":
            if g["blind"] is None and s.glow >= 1.0:
                g["blind"] = (now + BLIND_S, s.px, s.pz)
                s.glow = 0.0
            elif g["blind"] is not None and now >= g["blind"][0]:
                _t, x, z = g["blind"]
                g["blind"] = None
                close = math.hypot(s.px - x, s.pz - z) < 0.9
                self._round((x, 1.1, z), close and s.world.los3d(SCOPE, chest) and not (
                    s.duck_k > 0.55 and s.world.low_cover((s.px, s.pz), (SCOPE[0], SCOPE[2]))))
        elif s.phase == "tractor" and not g["sees"] and now >= g["clang"] and s.trac["v"] > 0.2:
            g["clang"] = now + 3.6 + 1.8 * self.rng.random()
            self._round(s.on_tractor((self.rng.uniform(-0.5, 0.5), 1.25, 1.9)), False, steel=True)

    def _round(self, at, hits, steel=False):
        s, g = self.s, self.sniper
        g.update(lock=0.0, fired=s.t, next=s.t + SNIPER_GAP)
        d = tuple(a - b for a, b in zip(at, SCOPE))
        n = math.sqrt(sum(c * c for c in d))
        way = tuple(c / n for c in d)
        if not hits and not steel:
            n = s.world.ray_hit(SCOPE, way, 110.0)
        end = tuple(a + c * n for a, c in zip(SCOPE, way))
        s.tracer(SCOPE, end)
        s.flash(SCOPE, sniper=True)
        if hits:
            s.hurt_player(SNIPER_DMG, (SCOPE[0], SCOPE[2]))
        else:
            s.on_near_round(end, steel)

    # -- Bodi -----------------------------------------------------------------------
    def _bodi_update(self, dt, now):
        b = self.bodi
        if b["mode"] == "drive":
            b.update(moving=False, cover_t=None, duck_k=0.0)
            return
        if b["mode"] == "fetch":
            b["moving"] = False
            b["duck_k"] = max(0.0, b["duck_k"] - dt * B.DUCK_RATE)
            gx, gz = b["fetch"]
            if math.hypot(gx - b["x"], gz - b["z"]) > 0.6:
                if not b["path"]:
                    b["path"] = self._path(b["x"], b["z"], gx, gz) or [(gx, gz)]
                self._follow(b, dt, 3.9)
            return
        super()._bodi_update(dt, now)

    def _plan(self, threats, now):
        if self.s.phase == "barrier":           # he keeps the end of the row he picked
            self.bodi["replan"] = now + 1.0
            self.bodi["covered"] = True
            return
        boxes = self._dyn_boxes
        super()._plan(threats, now)
        self._dyn_boxes = boxes

    def _damage(self, name, dmg, src):
        if name == "bodi":
            dmg *= 0.5                          # he is not what this fight is about
        super()._damage(name, dmg, src)
