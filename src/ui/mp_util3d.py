"""3D visual presentation for Multiplayer tactical utilities (Smoke, Molotov, Flash).

Pure ``ui`` helper (no ``missions.m*`` imports; only ``missions.arena`` constants
and ``engine3d`` / ``cutscenes.fire3d`` / ``cutscenes.m6fx3d``) designed to stay
100% GPU-native on ``GLRenderer`` (zero CPU sprite callbacks, preserving HDR
bloom) while keeping clean ``SoftwareRenderer`` parity.

Provides:
  * Detailed rigid-body 3D grenade meshes (baked ``molotov.mesh.json`` bottle +
    procedural cylindrical RGD-S smoke canister & vented Zarya-2 stun grenade)
    with height-scaled ground shadows and rigid tumble rotation.
  * Multi-cluster Molotov fuel-spill pools + roaring flames + rising embers.
  * Volumetric 3-tier billowing 3D smoke domes (ground skirt, opaque core wall,
    top-lit crown) with a grounded venting canister.
  * Punchy Flashbang / Molotov-shatter / Smoke-bloom detonation bursts.
  * Dynamic point lights & ground light pools so fires and flashes illuminate
    the arena geometry and fighters.
"""
import math

from engine3d.core import (
    M_IDENT,
    Mesh,
    box,
    m_apply,
    m_mul,
    rot_x,
    rot_y,
    rot_z,
)
from missions import arena as AR

_MESH_CACHE = {}
_FUEL_POOL_CACHE = {}

_K = 0.025  # sim px -> engine3d metres (40 px/m, matches arena_view3d.K)


def _clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def _cylinder_y(radius, height, y0, col, sides=10, cap_col=None,
                emissive=False, layer=2):
    """Build a vertical closed N-sided cylinder centred on X=0, Z=0."""
    m = Mesh()
    y1 = y0 + height
    top_col = cap_col if cap_col is not None else col
    ring0 = []
    ring1 = []
    for i in range(sides):
        a = math.tau * i / sides
        ca, sa = math.cos(a) * radius, math.sin(a) * radius
        ring0.append((ca, y0, sa))
        ring1.append((ca, y1, sa))
    # Side quads (outward normal in left-handed engine3d: (b-a) x (c-a))
    for i in range(sides):
        j = (i + 1) % sides
        m.face([ring0[i], ring1[i], ring1[j], ring0[j]], col,
               layer=layer, double=False, emissive=emissive)
    # Top cap (+Y normal) & bottom cap (-Y normal)
    m.face(ring1, top_col, layer=layer, double=False, emissive=emissive)
    m.face(list(reversed(ring0)), top_col, layer=layer, double=False,
           emissive=emissive)
    return m


def _center_mesh(mesh):
    """Translate ``mesh`` so its bounding-box centre sits at the origin."""
    if not mesh.verts:
        return (0.0, 0.0, 0.0)
    xs = [v[0] for v in mesh.verts]
    ys = [v[1] for v in mesh.verts]
    zs = [v[2] for v in mesh.verts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    mesh.verts = [(v[0] - cx, v[1] - cy, v[2] - cz) for v in mesh.verts]
    return (cx, cy, cz)


def _build_molotov_mesh():
    """Load baked ``molotov.mesh.json`` (bottle + rag + emissive flame shells),
    centred on its CoM and scaled to ~0.34 m tall. Falls back to a procedural
    glass bottle + cloth rag if the asset is unavailable."""
    try:
        from game.render3d_bridge import load_mesh_asset
        verts, faces = load_mesh_asset("molotov")
        if verts and faces:
            ys = [v[1] for v in verts]
            span_y = max(1e-4, max(ys) - min(ys))
            sc = 0.34 / span_y
            m = Mesh()
            m.verts = [(v[0] * sc, v[1] * sc, v[2] * sc) for v in verts]
            m.faces = [
                (tuple(f[0]), tuple(f[1]), 2, True, len(f) > 2 and f[2] == 1)
                for f in faces
            ]
            _center_mesh(m)
            hot = [i for f in m.faces if f[4] for i in f[0]]
            if hot:
                n = float(len(hot))
                flame = tuple(sum(m.verts[i][k] for i in hot) / n for k in range(3))
            else:
                flame = (0.0, 0.16, 0.0)
            return m, flame
    except Exception:
        pass

    # Procedural fallback: amber glass bottle + neck + cloth rag + flame tip
    m = Mesh()
    m.add(_cylinder_y(0.048, 0.17, 0.0, (92, 62, 28), sides=10,
                      cap_col=(68, 44, 20)))
    # Shoulder taper & glass neck
    m.add(_cylinder_y(0.036, 0.04, 0.165, (112, 78, 36), sides=8))
    m.add(_cylinder_y(0.020, 0.08, 0.20, (124, 92, 46), sides=8))
    # Stuffed cloth rag protruding from mouth
    m.add(box(0.032, 0.055, 0.028, (206, 192, 162), center=(0.01, 0.295, 0.0)))
    # Small emissive flame tongue on the wick
    m.add(box(0.036, 0.055, 0.036, (255, 174, 52), center=(0.015, 0.335, 0.0),
              emissive=True))
    _center_mesh(m)
    return m, (0.015, 0.165, 0.0)


def _build_smoke_mesh():
    """Cylindrical RGD-S smoke canister: olive-drab steel body, crimped dark
    caps, high-vis tactical cyan band, fuze neck, spoon lever & pull-ring."""
    m = Mesh()
    # Main olive-drab steel canister body (0.088 m diameter, 0.21 m tall)
    m.add(_cylinder_y(0.044, 0.20, -0.10, (74, 86, 72), sides=10,
                      cap_col=(54, 60, 56)))
    # Top & bottom crimped steel rims
    m.add(_cylinder_y(0.047, 0.018, 0.086, (56, 60, 62), sides=10))
    m.add(_cylinder_y(0.047, 0.018, -0.104, (56, 60, 62), sides=10))
    # High-visibility tactical cyan-teal waist band (instant silhouette ID)
    m.add(_cylinder_y(0.0465, 0.042, -0.015, (76, 178, 198), sides=10))
    # Thin dark stencil pinstripe below band
    m.add(_cylinder_y(0.0458, 0.010, -0.040, (44, 50, 48), sides=10))
    # Top vent collar + brass/steel fuze neck
    m.add(_cylinder_y(0.022, 0.032, 0.104, (132, 126, 108), sides=8,
                      cap_col=(92, 88, 76)))
    # Safety striker lever (curved spoon hugging the +X side)
    m.add(box(0.022, 0.014, 0.020, (108, 114, 104), center=(0.028, 0.130, 0.0)))
    m.add(box(0.012, 0.125, 0.020, (96, 102, 94), center=(0.052, 0.068, 0.0)))
    # Brass pull-ring eyelet on -X side of fuze
    m.add(box(0.026, 0.024, 0.008, (186, 174, 134), center=(-0.030, 0.122, 0.0)))
    return m, (0.0, 0.135, 0.0)


def _build_flash_mesh():
    """Cylindrical Zarya-2 stun grenade: dark slate vented body, bright steel
    end collars, amber-cream tactical stripe, fuze head & safety spoon."""
    m = Mesh()
    # Dark gunmetal vented core
    m.add(_cylinder_y(0.042, 0.185, -0.092, (58, 64, 72), sides=10,
                      cap_col=(82, 88, 96)))
    # Brushed steel upper & lower collars (metallic flashbang read)
    m.add(_cylinder_y(0.046, 0.036, 0.058, (164, 172, 182), sides=10,
                      cap_col=(138, 146, 156)))
    m.add(_cylinder_y(0.046, 0.036, -0.094, (164, 172, 182), sides=10,
                      cap_col=(138, 146, 156)))
    # Recessed dark vent port slots around the waist
    for i in range(6):
        a = math.tau * i / 6.0
        vx = math.cos(a) * 0.043
        vz = math.sin(a) * 0.043
        m.add(box(0.012, 0.028, 0.012, (24, 26, 30), center=(vx, -0.012, vz)))
    # High-visibility tactical cream-yellow identification band
    m.add(_cylinder_y(0.045, 0.024, 0.022, (236, 222, 138), sides=10))
    # Machined fuze cap + safety spoon lever
    m.add(_cylinder_y(0.021, 0.034, 0.094, (124, 130, 138), sides=8))
    m.add(box(0.024, 0.012, 0.018, (142, 148, 156), center=(0.026, 0.122, 0.0)))
    m.add(box(0.011, 0.115, 0.018, (128, 134, 142), center=(0.049, 0.064, 0.0)))
    m.add(box(0.024, 0.022, 0.008, (210, 204, 172), center=(-0.028, 0.116, 0.0)))
    return m, (0.0, 0.128, 0.0)


def _get_grenade_mesh(kind):
    """Return cached ``(Mesh, emitter_local_xyz)`` for ``UTIL_*``."""
    hit = _MESH_CACHE.get(kind)
    if hit is not None:
        return hit
    if kind == AR.UTIL_MOLOTOV:
        val = _build_molotov_mesh()
    elif kind == AR.UTIL_SMOKE:
        val = _build_smoke_mesh()
    else:
        val = _build_flash_mesh()
    _MESH_CACHE[kind] = val
    return val


def _submit_transformed(mesh, rot_m, pos, out_verts, out_faces):
    """Append ``mesh`` transformed by ``(rot_m, pos)`` into batch lists."""
    px, py, pz = pos
    base = len(out_verts)
    for v in mesh.verts:
        rx, ry, rz = m_apply(rot_m, v)
        out_verts.append((px + rx, py + ry, pz + rz))
    for f in mesh.faces:
        out_faces.append((
            tuple(idx + base for idx in f[0]),
            f[1], f[2], f[3], None, f[4],
        ))


def _fuel_pool_mesh(rad_m, seed):
    """Cached ragged 3-ring burning fuel spill on the floor (local coords)."""
    key = (round(rad_m, 2), int(seed) & 31)
    hit = _FUEL_POOL_CACHE.get(key)
    if hit is not None:
        return hit
    m = Mesh()
    n = 18
    # Outer charred scorch -> mid crimson fuel -> inner incandescent pool
    rings = (
        (rad_m * 0.94, (36, 18, 14), 0.012, False),
        (rad_m * 0.68, (118, 34, 12), 0.018, True),
        (rad_m * 0.38, (206, 88, 22), 0.024, True),
    )
    for rr, col, y, em in rings:
        pts = []
        for i in range(n):
            a = math.tau * i / n
            wob = 0.84 + 0.16 * math.sin(seed * 1.7 + i * 2.3) * math.cos(seed * 0.9 + i * 1.3)
            pts.append((math.cos(a) * rr * wob, y, math.sin(a) * rr * wob))
        m.face(pts, col, layer=1, double=True, emissive=em)
    if len(_FUEL_POOL_CACHE) > 32:
        _FUEL_POOL_CACHE.pop(next(iter(_FUEL_POOL_CACHE)))
    _FUEL_POOL_CACHE[key] = m
    return m


# ── Dynamic lights & ground light pools ─────────────────────────────────────

def collect_util_lights(util_state, bursts3d, now, tm, focus_xz, to3):
    """Return ``(flashes, pools, near)`` for active utilities & detonations.

    Appended directly into ``ArenaView3D._setup_lights3d`` so Molotov fires and
    Flashbang detonations cast real light onto walls, crates, and fighters.
    """
    flashes = []
    pools = []
    near = []
    fx, fz = focus_xz
    ut = util_state or {}

    # 1) Active Molotov burning pools -> warm flickering firelight
    for z in (ut.get("zones") or ()):
        if int(z[1]) != AR.UTIL_MOLOTOV:
            continue
        rem = max(0, int(z[5]))
        tot = max(1, int(z[6]))
        fade_u = min(1.0, rem / 90.0) * min(1.0, (tot - rem + 12) / 28.0)
        if fade_u <= 0.05:
            continue
        zid = int(z[0])
        zx3, _, zz3 = to3(float(z[2]), float(z[3]))
        zr_m = float(z[4]) * _K
        flick = (0.86 + 0.14 * math.sin(tm * 0.017 + zid * 2.7)
                 + 0.08 * math.sin(tm * 0.037 + zid * 5.1))
        inten = 1.65 * fade_u * flick
        pools.append({
            "pos": (zx3, 0.85, zz3),
            "range": max(4.5, zr_m * 2.4),
            "color": (255, 128, 38),
            "intensity": inten,
            "hot": (255, 224, 146),
        })
        dist2 = (zx3 - fx) ** 2 + (zz3 - fz) ** 2
        near.append((dist2, {
            "pos": (zx3, 1.05, zz3),
            "color": (255, 134, 44),
            "intensity": 1.55 * fade_u * flick,
            "range": max(6.5, zr_m * 3.1),
        }))

    # 2) In-flight Molotov bottles -> moving torchlight
    for pr in (ut.get("proj") or ()):
        if int(pr[1]) != AR.UTIL_MOLOTOV:
            continue
        px3, _, pz3 = to3(float(pr[2]), float(pr[3]))
        py3 = max(0.12, float(pr[4]))
        dist2 = (px3 - fx) ** 2 + (pz3 - fz) ** 2
        near.append((dist2, {
            "pos": (px3, py3 + 0.15, pz3),
            "color": (255, 146, 48),
            "intensity": 0.95,
            "range": 4.2,
        }))

    # 3) Detonation flashes (Flashbang blinding pop + Molotov ignition flare)
    for b_t0, bx3, bz3, b_kind in (bursts3d or ()):
        age = now - b_t0
        if b_kind == AR.UTIL_FLASH and 0.0 <= age < 0.34:
            fk = (1.0 - age / 0.34) ** 1.6
            flashes.append({
                "pos": (bx3, 1.35, bz3),
                "color": (255, 252, 236),
                "intensity": 4.2 * fk,
                "range": 18.0,
            })
            pools.append({
                "pos": (bx3, 1.35, bz3),
                "range": 12.0,
                "color": (255, 250, 232),
                "intensity": 2.4 * fk,
                "hot": (255, 255, 255),
            })
        elif b_kind == AR.UTIL_MOLOTOV and 0.0 <= age < 0.45:
            mk = (1.0 - age / 0.45) ** 1.4
            flashes.append({
                "pos": (bx3, 0.85, bz3),
                "color": (255, 152, 52),
                "intensity": 2.6 * mk,
                "range": 10.5,
            })

    return flashes, pools, near


# ── Main 3D draw pass for projectiles, bursts & zones ───────────────────────

def draw_util_3d(r, util_state, bursts3d, now, tm, to3, use_gl, rows):
    """Submit 3D tactical utility meshes, glows, fires & GPU particles.

    Returns the pruned ``bursts3d`` list. Appends GPU particle rows directly
    into ``rows`` when ``use_gl`` is True.
    """
    from cutscenes import m6fx3d as _fx

    ut = util_state or {}
    u_projs = ut.get("proj") or ()
    u_zones = ut.get("zones") or ()

    if use_gl:
        from engine3d.particles import PKIND_DUST, PKIND_SPARK

    # ── 1) In-flight grenades (rigid-body 3D meshes + shadows + trails) ──
    p_verts, p_faces = [], []
    for pr in u_projs:
        pid_pr = int(pr[0])
        uk = int(pr[1])
        px3, _, pz3 = to3(float(pr[2]), float(pr[3]))
        py3 = max(0.08, float(pr[4]))

        mesh, emit_loc = _get_grenade_mesh(uk)

        # Ground contact shadow (shrinks & softens with altitude)
        alt_k = _clamp(1.0 - (py3 - 0.08) * 0.28, 0.25, 1.0)
        sh_r = 0.16 * (0.75 + 0.35 * (1.0 - alt_k))
        r.add_blob_shadow((px3, 0.01, pz3), sh_r, sh_r,
                          strength=0.46 * alt_k)

        # Rigid-body 3D tumble (slows when rolling along the floor)
        rolling = py3 <= 0.13
        spin_rate = 0.18 if rolling else 0.62
        ang_p = (tm * spin_rate + pid_pr * 97.0) % 360.0
        ang_y = (pid_pr * 67.3 + tm * (0.06 if rolling else 0.14)) % 360.0
        ang_r = (28.0 if not rolling else 90.0) + math.sin(tm * 0.005 + pid_pr) * 14.0
        rot_m = m_mul(rot_y(ang_y), m_mul(rot_x(ang_p), rot_z(ang_r)))
        _submit_transformed(mesh, rot_m, (px3, py3, pz3), p_verts, p_faces)

        # World-space emitter point (wick tip / vent port / fuze)
        ex, ey, ez = m_apply(rot_m, emit_loc)
        wx, wy, wz = px3 + ex, py3 + ey, pz3 + ez

        if uk == AR.UTIL_MOLOTOV:
            flick = 0.88 + 0.18 * math.sin(tm * 0.025 + pid_pr * 3.1)
            r.add_sprite(
                (wx, wy, wz),
                _fx.glow((255, 148, 42), 0.38 * flick, tm, seed=pid_pr * 7,
                         core=(255, 232, 152), intensity=1.15 * flick, max_px=56),
                layer=_fx.FX_LAYER,
            )
            if use_gl:
                # Trailing burning droplets & dark soot wisps from the wick
                for i in range(4):
                    ph = (now * 6.5 + i * 0.25 + pid_pr * 0.7) % 1.0
                    ang = pid_pr * 2.3 + i * 1.57 + now * 3.0
                    ox = math.cos(ang) * 0.06 * ph
                    oz = math.sin(ang) * 0.06 * ph
                    rows.append((
                        wx + ox, max(0.04, wy + 0.14 * ph), wz + oz,
                        ox * 2.0, 0.7, oz * 2.0,
                        1.45, max(0.32, 0.92 - 0.55 * ph), 0.16,
                        (1.0 - ph) * 0.9, 0.055,
                        float(PKIND_SPARK), ph, float(500 + pid_pr * 13 + i),
                    ))
                rows.append((
                    wx, wy + 0.06, wz,
                    0.0, 0.35, 0.0, 0.22, 0.20, 0.19,
                    0.42, 0.16, float(PKIND_DUST), 0.3, float(540 + pid_pr),
                ))
        elif uk == AR.UTIL_SMOKE and use_gl:
            # Subtle pressurized vent wisp from the flying smoke canister
            for i in range(2):
                ph = (now * 5.0 + i * 0.5 + pid_pr * 0.4) % 1.0
                rows.append((
                    wx + math.sin(now * 8.0 + i) * 0.04,
                    max(0.05, wy + 0.12 * ph),
                    wz + math.cos(now * 8.0 + i) * 0.04,
                    0.0, 0.25, 0.0, 0.62, 0.70, 0.74,
                    (1.0 - ph) * 0.45, 0.14 + 0.16 * ph,
                    float(PKIND_DUST), ph, float(560 + pid_pr * 7 + i),
                ))
        elif uk == AR.UTIL_FLASH and use_gl:
            # Subtle crisp fuze spark (no giant white lightbulb sphere)
            ph = (now * 9.0 + pid_pr * 0.3) % 1.0
            rows.append((
                wx, wy + 0.03, wz,
                math.sin(now * 19.0) * 0.4, 0.6, math.cos(now * 19.0) * 0.4,
                1.35, 1.30, 1.05, (1.0 - ph) * 0.85, 0.038,
                float(PKIND_SPARK), ph, float(580 + pid_pr),
            ))

    # ── 2) Grounded spent smoke canisters & Molotov burning fuel pools ───
    for z in u_zones:
        zid = int(z[0])
        uk = int(z[1])
        zx3, _, zz3 = to3(float(z[2]), float(z[3]))
        zr_m = float(z[4]) * _K
        rem = max(0, int(z[5]))
        tot = max(1, int(z[6]))
        fade_u = min(1.0, rem / 90.0) * min(1.0, (tot - rem + 12) / 28.0)

        if uk == AR.UTIL_SMOKE and fade_u > 0.04:
            # Spent RGD-S canister resting on its side at the heart of the cloud
            sm_mesh, _ = _get_grenade_mesh(AR.UTIL_SMOKE)
            yaw_c = (zid * 73.5) % 360.0
            rot_c = m_mul(rot_y(yaw_c), rot_z(90.0))
            _submit_transformed(sm_mesh, rot_c, (zx3, 0.048, zz3), p_verts, p_faces)
        elif uk == AR.UTIL_MOLOTOV and fade_u > 0.05:
            # Ragged glowing fuel-spill pool on the floor across the damage radius
            pool_m = _fuel_pool_mesh(zr_m * (0.72 + 0.28 * fade_u), zid)
            _submit_transformed(pool_m, M_IDENT, (zx3, 0.0, zz3), p_verts, p_faces)

    if p_faces:
        r.add_dynamic(p_verts, p_faces)

    # ── 3) Detonation bursts (flashbang pop / molotov shatter / smoke bloom) ─
    keep_b = []
    for b_t0, bx3, bz3, b_kind in (bursts3d or ()):
        b_age = now - b_t0
        dur_b = (0.42 if b_kind == AR.UTIL_FLASH
                 else (0.65 if b_kind == AR.UTIL_MOLOTOV else 0.90))
        if not (0.0 <= b_age < dur_b):
            continue
        keep_b.append((b_t0, bx3, bz3, b_kind))
        bu = b_age / dur_b
        if b_kind == AR.UTIL_FLASH:
            # Blinding core flash + expanding shock halo
            fk = (1.0 - bu) ** 1.5
            r.add_sprite(
                (bx3, 1.15, bz3),
                _fx.glow((255, 252, 238), 0.9 + 3.6 * bu, tm,
                         core=(255, 255, 255), intensity=3.8 * fk, max_px=640),
                layer=_fx.FX_LAYER,
            )
            if bu < 0.55:
                sk = (1.0 - bu / 0.55) ** 1.2
                r.add_sprite(
                    (bx3, 0.95, bz3),
                    _fx.glow((196, 224, 255), 1.8 + 4.4 * bu, tm,
                             core=(246, 250, 255), intensity=1.6 * sk, max_px=520),
                    layer=_fx.FX_LAYER,
                )
            if use_gl:
                # 22 sharp magnesium sparks + 14 concussive white-blue puffs
                for i in range(22):
                    ang = i * 2.39996 + b_t0 * 11.0
                    spd = 3.2 + (i % 5) * 1.45
                    vy0 = 1.6 + (i % 4) * 1.1
                    rows.append((
                        bx3 + math.cos(ang) * spd * b_age,
                        max(0.05, 0.55 + vy0 * b_age - 4.9 * b_age * b_age),
                        bz3 + math.sin(ang) * spd * b_age,
                        math.cos(ang) * spd, vy0 - 9.8 * b_age, math.sin(ang) * spd,
                        1.8, 1.75, 1.45, (1.0 - bu) ** 1.1, 0.085,
                        float(PKIND_SPARK), bu, float(600 + i),
                    ))
                for i in range(14):
                    ang = i * (math.tau / 14.0) + 0.2
                    rr = 0.4 + 2.4 * (bu ** 0.65)
                    rows.append((
                        bx3 + math.cos(ang) * rr,
                        0.45 + 0.55 * bu + (i % 3) * 0.18,
                        bz3 + math.sin(ang) * rr,
                        math.cos(ang) * 1.5, 0.5, math.sin(ang) * 1.5,
                        0.82, 0.86, 0.94, (1.0 - bu) * 0.62,
                        0.48 + 0.85 * bu, float(PKIND_DUST), bu, float(630 + i),
                    ))
        elif b_kind == AR.UTIL_MOLOTOV:
            # Shatter ignition flare + burning fuel splash droplets
            mk = (1.0 - bu) ** 1.3
            r.add_sprite(
                (bx3, 0.65, bz3),
                _fx.glow((255, 138, 36), 1.1 + 2.4 * bu, tm,
                         core=(255, 226, 138), intensity=2.5 * mk, max_px=340),
                layer=_fx.FX_LAYER,
            )
            if use_gl:
                for i in range(24):
                    ang = i * 2.39996 + b_t0 * 7.0
                    spd = 2.4 + (i % 6) * 0.95
                    vy0 = 1.8 + (i % 5) * 0.85
                    rows.append((
                        bx3 + math.cos(ang) * spd * b_age,
                        max(0.04, 0.25 + vy0 * b_age - 4.9 * b_age * b_age),
                        bz3 + math.sin(ang) * spd * b_age,
                        math.cos(ang) * spd, vy0 - 9.8 * b_age, math.sin(ang) * spd,
                        1.75, 0.95 - 0.55 * bu, 0.20, (1.0 - bu), 0.08,
                        float(PKIND_SPARK), bu, float(660 + i),
                    ))
        else:
            # Smoke canister initial pressurized pop & expanding ground ring
            r.add_sprite(
                (bx3, 0.85, bz3),
                _fx.glow((164, 178, 190), 1.2 + 2.4 * bu, tm,
                         core=(202, 212, 220), intensity=0.65 * (1.0 - bu),
                         max_px=280),
                layer=_fx.FX_LAYER,
            )
            if use_gl:
                for i in range(18):
                    ang = i * (math.tau / 18.0) + b_t0 * 3.0
                    rr = 0.5 + 3.1 * (bu ** 0.6)
                    rows.append((
                        bx3 + math.cos(ang) * rr,
                        0.32 + 0.65 * bu,
                        bz3 + math.sin(ang) * rr,
                        math.cos(ang) * 1.4, 0.4, math.sin(ang) * 1.4,
                        0.66, 0.70, 0.75, (1.0 - bu) * 0.65,
                        0.65 + 1.10 * bu, float(PKIND_DUST), bu, float(700 + i),
                    ))

    # ── 4) Active Molotov fire clusters & volumetric 3D smoke domes ──────
    if u_zones:
        from cutscenes import fire3d as _fire3d
        mob_fast = bool(getattr(r, "_mobile_fast", False))
        for z in u_zones:
            zid = int(z[0])
            uk = int(z[1])
            zx3, _, zz3 = to3(float(z[2]), float(z[3]))
            zr_m = float(z[4]) * _K
            rem = max(0, int(z[5]))
            tot = max(1, int(z[6]))

            if uk == AR.UTIL_MOLOTOV:
                fade_u = min(1.0, rem / 90.0) * min(1.0, (tot - rem + 12) / 28.0)
                if fade_u <= 0.05:
                    continue
                # Central roaring blaze
                _fire3d.emit_fire(
                    r, (zx3, 0.03, zz3), tm, seed=zid * 17,
                    size=max(0.55, zr_m * 0.44 * fade_u),
                    heat=1.15 * fade_u, smoky=True, embers=True,
                    bed=True, glow=False,
                )
                # Satellite fuel-splash fire clusters spanning the damage footprint
                n_sat = 3 if mob_fast else 5
                for si in range(n_sat):
                    ang = zid * 1.9 + si * (math.tau / n_sat) + 0.35 * math.sin(zid + si * 2.1)
                    dist = zr_m * (0.48 + 0.24 * ((si * 3 + zid) % 4) / 3.0)
                    sx = zx3 + math.cos(ang) * dist
                    sz = zz3 + math.sin(ang) * dist
                    sat_sz = zr_m * (0.28 + 0.10 * ((si + zid) % 3) / 2.0) * fade_u
                    _fire3d.emit_fire(
                        r, (sx, 0.03, sz), tm, seed=zid * 31 + si * 13 + 5,
                        size=max(0.32, sat_sz),
                        heat=0.98 * fade_u, smoky=(si % 2 == 0),
                        embers=(si % 2 == 1), bed=True, glow=False,
                    )
                # Warm unified HDR air glow above the burning pool
                flick = 0.90 + 0.12 * math.sin(tm * 0.015 + zid * 2.3)
                r.add_sprite(
                    (zx3, 0.55, zz3),
                    _fx.glow((255, 118, 30), zr_m * 1.25, tm, seed=zid * 23,
                             core=(255, 206, 112),
                             intensity=1.35 * fade_u * flick, max_px=260),
                    layer=_fx.FX_LAYER,
                )
                if use_gl:
                    # Rising fiery embers & oily dark soot curls across the pool
                    n_emb = 8 if mob_fast else 16
                    for i in range(n_emb):
                        ph = (now * (0.85 + 0.12 * (i % 4)) + i * 0.17 + zid * 0.31) % 1.0
                        ang = i * 2.39996 + zid * 1.3 + now * 0.6
                        rr = zr_m * 0.78 * ((i % 7) / 6.0)
                        ex = zx3 + math.cos(ang) * rr + math.sin(now * 3.1 + i) * 0.18
                        ez = zz3 + math.sin(ang) * rr + math.cos(now * 2.7 + i) * 0.18
                        ey = 0.12 + (1.6 + 0.8 * (i % 3)) * ph
                        rows.append((
                            ex, ey, ez,
                            0.0, 1.6, 0.0,
                            1.65, max(0.28, 1.02 - 0.68 * ph), 0.14,
                            (1.0 - ph) * fade_u * 0.92, 0.055,
                            float(PKIND_SPARK), ph, float(740 + zid * 29 + i),
                        ))
                    n_soot = 4 if mob_fast else 8
                    for i in range(n_soot):
                        ph = (now * 0.42 + i * 0.19 + zid * 0.5) % 1.0
                        ang = i * 2.39996 + zid * 2.1
                        rr = zr_m * 0.55 * ((i % 5) / 4.0)
                        rows.append((
                            zx3 + math.cos(ang) * rr,
                            1.15 + 2.15 * ph,
                            zz3 + math.sin(ang) * rr,
                            0.0, 0.9, 0.0,
                            0.18, 0.16, 0.15,
                            math.sin(ph * math.pi) * 0.42 * fade_u,
                            0.65 + 0.95 * ph,
                            float(PKIND_DUST), ph, float(780 + zid * 19 + i),
                        ))

            elif uk == AR.UTIL_SMOKE:
                bloom_u = min(1.0, (tot - rem) / 48.0)
                fade_u = min(1.0, rem / 110.0)
                al_base = 0.90 * bloom_u * fade_u
                if al_base <= 0.03:
                    continue
                if use_gl:
                    spread = 0.40 + 0.60 * bloom_u
                    # Tier A: Ground-hugging shadowed skirt (eliminates leg-peek gap)
                    n_skirt = 14 if mob_fast else 26
                    for i in range(n_skirt):
                        ang = i * 2.39996 + zid * 1.7 + 0.18 * math.sin(now * 0.45 + i)
                        rr = zr_m * (0.20 + 0.78 * ((i % 8) / 7.0)) * spread
                        py_s = 0.24 + (i % 4) * 0.22 + 0.08 * math.sin(now * 0.9 + i * 1.3)
                        sh = 0.36 + 0.10 * ((i % 3) / 2.0)
                        rad_p = (1.35 + 0.50 * ((i % 4) / 3.0)) * (0.65 + 0.35 * bloom_u)
                        rows.append((
                            zx3 + math.cos(ang) * rr, py_s, zz3 + math.sin(ang) * rr,
                            0.0, 0.12, 0.0, sh, sh + 0.02, sh + 0.05,
                            al_base * 0.96, rad_p, float(PKIND_DUST),
                            0.32, float(800 + zid * 97 + i),
                        ))
                    # Tier B: Dense opaque mid-height smoke wall (true tactical LOS cover)
                    n_core = 18 if mob_fast else 34
                    for i in range(n_core):
                        ang = i * 2.39996 + zid * 2.9 + 0.24 * math.cos(now * 0.38 + i * 0.7)
                        rr = zr_m * (0.08 + 0.74 * ((i % 9) / 8.0)) * spread
                        py_s = 0.88 + (i % 5) * 0.36 + 0.14 * math.sin(now * 0.85 + i * 1.1)
                        sh = 0.50 + 0.14 * ((i % 4) / 3.0)
                        rad_p = (1.45 + 0.65 * ((i % 5) / 4.0)) * (0.60 + 0.40 * bloom_u)
                        rows.append((
                            zx3 + math.cos(ang) * rr, py_s, zz3 + math.sin(ang) * rr,
                            0.0, 0.16, 0.0, sh, sh + 0.025, sh + 0.055,
                            al_base, rad_p, float(PKIND_DUST),
                            0.38, float(840 + zid * 97 + i),
                        ))
                    # Tier C: Sky-lit billowing crown curling gently upward
                    n_top = 10 if mob_fast else 22
                    for i in range(n_top):
                        ang = i * 2.39996 + zid * 4.1 + 0.22 * math.sin(now * 0.32 + i * 1.2)
                        rr = zr_m * (0.12 + 0.58 * ((i % 6) / 5.0)) * spread
                        py_s = 2.05 + (i % 4) * 0.38 + 0.18 * math.sin(now * 0.7 + i)
                        sh = 0.64 + 0.13 * ((i % 3) / 2.0)
                        rad_p = (1.30 + 0.55 * ((i % 3) / 2.0)) * (0.55 + 0.45 * bloom_u)
                        rows.append((
                            zx3 + math.cos(ang) * rr, py_s, zz3 + math.sin(ang) * rr,
                            0.0, 0.22, 0.0, sh, sh + 0.02, sh + 0.05,
                            al_base * 0.82, rad_p, float(PKIND_DUST),
                            0.44, float(880 + zid * 97 + i),
                        ))
                    # Continuous vent jet rising from the spent canister
                    for i in range(3):
                        ph = (now * 1.4 + i * 0.33 + zid * 0.2) % 1.0
                        rows.append((
                            zx3 + math.sin(now * 2.5 + i) * 0.12,
                            0.12 + 1.15 * ph,
                            zz3 + math.cos(now * 2.5 + i) * 0.12,
                            0.0, 0.6, 0.0, 0.62, 0.72, 0.78,
                            (1.0 - ph) * 0.65 * fade_u, 0.28 + 0.62 * ph,
                            float(PKIND_DUST), ph, float(920 + zid * 17 + i),
                        ))
                else:
                    # SoftwareRenderer fallback: 3 vertical layers for dense dome read
                    for ly, col_s, spread_k in (
                        (0.65, (124, 132, 142), 0.95),
                        (1.45, (162, 170, 180), 0.85),
                        (2.25, (188, 196, 206), 0.65),
                    ):
                        r.add_sprite(
                            (zx3, ly, zz3),
                            _fx.dust_motes(
                                int(tm), seed=zid * 31 + int(ly * 10),
                                count=12,
                                spread_m=(zr_m * spread_k, zr_m * spread_k),
                                col=col_s,
                            ),
                            layer=_fx.FX_LAYER,
                        )

    return keep_b
