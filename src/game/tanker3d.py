"""tanker3d.py - shared procedural 3D fuel tanker and blast-ruptured wreck kit.

Used by:
  - missions.m2.draw3d        (2.5D Route 12 intact tanker, leaking slick, blast wreck)
  - cutscenes.m2route12_3d    (Route 12 checkpoint & aftermath 3D cutscenes)
  - missions.m8.revenge.set3d (Route 12 burnt-out tanker wreck, weeks on)
  - missions.m8.duty.flight_fx (Guard bed-mounted explosive fuel tank module)

Coordinate conventions:
  - build_intact / build_wreck / build_fuel_pool:
      grounded at min y = 0.0, centred at (0, 0, 0), nose facing -X (west),
      south / manifold flank on -Z.
  - build_bed_tank:
      gun-truck bed local space (+Z nose, centred at z = -0.55, y = 1.48..3.22).
"""
import math

from engine3d.core import (
    M_IDENT, Mesh, box, disc_xz, m_mul, prism, rot_x, rot_y, rot_z,
    v_cross, v_dot, v_len, v_norm, v_sub,
)
from engine3d.textures import tex

__all__ = [
    "build_intact",
    "build_wreck",
    "build_fuel_pool",
    "build_bed_tank",
    "detonator_led_pos",
    "headlight_positions",
]


# ── Geometry primitives ─────────────────────────────────────────────────────

def _ring_pts(r, n=16, phase=0.0):
    return [(math.cos(phase + math.tau * i / n) * r,
             math.sin(phase + math.tau * i / n) * r) for i in range(n)]


def _mark_emissive(m):
    m.faces = [(f[0], f[1], f[2], f[3], True) for f in m.faces]
    return m


def _strut(a, b, w, h=None, col=(64, 68, 72), emissive=False):
    """Outward-wound square-section bar from ``a`` to ``b``."""
    h = w if h is None else h
    d = v_sub(b, a)
    if v_len(d) < 1e-6:
        return Mesh()
    f = v_norm(d)
    up = (0.0, 1.0, 0.0) if abs(f[1]) < 0.94 else (1.0, 0.0, 0.0)
    u = v_norm(v_cross(up, f))
    v = v_cross(f, u)
    pts = []
    for p in (a, b):
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pts.append((
                p[0] + u[0] * i * w * 0.5 + v[0] * j * h * 0.5,
                p[1] + u[1] * i * w * 0.5 + v[1] * j * h * 0.5,
                p[2] + u[2] * i * w * 0.5 + v[2] * j * h * 0.5,
            ))
    mid = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5)
    m = Mesh()
    m.verts = pts
    quads = (
        (0, 1, 2, 3), (4, 7, 6, 5),
        (0, 4, 5, 1), (1, 5, 6, 2),
        (2, 6, 7, 3), (3, 7, 4, 0),
    )
    for q in quads:
        p0, p1, p2, p3 = pts[q[0]], pts[q[1]], pts[q[2]], pts[q[3]]
        fc = ((p0[0] + p1[0] + p2[0] + p3[0]) * 0.25,
              (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25,
              (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25)
        nrm = v_cross(v_sub(p1, p0), v_sub(p2, p0))
        if v_dot(nrm, v_sub(fc, mid)) < 0.0:
            q = (q[0], q[3], q[2], q[1])
        m.faces.append((q, col, 2, False, emissive))
    return m


def _cyl_y(cx, cz, r, y0, y1, col, n=10):
    """Upright n-gon cylinder along Y from ``y0`` to ``y1``."""
    prof = _ring_pts(r, n)
    p = prism(prof, y1 - y0, col, z0=0.0)
    return Mesh().add(p, m=rot_x(-90.0), t=(cx, y0, cz))


def _wheel(cx, cy, cz, r, width, *, tire_col, rim_col, hub_col, bare_rim=False):
    """12-gon truck wheel (or burned bare steel rim) with axle along Z."""
    m = Mesh()
    if bare_rim:
        rr = r * 0.62
        rw = width * 0.82
        m.add(prism(_ring_pts(rr, 12), rw, rim_col, z0=-rw * 0.5), t=(cx, cy, cz))
        m.add(prism(_ring_pts(rr * 0.72, 10), rw + 0.03, (32, 30, 28), z0=-(rw + 0.03) * 0.5),
              t=(cx, cy, cz))
        m.add(prism(_ring_pts(rr * 0.30, 8), rw + 0.06, hub_col, z0=-(rw + 0.06) * 0.5),
              t=(cx, cy, cz))
        return m
    m.add(prism(_ring_pts(r, 12), width, tire_col, z0=-width * 0.5), t=(cx, cy, cz))
    m.add(prism(_ring_pts(r * 0.57, 12), width + 0.035, rim_col, z0=-(width + 0.035) * 0.5),
          t=(cx, cy, cz))
    m.add(prism(_ring_pts(r * 0.25, 8), width + 0.075, hub_col, z0=-(width + 0.075) * 0.5),
          t=(cx, cy, cz))
    m.add(box(r * 0.88, 0.065, width + 0.05, (74, 78, 84), center=(cx, cy, cz)))
    m.add(box(0.065, r * 0.88, width + 0.05, (74, 78, 84), center=(cx, cy, cz)))
    return m


def _hazard_diamond(size=0.40, on_x=False, emissive_border=False):
    """Class-3 flammable placard: dark rim, amber diamond, crimson bar."""
    m = Mesh()
    d = 0.022
    dark = (26, 24, 22)
    amber = (224, 152, 34)
    red = (182, 38, 30)
    if on_x:
        m.add(box(d, size, size, dark), m=rot_x(45.0))
        m.add(box(d + 0.008, size * 0.84, size * 0.84, amber, emissive=emissive_border),
              m=rot_x(45.0))
        m.add(box(d + 0.014, size * 0.44, size * 0.44, red), m=rot_x(45.0), t=(0.0, size * 0.16, 0.0))
        m.add(box(d + 0.016, 0.04, size * 0.86, dark), t=(0.0, 0.0, 0.0))
    else:
        m.add(box(size, size, d, dark), m=rot_z(45.0))
        m.add(box(size * 0.84, size * 0.84, d + 0.008, amber, emissive=emissive_border),
              m=rot_z(45.0))
        m.add(box(size * 0.44, size * 0.44, d + 0.014, red), m=rot_z(45.0), t=(0.0, size * 0.16, 0.0))
        m.add(box(size * 0.86, 0.04, d + 0.016, dark), t=(0.0, 0.0, 0.0))
    return m


def _cyl_arc_shell(a0, a1, cy, r, deg0, deg1, steps, col, *, axis="x", double=True, mid_sag=0.0):
    """Curved open cylindrical shell between axial coordinates ``a0..a1``."""
    m = Mesh()
    rings = []
    ax_n = 4
    for ix in range(ax_n + 1):
        u = ix / float(ax_n)
        ax = a0 + (a1 - a0) * u
        sag = -mid_sag * math.sin(math.pi * u)
        row = []
        for j in range(steps + 1):
            ang = math.radians(deg0 + (deg1 - deg0) * (j / float(steps)))
            lat = math.cos(ang) * r
            yy = cy + math.sin(ang) * r + sag
            if axis == "x":
                row.append((ax, yy, lat))
            else:
                row.append((lat, yy, ax))
        rings.append(row)
    for ix in range(ax_n):
        r0, r1 = rings[ix], rings[ix + 1]
        for j in range(steps):
            m.face([r0[j], r1[j], r1[j + 1], r0[j + 1]], col, 2, double, False)
    return m


def _peeled_petal(a0, a1, hinge_y, hinge_lat, side, arc_h, splay_deg, curl_deg, col, *,
                  axis="x", max_lat=1.45, taper0=1.0, taper1=0.82, segs=3):
    """Torn curved steel hull plate splayed outward from the ruptured tank rim."""
    m = Mesh()
    rows = []
    for k in range(segs + 1):
        u = k / float(segs)
        # Progressively bends outward from vertical-ish to curled blast petal
        ang = math.radians(splay_deg * u + curl_deg * (u * u))
        h_k = arc_h * u
        lat_raw = hinge_lat + side * (math.sin(ang) * h_k)
        lat = max(-max_lat, min(max_lat, lat_raw))
        y_base = hinge_y + math.cos(ang) * h_k
        # Jagged taper along the torn upper edge
        inset0 = (1.0 - taper0) * 0.22 * (a1 - a0) * u
        inset1 = (1.0 - taper1) * 0.22 * (a1 - a0) * u
        y_e0 = y_base + (taper0 - 0.9) * 0.22 * u
        y_e1 = y_base + (taper1 - 0.9) * 0.22 * u
        if axis == "x":
            rows.append(((a0 + inset0, y_e0, lat), (a1 - inset1, y_e1, lat)))
        else:
            rows.append(((lat, y_e0, a0 + inset0), (lat, y_e1, a1 - inset1)))
    for k in range(segs):
        p0, p1 = rows[k]
        q0, q1 = rows[k + 1]
        m.face([p0, p1, q1, q0], col, 2, True, False)
    return m


def _baffle_arc(ax, cy, r, deg0, deg1, steps, col, *, axis="x", thick=0.075, tilt_deg=0.0):
    """Curved internal tank bulkhead ring segment built from solid struts."""
    sub = Mesh()
    pts = []
    for j in range(steps + 1):
        ang = math.radians(deg0 + (deg1 - deg0) * (j / float(steps)))
        lat = math.cos(ang) * r
        yy = math.sin(ang) * r
        pts.append((0.0, yy, lat) if axis == "x" else (lat, yy, 0.0))
    for p, q in zip(pts[:-1], pts[1:]):
        sub.add(_strut(p, q, thick, thick, col))
    out = Mesh()
    rot = rot_y(tilt_deg) if tilt_deg else M_IDENT
    t = (ax, cy, 0.0) if axis == "x" else (0.0, cy, ax)
    out.add(sub, m=rot, t=t)
    return out


# ── Layout anchors (shared by M2 2.5D FX glows & meshes) ────────────────────

def _tank_span(length, width):
    x_t0 = -length * 0.16
    x_t1 = length * 0.45
    rad = min(0.92, width * 0.355)
    cy = 0.94 + rad
    return x_t0, x_t1, 0.5 * (x_t0 + x_t1), cy, rad


def detonator_led_pos(length=7.7, width=2.73):
    """Exact local (x, y, z) of the sabotaged red detonator LED on the south manifold."""
    _x0, _x1, cx_t, _cy, _rad = _tank_span(length, width)
    mx = cx_t - length * 0.04
    return (mx + 0.16, 0.86, -width * 0.465)


def headlight_positions(length=7.7, width=2.73):
    """Exact local (x, y, z) pair of the front -X headlights."""
    hx = -length * 0.485
    hy = 1.04
    hz = width * 0.285
    return ((hx, hy, -hz), (hx, hy, hz))


# ── 1. Intact IPA Utility Fuel Tanker (Route 12, nose -X) ───────────────────

def build_intact(length=7.7, width=2.73, *, inspected=False, led_on=False, headlights=True):
    """Weathered Eastern-bloc IPA utility fuel tanker (nose -X, min y = 0.0)."""
    L = float(length)
    W = float(width)
    m = Mesh()

    # Palette (Eastern-bloc industrial steel + olive-slate IPA utility cab)
    chassis_col = tex("steel", like=(40, 42, 46))
    chassis_d = (28, 30, 34)
    cab_col = tex("steel", like=(78, 84, 70))
    cab_dark = (58, 63, 52)
    cab_roof = (86, 92, 78)
    trim = (34, 36, 40)
    chrome = (154, 158, 164)
    glass = (26, 40, 52)
    tank_col = tex("steel", like=(162, 160, 148))
    cap_col = tex("steel", like=(126, 124, 114))
    hoop_col = (64, 68, 72)
    stripe_red = (164, 42, 34)
    stripe_ochre = (206, 152, 48)
    catwalk_col = tex("metal_rib", like=(74, 78, 82))
    tire_col = (22, 23, 26)
    rim_col = (112, 116, 120)
    hub_col = (50, 54, 60)

    wr = min(0.50, W * 0.188)
    wx_f = -L * 0.365
    wx_r1 = L * 0.14
    wx_r2 = L * 0.315

    # Wheels + solid axle tubes (grounded at y = 0.0)
    for wx, w_tire, z_off in (
        (wx_f, 0.34, W * 0.42),
        (wx_r1, 0.42, W * 0.41),
        (wx_r2, 0.42, W * 0.41),
    ):
        m.add(box(0.14, 0.14, z_off * 2.0, chassis_d, center=(wx, wr, 0.0)))
        for s in (-1.0, 1.0):
            m.add(_wheel(wx, wr, s * z_off, wr, w_tire,
                         tire_col=tire_col, rim_col=rim_col, hub_col=hub_col))

    # Twin chassis rails + deck plate + mudguards
    for s in (-1.0, 1.0):
        m.add(box(L * 0.94, 0.24, 0.16, chassis_col, center=(0.0, 0.72, s * W * 0.24)))
        # Wheel arch mudguards
        m.add(box(1.16, 0.10, 0.42, trim, center=(wx_f, wr * 2.0 + 0.07, s * W * 0.42)))
        m.add(box(L * 0.32, 0.10, 0.48, trim, center=(0.5 * (wx_r1 + wx_r2), wr * 2.0 + 0.08, s * W * 0.42)))
        # Rear mudflap behind tandem axle
        m.add(box(0.04, 0.42, 0.44, (24, 24, 26), center=(wx_r2 + wr + 0.14, 0.42, s * W * 0.42)))
    m.add(box(L * 0.91, 0.10, W * 0.66, chassis_d, center=(0.0, 0.88, 0.0)))

    # Heavy front steel push-bumper + tow hooks + headlights (nose at -X)
    bx_f = -L * 0.482
    m.add(box(0.24, 0.30, W * 0.92, (48, 52, 56), center=(bx_f, 0.58, 0.0)))
    m.add(box(0.26, 0.08, W * 0.86, stripe_ochre, center=(bx_f - 0.01, 0.52, 0.0)))
    for s in (-1.0, 1.0):
        m.add(box(0.14, 0.10, 0.08, trim, center=(bx_f - 0.12, 0.56, s * W * 0.22)))
        m.add(box(0.10, 0.24, 0.34, trim, center=(bx_f + 0.06, 1.04, s * W * 0.285)))
        hl_col = (255, 242, 198) if headlights else (126, 132, 138)
        m.add(box(0.12, 0.16, 0.24, hl_col, center=(bx_f + 0.02, 1.04, s * W * 0.285),
                  emissive=headlights))
        m.add(box(0.10, 0.09, 0.12, (238, 146, 38), center=(bx_f + 0.04, 1.21, s * W * 0.34),
                  emissive=headlights))

    # Rear steel underride bumper + taillights (tail at +X)
    bx_r = L * 0.485
    m.add(box(0.20, 0.26, W * 0.90, trim, center=(bx_r, 0.64, 0.0)))
    for s in (-1.0, 1.0):
        m.add(box(0.08, 0.14, 0.28, (235, 42, 34), center=(bx_r + 0.08, 0.68, s * W * 0.32),
                  emissive=True))
        m.add(box(0.08, 0.14, 0.12, (238, 152, 40), center=(bx_r + 0.08, 0.68, s * W * 0.41),
                  emissive=headlights))

    # Sculpted Eastern-bloc short-nose hood (-X front) + slatted radiator grille
    hood_x0 = -L * 0.47
    hood_x1 = -L * 0.355
    hood_cx = 0.5 * (hood_x0 + hood_x1)
    hood_l = hood_x1 - hood_x0
    m.add(box(hood_l, 0.82, W * 0.72, cab_col, center=(hood_cx, 1.32, 0.0),
              cols={"top": cab_roof}))
    m.add(box(hood_l * 0.92, 0.10, W * 0.64, cab_dark, center=(hood_cx + 0.02, 1.76, 0.0)))
    # Slatted grille on -X face
    m.add(box(0.06, 0.64, W * 0.44, (22, 24, 28), center=(hood_x0 - 0.02, 1.32, 0.0)))
    for gy in (1.08, 1.22, 1.36, 1.50):
        m.add(box(0.09, 0.038, W * 0.41, chrome, center=(hood_x0 - 0.03, gy, 0.0)))
    for s in (-1.0, 1.0):
        m.add(box(hood_l * 0.68, 0.22, 0.04, trim, center=(hood_cx, 1.42, s * W * 0.365)))

    # Main cab body + beveled roof visor + windows + mirrors + steps
    cab_x0 = -L * 0.365
    cab_x1 = -L * 0.205
    cab_cx = 0.5 * (cab_x0 + cab_x1)
    cab_l = cab_x1 - cab_x0
    m.add(box(cab_l, 1.56, W * 0.85, cab_col, center=(cab_cx, 1.68, 0.0),
              cols={"top": cab_roof}))
    m.add(box(cab_l + 0.16, 0.12, W * 0.88, cab_dark, center=(cab_cx - 0.04, 2.48, 0.0)))
    # Roof amber clearance lamps
    for cz in (-W * 0.22, 0.0, W * 0.22):
        m.add(box(0.09, 0.07, 0.12, (248, 168, 46), center=(cab_x0 - 0.08, 2.57, cz),
                  emissive=headlights))
    # Windshield + center divider
    m.add(box(0.06, 0.62, W * 0.72, glass, center=(cab_x0 - 0.02, 2.06, 0.0)))
    m.add(box(0.08, 0.64, 0.07, trim, center=(cab_x0 - 0.03, 2.06, 0.0)))
    for s in (-1.0, 1.0):
        # Side door window + handle + entry step
        m.add(box(cab_l * 0.58, 0.54, 0.05, glass, center=(cab_cx - 0.06, 2.04, s * W * 0.43)))
        m.add(box(0.22, 0.05, 0.05, chrome, center=(cab_cx + 0.18, 1.52, s * W * 0.435)))
        m.add(box(0.56, 0.08, 0.20, chrome, center=(cab_cx + 0.06, 0.62, s * W * 0.43)))
        # Side mirror brackets + mirror head
        m.add(box(0.05, 0.04, 0.24, trim, center=(cab_x0 + 0.10, 2.22, s * W * 0.47)))
        m.add(box(0.05, 0.04, 0.24, trim, center=(cab_x0 + 0.10, 1.82, s * W * 0.47)))
        m.add(box(0.07, 0.44, 0.14, chrome, center=(cab_x0 + 0.09, 2.02, s * W * 0.515)))

    # Vertical exhaust stack behind cab (+Z side) + saddle fuel tank (+Z)
    ex_x = cab_x1 + 0.12
    m.add(_cyl_y(ex_x, W * 0.34, 0.075, 0.90, 2.96, chrome, n=10))
    m.add(_cyl_y(ex_x, W * 0.34, 0.11, 1.25, 2.40, (66, 70, 74), n=10))
    m.add(box(1.10, 0.44, 0.38, (88, 92, 96), center=(cab_x1 + 0.42, 0.72, W * 0.34)))

    # 16-sided horizontal cylindrical fuel tank + stepped domed end-caps
    x_t0, x_t1, cx_t, cy_t, rad = _tank_span(L, W)
    tank_l = x_t1 - x_t0
    m.add(prism(_ring_pts(rad, 16), tank_l, tank_col, z0=-tank_l * 0.5),
          m=rot_y(90.0), t=(cx_t, cy_t, 0.0))
    for ex, sgn in ((x_t0, -1.0), (x_t1, 1.0)):
        m.add(prism(_ring_pts(rad * 0.92, 16), 0.14, cap_col, z0=-0.07),
              m=rot_y(90.0), t=(ex + sgn * 0.06, cy_t, 0.0))
        m.add(prism(_ring_pts(rad * 0.74, 16), 0.12, hoop_col, z0=-0.06),
              m=rot_y(90.0), t=(ex + sgn * 0.15, cy_t, 0.0))

    # 4 contoured 16-gon reinforcement hoops + steel bed mounting cradles
    hoop_ring = _ring_pts(rad + 0.032, 16)
    for k in range(4):
        hx = x_t0 + tank_l * (0.12 + k * 0.253)
        m.add(prism(hoop_ring, 0.11, hoop_col, z0=-0.055), m=rot_y(90.0), t=(hx, cy_t, 0.0))
        m.add(box(0.18, 0.46, W * 0.62, chassis_col, center=(hx, 1.08, 0.0)))

    # Crimson & ochre warning stripe along both flanks + Class-3 hazard diamonds
    for s in (-1.0, 1.0):
        m.add(box(tank_l - 0.18, 0.24, 0.035, stripe_red,
                  center=(cx_t, cy_t - 0.02, s * (rad + 0.015))))
        for dy in (-0.145, 0.125):
            m.add(box(tank_l - 0.20, 0.045, 0.038, stripe_ochre,
                      center=(cx_t, cy_t + dy, s * (rad + 0.017))))
        for hx in (cx_t - tank_l * 0.22, cx_t + tank_l * 0.22):
            m.add(_hazard_diamond(0.42, on_x=False),
                  t=(hx, cy_t + 0.06, s * (rad + 0.032)))
    # Rear cap hazard diamond
    m.add(_hazard_diamond(0.44, on_x=True), t=(x_t1 + 0.22, cy_t + 0.04, 0.0))

    # Top grated steel catwalk + tubular handrails + 3 raised bolted fill-hatch domes
    top_y = cy_t + rad
    m.add(box(tank_l - 0.36, 0.07, 0.66, catwalk_col, center=(cx_t, top_y + 0.03, 0.0)))
    for dz in (-0.32, 0.32):
        m.add(_strut((x_t0 + 0.25, top_y + 0.26, dz), (x_t1 - 0.25, top_y + 0.26, dz),
                     0.038, 0.038, chrome))
        for k in range(4):
            px = x_t0 + 0.35 + k * (tank_l - 0.70) / 3.0
            m.add(_strut((px, top_y + 0.02, dz), (px, top_y + 0.26, dz), 0.034, 0.034, hoop_col))
    for k in range(3):
        mx = x_t0 + tank_l * (0.22 + k * 0.28)
        m.add(_cyl_y(mx, 0.0, 0.24, top_y - 0.04, top_y + 0.16, (92, 96, 102), n=10))
        m.add(_cyl_y(mx, 0.0, 0.27, top_y + 0.14, top_y + 0.19, (124, 128, 134), n=10))
        m.add(box(0.46, 0.04, 0.06, trim, center=(mx, top_y + 0.21, 0.0)))

    # Rear steel access ladder (+X tail)
    lad_x = x_t1 + 0.26
    for dz in (-0.20, 0.20):
        m.add(_strut((lad_x, 0.76, dz), (lad_x, top_y + 0.18, dz), 0.042, 0.042, chrome))
    for k in range(6):
        ly = 0.96 + k * (top_y - 0.88) / 5.0
        m.add(_strut((lad_x, ly, -0.20), (lad_x, ly, 0.20), 0.032, 0.032, chrome))

    # South-flank (-Z) discharge valve manifold + red gate handwheel + sabotaged detonator
    mx = cx_t - L * 0.04
    mz = -W * 0.38
    m.add(box(0.86, 0.34, 0.36, (50, 54, 58), center=(mx, 0.80, mz)))
    m.add(_cyl_y(mx - 0.20, mz + 0.04, 0.075, 0.88, 1.38, (76, 80, 86), n=8))
    m.add(_cyl_y(mx + 0.20, mz + 0.04, 0.075, 0.88, 1.38, (76, 80, 86), n=8))
    # Horizontal discharge outlet flange
    m.add(box(0.24, 0.16, 0.24, (74, 78, 84), center=(mx, 0.66, mz - 0.18)))
    # Red circular gate-valve handwheel proud on -Z
    m.add(prism(_ring_pts(0.16, 8), 0.045, (186, 38, 32), z0=-0.022), t=(mx - 0.16, 0.84, mz - 0.22))
    m.add(box(0.05, 0.05, 0.14, chrome, center=(mx - 0.16, 0.84, mz - 0.16)))

    if inspected:
        lx, ly, lz = detonator_led_pos(L, W)
        # Saboteur's dark detonator charge box + wire + blinking RED LED
        m.add(box(0.20, 0.14, 0.10, (24, 26, 30), center=(lx, ly - 0.01, lz + 0.03)))
        m.add(_strut((lx - 0.10, ly, lz + 0.02), (mx, 0.84, mz - 0.14), 0.022, 0.022, (36, 32, 28)))
        led_col = (255, 48, 36) if led_on else (82, 22, 18)
        m.add(box(0.07, 0.07, 0.04, led_col, center=(lx, ly, lz - 0.02), emissive=led_on))

    return m


# ── 2. Leaking Fuel Slick Decal (M2 2.5D south flank) ───────────────────────

def build_fuel_pool(length=7.7, width=2.73, age_01=0.5):
    """Irregular dark oil/fuel slick spreading south (-Z) from the manifold."""
    L = float(length)
    W = float(width)
    u = max(0.0, min(1.0, float(age_01)))
    _x0, _x1, cx_t, _cy, _rad = _tank_span(L, W)
    px = cx_t - L * 0.04
    pz = -W * 0.56 - 0.28 * u
    r_outer = 0.72 + 0.62 * u
    m = Mesh()
    wob1 = [0.84 + 0.18 * math.sin(i * 2.3 + 0.7) for i in range(14)]
    wob2 = [0.80 + 0.20 * math.cos(i * 3.1 + 1.2) for i in range(12)]
    m.add(disc_xz(px, pz, r_outer, 0.008, (34, 28, 22), n=14, layer=1, wobble=wob1))
    m.add(disc_xz(px + 0.06, pz - 0.04, r_outer * 0.66, 0.010, (18, 16, 15), n=12, layer=1, wobble=wob2))
    # Subtle iridescent oil-sheen patches
    m.add(disc_xz(px - 0.20 * u, pz - 0.08, r_outer * 0.28, 0.012, (52, 56, 46), n=8, layer=1))
    m.add(disc_xz(px + 0.24 * u, pz + 0.10, r_outer * 0.22, 0.012, (66, 54, 38), n=8, layer=1))
    return m


# ── 3. Blast-Ruptured Tanker Wreck (M2 post-blast + M8 Revenge Route 12) ────

def build_wreck(length=8.0, width=3.0, *, weathered=False, embers=True, seed=0):
    """Explosion-ruptured tanker hull: peeled curved steel petals, broken
    baffle rings, gutted hollow cab, ruined tires/rims and recessed embers."""
    L = float(length)
    W = float(width)
    m = Mesh()

    if weathered:
        soot = tex("scorch", like=(30, 28, 28))
        rust = tex("rust", like=(98, 52, 34))
        rust_d = tex("rust", like=(68, 36, 24))
        blister = tex("steel", like=(68, 64, 58))
        cab_scorch = tex("scorch", like=(44, 36, 32))
    else:
        soot = tex("scorch", like=(24, 22, 22))
        rust = tex("rust", like=(82, 42, 28))
        rust_d = tex("rust", like=(56, 30, 22))
        blister = tex("steel", like=(54, 50, 46))
        cab_scorch = tex("scorch", like=(36, 30, 28))

    char_d = (20, 18, 18)
    rim_burnt = (72, 62, 54)
    tire_burnt = (18, 18, 20)

    wr = min(0.49, W * 0.175)
    bare_cy = wr * 0.62
    wx_f = -L * 0.365
    wx_r1 = L * 0.14
    wx_r2 = L * 0.315

    # Wheels: mix of charred tires and blown-off bare steel rims (all grounded y = 0.0)
    wheel_specs = (
        (wx_f, 0.34, -W * 0.41, False),
        (wx_f, 0.34, W * 0.41, True),
        (wx_r1, 0.40, -W * 0.40, True),
        (wx_r1, 0.40, W * 0.40, False),
        (wx_r2, 0.40, -W * 0.40, False),
        (wx_r2, 0.40, W * 0.40, True),
    )
    for wx, wt, wz, is_bare in wheel_specs:
        cy = bare_cy if is_bare else wr
        m.add(_wheel(wx, cy, wz, wr, wt,
                     tire_col=tire_burnt, rim_col=rim_burnt, hub_col=(36, 32, 30),
                     bare_rim=is_bare))
    # Tilted axle tubes connecting uneven intact/bare wheels
    m.add(_strut((wx_f, wr, -W * 0.41), (wx_f, bare_cy, W * 0.41), 0.13, 0.13, char_d))
    m.add(_strut((wx_r1, bare_cy, -W * 0.40), (wx_r1, wr, W * 0.40), 0.14, 0.14, char_d))
    m.add(_strut((wx_r2, wr, -W * 0.40), (wx_r2, bare_cy, W * 0.40), 0.14, 0.14, char_d))

    # Buckled twin chassis rails (sagged ~0.10 m under the blast seat)
    mid_x = L * 0.08
    for s in (-1.0, 1.0):
        rz = s * W * 0.24
        m.add(_strut((-L * 0.47, 0.68, rz), (mid_x, 0.56, rz), 0.16, 0.22, char_d))
        m.add(_strut((mid_x, 0.56, rz), (L * 0.47, 0.66, rz), 0.16, 0.22, char_d))
    m.add(box(L * 0.48, 0.09, W * 0.64, soot, center=(-L * 0.20, 0.78, 0.0)))
    m.add(box(L * 0.46, 0.09, W * 0.64, soot, center=(L * 0.24, 0.74, 0.0)))

    # Twisted front bumper & bent rear bar (kept inside the tanker solid's X footprint)
    m.add(box(0.22, 0.26, W * 0.88, rust_d), m=m_mul(rot_y(7.0), rot_x(-4.0)),
          t=(-L * 0.455, 0.52, 0.04))
    m.add(box(0.18, 0.22, W * 0.84, char_d), m=rot_y(-6.0), t=(L * 0.46, 0.58, -0.04))

    # Charred skeletal cab: popped hood, lower shell, HOLLOW blown-out window frame, caved roof
    hood_x0 = -L * 0.465
    hood_x1 = -L * 0.355
    hood_cx = 0.5 * (hood_x0 + hood_x1)
    hood_l = hood_x1 - hood_x0
    m.add(box(hood_l, 0.66, W * 0.68, cab_scorch, center=(hood_cx, 1.18, 0.0)))
    # Exposed burnt engine block + popped bent hood lid
    m.add(box(hood_l * 0.68, 0.36, W * 0.42, (28, 28, 30), center=(hood_cx, 1.44, 0.0)))
    m.add(box(hood_l * 0.96, 0.07, W * 0.66, rust),
          m=m_mul(rot_z(-22.0), rot_x(5.0)), t=(hood_cx + 0.06, 1.68, 0.0))

    cab_x0 = -L * 0.365
    cab_x1 = -L * 0.21
    cab_cx = 0.5 * (cab_x0 + cab_x1)
    cab_l = cab_x1 - cab_x0
    cab_hw = W * 0.41
    # Lower cab body + burnt seat backs visible through hollow frame
    m.add(box(cab_l, 0.76, cab_hw * 2.0, cab_scorch, center=(cab_cx, 1.24, 0.0)))
    m.add(box(0.24, 0.58, W * 0.58, (30, 24, 22), center=(cab_x1 - 0.24, 1.72, 0.0)))
    # Slightly ajar charred south door
    m.add(box(cab_l * 0.76, 0.74, 0.08, rust_d), m=rot_y(16.0),
          t=(cab_cx - 0.04, 1.24, -cab_hw - 0.08))
    # 4 hollow cab pillars (A/B posts) + caved tilted roof panel
    for px in (cab_x0 + 0.07, cab_x1 - 0.07):
        for s in (-1.0, 1.0):
            m.add(_strut((px, 1.60, s * (cab_hw - 0.05)),
                         (px + (0.06 if px < cab_cx else -0.02), 2.26, s * (cab_hw - 0.08)),
                         0.09, 0.09, char_d))
    m.add(box(cab_l + 0.08, 0.09, cab_hw * 2.02, blister),
          m=m_mul(rot_x(6.0), rot_z(-5.0)), t=(cab_cx, 2.28, 0.02))
    # Bent exhaust stack leaning back
    m.add(_strut((cab_x1 + 0.10, 0.88, W * 0.32), (cab_x1 + 0.58, 2.48, W * 0.38),
                 0.09, 0.09, rust_d))

    # ── Blast-Ruptured Cylindrical Tank Belly + Outward-Peeled Steel Petals ──
    x_t0, x_t1, cx_t, cy_t, rad = _tank_span(L, W)
    cy_w = cy_t - 0.14  # settled lower on collapsed cradles
    tank_l = x_t1 - x_t0
    max_lat = W * 0.475

    # Intact scorched lower cradle belly (bottom ~136 deg of 16-gon cylinder, double-sided)
    m.add(_cyl_arc_shell(x_t0, x_t1, cy_w, rad, -158.0, -22.0, 7, soot,
                         axis="x", double=True, mid_sag=0.07))
    # Blistered outer rust skirt on the lower belly flanks
    m.add(_cyl_arc_shell(x_t0 + 0.12, x_t1 - 0.12, cy_w, rad + 0.018, -156.0, -124.0, 3, rust,
                         axis="x", double=False, mid_sag=0.07))
    m.add(_cyl_arc_shell(x_t0 + 0.12, x_t1 - 0.12, cy_w, rad + 0.018, -56.0, -24.0, 3, rust,
                         axis="x", double=False, mid_sag=0.07))

    # Dented front bulkhead cap + sheared askew rear end-cap
    m.add(prism(_ring_pts(rad * 0.86, 12), 0.12, rust_d, z0=-0.06),
          m=m_mul(rot_y(90.0), rot_z(9.0)), t=(x_t0 + 0.04, cy_w - 0.04, 0.0))
    m.add(prism(_ring_pts(rad * 0.82, 12), 0.12, blister, z0=-0.06),
          m=m_mul(rot_y(90.0), rot_z(-15.0)), t=(x_t1 + 0.06, cy_w - 0.10, 0.05))

    # 6 outward-peeled curved blast petals (3 per side) splayed open from the rim
    hinge_ang = math.radians(-22.0)
    hinge_y = cy_w + math.sin(hinge_ang) * rad - 0.04
    hinge_lat = math.cos(hinge_ang) * rad
    # Deterministic minor variation from seed
    sv = (int(seed) * 17) % 11 - 5
    petal_defs = (
        # (u0, u1, side, arc_h, splay_deg, curl_deg, col, t0, t1)
        (0.02, 0.31, -1.0, 0.96, 22.0 + sv, 28.0, blister, 0.94, 0.72),
        (0.32, 0.68, -1.0, 1.12, 34.0 - sv, 38.0, rust, 0.78, 0.88),
        (0.70, 0.97, -1.0, 0.88, 18.0 + sv * 0.6, 22.0, blister, 0.90, 0.96),
        (0.03, 0.34, 1.0, 1.02, 26.0 - sv, 30.0, rust, 0.96, 0.76),
        (0.36, 0.67, 1.0, 1.08, 36.0 + sv, 36.0, blister, 0.74, 0.86),
        (0.69, 0.98, 1.0, 0.92, 20.0 - sv * 0.6, 24.0, rust_d, 0.88, 0.94),
    )
    for u0, u1, side, arc_h, splay, curl, pcol, t0, t1 in petal_defs:
        px0 = x_t0 + tank_l * u0
        px1 = x_t0 + tank_l * u1
        m.add(_peeled_petal(px0, px1, hinge_y, side * hinge_lat, side, arc_h, splay, curl, pcol,
                            axis="x", max_lat=max_lat, taper0=t0, taper1=t1, segs=3))

    # 5 curved circular internal baffle rings (sheared open at varied angles—no square U-bars)
    baffle_defs = (
        (0.14, -175.0, -5.0, 4.0, rust_d),
        (0.34, -198.0, -35.0, -7.0, blister),
        (0.52, -162.0, 16.0, 6.0, rust),
        (0.70, -210.0, -18.0, -5.0, blister),
        (0.86, -185.0, 28.0, 8.0, rust_d),
    )
    for u, d0, d1, tilt, bcol in baffle_defs:
        bx = x_t0 + tank_l * u
        m.add(_baffle_arc(bx, cy_w - 0.03, rad * 0.96, d0, d1, 8, bcol,
                          axis="x", thick=0.075, tilt_deg=tilt))

    # Collapsed section of catwalk grating slumped diagonally across the rear belly
    cat_m = box(tank_l * 0.44, 0.06, 0.56, tex("metal_rib", like=(46, 44, 42)))
    m.add(cat_m, m=m_mul(rot_y(-11.0), m_mul(rot_z(-14.0), rot_x(18.0))),
          t=(cx_t + tank_l * 0.14, cy_w + 0.18, 0.08))
    # Bent rear ladder leaning off tail cap (kept inside the tanker solid's X footprint)
    for dz in (-0.18, 0.18):
        m.add(_strut((x_t1 + 0.16, 0.66, dz), (x_t1 + 0.30, 1.98, dz + 0.16), 0.04, 0.04, rust_d))
    for k in range(4):
        frac = k / 3.0
        lx = x_t1 + 0.18 + frac * 0.12
        ly = 0.88 + frac * 0.92
        lz_off = frac * 0.12
        m.add(_strut((lx, ly, -0.18 + lz_off), (lx, ly, 0.18 + lz_off), 0.03, 0.03, rust_d))

    # Ruptured south-flank manifold stub
    mx = cx_t - L * 0.04
    m.add(box(0.68, 0.24, 0.28, char_d), m=rot_z(-9.0), t=(mx, 0.74, -W * 0.36))
    m.add(_strut((mx - 0.14, 0.72, -W * 0.42), (mx - 0.32, 0.38, -W * 0.47), 0.06, 0.06, rust_d))

    # Charred slag mound inside concave belly + subtle recessed ember cracks (no flat neon plate)
    slag_y = cy_w - rad * 0.76
    m.add(box(tank_l * 0.78, 0.16, rad * 0.92, char_d, center=(cx_t, slag_y, 0.0)))
    m.add(box(tank_l * 0.52, 0.12, rad * 0.64, soot, center=(cx_t - 0.18, slag_y + 0.09, -0.06)))
    if embers:
        cracks = (
            (cx_t - tank_l * 0.24, slag_y + 0.14, -0.14, 0.48, 0.09, 14.0, (218, 76, 26)),
            (cx_t - tank_l * 0.04, slag_y + 0.16, 0.08, 0.56, 0.10, -18.0, (242, 112, 34)),
            (cx_t + tank_l * 0.16, slag_y + 0.15, -0.10, 0.44, 0.08, 22.0, (206, 68, 24)),
            (cx_t + tank_l * 0.05, slag_y + 0.15, -0.22, 0.34, 0.07, -8.0, (232, 96, 30)),
            (cx_t - tank_l * 0.14, slag_y + 0.13, 0.20, 0.30, 0.07, 32.0, (194, 58, 22)),
        )
        for ex, ey, ez, elen, ew, eyaw, ecol in cracks:
            m.add(box(elen, 0.035, ew, ecol, emissive=True), m=rot_y(eyaw), t=(ex, ey, ez))

    return m


# ── 4. Guard Bed-Mounted Fuel Tank (M8 Duty Last Flight, nose +Z) ───────────

def build_bed_tank(burned=False):
    """Pressurized Guard fuel tank mounted on ``gun_truck`` bed (+Z nose).

    Fits cleanly atop ``CS.put_wheeled("gun_truck")`` at ``z = -0.55``,
    ``y = 1.48..3.22`` (directly below the amber beacon at ``(0, 3.25, -0.55)``).
    """
    m = Mesh()
    z0, z1 = -2.36, 1.26
    zc = 0.5 * (z0 + z1)
    tank_l = z1 - z0
    cy = 2.26
    rad = 0.80
    frame_col = (26, 28, 32)
    cradle_col = tex("steel", like=(42, 46, 50)) if not burned else tex("scorch", like=(28, 26, 26))

    # Bed steel sub-frame & mounting cradles
    for dz in (-1.75, -0.55, 0.65):
        m.add(box(1.76, 0.40, 0.22, cradle_col, center=(0.0, 1.66, dz)))
    for sx in (-0.72, 0.72):
        m.add(box(0.14, 0.14, tank_l - 0.16, frame_col, center=(sx, 1.52, zc)))

    if burned:
        soot = tex("scorch", like=(28, 26, 26))
        rust = tex("rust", like=(88, 42, 28))
        blister = tex("steel", like=(58, 52, 48))
        # Scorched concave lower hull
        m.add(_cyl_arc_shell(z0, z1, cy - 0.06, rad, -158.0, -22.0, 6, soot,
                             axis="z", double=True, mid_sag=0.05))
        # Dented front bulkhead cap
        m.add(prism(_ring_pts(rad * 0.84, 12), 0.12, rust, z0=-0.06),
              m=rot_x(10.0), t=(0.0, cy - 0.08, z1 - 0.04))
        # 4 outward-peeled hull petals (clamped within gun-truck bed width +-0.96)
        hinge_ang = math.radians(-22.0)
        hy = cy - 0.06 + math.sin(hinge_ang) * rad - 0.03
        hlat = math.cos(hinge_ang) * rad
        for u0, u1, side, ah, sp, cu, pcol in (
            (0.04, 0.48, -1.0, 0.88, 26.0, 32.0, rust),
            (0.50, 0.96, -1.0, 0.80, 20.0, 24.0, blister),
            (0.05, 0.52, 1.0, 0.84, 24.0, 28.0, blister),
            (0.54, 0.95, 1.0, 0.90, 30.0, 34.0, rust),
        ):
            m.add(_peeled_petal(z0 + tank_l * u0, z0 + tank_l * u1, hy, side * hlat, side,
                                ah, sp, cu, pcol, axis="z", max_lat=0.98, segs=3))
        # 3 sheared internal baffle rings
        for u, d0, d1, tilt in ((0.22, -178.0, -12.0, 5.0),
                                (0.52, -196.0, 14.0, -6.0),
                                (0.80, -168.0, -24.0, 4.0)):
            m.add(_baffle_arc(z0 + tank_l * u, cy - 0.07, rad * 0.94, d0, d1, 7, blister,
                              axis="z", thick=0.068, tilt_deg=tilt))
        # Recessed glowing slag cracks inside belly
        sy = cy - 0.06 - rad * 0.72
        m.add(box(rad * 0.88, 0.14, tank_l * 0.74, (22, 20, 20), center=(0.0, sy, zc)))
        for ex, ez, elen, ew, eyaw in (
            (-0.10, zc - 0.65, 0.42, 0.08, 12.0),
            (0.08, zc + 0.05, 0.52, 0.09, -16.0),
            (-0.06, zc + 0.72, 0.36, 0.08, 20.0),
        ):
            m.add(box(ew, 0.035, elen, (232, 92, 28), emissive=True),
                  m=rot_y(eyaw), t=(ex, sy + 0.10, ez))
        return m

    # Intact high-contrast Guard tactical crimson fuel tank
    tank_col = tex("steel", like=(146, 44, 34), tint=True)
    cap_col = tex("steel", like=(112, 34, 28), tint=True)
    band_col = (224, 174, 52)
    catwalk_col = tex("metal_rib", like=(68, 72, 78))
    chrome = (156, 162, 168)

    # 16-sided horizontal cylinder along +Z + stepped domed caps
    m.add(prism(_ring_pts(rad, 16), tank_l, tank_col, z0=-tank_l * 0.5), t=(0.0, cy, zc))
    for ez, sgn in ((z0, -1.0), (z1, 1.0)):
        m.add(prism(_ring_pts(rad * 0.90, 16), 0.14, cap_col, z0=-0.07), t=(0.0, cy, ez + sgn * 0.06))
        m.add(prism(_ring_pts(rad * 0.70, 16), 0.10, frame_col, z0=-0.05), t=(0.0, cy, ez + sgn * 0.14))

    # 3 contoured emissive amber/gold hazard bands (high-visibility night target read)
    hoop_ring = _ring_pts(rad + 0.036, 16)
    for bz in (-1.78, -0.55, 0.68):
        m.add(_mark_emissive(prism(hoop_ring, 0.13, band_col, z0=-0.065)), t=(0.0, cy, bz))

    # Side Class-3 hazard diamonds + discharge manifold boxes
    for s in (-1.0, 1.0):
        m.add(_hazard_diamond(0.42, on_x=True, emissive_border=True),
              t=(s * (rad + 0.032), cy + 0.02, -0.55))
        m.add(box(0.24, 0.24, 0.72, frame_col, center=(s * 0.76, 1.66, -0.55)))

    # Top grated catwalk + rails + 2 raised fill-hatch domes (center dome below beacon y=3.25)
    top_y = cy + rad
    m.add(box(0.58, 0.06, tank_l - 0.34, catwalk_col, center=(0.0, top_y + 0.02, zc)))
    for sx in (-0.28, 0.28):
        m.add(_strut((sx, top_y + 0.19, z0 + 0.24), (sx, top_y + 0.19, z1 - 0.24),
                     0.032, 0.032, chrome))
    for mz in (-1.38, -0.55, 0.28):
        m.add(_cyl_y(0.0, mz, 0.22, top_y - 0.04, top_y + 0.13, (62, 66, 72), n=10))
        m.add(_cyl_y(0.0, mz, 0.25, top_y + 0.11, top_y + 0.16, (96, 100, 106), n=10))

    # Rear steel access ladder (-Z tail)
    lad_z = z0 - 0.22
    for sx in (-0.18, 0.18):
        m.add(_strut((sx, 1.52, lad_z), (sx, top_y + 0.12, lad_z), 0.036, 0.036, chrome))
    for k in range(5):
        ly = 1.68 + k * (top_y - 1.64) / 4.0
        m.add(_strut((-0.18, ly, lad_z), (0.18, ly, lad_z), 0.028, 0.028, chrome))

    return m
