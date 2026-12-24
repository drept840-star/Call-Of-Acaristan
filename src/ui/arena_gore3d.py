"""3D ragdoll deaths and visceral gore for Multiplayer (ArenaView3D).

Replaces the stiff 32-frame pose lerp with ``cutscenes.death3d.Fall`` over
``engine.collision.BoxWorld`` plus GPU-instanced blood spray, ballistic
clots, aerosol mist, expanding glossy wet floor pools, and exit-vector wall
splatters with animated drips. Bullet entry/exit holes are raycast onto the
exact oriented ``Humanoid`` bone meshes and move with both live players and
tumbling ragdolls. Keeps clean software fallbacks so
``ACARISTAN_RENDERER=software`` stays readable.
"""
import math
import random

from cutscenes.death3d import Fall, track_for
from engine3d.core import m_apply
from engine3d.particles import (
    DKIND_BLOOD,
    PKIND_DEBRIS,
    PKIND_DUST,
    PKIND_SPARK,
    DecalPool,
    ParticlePool,
)
from game import topdown3d as td
from net import protocol as P

MAX_WALL_SPLATTERS = 40
WALL_SPLAT_LIFE = 40.0
WALL_DRIP_GROW_S = 4.2
MAX_BODY_WOUNDS = 18
BODY_SLOTS = frozenset((0, 1, 2, 4, 6, 7, 8, 9, 10, 12, 13, 14, 15))
_ZONE_SLOTS = {
    "head": frozenset((2,)),
    "chest": frozenset((1, 4, 6, 10, 12)),
    "pelvis": frozenset((0, 7, 13, 1)),
    "legs": frozenset((7, 8, 9, 13, 14, 15)),
}
_PART_GEOM_CACHE = {}

_WPN_KIND = {
    P.WPN_SHOTGUN: "shotgun",
    P.WPN_OS12: "rifle",
    P.WPN_K9: "pistol",
    P.WPN_PISTOL: "pistol",
    P.WPN_SUPP_PISTOL: "pistol",
    P.WPN_KG74U: "rifle",
    P.WPN_AKM: "rifle",
    P.WPN_SNIPER: "rifle",
    P.WPN_LMG: "rifle",
    P.WPN_TACTICAL_LMG: "rifle",
    P.WPN_MELEE: "melee",
}


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _unit3(x, y, z, fallback=(0.0, 0.0, 1.0)):
    ln = math.sqrt(x * x + y * y + z * z)
    if ln < 1e-5:
        return fallback
    return (x / ln, y / ln, z / ln)


def _ortho_basis(d):
    """Build two unit vectors perpendicular to unit direction ``d``."""
    ref = (0.0, 1.0, 0.0) if abs(d[1]) < 0.92 else (1.0, 0.0, 0.0)
    rx = ref[1] * d[2] - ref[2] * d[1]
    ry = ref[2] * d[0] - ref[0] * d[2]
    rz = ref[0] * d[1] - ref[1] * d[0]
    r = _unit3(rx, ry, rz, (1.0, 0.0, 0.0))
    ux = d[1] * r[2] - d[2] * r[1]
    uy = d[2] * r[0] - d[0] * r[2]
    uz = d[0] * r[1] - d[1] * r[0]
    return r, (ux, uy, uz)


# ── Exact bone-surface bullet holes (entry + exit) ─────────────────────

def _part_geom(hum, key):
    """Cached (aabb6, tris) for one ``Humanoid._parts[key]`` template."""
    ck = (id(hum), key)
    cached = _PART_GEOM_CACHE.get(ck)
    if cached is not None and cached[0] is hum:
        return cached[1], cached[2]
    verts, faces = hum._parts[key]
    if not verts:
        aabb = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        tris = ()
    else:
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        zs = [v[2] for v in verts]
        aabb = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
        tlist = []
        for f in faces:
            idx = f[0]
            if len(idx) < 3:
                continue
            v0 = verts[idx[0]]
            fverts = tuple(verts[i] for i in idx)
            # Face normal from first non-degenerate triangle
            e1 = (fverts[1][0] - v0[0], fverts[1][1] - v0[1], fverts[1][2] - v0[2])
            e2 = (fverts[2][0] - v0[0], fverts[2][1] - v0[1], fverts[2][2] - v0[2])
            nrm = _unit3(*_cross3(e1, e2), (0.0, 0.0, 1.0))
            for k in range(1, len(idx) - 1):
                tlist.append((v0, verts[idx[k]], verts[idx[k + 1]], nrm, fverts))
        tris = tuple(tlist)
    if len(_PART_GEOM_CACHE) > 256:
        _PART_GEOM_CACHE.pop(next(iter(_PART_GEOM_CACHE)))
    _PART_GEOM_CACHE[ck] = (hum, aabb, tris)
    return aabb, tris


def _ray_aabb_local(o, d, b6):
    tmin, tmax = -1e9, 1e9
    for i in range(3):
        lo, hi = b6[i], b6[i + 3]
        di = d[i]
        if abs(di) < 1e-9:
            if o[i] < lo or o[i] > hi:
                return None
        else:
            inv = 1.0 / di
            t1 = (lo - o[i]) * inv
            t2 = (hi - o[i]) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > tmin:
                tmin = t1
            if t2 < tmax:
                tmax = t2
            if tmin > tmax:
                return None
    return (tmin, tmax) if tmax >= 0.0 else None


def _ray_tri_mt(o, d, v0, v1, v2):
    """Möller–Trumbore ray-triangle hit -> t >= 0, or None."""
    e1 = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
    e2 = (v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2])
    h = _cross3(d, e2)
    a = _dot3(e1, h)
    if -1e-7 < a < 1e-7:
        return None
    f = 1.0 / a
    s = (o[0] - v0[0], o[1] - v0[1], o[2] - v0[2])
    u = f * _dot3(s, h)
    if u < -1e-4 or u > 1.0001:
        return None
    q = _cross3(s, e1)
    v = f * _dot3(d, q)
    if v < -1e-4 or u + v > 1.0001:
        return None
    t = f * _dot3(e2, q)
    return t if t >= 0.0 else None


def _world_to_local(p, M, org):
    dx, dy, dz = p[0] - org[0], p[1] - org[1], p[2] - org[2]
    sc2 = M[0] * M[0] + M[3] * M[3] + M[6] * M[6]
    inv = 1.0 / sc2 if sc2 > 1e-9 else 1.0
    return (
        (M[0] * dx + M[3] * dy + M[6] * dz) * inv,
        (M[1] * dx + M[4] * dy + M[7] * dz) * inv,
        (M[2] * dx + M[5] * dy + M[8] * dz) * inv,
    )


def _dir_to_local(d, M):
    sc2 = M[0] * M[0] + M[3] * M[3] + M[6] * M[6]
    inv = 1.0 / sc2 if sc2 > 1e-9 else 1.0
    return (
        (M[0] * d[0] + M[3] * d[1] + M[6] * d[2]) * inv,
        (M[1] * d[0] + M[4] * d[1] + M[7] * d[2]) * inv,
        (M[2] * d[0] + M[5] * d[1] + M[8] * d[2]) * inv,
    )


def _face_uv_limits(pos, t1, t2, fverts):
    us = [_dot3((v[0] - pos[0], v[1] - pos[1], v[2] - pos[2]), t1) for v in fverts]
    vs = [_dot3((v[0] - pos[0], v[1] - pos[1], v[2] - pos[2]), t2) for v in fverts]
    return (min(us) + 0.002, max(us) - 0.002, min(vs) + 0.002, max(vs) - 0.002)


def _aabb_face_limits(pos, nrm, t1, t2, b6):
    corners = (
        (b6[0], b6[1], b6[2]), (b6[3], b6[1], b6[2]),
        (b6[0], b6[4], b6[2]), (b6[3], b6[4], b6[2]),
        (b6[0], b6[1], b6[5]), (b6[3], b6[1], b6[5]),
        (b6[0], b6[4], b6[5]), (b6[3], b6[4], b6[5]),
    )
    return _face_uv_limits(pos, t1, t2, corners)


class BodyWound:
    """One bullet entry or exit hole locked in a Humanoid bone's local space."""

    __slots__ = ("slot", "pos", "nrm", "t1", "t2", "uv_lim",
                 "r_hole", "r_soak", "is_exit", "seed", "drips")

    def __init__(self, slot, pos, nrm, uv_lim, r_hole, is_exit=False, seed=0):
        self.slot = int(slot)
        self.pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self.nrm = _unit3(nrm[0], nrm[1], nrm[2], (0.0, 0.0, 1.0))
        self.t1, self.t2 = _ortho_basis(self.nrm)
        self.uv_lim = uv_lim  # (u_lo, u_hi, v_lo, v_hi) in (t1, t2)
        self.r_hole = float(r_hole)
        self.r_soak = float(r_hole) * (1.85 if is_exit else 1.65)
        self.is_exit = bool(is_exit)
        self.seed = int(seed)
        # Tiny bone-local drip streaks (on vertical-ish faces only)
        drips = []
        if abs(self.nrm[1]) < 0.72:
            rng = random.Random(self.seed ^ 0x5A3C)
            # Project local down (0, -1, 0) onto face tangent plane (t1, t2)
            du = -self.t1[1]
            dv = -self.t2[1]
            dl = math.hypot(du, dv)
            if dl > 0.25:
                du, dv = du / dl, dv / dl
                n_d = 2 if is_exit else 1
                for _ in range(n_d):
                    off = rng.uniform(-self.r_hole * 0.45, self.r_hole * 0.45)
                    length = rng.uniform(0.022, 0.056 if is_exit else 0.042)
                    hw = rng.uniform(0.0028, 0.0048)
                    drips.append((off, du, dv, length, hw))
        self.drips = tuple(drips)

    def world_pos(self, places, root=(0.0, 0.0, 0.0)):
        for sl, _key, M, org, _g, _fb in places:
            if sl == self.slot:
                ow = (org[0] + root[0], org[1] + root[1], org[2] + root[2])
                q = m_apply(M, self.pos)
                return (q[0] + ow[0], q[1] + ow[1], q[2] + ow[2])
        return None


def trace_body_wound(hum, places, root, ray_origin, ray_dir, hit_pos3,
                     zone="chest", weapon=None, seed=0):
    """Raycast a shot against ``hum``'s oriented bone meshes.

    Returns ``(entry_wound, exit_wound_or_None, world_entry, world_exit, slot)``
    so both the holes on the body and the ragdoll impulse match the exact
    polygon and limb struck.
    """
    d = _unit3(*ray_dir)
    # Start ray cleanly in front of the sphere hit so we catch the outer entry face
    ro = (hit_pos3[0] - d[0] * 0.75,
          hit_pos3[1] - d[1] * 0.75,
          hit_pos3[2] - d[2] * 0.75)

    entry_hit = None   # (t, slot, lpos, lnrm, fverts, M, ow)
    exit_hit = None
    for sl, key, M, org, _g, _fb in places:
        if sl not in BODY_SLOTS or key not in hum._parts:
            continue
        ow = (org[0] + root[0], org[1] + root[1], org[2] + root[2])
        aabb, tris = _part_geom(hum, key)
        lo = _world_to_local(ro, M, ow)
        ld = _dir_to_local(d, M)
        if _ray_aabb_local(lo, ld, aabb) is None:
            continue
        for v0, v1, v2, fnrm, fverts in tris:
            t = _ray_tri_mt(lo, ld, v0, v1, v2)
            if t is None or t > 1.85:
                continue
            lp = (lo[0] + ld[0] * t, lo[1] + ld[1] * t, lo[2] + ld[2] * t)
            if entry_hit is None or t < entry_hit[0]:
                entry_hit = (t, sl, lp, fnrm, fverts, M, ow)
            if exit_hit is None or t > exit_hit[0]:
                exit_hit = (t, sl, lp, fnrm, fverts, M, ow)

    is_sg = (weapon == P.WPN_SHOTGUN)
    is_heavy = weapon in (
        P.WPN_OS12, P.WPN_KG74U, P.WPN_AKM, P.WPN_SNIPER, P.WPN_LMG, P.WPN_TACTICAL_LMG
    )
    r_in = 0.010 if is_sg else (0.014 if is_heavy else 0.012)
    r_out = 0.018 if is_sg else (0.023 if is_heavy else 0.017)

    if entry_hit is not None:
        t0, sl0, lp0, fn0, fv0, M0, ow0 = entry_hit
        ld0 = _dir_to_local(d, M0)
        # Entry normal must face outward toward the shooter (against bullet dir)
        if _dot3(fn0, ld0) > 0.0:
            fn0 = (-fn0[0], -fn0[1], -fn0[2])
        t1_0, t2_0 = _ortho_basis(fn0)
        uv0 = _face_uv_limits(lp0, t1_0, t2_0, fv0)
        w_entry = BodyWound(sl0, lp0, fn0, uv0, r_in, is_exit=False, seed=seed)
        q0 = m_apply(M0, lp0)
        world_in = (q0[0] + ow0[0], q0[1] + ow0[1], q0[2] + ow0[2])

        w_exit = None
        world_out = world_in
        if (is_heavy or is_sg) and exit_hit is not None and (exit_hit[0] - t0) > 0.065:
            _t1, sl1, lp1, fn1, fv1, M1, ow1 = exit_hit
            ld1 = _dir_to_local(d, M1)
            # Exit normal must face outward along the bullet direction
            if _dot3(fn1, ld1) < 0.0:
                fn1 = (-fn1[0], -fn1[1], -fn1[2])
            t1_1, t2_1 = _ortho_basis(fn1)
            uv1 = _face_uv_limits(lp1, t1_1, t2_1, fv1)
            r_ex = r_out * (0.95 if sl1 == 2 else 1.0)
            w_exit = BodyWound(sl1, lp1, fn1, uv1, r_ex, is_exit=True,
                               seed=seed ^ 0x3D1F)
            q1 = m_apply(M1, lp1)
            world_out = (q1[0] + ow1[0], q1[1] + ow1[1], q1[2] + ow1[2])
        return w_entry, w_exit, world_in, world_out, sl0

    # Fallback for sphere-edge grazes: snap onto the closest face of the
    # nearest matching bone AABB so no wound ever floats in mid-air.
    pref = _ZONE_SLOTS.get(zone, BODY_SLOTS)
    best = None
    for sl, key, M, org, _g, _fb in places:
        if sl not in BODY_SLOTS or key not in hum._parts:
            continue
        ow = (org[0] + root[0], org[1] + root[1], org[2] + root[2])
        aabb, _tris = _part_geom(hum, key)
        lp_raw = _world_to_local(hit_pos3, M, ow)
        cx = _clamp(lp_raw[0], aabb[0], aabb[3])
        cy = _clamp(lp_raw[1], aabb[1], aabb[4])
        cz = _clamp(lp_raw[2], aabb[2], aabb[5])
        dx, dy, dz = lp_raw[0] - cx, lp_raw[1] - cy, lp_raw[2] - cz
        dist2 = dx * dx + dy * dy + dz * dz
        pen = 0.0 if sl in pref else 0.14
        score = dist2 + pen
        if best is None or score < best[0]:
            best = (score, sl, (cx, cy, cz), aabb, M, ow)
    if best is None:
        return None, None, hit_pos3, hit_pos3, 1

    _sc, sl0, cp, b6, M0, ow0 = best
    ld0 = _dir_to_local(d, M0)
    # Pick the face closest to cp that faces against the incoming ray
    faces6 = (
        (abs(cp[0] - b6[0]), (-1.0, 0.0, 0.0), (b6[0], cp[1], cp[2])),
        (abs(cp[0] - b6[3]), (1.0, 0.0, 0.0), (b6[3], cp[1], cp[2])),
        (abs(cp[1] - b6[1]), (0.0, -1.0, 0.0), (cp[0], b6[1], cp[2])),
        (abs(cp[1] - b6[4]), (0.0, 1.0, 0.0), (cp[0], b6[4], cp[2])),
        (abs(cp[2] - b6[2]), (0.0, 0.0, -1.0), (cp[0], cp[1], b6[2])),
        (abs(cp[2] - b6[5]), (0.0, 0.0, 1.0), (cp[0], cp[1], b6[5])),
    )
    front_faces = [f for f in faces6 if _dot3(f[1], ld0) <= 0.05]
    _, fn0, lp0 = min(front_faces or faces6, key=lambda e: e[0])
    t1_0, t2_0 = _ortho_basis(fn0)
    uv0 = _aabb_face_limits(lp0, fn0, t1_0, t2_0, b6)
    w_entry = BodyWound(sl0, lp0, fn0, uv0, r_in, is_exit=False, seed=seed)
    q0 = m_apply(M0, lp0)
    world_in = (q0[0] + ow0[0], q0[1] + ow0[1], q0[2] + ow0[2])
    return w_entry, None, world_in, world_in, sl0


def submit_body_wounds(r, places, root, wounds):
    """Submit blocky rig-matched crimson wound stains as one depth-tested batch."""
    if not wounds:
        return
    by_slot = {}
    for sl, _key, M, org, _g, _fb in places:
        if sl in BODY_SLOTS:
            by_slot[sl] = (M, (org[0] + root[0], org[1] + root[1], org[2] + root[2]))
    verts, faces = [], []
    for wi, w in enumerate(wounds):
        tr = by_slot.get(w.slot)
        if tr is None:
            continue
        M, ow = tr
        u_lo, u_hi, v_lo, v_hi = w.uv_lim
        u_span = u_hi - u_lo
        v_span = v_hi - v_lo
        if u_span < 0.020 or v_span < 0.020:
            continue
        p0, n, t1, t2 = w.pos, w.nrm, w.t1, w.t2

        def _to_w(u, v, lift):
            uu = _clamp(u, u_lo, u_hi)
            vv = _clamp(v, v_lo, v_hi)
            lx = p0[0] + t1[0] * uu + t2[0] * vv + n[0] * lift
            ly = p0[1] + t1[1] * uu + t2[1] * vv + n[1] * lift
            lz = p0[2] + t1[2] * uu + t2[2] * vv + n[2] * lift
            q = m_apply(M, (lx, ly, lz))
            return (q[0] + ow[0], q[1] + ow[1], q[2] + ow[2])

        def _quad(cu, cv, hu, hv, lift, col, ang=0.0):
            ca, sa = math.cos(ang), math.sin(ang)
            i0 = len(verts)
            for su, sv in ((-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv)):
                uu = cu + su * ca - sv * sa
                vv = cv + su * sa + sv * ca
                verts.append(_to_w(uu, vv, lift))
            faces.append(((i0, i0 + 1, i0 + 2, i0 + 3), col, 2, True, None, False))

        max_r = 0.40 * min(u_span, v_span)
        r_soak = min(w.r_soak, max_r)
        r_core = min(w.r_hole * 0.62, max_r * 0.48)
        ph = (w.seed % 360) * (math.pi / 180.0)
        tilt = 0.22 * math.sin(ph)
        dz = (wi % 5) * 0.0003
        # 1. Outer soaked crimson stain (blocky rig-matched patch)
        _quad(0.0, 0.0, r_soak, r_soak * 1.10, 0.004 + dz,
              (72, 8, 12) if w.is_exit else (82, 9, 13), ang=tilt)
        # 2. Secondary offset arterial blotch
        _quad(math.cos(ph) * r_soak * 0.24, math.sin(ph) * r_soak * 0.24,
              r_soak * 0.68, r_soak * 0.62, 0.0055 + dz, (96, 12, 16), ang=-tilt * 0.8)
        # 3. Dark crimson clotted center (no pitch-black crater hole)
        _quad(0.0, 0.0, r_core, r_core, 0.007 + dz, (40, 5, 8), ang=tilt * 0.5)

        # 4. Tiny bone-local drip streaks
        for off, du, dv, length, hw in w.drips:
            pu, pv = -dv, du
            i0 = len(verts)
            verts.extend((
                _to_w(pu * (off - hw), pv * (off - hw), 0.005 + dz),
                _to_w(pu * (off + hw), pv * (off + hw), 0.005 + dz),
                _to_w(pu * (off + hw * 0.4) + du * length,
                      pv * (off + hw * 0.4) + dv * length, 0.005 + dz),
                _to_w(pu * (off - hw * 0.4) + du * length,
                      pv * (off - hw * 0.4) + dv * length, 0.005 + dz),
            ))
            faces.append(((i0, i0 + 1, i0 + 2, i0 + 3),
                          (74, 9, 13), 2, True, None, False))
    if faces:
        r.add_dynamic(verts, faces)


class _WallSplatter:
    """One projected multi-lobe crimson splatter + animated drips on a wall face."""

    __slots__ = ("age", "life", "origin", "normal", "tan", "u_lim", "y_lim",
                 "lobes", "drips")

    def __init__(self, origin, normal, tan, u_lim, y_lim, lobes, drips):
        self.age = 0.0
        self.life = WALL_SPLAT_LIFE
        self.origin = origin
        self.normal = normal
        self.tan = tan
        self.u_lim = u_lim
        self.y_lim = y_lim
        self.lobes = lobes    # [(du, dy, rx, ry, col, n_sides, phase), ...]
        self.drips = drips    # [(du, y0, width, max_drop, speed, col), ...]


class DeathBody3D:
    """One physics-driven 3D player corpse with ragdoll, wounds & bleeding."""

    __slots__ = (
        "pid", "x", "y", "yaw", "head_id", "rig_name",
        "fall", "wound", "head_wound", "is_shotgun", "hit_slot",
        "age_s", "t", "landed", "pool_k", "spurt_t",
        "ray_dir", "hit_pos3", "exit_pos3", "wounds", "lethal_wound",
        "last_places", "seed",
    )

    def __init__(self, pid, x, y, yaw, hum, was_pose, head_id, rig_name, *,
                 box_world=None, killer_pos=None, killer_weapon=None,
                 is_headshot=False, hit_pos3=None, exit_pos3=None,
                 hit_ray=None, hit_zone=None, hit_slot=None,
                 pellet_count=1, wounds=(), lethal_wound=None, seed=0):
        self.pid = int(pid)
        self.x = float(x)
        self.y = float(y)
        self.yaw = float(yaw)
        self.head_id = head_id
        self.rig_name = rig_name
        self.seed = int(seed)
        self.is_shotgun = (killer_weapon == P.WPN_SHOTGUN)
        self.hit_slot = int(hit_slot) if hit_slot is not None else (2 if is_headshot else 1)
        self.head_wound = bool(is_headshot or self.hit_slot == 2)
        self.wound = 3 if (self.head_wound or self.is_shotgun) else (2 + (self.seed & 1))
        self.age_s = 0.0
        self.t = 0
        self.landed = False
        self.pool_k = 0.0
        self.spurt_t = 0.0
        self.wounds = list(wounds)
        self.lethal_wound = lethal_wound
        self.last_places = None

        px3, _, pz3 = td.to3(x, y)
        hit_dist = 6.0
        if killer_pos is not None:
            kx3, _, kz3 = td.to3(killer_pos[0], killer_pos[1])
            hit_dist = max(0.6, math.hypot(px3 - kx3, pz3 - kz3))
        if hit_ray is not None:
            ray = _unit3(*hit_ray)
        elif killer_pos is not None:
            kx3, _, kz3 = td.to3(killer_pos[0], killer_pos[1])
            dx, dz = px3 - kx3, pz3 - kz3
            hy = 0.14 if self.head_wound else (-0.06 if self.is_shotgun else 0.02)
            ray = _unit3(dx, hy * hit_dist * 0.25, dz)
        else:
            yr = math.radians(yaw)
            ray = (-math.sin(yr), 0.04 if self.head_wound else -0.02, -math.cos(yr))
        self.ray_dir = ray

        # Facing the killer -> frontal stagger/spin; shot in back -> buckle/kneel
        yr = math.radians(yaw)
        vfx, vfz = math.sin(yr), math.cos(yr)
        front = (vfx * (-ray[0]) + vfz * (-ray[2])) >= -0.15
        track = track_for(front, self.seed)

        wpn_kind = _WPN_KIND.get(killer_weapon, "rifle")
        # Map the ACTUAL hit bone slot / zone to death3d.Fall's reaction mode
        if self.head_wound or hit_zone == "head":
            zone = "head"
        elif self.hit_slot in (7, 8, 9, 13, 14, 15) or hit_zone == "legs":
            zone = "leg"
        elif self.hit_slot == 0 or hit_zone == "pelvis" or (
                hit_pos3 is not None and hit_pos3[1] < 1.02 and self.hit_slot == 1):
            zone = "gut"
        else:
            zone = "chest"

        if hit_pos3 is not None:
            hit_pos = (float(hit_pos3[0]), float(hit_pos3[1]), float(hit_pos3[2]))
        else:
            hit_y = {"head": 1.60, "chest": 1.18, "gut": 0.88, "leg": 0.48}[zone]
            hit_pos = (px3, hit_y, pz3)
        self.hit_pos3 = hit_pos
        self.exit_pos3 = (tuple(exit_pos3) if exit_pos3 is not None else hit_pos)

        pellet_scale = _clamp(0.75 + 0.16 * max(1, int(pellet_count)), 0.85, 1.85)
        if self.is_shotgun:
            push_mag = _clamp((2.2 - hit_dist * 0.14) * pellet_scale * 0.8, 1.0, 2.6)
            overkill = (58.0 if hit_dist < 6.5 else 34.0) * min(1.3, pellet_scale * 0.75)
        elif self.head_wound:
            push_mag = 1.35
            overkill = 46.0
        elif killer_weapon == P.WPN_OS12:
            push_mag = 1.25
            overkill = 32.0
        else:
            push_mag = 0.95
            overkill = 20.0

        self.fall = Fall(
            hum, was_pose, track, (px3, 0.0, pz3), yaw,
            push=(ray[0] * push_mag, ray[2] * push_mag),
            slot=self.seed,
            box_world=box_world,
            is_head=self.head_wound,
            hit_zone=zone,
            hit_pos=hit_pos,
            hit_ray=ray,
            weapon=wpn_kind,
            overkill=overkill,
            hit_dist=hit_dist,
        )
        # Targeted bone-node impulse so the exact struck limb/head/shoulder reacts
        self._apply_bone_impulse(ray, push_mag, pellet_scale)

    def _apply_bone_impulse(self, ray, push_mag, pellet_scale):
        rag = self.fall.rag
        rx, ry, rz = ray
        sl = self.hit_slot
        k = _clamp(push_mag * 0.95, 0.8, 2.4)
        if sl == 2:
            rag.apply_impulse((rx * 1.45 * k, max(0.35, ry * 1.4 + 0.45), rz * 1.45 * k),
                              node="head", spread=0.14)
        elif sl in (4, 6):
            node = "lsh" if sl == 4 else "lel"
            rag.apply_impulse((rx * 1.85 * k, 0.25 + ry * 0.8, rz * 1.85 * k),
                              node=node, spread=0.22)
            rag.apply_impulse((-rx * 0.75 * k, 0.0, -rz * 0.75 * k),
                              node="rsh", spread=0.12)
        elif sl in (10, 12):
            node = "rsh" if sl == 10 else "rel"
            rag.apply_impulse((rx * 1.85 * k, 0.25 + ry * 0.8, rz * 1.85 * k),
                              node=node, spread=0.22)
            rag.apply_impulse((-rx * 0.75 * k, 0.0, -rz * 0.75 * k),
                              node="lsh", spread=0.12)
        elif sl in (7, 8, 9):
            node = "lhip" if sl == 7 else ("lkn" if sl == 8 else "lfoot")
            rag.apply_impulse((rx * 2.1 * k, -0.35, rz * 2.1 * k),
                              node=node, spread=0.28)
        elif sl in (13, 14, 15):
            node = "rhip" if sl == 13 else ("rkn" if sl == 14 else "rfoot")
            rag.apply_impulse((rx * 2.1 * k, -0.35, rz * 2.1 * k),
                              node=node, spread=0.28)
        elif sl == 0:
            rag.apply_impulse((rx * 1.65 * k, -0.25, rz * 1.65 * k),
                              node="pelvis", spread=0.26)
        elif self.is_shotgun and pellet_scale > 1.05:
            rag.apply_impulse((rx * 1.35 * pellet_scale, 0.35, rz * 1.35 * pellet_scale),
                              node="chest", spread=0.34)

    def chest_pos(self):
        p = self.fall.rag.pos.get("chest")
        if p is not None:
            return (float(p[0]), float(p[1]), float(p[2]))
        px3, _, pz3 = td.to3(self.x, self.y)
        return (px3, 0.32, pz3)

    def head_pos(self):
        p = self.fall.rag.pos.get("head")
        if p is not None:
            return (float(p[0]), float(p[1]), float(p[2]))
        return self.chest_pos()

    def wound_world_pos(self):
        if self.lethal_wound is not None and self.last_places is not None:
            p = self.lethal_wound.world_pos(self.last_places)
            if p is not None:
                return p
        return self.head_pos() if self.head_wound else self.chest_pos()


class GoreSystem3D:
    """Manages 3D blood bursts, ballistic droplets, wet pools, and wall splatters."""

    def __init__(self, box_world=None, seed=911):
        self.box_world = box_world
        self._rng = random.Random(seed)
        self.particles = ParticlePool(capacity=1536, seed=seed)
        self.decals = DecalPool(capacity=384)
        self.wall_splatters = []
        self._sw_bursts = []    # [(t_s, pos3, col, rad), ...] for software fallback
        self._sw_pools = []     # [(t_s, life, x, z, rad), ...] for software fallback
        self._t_s = 0.0

    def set_world(self, box_world):
        self.box_world = box_world

    def clear(self):
        self.particles.clear()
        self.decals.clear()
        self.wall_splatters.clear()
        self._sw_bursts.clear()
        self._sw_pools.clear()

    # ── non-lethal hit spray ───────────────────────────────────────────

    def spawn_hit_gore(self, pos3, ray_dir=None, is_head=False, exit_pos3=None):
        """Directional crimson puff + droplets on every landed bullet hit."""
        rng = self._rng
        d = _unit3(*(ray_dir or (0.0, 0.0, 1.0)))
        rgt, up = _ortho_basis(d)
        ex_pt = exit_pos3 if exit_pos3 is not None else pos3
        n_mist = 7 if is_head else 4
        n_drop = 12 if is_head else 6

        for _ in range(n_mist):
            sp = rng.uniform(0.7, 2.2)
            sx, sy = rng.uniform(-0.55, 0.55), rng.uniform(-0.35, 0.55)
            vx = d[0] * sp + rgt[0] * sx + up[0] * sy
            vy = d[1] * sp + rgt[1] * sx + up[1] * sy + 0.35
            vz = d[2] * sp + rgt[2] * sx + up[2] * sy
            self.particles.emit(
                PKIND_DUST, ex_pt, (vx, vy, vz),
                col=(rng.randint(128, 168), rng.randint(10, 22), rng.randint(12, 22)),
                size0=0.07, size1=0.26 if is_head else 0.19,
                life=rng.uniform(0.24, 0.48), gravity=2.4, drag=3.8, alpha=0.76,
            )
        for _ in range(n_drop):
            sp = rng.uniform(1.8, 5.2 if is_head else 3.6)
            sx, sy = rng.uniform(-0.45, 0.45), rng.uniform(-0.25, 0.45)
            vx = d[0] * sp + rgt[0] * sx * sp + up[0] * sy * sp
            vy = d[1] * sp + rgt[1] * sx * sp + up[1] * sy * sp + rng.uniform(0.4, 1.4)
            vz = d[2] * sp + rgt[2] * sx * sp + up[2] * sy * sp
            self.particles.emit(
                PKIND_SPARK, ex_pt, (vx, vy, vz),
                col=(rng.randint(155, 206), rng.randint(12, 24), rng.randint(14, 24)),
                size0=0.048, size1=0.022,
                life=rng.uniform(0.26, 0.52), gravity=9.8, drag=1.4, bounce=0.10, alpha=0.95,
            )
        if is_head:
            self._project_wall_splatter(ex_pt, d, scale=0.40)
        self._sw_bursts.append((self._t_s, pos3, (162, 18, 18), 0.35 if is_head else 0.24))
        del self._sw_bursts[:-32]

    # ── lethal kill explosion ──────────────────────────────────────────

    def spawn_kill_gore(self, body):
        """Full lethal blood choreography scaled by weapon & headshot."""
        rng = self._rng
        is_head = body.head_wound
        is_sg = body.is_shotgun
        d = body.ray_dir
        rgt, up = _ortho_basis(d)

        src_in = body.hit_pos3
        src = body.exit_pos3

        intensity = 1.65 if (is_head and is_sg) else (1.35 if (is_head or is_sg) else 1.0)

        # 1. Hanging aerosolized blood mist cloud at entry & exit
        n_mist = int(14 * intensity)
        for i in range(n_mist):
            back = -0.35 if i < n_mist // 4 else rng.uniform(0.5, 1.35)
            sp = rng.uniform(0.6, 2.8) * intensity
            spread = 0.72 if is_sg else 0.46
            sx, sy = rng.uniform(-spread, spread), rng.uniform(-spread * 0.6, spread * 0.85)
            vx = d[0] * sp * back + rgt[0] * sx * sp + up[0] * sy * sp
            vy = d[1] * sp * back + up[1] * sy * sp + rng.uniform(0.25, 1.1)
            vz = d[2] * sp * back + rgt[2] * sx * sp + up[2] * sy * sp
            c = (rng.randint(116, 162), rng.randint(8, 18), rng.randint(10, 20))
            self.particles.emit(
                PKIND_DUST, src_in if back < 0.0 else src, (vx, vy, vz), col=c,
                size0=0.10, size1=rng.uniform(0.32, 0.56) * intensity,
                life=rng.uniform(0.38, 0.78), gravity=1.8, drag=3.4, alpha=0.84,
            )

        # 2. High-velocity arterial exit ribbons (stretched crimson streaks)
        n_spray = int(28 * intensity)
        for _ in range(n_spray):
            sp = rng.uniform(2.4, 7.6) * intensity
            cone = 0.52 if is_sg else (0.34 if is_head else 0.40)
            sx, sy = rng.uniform(-cone, cone), rng.uniform(-cone * 0.55, cone * 0.75)
            vx = d[0] * sp + rgt[0] * sx * sp + up[0] * sy * sp
            vy = d[1] * sp + up[1] * sy * sp + rng.uniform(0.45, 2.2)
            vz = d[2] * sp + rgt[2] * sx * sp + up[2] * sy * sp
            c = (rng.randint(165, 218), rng.randint(12, 24), rng.randint(14, 24))
            self.particles.emit(
                PKIND_SPARK, src, (vx, vy, vz), col=c,
                size0=rng.uniform(0.055, 0.088), size1=0.025,
                life=rng.uniform(0.32, 0.68), gravity=9.8, drag=1.1, bounce=0.12, alpha=0.98,
            )

        # 3. Heavy ballistic blood clots / viscera chunks (bounce & stick on floor)
        n_chunks = int(16 * intensity)
        for _ in range(n_chunks):
            sp = rng.uniform(1.6, 5.4) * intensity
            cone = 0.68 if (is_sg or is_head) else 0.48
            sx, sy = rng.uniform(-cone, cone), rng.uniform(-0.2, 0.8)
            vx = d[0] * sp + rgt[0] * sx * sp + up[0] * sy * sp
            vy = rng.uniform(0.9, 3.4) * (1.15 if is_head else 1.0)
            vz = d[2] * sp + rgt[2] * sx * sp + up[2] * sy * sp
            c = (rng.randint(76, 128), rng.randint(6, 14), rng.randint(8, 16))
            self.particles.emit(
                PKIND_DEBRIS, src, (vx, vy, vz), col=c,
                size0=rng.uniform(0.045, 0.085), size1=rng.uniform(0.035, 0.065),
                life=rng.uniform(0.55, 1.35), gravity=10.5, drag=0.6, bounce=0.18, alpha=0.96,
            )

        # 4. Directional floor exit-splatter trail behind the victim
        px3, _, pz3 = td.to3(body.x, body.y)
        n_splats = 7 if (is_sg or is_head) else 4
        for i in range(n_splats):
            dist_f = rng.uniform(0.35, 2.35 * intensity)
            lat = rng.uniform(-0.48, 0.48) * (0.4 + 0.35 * dist_f)
            fx = px3 + d[0] * dist_f + rgt[0] * lat
            fz = pz3 + d[2] * dist_f + rgt[2] * lat
            rad = rng.uniform(0.11, 0.30) * (1.15 if i < 2 else 0.85)
            col = (rng.randint(74, 108), rng.randint(8, 15), rng.randint(10, 17))
            self.decals.add(DKIND_BLOOD, (fx, 0.016, fz), rad, col=col,
                            yaw=rng.uniform(0.0, math.tau), life=38.0,
                            alpha=rng.uniform(0.76, 0.94), wet=0.86)
            if i < 2:
                self._sw_pools.append((self._t_s, 26.0, fx, fz, rad))

        # 5. Exit-vector wall blood splatter (paints concrete/cover behind victim!)
        self._project_wall_splatter(src, d, scale=0.96 if is_sg else (0.88 if is_head else 0.68))
        if is_sg:
            # Wide buckshot fan can catch an adjacent section of wall too
            d2 = _unit3(d[0] + rgt[0] * 0.22, d[1] + 0.06, d[2] + rgt[2] * 0.22)
            self._project_wall_splatter(src, d2, scale=0.62)

        self._sw_bursts.append((self._t_s, src, (176, 16, 16), 0.56 * intensity))
        del self._sw_bursts[:-32]
        del self._sw_pools[:-48]

    # ── ongoing ragdoll bleed & floor-slam splatter ────────────────────

    def step_body(self, body, dt):
        """Advance ragdoll gore: arterial spurts, floor-slam splash, growing pools."""
        dt = _clamp(float(dt), 0.0, 0.05)
        body.age_s += dt
        body.t = int(body.age_s * 60.0)
        rng = self._rng
        ch = body.chest_pos()
        hd = body.head_pos()

        # Arterial spurt for the first ~0.7 s on headshots / shotgun blasts
        if (body.head_wound or body.is_shotgun or body.hit_slot in (1, 4, 10)) and body.age_s < 0.72:
            body.spurt_t += dt
            if body.spurt_t >= 0.065:
                body.spurt_t = 0.0
                src = body.wound_world_pos()
                a = rng.uniform(0.0, math.tau)
                sp = rng.uniform(0.9, 2.4)
                self.particles.emit(
                    PKIND_SPARK, src,
                    (math.cos(a) * sp, rng.uniform(0.8, 2.2), math.sin(a) * sp),
                    col=(188, 16, 18), size0=0.044, size1=0.020,
                    life=rng.uniform(0.25, 0.48), gravity=9.8, drag=1.2, alpha=0.92,
                )

        # Secondary impact splash when chest/head actually slams onto the floor
        if not body.landed and body.age_s > 0.14 and (ch[1] <= 0.34 or hd[1] <= 0.24):
            body.landed = True
            land_pt = hd if (body.head_wound and hd[1] <= 0.26) else ch
            for _ in range(10 if (body.head_wound or body.is_shotgun) else 6):
                a = rng.uniform(0.0, math.tau)
                sp = rng.uniform(0.7, 2.3)
                self.particles.emit(
                    PKIND_DEBRIS, (land_pt[0], 0.08, land_pt[2]),
                    (math.cos(a) * sp, rng.uniform(0.4, 1.5), math.sin(a) * sp),
                    col=(120, 10, 14), size0=0.045, size1=0.032,
                    life=rng.uniform(0.32, 0.65), gravity=9.8, drag=1.0, alpha=0.92,
                )
            self.decals.add(
                DKIND_BLOOD, (ch[0], 0.017, ch[2]),
                0.34 if body.is_shotgun else 0.26,
                col=(82, 10, 14), yaw=rng.uniform(0.0, math.tau),
                life=42.0, alpha=0.90, wet=0.90,
            )
            if body.head_wound:
                self.decals.add(
                    DKIND_BLOOD, (hd[0], 0.018, hd[2]), 0.30,
                    col=(96, 10, 14), yaw=rng.uniform(0.0, math.tau),
                    life=42.0, alpha=0.94, wet=0.92,
                )

        # Expanding wet crimson pool as the settled corpse bleeds out
        if body.age_s >= 0.35 and body.pool_k < 1.0:
            prev_step = int(body.pool_k * 5.0)
            body.pool_k = min(1.0, (body.age_s - 0.35) / 2.6)
            now_step = int(body.pool_k * 5.0)
            if now_step > prev_step:
                max_r = 0.78 if (body.head_wound or body.is_shotgun) else 0.62
                rad = 0.26 + (max_r - 0.26) * body.pool_k
                ox = rng.uniform(-0.12, 0.12)
                oz = rng.uniform(-0.12, 0.12)
                self.decals.add(
                    DKIND_BLOOD, (ch[0] + ox, 0.016, ch[2] + oz), rad,
                    col=(74, 9, 13), yaw=rng.uniform(0.0, math.tau),
                    life=40.0, alpha=0.86, wet=0.92,
                )
                if body.head_wound and now_step in (2, 4):
                    self.decals.add(
                        DKIND_BLOOD, (hd[0], 0.017, hd[2]), 0.22 + 0.28 * body.pool_k,
                        col=(68, 8, 12), yaw=rng.uniform(0.0, math.tau),
                        life=40.0, alpha=0.90, wet=0.92,
                    )
                if now_step == 5:
                    self._sw_pools.append((self._t_s, 30.0, ch[0], ch[2], rad * 0.9))
                    del self._sw_pools[:-48]

    # ── wall blood splatters ───────────────────────────────────────────

    def _project_wall_splatter(self, origin, ray_dir, scale=1.0):
        bw = self.box_world
        if bw is None:
            return
        hit = bw.ray(origin, ray_dir, tmax=4.5)
        if hit is None:
            return
        t, idx = hit
        if t < 0.08:
            return
        bx0, by0, bz0, bx1, by1, bz1 = bw.boxes[idx]
        wx = origin[0] + ray_dir[0] * t
        wy = origin[1] + ray_dir[1] * t
        wz = origin[2] + ray_dir[2] * t
        if wy < by0 + 0.10 or wy > by1 - 0.08:
            return

        # Identify hit vertical wall face (skip flat top caps)
        dists = (
            (abs(wx - bx0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), wz - bz0, bz1 - wz),
            (abs(wx - bx1), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), wz - bz0, bz1 - wz),
            (abs(wz - bz0), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0), wx - bx0, bx1 - wx),
            (abs(wz - bz1), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), wx - bx0, bx1 - wx),
            (abs(wy - by1), None, None, 0.0, 0.0),
        )
        _, normal, tan, u_neg, u_pos = min(dists, key=lambda e: e[0])
        if normal is None:
            return

        rng = self._rng
        # Distance attenuation: closer to wall = bigger, denser splatter
        prox = _clamp(1.12 - t * 0.16, 0.45, 1.05) * scale
        nudge = 0.012 + (len(self.wall_splatters) % 4) * 0.0005
        pos = (wx + normal[0] * nudge, wy, wz + normal[2] * nudge)
        u_lim = (-max(0.02, u_neg - 0.04), max(0.02, u_pos - 0.04))
        y_lim = (by0 + 0.04, by1 - 0.05)

        lobes = []
        # Central dark impact blotch
        r0 = rng.uniform(0.09, 0.16) * prox
        lobes.append((0.0, 0.0, r0, r0 * rng.uniform(0.85, 1.25),
                      (60, 7, 10), 6, rng.uniform(0.0, math.tau)))
        # Brighter wet core
        lobes.append((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04),
                      r0 * 0.58, r0 * 0.54,
                      (86, 10, 14), 5, rng.uniform(0.0, math.tau)))
        # Radial satellite droplets
        for _ in range(rng.randint(4, 7)):
            ang = rng.uniform(0.0, math.tau)
            rad_o = rng.uniform(0.09, 0.34) * prox
            du = math.cos(ang) * rad_o
            dy = math.sin(ang) * rad_o
            sr = rng.uniform(0.020, 0.056) * prox
            col = (rng.randint(62, 92), rng.randint(7, 13), rng.randint(9, 15))
            lobes.append((du, dy, sr, sr * rng.uniform(0.8, 1.5), col, 5, ang))

        # Slim tapered vertical drip streaks that slowly slide down the wall
        drips = []
        for _ in range(rng.randint(1, 3)):
            du = rng.uniform(-0.12, 0.12) * prox
            y0 = wy + rng.uniform(-0.05, 0.04) * prox
            w_d = rng.uniform(0.0045, 0.0095)
            drop = rng.uniform(0.14, 0.38) * prox
            spd = rng.uniform(0.75, 1.25)
            drips.append((du, y0, w_d, drop, spd, (60, 7, 10)))

        self.wall_splatters.append(
            _WallSplatter(pos, normal, tan, u_lim, y_lim, lobes, drips))
        if len(self.wall_splatters) > MAX_WALL_SPLATTERS:
            del self.wall_splatters[0]

    def _submit_wall_splatters(self, r):
        if not self.wall_splatters:
            return
        verts, faces = [], []
        for sp in self.wall_splatters:
            ox, oy, oz = sp.origin
            tx, _, tz = sp.tan
            u_lo, u_hi = sp.u_lim
            y_lo, y_hi = sp.y_lim

            # Splatter lobes (fan triangles from clipped centre)
            for du, dy, rx, ry, col, sides, ph in sp.lobes:
                cu = _clamp(du, u_lo, u_hi)
                cy = _clamp(oy + dy, y_lo, y_hi)
                if abs(cu - du) > rx * 0.8 or abs(cy - (oy + dy)) > ry * 0.8:
                    continue
                c_idx = len(verts)
                verts.append((ox + tx * cu, cy, oz + tz * cu))
                ring_start = len(verts)
                for i in range(sides):
                    a = ph + i * (math.tau / sides)
                    wob = 0.82 + 0.32 * math.sin(a * 3.0 + ph)
                    uu = _clamp(cu + math.cos(a) * rx * wob, u_lo, u_hi)
                    yy = _clamp(cy + math.sin(a) * ry * wob, y_lo, y_hi)
                    verts.append((ox + tx * uu, yy, oz + tz * uu))
                for i in range(sides):
                    j = (i + 1) % sides
                    faces.append(((c_idx, ring_start + i, ring_start + j),
                                  col, 2, True, None, False))

            # Animated downward drip streaks
            grow_u = _clamp(sp.age / WALL_DRIP_GROW_S, 0.0, 1.0)
            grow_e = 1.0 - (1.0 - grow_u) * (1.0 - grow_u)
            for du, y0, hw, max_drop, spd, col in sp.drips:
                cu = _clamp(du, u_lo, u_hi)
                top_y = _clamp(y0, y_lo, y_hi)
                bot_y = _clamp(top_y - max_drop * min(1.0, grow_e * spd), y_lo, y_hi)
                if top_y - bot_y < 0.03:
                    continue
                u0 = _clamp(cu - hw, u_lo, u_hi)
                u1 = _clamp(cu + hw, u_lo, u_hi)
                b0 = _clamp(cu - hw * 0.35, u_lo, u_hi)
                b1 = _clamp(cu + hw * 0.35, u_lo, u_hi)
                i0 = len(verts)
                verts.extend((
                    (ox + tx * u0, top_y, oz + tz * u0),
                    (ox + tx * u1, top_y, oz + tz * u1),
                    (ox + tx * b1, bot_y, oz + tz * b1),
                    (ox + tx * b0, bot_y, oz + tz * b0),
                ))
                faces.append(((i0, i0 + 1, i0 + 2, i0 + 3),
                              col, 2, True, None, False))
        if faces:
            r.add_dynamic(verts, faces)

    # ── frame update & submit ──────────────────────────────────────────

    def update(self, dt, floor_y=0.0):
        dt = _clamp(float(dt), 0.0, 0.05)
        self._t_s += dt
        self.particles.update(dt, floor_y=floor_y)
        self.decals.update(dt)
        if self.wall_splatters:
            keep = []
            for sp in self.wall_splatters:
                sp.age += dt
                if sp.age < sp.life:
                    keep.append(sp)
            self.wall_splatters = keep
        now = self._t_s
        if self._sw_bursts:
            self._sw_bursts = [b for b in self._sw_bursts if now - b[0] < 0.65]
        if self._sw_pools:
            self._sw_pools = [p for p in self._sw_pools if now - p[0] < p[1]]

    def submit(self, r, use_gl, tm):
        self._submit_wall_splatters(r)
        if use_gl:
            self.decals.submit(r)
            self.particles.submit(r)
            return
        # Software renderer fallback: persistent floor pools + crimson mist puffs
        from cutscenes import m6fx3d as _fx
        now = self._t_s
        for t0, life, x, z, rad in self._sw_pools:
            k = _clamp((rad - 0.12) / 0.65, 0.18, 1.0)
            r.add_sprite((x, 0.02, z), td.blood_pool(k, col=(82, 10, 14)), layer=1)
        for t0, pos3, col, rad in self._sw_bursts:
            age_ms = int((now - t0) * 1000.0)
            if 0 <= age_ms < 620:
                r.add_sprite(pos3,
                             _fx.dust_motes(age_ms, seed=int(t0 * 131), count=10,
                                            spread_m=(rad, rad), col=col),
                             layer=_fx.FX_LAYER)
