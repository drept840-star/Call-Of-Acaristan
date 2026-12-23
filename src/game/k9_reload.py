"""Shared K-9 two-magazine reload kinematics (FP, OTS, and 2.5D rigs).

Single source of truth for measuring the tilted K93D magwell axis, animating
both the spent magazine (gravity drop on empty / hand-strip on tactical) and
the fresh incoming magazine, plus rendering detached K-9 parts in any Humanoid
rig's ``rifle`` slot (slot 16).
"""
import math

from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z

DEFAULT_MAG_AXIS = (0.0, -0.963, 0.270)
DEFAULT_MAG_GRIP = (0.0, -0.078, 0.243)


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _smooth(a, b, x):
    u = _clamp((x - a) / float(max(1e-6, b - a)), 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _bump(x, a, peak, b):
    if x <= a or x >= b:
        return 0.0
    if x < peak:
        return _smooth(a, peak, x)
    return 1.0 - _smooth(peak, b, x)


def _lerp3(a, b, u):
    return (
        a[0] + (b[0] - a[0]) * u,
        a[1] + (b[1] - a[1]) * u,
        a[2] + (b[2] - a[2]) * u,
    )


def measure_mag(mag_mesh):
    """Return ``(mag_axis, mag_grip)`` in the mesh's own coordinate space."""
    if mag_mesh is None or not getattr(mag_mesh, "verts", None):
        return DEFAULT_MAG_AXIS, DEFAULT_MAG_GRIP
    verts = mag_mesh.verts
    ys = [v[1] for v in verts]
    y_lo, y_hi = min(ys), max(ys)
    span = max(1e-4, y_hi - y_lo)
    top_v = [v for v in verts if v[1] >= y_hi - span * 0.22]
    bot_v = [v for v in verts if v[1] <= y_lo + span * 0.22]
    tc = tuple(sum(v[k] for v in top_v) / max(1, len(top_v)) for k in range(3))
    bc = tuple(sum(v[k] for v in bot_v) / max(1, len(bot_v)) for k in range(3))
    dv = (bc[0] - tc[0], bc[1] - tc[1], bc[2] - tc[2])
    dl = math.sqrt(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2]) or 1.0
    axis = (dv[0] / dl, dv[1] / dl, dv[2] / dl)
    grip = (tc[0] + dv[0] * 0.56, tc[1] + dv[1] * 0.56, tc[2] + dv[2] * 0.56)
    return axis, grip


def sub_mat(rx, ry, rz):
    """9-tuple 3x3 rotation matrix (rz -> rx -> ry) in degrees."""
    return m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz)))


def reload_state(p, dry=True, mag_axis=DEFAULT_MAG_AXIS):
    """Compute two-magazine reload poses at normalized progress ``p`` (0..1).

    Returns a dict with:
      * ``old_off``, ``old_rot`` (or ``old_off=None`` when gone)
      * ``fresh_off``, ``fresh_rot`` (or ``fresh_off=None`` before draw)
      * ``mags``: list of active ``(off, rot_deg)`` pairs to render
      * ``hold``, ``rack_k``, ``slap``, ``bolt_pull``, ``bolt_kick``
    """
    p = _clamp(float(p), 0.0, 1.0)
    ax, ay, az = mag_axis
    mouth = (ax * 0.145, ay * 0.145, az * 0.145)
    pouch = (-0.115, -0.35, 0.02)

    u_in = _smooth(0.0, 0.16, p)
    u_out = 1.0 - _smooth(0.86 if dry else 0.76, 1.0, p)
    hold = u_in * u_out
    rack_k = _smooth(0.64, 0.72, p) * (1.0 - _smooth(0.86, 0.96, p)) if dry else 0.0
    slap = _bump(p, 0.56, 0.60, 0.68)
    bolt_kick = _bump(p, 0.83, 0.86, 0.93) if dry else 0.0
    bolt_pull = 0.0
    if dry:
        if 0.74 <= p < 0.84:
            bolt_pull = 0.076 * _smooth(0.74, 0.84, p)
        elif 0.84 <= p < 0.89:
            bolt_pull = 0.076 * (1.0 - _smooth(0.84, 0.89, p))

    old_off = fresh_off = None
    old_rot = fresh_rot = (0.0, 0.0, 0.0)
    if dry:
        if p < 0.14:
            old_off = (0.0, 0.0, 0.0)
        elif p < 0.38:
            u = _clamp((p - 0.14) / 0.24, 0.0, 1.0)
            d = 0.03 * u + 0.54 * u * u
            old_off = (ax * d, ay * d - 0.10 * u * u, az * d)
            old_rot = (26.0 * u * u, 0.0, -10.0 * u)
        if 0.32 <= p < 0.50:
            u = _smooth(0.32, 0.50, p)
            fresh_off = _lerp3(pouch, mouth, u)
            fresh_rot = _lerp3((-18.0, 14.0, 22.0), (0.0, 0.0, 0.0), u)
        elif 0.50 <= p < 0.58:
            fresh_off = _lerp3(mouth, (0.0, 0.0, 0.0), _smooth(0.50, 0.58, p))
        elif p >= 0.58:
            fresh_off = (0.0, 0.0, 0.0)
    else:
        if p < 0.18:
            old_off = (0.0, 0.0, 0.0)
        elif p < 0.27:
            u = _smooth(0.18, 0.27, p)
            old_off = (ax * 0.16 * u, ay * 0.16 * u, az * 0.16 * u)
        elif p < 0.35:
            u = _smooth(0.27, 0.35, p)
            old_off = _lerp3((ax * 0.16, ay * 0.16, az * 0.16), (-0.13, -0.42, 0.02), u)
            old_rot = _lerp3((0.0, 0.0, 0.0), (-14.0, 10.0, 24.0), u)
        if 0.36 <= p < 0.51:
            u = _smooth(0.36, 0.51, p)
            fresh_off = _lerp3((-0.12, -0.36, 0.02), mouth, u)
            fresh_rot = _lerp3((-18.0, 14.0, 22.0), (0.0, 0.0, 0.0), u)
        elif 0.51 <= p < 0.58:
            fresh_off = _lerp3(mouth, (0.0, 0.0, 0.0), _smooth(0.51, 0.58, p))
        elif p >= 0.58:
            fresh_off = (0.0, 0.0, 0.0)

    mags = []
    if old_off is not None:
        mags.append((old_off, old_rot))
    if fresh_off is not None:
        mags.append((fresh_off, fresh_rot))
    return dict(
        old_off=old_off, old_rot=old_rot,
        fresh_off=fresh_off, fresh_rot=fresh_rot,
        mags=mags, hold=hold, rack_k=rack_k,
        slap=slap, bolt_pull=bolt_pull, bolt_kick=bolt_kick,
    )


def apply_rig_reload_pose(pose, p, dry=True):
    """Overlay readable left-arm mag-swap & rifle-cant offsets on a Humanoid pose."""
    st = reload_state(p, dry=dry)
    out = dict(pose)
    hold = st["hold"]
    pouch = _bump(p, 0.16, 0.35, 0.56)
    seat = _bump(p, 0.48, 0.59, 0.72)
    rack = _bump(p, 0.68, 0.80, 0.92) if dry else 0.0
    out["rifle_p"] = out.get("rifle_p", 0.0) - 18.0 * hold - 6.0 * st["slap"]
    out["rifle_y"] = out.get("rifle_y", 0.0) - 14.0 * hold
    out["lsh_p"] = out.get("lsh_p", 0.0) - 34.0 * pouch - 10.0 * seat + 8.0 * rack
    out["lsh_r"] = out.get("lsh_r", 0.0) + 18.0 * pouch + 10.0 * rack
    out["lel"] = out.get("lel", 0.0) + 26.0 * pouch + 18.0 * seat + 22.0 * rack
    return out


def draw_k9_in_slot(r, body_mesh, mag_mesh, mag_axis, mag_grip,
                    M_slot, org_slot, root, p, *, dry=True, tint=None):
    """Submit detached K-9 receiver + animated old/fresh mag(s) in rig slot 16."""
    rx0, ry0, rz0 = root[0] + org_slot[0], root[1] + org_slot[1], root[2] + org_slot[2]

    def _submit(mesh, piv=None, off=(0.0, 0.0, 0.0), eul=(0.0, 0.0, 0.0)):
        if mesh is None or not mesh.faces:
            return
        ex, ey, ez = eul
        sm = sub_mat(ex, ey, ez) if (ex or ey or ez) else None
        ox, oy, oz = off
        verts = []
        for vx, vy, vz in mesh.verts:
            if sm is not None and piv is not None:
                rv = m_apply(sm, (vx - piv[0], vy - piv[1], vz - piv[2]))
                lv = (rv[0] + piv[0] + ox, rv[1] + piv[1] + oy, rv[2] + piv[2] + oz)
            else:
                lv = (vx + ox, vy + oy, vz + oz)
            wv = m_apply(M_slot, lv)
            verts.append((rx0 + wv[0], ry0 + wv[1], rz0 + wv[2]))
        faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
        r.add_dynamic(verts, faces, bias=0.0, tint=tint)

    _submit(body_mesh)
    if mag_mesh is not None:
        st = reload_state(p, dry=dry, mag_axis=mag_axis)
        for m_off, m_rot in st["mags"]:
            _submit(mag_mesh, mag_grip, m_off, m_rot)
