"""Mission 8 Revenge - Route 12 as the fight walks, sees and shoots it.

``route12.World`` behind the interface ``trap3d`` and ``trap_brain`` were
written against, plus the one thing on this road that moves: Bodi's tractor,
which is cover for whoever walks behind it.
"""
import math

from engine.collision import BoxWorld, MeshCollider, box_xz_h, slide_capsule
from missions.m7 import raid_world as RW

from . import route12 as S

EYE_Y = 1.32                    # sight lines between two people on the road
HIDE_Y = 0.55                   # what a crouched one keeps behind
LOW_REACH = 1.7                 # how close he has to be to it
NAV_CELL, NAV_Z = 1.0, (-16.0, 66.0)
_DECKS = ((S.DECK_X[0], S.CATWALK_Y - 0.10, S.CATWALK_Z - S.DECK_D / 2, S.DECK_X[1], S.CATWALK_Y, S.CATWALK_Z + S.DECK_D / 2),
          (S.NEST[0], S.CATWALK_Y - 0.10, S.NEST[1], S.NEST[2], S.CATWALK_Y, S.NEST[3]))
_nav = {}


def _block(w, d, h, z=0.0):
    """Collider of an upright ``w`` x ``d`` x ``h`` block, placed by yaw."""
    v = [(sx * w / 2, y, z + sz * d / 2) for y in (0.0, h) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    f = [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)] + [(4, 5, 6, 7)]
    return MeshCollider(v, f)


TRACTOR = _block(2.2, 3.7, 1.95, 0.25)
FALLEN = _block(7.6, 2.6, 0.62)               # the sign that comes down on the road


class World:
    def __init__(self, signs_down=False):
        self.site = S.World()
        self.box_world = self.site.box_world
        self.boxes = self.site.boxes
        self.decks = BoxWorld(_DECKS)
        self.props = []
        self.meshes = []
        self.pig_at = None
        self.tractor = None
        self.solid = [(m, self._foot(m)) for m in self.site.turned]
        self.signs_down = False
        if signs_down:
            self.drop_signs()

    @staticmethod
    def _foot(m):
        b = m.world_box()
        return (b[0], b[2], b[3], b[5], b[4])

    def drop_signs(self):
        """The first sign lies across the road now, and is in everybody's way."""
        x, _y, z, yaw = S.SIGNS_LAY[0][:4]
        m = FALLEN.at(x, 0.0, z, yaw)
        self.solid.append((m, self._foot(m)))
        self.signs_down = True

    def park(self, x, z, yaw):
        self.tractor = TRACTOR.at(x, 0.0, z, yaw)

    @property
    def dyn(self):
        return [self.tractor] if self.tractor is not None else []

    # -- bodies ---------------------------------------------------------------
    def _near(self, x, z, r):
        out = [m for m, b in self.solid if b[0] - r < x < b[2] + r and b[1] - r < z < b[3] + r]
        return out + self.dyn

    def blocked(self, x, z, r=S.BODY_R):
        return bool(self.box_world.capsule_contacts(x, z, r, S.STEP_H, S.BODY_H)
                    or any(m.capsule_contacts(x, z, r, S.STEP_H, S.BODY_H) for m in self._near(x, z, r)))

    def move(self, x, z, dx, dz, r=S.BODY_R, clip=True):
        nx, _y, nz, _hit = slide_capsule(x, 0.0, z, dx, dz, r, S.BODY_H, box_world=self.box_world,
                                         meshes=self._near(x, z, r + 1.0), bounds=self.site.bounds)
        return nx, nz

    def surface_y(self, x, z):
        return self.site.floor(x, z)

    def ragdoll_boxes(self):
        return tuple(box_xz_h(self._foot(m)) for m in self.dyn)

    # -- sight and shot -------------------------------------------------------
    def _cast(self, o, d, dist, dyn=True, skip_low=0.0):
        hit = self.box_world.ray(o, d, dist)
        if hit:
            dist = hit[0]
        hit = self.decks.ray(o, d, dist)
        if hit:
            dist = hit[0]
        ex, ez = o[0] + d[0] * dist, o[2] + d[2] * dist
        for m, b in self.solid:
            if b[4] > skip_low and RW.seg_box(o[0], o[2], ex, ez, b):
                dist = min(dist, m.ray(o, d, dist) or dist)
        if dyn and self.tractor is not None:
            dist = min(dist, self.tractor.ray(o, d, dist) or dist)
        return dist

    def los3d(self, a, b, dyn=True):
        d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        n = math.sqrt(sum(c * c for c in d))
        if n < 1e-3:
            return True
        return self._cast(a, tuple(c / n for c in d), n, dyn) >= n - 0.02

    def los(self, a, b, dyn=True):
        return self.los3d((a[0], EYE_Y, a[1]), (b[0], EYE_Y, b[1]), dyn)

    def ray_hit(self, o, d, limit=75.0, dyn=True):
        if d[1] < -1e-6:
            gy = -o[1] / d[1]
            if 0.0 < gy < limit:
                limit = gy
        return self._cast(o, d, limit, dyn)

    ray_hit_static = ray_hit                    # nothing on this road is ridden, so the tractor stops rounds too

    def low_cover(self, target, shooter):
        """Something waist-high between them, close enough to crouch behind."""
        tx, tz = target
        dx, dz = shooter[0] - tx, shooter[1] - tz
        n = math.hypot(dx, dz)
        if n < 1e-3:
            return False
        return self._cast((tx, HIDE_Y, tz), (dx / n, 0.0, dz / n), LOW_REACH) < min(LOW_REACH, n) - 1e-3

    # -- finding a way --------------------------------------------------------
    def nav(self):
        """Walkable one-metre cells and the ones with cover beside them."""
        n = _nav.get(self.signs_down)
        if n is None:
            parked, self.tractor = self.tractor, None
            x0, z0 = -13.6, NAV_Z[0]
            nx, nz = 27, int((NAV_Z[1] - z0) / NAV_CELL)
            free = [[not self.blocked(x0 + i + 0.5, z0 + j + 0.5, S.BODY_R + 0.10) for j in range(nz)] for i in range(nx)]
            spots = [(x0 + i + 0.5, z0 + j + 0.5) for i in range(nx) for j in range(nz)
                     if free[i][j] and any(0 <= a < nx and 0 <= b < nz and not free[a][b]
                                           for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)))]
            self.tractor = parked
            n = _nav[self.signs_down] = dict(nx=nx, nz=nz, free=free, spots=spots, org=(x0, z0))
        return n
